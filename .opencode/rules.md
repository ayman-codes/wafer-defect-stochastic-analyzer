# Rules — Wafer Defect Stochastic Analyzer (Binding)

## 1. Multi-Agent Workflow, Handoffs & Document Ownership

### 1a. Handoff Files (`.opencode/progress/`, gitignored)
- `phase_contract.md` — Orchestrator → Implementer & Tester A/B: exact public interfaces, I/O schemas, valid/invalid/edge expectations.
- `todo_implementer.md` — Orchestrator writes or replaces it; only the assigned Implementer reads it. The Orchestrator does not read or re-read it. The Implementer never edits or ticks it.
- `todo_tester.md` — Orchestrator → Tester A/B only. Implementer and `local-scout` are denied this file and all `*tester_test_*`.
- `synced.md` — the Implementer's only write target under `.opencode/progress/`. Implementer and Tester record progress, blockers, and Git-SHA evidence receipts here:
  `Git SHA` (`git rev-parse HEAD`) · `Working Tree` · exact `Command` · `Exit Code` · `Counts` (passed/failed/skipped) · `Notes/Blockers`.
- Orchestrator deletes/retires handoff files after Tester pass; stale progress never carries into a new stage.

### 1b. Document Ownership & Agent Edit Limits
- `.opencode/project_plan.md` (master plan + improvements backlog) and `.opencode/rules.md`: Orchestrator-owned; Implementer/Tester edit denied (`opencode.json`).
- `.opencode/STATE.md`: Orchestrator, Implementer, and both Tester phases may reconcile it from verified evidence. Consult only `## Repository structure` when a file map is needed; read the rest only when preparing an update.
- `AGENTS.md`, `opencode.json`, `.githooks/**`: Orchestrator-owned. The Implementer may edit the gate and its two hook launchers only where an approved contract explicitly authorizes it.
- Use `project_plan.md` for roadmap decisions, `STATE.md` for live state, and `progress/` for the active contract, ToDos, and receipts. Fold useful findings into those files; do not keep parallel scout reports, refinement plans, or handoff copies.
- Skills: 6 approved in `AGENTS.md` §7, loaded untouched only. `writing-plans` is invoked **once only** for the core plan (`project_plan.md`); per-stage planning uses `phase_contract.md` + ToDos, never re-invokes it (prevents plan-file sprawl).
- Sub-agent concurrency: at most 3 concurrent sub-agents total and at most 1 `local-scout` at a time; parallel `local-scout` calls are banned — if exceeded, cancel/interrupt the extras and continue sequentially. `tester-phase-a` launches no sub-agents. `opencode.json` grants capability (`subagent *` allow for scout-allowed roles; `local-scout` itself remains deny-all); the numeric caps are agent-enforced rules, not config-enforced limits.

### 1c. Commit & Push Approval Gate
- No commit/push without explicit user approval of: exact staged file list, ignore/untracked list, draft message. Bare "commit and push" without `override` is rejected.
- Implementer and either Tester phase have Git access for assigned, user-approved closeout. Tester retains CI verification. Never bypass hooks with `--no-verify`.
- Every approved commit includes its `.opencode/STATE.md` update in the same commit.

### 1d. Gate Completion Watcher
- Before launching an approved `git commit` or `git push`, the Tester or Orchestrator running it must arrange a completion notification for that exact command, with stdout, stderr, and exit code available. A background command with a harness completion notification is sufficient. Run commit and push separately, and inspect the pre-commit result before starting the push.
- On notification, check the hook output and report **GREEN** or **RED** to the user. Record the staged tree ID for pre-commit or the outgoing SHA for pre-push, command, exit code, gate counts when available, and the first failing stage if red in `synced.md`. A timeout, missing output, or missing hook result is **UNVERIFIED** and blocks closeout.
- After a successful push, Tester sets a CI completion watcher for the `quality` workflow run for the exact pushed SHA. On notification, verify the tested SHA and terminal conclusion, and report the CI result separately from the local hooks. A failed or unverifiable run blocks closeout.

## 2. Code & Publication Hygiene
- **Zero explanatory `#` comments** in Python (Google-style docstrings only). Permitted: line-1 shebang, `# noqa`, `# type: ignore[...]`, `# pragma: no cover`.
- One quality gate runs the repository scanner, Ruff lint and format checks, mypy, and pytest. Both Git hooks and the central CI workflow call that gate. Activate the hooks only after the full local gate passes.
- Secrets: never read/print `.env`, tokens, credentials (filenames/key names only); `opencode.json` denies `*.env*`, `*credentials*.json`, `**/token.json`.
- Reference caching: useful repos/papers go to `.reference/` (gitignored) once, read locally thereafter; no repeated MCP fetches.
- Licence: plain MIT is approved. Keep `LICENSE`, README, package metadata, and affected headers consistent.

## 3. Workspace Root Confinement & Local Quality Gate
- All authoring/outputs inside `C:\Code\wafer-defect-stochastic-analyzer` only.
- Put temporary and probe scripts and their scratch outputs in `scripts/temp/`. Never write code under `.opencode/`; `.opencode/progress/` is for Markdown handoffs and evidence receipts.
- Verification runs: `PYTHONDONTWRITEBYTECODE=1`, `pytest -p no:cacheprovider`.

## 4. Domain, Scientific & Verification Rigor
- Ground truth over summaries: exact `path:line` / command-output evidence for every claim (scout standard).
- Existing tracked tests are immutable unless `phase_contract.md` authorizes; new tests must be revert-sensitive.
- **Track B1:** preserve the reserved algorithms and interfaces in `src/wafer_stochastic/{dtmc,ctmc,hmm_solver}.py` and the legacy shims until the experiment is complete. See `project_plan.md` for the baseline.
- Keep Phase 04 `proxel_sim.Proxel` and Phase 06 `hnmm_proxel.Proxel` separate.

## 5. Reproducibility & Determinism
- Seed RNGs in new code. The legacy DTMC demo's unseeded behavior is part of the baseline.
- Record parameters + seeds wherever numbers are published (README goldens name their pinning test/artifact).

## 6. CI Stack Contract
- `.github/workflows/quality.yml` runs the shared gate on Python 3.12. Tester records the run URL, tested SHA, and successful conclusion before closeout (§1d).

## 7. Operational Compute Guardrails
- Use the local Windows workstation and the approved GitHub Actions workflow. Project interpreter target: `.venv` CPython 3.12.13 (`uv`-managed). System Python 3.14.3 is the audited baseline, not the release gate interpreter.
- Ask user before network installs/downloads, GPU/paid services, or deleting anything outside the repo root confinement.
