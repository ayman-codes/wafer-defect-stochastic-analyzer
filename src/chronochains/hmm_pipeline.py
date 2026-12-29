"""Phase 05 HMM driver pipeline.

Licensed under the MIT License.
"""

import itertools

import numpy as np

from .dtmc import DTMC
from .hmm_solver import HMMSolver

__all__ = ["execute_inference", "get_most_likely_observations"]


def get_most_likely_observations(
    solver: HMMSolver, initial_pi: np.ndarray, steps: int = 3
) -> tuple[tuple, float]:
    """Search exhaustively for the most likely short observation sequence."""
    obs_options = ["OK", "Defect"]
    all_seqs = list(itertools.product(obs_options, repeat=steps))
    best_seq = None
    max_prob = -1.0
    for seq in all_seqs:
        prob = solver.solve_forward(list(seq), initial_pi)
        if prob > max_prob:
            max_prob = prob
            best_seq = seq
    assert best_seq is not None
    return best_seq, max_prob


def execute_inference():
    """Run the Phase 05 transient and equilibrium HMM demonstration."""
    states = ["Source 0", "Source 1"]
    P = [[0.6, 0.4], [0.3, 0.7]]
    emissions = {0: {"OK": 0.9, "Defect": 0.1}, 1: {"OK": 0.95, "Defect": 0.05}}
    solver = HMMSolver(states, P, emissions)
    pi_start_dtmc = [1.0, 0.0]
    dtmc_engine = DTMC(states, P, pi_start_dtmc, emissions)
    steady_state_vector = np.array(dtmc_engine.solve_steady_state_auto())
    pi_start = np.array([1.0, 0.0])
    pi_step1 = pi_start @ np.array(P)
    print("=" * 60)
    print(" ENTERPRISE HMM INFERENCE SYSTEM")
    print("=" * 60)
    seq, prob = get_most_likely_observations(solver, pi_step1)
    print(f"Optimal Observation Sequence (Transient T=3): {seq}")
    print(f"Sequence Probability: {prob:.6f}")
    p_fail_transient = solver.solve_forward(["Defect", "Defect", "Defect"], pi_step1)
    print(f"P(Defect, Defect, Defect | Transient): {p_fail_transient:.8f}")
    p_fail_steady = solver.solve_forward(
        ["Defect", "Defect", "Defect"], steady_state_vector
    )
    print(f"P(Defect, Defect, Defect | Equilibrium): {p_fail_steady:.8f}")
    path_trans, prob_trans = solver.solve_viterbi(["OK", "OK", "OK"], pi_step1)
    print(f"Viterbi Path (OK, OK, OK | Transient): {[states[i] for i in path_trans]}")
    print(f"Joint Probability: {prob_trans:.6f}")
    path_steady, prob_steady = solver.solve_viterbi(
        ["OK", "OK", "OK"], steady_state_vector
    )
    print(
        f"Viterbi Path (OK, OK, OK | Equilibrium): {[states[i] for i in path_steady]}"
    )
    print(f"Joint Probability: {prob_steady:.6f}")
    print("=" * 60)
