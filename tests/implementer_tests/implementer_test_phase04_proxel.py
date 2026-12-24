"""Implementer regression tests for the approved Phase 04 fixes."""

import importlib.util
import math
import sys
from pathlib import Path

import pytest

from wafer_stochastic import engine as engine_module
from wafer_stochastic import proxel_pipeline
from wafer_stochastic.engine import ProxelEngine
from wafer_stochastic.physics import NormalHazard
from wafer_stochastic.proxel_sim import Proxel


@pytest.mark.parametrize("dt", [0.0, -1.0, math.nan, math.inf])
def test_engine_rejects_invalid_dt(dt):
    """Non-finite or non-positive dt is rejected with ValueError."""
    with pytest.raises(ValueError):
        ProxelEngine(dt=dt)


@pytest.mark.parametrize("sigma", [0.0, -1.0, math.nan, math.inf])
def test_hazard_rejects_invalid_sigma(sigma):
    """Non-finite or non-positive sigma is rejected with ValueError."""
    with pytest.raises(ValueError):
        NormalHazard(mu=150.0, sigma=sigma)


@pytest.mark.parametrize("total", [-1.0, math.nan, math.inf])
def test_run_rejects_invalid_total_time(total):
    """Non-finite or negative run lengths are rejected with ValueError."""
    engine = ProxelEngine(dt=10.0)
    with pytest.raises(ValueError):
        engine.run(total_time=total)


def test_run_zero_duration_is_noop():
    """A zero-duration run preserves the initial state exactly."""
    engine = ProxelEngine(dt=10.0)
    assert engine.run(total_time=0.0) == (0.0, 0.0)
    assert len(engine.tree) == 1
    assert engine.tree.proxels[0].probability == 1.0
    assert engine.current_time == 0.0


def test_large_step_raises_without_committing():
    """A step with a non-finite rate raises and leaves state untouched."""
    engine = ProxelEngine(dt=1000.0)
    with pytest.raises(FloatingPointError):
        engine.step()
    assert len(engine.tree) == 1
    assert engine.tree.proxels[0].probability == 1.0
    assert engine.throughput_s0 == 0.0
    assert engine.throughput_s1 == 0.0
    assert engine.current_time == 0.0


def test_aged_proxel_inf_rate_raises_without_committing():
    """An aged proxel producing an infinite rate cannot silently drop mass."""
    engine = ProxelEngine(dt=10.0)
    aged = Proxel(state=1, age_vector=(300.0, 300.0), probability=1.0)
    engine.tree.proxels = [aged]
    with pytest.raises(FloatingPointError):
        engine.step()
    assert engine.tree.proxels == [aged]
    assert engine.current_time == 0.0
    assert engine.throughput_s0 == 0.0
    assert engine.throughput_s1 == 0.0


def test_valid_steps_conserve_accounted_mass():
    """Valid runs keep finite throughputs and accounted probability mass."""
    engine = ProxelEngine(dt=20.0)
    throughput_s0, throughput_s1 = engine.run(total_time=200.0)
    assert math.isfinite(throughput_s0)
    assert math.isfinite(throughput_s1)
    accounted = sum(p.probability for p in engine.tree) + engine.tree.accumulated_loss
    assert accounted == pytest.approx(1.0, abs=1e-6)


def test_pipeline_reports_failure_to_stderr(monkeypatch, capsys):
    """The Phase 04 driver returns nonzero and reports failures on stderr."""

    class FailingEngine:
        def __init__(self, dt):
            self.dt = dt

        def run(self, total_time):
            raise FloatingPointError("forced failure")

    monkeypatch.setattr(engine_module, "ProxelEngine", FailingEngine)
    assert proxel_pipeline.run_system_evaluation() == 1
    assert "forced failure" in capsys.readouterr().err


def test_pipeline_success_returns_zero(monkeypatch):
    """The Phase 04 driver returns zero when every sweep step succeeds."""

    class OkEngine:
        def __init__(self, dt):
            self.dt = dt

        def run(self, total_time):
            return (1.0, 2.0)

    monkeypatch.setattr(engine_module, "ProxelEngine", OkEngine)
    assert proxel_pipeline.run_system_evaluation() == 0


def test_legacy_main_shim_reexports_driver():
    """The legacy Phase 04 script path re-exports the package driver."""
    repo_root = Path(__file__).resolve().parents[2]
    shim_path = repo_root / "04_proxel_state_exploration" / "src" / "main.py"
    spec = importlib.util.spec_from_file_location("legacy04_main", shim_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["legacy04_main"] = module
    spec.loader.exec_module(module)
    assert module.run_system_evaluation is proxel_pipeline.run_system_evaluation
