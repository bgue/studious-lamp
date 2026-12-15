"""Driver for dev/demos/P2-MOD3.sh: demo clauses 5, 6, 8 and 9 (ticket P2-MOD3-T7b2).

The API is the running ``tl serve`` at TL_DEMO_URL, read with ``ApiClient`` as a person (a session
token from ``sessions.sign_in``, password P2_MOD3_PASSWORD). The web is the same server, read with
urllib as a person (a cookie jar, the CSRF token of the last page, the viewer Origin). The agent's
clause runs the MCP server in process as the account ``triage``. Each mode prints ``ok <what>``
lines and a final ``RESULT <line>``; the shell prints ``PASS clause N``. A miss prints ``FAIL
<what>`` and exits 1. Helpers (World, Web, the form posts) are copied from
dev/demos/p2_mod3_demo.py (T7b1).

Modes: ``agent`` (clause 5), ``snapshot`` (clause 6), ``attach`` (clause 8), ``nav`` (clause 9).
"""

from __future__ import annotations

import asyncio
import hashlib
import http.cookiejar
import json
import os
import re
import secrets
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import Any, NoReturn

from sqlalchemy import text
from tl_adapters.backend import open_backend
from tl_adapters.db import as_target, make_uow_factory
from tl_api.client import ApiClient
from tl_api.errors import ApiError
from tl_api.routes.locations import FragmentMalformed, FragmentNotAvailable
from tl_core import confidentiality as cf
from tl_core.auth import accounts, sessions
from tl_core.services import proposals
from tl_mcp.identity import MCP_ACTIONS
from tl_mcp.server import build_server
from tl_mod_models.resolve import REFUSAL_TEXT

# Copied from dev/seed/demo_project/models.py (T7a); the driver does not import the seed.
PROJECT = "P200"
SCOPE = f"project:{PROJECT}"
MODEL_PUBLIC = "MDL-0001 Tank farm unit model"
MODEL_HIDDEN = "MDL-0002 Crude transfer model"
SCOPE_LINKED = "Pump house, level 1"
SCOPE_PLAIN = "Pump house, level 2"
SUBJECT_PUBLIC = "MDL demo: valve on the unit model"
SUBJECT_HIDDEN = "MDL demo: line on the crude transfer model"
REFERRERS_NONE = "No records you can see mention this place."  # tl_mod_models/names.py
MISSING_ID = "01ZZZZZZZZZZZZZZZZZZZZZZZZ"  # an id that exists nowhere (26 characters)
AGENT_ACCOUNT = "triage"
CAMERA = {
    "perspective_camera": {
        "camera_view_point": {"x": 0.0, "y": 0.0, "z": 0.0},
        "camera_direction": {"x": 0.0, "y": 0.0, "z": -1.0},
        "camera_up_vector": {"x": 0.0, "y": 1.0, "z": 0.0},
        "field_of_view": 60.0,
    },
}
VIEW = {"title": "Demo view", "body": CAMERA}
VIEW_JSON = json.dumps(VIEW)
# a GlobalId (22 characters, first in 0 to 3) that no record of the demo mentions
GID_NONE = "0MOD3demoNobodyMention"
GID_HIDDEN = "0MOD3demoRestrictedMdl"
CSRF_META = re.compile(r'csrf-token" content="([^"]*)"')
MB2 = 2 * 1024 * 1024


def ok(line: str) -> None:
    print(f"ok {line}", flush=True)


def miss(what: str) -> NoReturn:
    print(f"FAIL {what}", file=sys.stderr, flush=True)
    raise SystemExit(1)


def check(condition: bool, what: str) -> None:
    if not condition:
        miss(what)


def result(line: str) -> None:
    print(f"RESULT {line}", flush=True)


def frag(model: str, scope: str) -> str:
    """The fragment of a model (its external revision, floating) at one of its scopes."""
    return f"tlf:1/m/{model}@~?s={scope}"


def api_answer(call: Callable[[], Any]) -> tuple[int, Any]:
    """(200, body) or (status, text) for an API call; the refusal of a route is its status."""
    try:
        return 200, call()
    except FragmentMalformed:
        return 422, REFUSAL_TEXT
    except FragmentNotAvailable:
        return 404, REFUSAL_TEXT
    except ApiError as exc:
        return exc.status, exc.message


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


def chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(width: int, height: int, *, text_chunk: bool = False, pixels: bytes | None = None) -> bytes:
    """A PNG of ``width`` x ``height`` red pixels (or ``pixels`` as the raw rows), with an
    optional ``tEXt`` chunk that the re-encoded copy must not keep."""
    if pixels is None:
        pixels = b"".join(b"\x00" + b"\xff\x00\x00" * width for _ in range(height))
    parts = [
        b"\x89PNG\r\n\x1a\n",
        chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)),
    ]
    if text_chunk:
        parts.append(chunk(b"tEXt", b"Comment\x00planted marker"))
    parts += [chunk(b"IDAT", zlib.compress(pixels)), chunk(b"IEND", b"")]
    return b"".join(parts)


class World:
    """The ledger in TL_DB, the API and web at TL_DEMO_URL (password from P2_MOD3_PASSWORD)."""

    def __init__(self) -> None:
        self.target = as_target(os.environ["TL_DB"])
        self.backend = open_backend(self.target)
        self.url = os.environ["TL_DEMO_URL"]
        self.password = os.environ["P2_MOD3_PASSWORD"]
        self.workdir = Path(os.environ["P2_MOD3_WORKDIR"])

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

    def rows(self, sql: str, **params: Any) -> list[str]:
        with self.backend(True) as uow:
            found = uow.conn().execute(text(sql), params).all()
        return [str(row[0]) for row in found]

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

    def viewer(self, actor: str) -> cf.Viewer:
        with self.backend(True) as uow:
            return cf.viewer_for_actor(uow.conn(), actor)

    def api(self, name: str) -> ApiClient:
        _, token = sessions.sign_in(self.backend, username=name, password=self.password)
        return ApiClient(self.url, token)

    def agent_api(self) -> ApiClient:
        """An ``ApiClient`` that holds an agent token of ``triage`` (issued here, never printed)."""
        account = str(
            self.one("SELECT account_id FROM cur_account WHERE username = :u", u=AGENT_ACCOUNT)
            .account_id
        )  # fmt: skip
        with self.backend(False) as uow:
            _, token = accounts.issue_agent_token(
                uow,
                account_id=account,
                label="mod3 demo nav",
                expires_at=datetime.now(UTC) + timedelta(hours=1),
                by="user:mokafor",
            )
        return ApiClient(self.url, token)

    def agent_actor(self) -> str:
        row = self.one(
            "SELECT kind, username FROM cur_account WHERE username = :u", u=AGENT_ACCOUNT
        )
        check(row.kind == "agent", f"the account {AGENT_ACCOUNT} is not an agent")
        return f"agent:{row.username}"

    def close(self) -> None:
        self.backend.close()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Redirects are answers, not followed: a 303 is what the demo checks."""

    def redirect_request(  # type: ignore[override]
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

    def upload(self, data: bytes, kind: str, sha256: str | None = None) -> tuple[int, Any]:
        """POST the bytes to the upload route: the status and the JSON answer."""
        fields = {"kind": kind}
        if sha256 is not None:
            fields["sha256"] = sha256
        body, ctype = multipart(fields, "file", "image.bin", "application/octet-stream", data)
        headers = {"Origin": self.base, "X-CSRF-Token": self.csrf()}
        status, _, answer = self.send("POST", f"/web/uploads/p/{PROJECT}", body, ctype, headers)
        try:
            return status, json.loads(answer)
        except ValueError:
            return status, {"error": "", "raw": answer[:200].decode(errors="replace")}


def signed_in(world: World, who: str) -> Web:
    web = Web(world.url)
    web.sign_in(who, world.password)
    return web


def labour(subject: str, fragment: str, snapshot: str | None = None) -> list[tuple[str, str]]:
    """The labour form of RaiseRequisition at a fragment's place (the form's own fields)."""
    fields = [
        ("variant", "labor"),
        ("fragment", fragment),
        ("viewpoint", VIEW_JSON),
        ("subject", subject),
        ("craft", "Pipefitter"),
        ("headcount", "2"),
        ("start_date", "2027-01-11"),
        ("end_date", "2027-01-29"),
        ("priority", "normal"),
        ("for_record_id", ""),
        ("idempotency_key", secrets.token_urlsafe(18)),
    ]
    return fields if snapshot is None else [*fields, ("snapshot_upload_id", snapshot)]


def create_labour(web: Web, subject: str, fragment: str, snapshot: str | None = None) -> None:
    """Raise a labour requisition through the web form; it must answer the page ``done``."""
    status, _, body = web.post(
        f"/web/p/{PROJECT}/new/RaiseRequisition", labour(subject, fragment, snapshot)
    )
    page = body.decode("utf-8", "replace")
    check(
        status == 200 and "Raise a labour requisition: done" in page,
        f"the labour create {subject!r}: not done ({status})",
    )


def normal(body: bytes) -> str:
    """A page with its per-render values (CSRF, idempotency key, echoed fragment) made equal."""
    out = re.sub(rb'name="csrf" value="[^"]*"', b'name="csrf" value="C"', body)
    out = re.sub(rb'name="idempotency_key" value="[^"]*"', b'name="idempotency_key" value="K"', out)
    out = re.sub(rb'name="fragment" value="[^"]*"', b'name="fragment" value="F"', out)
    return out.decode("utf-8", "replace")


def mcp_server(world: World, actor: str) -> Any:
    """The MCP server for ``actor``; the Models tools are registered by build_server."""

    def allow(who: str, action: str, resource: str) -> None:
        if action not in MCP_ACTIONS:
            raise PermissionError(f"{action} is not allowed for {who}")

    return build_server(
        make_uow_factory(world.target),
        actor=actor,
        authorize_hook=allow,
        lake_dir=world.workdir / "lake",
    )


def mcp_read(world: World, actor: str, tool: str, **arguments: Any) -> Any:
    """A tool as ``actor``; a proposal filed by an agent is read the same way."""
    with cf.use_viewer(world.viewer(actor)):
        server = mcp_server(world, actor)
        try:
            result_ = asyncio.run(server.call_tool(tool, arguments))
        except Exception as exc:  # a failed tool is raised by the server (ToolError)
            raise RuntimeError(str(exc)) from exc
    if result_.is_error:
        raise RuntimeError(" ".join(getattr(block, "text", "") for block in result_.content))
    content = result_.structured_content
    return content["result"] if set(content) == {"result"} else content


def mcp_error(world: World, actor: str, tool: str, **arguments: Any) -> str:
    """The error text a tool gives as ``actor``; a call that succeeds is a miss."""
    try:
        mcp_read(world, actor, tool, **arguments)
    except RuntimeError as exc:
        return str(exc)
    miss(f"{tool} as {actor} answered {arguments} instead of an error")


def labour_args(subject: str) -> dict[str, Any]:
    """The target args of RaiseRequisition for a labour requisition (CREATE_UI's build_labour)."""
    body = {
        "kind": "labor",
        "subject": subject,
        "craft": "Pipefitter",
        "headcount": 2,
        "start_date": "2027-01-11",
        "end_date": "2027-01-29",
    }
    return {"requisition": body, "for_record_id": None}


def stamp() -> str:
    return str(time.time_ns())


def agent(world: World) -> None:
    actor = world.agent_actor()
    check("mcp.propose_create_from_fragment" in MCP_ACTIONS, "the propose action is not listed")
    check("command.CreateFromFragment" not in MCP_ACTIONS, "the agent holds CreateFromFragment")
    model_pub = world.record_id(MODEL_PUBLIC)
    model_hid = world.record_id(MODEL_HIDDEN)
    plain = world.record_id(SCOPE_PLAIN)
    subject = f"MOD3 demo agent labour {stamp()}"
    before, views, records = world.events(), world.count_type("models.Viewpoint"), world.rows(
        "SELECT id FROM cur_core_record WHERE type = 'requisitions.Requisition'"
    )  # fmt: skip
    out = mcp_read(
        world,
        actor,
        "propose_create_from_fragment",
        project=PROJECT,
        fragment=frag(model_pub, plain),
        target_command="RaiseRequisition",
        target_args=labour_args(subject),
        viewpoint=VIEW,
    )
    check(out["message"].startswith("Proposal "), f"no proposal: {out}")
    check(out["proposal"]["status"] == "pending", f"the proposal is not pending: {out}")
    new = world.rows("SELECT event_type FROM events WHERE seq > :s ORDER BY seq", s=0)[before:]
    check(len(new) == 1 and "roposal" in new[0], f"the filing wrote {new}, not one proposal event")
    check(world.count_titled(subject) == 0, "a requisition exists before the accept")
    check(world.count_type("models.Viewpoint") == views, "a viewpoint exists before the accept")
    ok(f"the agent files a pending proposal; the ledger gains one event ({new[0]})")

    refusals = []
    for label, fragment in (
        ("missing", frag(MISSING_ID, plain)),
        ("restricted", frag(model_hid, plain)),
    ):
        refusals.append(
            mcp_error(
                world,
                actor,
                "propose_create_from_fragment",
                project=PROJECT,
                fragment=fragment,
                target_command="RaiseRequisition",
                target_args=labour_args(subject),
                viewpoint=VIEW,
            )
        )
        check(world.events() == before + 1, f"the {label} refusal wrote an event")
    check(refusals[0] == refusals[1], f"restricted {refusals[1]!r} vs missing {refusals[0]!r}")
    ok(f"the restricted model and a missing model give one refusal: {refusals[0]!r}")

    accepted = proposals.accept_or_fail(
        make_uow_factory(world.target),
        proposal_id=out["proposal"]["proposal_id"],
        by="user:lhartmann",
    )
    check(accepted.status == "accepted", f"the accept answered {accepted.status}")
    check(world.count_type("models.Viewpoint") == views + 1, "the accept did not add one viewpoint")
    row = world.found(subject)
    check(row is not None and str(row.id) == str(accepted.result_stream_id), "no new requisition")
    assert row is not None
    check(row.kind == "model", f"the xref kind is {row.kind!r}")
    check(str(row.document_id) == model_pub, "the xref document is not the public model")
    check(str(row.scope_id) == plain, "the xref scope is not the plain scope")
    saved = world.record_kind(str(row.viewpoint_id))
    check(
        saved is not None and saved.type == "models.Viewpoint" and not saved.voided,
        "the xref viewpoint is not a live models.Viewpoint record",
    )
    ok("a person's accept writes the record, its xref columns and one new viewpoint")
    for stream in (str(row.id), str(row.viewpoint_id)):
        actors = world.rows("SELECT DISTINCT actor FROM events WHERE stream_id = :i", i=stream)
        check(actors == ["user:lhartmann"], f"an event of the accept is by {actors}")
    check(world.files_of(str(row.id)) == [], "a file is attached to the agent's requisition")
    check(str(row.id) not in records, "the requisition id existed before the accept")
    ok("every event of the accept is by user:lhartmann; no file is attached")
    result("clause 5: agent files a proposal; lhartmann's accept writes record, xref and viewpoint")


def snapshot(world: World) -> None:
    lh = signed_in(world, "lhartmann")
    good = png(1, 1, text_chunk=True)
    declared = hashlib.sha256(good).hexdigest()
    status, body = lh.upload(good, "snapshot", declared)
    check(status == 201, f"the PNG snapshot answered {status} {body}")
    check(body["sha256"] != declared, "the stored copy keeps the bytes sent (no re-encode)")
    upload_id = str(body["upload_id"])
    ok("a PNG with a tEXt chunk is re-encoded: 201, its sha256 differs from the bytes sent")

    refusals = [
        ("webp", b"RIFF\x1a\x00\x00\x00WEBPVP8 " + b"\x00" * 16, 422, "snapshot_type"),
        ("gif", b"GIF89a" + b"\x00" * 10, 422, "not_an_image"),
        ("big", good + b"\x00" * (MB2 + 1), None, "too_large"),
        ("bomb", png(5000, 5000, pixels=b""), 422, "image_refused"),
    ]
    for label, data, want, error in refusals:
        status, body = lh.upload(data, "snapshot")
        names = ("too_large", "file_too_large") if label == "big" else (error,)
        check(body.get("error") in names, f"{label} answered {status} {body}")
        if want is not None:
            check(status == want, f"{label} answered {status}, not {want}")
        else:
            check(status in (413, 422), f"{label} answered {status}")
        ok(f"{label} refused: {status} {error}")

    subject = f"MOD3 demo snapshot labour {stamp()}"
    create_labour(
        lh, subject, frag(world.record_id(MODEL_PUBLIC), world.record_id(SCOPE_PLAIN)), upload_id
    )
    made = world.found(subject)
    check(made is not None and made.viewpoint_id is not None, "the labour has no viewpoint")
    assert made is not None
    viewpoint = str(made.viewpoint_id)
    check(
        [slot for slot, _ in world.files_of(viewpoint)] == ["snapshot"],
        "the snapshot is not in the viewpoint's slot snapshot",
    )
    check(world.files_of(str(made.id)) == [], "the new requisition record holds a file")
    ok("the new viewpoint holds the snapshot in its slot snapshot; the requisition has no file")
    # Clause 6 shows what a reader of the model sees: the snapshot on the viewpoint's Files tab;
    # the requisition's Files tab lists none. The refusal for a reader who may not read the
    # document is proved by packages/tl-modules/models/tests/test_snapshot_attach.py, not here.
    shown = f"snapshot-{upload_id[:8]}."
    for who in ("lhartmann", "ipetrov"):
        status, page = signed_in(world, who).get(f"/web/p/{PROJECT}/records/{viewpoint}?tab=files")
        check(status == 200, f"{who} reads the viewpoint and got {status}")
        check(shown in page.decode(), f"{who} sees no snapshot on the viewpoint's Files tab")
        ok(f"{who} reads the viewpoint's Files tab and sees the snapshot")
    status, page = lh.get(f"/web/p/{PROJECT}/records/{made.id}?tab=files")
    check(status == 200 and shown not in page.decode(), "the requisition's Files tab lists it")
    ok("the requisition's Files tab lists no snapshot")
    result("clause 6: the PNG is re-encoded; the four refusals; the snapshot on the viewpoint")


def attach(world: World) -> None:
    lh = signed_in(world, "lhartmann")
    model_pub = world.record_id(MODEL_PUBLIC)
    linked = world.record_id(SCOPE_LINKED)
    plain = world.record_id(SCOPE_PLAIN)
    other_subject = f"MOD3 demo attach other {stamp()}"
    create_labour(lh, other_subject, frag(model_pub, plain))
    other = world.record_id(other_subject)
    subject = f"MOD3 demo attach requisition {stamp()}"
    create_labour(lh, subject, frag(model_pub, plain))
    rec = world.record_id(subject)
    other_before, rec_before = world.found(other_subject), world.found(subject)
    views = world.count_type("models.Viewpoint")

    status, _, _ = lh.post(
        f"/web/p/{PROJECT}/records/{rec}/attach-view",
        [("fragment", frag(model_pub, linked)), ("viewpoint", VIEW_JSON), ("record_id", other)],
    )
    check(status in (200, 303), f"attach-view answered {status}")
    now, other_now = world.found(subject), world.found(other_subject)
    check(
        now is not None and rec_before is not None and now.scope_id != rec_before.scope_id,
        "attach-view left the record's xref scope as it was",
    )
    assert now is not None and other_now is not None and other_before is not None
    assert rec_before is not None
    check(str(now.scope_id) == linked, "the xref scope is not the linked scope")
    check(SCOPE_LINKED in (now.location_text or ""), "the location text does not name the scope")
    check(now.viewpoint_id != rec_before.viewpoint_id, "the xref viewpoint did not change")
    check(
        world.count_type("models.Viewpoint") == views + 1, "attach-view did not add one viewpoint"
    )
    check(
        (other_now.scope_id, other_now.viewpoint_id, other_now.location_text)
        == (other_before.scope_id, other_before.viewpoint_id, other_before.location_text),
        "the record id in the body changed another record's xref",
    )
    ok("attach-view replaces the record's xref, adds a viewpoint; the body's record id is ignored")

    events = world.events()
    model_hid = world.record_id(MODEL_HIDDEN)
    path = f"/web/p/{PROJECT}/records/{rec}/attach-view"
    status_h, _, body_h = lh.post(
        path, [("fragment", frag(model_hid, linked)), ("viewpoint", VIEW_JSON)]
    )
    status_m, _, body_m = lh.post(
        path, [("fragment", frag(MISSING_ID, linked)), ("viewpoint", VIEW_JSON)]
    )
    check(
        status_h == status_m and normal(body_h) == normal(body_m), "restricted and missing differ"
    )
    check(REFUSAL_TEXT in normal(body_h), "the refusal page does not carry the one refusal text")
    check(world.events() == events, "a refused attach wrote an event")
    ok(f"a restricted-model fragment is the refusal of a missing model: {status_h}")

    gw = signed_in(world, "gwhitfield")
    status_g, _, _ = gw.post(
        path, [("fragment", frag(model_pub, linked)), ("viewpoint", VIEW_JSON)]
    )
    check(status_g >= 400, f"the read-only client was not refused ({status_g})")
    check(world.events() == events, "the read-only refusal wrote an event")
    ok(f"gwhitfield (read-only) is refused ({status_g}); no event")
    result("clause 8: attach-view replaces the xref and adds a viewpoint; refusals write nothing")


def prefs_state(web: Web) -> str:
    """The personal navigation switch as the preferences page shows it: ``on`` or ``off``."""
    status, page = web.get("/web/me/preferences")
    check(status == 200, f"the preferences page answered {status}")
    html = page.decode("utf-8", "replace")
    on = re.search(r'name="viewer_navigation"[^>]*value="on"[^>]*checked', html) is not None
    return "on" if on else "off"


def prefs_set(web: Web, value: str) -> None:
    status, _ = web.get("/web/me/preferences")  # a fresh CSRF token
    check(status == 200, f"the preferences page answered {status}")
    status, _, _ = web.post("/web/me/preferences", [("viewer_navigation", value)])
    check(status == 303, f"the preferences set answered {status}")


def mirror(web: Web, fragment: str) -> tuple[int, str]:
    status, _, body = web.post(f"/web/p/{PROJECT}/viewer/records", [("fragment", fragment)])
    return status, body.decode("utf-8", "replace")


def nav(world: World) -> None:
    lh = signed_in(world, "lhartmann")
    ip_web = signed_in(world, "ipetrov")
    first_lh, first_ip = prefs_state(lh), prefs_state(ip_web)
    model_pub = world.record_id(MODEL_PUBLIC)
    model_hid = world.record_id(MODEL_HIDDEN)
    linked = world.record_id(SCOPE_LINKED)
    api, ip = world.api("lhartmann"), world.api("ipetrov")
    fragment = frag(model_pub, linked)
    try:
        if first_lh == "on":
            prefs_set(lh, "off")
        status, body = api_answer(lambda: api.referrers(PROJECT, fragment))
        check(status == 404, f"the reverse read with navigation off answered {status}")
        off = (status, body)
        status_w, html_w = mirror(lh, fragment)
        check(status_w == 404 and html_w == REFUSAL_TEXT, f"the mirror, off, answered {status_w}")
        ok("navigation off: the reverse read and the web mirror give the one refusal")

        prefs_set(lh, "on")
        if first_ip == "off":
            prefs_set(ip_web, "on")
        subject = f"MOD3 demo nav labour {stamp()}"
        create_labour(lh, subject, fragment)
        new_rec = world.record_id(subject)
        status, body = api_answer(lambda: api.referrers(PROJECT, fragment))
        check(status == 200, f"the reverse read answered {status}")
        ids = [row.record_id for row in body.rows]
        check(new_rec in ids, "the requisition at the linked scope is not listed")
        check(len(ids) <= 50, "more than 50 rows")
        check(len(ids) == 50 or body.next_cursor is None or body.message is not None,
              "fewer than 50 rows, no message, and a next_cursor")  # fmt: skip
        for row in body.rows:
            check(row.link.startswith(f"/web/p/{PROJECT}/records/"), f"the link {row.link!r}")
            check(bool(row.type and row.number and row.title), f"a row lacks a field: {row}")
        status_w, html_w = mirror(lh, fragment)
        check(status_w == 200, f"the web mirror answered {status_w}")
        check(all(f"/web/p/{PROJECT}/records/{rid}" in html_w for rid in ids),
              "the web mirror lists fewer records")  # fmt: skip
        check("tlf:" not in html_w, "the web mirror carries the fragment text")
        ok(f"navigation on: {len(ids)} rows, the web mirror lists the same records")

        restricted = api_answer(lambda: api.referrers(PROJECT, frag(model_hid, linked)))
        missing = api_answer(lambda: api.referrers(PROJECT, frag(MISSING_ID, linked)))
        check(restricted == missing, f"restricted {restricted} vs missing {missing}")
        check(restricted == off, f"restricted {restricted} vs the off refusal {off}")
        ok("the restricted model gives lhartmann the same refusal as a missing model")

        # The seeded punch item at MDL-0002 names no scope and no element (the reverse read needs
        # one) and a requisition cannot be raised at that model (create refuses a stricter model),
        # so no record can be listed there: ipetrov (cleared) reads the model, lhartmann is refused.
        hidden_frag = frag_e(model_hid, GID_HIDDEN)
        refused = api_answer(partial(api.referrers, PROJECT, hidden_frag))
        check(refused == missing, f"lhartmann at the restricted model: {refused} vs {missing}")
        ok("lhartmann reads the restricted model's place as a missing one (the one refusal)")

        # a model with no record at the place, and a model whose records the reader cannot see,
        # are one answer where a person may navigate: the fixed text, no rows, no cursor
        for label, who, model in (
            ("a model with no record", api, model_pub),
            ("a hidden model's place nobody mentions", ip, model_hid),
        ):
            status, body = api_answer(partial(who.referrers, PROJECT, frag_e(model)))
            check(status == 200, f"{label} answered {status} {body}")
            check(body.rows == [] and body.message == REFERRERS_NONE and body.next_cursor is None,
                  f"{label}: {body}")  # fmt: skip
            ok(f"{label}: {REFERRERS_NONE!r}")

        agent_status, agent_body = api_answer(
            lambda: world.agent_api().referrers(PROJECT, fragment)
        )
        check(
            (agent_status, agent_body) == off, f"the agent token read: {agent_status} {agent_body}"
        )
        ok("the API GET with an agent token is the one refusal (an agent reads navigation as off)")
        result(
            "clause 9: navigation off refused, on lists the linked-scope records, the mirror "
            "matches, restricted equals missing, none and hidden give the fixed text, the agent "
            "token is refused"
        )
    finally:
        prefs_set(lh, first_lh)
        prefs_set(ip_web, first_ip)


def frag_e(model: str, gid: str = GID_NONE) -> str:
    """A fragment of a model at one element (``e``, one GlobalId)."""
    return f"tlf:1/m/{model}@~?e={gid}"


MODE_FUNCTIONS: dict[str, Callable[[World], None]] = {
    "agent": agent,
    "snapshot": snapshot,
    "attach": attach,
    "nav": nav,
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
