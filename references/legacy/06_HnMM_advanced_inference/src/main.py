"""Legacy Phase 06 driver shim. Canonical pipeline: chronochains.hnmm_pipeline."""

import sys
from pathlib import Path

_PACKAGE_SRC = Path(__file__).resolve().parents[2] / "src"
if _PACKAGE_SRC.is_dir() and str(_PACKAGE_SRC) not in sys.path:
    sys.path.insert(0, str(_PACKAGE_SRC))

from chronochains.hnmm_pipeline import execute_pipeline, generate_ground_truth, main

__all__ = ["execute_pipeline", "generate_ground_truth", "main"]

if __name__ == "__main__":
    raise SystemExit(main())
