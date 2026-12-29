"""Legacy Phase 06 features shim. Canonical implementation: chronochains.features."""

import sys
from pathlib import Path

_PACKAGE_SRC = Path(__file__).resolve().parents[2] / "src"
if _PACKAGE_SRC.is_dir() and str(_PACKAGE_SRC) not in sys.path:
    sys.path.insert(0, str(_PACKAGE_SRC))

from chronochains.features import FeatureEngineer

__all__ = ["FeatureEngineer"]
