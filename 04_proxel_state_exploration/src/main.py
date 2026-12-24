"""Legacy Phase 04 driver shim. Canonical pipeline: wafer_stochastic.proxel_pipeline."""

import sys
from pathlib import Path

_PACKAGE_SRC = Path(__file__).resolve().parents[2] / "src"
if _PACKAGE_SRC.is_dir() and str(_PACKAGE_SRC) not in sys.path:
    sys.path.insert(0, str(_PACKAGE_SRC))

from wafer_stochastic.proxel_pipeline import run_system_evaluation

__all__ = ["run_system_evaluation"]

if __name__ == "__main__":
    raise SystemExit(run_system_evaluation())
