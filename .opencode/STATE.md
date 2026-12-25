# STATE — Wafer Defect Stochastic Analyzer

## Current state

- **W-A3:** implemented and locally tested on an uncommitted candidate based on `50a0f4f`. The Python 3.12 root package, legacy shims, MIT licence, scanner, and CI workflow are in the candidate. The Git hooks are enabled locally.
- **Closeout:** Tester Phase B passed after correcting five test-alignment failures. The Ruff lint (21) and formatting findings in the Tester suite are cleared and the suite rerun green; hook activation verified locally (`.githooks`). This commit is the user-approved closeout; CI for the exact pushed SHA is verified after the push and recorded in `progress/synced.md`.
- **Next:** run Track B1 on the preserved baseline after CI. The HMM, CTMC, and DTMC parity checks match the pre-migration baseline through both import paths.
- **Track B1 (Tester verified, awaiting closeout approval):** `scripts/track_b1.py` evaluated all six phases at `dd21e8d` from the isolated snapshot `scripts/temp/track_b1/baseline` (clean; import provenance verified). 22 cases: 13 `correct`, 5 `expected_limitation`, 3 `measured`, 1 `unsupported`, 0 `unexpected_failure`. Tester Phase A (code-blind) 14 passed / 8 failed, all test-alignment suspects corrected in Phase B with no production change; blind suite 22 passed. Tester independent replay (exit 0) matches the Implementer report on every scientific field. Phase 06 synthetic teacher accuracy 0.8266 (balanced 0.8239); bundled-protocol student mean agreement 0.8702. Reports preserved locally at `scripts/temp/track_b1/report.json` and `tester_replay.json`; Tester role gate 65 passed. The committed candidate `2b1dfb0` then failed CI (run 51681400200): in a clean checkout five Tester tests required the ignored `report.json`. Tester Phase B repair (test-only) makes the suite self-contained (fresh tmp-path validator checks, explicit `TRACK_B1_REPORT_PATH` replay validation, hardened Phase 04/06 controls) — focused suite 27 passed/1 skipped, role gate 70 passed/1 skipped, fresh replay matches the archived report. Repair committed at `85ddd40` after the Orchestrator clean-copy full gate passed (125 passed), but CI run 51687721268 for that exact SHA **failed** again at the shared-gate step (47s; pre-pytest, CI-environment-specific). Closeout is not green; root cause confirmed from the CI log — ruff `EXE001` (`scripts/track_b1.py` shebang present but file not executable in the Linux checkout; invisible on Windows). Executable-bit fix committed at `33cddf4`; CI quality run 51688785195 for that exact SHA concluded **Success** (3m 1s) — Track B1 repair closeout is green. Next per roadmap: plan W-A1/W-A2.
- **Local-only rules:** `.opencode/rules.md` is gitignored, untracked, and must never be pushed.

## Environment and evidence

- Windows, uv-managed `.venv` on CPython 3.12.13 from the repo-local `.uvpython/` runtime. The root package is installed editable with its dev dependencies; the clean wheel install included the protocol data.
- Implementer (W-A3): 71 tests passed in the role-scoped gate. Tester (W-A3): 22 tests passed on the Phase B rerun and again after the Ruff cleanup. Track B1: Implementer role gate 76 passed; Tester blind suite 22 passed and Tester role gate (`--exclude-implementer-tests`) 65 passed. Track B1 repair: Tester focused suite 27 passed/1 skipped and role gate 70 passed/1 skipped. The full combined gate runs through the Git hooks on the approved commit and in CI after the push.
- Phase 06 bundles 2,098 records across five protocols; the migration was checked row for row. A local run with real XGBoost completed. See `progress/synced.md` for commands, counts, and closeout evidence.

## Repository structure

Candidate tree; generated output, environments, and scratch files are omitted.

```text
.
├── AGENTS.md                         # Role charter
├── opencode.json                     # Agent permissions
├── README.md                         # Project overview and Quick Start
├── LICENSE                           # MIT licence
├── .gitignore                        # Local and generated file exclusions
├── pyproject.toml                    # Package, dependencies and tool settings
├── system_description.png            # System overview
├── .githooks/
│   ├── pre-commit                     # Gate for the staged candidate
│   ├── pre-push                       # Gate for the outgoing candidate
│   └── quality_gate.py                # Scanner, Ruff, mypy and pytest
├── .github/workflows/quality.yml      # Shared gate on Python 3.12
├── .opencode/
│   ├── project_plan.md               # Track B1 constraints and roadmap
│   ├── rules.md                      # Binding working rules
│   ├── STATE.md                      # Current state and repository map
│   ├── skills/                       # Six approved skills and their references
│   └── progress/                     # Local contract, ToDos and receipts
├── scripts/bad_code_scanner.py        # Read-only repository scanner
├── scripts/track_b1.py                # Track B1 six-phase baseline runner
├── src/wafer_stochastic/
│   ├── __init__.py                   # Package entrypoint
│   ├── dtmc.py                       # Reserved DTMC solver
│   ├── ctmc.py                       # Reserved CTMC solver
│   ├── hmm_solver.py                 # Reserved HMM solver
│   ├── dtmc_pipeline.py              # DTMC demo and Monte Carlo check
│   ├── ctmc_pipeline.py              # CTMC convergence sweep
│   ├── gspn_pipeline.py              # GSPN-inspired throughput demo
│   ├── hmm_pipeline.py               # HMM inference demo
│   ├── proxel_sim.py                 # Phase 04 Proxel and tree
│   ├── physics.py                    # Phase 04 hazard calculation
│   ├── engine.py                     # Phase 04 race-age simulation
│   ├── proxel_pipeline.py            # Phase 04 sweep
│   ├── hnmm_proxel.py                # Phase 06 log-space teacher and cache
│   ├── features.py                   # Per-protocol student features
│   ├── classifier.py                 # XGBoost student and evaluation
│   ├── hnmm_pipeline.py              # Phase 06 data-to-CV pipeline
│   ├── visualizers.py                # CTMC and GSPN diagrams
│   └── data/
│       ├── __init__.py               # Bundled data package
│       └── protocols.csv             # Five ordered raw protocols
├── tests/
│   ├── conftest.py                   # Shared test setup
│   ├── core/test_{dtmc,ctmc,gspn,proxel,hmm,features}.py  # 21 migrated cases
│   ├── fixtures/.gitkeep             # Shared fixture directory
│   ├── implementer_tests/
│   │   ├── .gitkeep                  # Suite directory marker
│   │   └── implementer_test_{phase04_proxel,phase06_cache,phase06_pipeline,scanner}.py
│   └── tester_tests/
│       ├── .gitkeep                  # Suite directory marker
│       └── tester_test_pre_experiment.py  # Independent acceptance suite
├── 01_dtmc_baseline/
│   ├── README.md                     # Phase 01 guide
│   ├── src/{dtmc,main}.py            # Legacy solver and demo shims
│   └── src/simulator.py              # Tkinter demo
├── 02_ctmc_kinetics/
│   ├── README.md                     # Phase 02 guide
│   └── src/{ctmc,main,vizualizer}.py # Legacy solver, demo and diagram shims
├── 03_gspn_concurrency/
│   ├── README.md                     # Phase 03 guide
│   ├── src/{main,visualizer}.py      # Legacy demo and diagram shims
│   └── {Reachability_Graph,structure}.png  # Phase diagrams
├── 04_proxel_state_exploration/
│   ├── README.md                     # Phase 04 guide
│   ├── src/{engine,main,physics,proxel}.py  # Legacy Phase 04 shims
│   └── Reachability_Graph.png       # Phase diagram
├── 05_hmm_inference/
│   ├── README.md                     # Phase 05 guide
│   ├── src/{hmm_solver,main}.py      # Legacy solver and demo shims
│   └── HMM_RG.png                    # Phase diagram
└── 06_HnMM_advanced_inference/
    ├── README.md                     # Phase 06 guide
    ├── src/{classifier,features,main,proxel}.py  # Legacy Phase 06 shims
    └── RG.png                        # Phase diagram
```
