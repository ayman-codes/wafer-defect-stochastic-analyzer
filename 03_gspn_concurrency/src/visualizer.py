"""Legacy Phase 03 visualizer shim. Canonical implementation: wafer_stochastic.visualizers."""

import sys
from pathlib import Path

_PACKAGE_SRC = Path(__file__).resolve().parents[2] / "src"
if _PACKAGE_SRC.is_dir() and str(_PACKAGE_SRC) not in sys.path:
    sys.path.insert(0, str(_PACKAGE_SRC))

from wafer_stochastic.visualizers import render_erg_diagram

__all__ = ["render_erg_diagram"]

if __name__ == "__main__":
    render_erg_diagram()
