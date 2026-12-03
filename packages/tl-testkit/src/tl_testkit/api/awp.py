"""The awp seed and the viewer rig of the awp API tests, as ``tl_testkit.api.awp`` (P2-UX2-FX2).

Moved out of ``packages/tl-api/tests/test_api_awp.py`` so that other tests (the confidentiality
walks, the progress and week tests, the twin walk) import it without a path into a test directory.
"""

from __future__ import annotations

import importlib
from types import ModuleType
from typing import Any

from tl_core.auth import sessions
from tl_mod_awp.worker import build_worker, requeue_orphans

from tl_testkit.api.harness import Harness

PASSWORD = "correct horse battery"
BASE = "/projects/P123/awp"
MADE_UP_ID = "01J0000000000000000000000Z"


def load_world() -> ModuleType:
    """The ``awp_world`` helper of the module tests (the seed ledger of S4)."""
    return importlib.import_module("tl_testkit.awp.awp_world")


def seed_awp(h: Harness, *, rollup: bool) -> Any:
    """The S4 seed on the harness ledger; ``rollup`` runs the worker on it as well."""
    target = h.target or h.db
    world = load_world().World(target)
    world.people()
    world.editions()
    world.seed()
    if rollup:
        requeue_orphans(target)
        with build_worker(target) as worker:
            worker.runner.run_until_idle()
    return world


class Rig:
    def __init__(self, h: Harness, world: Any) -> None:
        self.h = h
        self.world = world
        _, token = sessions.sign_in(h.backend, username="vera", password=PASSWORD)
        self.client = h.client_for(None)
        self.client.headers.update({"Authorization": f"Bearer {token}"})
        self.anonymous = h.client_for(None)

    def get(self, path: str, **params: Any) -> Any:
        return self.client.get(f"{BASE}{path}", params=params)

    def ok(self, path: str, **params: Any) -> Any:
        response = self.get(path, **params)
        assert response.status_code == 200, (path, response.text)
        return response.json()
