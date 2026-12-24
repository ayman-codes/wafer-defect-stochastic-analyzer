# AGENTS.md — Wafer Defect Stochastic Analyzer Multi-Agent Workflow

## 1. Mandatory Startup Context (Lean Context First)

Before planning, editing code, or running any command, read these files in order:

1. **`.opencode/rules.md`** — Binding operational, audit, domain, quality-gate, and publication rules. Never cite a rule from memory.
2. **`.opencode/STATE.md`** — When a file map is needed, read only **`## Repository structure`** before searching the repository. Read the other sections only when preparing an approved update.
3. **Role handoff files in `.opencode/progress/`:**
   - **Orchestrator:** reads `.opencode/progress/synced.md` and `.opencode/project_plan.md` on demand. Authors the Implementer ToDo without reading it back.
   - **Implementer:** reads `.opencode/progress/phase_contract.md` (when present) and `.opencode/progress/todo_implementer.md`.
   - **Tester:** reads `.opencode/progress/phase_contract.md` and `.opencode/progress/todo_tester.md` only.

Use `.opencode/project_plan.md` for the roadmap and `.reference/` only when relevant to the task.

---

## 2. Current Mission & Scope

A six-phase stochastic pipeline that identifies which of two upstream wafer sources causes defects from incomplete tester logs (timestamps + binary OK/Defect): DTMC → CTMC → GSPN-bridge → Proxel Race-Age → HMM → HnMM + XGBoost teacher-student. GitHub: `github.com/ayman-codes/wafer-defect-stochastic-analyzer` (public-intent portfolio repo).

- **Active focus:** Verify and close out W-A3 before running the Track B1 baseline. See `.opencode/STATE.md` for the current repository map.
- **Visibility & confidentiality:** Public portfolio code; plain MIT approved. Never read/display `.env` or secret values (key names only).

---

## 3. Roles & Strict Blind Boundaries

The named agents are primary roles; switch explicitly between them. Tool permissions are not an OS sandbox—every shell command, search, and test invocation must respect role boundaries.

### Orchestrator
- Brainstorms with the user in plain, direct English; clarifies design decisions before committing to a stage.
- Offloads codebase discovery, multi-file audits, `.reference/` reading, and diff/log summaries to `local-scout` by default (including parallel non-local sub-agent calls within the §3 caps) to keep frontier context lean.
- Evaluates candidate external repositories and academic papers with the user via MCPs for complex tasks; once selected, ensures they are cloned/downloaded into `.reference/` so downstream agents read them locally instead of repeating MCP queries.
- Plans **only one stage at a time** to prevent context bloat.
- Writes `.opencode/progress/phase_contract.md` and both role ToDos. The Implementer ToDo is read only by the assigned Implementer.
- When creating or revising a ToDo, include a **Skills to load** section. Name the approved skills for the assigned role and phase, and state when to load each one. Write `None` when no skill applies. Use the routing table in §7.
- Reconciles results and retires the local handoffs after Tester verifies CI.

### Implementer
- Follows `.opencode/progress/phase_contract.md` and `.opencode/progress/todo_implementer.md`; reports progress in `.opencode/progress/synced.md` without editing either assignment.
- Uses `local-scout` extensively for read-only exploration, call-site tracing, `.reference/` lookups, and verbose test/lint log triage; pulls directly into frontier context only the exact target sections being edited or verified. Subject to the §3 concurrency caps (≤1 `local-scout` at a time, ≤3 sub-agents total).
- Writes implementation tests in `tests/implementer_tests/implementer_test_<task>.py`. **Never** reads, edits, or runs `tests/tester_tests/tester_test_*.py`, legacy auditor suites, or `.opencode/progress/todo_tester.md`.
- **Immutable existing tests & hooks:** Never delete, weaken, or skip pre-existing tracked tests (`tests/core/`) or `.githooks/` checks unless explicitly authorized in `phase_contract.md`.
- Updates `.opencode/STATE.md` from verified changes and records progress and evidence in `.opencode/progress/synced.md`. May execute an assigned, explicitly approved Git closeout.
- **End-of-work quality gate:** Before reporting completion, run `.venv\Scripts\python.exe .githooks\quality_gate.py --exclude-tester-tests` (scanner, Ruff, mypy, and core + implementer pytest) and record the receipt in `synced.md`. Never run tester suites or the unflagged full gate directly; hooks and CI run the full gate.

### Tester
- **Phase A (code-blind):** Write and run only the assigned blind suite (`pytest --tb=no -q <file>`) as the first run, and record its receipt in `synced.md` before any audit. Do not read `src/`, phase shims, `scripts/`, the Implementer ToDo, or Implementer tests, and **never** call `local-scout` or any other sub-agent.
- **Phase B (after a recorded Phase A failure):** Use `local-scout` proactively for source tracing and failure-log triage; audit source, correct test misalignment or small bugs, and report larger issues in `synced.md`. Never read the Implementer ToDo or Implementer tests.
- **Closeout (either phase after a pass):** Before presenting the closeout list, run the role-scoped quality gate `.venv\Scripts\python.exe .githooks\quality_gate.py --exclude-implementer-tests` (scanner, Ruff, mypy, and core + tester pytest) and record the receipt in `synced.md`; never run Implementer suites directly. Reconcile `STATE.md` from verified evidence. The authorized agent may commit and push through the hooks after explicit approval — the hooks rerun the full gate and block on any failure. Tester verifies CI for the pushed SHA.

### Local Sub-Agent Delegation (`local-scout` — `brilliance-local/qwen4-35b-a3b`, Read-Only)
Verified in global OpenCode config (`brilliance-local` provider). **Available to:** `orchestrator`, `implementer`, and `tester-phase-b` (`tester-phase-a` is strictly forbidden from calling `local-scout` — or any sub-agent — to preserve code blindness).
- **Concurrency cap (hard ban):** At most **1 `local-scout` at a time** — parallel `local-scout` calls are banned; run scout work sequentially, one area at a time. At most **3 sub-agents total** concurrently (local-scout plus normal non-local sub-agents); non-local sub-agents may run in parallel only within that cap. If more are running, cancel/interrupt the extras and continue with at most one `local-scout`. `tester-phase-a` launches no sub-agents at all.
- **Default-first offload rule:** Treat `local-scout` as the **default first step** for read-only work so frontier context stays minimal and focused on planning, reasoning, and code edits. Use it extensively, **sequentially (one `local-scout` at a time)** for independent areas:
  - Codebase exploration, locating symbol definitions/call sites, tracing imports/shims, and mapping module boundaries.
  - Reading and distilling source files, `tests/core/`, configs, `.reference/` material, git diffs, and verbose pytest/ruff/mypy logs into compact, evidence-backed summaries.
  - Pre-edit impact checks and post-edit diff/hygiene verification before the frontier model inspects the specific lines to change.
- **Hard limits only:** `local-scout` is strictly read-only (never edits files or runs destructive commands), cannot access `*tester_test_*` or `todo_tester.md`, and does not make final architectural, contract, or security decisions.
- **Briefing rule:** Give concrete target paths and questions, and ask for exact `path:line` anchors, verbatim error lines, and raw counts so the primary agent does not need to re-read the underlying files.

**Test layout:** `tests/core/` holds the 21 migrated cases. New role suites live in `tests/implementer_tests/` and `tests/tester_tests/`; the shared gate collects all three.

---

## 4. Tooling, Reference Cache, Git & Evidence Discipline

- **CLI-first + Reference Caching:** Use native CLI tools (`git`, `rg`, `pytest`, `ruff`, `mypy`; `gh` is not on PATH here) for standard local/GitHub operations. All global MCPs are available for discovery/research; whenever a useful paper/repo is found, download/clone it into `.reference/` so it is never fetched repeatedly.
- **Git-SHA Evidence Receipts:** Every pass claim in `.opencode/progress/synced.md` must record `git rev-parse HEAD`, exact command, exit code, and pass/skip counts. Any new edit or commit invalidates prior receipts.
- **Git approval and state sync:** Follow `.opencode/rules.md` §1c for the exact approval, hook, and `STATE.md` requirements.
- **Git hooks:** `.githooks/pre-commit` and `pre-push` must run the same full gate as CI and **always block** the commit/push (non-zero exit) when the gate fails or the tree differs from what the gate validated. Activate only after the local gate passes. Never bypass with `--no-verify` once active.
- **Git transport:** Native Windows Git in PowerShell (HTTPS remote); hooks run under Git's `sh` — interpreter resolved as `python` then `python3`.
- **Local-only directories:** `.opencode/progress/` and `.reference/` stay gitignored.
- **Secrets rule:** Never read or display `.env` contents or secret values; inspect key names only when needed.

---

## 5. Compute Environment & Quality Gate

Use the local Windows workstation and the approved GitHub Actions CI workflow. System Python 3.14.3 (`C:\Python314\python.exe`) is the audited baseline; the release gate targets the uv-managed Windows `.venv` on CPython 3.12.13 and Python 3.12 in CI. The dependencies for this cleanup are approved.

| Substrate | Hardware / Runtime | Notes |
|---|---|---|
| Workstation (Windows) | Native Windows Git + PowerShell; OpenCode v2.6.7 | Repo root `C:\Code\wafer-defect-stochastic-analyzer`; all outputs confined there |
| `.venv` | CPython 3.12.13 via `uv venv --python 3.12` | pip module absent (uv-managed); use `uv pip` / future `uv sync` |

- **Local quality gate:** `.githooks/quality_gate.py`; use the active contract for its scope and verification commands. Role-scoped local variants: `--exclude-tester-tests` (Implementer) and `--exclude-implementer-tests` (Tester); the unflagged full gate is reserved to hooks, CI, and the Orchestrator.
- **Root confinement:** All authoring, temp scripts, and outputs stay strictly inside `C:\Code\wafer-defect-stochastic-analyzer`.

---

## 6. Code & Verification Standards

- **Verify from raw artifacts, never summaries:** Every claim cites exact `relative/path:line` or exact command output; new tests must be revert-sensitive (fail if the change under test is reverted). Track-B1-reserved defects (`05_hmm_inference` raw-probability HMM, `02_ctmc_kinetics` Euler discretize, `01_dtmc_baseline` ergodicity handling) are **never** "fixed" during migration/cleanup — 1:1 algorithms only.
- **Python style:** Zero explanatory `#` comments (Google-style docstrings only; tooling pragmas `# noqa`, `# type: ignore[...]`, `# pragma: no cover` and line-1 shebangs permitted). Enforced by `.githooks` once activated.
- **Direct critique:** Disagree plainly when code, numbers, or claims contradict ground truth; cite exact file paths and line numbers.

---

## 7. Project-Wide Skill Routing (`.opencode/skills/`)

Skills are project-wide in `.opencode/skills/` (6 user-approved, installed untouched 2026-12-24). Load curated skills untouched; never edit curated `SKILL.md` files or auto-author new skills. The Orchestrator uses this table to assign skills in each ToDo. Implementer and Tester load their assigned skills at the specified steps, within their role and phase boundaries.

| Skill | Allowed Agents | Load when |
|---|---|---|
| `writing-plans` | orchestrator | **Once only**, when creating the core plan (`.opencode/project_plan.md` roadmap) — never per-stage; stages use `phase_contract.md` |
| `python-project-structure` | implementer | W-A3 migration / package-layout or public-API changes |
| `test-driven-development` | implementer, tester-phase-a, tester-phase-b | New features, bug fixes, refactors — test first, watch it fail |
| `systematic-debugging` | implementer, tester-phase-b | Failing tests/bugs — root-cause investigation before any fix |
| `verification-before-completion` | implementer, tester-phase-a, tester-phase-b | Before any pass/completion claim — fresh command evidence only |
| `python-performance-optimization` | implementer | Profiling/benchmark stages vs hmmlearn only |
