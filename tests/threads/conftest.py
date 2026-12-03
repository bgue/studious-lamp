"""Fixtures of the thread tests.

pytest imports test files by path here, so this directory is put on ``sys.path``; pyright finds it
through ``extraPaths``. The contract checks (``check_parser_contract``, ``check_preview_shape``) are
``tl_testkit.contract.dispatch``.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from collections.abc import Callable  # noqa: E402

import pytest  # noqa: E402
from thread_world import thread_db  # noqa: E402
from tl_adapters.db import DbTarget  # noqa: E402


@pytest.fixture
def db(new_db: Callable[[], DbTarget]) -> DbTarget:
    return thread_db(new_db())
