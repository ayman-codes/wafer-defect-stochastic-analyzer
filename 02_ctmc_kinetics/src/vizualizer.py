"""Legacy Phase 02 visualizer shim. Canonical implementation: wafer_stochastic.visualizers."""

import sys
from pathlib import Path

_PACKAGE_SRC = Path(__file__).resolve().parents[2] / "src"
if _PACKAGE_SRC.is_dir() and str(_PACKAGE_SRC) not in sys.path:
    sys.path.insert(0, str(_PACKAGE_SRC))

from wafer_stochastic.visualizers import render_rate_diagram

__all__ = ["render_rate_diagram"]

if __name__ == "__main__":
    states = ["Source 0", "Source 1"]
    Q = [[-0.5, 0.5], [0.3333, -0.3333]]
    render_rate_diagram(states, Q)
