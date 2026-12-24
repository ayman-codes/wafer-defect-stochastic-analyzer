"""Legacy Phase 05 HMM shim. Canonical implementation: wafer_stochastic.hmm_solver."""

import sys
from pathlib import Path

_PACKAGE_SRC = Path(__file__).resolve().parents[2] / "src"
if _PACKAGE_SRC.is_dir() and str(_PACKAGE_SRC) not in sys.path:
    sys.path.insert(0, str(_PACKAGE_SRC))

from wafer_stochastic.hmm_solver import HMMSolver

__all__ = ["HMMSolver"]
