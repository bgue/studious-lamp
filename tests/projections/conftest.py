"""Puts this directory and ``tests/extypes`` on ``sys.path`` (importlib mode), so the tests can
import ``subject_cases`` and the extension type world it uses."""

from __future__ import annotations

import sys
from pathlib import Path

for _path in (Path(__file__).parent, Path(__file__).parents[1] / "extypes"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))
