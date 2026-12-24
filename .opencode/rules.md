# Rules — Wafer Defect Stochastic Analyzer (Binding)

## 1. Multi-Agent Workflow, Handoffs & Document Ownership

### 1a. Handoff Files (`.opencode/progress/`, gitignored)
- `phase_contract.md` — Orchestrator → Implementer & Tester A/B: exact public interfaces, I/O schemas, valid/invalid/edge expectations.
- `todo_implementer.md` — Orchestrator → Implementer. Must always include updating `## Repository structure` in `.opencode/STATE.md`.
- `todo_tester.md` — Orchestrator → Tester A/B only. Implementer and `local-scout` are denied this file and all `*tester_test_*`.
- `synced.md` — Implementer & Tester → Orchestrator: verdicts, blockers, Git-SHA evidence receipts:
  `Git SHA` (`git rev-parse HEAD`) · `Working Tree` · exact `Command` · `Exit Code` · `Counts` (passed/failed/skipped) · `Notes/Blockers`.
- Orchestrator deletes/retires handoff files after Tester pass; stale progress never carries into a new stage.

### 1b. Document Ownership & Agent Edit Limits
- `.opencode/project_plan.md` (master plan + improvements backlog) and `.opencode/rules.md`: Orchestrator-owned; Implementer/Tester edit denied (`opencode.json`).
- `.opencode/STATE.md`: Orchestrator reconciles (user-approved); Implementer may update **only** the `## Repository structure` tree.
- `AGENTS.md`, `opencode.json`, `.githooks/**`: Orchestrator-owned (Implementer/Tester edit denied).
- Kept verbatim, never edited by any agent: `scout_report.md`, `.opencode/scout_report.md`, `.opencode/refine_wafer-defect-stochastic-analyzer.md` (evidence sources; supersede their "delete/merge" suggestions by updating STATE/project_plan instead). Deletion trigger: after W-A3 completes and this plan + STATE ledger fully supersede them, Orchestrator proposes deleting all three copies (user approval required).
- Skills: 6 approved in `AGENTS.md` §7, loaded untouched only. `writing-plans` is invoked **once only** for the core plan (`project_plan.md`); per-stage planning uses `phase_contract.md` + ToDos, never re-invokes it (prevents plan-file sprawl).
- Transitional layout until W-A3 migration completes: sources `0*/src/**`, core tests `0*/tests/**` are editable by Implementer + Tester-Phase-B only; Tester-Phase-A never reads any `src/**`.

### 1c. Commit & Push Approval Gate
- No commit/push without explicit user approval of: exact staged file list, ignore/untracked list, draft message. Bare "commit and push" without `override` is rejected.
- Tester-Phase-A prepares closeout on pass; executes only after approval. Hooks (once active) are never bypassed with `--no-verify`.
- Every approved commit includes its `.opencode/STATE.md` update in the same commit.

## 2. Code & Publication Hygiene
- **Zero explanatory `#` comments** in Python (Google-style docstrings only). Permitted: line-1 shebang, `# noqa`, `# type: ignore[...]`, `# pragma: no cover`.
- `.githooks/quality_gate.py` enforces: comment scan, bad-pattern scan (`breakpoint()`, `pdb.set_trace()`, bare `except:`, conflict markers, apparent hardcoded secrets), `ruff check`, `ruff format --check`, `mypy`, `pytest`. Activation (`git config core.hooksPath .githooks`) is deferred until Stage-1 hygiene passes it — tracked files, not yet active.
- Secrets: never read/print `.env`, tokens, credentials (filenames/key names only); `opencode.json` denies `*.env*`, `*credentials*.json`, `**/token.json`.
- Reference caching: useful repos/papers go to `.reference/` (gitignored) once, read locally thereafter; no repeated MCP fetches.
- Licence: unresolved three-way contradiction (see `project_plan.md`); no agent resolves it unilaterally.

## 3. Workspace Root Confinement & Local Quality Gate
- All authoring/outputs inside `C:\Code\wafer-defect-stochastic-analyzer` only.
- Bootstrap exception (done 2026-12-24): `git reset --mixed HEAD` + `git pull --ff-only origin master` repaired a cleared index; never `--hard`.
- Verification runs: `PYTHONDONTWRITEBYTECODE=1`, `pytest -p no:cacheprovider`.

## 4. Domain, Scientific & Verification Rigor
- Ground truth over summaries: exact `path:line` / command-output evidence for every claim (scout standard).
- Existing tracked tests are immutable unless `phase_contract.md` authorizes; new tests must be revert-sensitive.
- **Track-B1 protection:** `05_hmm_inference/src/hmm_solver.py` (raw-probability forward/Viterbi/beam), `02_ctmc_kinetics/src/ctmc.py` (`P = I + Q·dt` discretize), `01_dtmc_baseline/src/dtmc.py` (limit-distribution/steady-state fallback behavior) keep their exact algorithms through hygiene + W-A3 migration. The single permitted touch before Track B1 is a type annotation at `hmm_solver.py:57` (mypy), no logic change.
- Two Proxel APIs stay separate forever-ish: phase-04 `Proxel(age_vector, probability)` → package `proxel_sim`; phase-06 log-space `Proxel(age_0, age_1, log_probability)` → package `hnmm_proxel`. Never unify into one class.

## 5. Reproducibility & Determinism
- Seed every RNG in new code (`np.random.default_rng(seed)` preferred); existing unseeded sites are Stage-1/2 inventory (`01_dtmc_baseline/src/main.py:16,26,28`, `simulator.py:353,358`).
- Record parameters + seeds wherever numbers are published (README goldens name their pinning test/artifact).

## 6. CI Stack Contract
- None yet. W-A3 adds one central workflow: Python 3.12, `pytest tests/` (after migration), install via root `pyproject.toml`. No per-phase workflows.

## 7. Operational Compute Guardrails
- Local Windows workstation only. Project interpreter target: `.venv` CPython 3.12.13 (`uv`-managed; `uv pip`/`uv sync`, no pip module in venv). System Python 3.14.3 remains the scout-verified fallback until `.venv` deps land in W-A3.
- Ask user before network installs/downloads, GPU/paid services, or deleting anything outside the repo root confinement.
