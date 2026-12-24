# AGENTS.md — Wafer Defect Stochastic Analyzer Multi-Agent Workflow

## 1. Mandatory Startup Context (Lean Context First)

Before planning, editing code, or running any command, read these files in order:

1. **`.opencode/rules.md`** — Binding operational, audit, domain, quality-gate, and publication rules. Never cite a rule from memory.
2. **`.opencode/STATE.md`** — Live operational truth, verified artifact ledger, and the tree-formatted **`## Repository structure`** map (with brief descriptions of every tracked file). Always consult `Repository structure` first; do not grep or glob across the repository unless a path is missing or verification requires it.
3. **Role handoff files in `.opencode/progress/`:**
   - **Orchestrator:** reads `.opencode/progress/synced.md` and `.opencode/project_plan.md` on demand.
   - **Implementer:** reads `.opencode/progress/phase_contract.md` (when present) and `.opencode/progress/todo_implementer.md`.
   - **Tester:** reads `.opencode/progress/phase_contract.md` and `.opencode/progress/todo_tester.md` only.

*Load on demand only (never at startup):* `.opencode/project_plan.md`, `.reference/` (cloned reference repos and downloaded research papers), `scout_report.md`, `.opencode/refine_wafer-defect-stochastic-analyzer.md` (kept verbatim), and historical logs.

---

## 2. Current Mission & Scope

A six-phase stochastic pipeline that identifies which of two upstream wafer sources causes defects from incomplete tester logs (timestamps + binary OK/Defect): DTMC → CTMC → GSPN-bridge → Proxel Race-Age → HMM → HnMM + XGBoost teacher-student. GitHub: `github.com/ayman-codes/wafer-defect-stochastic-analyzer` (public-intent portfolio repo).

- **Active focus:** Bootstrap complete. Next stages (one at a time, Orchestrator-planned): (1) hygiene cleanup + hook activation, (2) W-A3 migration to installable package `src/wafer_stochastic/` + root `tests/core/` + CI (1:1, Track-B1 defects untouched). See `.opencode/project_plan.md`.
- **Visibility & confidentiality:** Public portfolio code; licence story is currently contradictory (`LICENSE` vs README MIT badge vs phase-06 headers) — human decision pending in `project_plan.md`, do not pick one unilaterally. Never read/display `.env` or secret values (key names only).

---

## 3. Roles & Strict Blind Boundaries

The named agents are primary roles; switch explicitly between them. Tool permissions are not an OS sandbox—every shell command, search, and test invocation must respect role boundaries.

### Orchestrator
- Brainstorms with the user in plain, direct English; clarifies design decisions before committing to a stage.
- Evaluates candidate external repositories and academic papers with the user via MCPs for complex tasks; once selected, ensures they are cloned/downloaded into `.reference/` so downstream agents read them locally instead of repeating MCP queries.
- Plans **only one stage at a time** to prevent context bloat.
- Writes `.opencode/progress/phase_contract.md` (exact public interfaces, input/output schemas, valid/invalid/edge expectations) plus `.opencode/progress/todo_implementer.md` (always including a ToDo item to update `## Repository structure` in `.opencode/STATE.md`) and `.opencode/progress/todo_tester.md`.
- Reconciles verified results, updates `.opencode/STATE.md` (with user approval), and cleans up `.opencode/progress/` after Tester pass before starting the next phase.

### Implementer
- Follows `.opencode/progress/phase_contract.md` and `.opencode/progress/todo_implementer.md`, ticking `- [x]` only after verification.
- Writes implementation tests in `tests/implementer_tests/implementer_test_<task>.py`. **Never** reads, edits, or runs `tests/tester_tests/tester_test_*.py`, legacy auditor suites, or `.opencode/progress/todo_tester.md`.
- **Immutable existing tests & hooks:** Never delete, weaken, or skip pre-existing tracked tests or `.githooks/` checks unless explicitly authorized in `phase_contract.md`.
- **Mandatory `STATE.md` tree upkeep:** Updates **only** the `## Repository structure` tree in `.opencode/STATE.md` whenever adding, moving, or removing files/directories (tree layout with a concise description per file; omit caches, `.reference/`, weights, and secrets).
- Writes structured stage results, blockers, and Git-SHA evidence receipts into `.opencode/progress/synced.md`.

### Tester
- **Phase A (Code-Blind):** Writes independent `tests/tester_tests/tester_test_<task>.py` strictly from `phase_contract.md` and `todo_tester.md`. **Never** reads `src/`, `0*/src/`, `scripts/`, `todo_implementer.md`, or `tests/implementer_tests/`. Runs only selected blind tests with tracebacks/output suppressed (`pytest --tb=no -q <file>`). A clean first run passes Phase A.
- **Phase B (Audit on Failure):** Only after recording a Phase A failure, switches to audit mode, inspects `src/` (temporarily also `0*/src/` until W-A3 migration completes) to separate test misalignment from implementation bugs, fixes test alignment errors and small bugs directly, and logs major implementation bugs in `.opencode/progress/synced.md` to return to the Orchestrator → Implementer → Tester loop. **Still never reads `tests/implementer_tests/`.**
- **Post-Pass Git Closeout:** Once tests pass and the working tree is verified, Tester prepares the exact list of files to stage/commit, files to ignore/leave untracked, and a draft commit message for user approval. After explicit user approval, Tester executes the commit and push (guarded by `.githooks/`).

### Local Sub-Agent Delegation (`local-scout` — `brilliance-local/qwen4-35b-a3b`, Read-Only)
Verified in global OpenCode config (`brilliance-local` provider). **Available to:** `orchestrator`, `implementer`, and `tester-phase-b` (`tester-phase-a` is strictly forbidden from calling `local-scout` to preserve code blindness).
- **Encouraged when:** scanning multiple files / locating symbols / mapping boundaries; summarizing long files, `.reference/` material, git diffs, or verbose logs into compact `file:line` facts; targeted pre-checks that keep the frontier context lean.
- **Do NOT delegate when:** editing code, running destructive commands, making final architectural/security judgments, or when a single targeted read (≤150 lines) is faster.
- **Briefing rule:** Pass exact target paths/questions; require concise `file:line`-anchored output (≤120 lines).

**Test layout (mandatory, transitional):** Target layout is `tests/core/` (the 21 existing tests, migrated in W-A3), `tests/implementer_tests/`, `tests/tester_tests/`; shared helpers (`tests/conftest.py`) and `tests/fixtures/` stay at `tests/` root; subdirectory suites compute repo root as `Path(__file__).resolve().parents[2]`; `python -m pytest tests/` from repo root must collect all three directories. **Until W-A3 migration completes**, the 21 core tests remain in `0*/tests/` and `opencode.json` temporarily also allows implementer/tester-phase-b edit on `0*/src/**` + `0*/tests/**` (tester-phase-a has no read access to `src/**` or `0*/src/**`). Remove the temporary `0*` rules when W-A3 lands.

---

## 4. Tooling, Reference Cache, Git & Evidence Discipline

- **CLI-first + Reference Caching:** Use native CLI tools (`git`, `rg`, `pytest`, `ruff`, `mypy`; `gh` is not on PATH here) for standard local/GitHub operations. All global MCPs are available for discovery/research; whenever a useful paper/repo is found, download/clone it into `.reference/` so it is never fetched repeatedly.
- **Git-SHA Evidence Receipts:** Every pass claim in `.opencode/progress/synced.md` must record `git rev-parse HEAD`, exact command, exit code, and pass/skip counts. Any new edit or commit invalidates prior receipts.
- **Approval required for every commit and push:** Never commit or push without explicit user approval. Present the exact staged file list, files to ignore, and draft commit message first (reject any bare "commit and push" lacking the word `override`).
- **Git hooks:** `.githooks/pre-commit` + `pre-push` run `quality_gate.py` (zero `#` comments, bad-pattern scan, `ruff check`, `ruff format --check`, `mypy`, `pytest`). **Not yet activated** (`core.hooksPath` unset) — activate only after the hygiene stage clears the gate (ruff errors, `tempCodeRunnerFile.py`, mypy `hmm_solver.py:57` annotation). Never bypass with `--no-verify` once active.
- **Git transport:** Native Windows Git in PowerShell (HTTPS remote); hooks run under Git's `sh` — interpreter resolved as `python` then `python3`.
- **Same-commit state sync:** Every approved code/cleanup commit includes its approved `.opencode/STATE.md` update in the same commit.
- **Untracked local directories:** `.opencode/progress/` and `.reference/` stay gitignored. Kept verbatim (gitignored): `.opencode/refine_wafer-defect-stochastic-analyzer.md`, `.opencode/scout_report.md`; root `scout_report.md` also kept as-is.
- **Secrets rule:** Never read or display `.env` contents or secret values; inspect key names only when needed.

---

## 5. Compute Environment & Quality Gate

Local Windows machine only; no GPU/remote runners. System Python 3.14.3 (`C:\Python314\python.exe`) is the current verified test interpreter; project `.venv` is CPython 3.12.13 (uv-managed, created at bootstrap — project deps to be installed there during W-A3, not yet). No paid/compute-approval tier exists; ask before any install that needs network/large downloads.

| Substrate | Hardware / Runtime | Notes |
|---|---|---|
| Workstation (Windows) | Native Windows Git + PowerShell; OpenCode v2.6.7 | Repo root `C:\Code\wafer-defect-stochastic-analyzer`; all outputs confined there |
| `.venv` | CPython 3.12.13 via `uv venv --python 3.12` | pip module absent (uv-managed); use `uv pip` / future `uv sync` |

- **Local quality gate:** `.githooks/quality_gate.py` (once activated) — and, until activation, the same checks run manually: `ruff check --no-cache .`, `ruff format --check .`, `mypy` (core modules), `pytest` (per-phase `0*/tests/`, later `tests/`). Expect failures until Stage 1 hygiene clears them; record exact counts.
- **Root confinement:** All authoring, temp scripts, and outputs stay strictly inside `C:\Code\wafer-defect-stochastic-analyzer`.

---

## 6. Code & Verification Standards

- **Verify from raw artifacts, never summaries:** Every claim cites exact `relative/path:line` or exact command output; new tests must be revert-sensitive (fail if the change under test is reverted). Track-B1-reserved defects (`05_hmm_inference` raw-probability HMM, `02_ctmc_kinetics` Euler discretize, `01_dtmc_baseline` ergodicity handling) are **never** "fixed" during migration/cleanup — 1:1 algorithms only.
- **Python style:** Zero explanatory `#` comments (Google-style docstrings only; tooling pragmas `# noqa`, `# type: ignore[...]`, `# pragma: no cover` and line-1 shebangs permitted). Enforced by `.githooks` once activated.
- **Direct critique:** Disagree plainly when code, numbers, or claims contradict ground truth; cite exact file paths and line numbers.

---

## 7. Project-Wide Skill Routing (`.opencode/skills/`)

Skills are project-wide in `.opencode/skills/` (6 user-approved, installed untouched 2026-12-24). Load curated skills untouched; never edit curated `SKILL.md` files or auto-author new skills. Only load a skill assigned to your role when the task matches.

| Skill | Allowed Agents | Load when |
|---|---|---|
| `writing-plans` | orchestrator | **Once only**, when creating the core plan (`.opencode/project_plan.md` roadmap) — never per-stage; stages use `phase_contract.md` |
| `python-project-structure` | implementer | W-A3 migration / package-layout or public-API changes |
| `test-driven-development` | implementer, tester-phase-a, tester-phase-b | New features, bug fixes, refactors — test first, watch it fail |
| `systematic-debugging` | implementer, tester-phase-b | Failing tests/bugs — root-cause investigation before any fix |
| `verification-before-completion` | implementer, tester-phase-a, tester-phase-b | Before any pass/completion claim — fresh command evidence only |
| `python-performance-optimization` | implementer | Profiling/benchmark stages vs hmmlearn only |
