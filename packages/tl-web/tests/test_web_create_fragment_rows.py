"""The punch and RFI create forms take a fragment (ADR-0033 decision 3; P2-MOD3 T4b).

The punch row (``("RaisePunchItem", "")``) prefills its ``area`` with the place's ``location_text``;
the RFI row (``("RaiseTechnical", "rfi")``) takes no prefill, its ``xref`` is the place. A photo
create is one unit: an upload that does not exist (``upload_missing``, 422) and a photo older than
the window (``too_late``, 409) refuse the whole create. The world, the model makers and the photo
helpers are copies of ``test_web_create_fragment.py`` and ``test_web_create_punch.py``; this file
imports no other test module.
"""

from __future__ import annotations

import io
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from tl_core import confidentiality as cf
from tl_core.auth.module_roles import require_command_access
from tl_core.files import photo_window
from tl_core.files.uploads import PendingUploads
from tl_core.modules import ConfidentialSource
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_mod_documents.handlers.documents import RegisterDocument, handle_register_document
from tl_mod_models.module import COMMANDS
from tl_mod_models.names import MODEL
from tl_mod_models.names import VIEWPOINT as VIEWPOINT_TYPE

P = "/web/p/P123"
PUNCH = f"{P}/new/RaisePunchItem"
RFI = f"{P}/new/RaiseTechnical"
SCOPE = "project:P123"
LOCATOR = "https://files.example.com/plant/unit-1.ifc"
NEVER = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
MODEL_CLASS_TABLE = "mod3_model_class"
FIXTURES = Path(__file__).resolve().parents[3] / "schema" / "fixtures"
SPEC = {c.model.__name__: c for c in COMMANDS}
VIEW_JSON = json.dumps({"title": "Hall view", "body": {}})
NOW = datetime(2026, 12, 9, 12, 0, 0, tzinfo=UTC)
HOUR = timedelta(hours=1)
JPEG_HEAD = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01"
PUNCH_DATA = {"subject": "Touch up paint, grid C4", "category": "B"}
RFI_DATA = {
    "subject": "Beam B4 clash with duct",
    "question": "Can the duct drop below the beam at grid B4?",
    "potential_cost_impact": "unknown",
    "potential_schedule_impact": "no",
}


def jpeg(n: int) -> bytes:
    return (JPEG_HEAD + b"%08d" % n).ljust(120, b"x")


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


def field_value(body: str, name: str) -> str | None:
    """The ``value`` of the input or textarea named ``f-<name>`` (``None`` when it is absent)."""
    tag = re.search(rf'<(?:input|textarea|select)[^>]*id="f-{name}"[^>]*>', body)
    if tag is None:
        return None
    found = re.search(r'value="([^"]*)"', tag.group(0))
    return found.group(1) if found else ""


def normal(body: bytes, *extra: str) -> bytes:
    """A page with its per-render values (the CSRF and the idempotency key) and the given texts
    replaced, so two renders of one state compare equal."""
    out = re.sub(rb'name="csrf" value="[^"]*"', b'name="csrf" value="C"', body)
    out = re.sub(rb'name="idempotency_key" value="[^"]*"', b'name="idempotency_key" value="K"', out)
    for text_ in extra:
        out = out.replace(text_.encode(), b"F")
    return out


class Mod3:
    """What the tests open: the web world, the model makers, the photo holder and the readers."""

    def __init__(self, rw: Any) -> None:
        self.rw = rw
        self.world = rw.world
        self.seq = int(self.world.corr.scalar("SELECT COALESCE(MAX(seq), 0) FROM events"))
        self.old_files = {
            r["file_id"] for r in self.world.corr.rows("SELECT file_id FROM cur_files")
        }

    def model(self, title: str, restricted: bool = False) -> str:
        made = call(
            self.world, "ctl", "RegisterModel", title=title, storage="external", locator=LOCATOR
        )
        model = str(made.stream_id)
        # the source is closed for a model with no row: every model of this file has its class here
        cls = "restricted" if restricted else "internal"
        with self.world.backend(False) as uow:
            uow.conn().execute(
                text(f"INSERT INTO {MODEL_CLASS_TABLE} (id, cls) VALUES (:i, :c)"),
                {"i": model, "c": cls},
            )
        return model

    def scope(self, model: str, link: str | None, restricted: bool = False) -> str:
        """A scope titled "Level 2"; restricted: a stored scope on a restricted document of its own
        (a scope is hidden with that document), so the reader cannot read the scope itself."""
        more: dict[str, Any] = {"storage": "external", "locator": LOCATOR}
        if restricted:
            with (
                use_provider(DirectorySchemaProvider(FIXTURES)),
                cf.system_view(),
                self.world.backend(False) as uow,
            ):
                doc = str(
                    handle_register_document(
                        uow,
                        RegisterDocument(
                            actor="user:ctl", source="test", scope=SCOPE, number="DOC-SECRET",
                            title="Secret scope sheet", confidentiality="restricted",
                        ),
                    ).stream_id
                )  # fmt: skip
            more = {"storage": "stored", "document_id": doc, "locator": None}
        made = call(
            self.world, "ctl", "AddScope", model_id=model, title="Level 2", link_id=link, **more
        )
        return str(made.stream_id)

    def hold(self, body: bytes, actor: str = "user:uma") -> str:
        with self.world.backend(False) as uow:
            got = PendingUploads(self.world.store).receive(
                uow, actor=actor, project="P123", source=io.BytesIO(body)
            )
        return got.upload_id

    def raised(self, event: str) -> list[dict[str, Any]]:
        return self.world.corr.rows(
            "SELECT * FROM events WHERE event_type = :t AND seq > :s ORDER BY seq",
            t=event,
            s=self.seq,
        )

    def files(self) -> list[dict[str, Any]]:
        return [
            r
            for r in self.world.corr.rows("SELECT * FROM cur_files ORDER BY filename")
            if r["file_id"] not in self.old_files
        ]

    def count(self, record_type: str) -> int:
        return int(
            self.world.corr.scalar(
                "SELECT count(*) FROM cur_core_record WHERE type = :t", t=record_type
            )
        )

    def viewpoints(self) -> int:
        return self.count(VIEWPOINT_TYPE)

    def xrefs(self) -> list[dict[str, Any]]:
        rows = self.world.corr.rows("SELECT psets_json FROM cur_core_record")
        found = [json.loads(r["psets_json"] or "{}") for r in rows]
        return [p["xref"] for p in found if isinstance(p, dict) and "xref" in p]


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
    original = cf.confidential_sources  # pyright: ignore[reportPrivateImportUsage]
    monkeypatch.setattr(cf, "confidential_sources", lambda: [*original(), source])
    monkeypatch.setattr(photo_window, "CLOCK", lambda: NOW)
    return Mod3(req_world)


# --- the punch form ---------------------------------------------------------------------------


def test_punch_form_prefills_area_with_the_model_and_scope_titles(mod3: Mod3) -> None:
    rw = mod3.rw
    model = mod3.model("Plant Hall")
    scope = mod3.scope(model, rw.iwp["open"])
    fragment = frag(model, scope)
    web = rw.world.web("uma")
    response = web.client.post(
        f"{PUNCH}/form", data={"fragment": fragment, "viewpoint": VIEW_JSON}, headers=web.headers()
    )
    assert response.status_code == 200
    assert f'name="fragment" value="{fragment}"' in response.text
    area = field_value(response.text, "area") or ""
    assert "Plant Hall" in area and "Level 2" in area


def test_a_reader_of_the_model_not_of_the_scope_gets_the_model_title_alone(mod3: Mod3) -> None:
    rw = mod3.rw
    model = mod3.model("Plant Hall")
    scope = mod3.scope(model, rw.iwp["open"], restricted=True)  # the scope itself is restricted
    web = rw.world.web("uma")
    response = web.client.post(
        f"{PUNCH}/form", data={"fragment": frag(model, scope)}, headers=web.headers()
    )
    assert response.status_code == 200
    assert field_value(response.text, "area") == "Plant Hall"
    assert "Level 2" not in response.text


def test_a_readable_scope_on_a_restricted_iwp_gives_both_titles_and_no_link(mod3: Mod3) -> None:
    rw = mod3.rw
    model = mod3.model("Plant Hall")
    scope = mod3.scope(model, rw.iwp["hidden"])  # the scope is readable, the linked IWP is not
    web = rw.world.web("uma")
    response = web.client.post(
        f"{PUNCH}/form", data={"fragment": frag(model, scope)}, headers=web.headers()
    )
    assert response.status_code == 200
    assert field_value(response.text, "area") == "Plant Hall / Level 2"
    assert rw.iwp["hidden"] not in response.text and rw.iwp_key["hidden"] not in response.text


def test_punch_fragment_with_one_photo_writes_record_xref_viewpoint_and_photo_in_one_unit(
    mod3: Mod3,
) -> None:
    rw = mod3.rw
    model = mod3.model("Plant Hall")
    scope = mod3.scope(model, rw.iwp["open"])
    web = rw.world.web("uma")
    before = (len(mod3.raised("PunchItem.Raised")), mod3.viewpoints(), len(mod3.xrefs()))
    upload = mod3.hold(jpeg(1))
    data = {**PUNCH_DATA, "area": "Plant Hall, Level 2", "fragment": frag(model, scope),
            "viewpoint": VIEW_JSON, "upload_ids": [upload], "idempotency_key": "p-one"}  # fmt: skip
    response = web.client.post(PUNCH, data=data, headers=web.headers())
    assert response.status_code == 200, response.text
    made = mod3.raised("PunchItem.Raised")[-1]
    assert len(mod3.raised("PunchItem.Raised")) == before[0] + 1
    assert mod3.viewpoints() == before[1] + 1
    assert len(mod3.xrefs()) == before[2] + 1
    xref = mod3.xrefs()[-1]
    assert xref["fragment"] == frag(model, scope) and xref["viewpoint_id"]
    assert xref["location_text"] == "Plant Hall, Level 2"
    (photo,) = mod3.files()
    assert photo["record_id"] == made["stream_id"] and photo["status"] == "available"


@pytest.mark.parametrize(
    ("reason", "status", "posted"),
    [
        ("upload_missing", 422, {"upload_ids": ["0" * 26]}),
        ("too_late", 409, {"captured_at": (NOW - 169 * HOUR).isoformat()}),
    ],
)
def test_a_refused_photo_refuses_the_whole_punch_create(
    mod3: Mod3, reason: str, status: int, posted: dict[str, Any]
) -> None:
    rw = mod3.rw
    model = mod3.model("Plant Hall")
    scope = mod3.scope(model, rw.iwp["open"])
    web = rw.world.web("uma")
    upload = mod3.hold(jpeg(2)) if reason == "too_late" else None
    if upload is not None:
        posted = {**posted, "upload_ids": [upload]}
    events = rw.world.events()
    viewpoints = mod3.viewpoints()
    data = {**PUNCH_DATA, "area": "Plant Hall, Level 2", "fragment": frag(model, scope),
            "viewpoint": VIEW_JSON, **posted}  # fmt: skip
    response = web.client.post(PUNCH, data=data, headers=web.headers())
    assert response.status_code == status
    assert response.headers["X-Refusal-Reason"] == reason
    assert rw.world.events() == events
    assert mod3.viewpoints() == viewpoints
    assert mod3.raised("PunchItem.Raised") == []


# --- the RFI form -----------------------------------------------------------------------------


def test_rfi_form_with_a_fragment_has_no_prefill_and_no_title_of_the_model(mod3: Mod3) -> None:
    rw = mod3.rw
    model = mod3.model("Plant Hall")
    scope = mod3.scope(model, rw.iwp["open"])
    web = rw.world.web("uma")
    fragment = frag(model, scope)
    response = web.client.post(
        f"{RFI}/form", data={"variant": "rfi", "fragment": fragment, "viewpoint": VIEW_JSON},
        headers=web.headers(),
    )  # fmt: skip
    assert response.status_code == 200
    assert f'name="fragment" value="{fragment}"' in response.text
    for name in ("subject", "question", "proposed_solution", "discipline", "required_by"):
        assert not field_value(response.text, name), name
    assert "Plant Hall" not in response.text and "Level 2" not in response.text


def test_rfi_fragment_submit_writes_record_xref_and_viewpoint(mod3: Mod3) -> None:
    rw = mod3.rw
    model = mod3.model("Plant Hall")
    scope = mod3.scope(model, rw.iwp["open"])
    web = rw.world.web("uma")
    before = (len(mod3.raised("Technical.Defined")), mod3.viewpoints(), len(mod3.xrefs()))
    data = {**RFI_DATA, "variant": "rfi", "fragment": frag(model, scope), "viewpoint": VIEW_JSON,
            "idempotency_key": "rfi-one"}  # fmt: skip
    response = web.client.post(RFI, data=data, headers=web.headers())
    assert response.status_code == 200, response.text
    assert len(mod3.raised("Technical.Defined")) == before[0] + 1
    assert mod3.viewpoints() == before[1] + 1
    assert len(mod3.xrefs()) == before[2] + 1
    assert mod3.xrefs()[-1]["fragment"] == frag(model, scope)


# --- a hidden model and a missing model answer alike ---------------------------------------------


@pytest.mark.parametrize("route", ["form", "submit"])
@pytest.mark.parametrize("command", ["punch", "rfi"])
def test_a_hidden_and_a_missing_model_answer_alike_on_both_forms_and_routes(
    mod3: Mod3, command: str, route: str
) -> None:
    rw = mod3.rw
    hidden = mod3.model("Secret hall", restricted=True)
    scope = mod3.scope(hidden, rw.iwp["open"])
    web = rw.world.web("bob")
    path = PUNCH if command == "punch" else RFI
    base = PUNCH_DATA if command == "punch" else RFI_DATA
    if route == "form":
        path, base = f"{path}/form", {}
    events = rw.world.events()

    def ask(model: str) -> Any:
        data = {**base, "fragment": frag(model, scope), "viewpoint": VIEW_JSON}
        if command == "rfi" and route == "form":
            data["variant"] = "rfi"
        return web.client.post(path, data=data, headers=web.headers())

    shown, missing = ask(hidden), ask(NEVER)
    assert shown.status_code == missing.status_code
    assert shown.headers.get("content-type") == missing.headers.get("content-type")
    assert normal(shown.content, frag(hidden, scope)) == normal(missing.content, frag(NEVER, scope))
    assert rw.world.events() == events
