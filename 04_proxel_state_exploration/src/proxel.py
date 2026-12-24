"""Legacy Phase 04 proxel shim. Canonical implementation: wafer_stochastic.proxel_sim."""

import sys
from pathlib import Path

_PACKAGE_SRC = Path(__file__).resolve().parents[2] / "src"
if _PACKAGE_SRC.is_dir() and str(_PACKAGE_SRC) not in sys.path:
    sys.path.insert(0, str(_PACKAGE_SRC))

from wafer_stochastic.proxel_sim import MIN_PROB_THRESHOLD, Proxel, ProxelTree

__all__ = ["MIN_PROB_THRESHOLD", "Proxel", "ProxelTree"]
