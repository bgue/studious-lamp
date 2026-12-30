"""A register weld checked and voided through the web (P2-REGISTER S10): the scope item's figure
moves on a confirm, and a void with new travelers ends "CHANGED - check before work".

The register test world lives beside the register module's tests; it is loaded from there as a
package of its own name."""

from __future__ import annotations

import importlib
import importlib.util
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tl_adapters.backend import open_backend
from tl_adapters.db import DbTarget
from tl_api.app import create_app
from tl_api.ratelimit import SourceLimiter
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore
from tl_testkit.kit.world import (
    _PASSWORD,  # pyright: ignore[reportPrivateUsage]
    LEAD,
    SCOPE,
    WORKER,
)

_SPEC = importlib.util.spec_from_file_location(
    "s10_step_confirm", Path(__file__).with_name("test_web_step_confirm.py")
)
assert _SPEC is not None and _SPEC.loader is not None
_STEP = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_STEP)
OWN, Who, hidden = _STEP.OWN, _STEP.Who, _STEP.hidden

TESTS = Path(__file__).resolve().parents[2] / "tl-modules" / "techreg" / "tests"
NAME = "s10_techreg_tests"
PROJECT = SCOPE.removeprefix("project:")
P = f"/web/p/{PROJECT}"


def _load(module: str) -> Any:
    if NAME not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            NAME, TESTS / "__init__.py", submodule_search_locations=[str(TESTS)]
        )
        assert spec is not None and spec.loader is not None
        sys.modules[NAME] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[NAME])
    return importlib.import_module(f"{NAME}.{module}")


@pytest.fixture
def world(new_db: Callable[[], DbTarget]) -> Iterator[Any]:
    with _load("s4b_world").views_world(new_db()) as made:
        yield made


def _sign_in(world: Any, tmp_path: Path, name: str) -> Any:
    settings = ApiSettings(db_path=world.db, tokens_path=tmp_path / "tokens.json")
    app = create_app(
        open_backend(world.db),
        settings=settings,
        tokens=TokenStore(settings.tokens_path),
        source_limiter=SourceLimiter(10_000),
    )
    response = TestClient(app, base_url=OWN, follow_redirects=False).post(
        "/web/sign-in", data={"username": name, "password": _PASSWORD}, headers={"Origin": OWN}
    )
    token = response.headers.get("set-cookie", "").split(";")[0].partition("=")[2]
    assert response.status_code == 303 and token
    return Who(app, token)


def test_a_confirm_earns_and_a_void_with_new_travelers_ends_changed(
    world: Any, tmp_path: Path
) -> None:
    credit, flag = _load("test_credit_source"), _load("test_reconfig_flag")
    budget = credit.Budget(world)
    weld = budget.weld(6)
    budget.weld(2)
    traveler = world.traveler(weld)
    world.call("RecordStep", who=WORKER, traveler_id=traveler, step_key="fitup")
    assert credit.stored(world, budget.iwp) == "0.0"
    lead = _sign_in(world, tmp_path, LEAD)
    base = f"{P}/travelers/{credit.key_of(world, traveler)}"
    form = hidden(lead.get(f"{base}/steps/fitup/confirm").text)
    form.pop("csrf")
    answer = lead.post(f"{base}/steps/fitup/confirm", form)
    assert answer.status_code == 200 and "Confirmed" in answer.text, answer.text
    assert credit.stored(world, budget.iwp) == "15.0"

    flag.revise(world, weld, True)
    assert flag.banner(world, weld) == flag.CHANGED
    answer = lead.post(f"{base}/void", {"reason": "Revised"})
    assert answer.status_code == 200 and "Voided" in answer.text, answer.text
    assert credit.stored(world, budget.iwp) == "0.0"
    world.call("CreateTravelers", under=weld)
    assert flag.banner(world, weld) == flag.NORMAL
