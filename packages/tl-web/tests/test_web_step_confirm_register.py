"""A register weld checked and voided through the web (P2-REGISTER S10): the scope item's figure
moves on a confirm, and a void with new travelers ends "CHANGED - check before work".

The world is a project on the sample piping pack 1.1.0, its fit-up recorded without a form."""

from __future__ import annotations

import importlib.util
import re
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tl_adapters.backend import open_backend
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_api.app import create_app
from tl_api.ratelimit import SourceLimiter
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore
from tl_core import confidentiality as cf
from tl_core.services.links import AddLink, handle_add_link
from tl_core.util import new_ulid
from tl_mod_schemareg.errors import ImpactReviewRequiredError
from tl_mod_schemareg.handlers.adoption import AdoptSchemaPackage
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    SubmitSchemaPackage,
)
from tl_mod_schemareg.testing import ADMIN, RegistryWorld
from tl_mod_techreg.scan_card import provider
from tl_testkit.kit.world import LEAD, SCOPE, WORKER, KitWorld

_SPEC = importlib.util.spec_from_file_location(
    "s10_step_confirm", Path(__file__).with_name("test_web_step_confirm.py")
)
assert _SPEC is not None and _SPEC.loader is not None
_STEP = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_STEP)
OWN, Who, hidden = _STEP.OWN, _STEP.Who, _STEP.hidden

REPO = Path(__file__).resolve().parents[3]
NAME = "co.acme.techreg.piping"
PACK = f"{NAME}@1.1.0"
NO_FORM = "        evidence: {form: weld-fitup-record, version: 1}\n"
PROJECT = SCOPE.removeprefix("project:")
CHANGED = "CHANGED - check before work"


def _adopt_pack(registry: RegistryWorld) -> None:
    """Publish the pack with the fit-up form taken off, and adopt it on the project."""
    data = REPO / "dev" / "seed" / "demo_project" / "data" / f"{PACK}.yaml"
    content = data.read_text("utf-8")
    assert NO_FORM in content
    package_id = registry.do(DraftSchemaPackage, content=content.replace(NO_FORM, "")).stream_id
    registry.do(AnalyseSchemaPackage, package_id=package_id)
    registry.do(SubmitSchemaPackage, package_id=package_id)
    registry.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    registry.do(PublishSchemaPackage, ADMIN, package_id=package_id, auto_adopt=False)
    pin: dict[str, Any] = {"project": PROJECT, "package": NAME, "version": "1.1.0"}
    try:
        registry.do(AdoptSchemaPackage, ADMIN, **pin)
    except ImpactReviewRequiredError as exc:
        digest = re.findall(r"[0-9a-f]{64}", str(exc))[0]
        registry.do(AdoptSchemaPackage, ADMIN, impact_sha256=digest, **pin)


@pytest.fixture
def world(new_db: Callable[[], DbTarget]) -> Iterator[KitWorld]:
    target = new_db()
    create_schema(target)
    registry = RegistryWorld(target)
    with registry.installed():
        made = KitWorld(target, "techreg")
        made.people()
        try:
            _adopt_pack(registry)
            yield made
        finally:
            made.close()


def _item(world: KitWorld, item_type: str, **fields: Any) -> str:
    return str(world.call("CreateItem", item_type=item_type, pack=PACK, **fields).stream_id)


def _key(world: KitWorld, record: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))


def _banner(world: KitWorld, item: str) -> str:
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        viewer = cf.viewer_for_actor(conn, f"user:{LEAD}")
        card = provider().card(conn, item, viewer, datetime(2026, 12, 25, tzinfo=UTC))
    assert card is not None
    return card.banner


def _sign_in(world: KitWorld, tmp_path: Path, name: str) -> Any:
    from tl_testkit.kit.world import _PASSWORD  # pyright: ignore[reportPrivateUsage]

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
    world: KitWorld, tmp_path: Path
) -> None:
    budget, iwp = world.record("awp.ScopeItem"), world.record("awp.IWP")
    link = AddLink(
        actor=f"user:{LEAD}",
        source="test",
        scope=SCOPE,
        from_id=budget,
        to_id=iwp,
        relation="belongs_to",
        link_source="rule",
    )
    with cf.system_view(), open_uow(world.db) as uow:
        handle_add_link(uow, link, by_module=True)

    def earned() -> str:
        sql = "SELECT earned_pct FROM cur_awp_iwp_progress WHERE iwp_id = :i"
        return str(world.scalar(sql, i=iwp))

    line_data = {"class": "A1A", "size": 6, "service": "Crude feed", "fluid_code": "P"}
    key = f"L-{new_ulid()[-12:]}"
    line = _item(world, "piping.line", key=key, values={"piping_line": line_data})
    iso = _item(world, "piping.iso", key=f"I-{new_ulid()[-12:]}", parent_id=line)
    welds = []
    for size in (6, 2):
        values = {"size_in": size, "weld_type": "BW", "shop_or_field": "field"}
        welds.append(
            _item(
                world,
                "piping.weld",
                parent_id=iso,
                values={"weld": {**values, "pwht_required": False}},
                scope_item=_key(world, budget),
            )
        )
    weld = welds[0]
    route = {"route_package": NAME, "route_id": "cs-butt-weld", "route_version": 1}
    traveler = str(world.call("CreateTraveler", subject_id=weld, **route).stream_id)
    world.call("RecordStep", who=WORKER, traveler_id=traveler, step_key="fitup")
    assert earned() == "0.0"
    lead = _sign_in(world, tmp_path, LEAD)
    base = f"/web/p/{PROJECT}/travelers/{_key(world, traveler)}"
    form = hidden(lead.get(f"{base}/steps/fitup/confirm").text)
    form.pop("csrf")
    answer = lead.post(f"{base}/steps/fitup/confirm", form)
    assert answer.status_code == 200 and "Confirmed" in answer.text, answer.text
    assert earned() == "15.0"  # 6 x 15/75 of 8 inch-dia

    values = {"weld": {"pwht_required": True}}
    world.call("ReviseRegisterItem", item=weld, revision="B", values=values)
    assert _banner(world, weld) == CHANGED
    answer = lead.post(f"{base}/void", {"reason": "Revised"})
    assert answer.status_code == 200 and "Voided" in answer.text, answer.text
    assert earned() == "0.0"
    world.call("CreateTravelers", under=weld)
    assert _banner(world, weld) != CHANGED
