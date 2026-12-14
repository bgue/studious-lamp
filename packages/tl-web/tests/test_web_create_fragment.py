"""The create forms take a fragment (ADR-0033 decision 3; P2-MOD3 T4a).

A ``fragment`` posted to ``POST /web/p/{project}/new/{command}/form`` brings back the hidden fields
and a prefill (the record the place's scope stands for, if the reader may pick it); a ``fragment``
posted to ``POST /web/p/{project}/new/{command}`` runs ``CreateFromFragment`` with the row's command
as the target, in one unit of work. The world is ``req_world`` (an open IWP, another, a restricted
one, and the people of ``conftest.py``); the models and scopes are made here, and a model's class
is given by a source of its own (a model made restricted is one the reader lacks the class for).
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from sqlalchemy import text
from tl_core import confidentiality as cf
from tl_core.auth.module_roles import require_command_access
from tl_core.modules import ConfidentialSource
from tl_mod_models.module import COMMANDS
from tl_mod_models.names import MODEL
from tl_mod_models.names import VIEWPOINT as VIEWPOINT_TYPE

P = "/web/p/P123"
FORM = f"{P}/new/RaiseRequisition/form"
SUBMIT = f"{P}/new/RaiseRequisition"
SCOPE = "project:P123"
OWN = "http://127.0.0.1"
LOCATOR = "https://files.example.com/plant/unit-1.ifc"
NEVER = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
RAISED = "Requisition.Raised"
MODEL_CLASS_TABLE = "mod3_model_class"
SPEC = {c.model.__name__: c for c in COMMANDS}
HIDDEN_IWP_TITLE = "IWP hidden"
VIEW_JSON = json.dumps({"title": "Hall view", "body": {}})

LABOUR = {
    "variant": "labor", "subject": "Six pipefitters", "craft": "Pipefitter",
    "headcount": "6", "start_date": "2026-11-02", "end_date": "2026-11-13",
    "priority": "normal",
}  # fmt: skip
MATERIAL = {
    "variant": "material", "subject": "Gaskets", "qty": "40", "uom": "ea", "priority": "normal",
}  # fmt: skip
GENERAL = {
    "variant": "general", "subject": "Crane for the lift", "general_type": "crane_lift",
    "priority": "normal",
}  # fmt: skip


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
    """The fragment of a model (its external revision, floating), with its scope when given."""
    text_ = f"tlf:1/m/{model}@~"
    return text_ if scope is None else f"{text_}?s={scope}"


def picked(body: str) -> list[str]:
    """The values marked ``selected`` in the ``for_record_id`` select (the priority's default is
    another select's business)."""
    select = re.search(r'<select id="f-for_record_id".*?</select>', body)
    assert select is not None
    return re.findall(r'<option value="([^"]*)" selected', select.group(0))


def normal(body: bytes, *extra: str) -> bytes:
    """A page with its per-render values (the CSRF and the idempotency key) and the given texts
    replaced, so two renders of one state compare equal."""
    out = re.sub(rb'name="csrf" value="[^"]*"', b'name="csrf" value="C"', body)
    out = re.sub(rb'name="idempotency_key" value="[^"]*"', b'name="idempotency_key" value="K"', out)
    for text_ in extra:
        out = out.replace(text_.encode(), b"F")
    return out


def send(web: Any, path: str, data: dict[str, str] | None, **headers: str) -> Any:
    return web.client.post(path, data=data, headers=web.headers(**headers))


def good(model: str, link_scope: str | None, **more: str) -> dict[str, str]:
    """A labour submit with the fragment of ``model`` at its scope ``link_scope``."""
    return {**LABOUR, "for_record_id": "", "fragment": frag(model, link_scope), **more}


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
        # the source is closed for a model with no row (as the requisitions' one is): every model
        # of this file has its class written here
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

    def raised(self) -> list[dict[str, Any]]:
        return self.world.corr.rows(
            "SELECT * FROM events WHERE event_type = :t ORDER BY seq", t=RAISED
        )

    def count(self, record_type: str) -> int:
        return int(
            self.world.corr.scalar(
                "SELECT count(*) FROM cur_core_record WHERE type = :t", t=record_type
            )
        )

    def xrefs(self) -> list[dict[str, Any]]:
        rows = self.world.corr.rows("SELECT psets_json FROM cur_core_record")
        found = [json.loads(r["psets_json"] or "{}") for r in rows]
        return [p["xref"] for p in found if isinstance(p, dict) and "xref" in p]


@pytest.fixture
def item(req_world: Any) -> str:
    """A project item the material form may name (the key is unique in the world)."""
    return str(req_world.reqs.record("materials.ProjectItem", "ITEM-FRAG-1"))


@pytest.fixture
def mod3(req_world: Any, monkeypatch: pytest.MonkeyPatch) -> Mod3:
    """The requisition world, and a class source for models (a model made restricted is read by a
    cleared reader only: ``ada`` and ``ctl`` read it, ``uma`` and ``bob`` do not)."""
    with req_world.world.backend(False) as uow:
        uow.conn().execute(
            text(f"CREATE TABLE {MODEL_CLASS_TABLE} (id TEXT PRIMARY KEY, cls TEXT)")
        )
    source = ConfidentialSource(
        record_types=frozenset({MODEL}),
        table=MODEL_CLASS_TABLE, id_column="id", class_column="cls",
    )  # fmt: skip
    # the chain the requisitions world made (not exported: pyright is told so)
    original = cf.confidential_sources  # pyright: ignore[reportPrivateImportUsage]
    monkeypatch.setattr(cf, "confidential_sources", lambda: [*original(), source])
    return Mod3(req_world)


def test_form_with_fragment_prefills_the_readable_iwp(mod3: Mod3) -> None:
    rw = mod3.rw
    model = mod3.model("Plant Hall")
    scope = mod3.scope(model, rw.iwp["open"])
    web = rw.world.web("uma")
    fragment = frag(model, scope)
    response = send(web, FORM, {"variant": "labor", "fragment": fragment, "viewpoint": VIEW_JSON})
    body = response.text
    assert response.status_code == 200
    assert f'name="fragment" value="{fragment}"' in body
    assert 'name="viewpoint"' in body
    assert picked(body) == [rw.iwp_key["open"]]
    assert HIDDEN_IWP_TITLE not in body


def test_form_without_fragment_is_the_bare_form(mod3: Mod3) -> None:
    rw = mod3.rw
    model = mod3.model("Plant Hall")
    mod3.scope(model, rw.iwp["open"])
    web = rw.world.web("uma")
    bare = send(web, FORM, {"variant": "labor"})
    ignored = send(
        web, FORM, {"variant": "labor", "viewpoint": VIEW_JSON, "snapshot_upload_id": "x"}
    )
    assert bare.status_code == 200
    assert 'name="fragment"' not in bare.text and picked(bare.text) == []
    assert normal(bare.content) == normal(ignored.content)


def test_reader_of_the_model_not_of_the_iwp_sees_no_iwp(mod3: Mod3) -> None:
    rw = mod3.rw
    model = mod3.model("Plant Hall")
    scope = mod3.scope(model, rw.iwp["hidden"])
    response = send(rw.world.web("uma"), FORM, {"variant": "labor", "fragment": frag(model, scope)})
    assert response.status_code == 200
    assert picked(response.text) == []
    assert rw.iwp_key["hidden"] not in response.text
    assert HIDDEN_IWP_TITLE not in response.text


def test_reader_of_neither_gets_the_page_of_a_missing_model(mod3: Mod3) -> None:
    rw = mod3.rw
    hidden = mod3.model("Secret hall", restricted=True)
    scope = mod3.scope(hidden, rw.iwp["hidden"])
    web = rw.world.web("bob")
    shown = send(web, FORM, {"variant": "labor", "fragment": frag(hidden, scope)})
    missing = send(web, FORM, {"variant": "labor", "fragment": frag(NEVER, scope)})
    assert shown.status_code == missing.status_code == 200
    assert shown.headers.get("content-type") == missing.headers.get("content-type")
    assert normal(shown.content, frag(hidden, scope)) == normal(missing.content, frag(NEVER, scope))
    assert picked(shown.text) == []


@pytest.mark.parametrize("command", ["labor", "material", "general"])
def test_submit_writes_record_xref_and_viewpoint_in_one_unit(
    mod3: Mod3, item: str, command: str
) -> None:
    rw = mod3.rw
    model = mod3.model("Plant Hall")
    scope = mod3.scope(model, rw.iwp["open"])
    web = rw.world.web("uma")
    form = {"labor": LABOUR, "material": {**MATERIAL, "item_id": item}, "general": GENERAL}
    before = (len(mod3.raised()), mod3.count(VIEWPOINT_TYPE), len(mod3.xrefs()))
    data = {**form[command], "for_record_id": rw.iwp_key["open"], "fragment": frag(model, scope),
            "viewpoint": VIEW_JSON, "idempotency_key": f"k-{command}"}  # fmt: skip
    response = send(web, SUBMIT, data)
    assert response.status_code == 200, response.text
    assert "done" in response.text and response.headers.get("HX-Refresh") == "true"
    assert len(mod3.raised()) == before[0] + 1
    assert mod3.count(VIEWPOINT_TYPE) == before[1] + 1
    assert len(mod3.xrefs()) == before[2] + 1
    xref = mod3.xrefs()[-1]
    assert xref["fragment"] == frag(model, scope) and xref["viewpoint_id"]
    assert xref["location_text"] == "Plant Hall, Level 2"


def test_a_repeated_key_writes_once(mod3: Mod3) -> None:
    rw = mod3.rw
    model = mod3.model("Plant Hall")
    scope = mod3.scope(model, rw.iwp["open"])
    web = rw.world.web("uma")
    data = good(model, scope, for_record_id=rw.iwp_key["open"], viewpoint=VIEW_JSON,
                idempotency_key="k-repeat")  # fmt: skip
    before = len(mod3.raised())
    first = send(web, SUBMIT, data)
    second = send(web, SUBMIT, data)
    assert first.status_code == 200 and second.status_code == 200
    assert len(mod3.raised()) == before + 1
    assert mod3.count(VIEWPOINT_TYPE) == 1


def test_refusals_of_the_place_write_nothing_and_say_one_thing(mod3: Mod3) -> None:
    rw = mod3.rw
    hidden = mod3.model("Secret hall", restricted=True)
    scope = mod3.scope(hidden, rw.iwp["open"])
    web = rw.world.web("uma")
    events = rw.world.events()
    link = rw.iwp_key["open"]
    answers = [
        send(web, SUBMIT, good(hidden, scope, for_record_id=link)),
        send(web, SUBMIT, good(NEVER, scope, for_record_id=link)),
        send(web, SUBMIT, good("not a fragment", None, for_record_id=link)),
    ]
    assert answers[0].status_code >= 400
    assert {a.status_code for a in answers} == {answers[0].status_code}
    assert answers[0].text == answers[1].text == answers[2].text
    assert rw.world.events() == events


def test_a_bad_viewpoint_or_snapshot_is_422_and_writes_nothing(mod3: Mod3) -> None:
    rw = mod3.rw
    model = mod3.model("Plant Hall")
    scope = mod3.scope(model, rw.iwp["open"])
    web = rw.world.web("uma")
    events = rw.world.events()
    base = good(model, scope, for_record_id=rw.iwp_key["open"])
    bad_view = send(web, SUBMIT, {**base, "viewpoint": "{not json"})
    bad_snap = send(web, SUBMIT, {**base, "viewpoint": VIEW_JSON, "snapshot_upload_id": "no good!"})
    assert bad_view.status_code == 422 and "the view could not be read" in bad_view.text
    assert bad_snap.status_code == 422 and "add the snapshot again" in bad_snap.text
    assert rw.world.events() == events


def test_a_snapshot_without_s2_writes_nothing(mod3: Mod3) -> None:
    rw = mod3.rw
    model = mod3.model("Plant Hall")
    scope = mod3.scope(model, rw.iwp["open"])
    web = rw.world.web("uma")
    events = rw.world.events()
    data = good(model, scope, for_record_id=rw.iwp_key["open"], viewpoint=VIEW_JSON,
                snapshot_upload_id="0" * 26)  # fmt: skip
    send(web, SUBMIT, data)
    assert rw.world.events() == events


def test_posted_actor_requester_psets_and_scope_are_ignored(mod3: Mod3) -> None:
    rw = mod3.rw
    model = mod3.model("Plant Hall")
    scope = mod3.scope(model, rw.iwp["open"])
    web = rw.world.web("uma")
    before = len(mod3.raised())
    data = good(model, scope, for_record_id=rw.iwp_key["open"], requester="user:bob",
                actor="user:bob", psets="{}", scope="company", viewpoint=VIEW_JSON)  # fmt: skip
    response = send(web, SUBMIT, data)
    assert response.status_code == 200 and len(mod3.raised()) == before + 1
    made = mod3.raised()[-1]
    assert made["actor"] == "user:uma" and made["scope"] == SCOPE
    assert '"requester":"user:bob"' not in made["payload"]


def test_a_viewpoint_without_a_fragment_is_ignored(mod3: Mod3) -> None:
    rw = mod3.rw
    web = rw.world.web("uma")
    before = (len(mod3.raised()), mod3.count(VIEWPOINT_TYPE))
    response = send(web, SUBMIT, {**LABOUR, "for_record_id": rw.iwp_key["open"],
                                  "viewpoint": "{not json", "snapshot_upload_id": "x"})  # fmt: skip
    assert response.status_code == 200
    assert (len(mod3.raised()), mod3.count(VIEWPOINT_TYPE)) == (before[0] + 1, before[1])


def test_the_agent_is_401_and_a_csrf_less_submit_is_403(mod3: Mod3) -> None:
    rw = mod3.rw
    model = mod3.model("Plant Hall")
    scope = mod3.scope(model, rw.iwp["open"])
    data = good(model, scope, for_record_id=rw.iwp_key["open"], viewpoint=VIEW_JSON)
    agent = send(rw.world.web("bot"), SUBMIT, data)
    assert agent.status_code == 401
    person = rw.world.web("uma")
    no_csrf = person.client.post(SUBMIT, data=data, headers={"Origin": OWN})
    assert no_csrf.status_code == 403
