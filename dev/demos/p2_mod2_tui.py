"""Driver for dev/demos/P2-MOD2.sh, clauses 8 and 9 on the TUI, the API and MCP (P2-MOD2-T11d).

It opens the ledger named by TL_DB (a SQLite file or a postgresql:// URL, read with `as_target`).
The API is the running `tl serve` at TL_API_URL, read with `ApiClient` as a person (a session token
from `sessions.sign_in`, the password from P2_MOD2_PASSWORD, never from the command line); the TUI
runs `TlApp` over an `EmbeddedClient`, opens the record for a key by posting `OpenRecord`, and reads
the Details tab at 120 x 40; the MCP tools run on a server built by `build_server` as the
actor named.
The locator is read from the process: each TUI scenario sets TL_LOCATOR before it opens the record.
Each mode prints one ``ok <what>`` line per check, then ``RESULT <one line>`` and exits 0. A miss
prints ``FAIL <what>`` on stderr and exits 1.

Modes (first argument):

* ``tui``: clause 8, the record screen's Locations section as lhartmann and ipetrov (fake and xref
  locators), the external notice, and the no-place item (no section).
* ``restricted``: clause 9, the restricted model MDL-0002 through the API, MCP and the TUI. The API,
  MCP and the TUI show it to ipetrov only: MCP reads as the actor's own clearance (ADR-0016
  section 3, tl_mcp/errors.py), so ipetrov (a controller) lists and reads it, lhartmann does not.
"""

from __future__ import annotations

import asyncio
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, NoReturn

from sqlalchemy import text
from tl_adapters.backend import open_backend
from tl_adapters.db import as_target, make_uow_factory, open_uow
from tl_api.client import ApiClient
from tl_core import confidentiality as cf
from tl_core.auth import sessions
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_mcp.identity import MCP_ACTIONS
from tl_mcp.server import build_server
from tl_mod_models.notice import EXTERNAL_NOTICE
from tl_mod_quality.commands import RaisePunchItem
from tl_mod_quality.handlers.punch import handle_raise_punch_item
from tl_tui.app import TlApp
from tl_tui.embedded import EmbeddedClient
from tl_tui.messages import OpenRecord
from tl_tui.widgets.record_view import RecordView

PROJECT = "P200"
SCOPE = f"project:{PROJECT}"
SOURCE = "p2-mod2-tui-demo"
WIDE = (120, 40)
BASE = "https://tl.demo.example"  # api.public_base_url in the scratch platform settings
MODES = ("tui", "restricted")
MISSING_ID = "01ZZZZZZZZZZZZZZZZZZZZZZZZ"  # an id that exists nowhere (26 characters)

# Seeded constants (T11a, dev/seed/demo_project/models.py): copied, not imported.
TAG = "200-V-1027"
TAG_TITLE = "Reactor feed valve"
MODEL_HIDDEN = "MDL-0002 Crude transfer model"
SUBJECT_PUBLIC = "MDL demo: valve on the unit model"
SUBJECT_HIDDEN = "MDL demo: line on the crude transfer model"
SUBJECT_NONE = "MDL demo: no place recorded"
LABEL_PUBLIC = "Valve V-1027 on the unit model"
LABEL_HIDDEN = "Line L-301 on the crude transfer model"
LABEL_4701 = "P&ID 4701 sheet 2 rev A: V-1027"
VENDOR_MODEL = "Vendor model"
VENDOR_LABEL = "Vendor valve on the vendor model"
NOTICE_LINE = f"{VENDOR_LABEL}: {EXTERNAL_NOTICE}"
ACTOR = {"lhartmann": "user:lhartmann", "ipetrov": "user:ipetrov", "gwhitfield": "user:gwhitfield"}


def ok(text_: str) -> None:
    print(f"ok {text_}", flush=True)


def miss(what: str) -> NoReturn:
    print(f"FAIL {what}", file=sys.stderr, flush=True)
    raise SystemExit(1)


def check(condition: bool, what: str) -> None:
    if not condition:
        miss(what)


class World:
    """The ledger in TL_DB, its API at TL_API_URL, and the people's sessions."""

    def __init__(self) -> None:
        self.target = as_target(os.environ["TL_DB"])
        self.backend = open_backend(self.target)
        self.workdir = Path(os.environ["P2_MOD2_WORKDIR"])
        self.url = os.environ["TL_API_URL"]
        self.password = os.environ["P2_MOD2_PASSWORD"]

    def viewer(self, actor: str) -> cf.Viewer:
        with self.backend(True) as uow:
            return cf.viewer_for_actor(uow.conn(), actor)

    def api(self, name: str) -> ApiClient:
        _, token = sessions.sign_in(self.backend, username=name, password=self.password)
        return ApiClient(self.url, token)

    def record(self, *, title: str | None = None, key: str | None = None) -> tuple[str, str]:
        """(record id, key) of the record with this title or key in the project; else a miss."""
        if key is not None:
            sql = "SELECT id, key FROM cur_core_record WHERE scope = :s AND key = :v"
            found = self._one(sql, s=SCOPE, v=key)
        else:
            sql = "SELECT id, key FROM cur_core_record WHERE scope = :s AND title = :v"
            found = self._one(sql, s=SCOPE, v=title)
        return found

    def _one(self, sql: str, **params: Any) -> tuple[str, str]:
        with open_uow(self.target, readonly=True) as uow:
            rows = list(uow.conn().execute(text(sql), params).all())
        check(len(rows) == 1, f"expected one record for {params}, found {len(rows)}")
        return str(rows[0][0]), str(rows[0][1])

    def model_id(self, title: str) -> str:
        """The id of the model whose record has this title (a models row joined to its record)."""
        sql = (
            "SELECT r.id FROM cur_core_record r JOIN cur_models_model m ON m.id = r.id "
            "WHERE r.scope = :s AND r.title = :v"
        )
        with open_uow(self.target, readonly=True) as uow:
            rows = list(uow.conn().execute(text(sql), {"s": SCOPE, "v": title}).all())
        check(len(rows) == 1, f"the model {title!r} is not on the ledger ({len(rows)} rows)")
        return str(rows[0][0])

    def write(self, handler: Callable[[Any, Any], Any], model: type, **fields: Any) -> Any:
        """One command, in its own unit of work, as the actor the fields name (in process)."""
        command = model(actor=fields.pop("actor"), source=SOURCE, scope=SCOPE, **fields)
        with open_uow(self.target) as uow:
            return handler(uow, command)

    def close(self) -> None:
        self.backend.close()


def mcp_server(world: World, actor: str) -> Any:
    """The MCP server for ``actor``; the models tools are registered by build_server."""

    def allow(who: str, action: str, resource: str) -> None:
        if action not in MCP_ACTIONS:
            raise PermissionError(f"{action} is not allowed for {who}")

    return build_server(
        make_uow_factory(world.target),
        actor=actor,
        authorize_hook=allow,
        lake_dir=world.workdir / "lake",
    )


def mcp_call(server: Any, tool: str, **arguments: Any) -> Any:
    try:
        result = asyncio.run(server.call_tool(tool, arguments))
    except Exception as exc:  # a failed tool is raised by the server (ToolError), not returned
        raise RuntimeError(str(exc)) from exc
    if result.is_error:
        raise RuntimeError(" ".join(getattr(block, "text", "") for block in result.content))
    content = result.structured_content
    return content["result"] if set(content) == {"result"} else content


def mcp_read(world: World, actor: str, tool: str, **arguments: Any) -> Any:
    """A read tool as ``actor``: ``guarded`` sets the viewer from the actor, so none is set here."""
    return mcp_call(mcp_server(world, actor), tool, **arguments)


def mcp_error(world: World, actor: str, tool: str, **arguments: Any) -> str:
    """The error text a read tool gives as ``actor``; a call that succeeds is a miss."""
    try:
        mcp_read(world, actor, tool, **arguments)
    except RuntimeError as exc:
        return str(exc)
    miss(f"{tool} as {actor} answered {arguments} instead of an error")


def rows_of(page: Any) -> list[dict[str, Any]]:
    """The rows of a list result (a dict with ``rows``, or the list itself)."""
    if isinstance(page, dict) and "rows" in page:
        return list(page["rows"])
    return list(page)


async def _settle(pilot: Any) -> None:
    """Let the key press and the workers of a screen finish (as the TUI tests do)."""
    await pilot.pause()
    await pilot.app.workers.wait_for_complete()
    await pilot.pause()
    await pilot.pause()


def screen_text(app: Any) -> str:
    strips = app.screen._compositor.render_strips()  # pyright: ignore[reportPrivateUsage]
    return "\n".join(strip.text.rstrip() for strip in strips)


def squeezed(text_: str) -> str:
    """The text with its spaces, line breaks and box borders removed: a long address wraps."""
    return "".join(ch for ch in text_ if not ch.isspace() and ch != "\u2502")


def section_of(text_: str) -> str:
    """The Locations section as printed: its heading and the lines after it, at most 12."""
    lines = text_.splitlines()
    starts = [i for i, line in enumerate(lines) if "Locations (" in line]
    if not starts:
        return "(no Locations section on the screen)"
    start = starts[0]
    section: list[str] = []
    for line in lines[start:]:
        if len(section) == 12 or (section and not line.strip()):
            break
        section.append(line.rstrip())
    return "\n".join(section)


def record_text(world: World, actor: str, key: str, size: tuple[int, int] = WIDE) -> str:
    """The Details tab of the record ``key`` as ``actor`` sees it, once the record view is loaded.

    The record is opened by posting `OpenRecord` to the app (what Enter on a grid row posts).
    """
    client = EmbeddedClient(world.backend, actor=actor)
    app = TlApp(client, scope=SCOPE, actor=actor)
    captured: dict[str, str] = {}

    async def scenario() -> None:
        async with app.run_test(size=size) as pilot:
            await _settle(pilot)
            app.post_message(OpenRecord(SCOPE, key))
            for _ in range(150):
                await _settle(pilot)
                if list(app.query(RecordView)):
                    break
                await pilot.pause(0.1)
            await _settle(pilot)
            captured["screen"] = type(app.screen).__name__
            captured["text"] = screen_text(app)
            captured["view"] = str(len(list(app.query(RecordView))))

    asyncio.run(scenario())
    check(captured.get("view") == "1", f"the record {key} did not open for {actor}: {captured}")
    return captured["text"]


def locator(name: str) -> None:
    """The locator this process reads (the TUI reads TL_LOCATOR at each call)."""
    os.environ["TL_LOCATOR"] = name


def tui(world: World) -> None:
    # (a) the drawing hits of the tag: lhartmann sees two, ipetrov all three
    locator("fake")
    tag_id, tag_key = world.record(key=TAG)
    client = EmbeddedClient(world.backend, actor=ACTOR["lhartmann"])
    body = client.locations(tag_id)
    labels = [hit.label for hit in body.hits]
    check(len(labels) == 2, f"lhartmann's fake hits are {labels}, not two")
    text_l = record_text(world, ACTOR["lhartmann"], tag_key)
    check("Locations (2)" in text_l, "the tag does not show Locations (2) as lhartmann")
    for label in labels:
        check(label in text_l, f"the label {label!r} is not on the tag's screen as lhartmann")
    check(LABEL_4701 not in text_l, "the restricted drawing label reached lhartmann's screen")
    ok(f"TUI as lhartmann, fake: Locations (2), labels {labels}, not the 4701 label")
    print(section_of(text_l), flush=True)
    addressed = [h for h in body.hits if h.open.kind == "pdf" and h.open.url]
    if not addressed:
        miss("no drawing hit on the ledger has an address (no pdf hit with a url)")
    hit = addressed[0]
    line = f"Open {hit.label}: {BASE}{hit.open.url}"
    check(
        squeezed(line) in squeezed(text_l),
        f"the address line {line!r} is not on the tag's screen as lhartmann",
    )
    ok(f"TUI as lhartmann: {line}")
    text_i = record_text(world, ACTOR["ipetrov"], tag_key)
    check("Locations (3)" in text_i, "the tag does not show Locations (3) as ipetrov")
    check(LABEL_4701 in text_i, "ipetrov's screen does not show the 4701 label")
    ok("TUI as ipetrov, fake: Locations (3) and the 4701 label")

    # (b) the xref locator: the public punch item shows its one place and no address
    locator("xref")
    _, public_key = world.record(title=SUBJECT_PUBLIC)
    text_b = record_text(world, ACTOR["lhartmann"], public_key)
    check("Locations (1)" in text_b, "the public punch item does not show Locations (1)")
    check(LABEL_PUBLIC in text_b, f"the label {LABEL_PUBLIC!r} is not on the punch item's screen")
    check(f"Open {LABEL_PUBLIC}" not in text_b, "an xref pane hit printed an Open line")
    ok(f"TUI as lhartmann, xref: Locations (1), {LABEL_PUBLIC!r}, no Open line")

    # (c) an external model's place: the notice is on the line
    vendor_id = world.model_id(VENDOR_MODEL)
    with cf.use_viewer(world.viewer(ACTOR["lhartmann"])):
        raised = world.write(
            handle_raise_punch_item,
            RaisePunchItem,
            actor=ACTOR["lhartmann"],
            subject="TUI notice demo: vendor model",
            category="B",
        )
        world.write(
            handle_set_pset_values,
            SetPsetValues,
            actor=ACTOR["lhartmann"],
            stream_id=str(raised.stream_id),
            expected_version=raised.version,
            pset="xref",
            layer="standard",
            values={"kind": "model", "document_id": vendor_id, "location_text": VENDOR_LABEL},
        )
    text_c = record_text(world, ACTOR["lhartmann"], str(raised.key))
    check("Locations (1)" in text_c, "the notice item does not show Locations (1)")
    check(
        squeezed(NOTICE_LINE) in squeezed(text_c),
        f"the notice line {NOTICE_LINE!r} is not on the screen:\n{section_of(text_c)}",
    )
    ok(f"TUI as lhartmann: {NOTICE_LINE!r} on the external model's place")

    # (d) the item with no place recorded: no Locations section at all
    _, none_key = world.record(title=SUBJECT_NONE)
    text_d = record_text(world, ACTOR["lhartmann"], none_key)
    check("Locations (" not in text_d, "the no-place item shows a Locations section")
    ok("TUI as lhartmann: the no-place item has no Locations section")
    print(
        "RESULT tui: clause 8 holds: fake drawing places (2 and 3), the xref place with no "
        "address, the external notice, and no section for the item with no place",
        flush=True,
    )


def restricted(world: World) -> None:
    model_id = world.model_id(MODEL_HIDDEN)
    hidden_id, _ = world.record(title=SUBJECT_HIDDEN)
    none_id, _ = world.record(title=SUBJECT_NONE)

    # (a) the API: the restricted model's place is ipetrov's only
    clients = {name: world.api(name) for name in ("ipetrov", "lhartmann", "gwhitfield")}
    none_body = clients["lhartmann"].locations(none_id).model_dump()
    for name, client in clients.items():
        body = client.locations(hidden_id)
        labels = [hit.label for hit in body.hits]
        if name == "ipetrov":
            check(labels == [LABEL_HIDDEN], f"ipetrov's API hits are {labels}")
            ok(f"API as ipetrov: one hit, {LABEL_HIDDEN!r}")
        else:
            check(labels == [], f"the API gave {name} hits {labels}")
            check(body.model_dump() == none_body, f"{name}'s body differs from the no-place body")
            ok(f"API as {name}: no hit, body equal to the no-place item's")

    # (b) MCP in process: ADR-0016 section 3 sets the viewer on every MCP call from the actor
    # (tl_mcp/errors.py), so ipetrov (a controller) reads MDL-0002 and lhartmann (a user) does not.
    listed_i = rows_of(mcp_read(world, ACTOR["ipetrov"], "list_models", project=PROJECT))
    check(
        any("MDL-0002" in str(row) for row in listed_i),
        "ipetrov's MCP list does not name MDL-0002",
    )
    detail = mcp_read(world, ACTOR["ipetrov"], "get_model", project=PROJECT, model_id=model_id)
    check(
        "MDL-0002" in str(detail) and model_id in str(detail),
        "ipetrov's MCP get_model does not answer MDL-0002",
    )
    ok("MCP as ipetrov: list names MDL-0002; get_model answers it")
    listed_l = rows_of(mcp_read(world, ACTOR["lhartmann"], "list_models", project=PROJECT))
    check(
        all("MDL-0002" not in str(row) for row in listed_l),
        "lhartmann's MCP list names MDL-0002",
    )
    err_hidden = mcp_error(
        world, ACTOR["lhartmann"], "get_model", project=PROJECT, model_id=model_id
    )
    err_missing = mcp_error(
        world, ACTOR["lhartmann"], "get_model", project=PROJECT, model_id=MISSING_ID
    )
    check(
        err_hidden.replace(model_id, "<id>") == err_missing.replace(MISSING_ID, "<id>"),
        f"lhartmann's get_model texts differ: {err_hidden!r} and {err_missing!r}",
    )
    ok(
        f"MCP as lhartmann: list lacks MDL-0002; get_model answers as for a missing id: "
        f"{err_hidden}"
    )

    # (c) the TUI at 120 x 40: the restricted model's place for ipetrov, none for lhartmann
    locator("xref")
    text_i = record_text(world, ACTOR["ipetrov"], world.record(title=SUBJECT_HIDDEN)[1])
    check("Locations (1)" in text_i, "ipetrov's screen lacks Locations (1) for the restricted item")
    check(LABEL_HIDDEN in text_i, f"ipetrov's screen lacks {LABEL_HIDDEN!r}")
    ok(f"TUI as ipetrov: Locations (1) and {LABEL_HIDDEN!r}")
    print(section_of(text_i), flush=True)
    text_l = record_text(world, ACTOR["lhartmann"], world.record(title=SUBJECT_HIDDEN)[1])
    check("Locations (" not in text_l, "lhartmann's screen shows a Locations section")
    check(LABEL_HIDDEN not in text_l, "the restricted label reached lhartmann's screen")
    ok("TUI as lhartmann: no Locations section and not the label")
    print(
        "RESULT restricted: clause 9 holds: the API, MCP and the TUI show the place to "
        "ipetrov only",
        flush=True,
    )


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in MODES:
        print(f"usage: p2_mod2_tui.py {{{'|'.join(MODES)}}}", file=sys.stderr)
        return 2
    world = World()
    try:
        if argv[1] == "tui":
            tui(world)
        else:
            restricted(world)
    finally:
        world.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
