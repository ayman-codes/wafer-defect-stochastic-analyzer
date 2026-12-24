"""Legacy Phase 01 driver shim. Canonical implementation: wafer_stochastic.dtmc_pipeline."""

import sys
from pathlib import Path

_PACKAGE_SRC = Path(__file__).resolve().parents[2] / "src"
if _PACKAGE_SRC.is_dir() and str(_PACKAGE_SRC) not in sys.path:
    sys.path.insert(0, str(_PACKAGE_SRC))

from wafer_stochastic.dtmc_pipeline import run_dtmc_demo, run_mcmc_verification

__all__ = ["run_dtmc_demo", "run_mcmc_verification"]

if __name__ == "__main__":
    run_dtmc_demo()
