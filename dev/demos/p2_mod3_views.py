"""Driver for dev/demos/P2-MOD3.sh: demo clauses 5, 6, 8 and 9 (ticket P2-MOD3-T7b2).

The API is the running ``tl serve`` at TL_API_URL, read with ``ApiClient`` as a person (a session
token from ``sessions.sign_in``, password P2_MOD3_PASSWORD). The web is the same server, read with
urllib as a person (a cookie jar, the CSRF token of the last page, the viewer Origin). The agent's
clause runs the MCP server in process as the account ``triage``. Each mode prints ``ok <what>``
lines and a final ``RESULT <line>``; the shell prints ``PASS clause N``. A miss prints ``FAIL
<what>`` and exits 1. Helpers are copied from dev/demos/p2_mod2_demo.py (T7b1 is not merged).

Modes: ``agent`` (clause 5), ``snapshot`` (clause 6), ``attach`` (clause 8), ``nav`` (clause 9).
"""

from __future__ import annotations

import asyncio
import hashlib
import http.cookiejar
import json
import os
import re
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import Any, NoReturn

from sqlalchemy import text
from tl_adapters.backend import open_backend
from tl_adapters.db import as_target, make_uow_factory
from tl_api.client import ApiClient
from tl_api.errors import ApiError
from tl_core import confidentiality as cf
from tl_core.auth import sessions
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
VIEW_JSON = '{"title": "Hall view of the planted marker", "body": {}}'
CSRF_RE = re.compile(r'csrf-token" content="([^"]*)"')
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
    except ApiError as exc:
        return exc.status, exc.message


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Answers a 303 as itself: the demo reads the status the route gives, not the page after it."""

    def redirect_request(  # type: ignore[override]
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        return None


def multipart(fields: dict[str, str], data: bytes) -> tuple[bytes, str]:
    """A multipart body: the text fields, then one file part named ``file``."""
    boundary = "----mod3views" + hashlib.sha256(data).hexdigest()[:16]
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for k, v in fields.items()
    ]
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="image.bin"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n".encode()
        + data
        + b"\r\n"
    )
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
    """The ledger in TL_DB, its API at TL_API_URL, and the people's sessions."""

    def __init__(self) -> None:
        self.target = as_target(os.environ["TL_DB"])
        self.backend = open_backend(self.target)
        self.url = os.environ["TL_API_URL"]
        self.password = os.environ["P2_MOD3_PASSWORD"]
        self.workdir = Path(os.environ["P2_MOD3_WORKDIR"])

    def one(self, sql: str, **params: Any) -> Any:
        with self.backend(True) as uow:
            row = uow.conn().execute(text(sql), params).first()
        if row is None:
            miss(f"no row for {sql} {params}")
        return row

    def count(self, sql: str, **params: Any) -> int:
        return int(self.one(sql, **params).n)

    def record_id(self, column: str, value: str) -> str:
        """The id of the P200 record whose ``title`` or ``key`` is ``value`` (column is fixed)."""
        assert column in ("title", "key")
        sql = f"SELECT id FROM cur_core_record WHERE {column} = :v AND scope = :s AND NOT voided"
        return str(self.one(sql, v=value, s=SCOPE).id)

    def rows(self, sql: str, **params: Any) -> list[Any]:
        with self.backend(True) as uow:
            found = uow.conn().execute(text(sql), params).all()
        return [str(row[0]) for row in found]

    def events(self) -> int:
        return self.count("SELECT COUNT(*) AS n FROM events")

    def viewer(self, actor: str) -> cf.Viewer:
        with self.backend(True) as uow:
            return cf.viewer_for_actor(uow.conn(), actor)

    def api(self, name: str) -> ApiClient:
        _, token = sessions.sign_in(self.backend, username=name, password=self.password)
        return ApiClient(self.url, token)

    def web(self, name: str) -> Web:
        return Web(self.url, self.url, name, self.password)

    def agent_actor(self) -> str:
        row = self.one(
            "SELECT kind, username FROM cur_account WHERE username = :u", u=AGENT_ACCOUNT
        )
        check(row.kind == "agent", f"the account {AGENT_ACCOUNT} is not an agent")
        return f"agent:{row.username}"

    def close(self) -> None:
        self.backend.close()


class Web:
    """A person's web session: the cookie jar, the CSRF token of the last page, the Origin."""

    def __init__(self, base: str, origin: str, name: str, password: str) -> None:
        self.base = base
        self.origin = origin
        self.name = name
        self.csrf = ""
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar), NoRedirect()
        )
        form = urllib.parse.urlencode({"username": name, "password": password}).encode()
        status, _, _ = self.send("POST", "/web/sign-in", form, csrf=False)
        check(status == 303, f"the {name} sign-in answered {status}")
        status, page = self.get("/web/me/preferences")
        check(status == 200, f"{name}'s preferences page answered {status}")
        found = CSRF_RE.search(page)
        check(found is not None, f"{name}'s page carries no CSRF token")
        self.csrf = found.group(1) if found else ""

    def send(
        self,
        method: str,
        path: str,
        body: bytes = b"",
        content_type: str = "application/x-www-form-urlencoded",
        csrf: bool = True,
    ) -> tuple[int, bytes, dict[str, str]]:
        headers = {"Origin": self.origin}
        if method == "POST":
            headers["Content-Type"] = content_type
            if csrf:
                headers["X-CSRF-Token"] = self.csrf
        request = urllib.request.Request(
            self.base + path,
            data=body if method == "POST" else None,
            headers=headers,
            method=method,
        )
        try:
            with self.opener.open(request, timeout=30) as response:  # noqa: S310
                return response.status, response.read(), dict(response.headers)
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read(), dict(exc.headers)

    def get(self, path: str) -> tuple[int, str]:
        status, body, _ = self.send("GET", path)
        return status, body.decode(errors="replace")

    def post_form(self, path: str, fields: dict[str, str]) -> tuple[int, bytes]:
        status, body, _ = self.send("POST", path, urllib.parse.urlencode(fields).encode())
        return status, body

    def upload(self, data: bytes, kind: str, sha256: str | None = None) -> tuple[int, Any]:
        fields = {"kind": kind}
        if sha256 is not None:
            fields["sha256"] = sha256
        body, content_type = multipart(fields, data)
        status, answer, _ = self.send(
            "POST", f"/web/uploads/p/{PROJECT}", body, content_type=content_type
        )
        try:
            return status, json.loads(answer)
        except ValueError:
            return status, {"error": "", "raw": answer[:200].decode(errors="replace")}

    def create_labour(
        self, subject: str, fragment: str, snapshot: str | None = None
    ) -> tuple[int, bytes]:
        """The labour form of RaiseRequisition at a fragment's place (the form's own fields)."""
        fields = {
            "variant": "labor",
            "subject": subject,
            "craft": "Pipefitter",
            "headcount": "2",
            "start_date": "2027-01-11",
            "end_date": "2027-01-29",
            "priority": "normal",
            "fragment": fragment,
            "viewpoint": VIEW_JSON,
        }
        if snapshot is not None:
            fields["snapshot_upload_id"] = snapshot
        return self.post_form(f"/web/p/{PROJECT}/new/RaiseRequisition", fields)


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
    model_pub = world.record_id("title", MODEL_PUBLIC)
    model_hid = world.record_id("title", MODEL_HIDDEN)
    plain = world.record_id("title", SCOPE_PLAIN)
    subject = f"MOD3 demo agent labour {stamp()}"
    before = world.events()
    out = mcp_read(
        world,
        actor,
        "propose_create_from_fragment",
        project=PROJECT,
        fragment=frag(model_pub, plain),
        target_command="RaiseRequisition",
        target_args=labour_args(subject),
    )
    check(out["message"].startswith("Proposal "), f"no proposal: {out}")
    check(out["proposal"]["status"] == "pending", f"the proposal is not pending: {out}")
    check(world.events() == before + 1, "the filing wrote more than the proposal's own event")
    check(world.count("SELECT COUNT(*) AS n FROM cur_core_record WHERE title = :t", t=subject) == 0,
          "a requisition exists before the accept")  # fmt: skip
    ok("the agent files a pending proposal; the ledger gains only the proposal event")

    missing = mcp_error(
        world,
        actor,
        "propose_create_from_fragment",
        project=PROJECT,
        fragment=frag(MISSING_ID, plain),
        target_command="RaiseRequisition",
        target_args=labour_args(subject),
    )
    hidden = mcp_error(
        world,
        actor,
        "propose_create_from_fragment",
        project=PROJECT,
        fragment=frag(model_hid, plain),
        target_command="RaiseRequisition",
        target_args=labour_args(subject),
    )
    check(hidden == missing, f"restricted model {hidden!r} vs missing model {missing!r}")
    check(world.events() == before + 1, "a refused filing wrote an event")
    ok(f"the restricted model and a missing model give one refusal: {missing!r}")

    accepted = proposals.accept_or_fail(
        make_uow_factory(world.target),
        proposal_id=out["proposal"]["proposal_id"],
        by="user:lhartmann",
    )
    check(accepted.status == "accepted", f"the accept answered {accepted.status}")
    record = str(accepted.result_stream_id)
    check(world.count("SELECT COUNT(*) AS n FROM cur_files WHERE record_id = :r", r=record) == 0,
          "a file is attached to the agent's requisition")  # fmt: skip
    actors = world.rows("SELECT DISTINCT actor FROM events WHERE stream_id = :i", i=record)
    check(actors == ["user:lhartmann"], f"an event of the accept is by {actors}")
    check(
        world.one("SELECT created_by FROM cur_models_viewpoint ORDER BY last_seq DESC LIMIT 1")
        .created_by == "user:lhartmann",
        "the viewpoint is not created by user:lhartmann",
    )  # fmt: skip
    ok("a person accepts; every event of the accept is by user:lhartmann; no file is attached")
    result(
        "clause 5: agent files a proposal; lhartmann's accept writes record and viewpoint; no file"
    )


def snapshot(world: World) -> None:
    lh = world.web("lhartmann")
    good = png(1, 1, text_chunk=True)
    declared = hashlib.sha256(good).hexdigest()
    status, body = lh.upload(good, "snapshot", declared)
    check(status == 201, f"the PNG snapshot answered {status} {body}")
    check(body["sha256"] != declared, "the stored copy keeps the bytes sent (no re-encode)")
    upload_id = str(body["upload_id"])
    ok("a PNG with a tEXt chunk is re-encoded: 201, its sha256 differs from the bytes sent")

    refusals = [
        ("webp", b"RIFF\x04\x00\x00\x00WEBP", 422, "snapshot_type"),
        ("gif", b"GIF89a" + b"\x00" * 10, 422, "not_an_image"),
        ("big", good + b"\x00" * (MB2 + 1), None, "too_large"),
        ("bomb", png(5000, 5000, pixels=b""), 422, "image_refused"),
    ]
    for label, data, want, error in refusals:
        status, body = lh.upload(data, "snapshot")
        check(body.get("error") == error, f"{label} answered {status} {body}")
        if want is not None:
            check(status == want, f"{label} answered {status}, not {want}")
        else:
            check(status in (413, 422), f"{label} answered {status}")
        ok(f"{label} refused: {status} {error}")

    subject = f"MOD3 demo snapshot labour {stamp()}"
    status, _ = lh.create_labour(
        subject,
        frag(world.record_id("title", MODEL_PUBLIC), world.record_id("title", SCOPE_PLAIN)),
        snapshot=upload_id,
    )
    check(status in (200, 201, 303), f"the labour create with the snapshot answered {status}")
    made = world.found(subject)
    check(made is not None and made.viewpoint_id is not None, "the labour has no viewpoint")
    assert made is not None
    viewpoint = str(made.viewpoint_id)
    slot = world.count(
        "SELECT COUNT(*) AS n FROM cur_files WHERE record_id = :v AND slot = 'snapshot'",
        v=viewpoint,
    )
    check(slot == 1, "the snapshot is not in the viewpoint's slot snapshot")
    no_file = world.count(
        "SELECT COUNT(*) AS n FROM cur_files WHERE record_id = :v", v=str(made.id)
    )
    check(no_file == 0, "the new requisition record holds a file")
    ok("the new viewpoint holds the snapshot in its slot snapshot; the requisition has no file")
    # Clause 6 shows what a reader of the model sees: the snapshot on the viewpoint's Files tab;
    # the requisition's Files tab lists none. The refusal for a reader who may not read the
    # document is proved by packages/tl-modules/models/tests/test_snapshot_attach.py, not here.
    shown = f"snapshot-{upload_id[:8]}."
    for who in ("lhartmann", "ipetrov"):
        status, page = world.web(who).get(f"/web/p/{PROJECT}/records/{viewpoint}?tab=files")
        check(status == 200, f"{who} reads the viewpoint and got {status}")
        check(shown in page, f"{who} sees no snapshot on the viewpoint's Files tab")
        ok(f"{who} reads the viewpoint's Files tab and sees the snapshot")
    status, page = world.web("lhartmann").get(f"/web/p/{PROJECT}/records/{made.id}?tab=files")
    check(shown not in page, "the requisition's Files tab lists the snapshot")
    ok("the requisition's Files tab lists no snapshot")
    result("clause 6: the PNG is re-encoded; the four refusals; the snapshot on the viewpoint")


def attach(world: World) -> None:
    lh = world.web("lhartmann")
    model_pub = world.record_id("title", MODEL_PUBLIC)
    linked = world.record_id("title", SCOPE_LINKED)
    plain = world.record_id("title", SCOPE_PLAIN)
    other_subject = f"MOD3 demo attach other {stamp()}"
    status, _ = lh.create_labour(other_subject, frag(model_pub, plain))
    check(status in (200, 201, 303), f"the other requisition answered {status}")
    other = world.record_id("title", other_subject)
    subject = f"MOD3 demo attach requisition {stamp()}"
    status, _ = lh.create_labour(subject, frag(model_pub, plain))
    check(status in (200, 201, 303), f"the requisition answered {status}")
    rec = world.record_id("title", subject)
    api = world.api("lhartmann")
    other_before = dumped(api_answer(lambda: api.locations(other))[1])
    rec_before = dumped(api_answer(lambda: api.locations(rec))[1])
    views = world.count("SELECT COUNT(*) AS n FROM cur_models_viewpoint")

    status, _ = lh.post_form(
        f"/web/p/{PROJECT}/records/{rec}/attach-view",
        {"fragment": frag(model_pub, linked), "viewpoint": VIEW_JSON, "record_id": other},
    )
    check(status in (200, 303), f"attach-view answered {status}")
    check(
        dumped(api_answer(lambda: api.locations(rec))[1]) != rec_before,
        "attach-view left the record's xref as it was",
    )
    check(world.count("SELECT COUNT(*) AS n FROM cur_models_viewpoint") == views + 1,
          "attach-view did not add one viewpoint")  # fmt: skip
    check(dumped(api_answer(lambda: api.locations(other))[1]) == other_before,
          "the record id in the body changed another record's xref")  # fmt: skip
    ok("attach-view replaces the record's xref, adds a viewpoint; the body's record id is ignored")

    events = world.events()
    model_hid = world.record_id("title", MODEL_HIDDEN)
    status_h, body_h = lh.post_form(
        f"/web/p/{PROJECT}/records/{rec}/attach-view",
        {"fragment": frag(model_hid, linked), "viewpoint": VIEW_JSON},
    )
    status_m, body_m = lh.post_form(
        f"/web/p/{PROJECT}/records/{rec}/attach-view",
        {"fragment": frag(MISSING_ID, linked), "viewpoint": VIEW_JSON},
    )
    check((status_h, body_h) == (status_m, body_m), "a restricted model and a missing one differ")
    check(world.events() == events, "a refused attach wrote an event")
    ok(f"a restricted-model fragment is the refusal of a missing model: {status_h}")

    gw = world.web("gwhitfield")
    status_g, _ = gw.post_form(
        f"/web/p/{PROJECT}/records/{rec}/attach-view",
        {"fragment": frag(model_pub, linked), "viewpoint": VIEW_JSON},
    )
    check(status_g >= 400, f"the read-only client was not refused ({status_g})")
    check(world.events() == events, "the read-only refusal wrote an event")
    ok(f"gwhitfield (read-only) is refused ({status_g}); no event")
    result("clause 8: attach-view replaces the xref and adds a viewpoint; refusals write nothing")


def prefs_state(web: Web) -> str:
    """The personal navigation switch as the preferences page shows it: ``on`` or ``off``."""
    status, page = web.get("/web/me/preferences")
    check(status == 200, f"the preferences page answered {status}")
    on = re.search(r'name="viewer_navigation"[^>]*value="on"[^>]*checked', page) is not None
    return "on" if on else "off"


def prefs_set(web: Web, value: str) -> None:
    csrf_status, page = web.get("/web/me/preferences")
    check(csrf_status == 200, "the preferences page answered no 200")
    found = CSRF_RE.search(page)
    check(found is not None, "the preferences page carries no CSRF token")
    web.csrf = found.group(1) if found else ""
    status, _ = web.post_form("/web/me/preferences", {"viewer_navigation": value})
    check(status == 303, f"the preferences set answered {status}")


def nav(world: World) -> None:
    lh = world.web("lhartmann")
    first = prefs_state(lh)
    model_pub = world.record_id("title", MODEL_PUBLIC)
    model_hid = world.record_id("title", MODEL_HIDDEN)
    linked = world.record_id("title", SCOPE_LINKED)
    api = world.api("lhartmann")
    fragment = frag(model_pub, linked)
    try:
        if first == "on":
            prefs_set(lh, "off")
        status, body = api_answer(lambda: api.referrers(PROJECT, fragment))
        check(status == 404, f"the reverse read with navigation off answered {status}")
        status_w, html_w = lh.post_form(f"/web/p/{PROJECT}/viewer/records", {"fragment": fragment})
        check(status_w == 404 and html_w.decode() == REFUSAL_TEXT,
              f"the web mirror with navigation off answered {status_w}")  # fmt: skip
        ok("navigation off: the reverse read and the web mirror give the one refusal")

        prefs_set(lh, "on")
        subject = f"MOD3 demo nav labour {stamp()}"
        status_c, _ = lh.create_labour(subject, fragment)
        check(status_c in (200, 201, 303), f"the nav requisition answered {status_c}")
        new_rec = world.record_id("title", subject)
        status, body = api_answer(lambda: api.referrers(PROJECT, fragment))
        check(status == 200, f"the reverse read answered {status}")
        ids = [row.record_id for row in body.rows]
        check(new_rec in ids, "the requisition at the linked scope is not listed")
        check(len(ids) <= 50, "more than 50 rows")
        status_w, html_w = lh.post_form(f"/web/p/{PROJECT}/viewer/records", {"fragment": fragment})
        html = html_w.decode()
        check(status_w == 200, f"the web mirror answered {status_w}")
        check(all(f"/web/p/{PROJECT}/records/{rid}" in html for rid in ids),
              "the web mirror lists fewer records")  # fmt: skip
        check("tlf:" not in html, "the web mirror carries the fragment text")
        ok(f"navigation on: {len(ids)} rows, the web mirror lists the same records")

        restricted = api_answer(lambda: api.referrers(PROJECT, frag(model_hid, linked)))
        missing = api_answer(lambda: api.referrers(PROJECT, frag(MISSING_ID, linked)))
        check(restricted == missing, f"restricted {restricted} vs missing {missing}")
        ok("the restricted model gives lhartmann the same refusal as a missing model")

        ip = world.api("ipetrov")
        punch = world.record_id("title", SUBJECT_HIDDEN)
        hits = dumped(api_answer(lambda: ip.locations(punch))[1])["hits"]
        hidden_frag = next(h["fragment"] for h in hits if model_hid in h["fragment"])
        _, ip_body = api_answer(lambda: ip.referrers(PROJECT, hidden_frag))
        check(
            punch in [r.record_id for r in ip_body.rows],
            "ipetrov does not see the punch item that points at MDL-0002",
        )
        ok("ipetrov (navigation on) sees the punch item at MDL-0002 through the API")
        result(
            "clause 9: navigation off refused, on lists the linked-scope records, the mirror "
            "matches, restricted equals missing, ipetrov sees the MDL-0002 punch item"
        )
    finally:
        prefs_set(lh, first)


def dumped(body: Any) -> dict[str, Any]:
    return body.model_dump(mode="json")  # type: ignore[no-any-return]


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
