"""Focused tests for the Track B1 runner CLI and report contract."""

import hashlib
import importlib.util
import json
import math
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RUNNER_PATH = REPO_ROOT / "scripts" / "track_b1.py"
PINNED_SHA = "dd21e8d0a0abed9b8fef241660def2aafc1ed5ee"
EXPECTED_PROTOCOL_SHA256 = (
    "1342a128837f906f8dfe6e78ef0143939697183847402eb8d5f2c7fd16b802ec"
)


def run_runner(baseline_root, output_path, phase):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [
            sys.executable,
            str(RUNNER_PATH),
            "--baseline-root",
            str(baseline_root),
            "--output",
            str(output_path),
            "--phase",
            phase,
        ],
        check=False,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=env,
        timeout=300,
    )


def load_report(output_path):
    text = output_path.read_text(encoding="utf-8")
    assert "NaN" not in text
    assert "Infinity" not in text
    return json.loads(text)


def case_by_id(report, case_id):
    matches = [case for case in report["cases"] if case["id"] == case_id]
    assert len(matches) == 1
    return matches[0]


def assert_close_list(actual, expected, tol=1e-10):
    assert len(actual) == len(expected)
    for value, reference in zip(actual, expected):
        assert abs(value - reference) <= tol


def test_phase01_schema_and_analytic_values(tmp_path):
    output_path = tmp_path / "report01.json"
    result = run_runner(REPO_ROOT, output_path, "01")
    assert result.returncode == 0, result.stderr
    report = load_report(output_path)
    assert report["schema_version"] == 1
    assert report["baseline_sha"] == PINNED_SHA
    assert (
        report["runner_sha256"] == hashlib.sha256(RUNNER_PATH.read_bytes()).hexdigest()
    )
    assert report["python_version"].startswith("3.12")
    assert report["protocol_sha256"] == EXPECTED_PROTOCOL_SHA256
    for name in ["numpy", "scipy", "pandas", "scikit-learn", "xgboost"]:
        assert isinstance(report["dependency_versions"][name], str)
    assert {case["phase"] for case in report["cases"]} == {"01"}

    limiting = case_by_id(report, "01_one_step_limiting")
    assert limiting["status"] == "correct"
    assert_close_list(limiting["observed"]["one_step"], [0.6, 0.4])
    assert_close_list(limiting["observed"]["limiting"], [3 / 7, 4 / 7])
    assert limiting["metrics"]["stationary_residual_l1"] <= 1e-10

    periodic = case_by_id(report, "01_periodic_flip")
    assert periodic["status"] == "expected_limitation"
    assert periodic["observed"]["is_limiting"] is False
    assert periodic["observed"]["power_result"] is None
    assert_close_list(periodic["observed"]["stationary"], [0.5, 0.5])

    identity = case_by_id(report, "01_reducible_identity")
    assert identity["observed"]["direct_result"] is None
    assert_close_list(identity["observed"]["power_from_source0"], [1.0, 0.0])
    assert_close_list(identity["observed"]["power_from_source1"], [0.0, 1.0])


def test_phase02_analytical_euler_and_oversized_step(tmp_path):
    output_path = tmp_path / "report02.json"
    result = run_runner(REPO_ROOT, output_path, "02")
    assert result.returncode == 0, result.stderr
    report = load_report(output_path)

    analytical = case_by_id(report, "02_analytical")
    assert analytical["status"] == "correct"
    expected_s0 = 2 / 5 + (3 / 5) * math.exp(-5 * 8 / 6)
    assert abs(analytical["observed"]["prob_s0"] - expected_s0) <= 1e-10
    assert abs(analytical["observed"]["prob_s1"] - (1 - expected_s0)) <= 1e-10

    euler = case_by_id(report, "02_euler_errors")
    assert euler["status"] == "measured"
    errors = euler["observed"]["l1_errors"]
    assert [row["dt"] for row in errors] == [1.0, 0.5, 0.25, 0.125]
    assert all(
        math.isfinite(row["l1_error"]) and row["l1_error"] >= 0 for row in errors
    )

    oversized = case_by_id(report, "02_oversized_step")
    assert oversized["status"] == "expected_limitation"
    assert oversized["observed"]["exception_type"] == "ValueError"
    assert any(
        "Unstable Delta" in message for message in oversized["observed"]["warnings"]
    )


def test_phase05_controls_underflow_and_limitations(tmp_path):
    output_path = tmp_path / "report05.json"
    result = run_runner(REPO_ROOT, output_path, "05")
    assert result.returncode == 0, result.stderr
    report = load_report(output_path)

    forward = case_by_id(report, "05_forward_control")
    assert forward["status"] == "correct"
    assert forward["metrics"]["abs_error"] <= 1e-10

    viterbi = case_by_id(report, "05_viterbi_control")
    assert viterbi["status"] == "correct"
    assert viterbi["observed"]["path"] == [1, 1, 1]
    assert viterbi["metrics"]["abs_error"] <= 1e-10

    beam = case_by_id(report, "05_beam_control")
    assert beam["status"] == "correct"
    assert beam["observed"]["top_path"] == [1, 1, 1]
    assert beam["metrics"]["abs_error"] <= 1e-10

    underflow = case_by_id(report, "05_raw_underflow_lengths")
    assert underflow["status"] == "expected_limitation"
    rows = {row["length"]: row for row in underflow["observed"]["lengths"]}
    assert rows[100]["forward"] > 0
    assert rows[1000]["forward"] > 0
    assert rows[1074]["forward"] > 0
    assert rows[1075]["forward"] == 0.0
    assert rows[1075]["log_likelihood"] is None
    assert rows[1200]["forward"] == 0.0
    assert rows[1200]["viterbi_probability"] == 0.0
    assert abs(rows[1200]["analytic_log_likelihood"] + 1200 * math.log(2)) <= 1e-9

    nonstochastic = case_by_id(report, "05_nonstochastic_accepted")
    assert nonstochastic["status"] == "expected_limitation"
    assert nonstochastic["observed"]["accepted"] is True

    posterior = case_by_id(report, "05_no_posterior_api")
    assert posterior["status"] == "unsupported"
    assert posterior["observed"]["has_solve_forward_backward"] is False


def test_incorrect_provenance_rejected_without_overwriting(tmp_path):
    fake_root = tmp_path / "fake_baseline"
    data_dir = fake_root / "src" / "wafer_stochastic" / "data"
    data_dir.mkdir(parents=True)
    (data_dir / "protocols.csv").write_text("not the pinned data\n", encoding="utf-8")
    output_path = tmp_path / "prior_report.json"
    output_path.write_text("sentinel-prior-report", encoding="utf-8")
    result = run_runner(fake_root, output_path, "01")
    assert result.returncode == 2
    assert output_path.read_text(encoding="utf-8") == "sentinel-prior-report"


def load_runner_module():
    spec = importlib.util.spec_from_file_location("track_b1_runner", RUNNER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_runner_helpers_sanitize_and_confusion(tmp_path):
    module = load_runner_module()
    cleaned = module.sanitize(
        {"bad": float("nan"), "values": [float("inf"), 1.0, float("-inf")]}
    )
    assert cleaned == {"bad": None, "values": [None, 1.0, None]}
    counts = module.confusion_counts(
        ["Source0", "Source1", "Source1"],
        ["Source0", "Source0", "Source1"],
    )
    assert counts == [[1, 0], [1, 1]]
    assert module.encode_source_labels(["Source0", "Source1"]) == [0, 1]
    assert module.decode_source_labels([0, 1]) == ["Source0", "Source1"]
    target = tmp_path / "payload.bin"
    target.write_bytes(b"track-b1")
    assert module.sha256_file(target) == hashlib.sha256(b"track-b1").hexdigest()
