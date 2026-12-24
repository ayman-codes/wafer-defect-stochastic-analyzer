"""Implementer regression tests for the Phase 06 Proxel cache contract."""

import inspect

import pandas as pd
import pytest

from wafer_stochastic.hnmm_proxel import ProxelSimulation


def trace_a():
    """Return the first fixed five-row trace."""
    return pd.DataFrame(
        {
            "Time": [100.0, 220.0, 370.0, 490.0, 640.0],
            "Result": ["OK", "OK", "D", "OK", "D"],
        }
    )


def trace_b():
    """Return a changed equal-length five-row trace."""
    return pd.DataFrame(
        {
            "Time": [100.0, 300.0, 410.0, 700.0, 760.0],
            "Result": ["D", "OK", "OK", "D", "OK"],
        }
    )


def fresh_labels(trace, **kwargs):
    """Label a trace with caching disabled on a fresh solver."""
    sim = ProxelSimulation(
        dt=1.0, pruning_strategy="beam", beam_width=100, cache_dir=None
    )
    out = sim.memorize(trace.copy(), trace_name="fresh", log_interval=0, **kwargs)
    return out


def cached_sim(cache_dir):
    """Build a beam solver sharing the given cache directory."""
    return ProxelSimulation(
        dt=1.0, pruning_strategy="beam", beam_width=100, cache_dir=str(cache_dir)
    )


def test_cache_dir_is_keyword_only():
    """The cache directory argument must be passed by keyword."""
    param = inspect.signature(ProxelSimulation.__init__).parameters["cache_dir"]
    assert param.kind is inspect.Parameter.KEYWORD_ONLY
    assert param.default == "cache"


def test_changed_equal_length_trace_matches_fresh(tmp_path):
    """A changed trace of the same length is never served stale labels."""
    cache_dir = tmp_path / "cache"
    warm = cached_sim(cache_dir).memorize(trace_a(), trace_name="trace", log_interval=0)
    changed = cached_sim(cache_dir).memorize(
        trace_b(), trace_name="trace", log_interval=0
    )
    fresh = fresh_labels(trace_b())
    assert list(changed["Source_Label"]) == list(fresh["Source_Label"])
    assert list(warm["Source_Label"]) == list(fresh_labels(trace_a())["Source_Label"])


def test_shorter_trace_not_served_longer_cache(tmp_path):
    """A shorter input never receives a longer cached result."""
    cache_dir = tmp_path / "cache"
    cached_sim(cache_dir).memorize(trace_a(), trace_name="trace", log_interval=0)
    short = trace_b().iloc[:3].copy()
    out = cached_sim(cache_dir).memorize(short, trace_name="trace", log_interval=0)
    fresh = fresh_labels(short)
    assert len(out) == 3
    assert list(out["Source_Label"]) == list(fresh["Source_Label"])


def test_stats_and_labels_never_interchanged(tmp_path):
    """Stats output is never returned for a labelling request, or vice versa."""
    cache_dir = tmp_path / "cache"
    stats = cached_sim(cache_dir).memorize(
        trace_a(), trace_name="trace", log_interval=0, return_stats=True
    )
    assert "Source_Label" not in stats.columns
    assert {"Step", "Alive_Proxels", "Total_Mass"} <= set(stats.columns)
    labels = cached_sim(cache_dir).memorize(
        trace_a(), trace_name="trace", log_interval=0
    )
    assert list(labels["Source_Label"]) == list(fresh_labels(trace_a())["Source_Label"])
    stats_after = cached_sim(cache_dir).memorize(
        trace_a(), trace_name="trace", log_interval=0, return_stats=True
    )
    assert "Source_Label" not in stats_after.columns
    assert len(stats_after) == len(trace_a())


def test_reused_solver_object_uses_starting_dt_identity(tmp_path):
    """Evolved step dt must not change a reused solver's cache identity."""
    cache_dir = tmp_path / "cache"
    sim = cached_sim(cache_dir)
    sim.memorize(trace_a(), trace_name="trace", log_interval=0)
    changed = sim.memorize(trace_b(), trace_name="trace", log_interval=0)
    assert list(changed["Source_Label"]) == list(
        fresh_labels(trace_b())["Source_Label"]
    )


def test_none_cache_dir_disables_disk_cache(tmp_path):
    """cache_dir=None disables caching and writes nothing to disk."""
    sim = ProxelSimulation(
        dt=1.0, pruning_strategy="beam", beam_width=100, cache_dir=None
    )
    out_a = sim.memorize(trace_a(), trace_name="trace", log_interval=0)
    out_b = sim.memorize(trace_b(), trace_name="trace", log_interval=0)
    assert list(out_a["Source_Label"]) == list(fresh_labels(trace_a())["Source_Label"])
    assert list(out_b["Source_Label"]) == list(fresh_labels(trace_b())["Source_Label"])
    assert not list(tmp_path.rglob("*.csv"))


def test_malformed_cache_entry_is_recomputed(tmp_path):
    """A malformed cache file is rejected and recomputed, not returned."""
    cache_dir = tmp_path / "cache"
    sim = cached_sim(cache_dir)
    cache_path = sim.get_cache_filepath("trace", trace_a(), return_stats=False)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text("not,a,valid\ncache,row here\n", encoding="utf-8")
    out = cached_sim(cache_dir).memorize(trace_a(), trace_name="trace", log_interval=0)
    assert list(out["Source_Label"]) == list(fresh_labels(trace_a())["Source_Label"])


def test_first_delta_t_participates_in_cache_identity(tmp_path):
    """Inputs differing only in the first Delta_T are keyed separately."""
    cache_dir = tmp_path / "cache"
    base = trace_a()
    base["Delta_T"] = [100.0, 120.0, 150.0, 120.0, 150.0]
    altered = trace_a()
    altered["Delta_T"] = [900.0, 120.0, 150.0, 120.0, 150.0]
    cached_sim(cache_dir).memorize(base, trace_name="trace", log_interval=0)
    out = cached_sim(cache_dir).memorize(altered, trace_name="trace", log_interval=0)
    fresh = fresh_labels(altered)
    assert list(out["Source_Label"]) == list(fresh["Source_Label"])


def test_unknown_observation_rejected():
    """An observation outside the emission alphabet raises ValueError."""
    bad = pd.DataFrame({"Time": [100.0, 220.0], "Result": ["OK", "X"]})
    sim = ProxelSimulation(
        dt=1.0, pruning_strategy="beam", beam_width=100, cache_dir=None
    )
    with pytest.raises(ValueError):
        sim.memorize(bad, trace_name="trace", log_interval=0)
