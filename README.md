<div align="center">

# ⚡ Wafer Defect Stochastic Analyzer

**Stochastic inference engine for isolating hardware failures in semiconductor production lines**

[![Python 3.12+](https://img.shields.io/badge/Python-3.12+-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=flat-square)](./LICENSE)
[![Tests: pytest](https://img.shields.io/badge/Tests-pytest-0A9EDC?style=flat-square&logo=pytest&logoColor=white)](https://pytest.org)

</div>

---

## The Problem & System Architecture

A wafer production line has two upstream machines feeding a single quality tester. The tester logs high-frequency timestamps and binary states — **OK** or **Defect** — but provides no source telemetry. No barcode. No RFID. Just a stream of pass/fail verdicts.

**Which machine is poisoning the yield?**

This project answers that question by reconstructing the hidden upstream dynamics from incomplete observations alone, using six progressively richer stochastic frameworks that move from discrete transitions to continuous-time kinetics, non-exponential timing, hidden-state decoding, and a machine-learned student model.

![system_description](./images/system_description.png)

Two material flows merge at a quality gate. The engine processes this incomplete log to statistically identify the upstream machine responsible for an anomalous defect rate.

---

## The Six-Stage Pipeline

Each stage builds on the previous one. By Phase 6, the system does not just model the line — it learns a fast classifier from a probabilistic teacher.

| Stage | Canonical module(s) | Framework | What it models / computes | Baseline note or limitation |
|---|---|---|---|---|
| 01 | `chronochains.dtmc` (`DTMC`) | Discrete-Time Markov Chain | Transition-matrix validation, transient distributions via `solve_transient(t)`, power-method and direct steady-state solvers with fallback (`solve_steady_state_auto`), and a regularity / limiting-distribution check (`is_limiting_distribution`) | Periodic or reducible chains fail power convergence / regularity checks and return `None` or `False`: a periodic flip has stationary distribution `[0.5, 0.5]` but no limiting distribution, and distinct identity-chain starts stay distinct |
| 02 | `chronochains.ctmc` (`CTMC`) | Continuous-Time Markov Chain | Generator validation, forward-Euler discretization `P = I + Q·dt` via `discretize(delta_t)` (warns when `delta_t > 1 / max(|diag(Q)|)` and raises `ValueError` if resulting entries fall outside `[0, 1]`), plus exact matrix-exponential distribution `pi_0 @ expm(Q·t)` via `get_analytical_dist(time)` | CTMC uniformization is planned future work, not implemented in this baseline; the shipped discretization is forward Euler |
| 03 | `chronochains.gspn_pipeline` (`execute_gspn_pipeline`) | GSPN-inspired CTMC bridge | Switching between states with rates `1/7` and `1/10` and production rate `1`, through discretized CTMC steady states; source switching and production throughputs | Steady occupancy is `[7/17, 10/17]` (`≈ 0.4118, 0.5882` on the `dt=0.1` printed row); throughputs are `1/17` (`≈0.0588`) and `10/17` (`≈0.5882`), and `P(S1 Empty)` equals `pi_S0` |
| 04 | `chronochains.proxel_sim`, `chronochains.engine` (`ProxelEngine`), `chronochains.physics` (`NormalHazard`) | Race-Age Proxel simulation | Non-exponential inter-arrival times via probability-element (Proxel) tree expansion, merging, and probability pruning/lookahead, with Normal hazard rates | At `dt=20, 10, 5` over `200 s` the live mass plus pruning loss stays ≈ 1 (mass error ≤ `6.7e-16` in the verified baseline); oversized steps with non-finite rates (`dt=1000`) raise without partially mutating engine state. `chronochains.proxel_sim.Proxel` (Phase 04) and `chronochains.hnmm_proxel.Proxel` (Phase 06) are separate classes, not interchangeable |
| 05 | `chronochains.hmm_solver` (`HMMSolver`) | Hidden Markov Model | Forward likelihood (`solve_forward`), Viterbi decoding (`solve_viterbi`), and top-K Beam Search (`solve_beam_search`) computed in raw probability space | No Forward–Backward posterior API and no constructor stochasticity validation (finite non-stochastic matrices are accepted). Raw probabilities underflow to `0.0` at sequence length `1075` for a one-state model emitting with probability `0.5` (`1074` is still a positive subnormal). Log-space HMM with posterior inference is a planned upgrade |
| 06 | `chronochains.hnmm_proxel` (`ProxelSimulation` teacher), `chronochains.features` (`FeatureEngineer`), `chronochains.classifier` (`XGBoostStudentModel`), `chronochains.hnmm_pipeline` | Hidden non-Markovian Model + XGBoost student | A log-space-weight Proxel HnMM teacher (`dt=1`, beam/standard/lookahead pruning) assigns pseudo-labels from `Time`/`Result` with equal source emissions (`OK` 0.95, defect 0.05) and Normal clock parameters (`Source0` `mu=150, sigma=25`, `Source1` `mu=120, sigma=20`); trace features are engineered and an XGBoost student is trained and evaluated | The first-`Delta_T` convention is preserved, and teacher assignments are pseudo-targets, not ground-truth source IDs. Student evaluation uses `StratifiedKFold(n_splits=5, shuffle=True)` in `evaluate_cv`, plus whole-protocol leave-one-protocol-out evaluation in the verified baseline below |

---

## Verified Track B1 Baseline & Known Limitations

The six-stage benchmark (`scripts/track_b1.py`) pins the historical baseline algorithms and records 22 cases across all six stages:

| Stage | Cases |
|---|---|
| 01 | 1 `correct`, 2 `expected_limitation` |
| 02 | 1 `correct`, 1 `expected_limitation`, 1 `measured` |
| 03 | 1 `correct` |
| 04 | 4 `correct` |
| 05 | 6 `correct`, 2 `expected_limitation`, 1 `unsupported` |
| 06 | 2 `measured` |

In total: **13 `correct`, 5 `expected_limitation`, 3 `measured`, 1 `unsupported`, 0 `unexpected_failure`**.

**Phase 06 synthetic teacher evaluation** (seed `20261224`, five traces × 128 events from Normal `(150, 25)` Source0 and `(120, 20)` Source1 renewal clocks, `OK` probability `0.95`, with truth never fed to the teacher): overall accuracy **`0.8266`**, balanced accuracy **`0.8239`**.

**Bundled-protocol student agreement** (5 whole-protocol folds — train on 4 protocols, predict on the held-out protocol, `random_state=42`, 6 features `Delta_T`, `Is_Defect`, `Rolling_Mean_3`, `Rolling_Std_3`, `Lag_Delta_1`, `Lag_Delta_2`): mean agreement **`0.8702`** (per protocol `0.8389, 0.9116, 0.9073, 0.8435, 0.8497`). This is agreement with teacher labels, **not verified ground-truth accuracy**, because the bundled protocols contain no source IDs. The protocol dataset has 2,098 records (`149/147/151/147/1504` per group `protocol1`…`protocol5`) with SHA-256 `1342a128837f906f8dfe6e78ef0143939697183847402eb8d5f2c7fd16b802ec`.

These preserved baseline limitations — raw-probability HMM underflow, Euler step limits, and periodic/reducible DTMC fallbacks — are documented deliberately as reference baselines for upcoming numerical upgrades, rather than being hidden behind a more flattering description.

### Reproducing the baseline

The benchmark is run explicitly rather than inside ordinary pytest. It needs a clean checkout of the pinned baseline commit `dd21e8d0a0abed9b8fef241660def2aafc1ed5ee`, because the baseline algorithms are compared against that historical tree. The placeholder `<path-to-clean-baseline>` below must be replaced with a clean checkout path of your choosing.

```bash
# Create a clean detached checkout of the pinned baseline, then run from the repository root
git worktree add --detach <path-to-clean-baseline> dd21e8d0a0abed9b8fef241660def2aafc1ed5ee
.venv/Scripts/python.exe scripts/track_b1.py --baseline-root <path-to-clean-baseline>
```

`--baseline-root` is required. `--output` is optional and defaults to `data/logs/report.json`; `--phase {01,02,03,04,05,06}` optionally selects a single stage. Exit code `0` means every selected case completed with no `unexpected_failure`; `1` means the results include an `unexpected_failure`; `2` means a setup/provenance error (reported on stderr, without overwriting an existing report file). A full run takes roughly 30 seconds.

---

## Core Competency

**Algorithms & Models**
`DTMC` power/direct methods & matrix analysis · `CTMC` forward-Euler discretization `P = I + Q·dt` & matrix exponential `expm` · GSPN-inspired CTMC bridge · Race-Age Proxel & Normal hazard rates / trapezoidal rate integration · raw-probability `HMM` Forward/Viterbi/Beam · log-space weight arithmetic inside the HnMM Proxel · XGBoost + scikit-learn `StratifiedKFold` and whole-protocol validation

**Programming Languages**
`Python 3.12+`

**Libraries & Frameworks**
`NumPy` · `SciPy` (linalg, stats, special) · `pandas` · `XGBoost` · `scikit-learn` · `Matplotlib` · `NetworkX`

**Mathematical Domains**
`Stochastic Processes` · `Linear Algebra` · `Probability Theory` · `Statistical Inference` · `Machine Learning` · `Numerical Methods`

**Software Engineering**
`pytest` · `ruff` · `mypy` · dataclass-driven design · sorted-tree state management · file-based memoization · cross-module dependency architecture

---

## Quick Start

Clone the repository and install the package in editable mode with the pinned development tools:

```bash
git clone https://github.com/ayman-codes/wafer-defect-stochastic-analyzer.git
cd wafer-defect-stochastic-analyzer
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
```

The canonical package `chronochains` under `src/` is used through normal imports after installation. Legacy phase script entrypoints are run by file path from the repository root, because the folder names start with digits.

### Package API example

```python
import numpy as np
from chronochains.ctmc import CTMC
from chronochains.dtmc import DTMC
from chronochains.hmm_solver import HMMSolver

dtmc = DTMC(["Source 0", "Source 1"], [[0.6, 0.4], [0.3, 0.7]], [1.0, 0.0])
steady = dtmc.solve_steady_state_auto()

ctmc = CTMC(["Source 0", "Source 1"], [[-0.5, 0.5], [1.0 / 3.0, -1.0 / 3.0]], [1.0, 0.0])
pi_t8 = ctmc.get_analytical_dist(8.0)
p_step = ctmc.discretize(1.0).P

hmm = HMMSolver(
    ["S0", "S1"],
    [[0.6, 0.4], [0.3, 0.7]],
    {0: {"OK": 0.9, "Defect": 0.1}, 1: {"OK": 0.95, "Defect": 0.05}},
)
forward_prob = hmm.solve_forward(["Defect", "Defect", "Defect"], np.array([0.6, 0.4]))
best_path, best_prob = hmm.solve_viterbi(["OK", "OK", "OK"], np.array([0.6, 0.4]))
beams = hmm.solve_beam_search(["OK", "OK", "OK"], np.array([0.6, 0.4]), k=2)

print(np.round(steady, 6).tolist())
print(np.round(pi_t8, 6).tolist())
print(np.round(p_step, 6).tolist())
print(round(forward_prob, 7), best_path, round(best_prob, 7))
print(beams[0]["path"], round(float(beams[0]["prob"]), 7))
```

Expected printed output:

```text
[0.428571, 0.571429]
[0.400764, 0.599236]
[[0.5, 0.5], [0.333333, 0.666667]]
0.0004595 [1, 1, 1] 0.1680455
[1, 1, 1] 0.1680455
```

### Legacy script examples

Legacy phase script shims and demo assets are preserved under `references/legacy/`. Each phase has a runnable script entrypoint:

| Phase | Script |
|---|---|
| 01 DTMC baseline | `references/legacy/01_dtmc_baseline/src/main.py` |
| 02 CTMC kinetics | `references/legacy/02_ctmc_kinetics/src/main.py` |
| 03 GSPN-inspired bridge | `references/legacy/03_gspn_concurrency/src/main.py` |
| 04 Race-Age Proxel | `references/legacy/04_proxel_state_exploration/src/main.py` |
| 05 HMM inference | `references/legacy/05_hmm_inference/src/main.py` |
| 06 HnMM + XGBoost student | `references/legacy/06_HnMM_advanced_inference/src/main.py` |

```bash
# Phase 1 — DTMC baseline
python references/legacy/01_dtmc_baseline/src/main.py

# Phase 6 — HnMM capstone (XGBoost student); writes pipeline outputs to outputs/phase06/ by default
python references/legacy/06_HnMM_advanced_inference/src/main.py
```

Outputs written under `outputs/` are build artifacts and are not tracked in Git.

### Verified examples

| Phase | Check | Expected |
|---|---|---|
| 01 DTMC steady state, `P=[[0.6,0.4],[0.3,0.7]]` | Limiting distribution | `[0.428571, 0.571429]` |
| 02 CTMC analytical, `Q=[[-0.5,0.5],[1/3,-1/3]]`, t=8 | `pi0 · expm(Qt)` | `[0.400764, 0.599236]` |
| 02 CTMC Euler step, `discretize(1.0).P` | Forward-Euler `P = I + Q·dt` | `[[0.5, 0.5], [0.333333, 0.666667]]` |
| 03 GSPN throughput | Steady state; S0→S1 / production rates | `7/17, 10/17`; `0.0588, 0.5882` |
| 05 HMM forward, `[Defect, Defect, Defect]` | Sequence probability | `0.0004595` |
| 05 HMM Viterbi, `[OK, OK, OK]` | Most likely path + probability | `[1, 1, 1]`, `0.1680455` |

---

## Project Structure

```text
wafer-defect-stochastic-analyzer/
├── src/chronochains/          # Canonical package: dtmc, ctmc, hmm_solver,
│                              # proxel_sim/engine/physics, hnmm_proxel,
│                              # features/classifier, data/protocols.csv
├── references/legacy/         # Legacy phase script shims and demo assets (01-06)
│   ├── 01_dtmc_baseline/
│   ├── 02_ctmc_kinetics/
│   ├── 03_gspn_concurrency/
│   ├── 04_proxel_state_exploration/
│   ├── 05_hmm_inference/
│   └── 06_HnMM_advanced_inference/
├── images/system_description.png # Architecture diagram
├── scripts/                   # track_b1.py benchmark runner, bad_code_scanner.py hygiene scanner
├── tests/                     # Pytest suites (core and independent suites) and shared fixtures
├── .githooks/                 # Shared local quality gate and pre-commit hook
├── .github/workflows/quality.yml
├── pyproject.toml             # Package, pinned dev tools, and tool configuration
└── LICENSE                    # MIT licence
```

## Testing & Shared Quality Gate

From the repository root, the tracked suites run on a clean checkout with the verified expectation of **142 passed, 1 skipped**; the single skip is an opt-in explicit full-benchmark replay check, so a run without that opt-in is not expected to report every collected case as passed.

```bash
# Run all tracked suites
python -m pytest tests/

# Or one focused core suite, e.g. Phase 05 (HMM)
python -m pytest tests/core/test_hmm.py -v
```

The shared local quality gate runs the bad-code scanner, Ruff lint and format checks, mypy, and the full pytest suites:

```bash
python .githooks/quality_gate.py
```

To enable the local pre-commit hook for development, run `git config core.hooksPath .githooks` once per clone.

---

## Roadmap & License

Planned upgrades build on the verified baseline rather than replacing its records: log-space HMM computation with posterior inference and validation, and CTMC uniformization with explicit ergodicity handling, so that long or stiff sequences no longer depend on raw-probability arithmetic.

MIT — see [LICENSE](./LICENSE).

<div align="center">

*Built with stochastic rigor and a healthy distrust of clean yield data.*

</div>
