# STATE — Live Operational Truth (Updated 2026-12-24)

## 1. Current Objective
- **Active Stage:** Bootstrap (multi-agent workflow setup) — committed in this commit; push pending user approval
- **Last Verified Commit:** `3a209ff` (2026-12-24; fast-forwarded after index repair, README-only)
- **Blocking Issues:** Hooks installed but **not activated** until Stage-1 hygiene clears the gate. `.venv` deps not yet installed (W-A3 stage). Licence decision pending (human). Skills: 6 user-approved installed untouched in `.opencode/skills/` (routing `AGENTS.md` §7).

## 2. Device & Environment Status
- Windows workstation, repo `C:\Code\wafer-defect-stochastic-analyzer`, native Windows Git (HTTPS), OpenCode v2.6.7, `gh` not on PATH.
- System Python 3.14.3 (`C:\Python314\python.exe`): numpy 2.5.5, scipy 1.17.1, pytest 9.1.1, pandas 3.0.6, matplotlib 3.10.8, networkx 3.7, scikit-learn 1.8.0, ruff 0.17.4, mypy 2.4.1; xgboost missing.
- `.venv`: CPython 3.12.13 created via `uv venv --python 3.12` (pip module absent — uv-managed; broken `venv/` deleted).
- `local-scout` model `brilliance-local/qwen4-35b-a3b` verified in global config; MCPs inherited (no local MCP block).

## 3. Active Stage Closeout
- Bootstrap files created (uncommitted, awaiting approval): `AGENTS.md`, `opencode.json`, `.opencode/{rules.md,STATE.md,project_plan.md}`, `.githooks/{quality_gate.py,pre-commit,pre-push}`, `tests/{conftest.py,core/.gitkeep,implementer_tests/.gitkeep,tester_tests/.gitkeep,fixtures/.gitkeep}` (note: `tests/core/` populated only by W-A3 migration), `.opencode/progress/synced.md` (gitignored), `.reference/` (gitignored, empty).
- Deleted in bootstrap: `.opencode/agent-todo.md`, `.opencode/Project_context.md` (reconciled here + `project_plan.md`), `.opencode/template/` (consumed), corrupted `venv/`.
- Kept verbatim (not edited, not deleted): `scout_report.md`, `.opencode/scout_report.md`, `.opencode/refine_wafer-defect-stochastic-analyzer.md`.
- Git: index repaired (`git reset --mixed HEAD`, never `--hard`), fast-forwarded `c7397e9..3a209ff`. No commit/push made.

## 4. Verified Artifacts & Validity Ledger
| Artifact / Milestone | Verification Command | Git SHA | Result | Date |
|---|---|---|---|---|
| Scout baseline (21 tests) | `PYTHONDONTWRITEBYTECODE=1 python -m pytest -q --tb=short -p no:cacheprovider` (system 3.14.3) | `c7397e9` | 21 passed, 0.76s, exit 0 | 2026-12-24 |
| Git index repair + ff | `git reset --mixed HEAD` + `git pull --ff-only origin master` | `3a209ff` | exit 0; tree clean except untracked `.opencode/`, `scout_report.md` | 2026-12-24 |
| Bootstrap config | `python -m json.tool opencode.json` + AST parse of `.githooks/quality_gate.py`, `tests/conftest.py` | `3a209ff` + uncommitted bootstrap | see `progress/synced.md` receipt | 2026-12-24 |

## Repository structure
> Maintained by Implementer (must be included in every `todo_implementer.md` by Orchestrator). Tree format with a brief description of every tracked file so agents do not grep/glob unnecessarily. Omit caches, `.reference/`, weights, secrets, `.venv/`. Kept-verbatim local docs (`scout_report.md` ×2, `.opencode/refine_*.md`) are gitignored/untracked — listed last, not tracked.

```text
.
├── AGENTS.md                              # Multi-agent workflow charter (roles, boundaries, gates)
├── opencode.json                          # OpenCode V2 agent permissions (orchestrator/implementer/tester-a/b/local-scout)
├── README.md                              # Project overview, verified examples, per-phase Quick Start
├── LICENSE                                # Custom portfolio licence + anti-plagiarism (decision pending)
├── .gitignore                             # Exclusions: venv/caches, .opencode temps, .reference/, progress/
├── system_description.png                 # Architecture diagram: two sources -> tester
├── .githooks/                             # Quality gate (installed, NOT activated until Stage-1 hygiene passes)
│   ├── quality_gate.py                    # Zero-#-comment scan, bad patterns, ruff, mypy, pytest
│   ├── pre-commit                         # Hook entrypoint -> quality_gate.py (python, fallback python3)
│   └── pre-push                           # Hook entrypoint -> quality_gate.py
├── .opencode/
│   ├── project_plan.md                    # Master plan: domain facts, stage order, improvements backlog, skills proposal
│   ├── rules.md                           # Binding operational/hygiene/domain rules
│   ├── STATE.md                           # This file: live truth + verified ledger + tree
│   ├── skills/                            # 6 approved skills untouched: writing-plans, python-project-structure, test-driven-development, systematic-debugging, verification-before-completion, python-performance-optimization
│   └── progress/                          # Gitignored handoffs: phase_contract, todo_*, synced (local only)
├── tests/                                 # Root test layout (W-A3 migrates 21 core tests into core/)
│   ├── conftest.py                        # Shared pytest config (root)
│   ├── core/.gitkeep                      # Migrated tracked suites land here in W-A3
│   ├── implementer_tests/.gitkeep         # implementer_test_<task>.py suites
│   ├── tester_tests/.gitkeep              # tester_test_<task>.py suites (code-blind)
│   └── fixtures/.gitkeep                  # Shared fixtures
├── 01_dtmc_baseline/                      # Phase 1 DTMC [TRACK-B1-RESERVED]
│   ├── src/dtmc.py                        # DTMC engine: validate, transient, steady-state (power/direct/auto)
│   ├── src/main.py                        # Q1-Q6 + 100K unseeded MCMC verification (__main__)
│   ├── src/simulator.py                   # Tkinter neon MCMC visualizer GUI (403 lines, dup __main__ block)
│   ├── tests/test_dtmc.py                 # 4 tests: init/invalid/transient/steady-state
│   ├── README.md                          # Phase-1 docs
│   ├── requirements.txt                   # Frozen env pins
│   └── dtmc_description.jpg               # Phase-1 description image (1.3 MB)
├── 02_ctmc_kinetics/                      # Phase 2 CTMC [TRACK-B1-RESERVED]
│   ├── src/ctmc.py                        # CTMC engine: validate Q, discretize P=I+Q*dt, expm analytical
│   ├── src/main.py                        # dt convergence sweep vs analytical t=8 (__main__)
│   ├── src/vizualizer.py                  # NetworkX rate diagram (sic spelling)
│   ├── tests/test_ctmc.py                 # 5 tests: init/invalid Q/discretize/analytical
│   ├── README.md                          # Phase-2 docs
│   └── requirements.txt                   # Frozen env pins
├── 03_gspn_concurrency/                   # Phase 3 GSPN-inspired CTMC bridge
│   ├── src/main.py                        # Rates 1/7,1/10 -> CTMC throughput sweep (__main__)
│   ├── src/visualizer.py                  # Hardcoded ERG diagram, plt.show()
│   ├── tests/test_gspn.py                 # 1 test: steady-state 7/17 + throughput (imports CTMC only)
│   ├── README.md                          # Phase-3 docs
│   ├── requirements.txt                   # Frozen env pins (pandas/numpy imported unused in main)
│   ├── Reachability_Graph.png             # ERG figure
│   ├── structure.png                      # Structure figure
│   └── Assignment 3. Diagrams & CTMC Generator matrix.pdf  # Assignment PDF (2.98 MB)
├── 04_proxel_state_exploration/           # Phase 4 Proxel Race-Age simulation
│   ├── src/proxel.py                      # Proxel(age_vector, probability) + ProxelTree prune/merge -> package proxel_sim
│   ├── src/physics.py                     # NormalHazard hazard rate f/(1-F)
│   ├── src/engine.py                      # ProxelEngine midpoint-hazard step (3 child types)
│   ├── src/main.py                        # 3600s sweep over dt {20,10,5,2} (__main__, exits 0 always)
│   ├── src/tempCodeRunnerFile.py          # IDE scratch, undefined logging (Stage-1 delete)
│   ├── tests/test_proxel.py               # 3 tests: sorting/pruning/merging
│   ├── README.md                          # Phase-4 docs
│   ├── requirements.txt                   # Loose ranges
│   └── Reachability_Graph.png             # Reachability figure
├── 05_hmm_inference/                      # Phase 5 HMM [TRACK-B1-RESERVED]
│   ├── src/hmm_solver.py                  # HMMSolver raw-probability Forward/Viterbi/Beam (no validation)
│   ├── src/main.py                        # 2^3 exhaustive search + transient/equilibrium demos (__main__)
│   ├── tests/test_hmm.py                  # 4 tests: forward/viterbi/beam/dimensionality (T=3 only)
│   ├── README.md                          # Phase-5 docs
│   ├── requirements.txt                   # Frozen env pins
│   └── HMM_RG.png                         # Reachability figure
└── 06_HnMM_advanced_inference/            # Phase 6 HnMM teacher-student + XGBoost
    ├── src/proxel.py                      # Log-space ProxelSimulation labelling -> package hnmm_proxel
    ├── src/features.py                    # FeatureEngineer lag/rolling features per Original_File
    ├── src/classifier.py                  # XGBoostStudentModel 5-fold CV (needs xgboost import)
    ├── src/main.py                        # Pipeline: label->features->CV, cwd-relative data/ (__main__)
    ├── tests/test_features.py             # 4 tests: dimensionality/lags/rolling/missing-key
    ├── README.md                          # Phase-6 docs
    ├── requirements.txt                   # Loose ranges incl. xgboost>=2
    ├── RG.png                             # Reachability figure
    └── data/                              # Tracked traces + generated CSVs (provenance undocumented)
        ├── protocol1.txt                  # Time/Result trace (~3.1 KB)
        ├── protocol2.txt                  # Time/Result trace (~3.1 KB)
        ├── protocol3.txt                  # Time/Result trace (~3.1 KB)
        ├── protocol4.txt                  # Time/Result trace (~3.1 KB)
        ├── protocol5.txt                  # Time/Result trace (31.8 KB)
        ├── labeled_dataset_combined.csv   # Generated labelled output (2099 lines)
        └── labeled_dataset_with_features.csv  # Generated featured output

# -- Kept verbatim, untracked/gitignored (not part of tracked tree) --
# scout_report.md, .opencode/scout_report.md            # Stage-1 scout evidence (unchanged)
# .opencode/refine_wafer-defect-stochastic-analyzer.md  # Refine backlog (unchanged)
# .venv/, 06.../cache/, .vscode/                        # Local env/caches (ignored)
```
