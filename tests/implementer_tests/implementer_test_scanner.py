"""Implementer tests for the deterministic bad-code scanner CLI."""

import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCANNER = REPO_ROOT / "scripts" / "bad_code_scanner.py"


def make_repo(tmp_path, files):
    """Create a git repository fixture with the given relative files."""
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(
        ["git", "config", "user.email", "probe@example.com"], cwd=repo, check=True
    )
    subprocess.run(["git", "config", "user.name", "Probe"], cwd=repo, check=True)
    for relative, content in files.items():
        path = repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    return repo


def run_scanner(repo):
    """Run the scanner CLI against a repository fixture."""
    return subprocess.run(
        [sys.executable, str(SCANNER), "--repo", str(repo)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_blocking_findings_exit_one_and_redact_secrets(tmp_path):
    """Comments, debugger calls, bare excepts and secrets block with redaction."""
    marker_value = "supersecretvalue123456"
    source = (
        "# a disallowed comment\n"
        "def probe():\n"
        "    breakpoint()\n"
        "    try:\n"
        "        pass\n"
        "    except:\n"
        "        pass\n"
        f"    password = '{marker_value}'\n"
        "    return 1\n"
    )
    repo = make_repo(tmp_path, {"src/bad.py": source})
    result = run_scanner(repo)
    assert result.returncode == 1
    assert "src/bad.py:1:" in result.stdout
    assert "COMMENT" in result.stdout
    assert "DEBUGGER" in result.stdout
    assert "BARE_EXCEPT" in result.stdout
    assert "HARDCODED_CREDENTIAL" in result.stdout
    assert marker_value not in result.stdout
    assert marker_value not in result.stderr


def test_string_and_docstring_lookalikes_are_benign(tmp_path):
    """Credential-looking text inside strings and docstrings is not code."""
    source = (
        '"""Mentions breakpoint() and except: and password = \'do-not-flag\'."""\n'
        "\n"
        "note = \"breakpoint() except: password = 'also-not-code'\"\n"
        "token_count = 3\n"
        "password = ''\n"
        "\n"
        "def probe():\n"
        "    return note\n"
    )
    repo = make_repo(tmp_path, {"src/clean.py": source})
    result = run_scanner(repo)
    assert result.returncode == 0, result.stdout + result.stderr


def test_advisory_only_findings_do_not_block(tmp_path):
    """Advisory dead-code signals are reported without failing the scan."""
    source = "import os\n\n\ndef probe():\n    return 1\n"
    repo = make_repo(tmp_path, {"src/advisory.py": source})
    result = run_scanner(repo)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "advisory" in result.stdout


def test_conflict_marker_blocks(tmp_path):
    """An unresolved conflict marker line is a blocking finding."""
    source = "value = 1\n<<<<<<< HEAD\nvalue = 2\n"
    repo = make_repo(tmp_path, {"src/conflict.py": source})
    result = run_scanner(repo)
    assert result.returncode == 1
    assert "CONFLICT_MARKER" in result.stdout


def test_secret_like_filename_blocks_without_reading(tmp_path):
    """A tracked secret-like filename blocks and its contents stay unprinted."""
    marker_content = "LEAKED_SECRET_CONTENT_98765"
    repo = make_repo(
        tmp_path,
        {
            ".env": f"API_KEY={marker_content}\n",
            "src/clean.py": "def probe():\n    return 1\n",
        },
    )
    result = run_scanner(repo)
    assert result.returncode == 1
    assert "SECRET_FILENAME" in result.stdout
    assert marker_content not in result.stdout
    assert marker_content not in result.stderr


def test_parse_failure_is_explicit_blocker(tmp_path):
    """An unparseable Python file is an explicit blocker, not a crash."""
    repo = make_repo(tmp_path, {"src/broken.py": "def broken(:\n    pass\n"})
    result = run_scanner(repo)
    assert result.returncode == 1
    assert "PARSE_ERROR" in result.stdout
    assert "Traceback" not in result.stdout + result.stderr


def test_paths_with_spaces_and_unicode(tmp_path):
    """Inventory handles spaces and Unicode in relative paths."""
    repo = make_repo(
        tmp_path, {"dir with spaces/filé bad.py": "value = 1  # comment\n"}
    )
    result = run_scanner(repo)
    assert result.returncode == 1
    assert "filé bad.py" in result.stdout


def test_untracked_nonignored_python_file_is_scanned(tmp_path):
    """A new nonignored Python file is scanned even before it is staged."""
    repo = make_repo(tmp_path, {"src/clean.py": "def probe():\n    return 1\n"})
    (repo / "src" / "new_bad.py").write_text("value = 1  # comment\n", encoding="utf-8")
    result = run_scanner(repo)
    assert result.returncode == 1
    assert "new_bad.py" in result.stdout


def test_root_reference_file_is_excluded(tmp_path):
    """The untracked root bad_code_scanner.py reference is never scanned."""
    repo = make_repo(
        tmp_path,
        {
            "bad_code_scanner.py": "value = 1  # reference comment\n",
            "src/clean.py": "def probe():\n    return 1\n",
        },
    )
    result = run_scanner(repo)
    assert result.returncode == 0, result.stdout + result.stderr


def test_missing_repository_is_configuration_failure(tmp_path):
    """A nonexistent --repo path exits with scanner failure code 2."""
    result = run_scanner(tmp_path / "does-not-exist")
    assert result.returncode == 2


@pytest.mark.parametrize("placeholder", [True])
def test_scanner_script_exists(placeholder):
    """The scanner CLI required by the contract is present."""
    assert SCANNER.is_file()
