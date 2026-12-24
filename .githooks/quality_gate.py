#!/usr/bin/env python3
"""Single local and CI quality gate for this repository.

Runs the bad-code scanner, Ruff lint and format checks, mypy over the
whole ``src`` package and pytest over the root ``tests`` tree. The
selected interpreter is the project ``.venv`` Python when one exists.
Hook modes reject working trees whose staged or pushed content would
differ from the tree the gate actually validates.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import pathlib
import shutil
import subprocess
import sys

REEXEC_ENV = "WAfer_QUALITY_GATE_REEXEC".upper()
REQUIRED_MODULES = ("ruff", "mypy", "pytest")


def venv_python(root: pathlib.Path) -> pathlib.Path | None:
    """Return the project venv interpreter when one is present."""
    candidates = [
        root / ".venv" / "Scripts" / "python.exe",
        root / ".venv" / "bin" / "python",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def maybe_reexec_with_venv(root: pathlib.Path, argv: list[str]) -> int | None:
    """Re-run under the venv interpreter once, returning its exit code."""
    if os.environ.get(REEXEC_ENV) == "1":
        return None
    target = venv_python(root)
    if target is None:
        return None
    try:
        same = target.resolve() == pathlib.Path(sys.executable).resolve()
    except OSError:
        same = False
    if same:
        return None
    env = dict(os.environ)
    env[REEXEC_ENV] = "1"
    gate = pathlib.Path(__file__).resolve()
    result = subprocess.run(
        [str(target), str(gate), *argv],
        cwd=root,
        check=False,
        env=env,
    )
    return result.returncode


def run_command(cmd: list[str], cwd: pathlib.Path) -> int:
    """Execute a subprocess command and return its exit code."""
    print(f"[quality_gate] running: {' '.join(cmd)}")
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run(cmd, cwd=cwd, check=False, env=env)
    return result.returncode


def git_name_list(root: pathlib.Path, args: list[str]) -> list[str] | None:
    """Return NUL-separated git path output, or None on git failure."""
    git = shutil.which("git")
    if git is None:
        return None
    result = subprocess.run(
        [git, "-C", str(root), *args],
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        return None
    text = result.stdout.decode("utf-8", errors="surrogateescape")
    return [entry for entry in text.split("\0") if entry]


def untracked_python_files(root: pathlib.Path) -> list[str] | None:
    """List untracked nonignored Python files the gate would scan."""
    names = git_name_list(
        root, ["ls-files", "-z", "--others", "--exclude-standard", "--", "*.py"]
    )
    if names is None:
        return None
    kept: list[str] = []
    for name in names:
        normalized = name.replace("\\", "/")
        if normalized == "bad_code_scanner.py":
            continue
        parts = normalized.split("/")
        if len(parts) >= 2 and parts[0] == "scripts" and parts[1] == "temp":
            continue
        if any(part in {".venv", "venv", "__pycache__"} for part in parts):
            continue
        kept.append(name)
    return kept


def check_tree_consistency(root: pathlib.Path, mode: str) -> int:
    """Reject trees the gate cannot validate for the current hook mode."""
    if mode == "pre-commit":
        unstaged = git_name_list(root, ["diff", "--name-only", "-z"])
        if unstaged is None:
            print("[quality_gate] pre-commit mode requires a git checkout")
            return 2
        if unstaged:
            print(
                "[quality_gate] unstaged tracked changes differ from the staged tree:"
            )
            for name in unstaged:
                print(f"  - {name}")
            return 1
    elif mode == "pre-push":
        head = git_name_list(root, ["rev-parse", "--verify", "-q", "HEAD"])
        if head is None:
            print("[quality_gate] pre-push mode requires a HEAD commit")
            return 2
        dirty = git_name_list(root, ["diff", "--name-only", "-z", "HEAD"])
        if dirty is None:
            print("[quality_gate] unable to compare the working tree with HEAD")
            return 2
        if dirty:
            print("[quality_gate] uncommitted changes differ from the pushed tree:")
            for name in dirty:
                print(f"  - {name}")
            return 1
    untracked = untracked_python_files(root)
    if untracked is None:
        print("[quality_gate] unable to list untracked files with git")
        return 2
    if untracked:
        print("[quality_gate] untracked Python files are not part of this tree:")
        for name in untracked:
            print(f"  - {name}")
        return 1
    return 0


def ruff_roots(root: pathlib.Path) -> list[str]:
    """Collect existing Ruff roots including legacy shim directories."""
    roots: list[str] = []
    for name in [".githooks", "scripts", "src", "tests"]:
        if (root / name).is_dir():
            roots.append(name)
    for phase_src in sorted(root.glob("0*/src")):
        if phase_src.is_dir():
            roots.append(phase_src.relative_to(root).as_posix())
    return roots


def main(argv: list[str] | None = None) -> int:
    """Run every quality-gate check and return the first failure code."""
    args_list = list(sys.argv[1:] if argv is None else argv)
    root = pathlib.Path(__file__).resolve().parents[1]
    reexec_code = maybe_reexec_with_venv(root, args_list)
    if reexec_code is not None:
        return reexec_code
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=["pre-commit", "pre-push"],
        default=None,
        help="hook mode that validates staged or pushed tree consistency",
    )
    parser.add_argument(
        "--exclude-tester-tests",
        action="store_true",
        help="local role-scoped run excluding tester suites",
    )
    parser.add_argument(
        "--exclude-implementer-tests",
        action="store_true",
        help="local role-scoped run excluding implementer suites",
    )
    parser.add_argument("hook_args", nargs="*", help="ignored git hook arguments")
    args = parser.parse_args(args_list)
    if args.mode is not None:
        consistency = check_tree_consistency(root, args.mode)
        if consistency != 0:
            return consistency
    for module in REQUIRED_MODULES:
        if importlib.util.find_spec(module) is None:
            print(f"[quality_gate] missing required tool module: {module}")
            return 2
    scanner = root / "scripts" / "bad_code_scanner.py"
    if not scanner.is_file():
        print("[quality_gate] missing scanner: scripts/bad_code_scanner.py")
        return 2
    if not (root / "src").is_dir():
        print("[quality_gate] missing package directory: src")
        return 2
    if not (root / "tests").is_dir():
        print("[quality_gate] missing test directory: tests")
        return 2
    roots = ruff_roots(root)
    if not roots:
        print("[quality_gate] no Ruff roots found")
        return 2
    python = sys.executable
    commands: list[list[str]] = [
        [python, "scripts/bad_code_scanner.py", "--repo", str(root)],
        [python, "-m", "ruff", "check", "--no-cache", *roots],
        [python, "-m", "ruff", "format", "--check", *roots],
        [python, "-m", "mypy", "--no-incremental", "src"],
    ]
    if args.exclude_tester_tests or args.exclude_implementer_tests:
        suite_names = ["tests/core"]
        if not args.exclude_tester_tests:
            suite_names.append("tests/tester_tests")
        if not args.exclude_implementer_tests:
            suite_names.append("tests/implementer_tests")
        targets = [name for name in suite_names if (root / name).is_dir()]
        if not targets:
            print("[quality_gate] no permitted test suites found")
            return 2
    else:
        targets = ["tests"]
    commands.append([python, "-m", "pytest", "-q", "-p", "no:cacheprovider", *targets])
    for cmd in commands:
        code = run_command(cmd, root)
        if code != 0:
            return code
    print("[quality_gate] all checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
