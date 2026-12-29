"""Blind gate-contract tests for stage W-0 quality-gate behavior."""

import importlib.util
import subprocess
import sys
import types
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DIFF_ARGS = ["diff", "--name-only", "-z"]
LS_ARGS = ["ls-files", "-z", "--others", "--exclude-standard", "--", "*.py"]
BASE_DIRS = (".githooks", "scripts", "src", "tests")
ALL_SUITES = ("tests/core", "tests/tester_tests", "tests/implementer_tests")


def load_gate():
    """Load the quality-gate module fresh by file path for each test."""
    spec = importlib.util.spec_from_file_location(
        "quality_gate_under_test", REPO_ROOT / ".githooks" / "quality_gate.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_fake_root(
    mod: types.ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    dirs: tuple[str, ...] = (),
) -> Path:
    """Create a fake repository root and redirect the module to it."""
    fake_root = tmp_path / "fake_repo"
    for entry in BASE_DIRS:
        (fake_root / entry).mkdir(parents=True, exist_ok=True)
    for entry in dirs:
        (fake_root / entry).mkdir(parents=True, exist_ok=True)
    (fake_root / "scripts" / "bad_code_scanner.py").write_text("", encoding="utf-8")
    monkeypatch.setattr(
        mod, "__file__", str(fake_root / ".githooks" / "quality_gate.py")
    )
    monkeypatch.delenv(mod.REEXEC_ENV, raising=False)
    return fake_root


def _install_run_stub(
    mod: types.ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    outcomes: int | list[int] = 0,
) -> list[tuple[list[str], Path]]:
    """Install a recording run_command stub returning pinned outcomes."""
    calls: list[tuple[list[str], Path]] = []

    def fake_run(cmd: list[str], cwd: Path) -> int:
        """Record one command invocation and return its pinned outcome."""
        calls.append((list(cmd), cwd))
        if isinstance(outcomes, list):
            index = len(calls) - 1
            return outcomes[index] if index < len(outcomes) else 0
        return outcomes

    monkeypatch.setattr(mod, "run_command", fake_run)
    return calls


def _setup_main(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    dirs: tuple[str, ...] = ALL_SUITES,
    outcomes: int | list[int] = 0,
) -> tuple[types.ModuleType, Path, list[tuple[list[str], Path]]]:
    """Load the gate, build a fake root, and install the run stub."""
    mod = load_gate()
    fake_root = _make_fake_root(mod, tmp_path, monkeypatch, dirs)
    calls = _install_run_stub(mod, monkeypatch, outcomes)
    return mod, fake_root, calls


def _install_git_stub(
    mod: types.ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    mapping: dict[tuple[str, ...], list[str] | None],
) -> list[tuple[Path, list[str]]]:
    """Install a dispatch git_name_list stub keyed by exact argument tuples."""
    seen: list[tuple[Path, list[str]]] = []

    def fake_git(root: Path, args: list[str]) -> list[str] | None:
        """Record one git query and return its pinned mapping entry."""
        seen.append((root, list(args)))
        return mapping.get(tuple(args))

    monkeypatch.setattr(mod, "git_name_list", fake_git)
    return seen


def _install_consistency_stub(
    mod: types.ModuleType, monkeypatch: pytest.MonkeyPatch, code: int
) -> list[tuple[Path, str]]:
    """Install a recording check_tree_consistency stub returning code."""
    seen: list[tuple[Path, str]] = []

    def fake_consistency(root: Path, mode: str) -> int:
        """Record one consistency call and return the pinned code."""
        seen.append((root, mode))
        return code

    monkeypatch.setattr(mod, "check_tree_consistency", fake_consistency)
    return seen


def _make_plain_root(
    tmp_path: Path,
    dirs: tuple[str, ...] = (),
    files: tuple[str, ...] = (),
) -> Path:
    """Create a plain fake root with the given dirs and files."""
    root = tmp_path / "plain_repo"
    root.mkdir(parents=True, exist_ok=True)
    for entry in dirs:
        (root / entry).mkdir(parents=True, exist_ok=True)
    for entry in files:
        target = root / entry
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("", encoding="utf-8")
    return root


def _expected_prefix(fake_root: Path) -> list[list[str]]:
    """Build the pinned first four gate commands for a fake root."""
    python = sys.executable
    roots = [".githooks", "scripts", "src", "tests"]
    return [
        [python, "scripts/bad_code_scanner.py", "--repo", str(fake_root)],
        [python, "-m", "ruff", "check", "--no-cache", *roots],
        [python, "-m", "ruff", "format", "--check", *roots],
        [python, "-m", "mypy", "--no-incremental", "src"],
    ]


def test_module_constants_are_pinned() -> None:
    """The re-exec environment name and required modules match the contract."""
    mod = load_gate()
    assert mod.REEXEC_ENV == "WAFER_QUALITY_GATE_REEXEC"
    assert mod.REQUIRED_MODULES == ("ruff", "mypy", "pytest")


def test_venv_python_precedence_and_absence(tmp_path: Path) -> None:
    """venv_python prefers Scripts python, falls back to bin, else None."""
    mod = load_gate()
    root = tmp_path / "repo"
    assert mod.venv_python(root) is None
    bin_python = root / ".venv" / "bin" / "python"
    bin_python.parent.mkdir(parents=True)
    bin_python.write_text("", encoding="utf-8")
    assert mod.venv_python(root) == bin_python
    scripts_python = root / ".venv" / "Scripts" / "python.exe"
    scripts_python.parent.mkdir(parents=True)
    scripts_python.write_text("", encoding="utf-8")
    assert mod.venv_python(root) == scripts_python


def test_maybe_reexec_returns_none_when_env_set_or_no_venv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Re-exec is skipped when the guard env is set or no venv exists."""
    mod = load_gate()
    root = tmp_path / "repo"
    scripts_python = root / ".venv" / "Scripts" / "python.exe"
    scripts_python.parent.mkdir(parents=True)
    scripts_python.write_text("", encoding="utf-8")
    monkeypatch.setenv(mod.REEXEC_ENV, "1")
    assert mod.maybe_reexec_with_venv(root, []) is None
    monkeypatch.delenv(mod.REEXEC_ENV, raising=False)
    assert mod.maybe_reexec_with_venv(tmp_path / "bare", []) is None


def test_ruff_roots_order_and_phase_filtering(tmp_path: Path) -> None:
    """ruff_roots keeps base order then sorted existing phase src dirs."""
    mod = load_gate()
    root = tmp_path / "repo"
    for entry in (
        *BASE_DIRS,
        "references/legacy/02_ctmc_kinetics/src",
        "references/legacy/01_dtmc_baseline/src",
    ):
        (root / entry).mkdir(parents=True, exist_ok=True)
    assert mod.ruff_roots(root) == [
        ".githooks",
        "scripts",
        "src",
        "tests",
        "references/legacy/01_dtmc_baseline/src",
        "references/legacy/02_ctmc_kinetics/src",
    ]


def test_ruff_roots_filters_missing_base_dirs(tmp_path: Path) -> None:
    """ruff_roots omits base directories that do not exist."""
    mod = load_gate()
    root = tmp_path / "repo"
    for entry in ("src", "tests"):
        (root / entry).mkdir(parents=True, exist_ok=True)
    assert mod.ruff_roots(root) == ["src", "tests"]


@pytest.mark.parametrize("mode", ["pre-push", "", "pre-commit ", "PRE-COMMIT"])
def test_check_tree_consistency_unsupported_modes(
    mode: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Unsupported modes return 2, print the pinned line, and skip git."""
    mod = load_gate()
    seen: list[tuple[Path, list[str]]] = []

    def raising_git(root: Path, args: list[str]) -> list[str] | None:
        """Record a git call so the test can prove none happened."""
        seen.append((root, list(args)))
        raise AssertionError("git_name_list must not be called")

    monkeypatch.setattr(mod, "git_name_list", raising_git)
    result = mod.check_tree_consistency(tmp_path / "repo", mode)
    assert result == 2
    assert seen == []
    assert capsys.readouterr().out == f"[quality_gate] unsupported hook mode: {mode}\n"


def test_main_rejects_pre_push_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The CLI rejects --mode pre-push with exit 2 before any command."""
    mod, _fake_root, calls = _setup_main(tmp_path, monkeypatch)
    with pytest.raises(SystemExit) as excinfo:
        mod.main(["--mode", "pre-push"])
    assert excinfo.value.code == 2
    assert calls == []


@pytest.mark.parametrize("code", [1, 2])
def test_main_precommit_consistency_early_exit(
    code: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A non-zero consistency result exits before any gate command runs."""
    mod, fake_root, calls = _setup_main(tmp_path, monkeypatch)
    seen: list[tuple[Path, str]] = []

    def fake_consistency(root: Path, mode: str) -> int:
        """Record the consistency call and return the pinned code."""
        seen.append((root, mode))
        return code

    monkeypatch.setattr(mod, "check_tree_consistency", fake_consistency)
    assert mod.main(["--mode", "pre-commit"]) == code
    assert seen == [(fake_root, "pre-commit")]
    assert calls == []


def test_main_no_flags_uses_tests_with_temp_ignores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without exclusions pytest targets tests and ignores temp suites."""
    mod, fake_root, calls = _setup_main(tmp_path, monkeypatch)
    assert mod.main([]) == 0
    python = sys.executable
    expected_pytest = [
        python,
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        "tests",
        "--ignore=tests/implementer_tests",
        "--ignore=tests/auditor_tests",
    ]
    assert [cmd for cmd, _cwd in calls] == [
        *_expected_prefix(fake_root),
        expected_pytest,
    ]
    assert all(cwd == fake_root for _cmd, cwd in calls)


def test_main_exclude_tester_only_worked_example(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Excluding tester tests selects core and implementer suites exactly."""
    mod, fake_root, calls = _setup_main(tmp_path, monkeypatch)
    assert mod.main(["--exclude-tester-tests"]) == 0
    assert len(calls) == 5
    python = sys.executable
    assert calls[0][0] == [
        python,
        "scripts/bad_code_scanner.py",
        "--repo",
        str(fake_root),
    ]
    assert calls[4][0] == [
        python,
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        "tests/core",
        "tests/implementer_tests",
    ]
    assert not any("--ignore=tests/implementer_tests" in cmd for cmd in calls[4][0])
    assert all(cwd == fake_root for _cmd, cwd in calls)


def test_main_exclude_implementer_only_targets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Excluding implementer tests selects core and tester suites exactly."""
    mod, fake_root, calls = _setup_main(tmp_path, monkeypatch)
    assert mod.main(["--exclude-implementer-tests"]) == 0
    assert [cmd for cmd, _cwd in calls] == [
        *_expected_prefix(fake_root),
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "tests/core",
            "tests/tester_tests",
        ],
    ]
    assert all(cwd == fake_root for _cmd, cwd in calls)


def test_main_both_exclusions_target_core_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both exclusion flags together select only the core suite."""
    mod, _fake_root, calls = _setup_main(tmp_path, monkeypatch)
    assert mod.main(["--exclude-tester-tests", "--exclude-implementer-tests"]) == 0
    assert calls[-1][0] == [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        "tests/core",
    ]
    assert not any(item.startswith("--ignore") for cmd, _cwd in calls for item in cmd)


def test_main_exclude_tester_missing_implementer_dir_filtered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing implementer suite dir is filtered out of the targets."""
    mod, _fake_root, calls = _setup_main(
        tmp_path, monkeypatch, dirs=("tests/core", "tests/tester_tests")
    )
    assert mod.main(["--exclude-tester-tests"]) == 0
    assert calls[-1][0][-1] == "tests/core"
    assert "tests/implementer_tests" not in calls[-1][0]


def test_main_exclude_tester_no_suites_returns_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no selectable suites main returns 2 before running commands."""
    mod, _fake_root, calls = _setup_main(tmp_path, monkeypatch, dirs=())
    assert mod.main(["--exclude-tester-tests"]) == 2
    assert calls == []


def test_main_first_nonzero_propagates_7(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first failing command code propagates and stops the loop."""
    mod, _fake_root, calls = _setup_main(
        tmp_path, monkeypatch, outcomes=[0, 7, 0, 0, 0]
    )
    assert mod.main([]) == 7
    assert len(calls) == 2


def test_main_missing_scanner_returns_2_no_calls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing scanner script exits 2 before any command runs."""
    mod, fake_root, calls = _setup_main(tmp_path, monkeypatch)
    (fake_root / "scripts" / "bad_code_scanner.py").unlink()
    assert mod.main([]) == 2
    assert calls == []


def test_main_missing_src_returns_2_no_calls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing src directory exits 2 before any command runs."""
    mod, fake_root, calls = _setup_main(tmp_path, monkeypatch)
    (fake_root / "src").rmdir()
    assert mod.main([]) == 2
    assert calls == []


def test_untracked_python_files_filter_and_original_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Untracked filtering normalizes for checks but returns originals."""
    mod = load_gate()
    root = tmp_path / "repo"
    names = [
        "scripts\\temp\\x.py",
        "scripts/temp/y.py",
        "bad_code_scanner.py",
        "sub/bad_code_scanner.py",
        ".venv/x.py",
        "venv/x.py",
        "pkg/__pycache__/x.py",
        "src/new.py",
        "src\\win_new.py",
    ]
    seen = _install_git_stub(mod, monkeypatch, {tuple(LS_ARGS): names})
    result = mod.untracked_python_files(root)
    assert result == ["sub/bad_code_scanner.py", "src/new.py", "src\\win_new.py"]
    assert seen == [(root, LS_ARGS)]


def test_untracked_python_files_git_none_returns_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A git failure propagates as None from untracked_python_files."""
    mod = load_gate()
    _install_git_stub(mod, monkeypatch, {tuple(LS_ARGS): None})
    assert mod.untracked_python_files(tmp_path / "repo") is None


def test_check_tree_consistency_dirty_diff_returns_1_without_untracked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A non-empty unstaged diff returns 1 without an untracked query."""
    mod = load_gate()
    root = tmp_path / "repo"
    seen = _install_git_stub(mod, monkeypatch, {tuple(DIFF_ARGS): ["src/x.py"]})
    assert mod.check_tree_consistency(root, "pre-commit") == 1
    assert seen == [(root, DIFF_ARGS)]


def test_check_tree_consistency_diff_none_returns_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A git failure on the unstaged diff returns 2."""
    mod = load_gate()
    root = tmp_path / "repo"
    _install_git_stub(mod, monkeypatch, {tuple(DIFF_ARGS): None})
    assert mod.check_tree_consistency(root, "pre-commit") == 2


def test_check_tree_consistency_untracked_none_returns_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A git failure on the untracked query returns 2 after a clean diff."""
    mod = load_gate()
    root = tmp_path / "repo"
    mapping = {tuple(DIFF_ARGS): [], tuple(LS_ARGS): None}
    seen = _install_git_stub(mod, monkeypatch, mapping)
    assert mod.check_tree_consistency(root, "pre-commit") == 2
    assert seen == [(root, DIFF_ARGS), (root, LS_ARGS)]


def test_check_tree_consistency_clean_returns_0(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Clean diff and no untracked Python files return 0."""
    mod = load_gate()
    root = tmp_path / "repo"
    mapping = {tuple(DIFF_ARGS): [], tuple(LS_ARGS): []}
    _install_git_stub(mod, monkeypatch, mapping)
    assert mod.check_tree_consistency(root, "pre-commit") == 0


def test_check_tree_consistency_untracked_present_returns_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Untracked Python files after a clean diff return 1."""
    mod = load_gate()
    root = tmp_path / "repo"
    mapping = {tuple(DIFF_ARGS): [], tuple(LS_ARGS): ["src/new.py"]}
    _install_git_stub(mod, monkeypatch, mapping)
    assert mod.check_tree_consistency(root, "pre-commit") == 1


def test_track_b1_help_exits_zero() -> None:
    """The benchmark CLI help exits 0 without running the benchmark."""
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "track_b1.py"), "--help"],
        check=False,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0


def test_track_b1_bad_baseline_preserves_sentinel(tmp_path: Path) -> None:
    """A bad baseline root exits 2 and leaves a prior report unchanged."""
    sentinel = tmp_path / "report.json"
    sentinel.write_bytes(b'{"keep": true}\n')
    result = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "track_b1.py"),
            "--baseline-root",
            str(tmp_path / "missing_baseline"),
            "--output",
            str(sentinel),
        ],
        check=False,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 2
    assert "setup error:" in result.stderr
    assert sentinel.read_bytes() == b'{"keep": true}\n'


def test_hook_files_presence_and_absent_pre_push() -> None:
    """The sole hook exists on disk and pre-push is absent."""
    assert not (REPO_ROOT / ".githooks" / "pre-push").exists()
    assert (REPO_ROOT / ".githooks" / "pre-commit").is_file()
    assert (REPO_ROOT / ".githooks" / "quality_gate.py").is_file()


def test_executable_files_have_mode_100755_in_index() -> None:
    """The three surviving executable files are mode 100755 in the index."""
    result = subprocess.run(
        [
            "git",
            "ls-files",
            "-s",
            ".githooks/pre-commit",
            ".githooks/quality_gate.py",
            "scripts/track_b1.py",
        ],
        check=False,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    assert len(lines) == 3
    paths = set()
    for line in lines:
        parts = line.split()
        assert parts[0] == "100755"
        paths.add(parts[-1])
    assert paths == {
        ".githooks/pre-commit",
        ".githooks/quality_gate.py",
        "scripts/track_b1.py",
    }


def test_gitignore_covers_local_only_paths() -> None:
    """The tracked gitignore lists every required local-only path."""
    lines = {
        line.strip()
        for line in (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    required = {
        ".opencode/rules.md",
        ".opencode/project_plan.md",
        ".opencode/STATE.md",
        ".opencode/progress/",
        "opencode.json",
        "tests/implementer_tests/",
        "tests/auditor_tests/",
        "scripts/temp/",
    }
    assert required.issubset(lines)


def test_consistency_zero_allows_full_command_sequence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Mode pre-commit with consistency zero runs all five pinned commands."""
    mod, fake_root, calls = _setup_main(tmp_path, monkeypatch)
    seen = _install_consistency_stub(mod, monkeypatch, 0)
    assert mod.main(["--mode", "pre-commit"]) == 0
    assert seen == [(fake_root, "pre-commit")]
    python = sys.executable
    expected_pytest = [
        python,
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        "tests",
        "--ignore=tests/implementer_tests",
        "--ignore=tests/auditor_tests",
    ]
    assert [cmd for cmd, _cwd in calls] == [
        *_expected_prefix(fake_root),
        expected_pytest,
    ]
    assert all(cwd == fake_root for _cmd, cwd in calls)
    assert capsys.readouterr().out == "[quality_gate] all checks passed.\n"


def test_consistency_failure_beats_missing_scanner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Consistency failure returns its code even when the scanner is absent."""
    mod, fake_root, calls = _setup_main(tmp_path, monkeypatch, dirs=BASE_DIRS)
    (fake_root / "scripts" / "bad_code_scanner.py").unlink()
    seen = _install_consistency_stub(mod, monkeypatch, 1)
    assert mod.main(["--mode", "pre-commit"]) == 1
    assert seen == [(fake_root, "pre-commit")]
    assert calls == []


def test_consistency_distinct_code_beats_missing_src(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A distinctive consistency code is returned exactly, before src checks."""
    mod, fake_root, calls = _setup_main(
        tmp_path, monkeypatch, dirs=(".githooks", "scripts", "tests")
    )
    (fake_root / "src").rmdir()
    seen = _install_consistency_stub(mod, monkeypatch, 37)
    assert mod.main(["--mode", "pre-commit"]) == 37
    assert seen == [(fake_root, "pre-commit")]
    assert calls == []


def test_no_mode_never_calls_consistency(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without --mode, consistency is skipped even if it would fail."""
    mod, _fake_root, calls = _setup_main(tmp_path, monkeypatch)
    seen = _install_consistency_stub(mod, monkeypatch, 1)
    assert mod.main(["--exclude-tester-tests"]) == 0
    assert seen == []
    assert len(calls) == 5


def test_first_failure_at_command_zero_returns_exact_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Failure of the scanner command stops the gate at the first command."""
    mod, fake_root, calls = _setup_main(
        tmp_path, monkeypatch, outcomes=[13, 0, 0, 0, 0]
    )
    _install_consistency_stub(mod, monkeypatch, 0)
    assert mod.main(["--mode", "pre-commit"]) == 13
    assert len(calls) == 1
    assert calls[0][0] == _expected_prefix(fake_root)[0]
    assert calls[0][1] == fake_root


def test_first_failure_at_mypy_returns_exact_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Failure of the mypy command propagates its code and stops pytest."""
    mod, _fake_root, calls = _setup_main(
        tmp_path, monkeypatch, outcomes=[0, 0, 0, 9, 0]
    )
    assert mod.main([]) == 9
    assert len(calls) == 4
    assert calls[3][0][1:] == ["-m", "mypy", "--no-incremental", "src"]


def test_first_failure_at_pytest_last_command_returns_exact_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Failure of the final pytest command propagates its code exactly."""
    mod, fake_root, calls = _setup_main(
        tmp_path, monkeypatch, outcomes=[0, 0, 0, 0, 42]
    )
    assert mod.main([]) == 42
    assert len(calls) == 5
    python = sys.executable
    assert calls[4][0] == [
        python,
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        "tests",
        "--ignore=tests/implementer_tests",
        "--ignore=tests/auditor_tests",
    ]
    assert calls[4][1] == fake_root


@pytest.mark.parametrize(
    "argv",
    [
        ["--mode", "PRE-COMMIT"],
        ["--mode", "pre-commit "],
        ["--mode"],
        ["--unknown-gate-flag"],
    ],
)
def test_cli_parse_errors_skip_consistency_and_commands(
    argv: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unparsable CLI input exits 2 before consistency or any command run."""
    mod, _fake_root, calls = _setup_main(tmp_path, monkeypatch)
    seen = _install_consistency_stub(mod, monkeypatch, 1)
    with pytest.raises(SystemExit) as excinfo:
        mod.main(argv)
    assert excinfo.value.code == 2
    assert seen == []
    assert calls == []


def test_missing_tests_dir_returns_2_after_consistency_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Consistency zero falls through to exit 2 when tests dir is absent."""
    mod, fake_root, calls = _setup_main(
        tmp_path, monkeypatch, dirs=(".githooks", "scripts", "src")
    )
    (fake_root / "tests").rmdir()
    seen = _install_consistency_stub(mod, monkeypatch, 0)
    assert mod.main(["--mode", "pre-commit"]) == 2
    assert seen == [(fake_root, "pre-commit")]
    assert calls == []


def test_missing_src_dir_returns_2_after_consistency_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Consistency zero falls through to exit 2 when src dir is absent."""
    mod, fake_root, calls = _setup_main(
        tmp_path, monkeypatch, dirs=(".githooks", "scripts", "tests", "tests/core")
    )
    (fake_root / "src").rmdir()
    seen = _install_consistency_stub(mod, monkeypatch, 0)
    assert mod.main(["--mode", "pre-commit"]) == 2
    assert seen == [(fake_root, "pre-commit")]
    assert calls == []


def test_consistency_zero_then_missing_scanner_returns_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After consistency passes, a missing scanner exits 2 with no commands."""
    mod, fake_root, calls = _setup_main(tmp_path, monkeypatch, dirs=BASE_DIRS)
    (fake_root / "scripts" / "bad_code_scanner.py").unlink()
    seen = _install_consistency_stub(mod, monkeypatch, 0)
    assert mod.main(["--mode", "pre-commit"]) == 2
    assert seen == [(fake_root, "pre-commit")]
    assert calls == []


def test_mode_equals_form_with_hook_args_proceeds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The --mode=value form and trailing hook args reach the full sequence."""
    mod, fake_root, calls = _setup_main(tmp_path, monkeypatch)
    seen = _install_consistency_stub(mod, monkeypatch, 0)
    result = mod.main(["--mode=pre-commit", "staged-arg", "another-arg"])
    assert result == 0
    assert seen == [(fake_root, "pre-commit")]
    assert [cmd for cmd, _cwd in calls] == [
        *_expected_prefix(fake_root),
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "tests",
            "--ignore=tests/implementer_tests",
            "--ignore=tests/auditor_tests",
        ],
    ]


def test_ruff_roots_excludes_phase_src_that_is_a_file(tmp_path: Path) -> None:
    """A phase src path that is a file is excluded from ruff roots."""
    mod = load_gate()
    root = _make_plain_root(
        tmp_path,
        dirs=(
            *BASE_DIRS,
            "references/legacy/01_dtmc_baseline",
            "references/legacy/02_ctmc_kinetics/src",
        ),
        files=("references/legacy/01_dtmc_baseline/src",),
    )
    assert mod.ruff_roots(root) == [
        ".githooks",
        "scripts",
        "src",
        "tests",
        "references/legacy/02_ctmc_kinetics/src",
    ]


def test_ruff_roots_excludes_base_entry_that_is_a_file(tmp_path: Path) -> None:
    """A base root name that is a regular file is skipped, order kept."""
    mod = load_gate()
    root = _make_plain_root(
        tmp_path,
        dirs=(".githooks", "src", "tests", "references/legacy/03_gspn_concurrency/src"),
        files=("scripts",),
    )
    assert mod.ruff_roots(root) == [
        ".githooks",
        "src",
        "tests",
        "references/legacy/03_gspn_concurrency/src",
    ]


def test_ruff_roots_empty_root_returns_empty_list(tmp_path: Path) -> None:
    """An empty root yields no ruff roots at all."""
    mod = load_gate()
    root = _make_plain_root(tmp_path)
    assert mod.ruff_roots(root) == []


def test_ruff_roots_phase_ordering_sorted_after_base_with_gaps(
    tmp_path: Path,
) -> None:
    """Phase roots sort lexicographically after base roots despite gaps."""
    mod = load_gate()
    root = _make_plain_root(
        tmp_path,
        dirs=(
            "references/legacy/06_HnMM_advanced_inference/src",
            "tests",
            "references/legacy/01_dtmc_baseline/src",
            "src",
            "references/legacy/02_ctmc_kinetics",
            "references/legacy/03_gspn_concurrency/src",
            "10_fake_phase/src",
            "scripts",
            ".githooks",
            "alpha/src",
        ),
    )
    assert mod.ruff_roots(root) == [
        ".githooks",
        "scripts",
        "src",
        "tests",
        "references/legacy/01_dtmc_baseline/src",
        "references/legacy/03_gspn_concurrency/src",
        "references/legacy/06_HnMM_advanced_inference/src",
    ]


def test_ruff_roots_only_phase_src_when_no_base_dirs_present(
    tmp_path: Path,
) -> None:
    """Phase src dirs are returned even when every base dir is absent."""
    mod = load_gate()
    root = _make_plain_root(
        tmp_path,
        dirs=(
            "references/legacy/02_ctmc_kinetics/src",
            "references/legacy/01_dtmc_baseline/src",
        ),
    )
    assert mod.ruff_roots(root) == [
        "references/legacy/01_dtmc_baseline/src",
        "references/legacy/02_ctmc_kinetics/src",
    ]


def test_exclude_implementer_only_tester_present_targets_tester_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exclude-implementer with no core selects only the tester suite."""
    mod, _fake_root, calls = _setup_main(
        tmp_path, monkeypatch, dirs=("tests/tester_tests",)
    )
    assert mod.main(["--exclude-implementer-tests"]) == 0
    assert len(calls) == 5
    assert calls[-1][0] == [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        "tests/tester_tests",
    ]
    assert not any(arg.startswith("--ignore") for arg in calls[-1][0])


def test_exclude_tester_only_implementer_present_targets_it_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exclude-tester with no core selects only the implementer suite."""
    mod, _fake_root, calls = _setup_main(
        tmp_path, monkeypatch, dirs=("tests/implementer_tests",)
    )
    assert mod.main(["--exclude-tester-tests"]) == 0
    assert len(calls) == 5
    assert calls[-1][0] == [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        "tests/implementer_tests",
    ]
    assert not any(arg.startswith("--ignore") for arg in calls[-1][0])


def test_both_flags_with_tests_but_no_core_returns_2_zero_calls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both flags with tests present but no core returns 2, no calls."""
    mod, _fake_root, calls = _setup_main(
        tmp_path,
        monkeypatch,
        dirs=("tests/tester_tests", "tests/implementer_tests"),
    )
    result = mod.main(["--exclude-tester-tests", "--exclude-implementer-tests"])
    assert result == 2
    assert calls == []


def test_exclude_implementer_with_neither_core_nor_tester_returns_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exclude-implementer with no permitted suites returns 2, no calls."""
    mod, _fake_root, calls = _setup_main(
        tmp_path, monkeypatch, dirs=("tests/implementer_tests",)
    )
    assert mod.main(["--exclude-implementer-tests"]) == 2
    assert calls == []


def test_neither_flag_ignore_present_when_ignored_dirs_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Neither-flag run adds both ignores and uses fake root as cwd."""
    mod, fake_root, calls = _setup_main(tmp_path, monkeypatch, dirs=())
    assert mod.main([]) == 0
    assert len(calls) == 5
    assert calls[-1][0] == [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        "tests",
        "--ignore=tests/implementer_tests",
        "--ignore=tests/auditor_tests",
    ]
    assert all(cwd == fake_root for _cmd, cwd in calls)


def test_main_ruff_commands_exclude_phase_src_file_and_use_fake_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ruff commands in main omit a phase src file and keep fake cwd."""
    mod, fake_root, calls = _setup_main(
        tmp_path,
        monkeypatch,
        dirs=("tests/core", "references/legacy/01_dtmc_baseline/src"),
    )
    phase_file = fake_root / "references/legacy/02_ctmc_kinetics" / "src"
    phase_file.parent.mkdir(parents=True)
    phase_file.write_text("", encoding="utf-8")
    assert mod.main(["--exclude-implementer-tests"]) == 0
    assert len(calls) == 5
    roots = [
        ".githooks",
        "scripts",
        "src",
        "tests",
        "references/legacy/01_dtmc_baseline/src",
    ]
    assert calls[1][0] == [
        sys.executable,
        "-m",
        "ruff",
        "check",
        "--no-cache",
        *roots,
    ]
    assert calls[2][0] == [
        sys.executable,
        "-m",
        "ruff",
        "format",
        "--check",
        *roots,
    ]
    assert calls[3][0] == [sys.executable, "-m", "mypy", "--no-incremental", "src"]
    assert calls[-1][0][-1] == "tests/core"
    assert all(cwd == fake_root for _cmd, cwd in calls)


def test_exclude_tester_suite_path_that_is_a_file_is_filtered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A suite path that is a file, not a dir, is filtered from targets."""
    mod, fake_root, calls = _setup_main(
        tmp_path,
        monkeypatch,
        dirs=("tests/core", "tests/implementer_tests"),
    )
    suite_file = fake_root / "tests" / "implementer_tests"
    suite_file.rmdir()
    suite_file.write_text("", encoding="utf-8")
    assert mod.main(["--exclude-tester-tests"]) == 0
    assert len(calls) == 5
    assert calls[-1][0] == [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        "tests/core",
    ]


def test_git_name_list_non_repo_tmp_dir_returns_none(tmp_path: Path) -> None:
    """Git listing in a non-repository directory returns None."""
    mod = load_gate()
    plain = tmp_path / "plain_dir"
    plain.mkdir()
    result = mod.git_name_list(plain, ["ls-files", "-z", "--", ".gitignore"])
    assert result is None


def test_git_name_list_real_repo_shapes_match_and_no_match() -> None:
    """Real repo match lists .gitignore; no-match pathspec lists empty."""
    mod = load_gate()
    matched = mod.git_name_list(REPO_ROOT, ["ls-files", "-z", "--", ".gitignore"])
    assert isinstance(matched, list)
    assert ".gitignore" in matched
    assert "" not in matched
    assert all(isinstance(entry, str) and entry for entry in matched)
    unmatched = mod.git_name_list(
        REPO_ROOT, ["ls-files", "-z", "--", "no_such_path_9f3ac71e.txt"]
    )
    assert unmatched is not None
    assert isinstance(unmatched, list)
    assert unmatched == []


def test_empty_ls_files_returns_empty_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An empty git listing yields an empty kept list, never None."""
    mod = load_gate()
    root = tmp_path / "repo"
    seen = _install_git_stub(mod, monkeypatch, {tuple(LS_ARGS): []})
    assert mod.untracked_python_files(root) == []
    assert seen == [(root, LS_ARGS)]


def test_scripts_temp_directory_variants_excluded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bare and nested scripts/temp entries are filtered out."""
    mod = load_gate()
    names = ["scripts/temp", "scripts/temp/", "scripts/temp/deep/x.py"]
    _install_git_stub(mod, monkeypatch, {tuple(LS_ARGS): names})
    assert mod.untracked_python_files(tmp_path / "repo") == []


def test_scripts_prefix_lookalikes_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the exact scripts/temp prefix is excluded."""
    mod = load_gate()
    names = [
        "scripts/tempfile/x.py",
        "scripts/temp_x.py",
        "scripts/temp.py",
        "temp/x.py",
        "src/scripts/temp/x.py",
    ]
    _install_git_stub(mod, monkeypatch, {tuple(LS_ARGS): names})
    assert mod.untracked_python_files(tmp_path / "repo") == names


def test_case_sensitive_exact_matches_keep_mixed_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Filter comparisons are exact, so mixed-case names survive."""
    mod = load_gate()
    names = [
        "Scripts/Temp/x.py",
        "scripts/TEMP/x.py",
        "BAD_CODE_SCANNER.py",
        "Bad_Code_Scanner.py",
    ]
    _install_git_stub(mod, monkeypatch, {tuple(LS_ARGS): names})
    assert mod.untracked_python_files(tmp_path / "repo") == names


def test_bad_code_scanner_only_exact_root_name_excluded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Scanner filtering matches only the exact root file name."""
    mod = load_gate()
    names = ["bad_code_scanner.py", "scripts/bad_code_scanner.py"]
    _install_git_stub(mod, monkeypatch, {tuple(LS_ARGS): names})
    result = mod.untracked_python_files(tmp_path / "repo")
    assert result == ["scripts/bad_code_scanner.py"]


def test_venv_and_pycache_parts_excluded_at_any_depth(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Any path part equal to a banned directory name excludes the file."""
    mod = load_gate()
    names = [
        "__pycache__/x.py",
        "a/b/__pycache__/c.py",
        ".venv/x.py",
        "src/.venv/x.py",
        "pkg/venv/y.py",
        "a/.venv/b/c.py",
    ]
    _install_git_stub(mod, monkeypatch, {tuple(LS_ARGS): names})
    assert mod.untracked_python_files(tmp_path / "repo") == []


def test_banned_names_require_exact_path_part(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Substring lookalikes of banned names are kept."""
    mod = load_gate()
    names = ["myvenv.py", ".venv.py", "x__pycache__.py", "pycache.py", "src/venv.py"]
    _install_git_stub(mod, monkeypatch, {tuple(LS_ARGS): names})
    assert mod.untracked_python_files(tmp_path / "repo") == names


def test_mixed_separators_filter_but_keep_original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Backslashes normalize for filtering; kept names stay original."""
    mod = load_gate()
    names = [
        "scripts\\temp/x.py",
        "scripts/temp\\x.py",
        "src\\new.py",
        "a\\b\\__pycache__\\c.py",
    ]
    _install_git_stub(mod, monkeypatch, {tuple(LS_ARGS): names})
    assert mod.untracked_python_files(tmp_path / "repo") == ["src\\new.py"]


def test_order_preserved_with_interleaved_exclusions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Kept names preserve input order despite excluded entries."""
    mod = load_gate()
    names = ["src/b.py", "bad_code_scanner.py", "src/a.py", ".venv/x.py", "src/c.py"]
    _install_git_stub(mod, monkeypatch, {tuple(LS_ARGS): names})
    result = mod.untracked_python_files(tmp_path / "repo")
    assert result == ["src/b.py", "src/a.py", "src/c.py"]


def test_check_clean_diff_all_filtered_returns_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Untracked names that are all excluded still pass the gate."""
    mod = load_gate()
    root = tmp_path / "repo"
    names = [
        "bad_code_scanner.py",
        "scripts/temp/x.py",
        "x/__pycache__/y.py",
        "pkg/.venv/z.py",
    ]
    mapping = {tuple(DIFF_ARGS): [], tuple(LS_ARGS): names}
    seen = _install_git_stub(mod, monkeypatch, mapping)
    assert mod.check_tree_consistency(root, "pre-commit") == 0
    assert seen == [(root, DIFF_ARGS), (root, LS_ARGS)]
