"""Driver for dev/demos/P2-MOD3.sh: demo clauses 1, 2, 3, 4 and 7 (ticket P2-MOD3-T7b1).

The web of the running ``tl serve`` at TL_DEMO_URL, driven with ``urllib`` as a browser does: a
sign-in cookie, the CSRF token of the last page, and the Origin header of each POST. The ledger in
TL_DB is read directly to prove what was written. The driver never imports ``dev.seed``.

Modes: ``labor`` (clause 1), ``others`` (clause 2), ``refuse`` (clause 3), ``prefill`` (clause 4),
``late`` (clause 7). Each mode prints ``ok <what>`` lines and a final ``RESULT <line>``. A miss
prints ``FAIL <what>`` to stderr and exits 1.
"""

from __future__ import annotations

import hashlib
import html
import http.cookiejar
import json
import os
import re
import secrets
import struct
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zlib
from collections.abc import Callable
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, NoReturn

from sqlalchemy import text
from tl_adapters.backend import open_backend
from tl_adapters.db import as_target

# Copied from dev/seed/demo_project/models.py (T7a pins them); the driver does not import the seed.
PROJECT = "P200"
SCOPE = f"project:{PROJECT}"
MODEL_PUBLIC = "MDL-0001 Tank farm unit model"
MODEL_HIDDEN = "MDL-0002 Crude transfer model"
SCOPE_LINKED = "Pump house, level 1"
SCOPE_PLAIN = "Pump house, level 2"
PERSON = "lhartmann"  # reads the public model and its linked IWP; reads neither model's hidden twin
CLEARED = "ipetrov"  # cleared for the restricted model
MISSING_ID = "01" + "Z" * 24  # a model id that exists nowhere (26 characters)
CSRF_META = re.compile(r'csrf-token" content="([^"]*)"')
PICKED = re.compile(r'<option value="([^"]*)" selected')


def ok(line: str) -> None:
    print(f"ok {line}", flush=True)


def miss(what: str) -> NoReturn:
    print(f"FAIL {what}", file=sys.stderr, flush=True)
    raise SystemExit(1)


def check(condition: bool, what: str) -> None:
    if not condition:
        miss(what)


class World:
    """The ledger in TL_DB, and the web at TL_DEMO_URL (password from P2_MOD3_PASSWORD)."""

    def __init__(self) -> None:
        self.target = as_target(os.environ["TL_DB"])
        self.backend = open_backend(self.target)
        self.url = os.environ["TL_DEMO_URL"]
        self.password = os.environ["P2_MOD3_PASSWORD"]

    def one(self, sql: str, **params: Any) -> Any:
        with self.backend(True) as uow:
            row = uow.conn().execute(text(sql), params).first()
        if row is None:
            miss(f"no row for {sql} {params}")
        return row

    def record_id(self, title: str) -> str:
        """The id of the P200 record with that title."""
        sql = "SELECT id FROM cur_core_record WHERE title = :v AND scope = :s AND NOT voided"
        return str(self.one(sql, v=title, s=SCOPE).id)

    def key_of(self, record_id: str) -> str:
        return str(self.one("SELECT key FROM cur_core_record WHERE id = :i", i=record_id).key)

    def events(self) -> int:
        return int(self.one("SELECT COUNT(*) AS n FROM events").n)

    def count_type(self, record_type: str) -> int:
        sql = "SELECT COUNT(*) AS n FROM cur_core_record WHERE type = :t AND NOT voided"
        return int(self.one(sql, t=record_type).n)

    def count_titled(self, title: str) -> int:
        sql = (
            "SELECT COUNT(*) AS n FROM cur_core_record "
            "WHERE title = :v AND scope = :s AND NOT voided"
        )
        return int(self.one(sql, v=title, s=SCOPE).n)

    def found(self, title: str) -> Any | None:
        """The P200 record with that title and its xref (columns, and ``location_text`` from the
        pset JSON, which has no promoted column), or ``None``."""
        sql = (
            "SELECT id, pset__xref__kind AS kind, pset__xref__document_id AS document_id, "
            "pset__xref__viewpoint_id AS viewpoint_id, pset__xref__scope_id AS scope_id, "
            "psets_json FROM cur_core_record WHERE title = :v AND scope = :s AND NOT voided"
        )
        with self.backend(True) as uow:
            row = uow.conn().execute(text(sql), {"v": title, "s": SCOPE}).first()
        if row is None:
            return None
        xref = json.loads(row.psets_json or "{}").get("xref", {})
        return SimpleNamespace(
            id=row.id,
            kind=row.kind,
            document_id=row.document_id,
            viewpoint_id=row.viewpoint_id,
            scope_id=row.scope_id,
            location_text=xref.get("location_text"),
        )

    def record_kind(self, record_id: str) -> Any | None:
        """The ``type`` and ``voided`` of a record, or ``None`` when there is no such record."""
        sql = "SELECT type, voided FROM cur_core_record WHERE id = :v"
        with self.backend(True) as uow:
            return uow.conn().execute(text(sql), {"v": record_id}).first()

    def files_of(self, record_id: str) -> list[tuple[str, str]]:
        """The ``(slot, status)`` of every attachment of a record (``cur_files``)."""
        sql = "SELECT slot, status FROM cur_files WHERE record_id = :r"
        with self.backend(True) as uow:
            rows = uow.conn().execute(text(sql), {"r": record_id}).all()
        return [(str(row.slot), str(row.status)) for row in rows]

    def linked_iwp(self, scope_id: str) -> tuple[str, str]:
        """The record id and the key of the IWP a scope is linked to (its ``link_id``)."""
        link = self.one("SELECT link_id FROM cur_models_scope WHERE id = :i", i=scope_id).link_id
        check(link is not None, "the scope is not linked to an IWP (the seed is not as pinned)")
        return str(link), self.key_of(str(link))

    def item_id(self) -> str:
        """A real ``materials.ProjectItem`` record id (a material submit needs one)."""
        sql = "SELECT id FROM cur_core_record WHERE type = 'materials.ProjectItem' AND NOT voided"
        return str(self.one(sql + " ORDER BY id LIMIT 1").id)

    def item_uom(self) -> str:
        """The unit of the item ``item_id`` names, as its project item row holds it."""
        row = self.one("SELECT uom FROM cur_materials_project_item WHERE id = :i", i=self.item_id())
        return str(row.uom)

    def close(self) -> None:
        self.backend.close()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Redirects are answers, not followed: a 303 is what the demo checks."""

    def redirect_request(
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        return None


class Web:
    """One person's browser: a cookie jar, the CSRF token of the last page, Origin on POST."""

    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")
        self.jar = http.cookiejar.CookieJar()
        handlers = [urllib.request.HTTPCookieProcessor(self.jar), _NoRedirect()]
        self.opener = urllib.request.build_opener(*handlers)
        self.token = ""

    def send(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        ctype: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        req = urllib.request.Request(self.base + path, data=body, method=method)
        for name, value in (headers or {}).items():
            req.add_header(name, value)
        if ctype is not None:
            req.add_header("Content-Type", ctype)
        try:
            with self.opener.open(req, timeout=120) as resp:
                status, raw, data = resp.status, resp.headers, resp.read()
        except urllib.error.HTTPError as err:
            status, raw, data = err.code, err.headers, err.read()
        return status, {k.lower(): v for k, v in raw.items()}, data

    def sign_in(self, who: str, password: str) -> None:
        body = urllib.parse.urlencode({"username": who, "password": password}).encode()
        status, _, _ = self.send(
            "POST", "/web/sign-in", body, "application/x-www-form-urlencoded", {"Origin": self.base}
        )
        check(status == 303, f"the {who} sign-in: expected 303, got {status}")
        self.get(f"/web/p/{PROJECT}/models")
        check(self.csrf() != "", f"no CSRF token on the Models page for {who}")

    def get(self, path: str) -> tuple[int, bytes]:
        status, _, data = self.send("GET", path)
        token = CSRF_META.search(data.decode("utf-8", "replace"))
        if token is not None:
            self.token = token.group(1)
        return status, data

    def csrf(self) -> str:
        """The CSRF token of the last page fetched."""
        return self.token

    def post(
        self, path: str, fields: list[tuple[str, str]], headers: dict[str, str] | None = None
    ) -> tuple[int, dict[str, str], bytes]:
        body = urllib.parse.urlencode(fields, doseq=True).encode()
        headers = {"Origin": self.base, "X-CSRF-Token": self.csrf(), **(headers or {})}
        return self.send("POST", path, body, "application/x-www-form-urlencoded", headers)

    def upload_photo(self, payload: bytes) -> str:
        """POST the bytes as a photo; the answer's upload id (201)."""
        fields = {"sha256": hashlib.sha256(payload).hexdigest(), "kind": "photo"}
        body, ctype = multipart(fields, "file", "photo.png", "image/png", payload)
        headers = {"Origin": self.base, "X-CSRF-Token": self.csrf()}
        status, _, data = self.send("POST", f"/web/uploads/p/{PROJECT}", body, ctype, headers)
        check(status == 201, f"the photo upload: expected 201, got {status}")
        return str(json.loads(data)["upload_id"])


def multipart(
    fields: dict[str, str], name: str, filename: str, ctype: str, payload: bytes
) -> tuple[bytes, str]:
    boundary = secrets.token_hex(16)
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
        for key, value in fields.items()
    ]
    head = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
    )
    parts.append(f"{head}Content-Type: {ctype}\r\n\r\n".encode() + payload + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def png_bytes() -> bytes:
    """A one-pixel PNG built from bytes (no file is read)."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00"))
        + chunk(b"IEND", b"")
    )


def signed_in(world: World, who: str) -> Web:
    web = Web(world.url)
    web.sign_in(who, world.password)
    return web


def frag(model_id: str, scope_id: str | None = None) -> str:
    """The fragment of a model (its external revision, floating), with its scope when given."""
    text_ = f"tlf:1/m/{model_id}@~"
    return text_ if scope_id is None else f"{text_}?s={scope_id}"


def viewpoint_json() -> str:
    """The posted ``viewpoint``: the ``ViewpointInput`` the route reads (``title`` and ``body``)."""
    camera = {
        "camera_view_point": {"x": 0.0, "y": 0.0, "z": 0.0},
        "camera_direction": {"x": 0.0, "y": 0.0, "z": -1.0},
        "camera_up_vector": {"x": 0.0, "y": 1.0, "z": 0.0},
        "field_of_view": 60.0,
    }
    body = {"perspective_camera": camera, "components": {"selection": [str(uuid.uuid4())]}}
    return json.dumps({"title": "Demo view", "body": body})


def key_token() -> str:
    return secrets.token_urlsafe(18)


def normal(body: bytes) -> str:
    """A page with its per-render values (CSRF, idempotency key, echoed fragment) made equal."""
    out = re.sub(rb'name="csrf" value="[^"]*"', b'name="csrf" value="C"', body)
    out = re.sub(rb'name="idempotency_key" value="[^"]*"', b'name="idempotency_key" value="K"', out)
    # the form echoes the posted fragment as a hidden input (what the reader sent, not a lookup)
    out = re.sub(rb'name="fragment" value="[^"]*"', b'name="fragment" value="F"', out)
    return out.decode("utf-8", "replace")


def labour(subject: str, fragment: str, viewpoint: str) -> list[tuple[str, str]]:
    return [
        ("variant", "labor"),
        ("fragment", fragment),
        ("viewpoint", viewpoint),
        ("subject", subject),
        ("craft", "Pipefitter"),
        ("headcount", "6"),
        ("start_date", "2027-01-11"),
        ("end_date", "2027-01-22"),
        ("priority", "normal"),
        ("for_record_id", ""),
        ("idempotency_key", key_token()),
    ]


def expect_done(status: int, body: bytes, label: str, what: str) -> None:
    check(
        status == 200 and f"{label}: done" in body.decode("utf-8", "replace"),
        f"{what}: not done ({status})",
    )


def chosen(body: bytes) -> list[str]:
    """The values marked ``selected`` in the ``for_record_id`` select."""
    select = re.search(r'<select id="f-for_record_id".*?</select>', body.decode(), re.S)
    check(select is not None, "the form has no for_record_id select")
    assert select is not None
    return PICKED.findall(select.group(0))


def form(web: Web, command: str, fields: list[tuple[str, str]]) -> bytes:
    status, _, body = web.post(f"/web/p/{PROJECT}/new/{command}/form", fields)
    check(status == 200, f"the {command} form: expected 200, got {status}")
    return body


def labor(world: World) -> None:
    model = world.record_id(MODEL_PUBLIC)
    scope = world.record_id(SCOPE_LINKED)
    web = signed_in(world, PERSON)
    body = form(
        web,
        "RaiseRequisition",
        [("variant", "labor"), ("fragment", frag(model, scope)), ("viewpoint", viewpoint_json())],
    )
    check(b'name="fragment"' in body, "the labour form carries no hidden fragment")
    ok("the labour form for the public model and the linked scope")
    before, views = world.events(), world.count_type("models.Viewpoint")
    subject = "MOD3 demo labour labor"
    status, _, body = web.post(
        f"/web/p/{PROJECT}/new/RaiseRequisition",
        labour(subject, frag(model, scope), viewpoint_json()),
    )
    expect_done(status, body, "Raise a labour requisition", "the labour create")
    row = world.found(subject)
    check(row is not None, "the labour requisition is not in the ledger")
    check(world.count_titled(subject) == 1, "more than one labour requisition with that subject")
    check(row.kind == "model", f"the xref kind is {row.kind!r}, not 'model'")
    check(str(row.document_id) == model, "the xref document is not the model")
    check(
        SCOPE_LINKED in (row.location_text or ""), "the xref location text does not name the scope"
    )
    check(world.count_type("models.Viewpoint") == views + 1, "no new models.Viewpoint record")
    check(row.viewpoint_id is not None, "the xref names no viewpoint")
    saved = world.record_kind(str(row.viewpoint_id))
    check(
        saved is not None and saved.type == "models.Viewpoint" and not saved.voided,
        "the xref viewpoint is not a live models.Viewpoint record",
    )
    check(str(row.scope_id) == scope, "the xref scope is not the linked scope")
    check(world.events() > before, "the create wrote no events")
    ok(f"one requisition {subject!r}: xref model and scope, one new viewpoint")
    status, page = web.get(f"/web/p/{PROJECT}/records/{row.id}?tab=locations")
    check(status == 200, f"the Locations tab: expected 200, got {status}")
    check(
        html.escape(row.location_text or "") in page.decode(),
        "the Locations tab does not list the place",
    )
    ok("the Locations tab of the record lists the place")
    print(
        "RESULT clause 1: labour create with fragment and viewpoint; xref and viewpoint "
        "written; Locations tab checked"
    )


def others(world: World) -> None:
    model = world.record_id(MODEL_PUBLIC)
    scope = world.record_id(SCOPE_LINKED)
    iwp_id, iwp_key = world.linked_iwp(scope)
    web = signed_in(world, PERSON)
    done: list[str] = []
    for command, variant, subject in (
        ("RaiseRequisition", "material", "MOD3 demo material"),
        ("RaiseRequisition", "general", "MOD3 demo general"),
    ):
        fields = [
            ("variant", variant),
            ("fragment", frag(model, scope)),
            ("viewpoint", viewpoint_json()),
            ("subject", subject),
            ("priority", "normal"),
            ("for_record_id", ""),
            ("need_by", ""),
            ("idempotency_key", key_token()),
        ]
        if variant == "material":
            fields += [("item_id", world.item_id()), ("qty", "40"), ("uom", world.item_uom())]
            label = "Raise a material requisition"
        else:
            fields += [("general_type", "crane_lift")]
            label = "Raise a general requisition"
        status, _, body = web.post(f"/web/p/{PROJECT}/new/{command}", fields)
        expect_done(status, body, label, f"the {variant} create")
        row = world.found(subject)
        check(
            row is not None and row.kind == "model", f"the {variant} requisition has no model xref"
        )
        done.append(variant)
        ok(f"the {variant} requisition: xref model")
    # a punch item with one photo: the photo is uploaded first, then named on the submit
    upload_id = web.upload_photo(png_bytes())
    punch = "MOD3 demo punch"
    status, _, body = web.post(
        f"/web/p/{PROJECT}/new/RaisePunchItem",
        [
            ("subject", punch),
            ("description", ""),
            ("area", ""),
            ("system", ""),
            ("due_on", ""),
            ("category", "B"),
            ("upload_ids", upload_id),
            ("captured_at", datetime.now(UTC).isoformat(timespec="seconds")),
            ("idempotency_key", key_token()),
        ],
    )
    expect_done(status, body, "Raise a punch item", "the punch create")
    made = world.found(punch)
    check(made is not None, "the punch item is not in the ledger")
    check(
        world.files_of(str(made.id)) == [("photo", "available")],
        "the punch item does not hold exactly one available file, in the photo slot",
    )
    done.append("punch with one photo")
    ok("the punch item with one photo")
    rfi = "MOD3 demo rfi"
    status, _, body = web.post(
        f"/web/p/{PROJECT}/new/RaiseTechnical",
        [
            ("variant", "rfi"),
            ("subject", rfi),
            ("question", "Is the valve rated for the line?"),
            ("proposed_solution", ""),
            ("discipline", ""),
            ("required_by", ""),
            ("potential_cost_impact", "unknown"),
            ("potential_schedule_impact", "unknown"),
            ("idempotency_key", key_token()),
        ],
    )
    expect_done(status, body, "Raise an RFI", "the RFI create")
    check(world.found(rfi) is not None, "the RFI is not in the ledger")
    done.append("rfi")
    ok("the RFI")
    inspection = "MOD3 demo inspection"
    status, _, body = web.post(
        f"/web/p/{PROJECT}/new/PlanInspection",
        [
            ("title", inspection),
            ("subject_id", iwp_key),
            ("point", "review"),
            ("area", ""),
            ("planned_on", ""),
            ("idempotency_key", key_token()),
        ],
    )
    expect_done(status, body, "Plan an inspection", "the inspection plan")
    check(world.found(inspection) is not None, "the inspection is not in the ledger")
    ok(f"the inspection planned on the linked IWP {iwp_id[:8]}")
    print(
        f"RESULT clause 2: {', '.join(done)} and inspection on the linked IWP; photo "
        "sent as upload_ids"
    )


def refuse(world: World) -> None:
    hidden = world.record_id(MODEL_HIDDEN)
    missing_web = signed_in(world, PERSON)
    before = world.events()
    subject = "MOD3 demo labour refuse"
    s_hidden, _, b_hidden = missing_web.post(
        f"/web/p/{PROJECT}/new/RaiseRequisition", labour(subject, frag(hidden), viewpoint_json())
    )
    s_missing, _, b_missing = missing_web.post(
        f"/web/p/{PROJECT}/new/RaiseRequisition",
        labour(subject, frag(MISSING_ID), viewpoint_json()),
    )
    check(s_hidden == s_missing, f"a hidden model answers {s_hidden}, a missing one {s_missing}")
    check(
        normal(b_hidden) == normal(b_missing),
        "a hidden model's answer differs from a missing model's",
    )
    check(MODEL_HIDDEN not in b_hidden.decode(), "the refusal names the hidden model")
    check(world.events() == before, "the refused create by lhartmann wrote")
    ok(f"lhartmann gets the missing model's answer ({s_hidden}), nothing written")
    cleared = signed_in(world, CLEARED)
    before = world.events()
    status, _, body = cleared.post(
        f"/web/p/{PROJECT}/new/RaiseRequisition", labour(subject, frag(hidden), viewpoint_json())
    )
    check(status == 422, f"the cleared reader: expected 422, got {status}")
    check(
        "stricter than this record" in body.decode(),
        "the cleared reader's refusal is not the guard's text",
    )
    check(world.events() == before, "the refused create by ipetrov wrote")
    check(world.count_titled(subject) == 0, "a refused labour requisition is in the ledger")
    ok("ipetrov: the model is stricter than the record (422), nothing written")
    print(
        "RESULT clause 3: lhartmann gets the missing-model answer; ipetrov refused by the "
        "xref guard; nothing written"
    )


def prefill(world: World) -> None:
    model = world.record_id(MODEL_PUBLIC)
    scope = world.record_id(SCOPE_LINKED)
    plain = world.record_id(SCOPE_PLAIN)
    hidden = world.record_id(MODEL_HIDDEN)
    web = signed_in(world, PERSON)
    _, link_key = world.linked_iwp(scope)
    fields = lambda fragment: [("variant", "labor"), ("fragment", fragment), ("viewpoint", "")]  # noqa: E731
    linked = form(web, "RaiseRequisition", fields(frag(model, scope)))
    check(chosen(linked) == [link_key], f"the linked IWP is not selected ({chosen(linked)})")
    ok("the linked IWP is the selected option of the For select")
    check(
        chosen(form(web, "RaiseRequisition", fields(frag(model, plain)))) == [],
        "a plain scope selects an IWP",
    )
    check(
        chosen(form(web, "RaiseRequisition", fields(frag(model)))) == [],
        "a model with no scope selects an IWP",
    )
    ok("the plain scope and the model with no scope select nothing")
    status_hidden, _, body_hidden = web.post(
        f"/web/p/{PROJECT}/new/RaiseRequisition/form", fields(frag(hidden, scope))
    )
    status_missing, _, body_missing = web.post(
        f"/web/p/{PROJECT}/new/RaiseRequisition/form", fields(frag(MISSING_ID, scope))
    )
    check(
        status_hidden == status_missing,
        "the restricted model's form status differs from a missing model's",
    )
    check(
        normal(body_hidden) == normal(body_missing),
        "the restricted model's form is not the missing-model page",
    )
    ok("the restricted model's form is the missing-model page")
    punch = form(web, "RaisePunchItem", [("fragment", frag(model, scope)), ("viewpoint", "")])
    tag = re.search(r'<input[^>]*name="area"[^>]*>', punch.decode())
    check(tag is not None, "the punch form has no area input")
    assert tag is not None
    check(
        f'value="{MODEL_PUBLIC} / {SCOPE_LINKED}"' in tag.group(0),
        "the punch area is not model / scope",
    )
    ok("the punch area input reads the model title and the scope title")
    print(
        "RESULT clause 4: linked IWP selected; plain and no-scope select nothing; "
        "restricted model is the missing-model page; punch area prefilled. "
        "Not demoable: reader of the model but "
        "not the IWP (no awp type is a confidential source), proved by "
        "test_web_create_fragment.py"
    )


def late(world: World) -> None:
    web = signed_in(world, PERSON)
    key = key_token()
    subject = "MOD3 demo labour late"
    fields = [
        ("variant", "labor"),
        ("subject", subject),
        ("craft", "Pipefitter"),
        ("headcount", "6"),
        ("start_date", "2027-01-11"),
        ("end_date", "2027-01-22"),
        ("priority", "normal"),
        ("for_record_id", ""),
        ("idempotency_key", key),
    ]
    first, _, _ = web.post(f"/web/p/{PROJECT}/new/RaiseRequisition", fields)
    second, _, _ = web.post(f"/web/p/{PROJECT}/new/RaiseRequisition", fields)
    check(first == second, f"a repeated key answers {first} then {second}")
    check(world.count_titled(subject) == 1, "a repeated key wrote more than once")
    ok(f"a repeated idempotency key writes once ({first} both times)")
    punch = "MOD3 demo punch late"
    before = world.events()
    never = "01" + "Z" * 24
    status, headers, _ = web.post(
        f"/web/p/{PROJECT}/new/RaisePunchItem",
        [
            ("subject", punch),
            ("category", "B"),
            ("upload_ids", never),
            ("captured_at", datetime.now(UTC).isoformat(timespec="seconds")),
            ("idempotency_key", key_token()),
        ],
    )
    check(status == 422, f"a never-uploaded photo: expected 422, got {status}")
    check(
        headers.get("x-refusal-reason") == "upload_missing",
        "a never-uploaded photo is not upload_missing",
    )
    check(world.events() == before, "a refused punch with a missing photo wrote")
    ok("a punch with a photo never uploaded: 422 upload_missing, nothing written")
    photo = web.upload_photo(png_bytes())
    old = "2020-01-01T00:00:00+00:00"  # older than the late window (168 hours)
    before = world.events()
    status, headers, _ = web.post(
        f"/web/p/{PROJECT}/new/RaisePunchItem",
        [
            ("subject", punch),
            ("category", "B"),
            ("upload_ids", photo),
            ("captured_at", old),
            ("idempotency_key", key_token()),
        ],
    )
    check(status == 409, f"a late punch: expected 409, got {status}")
    check(headers.get("x-refusal-reason") == "too_late", "a late punch is not too_late")
    check(world.events() == before, "a refused late punch wrote")
    check(world.count_titled(punch) == 0, "a refused punch is in the ledger")
    ok("a punch with a photo captured before the late window: 409 too_late, nothing written")
    print(
        "RESULT clause 7: repeated key writes once; upload_missing (422) and too_late (409) "
        "write nothing"
    )


MODE_FUNCTIONS: dict[str, Callable[[World], None]] = {
    "labor": labor,
    "others": others,
    "refuse": refuse,
    "prefill": prefill,
    "late": late,
}


def main(argv: list[str]) -> None:
    if len(argv) != 2 or argv[1] not in MODE_FUNCTIONS:
        print(f"usage: {argv[0]} {{{'|'.join(MODE_FUNCTIONS)}}}", file=sys.stderr)
        raise SystemExit(2)
    world = World()
    try:
        MODE_FUNCTIONS[argv[1]](world)
    finally:
        world.close()


if __name__ == "__main__":
    main(sys.argv)
