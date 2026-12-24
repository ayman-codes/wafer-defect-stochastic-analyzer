#!/usr/bin/env python3
"""Repository quality gate enforced on git pre-commit and pre-push."""

from __future__ import annotations

import io
import os
import pathlib
import re
import subprocess
import sys
import tokenize

ALLOWED_COMMENT_PREFIXES = (
    "#!",
    "# -*-",
    "# coding:",
    "# noqa",
    "# type: ignore",
    "# pragma: no cover",
    "# pylint: disable",
)

BAD_CODE_PATTERNS = (
    (re.compile(r"\bbreakpoint\s*\("), "leftover breakpoint() call"),
    (re.compile(r"\bpdb\.set_trace\s*\("), "leftover pdb.set_trace() call"),
    (re.compile(r"^\s*except\s*:", re.MULTILINE), "bare except: clause"),
    (re.compile(r"^(<<<<<<<|=======|>>>>>>>)", re.MULTILINE), "unresolved merge conflict marker"),
    (re.compile(r"(?i)(api[_-]?key|secret|token|password)\s*=\s*['\"][^'\"]{12,}['\"]"), "possible hardcoded secret"),
)

SKIP_DIRS = {".git", ".venv", "venv", ".reference", ".opencode", "__pycache__", ".mypy_cache", ".ruff_cache", ".pytest_cache"}

CORE_MYPY_TARGETS = (
    "01_dtmc_baseline/src/dtmc.py",
    "02_ctmc_kinetics/src/ctmc.py",
    "05_hmm_inference/src/hmm_solver.py",
)


def iter_python_files(root: pathlib.Path) -> list[pathlib.Path]:
    """Return all project Python files excluding ignored directories."""
    files: list[pathlib.Path] = []
    for path in sorted(root.rglob("*.py")):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        files.append(path)
    return files


def check_comments_and_bad_code(files: list[pathlib.Path], root: pathlib.Path) -> list[str]:
    """Check Python files for disallowed # comments and bad code patterns."""
    violations: list[str] = []
    for path in files:
        rel = path.relative_to(root)
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            violations.append(f"{rel}: unable to read file ({exc})")
            continue

        try:
            tokens = tokenize.generate_tokens(io.StringIO(text).readline)
            for tok_type, tok_str, (lineno, _), _, _ in tokens:
                if tok_type == tokenize.COMMENT:
                    stripped = tok_str.strip()
                    if lineno == 1 and stripped.startswith("#!"):
                        continue
                    if not any(stripped.startswith(prefix) for prefix in ALLOWED_COMMENT_PREFIXES):
                        violations.append(f"{rel}:{lineno}: disallowed # comment -> {stripped}")
        except tokenize.TokenError as exc:
            violations.append(f"{rel}: tokenize error ({exc})")

        for pattern, message in BAD_CODE_PATTERNS:
            for match in pattern.finditer(text):
                lineno = text.count("\n", 0, match.start()) + 1
                violations.append(f"{rel}:{lineno}: {message}")

    return violations


def run_command(cmd: list[str], cwd: pathlib.Path) -> int:
    """Execute a subprocess command and return its exit code."""
    print(f"[quality_gate] running: {' '.join(cmd)}")
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run(cmd, cwd=cwd, check=False, env=env)
    return result.returncode


def pytest_targets(root: pathlib.Path) -> list[str]:
    """Collect root tests/ (once migrated) and transitional per-phase test dirs."""
    targets: list[str] = []
    root_tests = root / "tests"
    if root_tests.is_dir() and any(root_tests.rglob("test_*.py")):
        targets.append("tests")
    for phase_tests in sorted(root.glob("0*/tests")):
        if any(phase_tests.rglob("test_*.py")):
            targets.append(str(phase_tests.relative_to(root)))
    return targets


def main() -> int:
    """Run all hygiene, lint, type, and test checks."""
    root = pathlib.Path(__file__).resolve().parents[1]
    py_files = iter_python_files(root)

    violations = check_comments_and_bad_code(py_files, root)
    if violations:
        print("[quality_gate] hygiene violations found:")
        for item in violations:
            print(f"  - {item}")
        return 1

    commands: list[list[str]] = [
        [sys.executable, "-m", "ruff", "check", "--no-cache", "."],
        [sys.executable, "-m", "ruff", "format", "--check", "."],
    ]
    if (root / "src").exists():
        commands.append([sys.executable, "-m", "mypy", "--no-incremental", "src"])
    else:
        core = [target for target in CORE_MYPY_TARGETS if (root / target).exists()]
        if core:
            commands.append([sys.executable, "-m", "mypy", "--no-incremental", "--ignore-missing-imports", *core])

    targets = pytest_targets(root)
    if targets:
        commands.append([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *targets])

    for cmd in commands:
        code = run_command(cmd, root)
        if code != 0:
            return code

    print("[quality_gate] all checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
