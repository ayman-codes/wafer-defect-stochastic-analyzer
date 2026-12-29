# AGENTS.md — Wafer Defect Stochastic Analyzer Multi-Agent Workflow

## 1. Mandatory Startup Context (Lean Context First)

Before planning, editing code, or running any command, read these files in order:

1. **`.opencode/rules.md`** — Binding operational, audit, domain, quality-gate, and publication rules. Never cite a rule from memory.
2. **`.opencode/STATE.md`** — Live operational truth, verified artifact ledger, and the tree-formatted **`## Repository structure`** map (with brief descriptions of every tracked file). Always consult `Repository structure` first; do not grep or glob across the repository unless a path is missing or verification requires it.
3. **Role handoff files in `.opencode/progress/`** — Orchestrator reads `synced.md` (and `.opencode/project_plan.md` on demand); Implementer reads `phase_contract.md` (when present) and `todo_implementer.md` (never `todo_tester.md`); Tester Phase A reads `phase_contract.md` and `todo_tester.md` (reads `synced.md` only to append its own receipts, never for interface details); Tester Phase B reads `phase_contract.md` and `todo_tester.md` and may also read `todo_implementer.md` during audit (never edits it).

*Load on demand only (never at startup):* `.opencode/project_plan.md` (Orchestrator only), `.reference/` (cloned reference repos and downloaded research papers), and historical logs.

---

## 2. Current Mission & Scope

A six-phase stochastic pipeline that identifies which of two upstream wafer sources causes defects from incomplete tester logs (timestamps + binary OK/Defect): DTMC → CTMC → GSPN-bridge → Proxel Race-Age → HMM → HnMM + XGBoost teacher-student. GitHub: `github.com/ayman-codes/wafer-defect-stochastic-analyzer` (public-intent portfolio repo). Track B1 baseline is closed; next stages are W-A1 (log-space HMM, posteriors, validation) and W-A2 (CTMC uniformization, explicit DTMC ergodicity handling) per `.opencode/project_plan.md`.

- **Planning:** `.opencode/project_plan.md` is for the Orchestrator only (read/edit denied to Implementer and Tester by permission). Implementer and Tester use the active phase contract and their own role ToDo.
- **Visibility & confidentiality:** Public portfolio code; plain MIT approved (owner approval required to change the licence). Never read/display `.env` or secret values (key names only) (see `rules.md` §2 for publication, license, and secret rules). `README.md` is strictly public user documentation and never mentions internal agent workflow (`rules.md` §2).

---

## 3. Roles & Strict Blind Boundaries

The named agents are primary roles; switch explicitly between them. Tool permissions are not an OS sandbox—every shell command, search, and test invocation must respect role boundaries.

### Orchestrator
- Brainstorms with the user in plain, direct English; clarifies design decisions before committing to a stage.
- Delegates bounded discovery, audits, reference/repo reading, raw-artifact extraction, contract/ToDo linting, CI/log summaries, and public-hygiene scans under `rules.md` §1c; validates returned evidence before editing STATE or handoffs. Subagents are an essential part of this workflow — use them concretely per the project definitions in Subagent Delegation below, not ad hoc.
- Optional post-stage validation loop (strictly optional, reserved for major or difficult changes only — never run automatically on routine stages): Not defined for routine stages. Reserved for major/difficult changes only (e.g. gate or workflow rewrites): the Orchestrator may dispatch sequential read-only `general`/`explore` validation of the exact candidate diff and gate logs, only with explicit user permission.
- Evaluates candidate external repositories and academic papers with the user via MCPs for complex tasks; once selected, ensures they are cached per `rules.md` §2.
- Plans **only one stage at a time** to prevent context bloat; follows the scientific loop in `rules.md` §4.
- Writes `.opencode/progress/phase_contract.md` plus `.opencode/progress/todo_implementer.md` and `.opencode/progress/todo_tester.md` (file roles and required contents per `rules.md` §1a).
- `phase_contract.md` must always be tight with the actual code: concrete requirements/stubs plus a mandatory **Interface appendix** (exact signatures/return shapes, one worked valid call, minimal real-object construction recipes, module-qualified monkeypatch targets, pinned values/formulas, semantic clarifications).
- Starts each ToDo with a `Skills` entry naming the exact skills the receiving agent should load and when, using the role and task criteria in §5. In the Tester ToDo, list Phase A skills separately from any skills to load only if Phase B begins. Write `Skills: none` when no skill applies.
- Reconciles verified results, updates `.opencode/STATE.md` (§§1–4) with user approval, and resets the handoff files per `rules.md` §1a before starting the next phase. May also execute user-approved (`override`) Git closeout per `rules.md` §1d (staging, commit, push, and CI watcher), or leave Git closeout to Tester Phase B; never edits approved `src/` or tracked tests during closeout.

### Implementer
- Follows `.opencode/progress/phase_contract.md` and `.opencode/progress/todo_implementer.md`, ticking `- [x]` only after verification.
- Uses subagents (`local-scout`, `general`, `explore`) for bounded read-only exploration, call-site tracing in `src/` and shims, reference lookups, log triage, and receipt/`Repository structure` draft checks. Subagents never edit `src/`, tests, git, or handoffs, never load skills, and are permission-denied on `tests/tester_tests/`, `tests/implementer_tests/`, `tests/auditor_tests/`, `todo_tester.md`, `todo_implementer.md`, and `project_plan.md`; Implementer never uses `test-writer`/`test-writer-local`/`auditor-helper` (permission-denied) and never delegates reading its own tests.
- Writes temporary local tests directly in `tests/implementer_tests/implementer_test_<task>.py` (deleted from disk at stage close per `rules.md` §3). On first-run pass, Implementer personally audits the test for contract fidelity and revert-sensitivity before ticking; on failure, Implementer audits and fixes. Implementer owns the final role gate and receipts. **Never** reads, edits, or runs `tests/tester_tests/tester_test_*.py`, `tests/auditor_tests/**`, legacy auditor suites, `project_plan.md`, or `.opencode/progress/todo_tester.md` (all permission-denied); never delegates source edits, test audits, or the final gate; never performs Git writes (shell permission-denied).
- Maintains the `## Repository structure` tree in `.opencode/STATE.md` per `rules.md` §1b; never edits other STATE sections.
- Runs the Implementer role-scoped gate and records Git-SHA receipts per `rules.md` §3 and §1a.

### Tester
- **When to engage:** blind testing (Phase A) runs only when `rules.md` §1a requires it (stages with executable behavior to test); documentation, license, release-checklist, and doc/config-only stages are Implementer-verified, with Git closeout done by Phase B (Git-closeout-only session) or Orchestrator per `rules.md` §1d.
- **Phase A (Code-Blind):** Writes independent `tests/tester_tests/tester_test_<task>.py` strictly from `phase_contract.md` and `todo_tester.md`. **Never** reads `src/`, `scripts/`, `README.md`, `todo_implementer.md`, `project_plan.md`, or `tests/implementer_tests/`, and **never** delegates (subagent permission-denied). May read `tests/core/` and other tracked public fixtures, and reads `synced.md` only to append its own receipts. `STATE.md` edits are permission-denied (`synced.md` edits allowed); Git writes beyond read-only `status`/`log`/`rev-parse` are permission-denied. **Refuses** any contract that lacks an Interface appendix or omits a needed interface detail, reporting back to the Orchestrator instead of guessing. Runs only selected blind tests with tracebacks/output suppressed (`pytest --tb=no -q <file>`) plus its role-scoped §3 commands. A clean first run passes Phase A, then prompts the user to switch to Phase B (or Orchestrator) for Git closeout.
- **Phase B (Audit on Failure or Closeout):** On a recorded Phase A failure, switches to audit mode as an auditor with read/write access across the codebase: may read, run, and edit `src/`, `tests/core/`, `tests/tester_tests/`, and `tests/implementer_tests/` to find and fix bugs (edits under `tests/core/` and `tests/tester_tests/` are permission-`ask`; implementer-test access is Phase-B-only for Phase B and its read-only `auditor-helper` — `test-writer`/`test-writer-local` are barred from `tests/implementer_tests/` and `tests/tester_tests/`). Phase B may read `todo_implementer.md` to cross-check Implementer work (never edits it; edit permission-denied), never reads `project_plan.md` (permission-denied), and may edit `STATE.md` only via `ask` (STATE belongs primarily to Orchestrator per `rules.md` §1b). Uses subagents for read-only source tracing and failure-log triage (`general`, `explore`, `local-scout` — actual audit, classification, fixes, verdicts, and authoritative gate receipts stay with Phase B) and `auditor-helper` (read-only: checks/reports git diffs and test/gate failures; no edits, no git writes).
- **Phase B edge-case team (mandatory on every Phase B audit or test-verification pass — after a Phase A failure, or when Phase B runs executable test verification; NOT required for a Phase B Git-closeout-only session on a docs-only stage already verified by Implementer):** dispatches a 3-subagent team of `test-writer` (frontier) and/or `test-writer-local` (local SLM), within `rules.md` §1c concurrency limits (max 1 local-model + 2 normal = 3 total), to author novel edge-case tests under `tests/auditor_tests/auditor_test_<task>.py` from `phase_contract.md`, `todo_tester.md`, and the Phase B audit brief **pasted into the prompt** (`test-writer*` are permission-denied from reading `synced.md`, `todo_implementer.md`, and `project_plan.md`). They run only scoped pytest and `ruff check` on `tests/auditor_tests/` (no `ruff format`, no git; Phase B formats after folding). Phase B audits those tests for contract fidelity and revert-sensitivity, **folds novel edge cases into its own tracked suite** `tests/tester_tests/tester_test_<task>.py` (or `tests/core/` when the contract assigns; edits `ask`-gated), and deletes `tests/auditor_tests/` test files at stage close before the final gate/commit (never committed; gitignored per `rules.md` §3). Phase B separates test misalignment from implementation bugs, fixes test alignment errors and small bugs directly, and logs major implementation bugs in `.opencode/progress/synced.md` to return to the Orchestrator → Implementer → Tester loop.
- **Hooks ownership:** Tester Phase B (auditor) owns `.githooks/` and may edit hook scripts and `.githooks/quality_gate.py` when a hook is broken or a contract assigns gate changes. Orchestrator edits `.githooks/` only via `ask`.
- Runs the Tester role-scoped gate per `rules.md` §3 and executes post-pass git closeout per `rules.md` §1d only after user `override` approval (shared with Orchestrator).

### Subagent Delegation
- **Access:** Orchestrator may delegate to `local-scout`, `general`, or `explore` (all strictly read-only). Implementer may also delegate only to `local-scout`, `general`, or `explore`. Tester Phase B may additionally delegate to `auditor-helper` and `test-writer`/`test-writer-local` (`subagent` permission for these three is allowed only for `tester-phase-b`). Tester Phase A never delegates. Respect concurrency limits in `rules.md` §1c (max 3 active: 1 local-model + 2 normal subagents).
- **Own-permissions rule (verified OpenCode behavior):** a subagent runs under its **own** `opencode.json` permissions, **not** its parent's — permissions are never inherited from the invoking role. Consequently every subagent config is constrained to **no more permissions than any role permitted to invoke it**, and never gets skills (`skill` permission denied for all subagents). Shared `local-scout`/`general`/`explore` have `edit` and `skill` denied and `read`/`shell` denied on `todo_implementer.md`, `todo_tester.md`, `project_plan.md`, and all role test suites, so they can never read `todo_tester.md` for Implementer. Never delegate a parent-forbidden search or pass evidence the parent is forbidden to read.
- **Scope:** Use `local-scout` (`brilliance-local/qwen4-35b-a3b`) for bounded read-only lookup/log review; `general` or `explore` for read-only research/discovery (strictly read-only; parent passes context in prompt); `test-writer` or `test-writer-local` for Tester Phase B edge-case test authoring (edit only `tests/auditor_tests/`, run only scoped pytest and `ruff check` there, read `phase_contract.md`/`todo_tester.md`/`src/`, never `synced.md`/`todo_implementer.md`/`project_plan.md`); and `auditor-helper` for Phase B diff/failure reporting (read/run only, `todo_implementer.md` denied). Subagents report through their session result; parent owns all edits (except `test-writer*` files, which Phase B audits and folds), audit, fixes, verdicts, receipts, and handoffs.
- **Concrete project definitions:** Orchestrator — `local-scout` (sequential, one at a time) for symbol/call-site lookup in `src/chronochains/{dtmc,ctmc,hmm_solver,engine,proxel_sim,physics,hnmm_proxel,features,classifier}.py` and legacy shims under `references/legacy/0*/src/`, verbose gate/CI log triage, and raw benchmark-artifact extraction (`data/logs/report.json` by default, or explicit `--output` path); `general`/`explore` (parallel within §1c caps) for independent per-phase module audits, `.reference/` paper/repo distillation, and contract Interface-appendix linting against real signatures (pass contract excerpts in prompt or point to allowed `phase_contract.md`). Implementer — `local-scout` sequentially for call-site tracing across `src/` + shims, `.reference/` lookups, and ruff/mypy/scanner log triage before editing; `general`/`explore` read-only for independent tracing of Phases 01–06 modules and receipt/`Repository structure` draft checks (never for `implementer_tests/` audit). Tester Phase B — mandatory edge-case team (`test-writer` + `test-writer-local`, ≤1 local-model) authoring `tests/auditor_tests/auditor_test_<task>.py` from contract + prompt audit brief (scoped pytest/`ruff check` only), `auditor-helper` for git-diff and gate-failure reports, `general`/`explore`/`local-scout` for source tracing in `src/chronochains/` and `scripts/track_b1.py` (never `todo_implementer.md` for these helpers); Phase B alone audits, folds edge cases into `tests/tester_tests/`, fixes, and owns verdicts/receipts.

---

## 4. Communication Standard

- **Direct critique:** Disagree plainly when code, numbers, or claims contradict ground truth; cite exact file paths and line numbers.

---

## 5. Project-Wide Skill Routing (`.opencode/skills/`)

Skills are project-wide in `.opencode/skills/`. Load curated skills untouched; never edit curated `SKILL.md` files or auto-author new skills. Only load a skill assigned to your role in the table below when the task matches. The rows below are decided per project and must match `opencode.json` per-agent `skill` permissions exactly. Subagents never load skills (`skill` permission denied for all subagents); the delegating primary embeds needed guidance in the prompt.

| Skill | Allowed Agents | Load when |
|---|---|---|
| `orchestrator-planning-strategy` | orchestrator | Stage planning + strategy stress-testing (pre-mortem, red team, assumption/evidence audit); only on explicit user command or explicit user permission, never automatically |
| `documentation` | orchestrator, implementer | Orchestrator: STATE/rules/project_plan write-ups, runbooks, progress logs. Implementer: README or runbook prose rework when assigned by contract |
| `experimental-design` | orchestrator | Planning benchmarks/experiments (W-A1/W-A2/B1-style): conditions, controls, paired seeds, power |
| `python-pro` | implementer, tester-phase-a, tester-phase-b | Writing/refactoring Python modules or tests, typing, mypy-strict, error handling (new modules/major refactors, not trivial edits) |
| `systematic-debugging` | implementer, tester-phase-b | Failing tests/bugs/crashes — root-cause investigation before any fix |
| `test-driven-development` | implementer, tester-phase-a, tester-phase-b | New features, bug fixes, refactors — test first, watch it fail |
| `verification-before-completion` | implementer, tester-phase-a, tester-phase-b | Before any pass/completion claim — fresh command evidence only |
| `python-project-structure` | implementer | Package-layout or public-API changes only |
| `python-performance-optimization` | implementer | Profiling/benchmark stages only |
| `code-reviewer` | tester-phase-b | Phase B audit / pre-commit diff review |

No match → proceed without loading an irrelevant skill. Subagents never load skills.
