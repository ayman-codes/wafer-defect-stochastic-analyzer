# Project Plan — Wafer Defect Stochastic Analyzer (Master, Orchestrator-Owned)

Kept-verbatim evidence (read on demand, never edited): `scout_report.md` (Stage-1 ground truth, 2026-12-24), `.opencode/refine_wafer-defect-stochastic-analyzer.md` (prior backlog). This file is the live synthesis: domain facts reconciled against the scout, stage order, and the improvements list the Orchestrator searches/brainstorms per stage.

## Mission & Domain Facts (scout-verified)
- Problem: two sources feed one tester logging only timestamps + OK/Defect; identify the defective source statistically.
- Params (consistent): S0 OK 0.90, S1 OK 0.95; DTMC P=[[0.6,0.4],[0.3,0.7]]; CTMC rates 1/2, 1/3; GSPN rates 1/7, 1/10 (steady 7/17, 10/17); hazard normals S0 N(150,25), S1 N(120,20).
- Deps: `02→01 dtmc`, `03→02 ctmc`, `05→dtmc+hmm_solver`, `06→proxel/features/classifier`; `04` standalone. No package — 13 `sys.path.insert` hacks (`scout_report.md` §3).
- Honesty notes: Phase-03 is a 2-state CTMC re-parameterisation (no Petri-net reachability generation in code). Phase-06 emissions are identical for both sources (`06.../src/proxel.py:49-52`) and its cache key ignores trace content (`:220-245`) — bug-hunter targets, not yet confirmed defects.
- Baseline: 21 tests pass offline (system Python 3.14.3); ruff 73 errors; mypy 1 error (`05.../hmm_solver.py:57`); 84 explanatory `#` lines.

## Track-B1 Reserved (never fix in cleanup/migration — 1:1 algorithms only)
- W-A1 `05_hmm_inference`: raw-probability Forward/Viterbi/Beam underflow, no FB posterior API, no validation.
- W-A2 `02_ctmc_kinetics/src/ctmc.py:51` Euler `P=I+Q·dt` (not uniformization); `01_dtmc_baseline/src/dtmc.py:57,102` ergodicity only reported, steady-state fallbacks return `None`.
- Permitted pre-B1 touch: type annotation at `hmm_solver.py:57` only.

## Stage Order (one stage at a time)
### Stage 1 — Hygiene + hook activation
Delete `04.../src/tempCodeRunnerFile.py`; zero `#` comments (84 → docstrings); ruff 73 → 0; `ruff format`; mypy annotation `hmm_solver.py:57`; remove dup `__main__` `simulator.py:401-403`; drop unused imports (`02/main.py:1`, `03/main.py:1-2`, `06/proxel.py:7`). Then `git config core.hooksPath .githooks` and prove gate green. Exit: gate passes, 21 tests still pass, no B1 algorithm change.
### Stage 2 — W-A3 migration (1:1)
Root `pyproject.toml` (Python 3.12, `pip install -e .` / `uv sync` into `.venv`), package `src/wafer_stochastic/`: `dtmc`, `ctmc`, `hmm_solver`, `proxel_sim` (04 API), `hnmm_proxel` (06 log-space API — never unify), `features`, `classifier`, `physics`/`hazard`, `engine` as applicable. Migrate 21 tests → `tests/core/` (imports via `wafer_stochastic`, no `sys.path` hacks). Thin re-export shims stay in `01..06/src/` so `cd <phase> && python src/main.py` works unchanged. Central CI: one workflow, Python 3.12, `pytest tests/`. Delete per-phase `requirements.txt` + temporary `0*` rules in `opencode.json` in the same stage. Install deps into `.venv` (3.12.13) here.
### Stage 3+ — Benchmark tracks & public surface (Orchestrator brainstorms/searches each)
W-A1 log-space HMM + posteriors/validation vs goldens; W-A2 true uniformization (tol 1e-9) + ergodicity raises; README gallery from existing phase PNGs; per-phase `results.md` outputs (CTMC error, HMM posteriors on protocols, XGBoost CV mean); plots (CTMC transient curves, HMM underflow before/after, per-protocol P(Source1), hazard curves, feature snapshots ≤200 KB); `CONTRIBUTING.md`; data provenance paragraph; GSPN honest labelling; licence decision (plain MIT vs academic restriction — human picks one); delete tracked bloat decisions (PDF 2.98 MB, JPG 1.32 MB, generated CSVs) + `.gitignore` data-scope fix; bug-hunter candidates list in `scout_report.md` §8.

## Skills (6 installed untouched 2026-12-24, user-approved subset; routing in `AGENTS.md` §7)
Searched via skills.sh mapped to tasks for *installable stochastic library that beats hmmlearn*. Installed: `writing-plans` (orchestrator, once-only for core plan), `python-project-structure` (implementer only), `test-driven-development`, `systematic-debugging`, `verification-before-completion`, `python-performance-optimization` (implementer, benchmark stages) — all audits Pass×3 at search. User-removed: `research`, `python-testing-patterns`. Rejected: `brainstorming`, `python-packaging`, `requesting-code-review` (Snyk Fail), `implement` (Warn + commit conflict). Post-install inspection: no credential/network exfiltration found; one benign `printenv IDENTITY` presence-check in systematic-debugging (value never printed; shell rules deny the pattern anyway).
**Gaps (no proven skill):** stochastic-math correctness (→ `.reference/` papers + goldens) · code review (→ tester-a blindness) · docs writing.

## Doc Hygiene (Orchestrator retro after Stage-1 pass — not now)
Single-file discipline: **Plan** = this file only (no per-stage plan files; `writing-plans` once) · **STATE.md** = sole live truth + tree · **rules.md** = sole rulebook · **phase_contract + ToDos** = ephemeral `progress/` per stage. `AGENTS.md` stays the short charter pointing into rules/STATE (prune any restated rule at retro). Kept-verbatim trio (`scout_report.md`×2 + refine) deleted only after W-A3 supersedes them (trigger in `rules.md` §1b).
