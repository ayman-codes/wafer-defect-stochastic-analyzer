"""Legacy Phase 05 driver shim. Canonical pipeline: wafer_stochastic.hmm_pipeline."""

import sys
from pathlib import Path

_PACKAGE_SRC = Path(__file__).resolve().parents[2] / "src"
if _PACKAGE_SRC.is_dir() and str(_PACKAGE_SRC) not in sys.path:
    sys.path.insert(0, str(_PACKAGE_SRC))

from wafer_stochastic.hmm_pipeline import (
    execute_inference,
    get_most_likely_observations,
)

__all__ = ["execute_inference", "get_most_likely_observations"]

if __name__ == "__main__":
    execute_inference()
