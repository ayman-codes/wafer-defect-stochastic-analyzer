"""Legacy Phase 06 proxel shim. Canonical implementation: wafer_stochastic.hnmm_proxel."""

import sys
from pathlib import Path

_PACKAGE_SRC = Path(__file__).resolve().parents[2] / "src"
if _PACKAGE_SRC.is_dir() and str(_PACKAGE_SRC) not in sys.path:
    sys.path.insert(0, str(_PACKAGE_SRC))

from wafer_stochastic.hnmm_proxel import CACHE_VERSION, Proxel, ProxelSimulation

__all__ = ["CACHE_VERSION", "Proxel", "ProxelSimulation"]
