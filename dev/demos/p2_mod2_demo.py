"""Driver for dev/demos/P2-MOD2.sh: demo clauses 1, 2, 3 and 10 (ticket P2-MOD2-T11c).

The API is the running ``tl serve`` at TL_API_URL, read with ``ApiClient`` as a person (a session
token from ``sessions.sign_in``, password P2_MOD2_PASSWORD). The agent's clause runs the MCP server
in process as the account ``triage``. Each mode prints ``ok <what>`` lines and a final
``RESULT <line>``; the shell prints ``PASS clause N``. A miss prints ``FAIL <what>`` and exits 1.

Modes: ``xref`` (clause 1, as lhartmann), ``fake`` (clause 2, TL_LOCATOR=fake), ``places``
(clause 3, TL_LOCATOR=xref), ``agent`` (clause 10, MCP as triage).
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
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
from tl_core.locators.fragment import FragmentError, parse_fragment
from tl_core.services.errors import RecordNotFoundError, UnsupportedFieldError
from tl_core.services.psets import SetPsetValues
from tl_mcp.identity import MCP_ACTIONS
from tl_mcp.server import build_server
from tl_mod_quality.commands import RaisePunchItem
from tl_mod_requisitions.commands import LaborBody, RaiseRequisition

# Copied from dev/seed/demo_project/models.py (T11a); the driver does not import the seed.
PROJECT = "P200"
SCOPE = f"project:{PROJECT}"
MODEL_PUBLIC = "MDL-0001 Tank farm unit model"
MODEL_HIDDEN = "MDL-0002 Crude transfer model"
SUBJECT_PUBLIC = "MDL demo: valve on the unit model"
SUBJECT_HIDDEN = "MDL demo: line on the crude transfer model"
SUBJECT_NONE = "MDL demo: no place recorded"
LABEL_PUBLIC = "Valve V-1027 on the unit model"
LABEL_HIDDEN = "Line L-301 on the crude transfer model"
# Anchor records (the seeds of the documents and models sections).
TAG = "200-V-1027"
DOC_PID_4701 = "P200-200-PID-4701"  # restricted
DOC_PID_4702 = "P200-200-PID-4702"
MISSING_ID = "01ZZZZZZZZZZZZZZZZZZZZZZZZ"  # an id that exists nowhere (26 characters)
MISSING_KEY = "P200-PUN-9999"  # a key that exists nowhere
AGENT_ACCOUNT = "triage"
LOCATION_KEYS = {"hits", "next_cursor", "index_as_of", "offered"}


def ok(line: str) -> None:
    print(f"ok {line}", flush=True)


def miss(what: str) -> NoReturn:
    print(f"FAIL {what}", file=sys.stderr, flush=True)
    raise SystemExit(1)


def check(condition: bool, what: str) -> None:
    if not condition:
        miss(what)


def without(value: str, key: str) -> str:
    return value.replace(key, "<id>")


class World:
    """The ledger in TL_DB, its API at TL_API_URL, and the people's sessions."""

    def __init__(self) -> None:
        self.target = as_target(os.environ["TL_DB"])
        self.backend = open_backend(self.target)
        self.url = os.environ["TL_API_URL"]
        self.password = os.environ["P2_MOD2_PASSWORD"]
        self.workdir = Path(os.environ["P2_MOD2_WORKDIR"])

    def one(self, sql: str, **params: Any) -> Any:
        with self.backend(True) as uow:
            row = uow.conn().execute(text(sql), params).first()
        if row is None:
            miss(f"no row for {sql} {params}")
        return row

    def record_id(self, column: str, value: str) -> str:
        """The id of the P200 record whose ``title`` or ``key`` is ``value`` (column is fixed)."""
        assert column in ("title", "key")
        sql = f"SELECT id FROM cur_core_record WHERE {column} = :v AND scope = :s AND NOT voided"
        return str(self.one(sql, v=value, s=SCOPE).id)

    def key_of(self, record_id: str) -> str:
        return str(self.one("SELECT key FROM cur_core_record WHERE id = :i", i=record_id).key)

    def version(self, record_id: str) -> int:
        return int(
            self.one("SELECT version FROM cur_core_record WHERE id = :i", i=record_id).version
        )

    def viewer(self, actor: str) -> cf.Viewer:
        with self.backend(True) as uow:
            return cf.viewer_for_actor(uow.conn(), actor)

    def events(self) -> int:
        return int(self.one("SELECT COUNT(*) AS n FROM events").n)

    def api(self, name: str) -> ApiClient:
        _, token = sessions.sign_in(self.backend, username=name, password=self.password)
        return ApiClient(self.url, token)

    def agent_actor(self) -> str:
        row = self.one(
            "SELECT kind, username FROM cur_account WHERE username = :u", u=AGENT_ACCOUNT
        )
        check(row.kind == "agent", f"the account {AGENT_ACCOUNT} is not an agent")
        return f"agent:{row.username}"

    def close(self) -> None:
        self.backend.close()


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
    """A read tool as ``actor``: ``guarded`` sets the viewer from the actor (an agent reads as the
    lowest clearance); the outer ``use_viewer`` below is then redundant."""
    with cf.use_viewer(world.viewer(actor)):
        server = mcp_server(world, actor)
        try:
            result = asyncio.run(server.call_tool(tool, arguments))
        except Exception as exc:  # a failed tool is raised by the server (ToolError)
            raise RuntimeError(str(exc)) from exc
    if result.is_error:
        raise RuntimeError(" ".join(getattr(block, "text", "") for block in result.content))
    content = result.structured_content
    return content["result"] if set(content) == {"result"} else content


def mcp_error(world: World, actor: str, tool: str, **arguments: Any) -> str:
    """The error text a read tool gives as ``actor``; a call that succeeds is a miss."""
    try:
        mcp_read(world, actor, tool, **arguments)
    except RuntimeError as exc:
        return str(exc)
    miss(f"{tool} as {actor} answered {arguments} instead of an error")


def locations_or_status(api: ApiClient, record_id: str) -> tuple[int, Any]:
    """(200, body) or (status, text) for the API's answer to ``locations``."""
    try:
        return 200, api.locations(record_id)
    except RecordNotFoundError as exc:
        return 404, str(exc)
    except ApiError as exc:
        return exc.status, exc.message


def dumped(body: Any) -> dict[str, Any]:
    return body.model_dump(mode="json")


def hit_view(hits: list[dict[str, Any]]) -> list[tuple[str, str, str]]:
    return [(h["label"], h["fragment"], h["open"]["kind"]) for h in hits]


def write_xref(api: ApiClient, world: World, stream_id: str, values: dict[str, Any]) -> str:
    """Write ``xref`` values as lhartmann. Returns the refusal's text, or "" when accepted."""
    before = world.version(stream_id)
    cmd = SetPsetValues(
        actor="user:lhartmann",
        source="demo",
        scope=SCOPE,
        stream_id=stream_id,
        expected_version=before,
        pset="xref",
        layer="standard",
        values=values,
    )
    try:
        api.set_pset_values(cmd)
    except ApiError as exc:
        message = exc.message
    except (RecordNotFoundError, UnsupportedFieldError) as exc:
        message = str(exc)
    else:
        return ""
    check(world.version(stream_id) == before, f"a refused write moved {stream_id}")
    return message


def xref(world: World) -> None:
    api = world.api("lhartmann")
    model_pub = world.record_id("title", MODEL_PUBLIC)
    model_hid = world.record_id("title", MODEL_HIDDEN)
    pid_4702 = world.record_id("key", DOC_PID_4702)
    punch = api._command(  # pyright: ignore[reportPrivateUsage]
        "RaisePunchItem",
        RaisePunchItem(
            actor="user:lhartmann",
            source="demo",
            scope=SCOPE,
            subject="xref write demo",
            category="B",
        ),
    )
    check(
        write_xref(
            api,
            world,
            punch.stream_id,
            {"kind": "model", "document_id": model_pub, "location_text": LABEL_PUBLIC},
        )
        == "",
        "the model xref was refused",
    )
    labour = LaborBody(
        kind="labor",
        subject="xref write demo labour",
        craft="Pipefitter",
        headcount=2,
        start_date="2026-11-09",
        end_date="2026-11-13",
    )
    req = api._command(  # pyright: ignore[reportPrivateUsage]
        "RaiseRequisition",
        RaiseRequisition(actor="user:lhartmann", source="demo", scope=SCOPE, requisition=labour),
    )
    check(
        write_xref(
            api, world, req.stream_id, {"kind": "drawing", "document_id": pid_4702, "page": 1}
        )
        == "",
        "the drawing xref was refused",
    )
    ok("lhartmann raised a punch item and a labour requisition, and wrote both xrefs")

    cols = "pset__xref__kind AS k, pset__xref__document_id AS d, pset__xref__page AS p"
    for stream_id, want in (
        (punch.stream_id, ("model", model_pub, None)),
        (req.stream_id, ("drawing", pid_4702, 1)),
    ):
        row = world.one(f"SELECT {cols} FROM cur_core_record WHERE id = :i", i=stream_id)
        got = (row.k, row.d, None if row.p is None else int(row.p))
        check(got == want, f"promoted xref columns of {stream_id}: {got}, want {want}")
    ok("cur_core_record holds the promoted xref columns (kind, document_id, page)")

    hidden = write_xref(api, world, punch.stream_id, {"kind": "model", "document_id": model_hid})
    missing = write_xref(api, world, punch.stream_id, {"kind": "model", "document_id": MISSING_ID})
    paged = write_xref(
        api, world, punch.stream_id, {"kind": "model", "document_id": model_pub, "page": 1}
    )
    check(hidden != "" and missing != "" and paged != "", "a refusal was accepted")
    print(f"refused (restricted model {MODEL_HIDDEN!r}): {hidden}", flush=True)
    print(f"refused (unknown id): {missing}", flush=True)
    print(f"refused (model with a page): {paged}", flush=True)
    check(
        without(hidden, model_hid) == without(missing, MISSING_ID),
        f"the two refusals differ: {hidden!r} and {missing!r}",
    )
    ok("the restricted model and the unknown id give one text; the page refusal holds")
    result("clause 1: both xrefs written and read back; 3 refusals, versions unchanged")


def result(line: str) -> None:
    print(f"RESULT {line}", flush=True)


def fake(world: World) -> None:
    tag = world.record_id("key", TAG)
    hid_4701 = world.record_id("key", DOC_PID_4701)
    answers: dict[str, dict[str, Any]] = {}
    for name in ("ipetrov", "lhartmann", "gwhitfield", "mokafor"):
        status, body = locations_or_status(world.api(name), tag)
        if status != 200:
            print(f"{name}: status {status} {body}", flush=True)
            check(name not in ("ipetrov", "lhartmann", "gwhitfield"), f"{name} got {status}")
            continue
        data = dumped(body)
        check(set(data) == LOCATION_KEYS, f"{name}: body keys {sorted(data)}")
        check(data["offered"] is True, f"{name}: offered is not true")
        answers[name] = data
        ok(f"{name}: {len(data['hits'])} hit(s) on {TAG}")

    full = answers["ipetrov"]
    check(len(full["hits"]) == 3, f"ipetrov sees {len(full['hits'])} hits, not three")
    check(any("4701" in h["label"] for h in full["hits"]), "ipetrov lacks the 4701 label")
    full_frags = {h["fragment"] for h in full["hits"]}
    for name in ("lhartmann", "gwhitfield"):
        data = answers[name]
        check(len(data["hits"]) == 2, f"{name} sees {len(data['hits'])} hits, not two")
        check("4701" not in json.dumps(data), f"{name} sees the 4701 label")
        check(
            {h["fragment"] for h in data["hits"]} <= full_frags, f"{name} sees a hit ipetrov lacks"
        )
    ok("lhartmann and gwhitfield see rev B and rev A on 4702, not the 4701 label")
    ok("ipetrov sees all three; every reader's hits are a subset of ipetrov's")

    lh = world.api("lhartmann")
    status_h, text_h = locations_or_status(lh, hid_4701)
    status_m, text_m = locations_or_status(lh, MISSING_ID)
    check(status_h == 404 and status_m == 404, f"restricted {status_h}, missing {status_m}")
    check(
        without(text_h, hid_4701) == without(text_m, MISSING_ID),
        f"restricted and missing texts differ: {text_h!r} and {text_m!r}",
    )
    ok(f"the restricted 4701 id answers as a missing id: {text_m}")
    result(
        f"clause 2: ipetrov {len(full['hits'])} hits, lhartmann 2, gwhitfield 2, "
        f"mokafor {'200' if 'mokafor' in answers else 'refused'}; restricted id answers as missing"
    )


def places(world: World) -> None:
    pub = world.record_id("title", SUBJECT_PUBLIC)
    hid = world.record_id("title", SUBJECT_HIDDEN)
    none = world.record_id("title", SUBJECT_NONE)
    model_pub = world.record_id("title", MODEL_PUBLIC)
    model_hid = world.record_id("title", MODEL_HIDDEN)
    counts: dict[str, int] = {}
    for name in ("lhartmann", "gwhitfield"):
        api = world.api(name)
        public = dumped(api.locations(pub))["hits"]
        check(len(public) == 1, f"{name}: the public item has {len(public)} hits")
        hit = public[0]
        check(
            hit["kind"] == "model"
            and hit["label"] == LABEL_PUBLIC
            and hit["matched_on"] == "xref"
            and hit["open"]["kind"] == "pane",
            f"{name}: the public hit is {hit}",
        )
        try:
            parse_fragment(hit["fragment"])
        except FragmentError as exc:
            miss(f"the fragment {hit['fragment']!r} does not parse: {exc}")
        check(model_pub in hit["fragment"], f"the fragment does not name {model_pub}")
        restricted = dumped(api.locations(hid))
        empty = dumped(api.locations(none))
        for label, body in (("restricted-model item", restricted), ("no-xref item", empty)):
            check(body["hits"] == [] and body["next_cursor"] is None, f"{name}: {label}: {body}")
        check(restricted == empty, f"{name}: the two empty bodies differ")
        counts[name] = len(public)
        ok(f"{name}: public item 1 model hit (pane); restricted and no-xref items 0 hits")

    line = dumped(world.api("ipetrov").locations(hid))["hits"]
    check(len(line) == 1 and line[0]["label"] == LABEL_HIDDEN, f"ipetrov sees {line}")
    check(line[0]["open"]["kind"] == "pane", f"ipetrov open is {line[0]['open']}")
    check(model_hid in line[0]["fragment"], f"the fragment does not name {model_hid}")
    ok(f"ipetrov: the restricted-model item has {LABEL_HIDDEN!r} (pane)")
    result(
        f"clause 3: public item hits lhartmann {counts['lhartmann']}, gwhitfield "
        f"{counts['gwhitfield']}; restricted and no-xref 0; ipetrov restricted 1"
    )


def post_open(world: World, fragment: str) -> tuple[int, str]:
    """POST the viewer open with no session cookie; the status and the body."""
    request = urllib.request.Request(
        f"{world.url}/web/p/{PROJECT}/viewer/open",
        data=urllib.parse.urlencode({"fragment": fragment}).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
            return response.status, response.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


def agent(world: World) -> None:
    actor = world.agent_actor()
    pub = world.record_id("title", SUBJECT_PUBLIC)
    hid = world.record_id("title", SUBJECT_HIDDEN)
    model_pub = world.record_id("title", MODEL_PUBLIC)
    model_hid = world.record_id("title", MODEL_HIDDEN)
    api_pub = dumped(world.api("lhartmann").locations(pub))
    before = world.events()
    agent_pub = mcp_read(
        world, actor, "get_locations", project=PROJECT, record_key=world.key_of(pub)
    )
    # The viewer pane exists for a signed-in person only (tl_core/viewer/pane.py: an agent is off),
    # so the agent's open kind is "none" where the person's is "pane"; labels and fragments agree.
    agent_view = hit_view(agent_pub["hits"])
    api_view = hit_view(api_pub["hits"])
    check(
        [h[:2] for h in agent_view] == [h[:2] for h in api_view],
        f"agent {agent_view} vs API {api_view}",
    )
    check(
        all(h[2] == "none" for h in agent_view),
        f"the agent was offered a viewer pane: {agent_view}",
    )
    ok(
        "get_locations for the public item: the same labels and fragments as the API; the agent "
        "has no viewer pane (open kind none, the person's is pane)"
    )
    agent_hid = mcp_read(
        world, actor, "get_locations", project=PROJECT, record_key=world.key_of(hid)
    )
    print(f"agent answer for the restricted-model item: {agent_hid}", flush=True)
    missing = mcp_error(world, actor, "get_locations", project=PROJECT, record_key=MISSING_KEY)
    print(f"agent error for a missing key: {missing}", flush=True)
    check(agent_hid["hits"] == [], f"the agent sees hits on the restricted-model item: {agent_hid}")
    none_key = world.key_of(world.record_id("title", SUBJECT_NONE))
    agent_none = mcp_read(world, actor, "get_locations", project=PROJECT, record_key=none_key)
    check(
        agent_hid == agent_none, f"restricted-model item {agent_hid} vs no-xref item {agent_none}"
    )
    ok("get_locations for the restricted-model item: no hit, the answer of the no-xref item")

    lh_list = mcp_read(world, "user:lhartmann", "list_models", project=PROJECT)
    check(mcp_read(world, actor, "list_models", project=PROJECT) == lh_list, "list_models differs")
    lh_model = mcp_read(world, "user:lhartmann", "get_model", project=PROJECT, model_id=model_pub)
    check(
        mcp_read(world, actor, "get_model", project=PROJECT, model_id=model_pub) == lh_model,
        "get_model differs",
    )
    agent_err = mcp_error(world, actor, "get_model", project=PROJECT, model_id=model_hid)
    lh_err = mcp_error(world, "user:lhartmann", "get_model", project=PROJECT, model_id=model_hid)
    check(agent_err == lh_err, f"get_model of MDL-0002: {agent_err!r} vs {lh_err!r}")
    ok(f"list_models and get_model as the agent match lhartmann; MDL-0002 answers {agent_err!r}")

    status, body = post_open(world, api_pub["hits"][0]["fragment"])
    check(400 <= status < 500, f"the viewer open answered {status} with no cookie")
    check("sources" not in body, "the refused viewer open holds sources")
    ok(f"POST viewer/open without a session cookie is refused ({status}); no sources")
    check(world.events() == before, "the agent's calls filed events")
    ok("the events row count is unchanged by the agent's calls")
    result("clause 10: the agent matches lhartmann on the public item and the models; no events")


MODE_FUNCTIONS: dict[str, Callable[[World], None]] = {
    "xref": xref,
    "fake": fake,
    "places": places,
    "agent": agent,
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
