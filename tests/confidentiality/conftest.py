"""Puts this directory on ``sys.path`` so ``test_twin_walk`` can import its helper (``twin_world``).

pytest runs in importlib mode (L-P0-I2-B1). The API harness is ``tl_testkit.api.harness``.
"""

from __future__ import annotations

import sys
from pathlib import Path

_HERE = str(Path(__file__).parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
