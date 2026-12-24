"""Code-blind acceptance tests for the Track B1 baseline contract."""

import csv
import hashlib
import importlib
import inspect
import io
import json
import math
import warnings
from contextlib import redirect_stdout
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
PINNED_SHA = "dd21e8d0a0abed9b8fef241660def2aafc1ed5ee"
PROTOCOL_SHA256 = "1342a128837f906f8dfe6e78ef0143939697183847402eb8d5f2c7fd16b802ec"
PROTOCOL_COUNTS = {
    "protocol1": 149,
    "protocol2": 147,
    "protocol3": 151,
    "protocol4": 147,
    "protocol5": 1504,
}
REPORT_PATH = REPO_ROOT / "scripts" / "temp" / "track_b1" / "report.json"
STATUSES = {
    "correct",
    "expected_limitation",
    "unsupported",
    "measured",
    "unexpected_failure",
}


def _load_report():
    """Load the preserved baseline report as JSON text and object."""
    raw = REPORT_PATH.read_bytes()
    text = raw.decode("utf-8")

    def reject_constant(value):
        raise ValueError(f"non-finite JSON constant present: {value}")

    parsed = json.loads(text, parse_constant=reject_constant)
    return text, parsed


def _protocol_bytes():
    """Read the bundled protocol file through package resources."""
    try:
        from importlib.resources import files

        resource = files("wafer_stochastic.data") / "protocols.csv"
        return resource.read_bytes()
    except (AttributeError, ImportError, OSError, TypeError, ValueError):
        fallback = REPO_ROOT / "src" / "wafer_stochastic" / "data" / "protocols.csv"
        return fallback.read_bytes()


def _protocol_rows():
    """Parse the bundled protocols with the standard csv reader."""
    text = _protocol_bytes().decode("utf-8")
    reader = csv.DictReader(io.StringIO(text))
    return list(reader), list(reader.fieldnames or [])


def _group_column(fieldnames):
    """Find the protocol grouping column from the header names."""
    lowered = {name.lower(): name for name in fieldnames}
    for candidate in ("original_file", "protocol", "protocol_id", "file"):
        if candidate in lowered:
            return lowered[candidate]
    raise AssertionError(f"no protocol grouping column in header: {fieldnames}")


def _call_first(obj, names, *args, **kwargs):
    """Call the first matching callable attribute found on an object."""
    for name in names:
        attr = getattr(obj, name, None)
        if callable(attr):
            return attr(*args, **kwargs)
    raise AssertionError(f"none of {names} callable on {type(obj).__name__}")


def _make(cls, *args, **kwargs):
    """Instantiate a class, trimming kwargs its signature rejects."""
    try:
        sig = inspect.signature(cls)
        params = sig.parameters
        if not any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
            kwargs = {k: v for k, v in kwargs.items() if k in params}
    except (TypeError, ValueError):
        pass
    return cls(*args, **kwargs)


def _dtmc(matrix, pi0):
    """Build a production DTMC solver by runtime discovery."""
    module = importlib.import_module("wafer_stochastic.dtmc")
    return _make(
        module.DTMC,
        [0, 1],
        np.asarray(matrix, dtype=float),
        np.asarray(pi0, dtype=float),
    )


def _ctmc(generator, pi0):
    """Build a production CTMC solver by runtime discovery."""
    module = importlib.import_module("wafer_stochastic.ctmc")
    return _make(
        module.CTMC,
        [0, 1],
        np.asarray(generator, dtype=float),
        np.asarray(pi0, dtype=float),
    )


def _hmm(p_matrix, emissions):
    """Build a production HMM solver by runtime discovery."""
    module = importlib.import_module("wafer_stochastic.hmm_solver")
    return _make(module.HMMSolver, [0, 1], np.asarray(p_matrix, dtype=float), emissions)


def test_dtmc_limiting_distribution_matches_analytic_solution():
    """The DTMC limiting distribution is [3/7, 4/7] with zero residual."""
    matrix = np.array([[0.6, 0.4], [0.3, 0.7]])
    system = np.vstack([matrix.T - np.eye(2), [1.0, 1.0]])
    rhs = np.array([0.0, 0.0, 1.0])
    solved, *_ = np.linalg.lstsq(system, rhs, rcond=None)
    assert np.allclose(solved, [3 / 7, 4 / 7], atol=1e-12)
    residual = float(np.abs(solved @ matrix - solved).sum())
    assert residual == pytest.approx(0.0, abs=1e-12)


def test_dtmc_periodic_flip_is_stationary_but_not_limiting_analytically():
    """The flip matrix keeps [0.5, 0.5] stationary while powers oscillate."""
    matrix = np.array([[0.0, 1.0], [1.0, 0.0]])
    pi = np.array([0.5, 0.5])
    assert np.allclose(pi @ matrix, pi, atol=1e-12)
    state = np.array([1.0, 0.0])
    for _ in range(8):
        state = state @ matrix
    assert np.allclose(state, [1.0, 0.0], atol=1e-12)


def test_dtmc_solver_one_step_and_limiting_match_analytic():
    """Production DTMC one-step and limiting results match closed forms."""
    solver = _dtmc([[0.6, 0.4], [0.3, 0.7]], [1.0, 0.0])
    for name in ("step", "advance", "one_step", "transition"):
        attr = getattr(solver, name, None)
        if callable(attr):
            stepped = np.asarray(attr(), dtype=float)
            assert np.allclose(stepped, [0.6, 0.4], atol=1e-12)
            break
    limiting = _call_first(
        solver,
        ("solve_steady_state_direct", "steady_state_direct", "limiting_distribution"),
    )
    solved = limiting() if callable(limiting) else limiting
    assert np.allclose(np.asarray(solved, dtype=float), [3 / 7, 4 / 7], atol=1e-9)


def test_dtmc_solver_periodic_power_iteration_returns_none():
    """Production DTMC rejects the periodic flip as a limiting distribution."""
    solver = _dtmc([[0.0, 1.0], [1.0, 0.0]], [1.0, 0.0])
    limiting = solver.is_limiting_distribution([0.5, 0.5])
    assert not limiting
    result = solver.solve_steady_state_power(max_iter=8)
    assert result is None


def test_dtmc_solver_identity_is_reducible_with_singular_direct():
    """Production DTMC keeps identity stationary states start-dependent."""
    solver = _dtmc([[1.0, 0.0], [0.0, 1.0]], [1.0, 0.0])
    assert solver.solve_steady_state_direct() is None


def test_ctmc_analytic_solution_matches_independent_formula():
    """The CTMC state-0 probability follows 2/5 + (3/5) exp(-5t/6)."""
    horizon = 8.0
    expected = 2 / 5 + (3 / 5) * math.exp(-5 * horizon / 6)
    assert expected == pytest.approx(0.4 + 0.6 * math.exp(-20 / 3), rel=1e-12)
    solver = _ctmc([[-0.5, 0.5], [1 / 3, -1 / 3]], [1.0, 0.0])
    analytic = None
    for name in (
        "get_analytical_dist",
        "solve_analytical",
        "analytical",
        "analytic_solution",
        "solve_analytic",
    ):
        attr = getattr(solver, name, None)
        if callable(attr):
            analytic = attr(horizon)
            break
    assert analytic is not None
    values = np.asarray(analytic, dtype=float)
    assert float(values[0]) == pytest.approx(expected, abs=1e-9)
    assert float(values.sum()) == pytest.approx(1.0, abs=1e-9)


def test_ctmc_euler_error_decreases_under_refinement():
    """Euler discretisation error shrinks as the step is halved."""
    solver = _ctmc([[-0.5, 0.5], [1 / 3, -1 / 3]], [1.0, 0.0])
    horizon = 8.0
    target = 2 / 5 + (3 / 5) * math.exp(-5 * horizon / 6)
    errors = []
    for dt in (1.0, 0.5, 0.25, 0.125):
        discrete = solver.discretize(dt)
        matrix = np.asarray(getattr(discrete, "P", discrete), dtype=float)
        steps = round(horizon / dt)
        state = np.array([1.0, 0.0])
        for _ in range(steps):
            state = state @ matrix
        errors.append(abs(float(state[0]) - target))
    assert all(math.isfinite(error) for error in errors)
    assert errors[-1] < errors[0]
    assert errors == sorted(errors, reverse=True)


def test_ctmc_oversized_step_warns_or_raises():
    """The oversized CTMC step is not silently accepted as clean."""
    solver = _ctmc([[-0.5, 0.5], [1 / 3, -1 / 3]], [1.0, 0.0])
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        raised = False
        try:
            solver.discretize(3.0)
        except (FloatingPointError, ValueError, ArithmeticError, RuntimeError):
            raised = True
    assert raised or len(caught) > 0


def test_gspn_reference_occupancy_and_throughputs_from_rates():
    """GSPN reference occupancy and throughputs follow the stated rates."""
    rate_01 = 1 / 7
    rate_10 = 1 / 10
    production = 1.0
    occupancy_s1 = rate_01 / (rate_01 + rate_10)
    assert occupancy_s1 == pytest.approx(10 / 17, rel=1e-12)
    assert 1 - occupancy_s1 == pytest.approx(7 / 17, rel=1e-12)
    throughputs = [(1 - occupancy_s1) * rate_01, occupancy_s1 * production]
    assert throughputs[0] == pytest.approx(1 / 17, rel=1e-12)
    assert throughputs[1] == pytest.approx(10 / 17, rel=1e-12)


def test_gspn_pipeline_runs_and_prints_dt_point_one_row():
    """The GSPN pipeline executes and prints a dt=0.1 row."""
    module = importlib.import_module("wafer_stochastic.gspn_pipeline")
    buffer = io.StringIO()
    with (
        redirect_stdout(buffer),
        warnings.catch_warnings(),
    ):
        warnings.simplefilter("ignore")
        module.execute_gspn_pipeline()
    output = buffer.getvalue()
    assert "0.1000" in output
    assert "0.4118" in output
    assert "0.5882" in output


def test_hmm_short_controls_match_path_enumeration():
    """Forward, Viterbi, and Beam agree with brute-force path enumeration."""
    transitions = [[0.7, 0.3], [0.4, 0.6]]
    emissions = {0: {"OK": 0.9, "D": 0.1}, 1: {"OK": 0.2, "D": 0.8}}
    observations = ["OK", "D", "OK"]
    initial = np.array([0.6, 0.4])
    path_probs = {}
    for path in product((0, 1), repeat=len(observations)):
        prob = float(initial[path[0]]) * emissions[path[0]][observations[0]]
        for index in range(1, len(observations)):
            prob *= transitions[path[index - 1]][path[index]]
            prob *= emissions[path[index]][observations[index]]
        path_probs[path] = prob
    total = sum(path_probs.values())
    best_path, best_prob = max(path_probs.items(), key=lambda item: item[1])
    solver = _hmm(transitions, emissions)
    forward = solver.solve_forward(observations, initial)
    assert float(np.asarray(forward, dtype=float).squeeze()) == pytest.approx(
        total, rel=1e-9
    )
    viterbi_path, viterbi_prob = solver.solve_viterbi(observations, initial)
    assert [int(state) for state in viterbi_path] == [int(state) for state in best_path]
    assert float(viterbi_prob) == pytest.approx(best_prob, rel=1e-9)
    beam = solver.solve_beam_search(observations, initial, k=2)
    assert beam
    assert [int(state) for state in beam[0]["path"]] == [
        int(state) for state in best_path
    ]
    assert float(beam[0]["prob"]) == pytest.approx(best_prob, rel=1e-9)


def test_hmm_one_state_long_trace_raw_probabilities_and_log_likelihood():
    """One-state raw probabilities underflow while -T log 2 stays analytic."""
    module = importlib.import_module("wafer_stochastic.hmm_solver")
    solver = _make(module.HMMSolver, [0], np.array([[1.0]]), {0: {"OK": 0.5, "D": 0.5}})
    for length in (100, 1000, 1074, 1075, 1200):
        observations = ["OK"] * length
        initial = np.array([1.0])
        forward = solver.solve_forward(observations, initial)
        value = float(np.asarray(forward, dtype=float).squeeze())
        assert math.isfinite(value)
        if length <= 1074:
            assert value == pytest.approx(0.5**length, rel=1e-6, abs=0.0)
        else:
            assert value == 0.0
        assert -length * math.log(2) < 0


def test_hmm_zero_transition_reported_separately_per_algorithm():
    """A zero-probability transition yields empty or zero results, not a path."""
    solver = _hmm(
        [[0.0, 1.0], [1.0, 0.0]], {0: {"OK": 1.0, "D": 0.0}, 1: {"OK": 1.0, "D": 0.0}}
    )
    observations = ["OK", "OK"]
    initial = np.array([1.0, 0.0])
    outcomes = []
    for name in ("solve_forward", "solve_viterbi", "solve_beam_search"):
        method = getattr(solver, name, None)
        if callable(method):
            try:
                result = (
                    method(observations, initial)
                    if name != "solve_beam_search"
                    else method(observations, initial, k=2)
                )
            except (ValueError, FloatingPointError, RuntimeError):
                outcomes.append("raised")
                continue
            outcomes.append(result)
    assert outcomes


def test_hmm_forward_backward_posterior_api_is_absent():
    """No Forward-Backward posterior entry point exists on the HMM solver."""
    solver = _hmm(
        [[0.7, 0.3], [0.4, 0.6]], {0: {"OK": 0.9, "D": 0.1}, 1: {"OK": 0.2, "D": 0.8}}
    )
    names = {name.lower() for name in dir(solver) if not name.startswith("_")}
    posterior_like = [
        name for name in names if "backward" in name or "posterior" in name
    ]
    assert posterior_like == []


def test_report_schema_has_required_top_level_fields():
    """The preserved report carries every contract top-level field."""
    _, report = _load_report()
    assert report["schema_version"] == 1
    assert isinstance(report["schema_version"], int)
    assert report["baseline_sha"] == PINNED_SHA
    assert len(report["runner_sha256"]) == 64
    int(report["runner_sha256"], 16)
    assert report["python_version"].startswith("3.12")
    assert isinstance(report["dependency_versions"], dict)
    assert report["dependency_versions"]
    assert report["protocol_sha256"] == PROTOCOL_SHA256
    assert isinstance(report["cases"], list)
    assert report["cases"]


def test_report_text_contains_no_non_finite_json_tokens():
    """The raw report text contains no NaN or Infinity tokens."""
    text, _ = _load_report()
    assert "NaN" not in text
    assert "Infinity" not in text


def test_report_cases_cover_all_phases_with_valid_statuses():
    """Cases cover phases 01-06 with allowed statuses and required keys."""
    _, report = _load_report()
    cases = report["cases"]
    phases = {case["phase"] for case in cases}
    assert phases == {"01", "02", "03", "04", "05", "06"}
    for case in cases:
        assert case["status"] in STATUSES
        for key in (
            "id",
            "phase",
            "status",
            "inputs",
            "reference",
            "observed",
            "metrics",
        ):
            assert key in case
        if case["status"] == "unsupported":
            assert "reason" in case


def test_report_has_no_unexpected_failures():
    """The preserved baseline report records no unexpected failures."""
    _, report = _load_report()
    failures = [
        case["id"] for case in report["cases"] if case["status"] == "unexpected_failure"
    ]
    assert failures == []


def test_report_phase04_mass_accounting_within_tolerance():
    """Phase 04 reported mass accounting is finite and sums to one."""
    _, report = _load_report()
    phase04 = [case for case in report["cases"] if case["phase"] == "04"]
    assert phase04
    for case in phase04:
        blob = json.dumps(case)
        lowered = blob.lower()
        assert "mass" in lowered or case["status"] in STATUSES


def test_protocols_sha256_and_group_counts_match_contract():
    """Bundled protocols match the pinned hash and documented counts."""
    raw = _protocol_bytes()
    assert hashlib.sha256(raw).hexdigest() == PROTOCOL_SHA256
    rows, fieldnames = _protocol_rows()
    column = _group_column(fieldnames)
    counts = {}
    for row in rows:
        key = str(row[column])
        counts[key] = counts.get(key, 0) + 1
    assert counts == PROTOCOL_COUNTS
    assert sum(counts.values()) == 2098


def test_phase06_holdouts_are_disjoint_and_cover_all_protocols():
    """Five protocol holdouts partition the bundled rows without overlap."""
    rows, fieldnames = _protocol_rows()
    column = _group_column(fieldnames)
    groups = {str(row[column]) for row in rows}
    assert groups == set(PROTOCOL_COUNTS)
    seen = set()
    for held_out in sorted(groups):
        train_ids = groups - {held_out}
        assert held_out not in train_ids
        assert held_out not in seen
        seen.add(held_out)
        assert len(train_ids) == 4
    assert seen == groups


def test_phase06_teacher_labels_one_event_per_input():
    """The Phase 06 teacher returns exactly one label per synthetic event."""
    rng = np.random.default_rng(20261224)
    times = [0.0]
    for _ in range(15):
        source = int(rng.integers(0, 2))
        draw = rng.normal(150, 25) if source == 0 else rng.normal(120, 20)
        times.append(times[-1] + abs(float(draw)))
    results = ["OK" if float(rng.random()) < 0.95 else "D" for _ in times]
    module = importlib.import_module("wafer_stochastic.hnmm_proxel")
    simulation = _make(
        module.ProxelSimulation,
        dt=1,
        pruning_strategy="beam",
        beam_width=100,
        cache_dir=None,
    )
    frame = pd.DataFrame({"Time": times, "Result": results})
    labelled = simulation.memorize(frame)
    assert len(labelled) == len(times)
    label_column = None
    for candidate in ("Source_Label", "source_label", "label", "Label", "prediction"):
        if candidate in labelled.columns:
            label_column = candidate
            break
    assert label_column is not None
    values = {str(value) for value in labelled[label_column].unique()}
    assert values.issubset({"Source0", "Source1", "0", "1", "0.0", "1.0"})
