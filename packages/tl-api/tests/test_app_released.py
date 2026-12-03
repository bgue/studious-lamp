"""A test's app does not outlive it (P2-UX1-UR4): FastAPI's callable caches must not pin apps.

Two tests in file order. This relies on `--dist loadfile`, which the gate pins: both run in
one worker, in order. The first builds an app and makes a request (which fills FastAPI's
caches with closures of the app), the second finds the app gone. The root conftest empties the
tables after every test; without that, a worker that builds an app per test grows without bound
(6 GB at 300 apps) and the next test on a small runner stalls.
"""

from __future__ import annotations

import gc
import weakref
from typing import Any

from tl_testkit.api.harness import Harness

_built: list[weakref.ReferenceType[Any]] = []


def test_first_builds_an_app_and_calls_it(harness: Harness) -> None:
    assert harness.client.post("/commands/CreateRecord", json={}).status_code in (403, 422)
    _built.append(weakref.ref(harness.app))
    assert _built[0]() is not None


def test_then_that_app_is_garbage() -> None:
    assert _built, "runs after test_first_builds_an_app_and_calls_it"
    gc.collect()
    assert _built[0]() is None
