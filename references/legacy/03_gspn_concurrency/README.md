# Phase 3: GSPN-Inspired CTMC Bridge

## Objective
Model the quality tester with a GSPN-inspired CTMC bridge to evaluate concurrent state behaviors and token distribution. The bridge connects an Extended Reachability Graph (ERG) description to a CTMC solve for steady-state throughput and place probabilities. It is not a full GSPN execution engine.

<center><img src="Reachability_Graph.png" alt="Phase 3 reachability graph" width="450" height="250">
 </center>
<br>
<br>


<center><img src="structure.png" alt="Phase 3 structure diagram" width="450" height="250"> </center>

## Architectural Mapping
* **Places:** $P = \{P_{S0}, P_{S1}\}$
* **Initial Marking ($M_0$):** $(1, 0)$
* **State Space:** $\{S_0, S_1\}$



## Transition Kinetics
* **$S_0 \rightarrow S_1$:** Rate = $1/7 \approx 0.1429$
* **$S_1 \rightarrow S_0$:** Rate = $1/10 = 0.1000$
* **Production (Self-Loop):** Rate = $1.0$

## Generator Matrix ($Q$)
$$Q = \begin{bmatrix} -0.1429 & 0.1429 \\ 0.1000 & -0.1000 \end{bmatrix}$$

## Execution Logic
* **`main.py`**: Bridges the CTMC engine from Phase 2. Computes the steady-state distribution across varying uniformization deltas ($\Delta t \in \{2.0, 1.0, 0.5, 0.25, 0.1\}$). Calculates throughput metrics utilizing the formula: $Throughput(t) = \pi(Enabling State) \times Rate(t)$.

## Deployment
Install the root package once from the repository root (see the root Quick Start), then run:

```bash
python 03_gspn_concurrency/src/main.py
python -m pytest tests/core/test_gspn.py
```