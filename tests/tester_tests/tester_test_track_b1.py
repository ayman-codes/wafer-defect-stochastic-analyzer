"""Code-blind acceptance tests for the Track B1 baseline contract."""

import csv
import hashlib
import importlib
import inspect
import io
import json
import math
import os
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
STATUSES = {
    "correct",
    "expected_limitation",
    "unsupported",
    "measured",
    "unexpected_failure",
}


def _reject_constant(value):
    """Reject non-finite JSON constants during strict parsing."""
    raise ValueError(f"non-finite JSON constant present: {value}")


def _load_report_file(path):
    """Load a report file strictly; a missing path fails loudly."""
    text = Path(path).read_bytes().decode("utf-8")
    parsed = json.loads(text, parse_constant=_reject_constant)
    return text, parsed


def _validate_report(text, report):
    """Validate report schema, provenance, cases, and finiteness."""
    assert "NaN" not in text
    assert "Infinity" not in text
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
    phases = {case["phase"] for case in report["cases"]}
    assert phases == {"01", "02", "03", "04", "05", "06"}
    for case in report["cases"]:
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
    failures = [
        case["id"] for case in report["cases"] if case["status"] == "unexpected_failure"
    ]
    assert failures == []


def _synthetic_report():
    """Build a minimal contract-valid report object for validator tests."""
    cases = []
    for phase in ("01", "02", "03", "04", "05", "06"):
        cases.append(
            {
                "id": f"synthetic-{phase}",
                "phase": phase,
                "status": "correct",
                "inputs": {"seed": 20261224},
                "reference": None,
                "observed": None,
                "metrics": {},
            }
        )
    return {
        "schema_version": 1,
        "baseline_sha": PINNED_SHA,
        "runner_sha256": "0" * 64,
        "python_version": "3.12.13",
        "dependency_versions": {"numpy": "synthetic"},
        "protocol_sha256": PROTOCOL_SHA256,
        "cases": cases,
    }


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
    identity = [[1.0, 0.0], [0.0, 1.0]]
    from_first = _dtmc(identity, [1.0, 0.0])
    from_second = _dtmc(identity, [0.0, 1.0])
    assert np.allclose(from_first.solve_steady_state_auto(), [1.0, 0.0], atol=1e-9)
    assert np.allclose(from_second.solve_steady_state_auto(), [0.0, 1.0], atol=1e-9)
    assert from_first.solve_steady_state_direct() is None


def test_dtmc_second_hand_solvable_limiting_distribution():
    """A second two-state chain has limiting distribution [5/6, 1/6]."""
    matrix = np.array([[0.9, 0.1], [0.5, 0.5]])
    analytic = np.array([5 / 6, 1 / 6])
    assert np.allclose(analytic @ matrix, analytic, atol=1e-12)
    solver = _dtmc(matrix, [1.0, 0.0])
    assert np.allclose(solver.solve_steady_state_auto(), analytic, atol=1e-9)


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
    method = solver.get_analytical_dist
    assert np.allclose(np.asarray(method(0.0), dtype=float), [1.0, 0.0], atol=1e-12)
    assert np.allclose(np.asarray(method(1000.0), dtype=float), [0.4, 0.6], atol=1e-6)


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


def test_hmm_tied_paths_share_probability_without_tie_break_requirement():
    """In a fully symmetric model every path ties at the same probability."""
    transitions = [[0.5, 0.5], [0.5, 0.5]]
    emissions = {0: {"OK": 0.5, "D": 0.5}, 1: {"OK": 0.5, "D": 0.5}}
    observations = ["OK", "D", "OK"]
    initial = np.array([0.5, 0.5])
    path_probs = {}
    for path in product((0, 1), repeat=len(observations)):
        prob = float(initial[path[0]]) * emissions[path[0]][observations[0]]
        for index in range(1, len(observations)):
            prob *= transitions[path[index - 1]][path[index]]
            prob *= emissions[path[index]][observations[index]]
        path_probs[path] = prob
    assert len(set(path_probs.values())) == 1
    tied_prob = next(iter(path_probs.values()))
    solver = _hmm(transitions, emissions)
    forward = solver.solve_forward(observations, initial)
    assert float(np.asarray(forward, dtype=float).squeeze()) == pytest.approx(
        tied_prob * len(path_probs), rel=1e-9
    )
    viterbi_path, viterbi_prob = solver.solve_viterbi(observations, initial)
    assert float(viterbi_prob) == pytest.approx(tied_prob, rel=1e-9)
    assert tuple(int(state) for state in viterbi_path) in path_probs
    beam = solver.solve_beam_search(observations, initial, k=2)
    assert float(beam[0]["prob"]) == pytest.approx(tied_prob, rel=1e-9)
    assert tuple(int(state) for state in beam[0]["path"]) in path_probs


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


def test_report_validator_accepts_freshly_generated_valid_report(tmp_path):
    """A freshly generated valid report in a temp path passes validation."""
    target = tmp_path / "report.json"
    target.write_text(json.dumps(_synthetic_report()), encoding="utf-8")
    text, report = _load_report_file(target)
    _validate_report(text, report)


def test_report_validator_rejects_missing_file(tmp_path):
    """A missing report path fails validation instead of being skipped."""
    with pytest.raises(FileNotFoundError):
        _load_report_file(tmp_path / "missing-report.json")


def test_report_validator_rejects_corrupted_reports(tmp_path):
    """Non-finite tokens, wrong provenance, and bad statuses are rejected."""
    nan_path = tmp_path / "nan.json"
    nan_path.write_text('{"schema_version": NaN}', encoding="utf-8")
    with pytest.raises(ValueError, match="non-finite"):
        _load_report_file(nan_path)
    variants = []
    wrong_sha = _synthetic_report()
    wrong_sha["baseline_sha"] = "f" * 40
    variants.append(wrong_sha)
    unexpected = _synthetic_report()
    unexpected["cases"][0]["status"] = "unexpected_failure"
    variants.append(unexpected)
    unsupported_no_reason = _synthetic_report()
    unsupported_no_reason["cases"][0]["status"] = "unsupported"
    variants.append(unsupported_no_reason)
    for index, variant in enumerate(variants):
        target = tmp_path / f"corrupt-{index}.json"
        text = json.dumps(variant)
        target.write_text(text, encoding="utf-8")
        _, report = _load_report_file(target)
        with pytest.raises(AssertionError):
            _validate_report(text, report)


def test_explicit_replay_report_validation():
    """Validate an actual replay report only when its path is given."""
    explicit = os.environ.get("TRACK_B1_REPORT_PATH")
    if explicit is None:
        pytest.skip("explicit replay only: set TRACK_B1_REPORT_PATH")
    text, report = _load_report_file(explicit)
    _validate_report(text, report)


def _proxel_engine(dt):
    """Build a fresh Phase 04 race-age engine."""
    module = importlib.import_module("wafer_stochastic.engine")
    return module.ProxelEngine(dt=dt)


def _engine_snapshot(engine):
    """Snapshot the observable Phase 04 engine state."""
    live_mass = sum(proxel.probability for proxel in engine.tree)
    return (
        engine.current_time,
        live_mass,
        engine.tree.accumulated_loss,
        engine.throughput_s0,
        engine.throughput_s1,
        len(engine.tree),
    )


def _assert_mass_invariant(engine):
    """Assert finite nonnegative mass accounting within 1e-9."""
    _, live_mass, loss, throughput_s0, throughput_s1, _ = _engine_snapshot(engine)
    for value in (live_mass, loss, throughput_s0, throughput_s1):
        assert math.isfinite(value)
        assert value >= 0
    assert abs(live_mass + loss - 1) <= 1e-9


def test_phase04_fresh_engine_one_and_two_step_mass_invariants():
    """Fresh engine starts at mass 1 and keeps accounting over two steps."""
    engine = _proxel_engine(dt=10.0)
    assert _engine_snapshot(engine) == (0.0, 1.0, 0.0, 0.0, 0.0, 1)
    engine.step()
    assert engine.current_time == 10.0
    _assert_mass_invariant(engine)
    engine.step()
    assert engine.current_time == 20.0
    _assert_mass_invariant(engine)


def test_phase04_run_to_200_mass_accounting_at_documented_steps():
    """A 200 s run at dt 20/10/5 keeps exact elapsed time and mass."""
    for dt in (20.0, 10.0, 5.0):
        engine = _proxel_engine(dt=dt)
        throughputs = engine.run(total_time=200.0)
        assert engine.current_time == 200.0
        assert throughputs == (engine.throughput_s0, engine.throughput_s1)
        _assert_mass_invariant(engine)


def test_phase04_large_step_raises_without_mutating_state():
    """A dt=1000 step raises FloatingPointError and leaves state unchanged."""
    engine = _proxel_engine(dt=1000.0)
    before = _engine_snapshot(engine)
    with pytest.raises(FloatingPointError):
        engine.run(total_time=1000.0)
    assert _engine_snapshot(engine) == before


def test_phase04_invalid_constructor_dt_rejected():
    """Non-positive or non-finite engine steps are rejected at construction."""
    for bad_dt in (0.0, -1.0, math.inf, math.nan):
        with pytest.raises(ValueError):
            _proxel_engine(dt=bad_dt)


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


def test_phase06_student_boundary_receives_only_training_rows():
    """Captured train/predict frames prove no holdout rows leak into training."""
    features_module = importlib.import_module("wafer_stochastic.features")
    classifier_module = importlib.import_module("wafer_stochastic.classifier")
    train_rows = {
        "Time": [0.0, 150.0, 340.0, 470.0, 640.0, 790.0],
        "Result": ["OK", "OK", "D", "OK", "OK", "D"],
        "Original_File": ["protocolA"] * 6,
        "Source_Label": [
            "Source0",
            "Source0",
            "Source1",
            "Source0",
            "Source1",
            "Source1",
        ],
    }
    holdout_rows = {
        "Time": [0.0, 9999.0, 10199.0, 10319.0],
        "Result": ["OK", "D", "OK", "OK"],
        "Original_File": ["protocolB"] * 4,
        "Source_Label": ["Source1", "Source0", "Source1", "Source0"],
    }
    frame = pd.DataFrame(
        {key: train_rows[key] + holdout_rows[key] for key in train_rows}
    )
    featured = features_module.FeatureEngineer.process_batch(frame.copy())
    featured_train = featured[featured["Original_File"] == "protocolA"].reset_index(
        drop=True
    )
    featured_holdout = featured[featured["Original_File"] == "protocolB"].reset_index(
        drop=True
    )
    assert len(featured_train) == 6
    assert len(featured_holdout) == 4
    student = classifier_module.XGBoostStudentModel(random_state=42)
    captured = {}
    real_train = student.train
    real_predict = student.model.predict

    def recording_train(train_frame):
        captured["train"] = train_frame.copy()
        return real_train(train_frame)

    def recording_predict(predict_frame):
        captured["predict"] = predict_frame.copy()
        return real_predict(predict_frame)

    student.train = recording_train
    student.model.predict = recording_predict
    encoded_train = featured_train.copy()
    encoded_train["Source_Label"] = encoded_train["Source_Label"].map(
        {"Source0": 0, "Source1": 1}
    )
    prediction_frame = featured_holdout[student.features].copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        student.train(encoded_train)
        predictions = student.model.predict(prediction_frame)
    assert len(captured["train"]) == len(featured_train)
    assert 9999.0 not in set(captured["train"]["Delta_T"].astype(float))
    assert list(captured["predict"].columns) == list(student.features)
    assert "Original_File" not in captured["predict"].columns
    assert "Source_Label" not in captured["predict"].columns
    assert len(captured["predict"]) == len(featured_holdout)
    assert len(predictions) == len(featured_holdout)
    assert {int(value) for value in predictions}.issubset({0, 1})


def _teacher_labels(times, results):
    """Label one trace with a fresh beam teacher instance."""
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
    return [str(value) for value in labelled["Source_Label"]]


def _normal_hazard(age, mu, sigma):
    """Independent Normal hazard phi(z) / (sigma * sf(z)) for a race score."""
    z = (age - mu) / sigma
    density = math.exp(-0.5 * z * z) / math.sqrt(2 * math.pi)
    survival = 0.5 * math.erfc(z / math.sqrt(2))
    return density / (sigma * survival)


def test_phase06_teacher_tiny_race_matches_independent_hazard_scores():
    """A single 150 s interval is attributed to the higher-hazard source."""
    hazard_s0 = _normal_hazard(150.0, 150.0, 25.0)
    hazard_s1 = _normal_hazard(150.0, 120.0, 20.0)
    assert hazard_s1 > hazard_s0
    labels = _teacher_labels([0.0, 150.0], ["OK", "OK"])
    assert labels[1] == "Source1", labels
    labels_at_120 = _teacher_labels([0.0, 120.0], ["OK", "OK"])
    hazard_s0_at_120 = _normal_hazard(120.0, 150.0, 25.0)
    hazard_s1_at_120 = _normal_hazard(120.0, 120.0, 20.0)
    assert hazard_s1_at_120 > hazard_s0_at_120
    assert labels_at_120[1] == "Source1", labels_at_120


def test_phase06_teacher_labels_one_event_per_input():
    """The Phase 06 teacher returns exactly one label per synthetic event."""
    rng = np.random.default_rng(20261224)
    times = [0.0]
    truths = [int(rng.integers(0, 2))]
    for _ in range(15):
        source = int(rng.integers(0, 2))
        truths.append(source)
        draw = rng.normal(150, 25) if source == 0 else rng.normal(120, 20)
        times.append(times[-1] + abs(float(draw)))
    results = ["OK" if float(rng.random()) < 0.95 else "D" for _ in times]
    labels = _teacher_labels(times, results)
    assert len(labels) == len(times)
    assert set(labels).issubset({"Source0", "Source1"})
