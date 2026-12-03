"""Fixtures of the tl-extract tests.

pytest imports test files by path here, so this directory is put on ``sys.path``; pyright finds it
through ``extraPaths``. ``check_extractor_contract`` is ``tl_testkit.contract.extractor``.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
