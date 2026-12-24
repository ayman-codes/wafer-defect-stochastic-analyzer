"""Deterministic hygiene scanner for this repository.

Scans Git-tracked paths plus new nonignored project files read-only and
reports blocking hygiene findings and non-blocking advisories. Python
checks use tokenize and AST analysis so that strings and documentation
are not mistaken for code. Blocking rules cover disallowed comments,
debugger calls, bare except clauses, unresolved conflict markers,
apparent hard-coded credentials and secret-like filenames. Dead-code,
complexity and duplication signals are advisory only. Findings are
reported as ``relative/path:line: severity RULE summary`` with no raw
credential values. Exit codes are 0 for no blockers, 1 for violations
and 2 for scanner or configuration failure.

Args:
    repo: Path to the repository root to scan (defaults to cwd).
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import io
import os
import re
import subprocess
import sys
import tokenize
from dataclasses import dataclass
from pathlib import Path

ALLOWED_COMMENT_PREFIXES = ("# noqa", "# type: ignore", "# pragma: no cover")
SKIP_PARTS = {
    ".git",
    ".venv",
    "venv",
    "env",
    ".reference",
    ".opencode",
    "__pycache__",
    ".mypy_cache",
    ".ruff_cache",
    ".pytest_cache",
    ".tox",
    "node_modules",
    ".idea",
    ".vscode",
}
CONFLICT_LINE = re.compile(r"^(<{7}(?=\s|$)|={7}$|>{7}(?=\s|$))")
SECRET_NAME = re.compile(r"(password|passwd|secret|credential)", re.IGNORECASE)
SECRET_VALUE_PARTS = (
    "password",
    "passwd",
    "secret",
    "api_key",
    "apikey",
    "access_token",
    "auth_token",
    "credential",
)
CONFLICT_SUFFIXES = {".py", ".yml", ".yaml", ".toml", ".sh"}
COMPLEXITY_LIMIT = 10
MIN_CREDENTIAL_LENGTH = 8


@dataclass(frozen=True)
class Finding:
    """A single scanner finding anchored to a relative path and line."""

    path: str
    line: int
    severity: str
    rule: str
    message: str

    def render(self) -> str:
        """Render the finding in deterministic ``path:line`` form."""
        return f"{self.path}:{self.line}: {self.severity} {self.rule} {self.message}"


def is_secret_filename(name: str) -> bool:
    """Return True for filenames that must never be opened or committed."""
    lower = name.lower()
    if lower == ".env" or lower.startswith(".env."):
        return True
    if lower == "token.json":
        return True
    if "credentials" in lower and lower.endswith(".json"):
        return True
    if lower in {"id_rsa", "id_ed25519", "id_dsa"}:
        return True
    return lower.endswith((".pem", ".key"))


def is_excluded(relative: Path) -> bool:
    """Return True when a relative path is outside the scan inventory."""
    parts = relative.parts
    if any(part in SKIP_PARTS for part in parts):
        return True
    if len(parts) >= 2 and parts[0] == "scripts" and parts[1] == "temp":
        return True
    if parts and parts[0] in {"outputs", "build", "dist"}:
        return True
    return any(part.endswith(".egg-info") for part in parts)


def inventory_from_git(repo: Path) -> list[Path] | None:
    """Return tracked plus nonignored untracked paths, or None without Git."""
    try:
        result = subprocess.run(
            [
                "git",
                "-C",
                str(repo),
                "ls-files",
                "-z",
                "--cached",
                "--others",
                "--exclude-standard",
            ],
            capture_output=True,
            check=False,
        )
    except OSError:
        return None
    if result.returncode != 0:
        return None
    entries = result.stdout.decode("utf-8", errors="surrogateescape").split("\0")
    paths = [Path(entry) for entry in entries if entry]
    return sorted(set(paths), key=lambda item: item.as_posix())


def inventory_from_walk(repo: Path) -> list[Path]:
    """Return project files by walking the tree when Git is unavailable."""
    paths: list[Path] = []
    for root, dirnames, filenames in os.walk(repo):
        dirnames[:] = sorted(
            name for name in dirnames if name not in SKIP_PARTS and name != "temp"
        )
        for filename in sorted(filenames):
            candidate = Path(root) / filename
            paths.append(candidate.relative_to(repo))
    return sorted(paths, key=lambda item: item.as_posix())


def string_line_spans(text: str) -> set[int]:
    """Return line numbers covered by string tokens, if tokenizing works."""
    spans: set[int] = set()
    try:
        tokens = tokenize.generate_tokens(io.StringIO(text).readline)
        for token in tokens:
            if token.type == tokenize.STRING:
                for lineno in range(token.start[0], token.end[0] + 1):
                    spans.add(lineno)
    except (tokenize.TokenError, SyntaxError, IndentationError):
        return set()
    return spans


def comment_findings(relative: str, text: str) -> tuple[list[Finding], bool]:
    """Check comment tokens and report whether tokenizing succeeded."""
    findings: list[Finding] = []
    try:
        tokens = tokenize.generate_tokens(io.StringIO(text).readline)
        for token in tokens:
            if token.type != tokenize.COMMENT:
                continue
            stripped = token.string.strip()
            lineno = token.start[0]
            if lineno == 1 and stripped.startswith("#!"):
                continue
            if any(stripped.startswith(prefix) for prefix in ALLOWED_COMMENT_PREFIXES):
                continue
            findings.append(
                Finding(
                    path=relative,
                    line=lineno,
                    severity="blocker",
                    rule="COMMENT",
                    message="disallowed # comment",
                )
            )
    except (tokenize.TokenError, SyntaxError, IndentationError):
        return findings, False
    return findings, True


def conflict_findings(
    relative: str, text: str, string_lines: set[int]
) -> list[Finding]:
    """Report unresolved conflict markers outside string literals."""
    findings: list[Finding] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if lineno in string_lines:
            continue
        if CONFLICT_LINE.match(line):
            findings.append(
                Finding(
                    path=relative,
                    line=lineno,
                    severity="blocker",
                    rule="CONFLICT_MARKER",
                    message="unresolved merge conflict marker",
                )
            )
    return findings


def is_secretish(name: str) -> bool:
    """Return True when an identifier looks credential-bearing."""
    lower = name.lower()
    return any(part in lower for part in SECRET_VALUE_PARTS)


def credential_value(node: ast.AST) -> bool:
    """Return True for a non-empty literal string credential value."""
    return (
        isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and len(node.value) >= MIN_CREDENTIAL_LENGTH
    )


def target_names(target: ast.AST) -> list[str]:
    """Collect simple identifier names bound by an assignment target."""
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, ast.Attribute):
        return [target.attr]
    if isinstance(target, ast.Starred):
        return target_names(target.value)
    if isinstance(target, (ast.Tuple, ast.List)):
        names: list[str] = []
        for element in target.elts:
            names.extend(target_names(element))
        return names
    return []


def exported_names(tree: ast.Module) -> set[str]:
    """Collect string literals assigned to ``__all__``."""
    names: set[str] = set()
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if not any(
            isinstance(target, ast.Name) and target.id == "__all__"
            for target in node.targets
        ):
            continue
        if isinstance(node.value, (ast.List, ast.Tuple)):
            for element in node.value.elts:
                if isinstance(element, ast.Constant) and isinstance(element.value, str):
                    names.add(element.value)
    return names


def branch_count(function: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    """Count conservative branch signals inside one function."""
    branch_types = (
        ast.If,
        ast.For,
        ast.AsyncFor,
        ast.While,
        ast.ExceptHandler,
        ast.BoolOp,
        ast.IfExp,
    )
    count = 0
    for node in ast.walk(function):
        if node is function:
            continue
        if isinstance(node, branch_types):
            count += 1
        elif isinstance(node, ast.comprehension):
            count += len(node.ifs)
    return count


def ast_findings(
    relative: str,
    tree: ast.Module,
    function_hashes: dict[str, list[tuple[str, int]]],
) -> list[Finding]:
    """Run AST-based blocker and advisory checks for one Python file."""
    findings: list[Finding] = []
    used_names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    used_names |= exported_names(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            findings.append(
                Finding(
                    path=relative,
                    line=node.lineno,
                    severity="blocker",
                    rule="BARE_EXCEPT",
                    message="bare except clause",
                )
            )
        if isinstance(node, ast.Call):
            func = node.func
            debugger = isinstance(func, ast.Name) and func.id == "breakpoint"
            if isinstance(func, ast.Attribute):
                root = func.value
                root_name = root.id if isinstance(root, ast.Name) else ""
                debugger = func.attr == "set_trace" and root_name in {"pdb", "ipdb"}
            if debugger:
                findings.append(
                    Finding(
                        path=relative,
                        line=node.lineno,
                        severity="blocker",
                        rule="DEBUGGER",
                        message="leftover debugger call",
                    )
                )
            for keyword in node.keywords:
                if (
                    keyword.arg is not None
                    and is_secretish(keyword.arg)
                    and credential_value(keyword.value)
                ):
                    findings.append(
                        Finding(
                            path=relative,
                            line=keyword.lineno,
                            severity="blocker",
                            rule="HARDCODED_CREDENTIAL",
                            message="apparent hard-coded credential",
                        )
                    )
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            value = node.value
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if value is not None and credential_value(value):
                for target in targets:
                    if any(is_secretish(name) for name in target_names(target)):
                        findings.append(
                            Finding(
                                path=relative,
                                line=node.lineno,
                                severity="blocker",
                                rule="HARDCODED_CREDENTIAL",
                                message="apparent hard-coded credential",
                            )
                        )
                        break
        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values, strict=False):
                if (
                    isinstance(key, ast.Constant)
                    and isinstance(key.value, str)
                    and is_secretish(key.value)
                    and credential_value(value)
                ):
                    findings.append(
                        Finding(
                            path=relative,
                            line=key.lineno,
                            severity="blocker",
                            rule="HARDCODED_CREDENTIAL",
                            message="apparent hard-coded credential",
                        )
                    )
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            complexity = branch_count(node)
            if complexity > COMPLEXITY_LIMIT:
                findings.append(
                    Finding(
                        path=relative,
                        line=node.lineno,
                        severity="advisory",
                        rule="COMPLEXITY",
                        message=f"complexity signal {complexity} exceeds {COMPLEXITY_LIMIT}",
                    )
                )
            if len(node.body) >= 4:
                digest = hashlib.sha256(
                    ast.dump(node, include_attributes=False).encode("utf-8")
                ).hexdigest()
                function_hashes.setdefault(digest, []).append((relative, node.lineno))
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                bound = alias.asname or alias.name.split(".")[0]
                if bound not in used_names:
                    findings.append(
                        Finding(
                            path=relative,
                            line=node.lineno,
                            severity="advisory",
                            rule="DEAD_CODE",
                            message=f"unused import '{bound}'",
                        )
                    )
        if isinstance(node, ast.ImportFrom):
            if node.module == "__future__":
                continue
            for alias in node.names:
                if alias.name == "*":
                    continue
                bound = alias.asname or alias.name
                if bound not in used_names:
                    findings.append(
                        Finding(
                            path=relative,
                            line=node.lineno,
                            severity="advisory",
                            rule="DEAD_CODE",
                            message=f"unused import '{bound}'",
                        )
                    )
    return findings


def scan_python_file(
    relative_path: Path,
    absolute: Path,
    function_hashes: dict[str, list[tuple[str, int]]],
) -> list[Finding]:
    """Scan one Python file for blockers and advisories."""
    relative = relative_path.as_posix()
    try:
        text = absolute.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return [
            Finding(
                path=relative,
                line=1,
                severity="blocker",
                rule="READ_ERROR",
                message="unable to decode file as UTF-8",
            )
        ]
    except OSError:
        return [
            Finding(
                path=relative,
                line=1,
                severity="blocker",
                rule="READ_ERROR",
                message="unable to read file",
            )
        ]
    findings, tokenized = comment_findings(relative, text)
    strings = string_line_spans(text)
    findings.extend(conflict_findings(relative, text, strings))
    try:
        tree = ast.parse(text)
    except SyntaxError:
        findings.append(
            Finding(
                path=relative,
                line=1,
                severity="blocker",
                rule="PARSE_ERROR",
                message="unable to parse Python source",
            )
        )
        return findings
    if not tokenized:
        findings.append(
            Finding(
                path=relative,
                line=1,
                severity="blocker",
                rule="PARSE_ERROR",
                message="unable to tokenize Python source",
            )
        )
    findings.extend(ast_findings(relative, tree, function_hashes))
    return findings


def scan_text_file(relative_path: Path, absolute: Path) -> list[Finding]:
    """Scan a non-Python text file for conflict markers only."""
    relative = relative_path.as_posix()
    try:
        text = absolute.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    return conflict_findings(relative, text, set())


def is_conflict_target(relative: Path) -> bool:
    """Return True when conflict-marker scanning applies to a path."""
    if ".githooks" in relative.parts or ".github" in relative.parts:
        return True
    if relative.suffix.lower() in CONFLICT_SUFFIXES:
        return True
    return relative.suffix == ""


def scan_repository(repo: Path) -> list[Finding]:
    """Scan every inventoried path below a repository root."""
    repo_resolved = repo.resolve()
    inventory = inventory_from_git(repo_resolved)
    if inventory is None:
        inventory = inventory_from_walk(repo_resolved)
    findings: list[Finding] = []
    function_hashes: dict[str, list[tuple[str, int]]] = {}
    for relative in inventory:
        if is_excluded(relative) or relative.as_posix() == "bad_code_scanner.py":
            continue
        display = relative.as_posix()
        if is_secret_filename(relative.name):
            findings.append(
                Finding(
                    path=display,
                    line=1,
                    severity="blocker",
                    rule="SECRET_FILENAME",
                    message="secret-like filename must not be tracked",
                )
            )
            continue
        absolute = repo_resolved / relative
        try:
            resolved = absolute.resolve()
        except OSError:
            resolved = absolute
        if not resolved.is_relative_to(repo_resolved):
            findings.append(
                Finding(
                    path=display,
                    line=1,
                    severity="blocker",
                    rule="PATH_OUTSIDE",
                    message="path escapes the checkout",
                )
            )
            continue
        if not absolute.exists():
            findings.append(
                Finding(
                    path=display,
                    line=1,
                    severity="advisory",
                    rule="MISSING",
                    message="tracked file deleted from working tree skipped",
                )
            )
            continue
        if relative.suffix == ".py":
            findings.extend(scan_python_file(relative, absolute, function_hashes))
        elif is_conflict_target(relative):
            findings.extend(scan_text_file(relative, absolute))
    for occurrences in function_hashes.values():
        if len(occurrences) < 2:
            continue
        for path, line in occurrences:
            findings.append(
                Finding(
                    path=path,
                    line=line,
                    severity="advisory",
                    rule="DUPLICATION",
                    message="duplicate function body signal",
                )
            )
    findings.sort(key=lambda item: (item.path, item.line, item.rule, item.message))
    return findings


def main(argv: list[str] | None = None) -> int:
    """Run the scanner CLI and return its exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo",
        default=".",
        help="repository root to scan (defaults to the current directory)",
    )
    args = parser.parse_args(argv)
    repo = Path(args.repo)
    if not repo.is_dir():
        print(
            f"scanner error: repository path does not exist: {args.repo}",
            file=sys.stderr,
        )
        return 2
    findings = scan_repository(repo)
    for finding in findings:
        print(finding.render())
    if any(finding.severity == "blocker" for finding in findings):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
