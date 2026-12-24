"""Legacy Phase 02 driver shim. Canonical pipeline: wafer_stochastic.ctmc_pipeline."""

import sys
from pathlib import Path

_PACKAGE_SRC = Path(__file__).resolve().parents[2] / "src"
if _PACKAGE_SRC.is_dir() and str(_PACKAGE_SRC) not in sys.path:
    sys.path.insert(0, str(_PACKAGE_SRC))

from wafer_stochastic.ctmc_pipeline import execute_kinetics_pipeline

__all__ = ["execute_kinetics_pipeline"]

if __name__ == "__main__":
    execute_kinetics_pipeline()
