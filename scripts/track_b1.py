#!/usr/bin/env python3
"""Track B1 baseline runner for the six-phase stochastic pipeline.

Evaluates the preserved baseline at a pinned commit from an isolated
checkout supplied with ``--baseline-root`` and writes one JSON report.
"""

import argparse
import contextlib
import hashlib
import io
import itertools
import json
import logging
import math
import os
import platform
import sys
import warnings
from collections.abc import Iterator
from contextlib import contextmanager
from importlib import metadata
from pathlib import Path

import numpy as np
import pandas as pd

PINNED_SHA = "dd21e8d0a0abed9b8fef241660def2aafc1ed5ee"
EXPECTED_PROTOCOL_SHA256 = (
    "1342a128837f906f8dfe6e78ef0143939697183847402eb8d5f2c7fd16b802ec"
)
EXPECTED_PROTOCOL_COUNTS = {
    "protocol1": 149,
    "protocol2": 147,
    "protocol3": 151,
    "protocol4": 147,
    "protocol5": 1504,
}
REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_PATH = REPO_ROOT / "data" / "logs" / "report.json"
PROTOCOL_ORDER = list(EXPECTED_PROTOCOL_COUNTS)
TOLERANCE = 1e-10
SOURCE_LABELS = ["Source0", "Source1"]
STUDENT_FEATURES = [
    "Delta_T",
    "Is_Defect",
    "Rolling_Mean_3",
    "Rolling_Std_3",
    "Lag_Delta_1",
    "Lag_Delta_2",
]
MODULE_SUFFIXES = [
    "dtmc",
    "ctmc",
    "gspn_pipeline",
    "engine",
    "hmm_solver",
    "hnmm_proxel",
    "features",
    "classifier",
]


class SetupError(Exception):
    """Raised when baseline provenance or setup validation fails."""


class _CaptureHandler(logging.Handler):
    """Logging handler that stores formatted records in a list."""

    def __init__(self):
        """Initialise an empty record store."""
        super().__init__(level=logging.DEBUG)
        self.records = []

    def emit(self, record):
        """Append one log record to the store.

        Args:
            record: The log record to store.
        """
        self.records.append({"level": record.levelname, "message": record.getMessage()})


@contextmanager
def capture_logs(logger_names):
    """Capture log records from the named loggers.

    Args:
        logger_names: Iterable of logger names to capture.

    Yields:
        The list of captured ``{"level", "message"}`` dicts.
    """
    handler = _CaptureHandler()
    loggers = [logging.getLogger(name) for name in logger_names]
    previous = [(logger, logger.level, logger.propagate) for logger in loggers]
    for logger in loggers:
        logger.addHandler(handler)
        logger.setLevel(logging.DEBUG)
        logger.propagate = False
    try:
        yield handler.records
    finally:
        for logger, level, propagate in previous:
            logger.removeHandler(handler)
            logger.setLevel(level)
            logger.propagate = propagate


@contextmanager
def capture_warnings() -> Iterator[list]:
    """Capture Python warnings emitted inside the context.

    Yields:
        The list of captured warning messages as strings.
    """
    messages = []
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        yield messages
        messages.extend(str(item.message) for item in caught)


def sha256_file(path):
    """Compute the SHA-256 hex digest of a file.

    Args:
        path: Path to the file to hash.

    Returns:
        Lowercase hexadecimal digest string.
    """
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sanitize(value):
    """Convert a value to strict JSON-safe data.

    Non-finite floats become ``None`` so the report never contains
    JSON ``NaN`` or ``Infinity`` tokens.

    Args:
        value: Arbitrary case payload.

    Returns:
        JSON-safe equivalent value.
    """
    if isinstance(value, dict):
        return {str(key): sanitize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize(item) for item in value]
    if isinstance(value, bool):
        return value
    if isinstance(value, (float, np.floating)):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (str, np.str_)):
        return str(value)
    if value is None:
        return None
    if isinstance(value, np.ndarray):
        return sanitize(value.tolist())
    return str(value)


def as_float_list(vector):
    """Convert an array-like vector to a list of floats or ``None``.

    Args:
        vector: Array-like value or ``None``.

    Returns:
        List of floats, or ``None`` when the input is ``None``.
    """
    if vector is None:
        return None
    return [float(item) for item in np.asarray(vector, dtype=float).ravel()]


def max_abs_error(actual, expected):
    """Compute the maximum absolute componentwise error of two vectors.

    Args:
        actual: Observed vector.
        expected: Reference vector.

    Returns:
        Maximum absolute difference, or ``None`` if either is ``None``.
    """
    if actual is None or expected is None:
        return None
    return max(abs(float(a) - float(e)) for a, e in zip(actual, expected))


def confusion_counts(truth, predicted, labels=None):
    """Build a confusion matrix with rows truth and columns prediction.

    Args:
        truth: Iterable of true labels.
        predicted: Iterable of predicted labels.
        labels: Label order. Defaults to ``Source0``, ``Source1``.

    Returns:
        Nested list of counts indexed ``[truth][predicted]``.
    """
    ordered = list(labels) if labels is not None else list(SOURCE_LABELS)
    counts = [[0] * len(ordered) for _ in ordered]
    for true_label, predicted_label in zip(truth, predicted):
        counts[ordered.index(true_label)][ordered.index(predicted_label)] += 1
    return counts


LABEL_TO_INT = {"Source0": 0, "Source1": 1}
INT_TO_LABEL = {value: key for key, value in LABEL_TO_INT.items()}


def encode_source_labels(labels):
    """Encode ``Source0``/``Source1`` labels as the production ints 0/1.

    Args:
        labels: Iterable of source label strings.

    Returns:
        List of integer labels matching the production ``LABEL_MAP``.
    """
    return [LABEL_TO_INT[str(label)] for label in labels]


def decode_source_labels(values):
    """Decode integer student predictions back to source labels.

    Args:
        values: Iterable of predicted integer labels.

    Returns:
        List of ``Source0``/``Source1`` strings.
    """
    return [INT_TO_LABEL[int(value)] for value in values]


def balanced_accuracy(counts):
    """Compute mean per-class recall from a confusion matrix.

    Args:
        counts: Square confusion matrix.

    Returns:
        Mean recall over classes present in truth, or ``None``.
    """
    recalls = []
    for row in range(len(counts)):
        total = sum(counts[row])
        if total > 0:
            recalls.append(counts[row][row] / total)
    if not recalls:
        return None
    return sum(recalls) / len(recalls)


def dependency_versions():
    """Return installed versions of the benchmark dependencies.

    Returns:
        Mapping of distribution name to version string or ``None``.
    """
    versions = {}
    for name in ["numpy", "scipy", "pandas", "scikit-learn", "xgboost"]:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def make_case(
    case_id, phase, status, inputs, reference, observed, metrics, reason=None
):
    """Assemble one report case dict.

    Args:
        case_id: Stable case identifier.
        phase: Two-digit phase string.
        status: One of the contract status strings.
        inputs: Case inputs, seeds, tolerances and parameters.
        reference: Independent reference values or ``None``.
        observed: Values produced by the baseline.
        metrics: Derived comparison measures.
        reason: Explanation when a value is unavailable.

    Returns:
        Case dict ready for sanitisation.
    """
    case = {
        "id": case_id,
        "phase": phase,
        "status": status,
        "inputs": inputs,
        "reference": reference,
        "observed": observed,
        "metrics": metrics,
    }
    if reason is not None:
        case["reason"] = reason
    return case


def import_baseline(baseline_root):
    """Import the baseline package from an isolated checkout root.

    Args:
        baseline_root: Checkout root containing ``src/chronochains``
            (current package name) or ``src/wafer_stochastic`` (the
            historical pinned-baseline package name). Modules are keyed
            in the returned mapping under the historical names.

    Returns:
        Tuple of module mapping, protocol SHA-256 and protocol path.

    Raises:
        SetupError: If provenance validation fails.
    """
    root = Path(baseline_root).resolve()
    if not root.is_dir():
        raise SetupError(f"baseline root does not exist: {root}")
    package_name = (
        "chronochains"
        if (root / "src" / "chronochains").is_dir()
        else "wafer_stochastic"
    )
    package_dir = root / "src" / package_name
    protocols_path = package_dir / "data" / "protocols.csv"
    if not package_dir.is_dir():
        raise SetupError(f"package directory missing: {package_dir}")
    if not protocols_path.is_file():
        raise SetupError(f"protocols.csv missing: {protocols_path}")
    protocol_sha = sha256_file(protocols_path)
    if protocol_sha != EXPECTED_PROTOCOL_SHA256:
        raise SetupError(
            f"protocols.csv SHA-256 {protocol_sha} != pinned {EXPECTED_PROTOCOL_SHA256}"
        )
    for name in [
        key
        for key in list(sys.modules)
        if key in {"wafer_stochastic", "chronochains"}
        or key.startswith(("wafer_stochastic.", "chronochains."))
    ]:
        del sys.modules[name]
    src_text = str(root / "src")
    if src_text in sys.path:
        sys.path.remove(src_text)
    sys.path.insert(0, src_text)
    modules = {}
    try:
        import importlib

        for suffix in MODULE_SUFFIXES:
            module = importlib.import_module(f"{package_name}.{suffix}")
            modules[f"wafer_stochastic.{suffix}"] = module
    except Exception as exc:
        raise SetupError(f"baseline import failed: {exc}") from exc
    for module_name, module in modules.items():
        module_path = Path(module.__file__).resolve()
        if not module_path.is_relative_to(root):
            raise SetupError(
                f"{module_name} resolved outside baseline root: {module_path}"
            )
    return modules, protocol_sha, protocols_path


def warning_messages(records):
    """Extract warning-or-higher messages from captured log records.

    Args:
        records: Captured log record dicts.

    Returns:
        Warning and error message strings in capture order.
    """
    return [
        record["message"]
        for record in records
        if record["level"] in {"WARNING", "ERROR", "CRITICAL"}
    ]


def case_01_one_step_limiting(modules):
    """Run the Phase 01 one-step and limiting-distribution control."""
    dtmc_module = modules["wafer_stochastic.dtmc"]
    matrix = [[0.6, 0.4], [0.3, 0.7]]
    system = dtmc_module.DTMC(["S0", "S1"], matrix, [1.0, 0.0])
    with (
        capture_logs(["wafer_stochastic.dtmc", "chronochains.dtmc"]) as records,
        capture_warnings() as caught,
    ):
        one_step = system.solve_transient(1)
        limiting = system.solve_steady_state_auto()
        is_limiting = system.is_limiting_distribution(limiting)
    one_step_list = as_float_list(one_step)
    limiting_list = as_float_list(limiting)
    residual = None
    if limiting_list is not None:
        product = np.asarray(limiting_list) @ np.asarray(matrix)
        residual = float(np.sum(np.abs(product - np.asarray(limiting_list))))
    errors = [
        max_abs_error(one_step_list, [0.6, 0.4]),
        max_abs_error(limiting_list, [3 / 7, 4 / 7]),
    ]
    correct = (
        is_limiting is True
        and residual is not None
        and residual <= TOLERANCE
        and all(error is not None and error <= TOLERANCE for error in errors)
    )
    return make_case(
        "01_one_step_limiting",
        "01",
        "correct" if correct else "unexpected_failure",
        {
            "transition_matrix": matrix,
            "initial_probs": [1.0, 0.0],
            "tolerance": TOLERANCE,
            "methods": ["solve_transient(1)", "solve_steady_state_auto"],
        },
        {"one_step": [0.6, 0.4], "limiting": [3 / 7, 4 / 7]},
        {
            "one_step": one_step_list,
            "limiting": limiting_list,
            "is_limiting": bool(is_limiting),
            "warnings": warning_messages(records) + caught,
        },
        {
            "one_step_max_abs_error": errors[0],
            "limiting_max_abs_error": errors[1],
            "stationary_residual_l1": residual,
        },
    )


def case_01_periodic_flip(modules):
    """Record the preserved periodic-chain ergodicity behaviour."""
    dtmc_module = modules["wafer_stochastic.dtmc"]
    matrix = [[0.0, 1.0], [1.0, 0.0]]
    system = dtmc_module.DTMC(["S0", "S1"], matrix, [1.0, 0.0])
    stationary = [0.5, 0.5]
    residual = float(
        np.sum(np.abs(np.asarray(stationary) @ np.asarray(matrix) - stationary))
    )
    with (
        capture_logs(["wafer_stochastic.dtmc", "chronochains.dtmc"]) as records,
        capture_warnings() as caught,
    ):
        is_limiting = system.is_limiting_distribution(stationary)
        power_result = system.solve_steady_state_power(max_iter=8)
    preserved = is_limiting is False and power_result is None and residual <= TOLERANCE
    return make_case(
        "01_periodic_flip",
        "01",
        "expected_limitation" if preserved else "unexpected_failure",
        {
            "transition_matrix": matrix,
            "initial_probs": [1.0, 0.0],
            "stationary_candidate": stationary,
            "power_max_iter": 8,
            "tolerance": TOLERANCE,
        },
        {"stationary": stationary, "is_limiting": False, "power_result": None},
        {
            "stationary": stationary,
            "is_limiting": bool(is_limiting),
            "power_result": as_float_list(power_result),
            "warnings": warning_messages(records) + caught,
        },
        {"stationary_residual_l1": residual},
        reason="Preserved baseline: [0.5, 0.5] is stationary but is rejected as "
        "limiting and power iteration from [1, 0] returns None within 8 steps.",
    )


def case_01_reducible_identity(modules):
    """Record distinct stationary results and the singular direct solver."""
    dtmc_module = modules["wafer_stochastic.dtmc"]
    matrix = [[1.0, 0.0], [0.0, 1.0]]

    def power_from(start):
        system = dtmc_module.DTMC(["S0", "S1"], matrix, start)
        return system.solve_steady_state_power()

    with (
        capture_logs(["wafer_stochastic.dtmc", "chronochains.dtmc"]) as records,
        capture_warnings() as caught,
    ):
        from_source0 = power_from([1.0, 0.0])
        from_source1 = power_from([0.0, 1.0])
        direct_system = dtmc_module.DTMC(["S0", "S1"], matrix, [1.0, 0.0])
        direct_result = direct_system.solve_steady_state_direct()
    list0 = as_float_list(from_source0)
    list1 = as_float_list(from_source1)
    preserved = direct_result is None and list0 == [1.0, 0.0] and list1 == [0.0, 1.0]
    return make_case(
        "01_reducible_identity",
        "01",
        "expected_limitation" if preserved else "unexpected_failure",
        {
            "transition_matrix": matrix,
            "starts": [[1.0, 0.0], [0.0, 1.0]],
            "tolerance": TOLERANCE,
        },
        {
            "power_from_source0": [1.0, 0.0],
            "power_from_source1": [0.0, 1.0],
            "direct_result": None,
        },
        {
            "power_from_source0": list0,
            "power_from_source1": list1,
            "direct_result": as_float_list(direct_result),
            "warnings": warning_messages(records) + caught,
        },
        {"distinct_stationary_results": list0 != list1},
        reason="Preserved baseline: the identity chain keeps each start as its "
        "own stationary result and the direct solver returns None (singular).",
    )


def ctmc_fixture(modules):
    """Build the contract Phase 02 CTMC system.

    Args:
        modules: Baseline module mapping.

    Returns:
        The baseline ``CTMC`` instance.
    """
    ctmc_module = modules["wafer_stochastic.ctmc"]
    generator = [[-0.5, 0.5], [1.0 / 3.0, -1.0 / 3.0]]
    return ctmc_module.CTMC(["S0", "S1"], generator, [1.0, 0.0])


def exact_ctmc_state0(time_value):
    """Return the independent analytic state-0 probability.

    Args:
        time_value: Horizon at which to evaluate.

    Returns:
        ``2/5 + (3/5) exp(-5t/6)``.
    """
    return 2 / 5 + (3 / 5) * math.exp(-5 * time_value / 6)


def case_02_analytical(modules):
    """Check the Phase 02 analytical method against the closed form."""
    system = ctmc_fixture(modules)
    observed = system.get_analytical_dist(8.0)
    observed_list = as_float_list(observed)
    expected_s0 = exact_ctmc_state0(8.0)
    error = max_abs_error(observed_list, [expected_s0, 1 - expected_s0])
    return make_case(
        "02_analytical",
        "02",
        "correct" if error is not None and error <= TOLERANCE else "unexpected_failure",
        {
            "generator_matrix": [[-0.5, 0.5], [1.0 / 3.0, -1.0 / 3.0]],
            "initial_probs": [1.0, 0.0],
            "horizon": 8.0,
            "tolerance": TOLERANCE,
        },
        {"prob_s0": expected_s0, "prob_s1": 1 - expected_s0},
        {"prob_s0": observed_list[0], "prob_s1": observed_list[1]},
        {"max_abs_error": error},
    )


def case_02_euler_errors(modules):
    """Measure Euler discretisation L1 errors at the contract horizon."""
    system = ctmc_fixture(modules)
    exact_s0 = exact_ctmc_state0(8.0)
    exact = np.array([exact_s0, 1 - exact_s0])
    rows = []
    for delta in [1.0, 0.5, 0.25, 0.125]:
        discretized = system.discretize(delta)
        steps = int(8.0 / delta)
        euler = np.asarray(discretized.solve_transient(steps), dtype=float)
        rows.append(
            {
                "dt": delta,
                "steps": steps,
                "prob_s0": float(euler[0]),
                "l1_error": float(np.sum(np.abs(euler - exact))),
            }
        )
    return make_case(
        "02_euler_errors",
        "02",
        "measured",
        {
            "generator_matrix": [[-0.5, 0.5], [1.0 / 3.0, -1.0 / 3.0]],
            "initial_probs": [1.0, 0.0],
            "horizon": 8.0,
            "steps": [1.0, 0.5, 0.25, 0.125],
            "method": "baseline Euler discretize (P = I + Q * dt), unchanged",
        },
        {"prob_s0": exact_s0, "prob_s1": 1 - exact_s0},
        {"l1_errors": rows},
        {
            "smallest_step_l1_error": rows[-1]["l1_error"],
            "largest_step_l1_error": rows[0]["l1_error"],
        },
        reason="Descriptive measurement of the preserved Euler method; no "
        "monotonicity or accuracy threshold is asserted.",
    )


def case_02_oversized_step(modules):
    """Record warning and exception behaviour for the oversized step 3."""
    system = ctmc_fixture(modules)
    exception_type = None
    exception_message = None
    result_list = None
    with (
        capture_logs(
            [
                "wafer_stochastic.ctmc",
                "chronochains.ctmc",
                "wafer_stochastic.dtmc",
                "chronochains.dtmc",
            ]
        ) as records,
        capture_warnings() as caught,
    ):
        try:
            discretized = system.discretize(3.0)
            result_list = as_float_list(discretized.P)
        except ValueError as exc:
            exception_type = type(exc).__name__
            exception_message = str(exc)
    messages = warning_messages(records) + caught
    preserved = exception_type == "ValueError" and any(
        "Unstable Delta" in message for message in messages
    )
    return make_case(
        "02_oversized_step",
        "02",
        "expected_limitation" if preserved else "unexpected_failure",
        {"dt": 3.0, "stability_limit": 2.0},
        {"exception_type": "ValueError", "warning_contains": "Unstable Delta"},
        {
            "exception_type": exception_type,
            "exception_message": exception_message,
            "warnings": messages,
            "discretized_matrix": result_list,
        },
        {"raised": exception_type is not None},
        reason="Preserved baseline: Euler discretize warns about the unstable "
        "step and the invalid discretised matrix raises ValueError.",
    )


def case_03_gspn_bridge(modules):
    """Run the Phase 03 pipeline and check its dt=0.1 printed row."""
    gspn_module = modules["wafer_stochastic.gspn_pipeline"]
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        gspn_module.execute_gspn_pipeline()
    lines = stream.getvalue().splitlines()
    rows = []
    for line in lines:
        parts = [part.strip() for part in line.split("|")]
        if len(parts) == 6:
            try:
                rows.append([float(part) for part in parts])
            except ValueError:
                continue
    target = None
    for row in rows:
        if row[0] == 0.1:
            target = row
    reference = {
        "pi_s0": 7 / 17,
        "pi_s1": 10 / 17,
        "throughput_s0_s1": 1 / 17,
        "throughput_s1_prod": 10 / 17,
    }
    observed = None
    diffs = {}
    correct = False
    if target is not None:
        observed = {
            "delta": target[0],
            "pi_s0": target[1],
            "pi_s1": target[2],
            "throughput_s0_s1": target[3],
            "p_s1_empty": target[4],
            "throughput_s1_prod": target[5],
        }
        diffs = {
            "pi_s0": abs(target[1] - round(reference["pi_s0"], 4)),
            "pi_s1": abs(target[2] - round(reference["pi_s1"], 4)),
            "throughput_s0_s1": abs(
                target[3] - round(reference["throughput_s0_s1"], 4)
            ),
            "throughput_s1_prod": abs(
                target[5] - round(reference["throughput_s1_prod"], 4)
            ),
        }
        correct = all(value <= 1e-12 for value in diffs.values()) and (
            target[4] == target[1]
        )
    return make_case(
        "03_gspn_bridge_dt01",
        "03",
        "correct" if correct else "unexpected_failure",
        {
            "switching_rates": {"s0_to_s1": 1 / 7, "s1_to_s0": 1 / 10},
            "production_rate_s1": 1.0,
            "deltas": [2.0, 1.0, 0.5, 0.25, 0.1],
            "printed_precision_decimals": 4,
        },
        {
            **reference,
            "p_s1_empty": 7 / 17,
            "note": "Printed P(S1 Empty) equals pi_S0 = 7/17, not a separate "
            "probability; throughputs are pi_S0 * (1/7) and pi_S1 * 1.",
        },
        {"dt_0_1_row": observed, "all_rows": rows, "stdout_lines": lines},
        {"abs_diff_vs_rounded_reference": diffs},
    )


def engine_snapshot(engine):
    """Capture the observable Phase 04 engine state.

    Args:
        engine: Baseline ``ProxelEngine`` instance.

    Returns:
        Snapshot dict of time, tree size, mass, loss and throughputs.
    """
    return {
        "current_time": float(engine.current_time),
        "num_proxels": len(engine.tree),
        "throughput_s0": float(engine.throughput_s0),
        "throughput_s1": float(engine.throughput_s1),
        "live_mass": float(sum(p.probability for p in engine.tree)),
        "accumulated_loss": float(engine.tree.accumulated_loss),
    }


def case_04_fresh_engine(modules, delta, case_id):
    """Run one fresh Phase 04 engine for 200 seconds.

    Args:
        modules: Baseline module mapping.
        delta: Engine step size in seconds.
        case_id: Stable case identifier.

    Returns:
        The Phase 04 case dict.
    """
    engine_module = modules["wafer_stochastic.engine"]
    engine = engine_module.ProxelEngine(dt=delta)
    throughputs = engine.run(total_time=200.0)
    snapshot = engine_snapshot(engine)
    accounted = snapshot["live_mass"] + snapshot["accumulated_loss"]
    mass_error = abs(accounted - 1.0)
    finite_nonnegative = all(
        math.isfinite(value) and value >= 0 for value in throughputs
    ) and all(
        math.isfinite(snapshot[key]) and snapshot[key] >= 0
        for key in ["live_mass", "accumulated_loss"]
    )
    correct = (
        finite_nonnegative and snapshot["current_time"] == 200.0 and mass_error <= 1e-9
    )
    return make_case(
        case_id,
        "04",
        "correct" if correct else "unexpected_failure",
        {
            "dt": delta,
            "total_time": 200.0,
            "fresh_engine": True,
            "max_mass_error": 1e-9,
        },
        {"total_time": 200.0, "accounted_mass": 1.0},
        {
            "throughputs": [float(throughputs[0]), float(throughputs[1])],
            "source_throughputs": {
                "source0": float(throughputs[0]),
                "source1": float(throughputs[1]),
            },
            **snapshot,
            "accounted_mass": accounted,
        },
        {"mass_error": mass_error},
        reason="Step sensitivity is recorded descriptively; no monotonicity "
        "or accuracy claim is made across step sizes."
        if correct
        else None,
    )


def case_04_large_step(modules):
    """Check that a dt=1000 step raises without updating the engine."""
    engine_module = modules["wafer_stochastic.engine"]
    engine = engine_module.ProxelEngine(dt=1000.0)
    before = engine_snapshot(engine)
    exception_type = None
    exception_message = None
    with capture_logs(["wafer_stochastic.engine", "chronochains.engine"]):
        try:
            engine.run(total_time=1000.0)
        except FloatingPointError as exc:
            exception_type = type(exc).__name__
            exception_message = str(exc)
    after = engine_snapshot(engine)
    unchanged = before == after
    correct = exception_type == "FloatingPointError" and unchanged
    return make_case(
        "04_large_step_raises",
        "04",
        "correct" if correct else "unexpected_failure",
        {"dt": 1000.0, "total_time": 1000.0, "fresh_engine": True},
        {"exception_type": "FloatingPointError", "engine_unchanged": True},
        {
            "exception_type": exception_type,
            "exception_message": exception_message,
            "before": before,
            "after": after,
            "unchanged": unchanged,
        },
        {"raised": exception_type is not None, "unchanged": unchanged},
        reason=None
        if correct
        else "Expected FloatingPointError with the engine state uncommitted.",
    )


def enumerate_hmm_paths(transitions, emissions, initial, observations):
    """Enumerate every hidden path with its raw probability.

    Args:
        transitions: State transition matrix as nested lists.
        emissions: Mapping state index to symbol probabilities.
        initial: Initial state probabilities.
        observations: Observation symbol sequence.

    Returns:
        List of ``(path_tuple, probability)`` sorted by descending
        probability then ascending path for deterministic ties.
    """
    count = len(initial)
    results = []
    for path in itertools.product(range(count), repeat=len(observations)):
        probability = float(initial[path[0]])
        probability *= float(emissions[path[0]].get(observations[0], 0.0))
        for index in range(1, len(path)):
            probability *= float(transitions[path[index - 1]][path[index]])
            probability *= float(emissions[path[index]].get(observations[index], 0.0))
        results.append((tuple(path), probability))
    results.sort(key=lambda item: (-item[1], item[0]))
    return results


def hmm_fixture(modules):
    """Build the contract Phase 05 two-state control model.

    Args:
        modules: Baseline module mapping.

    Returns:
        Tuple of solver, transitions, emissions and initial vector.
    """
    hmm_module = modules["wafer_stochastic.hmm_solver"]
    transitions = [[0.6, 0.4], [0.3, 0.7]]
    emissions = {
        0: {"OK": 0.9, "Defect": 0.1},
        1: {"OK": 0.95, "Defect": 0.05},
    }
    solver = hmm_module.HMMSolver(["S0", "S1"], transitions, emissions)
    return solver, transitions, emissions, np.array([0.6, 0.4])


def case_05_forward_control(modules):
    """Compare Forward against independent path enumeration."""
    solver, transitions, emissions, initial = hmm_fixture(modules)
    observations = ["Defect", "Defect", "Defect"]
    enumerated = enumerate_hmm_paths(transitions, emissions, initial, observations)
    reference_probability = sum(probability for _, probability in enumerated)
    observed = float(solver.solve_forward(observations, initial))
    error = abs(observed - reference_probability)
    return make_case(
        "05_forward_control",
        "05",
        "correct" if error <= TOLERANCE else "unexpected_failure",
        {
            "observations": observations,
            "initial_pi": [0.6, 0.4],
            "tolerance": TOLERANCE,
            "reference_method": "independent enumeration of all 8 hidden paths",
        },
        {"likelihood": reference_probability},
        {"likelihood": observed},
        {"abs_error": error},
    )


def case_05_viterbi_control(modules):
    """Compare Viterbi against independent path enumeration."""
    solver, transitions, emissions, initial = hmm_fixture(modules)
    observations = ["OK", "OK", "OK"]
    enumerated = enumerate_hmm_paths(transitions, emissions, initial, observations)
    reference_path, reference_probability = enumerated[0]
    path, probability = solver.solve_viterbi(observations, initial)
    error = abs(float(probability) - reference_probability)
    correct = list(path) == list(reference_path) and error <= TOLERANCE
    return make_case(
        "05_viterbi_control",
        "05",
        "correct" if correct else "unexpected_failure",
        {
            "observations": observations,
            "initial_pi": [0.6, 0.4],
            "tolerance": TOLERANCE,
            "reference_method": "independent enumeration of all 8 hidden paths",
        },
        {"path": list(reference_path), "probability": reference_probability},
        {"path": [int(item) for item in path], "probability": float(probability)},
        {"abs_error": error},
    )


def case_05_beam_control(modules):
    """Compare the top Beam result at k=2 against enumeration."""
    solver, transitions, emissions, initial = hmm_fixture(modules)
    observations = ["OK", "OK", "OK"]
    enumerated = enumerate_hmm_paths(transitions, emissions, initial, observations)
    reference_path, reference_probability = enumerated[0]
    beams = solver.solve_beam_search(observations, initial, k=2)
    top = beams[0] if beams else {"path": None, "prob": None}
    error = (
        abs(float(top["prob"]) - reference_probability)
        if top["prob"] is not None
        else None
    )
    correct = (
        top["path"] is not None
        and list(top["path"]) == list(reference_path)
        and error is not None
        and error <= TOLERANCE
    )
    return make_case(
        "05_beam_control",
        "05",
        "correct" if correct else "unexpected_failure",
        {
            "observations": observations,
            "initial_pi": [0.6, 0.4],
            "k": 2,
            "tolerance": TOLERANCE,
            "reference_method": "independent enumeration of all 8 hidden paths",
        },
        {"top_path": list(reference_path), "top_probability": reference_probability},
        {
            "top_path": [int(item) for item in top["path"]] if top["path"] else None,
            "top_probability": float(top["prob"]) if top["prob"] is not None else None,
            "beam_count": len(beams),
        },
        {"abs_error": error},
    )


def zero_transition_case(modules, algorithm):
    """Run one zero-transition HMM algorithm against enumeration.

    Args:
        modules: Baseline module mapping.
        algorithm: One of ``forward``, ``viterbi`` or ``beam``.

    Returns:
        The Phase 05 zero-transition case dict.
    """
    hmm_module = modules["wafer_stochastic.hmm_solver"]
    transitions = [[1.0, 0.0], [0.0, 1.0]]
    emissions = {
        0: {"OK": 0.9, "Defect": 0.1},
        1: {"OK": 0.95, "Defect": 0.05},
    }
    solver = hmm_module.HMMSolver(["S0", "S1"], transitions, emissions)
    initial = np.array([0.6, 0.4])
    observations = ["Defect", "Defect"]
    enumerated = enumerate_hmm_paths(transitions, emissions, initial, observations)
    reference_path, reference_top = enumerated[0]
    reference_probability = sum(probability for _, probability in enumerated)
    observed = {}
    reference = {}
    metrics = {}
    correct = False
    if algorithm == "forward":
        value = float(solver.solve_forward(observations, initial))
        error = abs(value - reference_probability)
        observed = {"likelihood": value}
        reference = {"likelihood": reference_probability}
        metrics = {"abs_error": error}
        correct = error <= TOLERANCE
    elif algorithm == "viterbi":
        path, probability = solver.solve_viterbi(observations, initial)
        error = abs(float(probability) - reference_top)
        observed = {
            "path": [int(item) for item in path],
            "probability": float(probability),
        }
        reference = {"path": list(reference_path), "probability": reference_top}
        metrics = {"abs_error": error}
        correct = list(path) == list(reference_path) and error <= TOLERANCE
    else:
        beams = solver.solve_beam_search(observations, initial, k=2)
        top = beams[0] if beams else {"path": None, "prob": None}
        error = (
            abs(float(top["prob"]) - reference_top) if top["prob"] is not None else None
        )
        observed = {
            "top_path": [int(item) for item in top["path"]]
            if top["path"] is not None
            else None,
            "top_probability": float(top["prob"]) if top["prob"] is not None else None,
        }
        reference = {
            "top_path": list(reference_path),
            "top_probability": reference_top,
        }
        metrics = {"abs_error": error}
        correct = (
            top["path"] is not None
            and list(top["path"]) == list(reference_path)
            and error is not None
            and error <= TOLERANCE
        )
    return make_case(
        f"05_zero_transition_{algorithm}",
        "05",
        "correct" if correct else "unexpected_failure",
        {
            "algorithm": algorithm,
            "transition_matrix": transitions,
            "emissions": {str(key): value for key, value in emissions.items()},
            "initial_pi": [0.6, 0.4],
            "observations": observations,
            "tolerance": TOLERANCE,
            "reference_method": "independent enumeration; zero transitions "
            "propagate exactly with no probability floor",
        },
        reference,
        observed,
        metrics,
        reason="Zero transitions are reported separately per algorithm; the "
        "preserved raw-probability solvers apply no epsilon floor.",
    )


def case_05_raw_underflow(modules):
    """Record raw-probability underflow lengths for a one-state model."""
    hmm_module = modules["wafer_stochastic.hmm_solver"]
    solver = hmm_module.HMMSolver(["S0"], [[1.0]], {0: {"OK": 0.5, "Defect": 0.5}})
    initial = np.array([1.0])
    rows = []
    for length in [100, 1000, 1074, 1075, 1200]:
        observations = ["OK"] * length
        forward = float(solver.solve_forward(observations, initial))
        _, viterbi_probability = solver.solve_viterbi(observations, initial)
        beams = solver.solve_beam_search(observations, initial, k=2)
        beam_probability = float(beams[0]["prob"]) if beams else None
        rows.append(
            {
                "length": length,
                "forward": forward,
                "viterbi_probability": float(viterbi_probability),
                "beam_top_probability": beam_probability,
                "log_likelihood": math.log(forward) if forward > 0 else None,
                "analytic_log_likelihood": -length * math.log(2),
            }
        )
    zero_lengths = [row["length"] for row in rows if row["forward"] == 0.0]
    pattern = (
        rows[0]["forward"] > 0
        and rows[1]["forward"] > 0
        and rows[2]["forward"] > 0
        and rows[3]["forward"] == 0.0
        and rows[4]["forward"] == 0.0
        and rows[4]["viterbi_probability"] == 0.0
    )
    return make_case(
        "05_raw_underflow_lengths",
        "05",
        "expected_limitation" if pattern else "unexpected_failure",
        {
            "model": "one state, transition 1, emission OK = 0.5",
            "lengths": [100, 1000, 1074, 1075, 1200],
            "analytic_log_likelihood": "-T * log(2)",
        },
        {
            "analytic_log_likelihood_per_length": [
                -value["length"] * math.log(2) for value in rows
            ]
        },
        {"lengths": rows},
        {"first_zero_forward_length": zero_lengths[0] if zero_lengths else None},
        reason="Preserved baseline: raw probabilities underflow to 0.0 at "
        "length 1075 while the analytic log likelihood remains finite.",
    )


def case_05_nonstochastic(modules):
    """Record acceptance of finite non-stochastic model parameters."""
    hmm_module = modules["wafer_stochastic.hmm_solver"]
    accepted = False
    error_type = None
    with contextlib.suppress(Exception):
        hmm_module.HMMSolver(["S0"], [[2.0]], {0: {"OK": 5.0, "Defect": 1.0}})
        accepted = True
    if not accepted:
        error_type = "rejected"
    return make_case(
        "05_nonstochastic_accepted",
        "05",
        "expected_limitation" if accepted else "unexpected_failure",
        {
            "transition_matrix": [[2.0]],
            "emissions": {"0": {"OK": 5.0, "Defect": 1.0}},
            "parameters_finite": True,
        },
        {"accepted": True},
        {"accepted": accepted, "error_type": error_type},
        {"constructor_validates_stochasticity": False},
        reason="Preserved baseline: the HMM constructor performs no "
        "stochasticity validation of finite parameters.",
    )


def case_05_no_posterior(modules):
    """Record the absent Forward-Backward posterior API."""
    solver, _, _, _ = hmm_fixture(modules)
    has_api = hasattr(solver, "solve_forward_backward")
    return make_case(
        "05_no_posterior_api",
        "05",
        "unsupported" if not has_api else "unexpected_failure",
        {"capability": "forward-backward posterior inference"},
        None,
        {"has_solve_forward_backward": bool(has_api)},
        {},
        reason="The baseline HMMSolver exposes no Forward-Backward posterior "
        "API; posterior inference is unsupported."
        if not has_api
        else None,
    )


def synthetic_trace(
    rng, trace_index, source_params=((150.0, 25.0), (120.0, 20.0)), events=128
):
    """Generate one synthetic trace from independent renewal clocks.

    ``rng`` is a single ``numpy`` Generator stream. Per trace the initial
    clock draws are taken for Source0 then Source1; per event the emission
    draw is taken first and only the firing clock then renews.

    Args:
        rng: Seeded numpy generator.
        trace_index: Zero-based trace number.
        source_params: Normal ``(location, scale)`` per source.
        events: Number of events to generate.

    Returns:
        Tuple of ``Time,Result`` frame and separate truth labels.
    """

    def positive_draw(location, scale):
        while True:
            value = float(rng.normal(location, scale))
            if value > 0:
                return value

    next_times = [
        positive_draw(*source_params[0]),
        positive_draw(*source_params[1]),
    ]
    times = []
    results = []
    truth = []
    for _ in range(events):
        source = 0 if next_times[0] <= next_times[1] else 1
        moment = next_times[source]
        result = "OK" if float(rng.random()) < 0.95 else "D"
        times.append(moment)
        results.append(result)
        truth.append(f"Source{source}")
        location, scale = source_params[source]
        next_times[source] = moment + positive_draw(location, scale)
    frame = pd.DataFrame({"Time": times, "Result": results})
    frame.attrs["trace_index"] = trace_index
    return frame, truth


def case_06_synthetic_teacher(modules):
    """Run seeded independent-truth teacher attribution for Phase 06."""
    proxel_module = modules["wafer_stochastic.hnmm_proxel"]
    rng = np.random.default_rng(20261224)
    per_trace = []
    pooled_truth = []
    pooled_predicted = []
    for trace_index in range(5):
        frame, truth = synthetic_trace(rng, trace_index)
        teacher = proxel_module.ProxelSimulation(
            dt=1,
            pruning_strategy="beam",
            beam_width=100,
            cache_dir=None,
        )
        labeled = teacher.memorize(
            frame.copy(), trace_name=f"synthetic_trace_{trace_index + 1}"
        )
        if len(labeled) != len(frame) or "Source_Label" not in labeled.columns:
            raise RuntimeError("teacher output is not aligned with input events")
        if labeled["Time"].tolist() != frame["Time"].tolist() or (
            labeled["Result"].tolist() != frame["Result"].tolist()
        ):
            raise RuntimeError("teacher output rows do not align with input events")
        predicted = [str(item) for item in labeled["Source_Label"].tolist()]
        counts = confusion_counts(truth, predicted)
        correct_count = sum(1 for a, b in zip(truth, predicted) if a == b)
        per_trace.append(
            {
                "trace_id": f"synthetic_{trace_index + 1}",
                "n_events": len(frame),
                "confusion": counts,
                "accuracy": correct_count / len(frame),
                "balanced_accuracy": balanced_accuracy(counts),
                "truth_counts": {label: truth.count(label) for label in SOURCE_LABELS},
            }
        )
        pooled_truth.extend(truth)
        pooled_predicted.extend(predicted)
    pooled_counts = confusion_counts(pooled_truth, pooled_predicted)
    pooled_correct = sum(1 for a, b in zip(pooled_truth, pooled_predicted) if a == b)
    return make_case(
        "06_synthetic_teacher_attribution",
        "06",
        "measured",
        {
            "seed": 20261224,
            "rng": "numpy.random.default_rng(20261224), single stream",
            "traces": 5,
            "events_per_trace": 128,
            "source_clocks": {
                "Source0": {"normal_location": 150, "normal_scale": 25},
                "Source1": {"normal_location": 120, "normal_scale": 20},
            },
            "positive_draws": "rejection-resample each Normal draw until > 0",
            "renewal": "only the firing clock renews; initial draws Source0 "
            "then Source1 per trace; per event emission draw then renewal draw",
            "emission": "OK with probability 0.95 for either source, else D",
            "teacher": {
                "dt": 1,
                "pruning_strategy": "beam",
                "beam_width": 100,
                "cache_dir": None,
            },
            "truth_fed_to_teacher": False,
            "teacher_input_columns": ["Time", "Result"],
        },
        {"aligned_labels_per_trace": 128, "confusion_label_order": SOURCE_LABELS},
        {"per_trace": per_trace, "pooled_confusion": pooled_counts},
        {
            "overall_accuracy": pooled_correct / len(pooled_truth),
            "balanced_accuracy": balanced_accuracy(pooled_counts),
        },
        reason="Descriptive measurement against independent synthetic truth; "
        "no accuracy threshold is asserted.",
    )


def case_06_bundled_student(modules, protocols_path, protocol_sha):
    """Run whole-protocol student agreement folds on bundled protocols."""
    proxel_module = modules["wafer_stochastic.hnmm_proxel"]
    features_module = modules["wafer_stochastic.features"]
    classifier_module = modules["wafer_stochastic.classifier"]
    raw = pd.read_csv(protocols_path)
    counts = {
        label: int((raw["Original_File"] == label).sum()) for label in PROTOCOL_ORDER
    }
    if counts != EXPECTED_PROTOCOL_COUNTS:
        raise RuntimeError(f"protocol group counts differ from pinned: {counts}")
    featured_frames = []
    for protocol_id in PROTOCOL_ORDER:
        subset = raw.loc[raw["Original_File"] == protocol_id].reset_index(drop=True)
        teacher = proxel_module.ProxelSimulation(
            dt=1,
            pruning_strategy="beam",
            beam_width=100,
            cache_dir=None,
        )
        labeled = teacher.memorize(
            subset[["Time", "Result"]].copy(), trace_name=protocol_id
        )
        if len(labeled) != len(subset):
            raise RuntimeError(f"teacher alignment failed for {protocol_id}")
        frame = subset.copy()
        frame["Source_Label"] = [str(item) for item in labeled["Source_Label"]]
        featured_frames.append(features_module.FeatureEngineer.process_batch(frame))
    folds = []
    for held_out in PROTOCOL_ORDER:
        train_frame = pd.concat(
            [
                frame
                for frame in featured_frames
                if frame["Original_File"].iloc[0] != held_out
            ],
            ignore_index=True,
        )
        holdout_frame = next(
            frame
            for frame in featured_frames
            if frame["Original_File"].iloc[0] == held_out
        )
        train_ids = [label for label in PROTOCOL_ORDER if label != held_out]
        student = classifier_module.XGBoostStudentModel(random_state=42)
        encoded_train = train_frame.assign(
            Source_Label=encode_source_labels(train_frame["Source_Label"].tolist())
        )
        student.train(encoded_train)
        prediction_frame = holdout_frame[STUDENT_FEATURES].copy()
        predicted = decode_source_labels(student.model.predict(prediction_frame))
        truth = [str(item) for item in holdout_frame["Source_Label"].tolist()]
        agreement = (
            sum(1 for a, b in zip(truth, predicted) if a == b) / len(truth)
            if truth
            else None
        )
        observed_labels = set(truth) | set(predicted)
        folds.append(
            {
                "held_out_protocol": held_out,
                "train_protocol_ids": train_ids,
                "train_count": len(train_frame),
                "held_out_count": len(holdout_frame),
                "confusion": confusion_counts(truth, predicted),
                "agreement": agreement,
                "truth_counts": {label: truth.count(label) for label in SOURCE_LABELS},
                "missing_classes": [
                    label for label in SOURCE_LABELS if label not in observed_labels
                ],
            }
        )
    agreements = [fold["agreement"] for fold in folds]
    mean_agreement = (
        sum(agreements) / len(agreements)
        if all(value is not None for value in agreements)
        else None
    )
    configured_features = classifier_module.XGBoostStudentModel(
        random_state=42
    ).features
    return make_case(
        "06_bundled_student_agreement",
        "06",
        "measured",
        {
            "teacher": {
                "dt": 1,
                "pruning_strategy": "beam",
                "beam_width": 100,
                "cache_dir": None,
            },
            "features": STUDENT_FEATURES,
            "baseline_student_features": configured_features,
            "random_state": 42,
            "splitter": "five whole-protocol folds; production CV splitter "
            "is not called or changed",
            "label_encoding": LABEL_TO_INT,
            "prediction_decoding": "integer predictions decoded back to "
            "Source0/Source1 for confusion tables",
            "prediction_frame_excludes": ["Original_File", "Source_Label"],
            "targets_are_teacher_labels_not_verified_truth": True,
        },
        {
            "protocol_sha256": EXPECTED_PROTOCOL_SHA256,
            "protocol_counts": EXPECTED_PROTOCOL_COUNTS,
            "confusion_label_order": SOURCE_LABELS,
        },
        {
            "protocol_sha256": protocol_sha,
            "protocol_counts": counts,
            "folds": folds,
        },
        {
            "mean_agreement": mean_agreement,
            "agreement_by_protocol": {
                fold["held_out_protocol"]: fold["agreement"] for fold in folds
            },
        },
        reason="Agreement with teacher labels on held-out protocols is "
        "descriptive; teacher labels are targets, not verified source truth.",
    )


def phase_case_functions(modules, protocols_path, protocol_sha):
    """Map phase numbers to ordered case callables.

    Args:
        modules: Baseline module mapping.
        protocols_path: Bundled protocols CSV path in the baseline.
        protocol_sha: Verified protocols digest.

    Returns:
        Mapping of two-digit phase to case callable list.
    """
    return {
        "01": [
            lambda: case_01_one_step_limiting(modules),
            lambda: case_01_periodic_flip(modules),
            lambda: case_01_reducible_identity(modules),
        ],
        "02": [
            lambda: case_02_analytical(modules),
            lambda: case_02_euler_errors(modules),
            lambda: case_02_oversized_step(modules),
        ],
        "03": [lambda: case_03_gspn_bridge(modules)],
        "04": [
            lambda: case_04_fresh_engine(modules, 20.0, "04_dt20"),
            lambda: case_04_fresh_engine(modules, 10.0, "04_dt10"),
            lambda: case_04_fresh_engine(modules, 5.0, "04_dt5"),
            lambda: case_04_large_step(modules),
        ],
        "05": [
            lambda: case_05_forward_control(modules),
            lambda: case_05_viterbi_control(modules),
            lambda: case_05_beam_control(modules),
            lambda: zero_transition_case(modules, "forward"),
            lambda: zero_transition_case(modules, "viterbi"),
            lambda: zero_transition_case(modules, "beam"),
            lambda: case_05_raw_underflow(modules),
            lambda: case_05_nonstochastic(modules),
            lambda: case_05_no_posterior(modules),
        ],
        "06": [
            lambda: case_06_synthetic_teacher(modules),
            lambda: case_06_bundled_student(modules, protocols_path, protocol_sha),
        ],
    }


def run_cases(modules, protocols_path, protocol_sha, selected_phases):
    """Execute selected phase cases, isolating unexpected failures.

    Args:
        modules: Baseline module mapping.
        protocols_path: Bundled protocols CSV path in the baseline.
        protocol_sha: Verified protocols digest.
        selected_phases: Ordered two-digit phase strings to run.

    Returns:
        Ordered list of sanitised case dicts.
    """
    grouped = phase_case_functions(modules, protocols_path, protocol_sha)
    cases = []
    for phase in selected_phases:
        for function in grouped[phase]:
            try:
                case = function()
            except Exception as exc:  # noqa: BLE001
                probe_id = f"{phase}_unexpected_error"
                case = make_case(
                    probe_id,
                    phase,
                    "unexpected_failure",
                    {},
                    None,
                    {
                        "error_type": type(exc).__name__,
                        "error_message": str(exc),
                    },
                    {},
                    reason="Case raised unexpectedly; see observed error.",
                )
            cases.append(sanitize(case))
    return cases


def build_parser():
    """Build the runner command-line parser.

    Returns:
        Configured ``argparse.ArgumentParser``.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-root", required=True)
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT_PATH),
        help="output JSON report path (default: %(default)s)",
    )
    parser.add_argument(
        "--phase",
        choices=["01", "02", "03", "04", "05", "06"],
        default=None,
    )
    return parser


def main(argv=None):
    """Run the Track B1 benchmark and write the JSON report.

    Args:
        argv: Optional argument list; defaults to ``sys.argv``.

    Returns:
        Exit code 0 (no unexpected failures), 1 (unexpected failure
        present) or 2 (setup or provenance error).
    """
    args = build_parser().parse_args(argv)
    try:
        modules, protocol_sha, protocols_path = import_baseline(args.baseline_root)
    except SetupError as exc:
        print(f"setup error: {exc}", file=sys.stderr)
        return 2
    selected = [args.phase] if args.phase else ["01", "02", "03", "04", "05", "06"]
    cases = run_cases(modules, protocols_path, protocol_sha, selected)
    report = {
        "schema_version": 1,
        "baseline_sha": PINNED_SHA,
        "runner_sha256": sha256_file(Path(__file__)),
        "python_version": platform.python_version(),
        "dependency_versions": dependency_versions(),
        "protocol_sha256": protocol_sha,
        "cases": cases,
    }
    cleaned = sanitize(report)
    text = json.dumps(cleaned, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_suffix(output_path.suffix + ".tmp")
    temporary_path.write_text(text, encoding="utf-8")
    os.replace(temporary_path, output_path)
    if any(case["status"] == "unexpected_failure" for case in cases):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
