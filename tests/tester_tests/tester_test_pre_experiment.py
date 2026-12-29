"""Code-blind contract tests for the pre-experiment cleanup and W-A3 stage.

Every expectation below is taken from phase_contract.md and todo_tester.md.
Public interfaces are invoked as black boxes; small discovery helpers only
locate contract-named concepts (for example a steady-state method) when the
contract names the behavior but not every legacy spelling.
"""

import csv
import importlib
import importlib.util
import inspect
import io
import re
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
EXPECTED_PROTOCOL_COUNTS = [149, 147, 151, 147, 1504]
EXPECTED_PROTOCOL_IDS = [
    "protocol1",
    "protocol2",
    "protocol3",
    "protocol4",
    "protocol5",
]


def _load_legacy(relative_path, unique_name):
    path = REPO_ROOT / relative_path
    assert path.is_file(), f"legacy shim missing: {relative_path}"
    spec = importlib.util.spec_from_file_location(unique_name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[unique_name] = module
    spec.loader.exec_module(module)
    return module


def _find_class(module, preferred_names):
    for name in preferred_names:
        candidate = getattr(module, name, None)
        if inspect.isclass(candidate):
            return candidate
    for name, candidate in vars(module).items():
        if inspect.isclass(candidate) and not name.startswith("_"):
            return candidate
    raise AssertionError(f"no public class found in {module.__name__}")


def _construct_first(cls, attempts):
    failures = []
    for args, kwargs in attempts:
        try:
            return cls(*args, **kwargs)
        except TypeError as exc:
            failures.append(str(exc))
    raise AssertionError(f"could not construct {cls.__name__}: {failures}")


def _call_first(func, attempts, label):
    failures = []
    for args, kwargs in attempts:
        try:
            return func(*args, **kwargs)
        except TypeError as exc:
            failures.append(str(exc))
    raise AssertionError(f"could not call {label}: {failures}")


def _dtmc_solver(cls, matrix):
    initial = [1.0] + [0.0] * (len(matrix) - 1)
    states = list(range(len(matrix)))
    return _construct_first(
        cls,
        [
            ((states, matrix, initial), {}),
            (
                (),
                {
                    "states": states,
                    "transition_matrix": matrix,
                    "initial_probs": initial,
                },
            ),
            ((matrix, initial, states), {}),
            ((matrix, states, initial), {}),
        ],
    )


def _dtmc_steady_state(obj, method, initial):
    specific = {
        "power": ["solve_steady_state_power"],
        "direct": ["solve_steady_state_direct"],
        "auto": ["solve_steady_state_auto"],
    }
    names = specific.get(method, []) + [
        "get_steady_state",
        "steady_state",
        "calculate_steady_state",
        "steady_state_distribution",
        "compute_steady_state",
        "limiting_distribution",
        "stationary_distribution",
    ]
    attempts = [
        ((), {"max_iter": 3}),
        ((), {"max_iterations": 3}),
        ((), {"n_iter": 3}),
        ((), {"iterations": 3}),
        ((), {"initial_state": initial, "max_iter": 3}),
        ((initial,), {"max_iter": 3}),
        ((), {"initial_state": initial, "method": method, "max_iter": 3}),
        ((), {"method": method, "max_iter": 3}),
        ((), {"method": method}),
        ((1e-12, 3), {}),
        ((3,), {}),
        ((initial, method), {}),
        ((), {}),
    ]
    for name in names:
        func = getattr(obj, name, None)
        if callable(func):
            return _call_first(func, attempts, name)
    public = [name for name in dir(obj) if not name.startswith("_")]
    raise AssertionError(f"no DTMC steady-state method found; public attrs: {public!r}")


def _dtmc_parity(cls):
    periodic = [[0.0, 1.0], [1.0, 0.0]]
    solver = _dtmc_solver(cls, periodic)
    limiting = solver.is_limiting_distribution([0.5, 0.5])
    assert limiting is False or limiting == False
    power_result = _dtmc_steady_state(solver, "power", [1.0, 0.0])
    assert power_result is None
    identity_solver = _dtmc_solver(cls, [[1.0, 0.0], [0.0, 1.0]])
    direct_result = _dtmc_steady_state(identity_solver, "direct", [1.0, 0.0])
    assert direct_result is None


def _ctmc_discretize(cls, q_matrix, dt):
    states = list(range(len(q_matrix)))
    initial = [1.0] + [0.0] * (len(q_matrix) - 1)
    solver = _construct_first(
        cls,
        [
            ((states, q_matrix, initial), {}),
            (
                (),
                {
                    "states": states,
                    "generator_matrix": q_matrix,
                    "initial_probs": initial,
                },
            ),
            ((q_matrix, initial), {}),
            ((q_matrix,), {}),
        ],
    )
    names = [
        "discretize",
        "discretize_transition_matrix",
        "get_transition_probability_matrix",
        "transition_probability_matrix",
        "compute_transition_matrix",
        "transition_matrix",
    ]
    for name in names:
        func = getattr(solver, name, None)
        if callable(func):
            result = _call_first(func, [((dt,), {}), ((), {"dt": dt})], name)
            if isinstance(result, tuple) and result:
                result = result[0]
            if hasattr(result, "P"):
                result = result.P
            elif hasattr(result, "transition_matrix"):
                result = result.transition_matrix
            return np.asarray(result, dtype=float)
    raise AssertionError("no CTMC discretize method found")


def _ctmc_parity(cls):
    q_matrix = [[-0.5, 0.5], [1.0 / 3.0, -1.0 / 3.0]]
    matrix = _ctmc_discretize(cls, q_matrix, 1.0)
    expected = np.array([[0.5, 0.5], [1.0 / 3.0, 2.0 / 3.0]])
    assert matrix.shape == (2, 2)
    assert np.allclose(matrix, expected, atol=1e-9)
    with pytest.raises(ValueError):
        _ctmc_discretize(cls, q_matrix, 3.0)


def _hmm_attempts(transition, emission, initial):
    states = list(range(len(transition)))
    return [
        ((states, transition, emission), {}),
        (
            (),
            {
                "states": states,
                "transition_probs": transition,
                "emission_probs": emission,
            },
        ),
        (
            (),
            {
                "states": states,
                "transition_matrix": transition,
                "emission_probs": emission,
            },
        ),
        ((), {"states": states, "P": transition, "emission_probs": emission}),
        ((transition, emission, initial), {}),
        ((transition, emission), {}),
        (
            (),
            {
                "transition_matrix": transition,
                "emission_probabilities": emission,
                "initial_probabilities": initial,
            },
        ),
        (
            (),
            {
                "transition_probabilities": transition,
                "emission_probabilities": emission,
                "initial_probabilities": initial,
            },
        ),
    ]


def _make_hmm(cls, transition, emission, initial):
    return _construct_first(cls, _hmm_attempts(transition, emission, initial))


def _float_values(value):
    if isinstance(value, bool):
        return []
    if isinstance(value, (float, np.floating)):
        return [float(value)]
    if isinstance(value, np.ndarray):
        if np.issubdtype(value.dtype, np.floating):
            return [float(item) for item in value.ravel()]
        return []
    if isinstance(value, dict):
        values = []
        for item in value.values():
            values.extend(_float_values(item))
        return values
    if isinstance(value, (list, tuple)):
        values = []
        for item in value:
            values.extend(_float_values(item))
        return values
    return []


def _last_probability(value):
    floats = _float_values(value)
    assert floats, f"no probability value in result {value!r}"
    return floats[-1]


def _find_method(obj, preferred_names, label):
    for name in preferred_names:
        candidate = getattr(obj, name, None)
        if callable(candidate):
            return candidate
    public = [name for name in dir(obj) if not name.startswith("_")]
    raise AssertionError(f"no HMM {label} method found; public attrs: {public!r}")


def _hmm_probabilities(solver, observations):
    forward = _find_method(
        solver,
        [
            "solve_forward",
            "forward",
            "forward_algorithm",
            "forward_pass",
            "compute_forward",
            "run_forward",
        ],
        "forward",
    )
    viterbi = _find_method(
        solver,
        [
            "solve_viterbi",
            "viterbi",
            "viterbi_algorithm",
            "viterbi_decode",
            "decode",
            "compute_viterbi",
        ],
        "viterbi",
    )
    beam = _find_method(
        solver,
        ["solve_beam_search", "beam_search", "beam", "beam_search_viterbi"],
        "beam",
    )
    beam_result = _call_first(
        beam,
        [
            ((), {"observations": observations, "initial_pi": [1.0], "k": 3}),
            ((observations, [1.0], 3), {}),
            ((observations, [1.0]), {}),
            ((observations,), {}),
            ((), {"observations": observations, "initial_pi": [1.0]}),
            ((), {"observations": observations, "initial_pi": [1.0], "beam_width": 3}),
        ],
        "beam",
    )
    observation_attempts = [
        ((observations, [1.0]), {}),
        ((observations,), {}),
        ((), {"observations": observations, "initial_pi": [1.0]}),
    ]
    forward_result = _call_first(forward, observation_attempts, "forward")
    viterbi_result = _call_first(viterbi, observation_attempts, "viterbi")
    if beam_result is None or beam_result == []:
        beam_probability = 0.0
    else:
        beam_probability = _last_probability(beam_result)
    return (
        _last_probability(forward_result),
        _last_probability(viterbi_result),
        beam_probability,
    )


def _hmm_parity(cls):
    solver = _make_hmm(cls, [[1.0]], {0: {"OK": 0.5, "Defect": 0.5}}, [1.0])
    observations = ["OK"] * 1200
    forward_prob, viterbi_prob, beam_prob = _hmm_probabilities(solver, observations)
    assert forward_prob == 0.0
    assert viterbi_prob == 0.0
    assert beam_prob == 0.0
    short_solver = _make_hmm(cls, [[1.0]], {0: {"OK": 0.5, "Defect": 0.5}}, [1.0])
    _, _, short_beam_prob = _hmm_probabilities(short_solver, ["OK"] * 3)
    assert short_beam_prob == pytest.approx(0.125)
    non_stochastic = _make_hmm(cls, [[2.0]], {0: {"OK": 1.8, "Defect": 1.8}}, [2.0])
    assert non_stochastic is not None
    for name in [
        "forward_backward",
        "compute_posterior",
        "posterior",
        "get_posterior",
        "posterior_probabilities",
    ]:
        assert not callable(getattr(solver, name, None)), (
            f"unexpected posterior API: {name}"
        )


def _feature_delta_t(cls, times):
    engineer = _construct_first(cls, [((), {})])
    frame = pd.DataFrame(
        {
            "Time": [float(value) for value in times],
            "Result": (["OK", "D"] * ((len(times) + 1) // 2))[: len(times)],
            "Original_File": ["protocol1"] * len(times),
        }
    )
    frame = frame.iloc[: len(times)]
    for name in [
        "process_batch",
        "engineer_features",
        "extract_features",
        "transform",
        "add_features",
        "process",
    ]:
        func = getattr(engineer, name, None)
        if callable(func):
            try:
                result = func(frame.copy())
            except TypeError:
                continue
            if isinstance(result, pd.DataFrame) and "Delta_T" in result.columns:
                return [float(value) for value in result["Delta_T"].tolist()]
    raise AssertionError("no feature method produced a Delta_T column")


def _features_parity(cls):
    delta_t = _feature_delta_t(cls, [100, 220, 370, 490, 640])
    assert delta_t == pytest.approx([100.0, 120.0, 150.0, 120.0, 150.0])


def test_canonical_reserved_solver_parity():
    dtmc_module = importlib.import_module("chronochains.dtmc")
    ctmc_module = importlib.import_module("chronochains.ctmc")
    hmm_module = importlib.import_module("chronochains.hmm_solver")
    _dtmc_parity(
        _find_class(dtmc_module, ("DTMC", "DiscreteMarkovChain", "MarkovChain"))
    )
    _ctmc_parity(
        _find_class(ctmc_module, ("CTMC", "ContinuousTimeMarkovChain", "MarkovChain"))
    )
    _hmm_parity(_find_class(hmm_module, ("HMMSolver", "HMM", "HiddenMarkovModel")))


def test_legacy_shim_reserved_solver_parity():
    dtmc_module = _load_legacy(
        "references/legacy/01_dtmc_baseline/src/dtmc.py", "tester_legacy_dtmc"
    )
    ctmc_module = _load_legacy(
        "references/legacy/02_ctmc_kinetics/src/ctmc.py", "tester_legacy_ctmc"
    )
    hmm_module = _load_legacy(
        "references/legacy/05_hmm_inference/src/hmm_solver.py", "tester_legacy_hmm"
    )
    _dtmc_parity(
        _find_class(dtmc_module, ("DTMC", "DiscreteMarkovChain", "MarkovChain"))
    )
    _ctmc_parity(
        _find_class(ctmc_module, ("CTMC", "ContinuousTimeMarkovChain", "MarkovChain"))
    )
    _hmm_parity(_find_class(hmm_module, ("HMMSolver", "HMM", "HiddenMarkovModel")))


def test_canonical_and_legacy_phase06_features_parity():
    canonical = importlib.import_module("chronochains.features")
    legacy = _load_legacy(
        "references/legacy/06_HnMM_advanced_inference/src/features.py",
        "tester_legacy_features",
    )
    _features_parity(
        _find_class(canonical, ("FeatureEngineer", "Features", "FeatureEngineering"))
    )
    _features_parity(
        _find_class(legacy, ("FeatureEngineer", "Features", "FeatureEngineering"))
    )


def test_phase04_and_phase06_proxel_classes_stay_separate():
    proxel_sim = importlib.import_module("chronochains.proxel_sim")
    hnmm_proxel = importlib.import_module("chronochains.hnmm_proxel")
    legacy04 = _load_legacy(
        "references/legacy/04_proxel_state_exploration/src/proxel.py",
        "tester_legacy04_proxel",
    )
    legacy06 = _load_legacy(
        "references/legacy/06_HnMM_advanced_inference/src/proxel.py",
        "tester_legacy06_proxel",
    )
    pairs = [
        (proxel_sim.Proxel, hnmm_proxel.Proxel),
        (legacy04.Proxel, legacy06.Proxel),
    ]
    for phase04_proxel, phase06_proxel in pairs:
        assert phase04_proxel is not phase06_proxel
        params04 = set(inspect.signature(phase04_proxel).parameters)
        params06 = set(inspect.signature(phase06_proxel).parameters)
        assert "age_vector" in params04
        assert "probability" in params04
        assert {"age_0", "age_1", "log_probability"}.issubset(params06)


def test_legacy_phase06_entrypoints_are_importable():
    legacy_main = _load_legacy(
        "references/legacy/06_HnMM_advanced_inference/src/main.py",
        "tester_legacy06_main",
    )
    assert callable(legacy_main.execute_pipeline)
    assert callable(legacy_main.generate_ground_truth)
    canonical_main = importlib.import_module("chronochains.hnmm_pipeline")
    assert callable(canonical_main.execute_pipeline)
    assert callable(canonical_main.generate_ground_truth)


def _phase04_classes():
    engine_module = importlib.import_module("chronochains.engine")
    physics_module = importlib.import_module("chronochains.physics")
    return engine_module.ProxelEngine, physics_module.NormalHazard


def test_phase04_rejects_invalid_dt_and_sigma():
    proxel_engine, normal_hazard = _phase04_classes()
    for bad_dt in [0.0, -1.0, float("inf"), float("nan")]:
        with pytest.raises(ValueError):
            proxel_engine(bad_dt).step()
    for bad_sigma in [0.0, -1.0, float("inf"), float("nan")]:
        with pytest.raises(ValueError):
            normal_hazard(150.0, bad_sigma).get_rate(10.0)


def test_phase04_run_validation_and_zero_duration():
    proxel_engine, _ = _phase04_classes()
    engine = proxel_engine(20.0)
    for bad_total in [-1.0, float("inf"), float("nan")]:
        with pytest.raises(ValueError):
            engine.run(bad_total)
    zero_result = engine.run(0.0)
    assert float(zero_result[0]) == 0.0
    assert float(zero_result[1]) == 0.0


def test_phase04_valid_sweep_steps_and_hazard_rate():
    proxel_engine, normal_hazard = _phase04_classes()
    hazard = normal_hazard(150.0, 25.0)
    rate = float(hazard.get_rate(150.0))
    assert np.isfinite(rate)
    assert rate > 0.0
    for dt in [20.0, 10.0, 5.0, 2.0]:
        result = proxel_engine(dt).run(dt)
        assert len(result) == 2
        assert all(
            np.isfinite(float(value)) and float(value) >= 0.0 for value in result
        )


def test_phase04_large_step_raises_before_losing_mass():
    proxel_engine, _ = _phase04_classes()
    engine = proxel_engine(1000.0)
    try:
        step_result = engine.step()
    except FloatingPointError:
        step_result = "raised"
    assert step_result == "raised", f"dt=1000 step returned {step_result!r}"
    outcomes = []
    for total in [200.0, 500.0, 1000.0]:
        try:
            outcomes.append((total, proxel_engine(100.0).run(total)))
        except FloatingPointError:
            outcomes.append((total, "raised"))
    assert any(outcome == "raised" for _, outcome in outcomes), (
        f"dt=100 outcomes: {outcomes!r}"
    )


def test_phase04_shim_reports_failure_and_exits_nonzero():
    scratch = REPO_ROOT / "scripts" / "temp" / f"tester_phase04_{uuid.uuid4().hex[:8]}"
    scratch.mkdir(parents=True, exist_ok=True)
    driver = scratch / "driver.py"
    shim_path = (
        REPO_ROOT / "04_proxel_state_exploration" / "src" / "main.py"
    ).as_posix()
    driver.write_text(
        "import runpy\n"
        "import sys\n"
        "from chronochains.engine import ProxelEngine\n"
        "def _fail(self):\n"
        "    raise FloatingPointError('tester induced non-finite rate')\n"
        "ProxelEngine.step = _fail\n"
        f"runpy.run_path({shim_path!r}, run_name='__main__')\n",
        encoding="utf-8",
    )
    try:
        completed = subprocess.run(
            [sys.executable, str(driver)],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
            env={
                "PATH": "",
                "PYTHONDONTWRITEBYTECODE": "1",
                "SYSTEMROOT": "C:\\Windows",
            },
        )
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    assert completed.returncode != 0
    assert completed.stderr.strip() != ""


def _trace(times, results):
    return pd.DataFrame(
        {"Time": [float(value) for value in times], "Result": list(results)}
    )


def _labels(frame):
    assert "Source_Label" in frame.columns
    return [str(value) for value in frame["Source_Label"].tolist()]


def test_phase06_cache_is_input_sensitive_and_mode_isolated(tmp_path):
    hnmm_proxel = importlib.import_module("chronochains.hnmm_proxel")
    simulation_cls = hnmm_proxel.ProxelSimulation
    trace_a = _trace([0, 150, 300, 450, 600], ["OK", "D", "OK", "D", "OK"])
    trace_b = _trace([0, 15, 30, 45, 60], ["D", "OK", "D", "OK", "D"])
    trace_c = _trace([0, 140, 290], ["OK", "OK", "D"])
    fresh_b = simulation_cls(1.0, cache_dir=None).memorize(trace_b.copy())
    fresh_c = simulation_cls(1.0, cache_dir=None).memorize(trace_c.copy())
    assert _labels(fresh_b) != _labels(
        simulation_cls(1.0, cache_dir=None).memorize(trace_a.copy())
    )
    cache_dir = tmp_path / "cache"
    simulation_cls(1.0, cache_dir=str(cache_dir)).memorize(trace_a.copy())
    reused = simulation_cls(1.0, cache_dir=str(cache_dir))
    reused.memorize(trace_a.copy())
    assert _labels(reused.memorize(trace_b.copy())) == _labels(fresh_b)
    assert _labels(reused.memorize(trace_c.copy())) == _labels(fresh_c)
    assert len(reused.memorize(trace_c.copy())) == 3
    stats = simulation_cls(1.0, cache_dir=str(cache_dir)).memorize(
        trace_a.copy(), return_stats=True
    )
    assert "Source_Label" not in stats.columns
    labelled = simulation_cls(1.0, cache_dir=str(cache_dir)).memorize(trace_a.copy())
    assert "Source_Label" in labelled.columns
    stats_first_dir = tmp_path / "cache_stats_first"
    simulation_cls(1.0, cache_dir=str(stats_first_dir)).memorize(
        trace_a.copy(), return_stats=True
    )
    labelled_after_stats = simulation_cls(1.0, cache_dir=str(stats_first_dir)).memorize(
        trace_a.copy()
    )
    assert "Source_Label" in labelled_after_stats.columns


def test_phase06_corrupt_cache_entries_are_rejected_and_recomputed(tmp_path):
    hnmm_proxel = importlib.import_module("chronochains.hnmm_proxel")
    simulation_cls = hnmm_proxel.ProxelSimulation
    trace_a = _trace([0, 150, 300, 450, 600], ["OK", "D", "OK", "D", "OK"])
    expected = _labels(simulation_cls(1.0, cache_dir=None).memorize(trace_a.copy()))
    cache_dir = tmp_path / "cache"
    simulation_cls(1.0, cache_dir=str(cache_dir)).memorize(trace_a.copy())
    cache_files = [path for path in cache_dir.rglob("*") if path.is_file()]
    assert cache_files
    for path in cache_files:
        path.write_bytes(b"corrupt")
    assert (
        _labels(simulation_cls(1.0, cache_dir=str(cache_dir)).memorize(trace_a.copy()))
        == expected
    )
    for path in cache_files:
        path.write_bytes(path.read_bytes()[:3])
    assert (
        _labels(simulation_cls(1.0, cache_dir=str(cache_dir)).memorize(trace_a.copy()))
        == expected
    )


def test_phase06_no_cache_mode_writes_no_cache_directory(tmp_path, monkeypatch):
    hnmm_proxel = importlib.import_module("chronochains.hnmm_proxel")
    simulation_cls = hnmm_proxel.ProxelSimulation
    monkeypatch.chdir(tmp_path)
    trace_a = _trace([0, 150, 300, 450, 600], ["OK", "D", "OK", "D", "OK"])
    result = simulation_cls(1.0, cache_dir=None).memorize(trace_a.copy())
    assert len(result) == 5
    assert not (tmp_path / "cache").exists()


def _bundled_protocols_text():
    try:
        from importlib.resources import files

        resource = files("chronochains") / "data" / "protocols.csv"
        return resource.read_bytes().decode("utf-8")
    except (AttributeError, ImportError, OSError, TypeError, ValueError):
        fallback = REPO_ROOT / "src" / "chronochains" / "data" / "protocols.csv"
        return fallback.read_bytes().decode("utf-8")


def test_bundled_protocol_csv_counts_schema_and_order():
    text = _bundled_protocols_text()
    reader = csv.DictReader(io.StringIO(text))
    assert reader.fieldnames == ["Original_File", "Time", "Result"]
    rows = list(reader)
    assert len(rows) == 2098
    counts = {}
    last_time = {}
    for row in rows:
        protocol = row["Original_File"]
        counts[protocol] = counts.get(protocol, 0) + 1
        moment = float(row["Time"])
        assert np.isfinite(moment)
        assert row["Result"] in {"OK", "D"}
        if protocol in last_time:
            assert moment >= last_time[protocol]
        last_time[protocol] = moment
    assert list(counts.keys()) == EXPECTED_PROTOCOL_IDS
    assert [
        counts[protocol] for protocol in EXPECTED_PROTOCOL_IDS
    ] == EXPECTED_PROTOCOL_COUNTS


def _write_protocols_csv(path, groups):
    lines = ["Original_File,Time,Result"]
    for protocol, rows in groups:
        for moment, result in rows:
            lines.append(f"{protocol},{moment},{result}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_execute_pipeline_fresh_compute_overwrites_stale_outputs(tmp_path):
    hnmm_pipeline = importlib.import_module("chronochains.hnmm_pipeline")
    output_dir = tmp_path / "outputs"
    output_dir.mkdir()
    stale = "Time,Result,Source_Label,Original_File\n1,OK,0,protocol1\n"
    (output_dir / "labeled_dataset_combined.csv").write_text(stale, encoding="utf-8")
    (output_dir / "labeled_dataset_with_features.csv").write_text(
        stale, encoding="utf-8"
    )
    hnmm_pipeline.execute_pipeline(output_dir=str(output_dir))
    combined_path = output_dir / "labeled_dataset_combined.csv"
    featured_path = output_dir / "labeled_dataset_with_features.csv"
    assert combined_path.is_file() and featured_path.is_file()
    combined = pd.read_csv(combined_path)
    assert list(combined.columns) == ["Time", "Result", "Source_Label", "Original_File"]
    assert len(combined) == 2098
    counts = combined.groupby("Original_File", sort=False).size()
    assert [
        int(counts[protocol]) for protocol in EXPECTED_PROTOCOL_IDS
    ] == EXPECTED_PROTOCOL_COUNTS
    assert {str(value) for value in combined["Result"].unique()} == {"OK", "D"}
    assert {int(value) for value in combined["Source_Label"].unique()}.issubset({0, 1})
    assert {int(value) for value in combined["Source_Label"].unique()} == {0, 1}
    featured = pd.read_csv(featured_path)
    assert len(featured) == 2098
    assert "Delta_T" in featured.columns
    assert "Original_File" in featured.columns
    for protocol, group in featured.groupby("Original_File", sort=False):
        first_row = group.iloc[0]
        assert float(first_row["Delta_T"]) == pytest.approx(float(first_row["Time"]))


def test_execute_pipeline_rejects_malformed_inputs_without_publishing(tmp_path):
    hnmm_pipeline = importlib.import_module("chronochains.hnmm_pipeline")
    cases = {
        "empty_rows": "Original_File,Time,Result\n",
        "unordered": "Original_File,Time,Result\nprotocol1,100,OK\nprotocol1,90,D\n",
        "nonfinite": "Original_File,Time,Result\nprotocol1,100,OK\nprotocol1,inf,D\n",
        "unknown_observation": "Original_File,Time,Result\nprotocol1,100,XX\nprotocol1,220,OK\n",
        "missing_column": "Original_File,Time\nprotocol1,100\n",
        "no_header": "",
    }
    for name, content in cases.items():
        protocol_path = tmp_path / f"{name}.csv"
        protocol_path.write_text(content, encoding="utf-8")
        output_dir = tmp_path / name
        with pytest.raises(ValueError):
            hnmm_pipeline.execute_pipeline(
                protocol_path=str(protocol_path), output_dir=str(output_dir)
            )
        assert not (output_dir / "labeled_dataset_combined.csv").exists()
        assert not (output_dir / "labeled_dataset_with_features.csv").exists()


def _synthetic_rows(count, start):
    rows = []
    moment = float(start)
    for index in range(count):
        rows.append((moment, "OK" if index % 2 == 0 else "D"))
        moment += 120.0 + (index % 3) * 15.0
    return rows


def test_generate_ground_truth_from_protocols_directory_resets_protocols(tmp_path):
    hnmm_pipeline = importlib.import_module("chronochains.hnmm_pipeline")
    only_dir = tmp_path / "only"
    both_dir = tmp_path / "both"
    only_dir.mkdir()
    both_dir.mkdir()
    rows_a = _synthetic_rows(30, 0)
    rows_b = _synthetic_rows(30, 5000)
    _write_protocols_csv(only_dir / "protocols.csv", [("protocol1", rows_a)])
    _write_protocols_csv(
        both_dir / "protocols.csv", [("protocol1", rows_a), ("protocol2", rows_b)]
    )
    only_out = tmp_path / "only_out.csv"
    both_out = tmp_path / "both_out.csv"
    hnmm_pipeline.generate_ground_truth(str(only_dir), str(only_out))
    hnmm_pipeline.generate_ground_truth(str(both_dir), str(both_out))
    only = pd.read_csv(only_out)
    both = pd.read_csv(both_out)
    assert list(both.columns) == ["Time", "Result", "Source_Label", "Original_File"]
    assert len(only) == 30
    assert len(both) == 60
    first_labels = [
        str(value)
        for value in both[both["Original_File"] == "protocol1"]["Source_Label"].tolist()
    ]
    assert first_labels == [str(value) for value in only["Source_Label"].tolist()]


def test_generate_ground_truth_from_legacy_text_directory(tmp_path):
    hnmm_pipeline = importlib.import_module("chronochains.hnmm_pipeline")
    data_dir = tmp_path / "legacy"
    data_dir.mkdir()

    def write_legacy(name, rows):
        lines = []
        for moment, result in rows:
            lines.append(f"{moment} {result}")
        (data_dir / name).write_text("\n".join(lines) + "\n", encoding="utf-8")

    write_legacy("protocol1.txt", _synthetic_rows(30, 0))
    write_legacy("protocol2.txt", _synthetic_rows(30, 5000))
    output_path = tmp_path / "legacy_out.csv"
    hnmm_pipeline.generate_ground_truth(str(data_dir), str(output_path))
    combined = pd.read_csv(output_path)
    assert list(combined.columns) == ["Time", "Result", "Source_Label", "Original_File"]
    assert len(combined) == 60
    assert {str(value) for value in combined["Original_File"].unique()} == {
        "protocol1",
        "protocol2",
    }


def _scanner_path():
    path = REPO_ROOT / "scripts" / "bad_code_scanner.py"
    assert path.is_file()
    return path


def _make_fixture_repo(files):
    root = REPO_ROOT / "scripts" / "temp" / f"tester_scanner_{uuid.uuid4().hex[:10]}"
    root.mkdir(parents=True)
    for relative, content in files.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    subprocess.run(
        ["git", "init", "-q", str(root)],
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    subprocess.run(
        ["git", "-C", str(root), "add", "-A"],
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return root


def _remove_fixture_repo(repo):
    """Remove a fixture repo, retrying read-only git object files."""

    def _retry_writable(func, path, exc):
        Path(path).chmod(0o700)
        func(path)

    shutil.rmtree(repo, onexc=_retry_writable)
    if repo.parent.is_dir() and not any(repo.parent.iterdir()):
        repo.parent.rmdir()


def _run_scanner(repo):
    return subprocess.run(
        [sys.executable, str(_scanner_path()), "--repo", str(repo)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


def test_scanner_clean_fixture_with_permitted_constructs_exits_zero():
    clean = (
        "#!/usr/bin/env python3\n"
        '"""Module docstring mentioning breakpoint() and except: as documentation."""\n'
        "import os  # noqa: F401\n\n"
        'VALUE = "text with a hash sign and breakpoint() inside a string"\n\n\n'
        "def answer():\n"
        "    return VALUE\n"
    )
    repo = _make_fixture_repo({"clean.py": clean})
    try:
        completed = _run_scanner(repo)
    finally:
        _remove_fixture_repo(repo)
    output = completed.stdout + completed.stderr
    assert completed.returncode == 0, output


def test_scanner_reports_blockers_with_path_line_and_redacted_secret():
    canary = "SuperSecretCanary7391!"
    lines = [
        '"""Fixture module."""',
        "def load():",
        "    # explanatory comment that must be blocked",
        f'    password = "{canary}"',
        "    try:",
        "        breakpoint()",
        "    except:",
        "        pass",
        "    return None",
    ]
    repo = _make_fixture_repo({"bad_code.py": "\n".join(lines) + "\n"})
    try:
        completed = _run_scanner(repo)
    finally:
        _remove_fixture_repo(repo)
    output = completed.stdout + completed.stderr
    credential_line = lines.index(f'    password = "{canary}"') + 1
    assert completed.returncode == 1, output
    assert canary not in output
    assert re.search(rf"bad_code\.py:{credential_line}\b", output), output
    assert "bad_code.py:" in output


def test_scanner_blocks_conflict_markers():
    content = '"""Fixture module."""\n\nVALUE = 1\n' + "<" * 7 + " HEAD\nVALUE = 2\n"
    repo = _make_fixture_repo({"conflicted.py": content})
    try:
        completed = _run_scanner(repo)
    finally:
        _remove_fixture_repo(repo)
    output = completed.stdout + completed.stderr
    assert completed.returncode == 1, output
    assert "conflicted.py:" in output


def test_scanner_missing_repo_exits_two():
    missing = (
        REPO_ROOT
        / "scripts"
        / "temp"
        / f"tester_scanner_missing_{uuid.uuid4().hex[:8]}"
    )
    completed = _run_scanner(missing)
    assert completed.returncode == 2
