"""The planned-inspection create form on the web (P2-MOD3 T4b): ``PlanInspection``, the new row.

The row is ``("PlanInspection", "")``; its ``subject_id`` is a record field offering the IWPs and
CWPs the reader may read, prefilled from the place's link, and its ``area`` takes the place's
``location_text``. An inspection is planned online only: ``PlanInspection`` is in no
``offline_drafts`` set. The world and the model makers are copies of ``test_web_create_fragment.py``
so this file imports no other test module.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from sqlalchemy import text
from tl_core import confidentiality as cf
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.module_roles import require_command_access
from tl_core.modules import ConfidentialSource, load_modules
from tl_mod_models import MODULE
from tl_mod_models.module import COMMANDS
from tl_mod_models.names import MODEL
from tl_mod_models.names import VIEWPOINT as VIEWPOINT_TYPE
from tl_testkit.awp.awp_world import World as AwpWorld
from tl_tui.create_ui import CREATE_UI

P = "/web/p/P123"
NEW = f"{P}/new/PlanInspection"
FORM = f"{NEW}/form"
SCOPE = "project:P123"
LOCATOR = "https://files.example.com/plant/unit-1.ifc"
NEVER = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
MODEL_CLASS_TABLE = "mod3_model_class"
PLANNED = "quality.Inspection"
VIEW_JSON = json.dumps({"title": "Hall view", "body": {}})
SPEC = {c.model.__name__: c for c in COMMANDS}
ANSWERS = {"title": "Hold point, rebar grid B4", "point": "hold", "area": "", "planned_on": ""}


def call(world: Any, who: str, name: str, scope: str = SCOPE, **fields: Any) -> Any:
    """A command as ``who``: the access word first, then the handler as the actor's viewer."""
    spec = SPEC[name]
    cmd = spec.model(actor=f"user:{who}", source="test", scope=scope, **fields)
    with world.backend(False) as uow:
        conn = uow.conn()
        require_command_access(conn, cmd)
        with cf.use_viewer(cf.viewer_for_actor(conn, cmd.actor)):
            return spec.handler(uow, cmd)


def frag(model: str, scope: str | None = None) -> str:
    text_ = f"tlf:1/m/{model}@~"
    return text_ if scope is None else f"{text_}?s={scope}"


def options(body: str) -> list[str]:
    """The option values of the ``subject_id`` select."""
    select = re.search(r'<select id="f-subject_id".*?</select>', body, re.DOTALL)
    assert select is not None
    return re.findall(r'<option value="([^"]*)"', select.group(0))


def selected(body: str) -> list[str]:
    select = re.search(r'<select id="f-subject_id".*?</select>', body, re.DOTALL)
    assert select is not None
    return re.findall(r'<option value="([^"]*)" selected', select.group(0))


def normal(body: bytes, *extra: str) -> bytes:
    out = re.sub(rb'name="csrf" value="[^"]*"', b'name="csrf" value="C"', body)
    out = re.sub(rb'name="idempotency_key" value="[^"]*"', b'name="idempotency_key" value="K"', out)
    for text_ in extra:
        out = out.replace(text_.encode(), b"F")
    return out


class Mod3:
    """What the tests open: the web world, the model makers and the ledger readers."""

    def __init__(self, rw: Any) -> None:
        self.rw = rw
        self.world = rw.world

    def model(self, title: str, restricted: bool = False) -> str:
        made = call(
            self.world, "ctl", "RegisterModel", title=title, storage="external", locator=LOCATOR
        )
        model = str(made.stream_id)
        cls = "restricted" if restricted else "internal"
        with self.world.backend(False) as uow:
            uow.conn().execute(
                text(f"INSERT INTO {MODEL_CLASS_TABLE} (id, cls) VALUES (:i, :c)"),
                {"i": model, "c": cls},
            )
        return model

    def scope(self, model: str, link: str | None) -> str:
        made = call(
            self.world, "ctl", "AddScope", model_id=model, title="Level 2",
            storage="external", locator=LOCATOR, link_id=link,
        )  # fmt: skip
        return str(made.stream_id)

    def count(self, record_type: str) -> int:
        return int(
            self.world.corr.scalar(
                "SELECT count(*) FROM cur_core_record WHERE type = :t", t=record_type
            )
        )

    def keys(self, record_type: str) -> set[str]:
        rows = self.world.corr.rows(
            "SELECT key FROM cur_core_record WHERE type = :t", t=record_type
        )
        return {str(r["key"]) for r in rows}

    def xrefs(self) -> list[dict[str, Any]]:
        rows = self.world.corr.rows("SELECT psets_json FROM cur_core_record")
        found = [json.loads(r["psets_json"] or "{}") for r in rows]
        return [p["xref"] for p in found if isinstance(p, dict) and "xref" in p]


@pytest.fixture
def mod3(req_world: Any, monkeypatch: pytest.MonkeyPatch) -> Mod3:
    with req_world.world.backend(False) as uow:
        uow.conn().execute(
            text(f"CREATE TABLE {MODEL_CLASS_TABLE} (id TEXT PRIMARY KEY, cls TEXT)")
        )
    source = ConfidentialSource(
        record_types=frozenset({MODEL}),
        table=MODEL_CLASS_TABLE, id_column="id", class_column="cls",
    )  # fmt: skip
    original = cf.confidential_sources  # pyright: ignore[reportPrivateImportUsage]
    monkeypatch.setattr(cf, "confidential_sources", lambda: [*original(), source])
    return Mod3(req_world)


@pytest.fixture
def plant(mod3: Mod3) -> dict[str, str]:
    """The awp seed of the awp tests: areas (CWAs) A1 to A4 and six packages (CWPs) by title. Its
    ``Rack 12 piping`` is the released package the form offers; the keys are read back here."""
    sue = mod3.world.corr.rows("SELECT account_id FROM cur_account WHERE username = 'sue'")
    with mod3.world.backend(False) as uow:  # the awp seed writes as ``sue`` (the awp superuser)
        grant_module_role(
            uow,
            GrantModuleRole(
                actor="user:ada", source="test", account_id=str(sue[0]["account_id"]),
                project=SCOPE, module="awp", role="superuser", reason="test",
            ),
        )  # fmt: skip
    AwpWorld(mod3.world.target).seed()
    rows = mod3.world.corr.rows("SELECT id, key FROM cur_core_record")
    keys = {str(r["key"]): str(r["id"]) for r in rows}  # the CWA's key is ``awp.cwa@<code>``
    return {"cwp": "P123-CWP-PIP-0001", "cwa": keys["awp.cwa@A2"]}


def form(mod3: Mod3, who: str, fragment: str | None) -> Any:
    web = mod3.rw.world.web(who)
    data: dict[str, str] = {"viewpoint": VIEW_JSON}
    if fragment is not None:
        data["fragment"] = fragment
    return web.client.post(FORM, data=data, headers=web.headers())


# --- the form ---------------------------------------------------------------------------------


def test_the_form_offers_the_iwps_and_cwps_the_reader_may_read_and_selects_the_prefilled_iwp(
    mod3: Mod3, plant: dict[str, str]
) -> None:
    rw = mod3.rw
    model = mod3.model("Plant Hall")
    scope = mod3.scope(model, rw.iwp["open"])
    response = form(mod3, "uma", frag(model, scope))
    assert response.status_code == 200
    assert selected(response.text) == [rw.iwp_key["open"]]
    offered = set(options(response.text))
    assert {rw.iwp_key["open"], rw.iwp_key["other"], plant["cwp"]} <= offered
    assert rw.iwp_key["hidden"] not in offered and rw.iwp_key["hidden"] not in response.text
    assert "IWP hidden" not in response.text


def test_a_cwa_link_leaves_the_subject_field_empty(mod3: Mod3, plant: dict[str, str]) -> None:
    model = mod3.model("Plant Hall")
    scope = mod3.scope(model, plant["cwa"])
    response = form(mod3, "uma", frag(model, scope))
    assert response.status_code == 200
    assert selected(response.text) == []


def test_the_hidden_iwp_is_not_offered_and_a_submit_naming_it_writes_nothing(mod3: Mod3) -> None:
    rw = mod3.rw
    model = mod3.model("Plant Hall")
    scope = mod3.scope(model, rw.iwp["open"])
    web = rw.world.web("uma")
    events = rw.world.events()
    data = {**ANSWERS, "subject_id": rw.iwp_key["hidden"], "fragment": frag(model, scope),
            "viewpoint": VIEW_JSON, "idempotency_key": "ins-hidden"}  # fmt: skip
    response = web.client.post(NEW, data=data, headers=web.headers())
    assert response.status_code == 422
    assert "Subject: choose one of the listed records" in response.text
    assert rw.world.events() == events


# --- a fragment submit ------------------------------------------------------------------------


def test_a_fragment_submit_plans_the_inspection_and_writes_xref_and_viewpoint(mod3: Mod3) -> None:
    rw = mod3.rw
    model = mod3.model("Plant Hall")
    scope = mod3.scope(model, rw.iwp["open"])
    web = rw.world.web("uma")
    before = (mod3.count(PLANNED), mod3.count(VIEWPOINT_TYPE), len(mod3.xrefs()))
    keys_before = mod3.keys(PLANNED)
    data = {**ANSWERS, "subject_id": rw.iwp_key["open"], "fragment": frag(model, scope),
            "viewpoint": VIEW_JSON, "idempotency_key": "ins-one"}  # fmt: skip
    response = web.client.post(NEW, data=data, headers=web.headers())
    assert response.status_code == 200, response.text
    assert mod3.count(PLANNED) == before[0] + 1
    (new_key,) = mod3.keys(PLANNED) - keys_before
    assert new_key.startswith("P123-INS-")
    assert mod3.count(VIEWPOINT_TYPE) == before[1] + 1
    assert len(mod3.xrefs()) == before[2] + 1
    assert mod3.xrefs()[-1]["fragment"] == frag(model, scope)


def test_the_planned_inspection_is_not_an_offline_draft_of_the_models_module() -> None:
    (spec,) = [s for s in load_modules() if s.name == MODULE]
    drafts = {name for names in spec.offline_drafts.values() for name in names}
    assert "PlanInspection" not in drafts
    assert CREATE_UI[("PlanInspection", "")].page == "inspections"


# --- five readers and the agent on the form route ---------------------------------------------


@pytest.mark.parametrize("who", ["uma", "bob", "rob", "vera", "sue"])
def test_five_readers_see_the_same_page_for_a_hidden_and_a_missing_model(
    mod3: Mod3, plant: dict[str, str], who: str
) -> None:
    rw = mod3.rw
    hidden = mod3.model("Secret hall", restricted=True)
    scope = mod3.scope(hidden, rw.iwp["open"])
    shown = form(mod3, who, frag(hidden, scope))
    missing = form(mod3, who, frag(NEVER, scope))
    assert shown.status_code == missing.status_code
    assert normal(shown.content, frag(hidden, scope)) == normal(missing.content, frag(NEVER, scope))


def test_the_agent_is_401_on_the_form_route(mod3: Mod3) -> None:
    rw = mod3.rw
    model = mod3.model("Plant Hall")
    scope = mod3.scope(model, rw.iwp["open"])
    agent = form(mod3, "bot", frag(model, scope))
    assert agent.status_code == 401
