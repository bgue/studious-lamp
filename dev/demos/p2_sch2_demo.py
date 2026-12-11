"""Driver for dev/demos/P2-SCH2.sh: the checks that are awkward in bash.

It opens the ledger named by TL_DB (a SQLite file or a postgresql:// URL, read with `as_target`).
The reads go over the running `tl serve` at TL_API_URL as a person (a session token from
`sessions.sign_in`, raw bodies with urllib so that a byte comparison sees the server's bytes); the
MCP tools run on a server built by `build_server` as the actor named. Each mode prints one
``ok <what>`` line per check; the shell prints the ``PASS clause N`` line once the mode has
returned. A miss prints ``FAIL <what>`` and exits 1.

The certifications of clauses 1 and 2 are made here, in process, through the real
``CertifyScheduleSnapshot`` handler and the same access check the CLI runs
(``require_command_access``), with an explicit effective time on three different days. The
reason is in the report: the CLI stamps the wall clock, and the as-of day placement needs three
days. Nothing else in the demo writes outside the ``tl`` commands.

Modes (first argument):

* ``prepare DIR``: write update-1.xer, update-2.xer (one activity renamed to start with ``=``) and
  update-3.xer.
* ``certify NUMBER KIND DAY``: certify snapshot NUMBER of MAIN as KIND, stamped on DAY (as sue).
* ``clause1``: C1 and C2 are current, the list of the project's certifications has them.
* ``c2-record FILE`` / ``c2-check FILE``: C2 before and after C3 is certified.
* ``clause2``: status=current lists C1 and C3; status=all lists C2 past, superseded by 3.
* ``clause3``: as-of days select what was in force.
* ``clause4``: the activities of C2 and C3 walked by next_offset (JSON and CSV) and a 422 limit.
* ``clause5``: the relationships walked the same way, and the CSV text guard on activity names.
* ``clause6``: the twin world (other project, unknown schedule, unknown number); the agent, which
  holds the word, reads the same bytes as the reader.
* ``clause7 LS SHOW ACT REL``: the CLI's text and CSV output equal the routes' rows.
* ``clause8``: the four MCP tools are registered; the agent with the word reads the routes' rows,
  and without the word on a project is refused with one text; the reader reads.
"""

from __future__ import annotations

import asyncio
import csv
import io
import json
import os
import sys
import urllib.error
import urllib.request
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NoReturn

from tl_adapters.backend import open_backend
from tl_adapters.db import as_target, make_uow_factory, open_uow
from tl_core.auth import module_roles, sessions
from tl_core.auth.module_roles import require_command_access
from tl_core.util import effective_time
from tl_mcp.identity import MCP_ACTIONS, token_authorizer
from tl_mcp.server import build_server
from tl_mod_schedule import certified, views
from tl_mod_schedule.certified_tools import CERTIFIED_MCP_ACTIONS
from tl_mod_schedule.handlers.certify import (
    CertifyScheduleSnapshot,
    handle_certify_schedule_snapshot,
)
from tl_xer.synth import make_xer, next_week, week_pair

PROJECT = "P123"
OTHER = "P999"  # another project key: the reader holds the same derived word there, no schedule
SCOPE = f"project:{PROJECT}"
SCHEDULE = "MAIN"
BASE = f"/projects/{PROJECT}/certified-schedules"
PASSWORDS = {  # the documented dev passwords the shell seeds the people with
    "sue": "a long passphrase for sue",
    "reader": "a long passphrase for reader",
}
AGENT = "agent:triage"
#: The day each certification is stamped on (UTC noon). Clause 3 asks about the days between them.
DAYS = {1: "2026-12-01", 2: "2026-12-03", 3: "2026-12-07"}
#: A name the second snapshot changes to start with "=": the CSV guard must neutralise it.
FORMULA_NAME = "=Pipe rack sum"
FORMULA_ACTIVITY = "A1000"
#: The sample of activities and relationships walked per page; small, so that paging is walked.
PAGE = 3
#: The one text a missing, other-project or unknown certification gets (certified.NOT_FOUND).
NOT_FOUND = certified.NOT_FOUND

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never a proxy for loopback


def ok(text: str) -> None:
    print(f"ok {text}", flush=True)


def miss(what: str) -> NoReturn:
    print(f"FAIL {what}", flush=True)
    raise SystemExit(1)


def check(condition: bool, what: str) -> None:
    if not condition:
        miss(what)


def target() -> Any:
    return as_target(os.environ["TL_DB"])


# --- XER files --------------------------------------------------------------------------------


def prepare(directory: str) -> None:
    out = Path(directory)
    first, second = week_pair()
    renamed = tuple(
        replace(s, name=FORMULA_NAME) if s.code == FORMULA_ACTIVITY else s for s in second.specs
    )
    second = replace(second, specs=renamed)
    third = next_week(second, 1, 2)
    for name, scenario in (
        ("update-1.xer", first),
        ("update-2.xer", second),
        ("update-3.xer", third),
    ):
        (out / name).write_bytes(make_xer(scenario))
    ok(f"wrote 3 XER updates with a formula-like name in update-2 ({FORMULA_ACTIVITY})")


# --- certifications, in process ---------------------------------------------------------------


def certify(number: int, kind: str, day: str) -> None:
    """Certify snapshot ``number`` as ``kind``, stamped on ``day``, as the document controller."""
    db = target()
    with open_uow(db, readonly=True) as uow:
        found = views.find_schedule(uow.conn(), SCOPE, SCHEDULE)
        snapshot = views.find_snapshot(uow.conn(), found, number)
    at = datetime.fromisoformat(f"{day}T12:00:00").replace(tzinfo=UTC)
    command = CertifyScheduleSnapshot(
        actor="user:sue", source="cli", scope=SCOPE, snapshot_id=snapshot.id, kind=kind
    )
    with effective_time(at), open_uow(db) as uow:
        require_command_access(uow.conn(), command)
        made = handle_certify_schedule_snapshot(uow, command)
    ok(f"certified {made.key} as {kind} on {day}")


# --- the people's API ---------------------------------------------------------------------------


def token_for(name: str) -> str:
    backend = open_backend(target())
    try:
        _, token = sessions.sign_in(backend, username=name, password=PASSWORDS[name])
    finally:
        backend.close()
    return token


def call(method: str, path: str, token: str | None) -> tuple[int, bytes, Any]:
    """One request; the status, the raw body and the response headers (4xx and 5xx included)."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    req = urllib.request.Request(os.environ["TL_API_URL"] + path, method=method, headers=headers)
    try:
        with _OPENER.open(req, timeout=60) as resp:
            return resp.status, resp.read(), resp.headers
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), exc.headers


def get_json(path: str, token: str) -> Any:
    status, body, _ = call("GET", path, token)
    check(status == 200, f"GET {path} answered {status}, not 200")
    return json.loads(body)


def walk_json(
    path: str, token: str, limit: int
) -> tuple[int, list[dict[str, Any]], dict[str, Any]]:
    """Every page of a JSON route by ``next_offset``: the total, the rows, the header."""
    rows: list[dict[str, Any]] = []
    offset = 0
    header: dict[str, Any] = {}
    while True:
        page = get_json(f"{path}?limit={limit}&offset={offset}", token)
        check(page["offset"] == offset, f"{path}: page offset {page['offset']} is not {offset}")
        rows.extend(page["rows"])
        header = page.get("header", header)
        if page["next_offset"] is None:
            check(offset + len(page["rows"]) == page["total"], f"{path}: rows cut before the total")
            return page["total"], rows, header
        check(page["next_offset"] == offset + len(page["rows"]), f"{path}: a page cut rows")
        offset = page["next_offset"]


def walk_csv(path: str, token: str, limit: int) -> list[dict[str, str]]:
    """Every page of a CSV route by ``X-Next-Offset``: the rows of all pages, in order."""
    rows: list[dict[str, str]] = []
    offset = 0
    while True:
        status, body, headers = call(
            "GET", f"{path}?format=csv&limit={limit}&offset={offset}", token
        )
        check(status == 200, f"CSV {path} answered {status}")
        page = list(csv.DictReader(io.StringIO(body.decode("utf-8"), newline="")))
        check(int(headers["X-Row-Count"]) == len(page), f"{path}: X-Row-Count is not the page")
        rows.extend(page)
        nxt = headers["X-Next-Offset"]
        if nxt in ("", None):
            return rows
        offset = int(nxt)


def header_of(number: int, token: str) -> dict[str, Any]:
    return get_json(f"{BASE}/{SCHEDULE}/{number}", token)


def keys(listing: dict[str, Any]) -> set[str]:
    return {row["key"] for row in listing["rows"]}


# --- the clauses --------------------------------------------------------------------------------


def clause1() -> None:
    token = token_for("reader")
    listing = get_json(f"{BASE}?status=current", token)
    check(
        keys(listing) == {"MAIN#C1", "MAIN#C2"}, f"current is {sorted(keys(listing))}, not C1, C2"
    )
    ok("C1 (baseline, snapshot 1) and C2 (update, snapshot 2) are the current certifications")


def c2_body(token: str) -> bytes:
    """C2 as the reader sees it, minus what changes when C3 lands (status, superseded_by), with
    every activity row: the same canonical bytes before and after."""
    header = dict(header_of(2, token))
    header.pop("status", None)
    header.pop("superseded_by_number", None)
    total, rows, embedded = walk_json(f"{BASE}/{SCHEDULE}/2/activities", token, 1000)
    embedded = dict(embedded)
    embedded.pop("status", None)
    embedded.pop("superseded_by_number", None)
    return json.dumps(
        {"header": header, "embedded": embedded, "total": total, "rows": rows},
        sort_keys=True,
        ensure_ascii=False,
    ).encode("utf-8")


def c2_record(path: str) -> None:
    Path(path).write_bytes(c2_body(token_for("reader")))
    ok("recorded C2 (header, and its activities in full) before C3")


def c2_check(path: str) -> None:
    check(
        c2_body(token_for("reader")) == Path(path).read_bytes(), "C2 changed after C3 was certified"
    )
    ok("C2's header and activities are byte-identical after C3 was certified")


def clause2() -> None:
    token = token_for("reader")
    current = get_json(f"{BASE}?status=current", token)
    check(keys(current) == {"MAIN#C1", "MAIN#C3"}, f"current is {sorted(keys(current))}")
    everything = get_json(f"{BASE}?status=all", token)
    check(
        keys(everything) == {"MAIN#C1", "MAIN#C2", "MAIN#C3"},
        f"all is {sorted(keys(everything))}",
    )
    by_key = {row["key"]: row for row in everything["rows"]}
    check(by_key["MAIN#C2"]["status"] == "past", "C2 is not past")
    check(by_key["MAIN#C2"]["superseded_by_number"] == 3, "C2 is not superseded by 3")
    check(by_key["MAIN#C1"]["status"] == "current", "C1 is not current")
    check(by_key["MAIN#C3"]["status"] == "current", "C3 is not current")
    ok("status=current lists C1 and C3; status=all lists C1, C2 (past, superseded by 3), C3")


def clause3() -> None:
    token = token_for("reader")
    between = get_json(f"{BASE}?as_of=2026-12-05", token)  # ignores status
    check(keys(between) == {"MAIN#C1", "MAIN#C2"}, f"as of 12-05 is {sorted(keys(between))}")
    check(
        [r["key"] for r in between["rows"] if r["kind"] == "update"] == ["MAIN#C2"],
        "as of 12-05 the update in force is not C2",
    )
    after = get_json(f"{BASE}?as_of=2026-12-08", token)
    check(
        [r["key"] for r in after["rows"] if r["kind"] == "update"] == ["MAIN#C3"],
        "as of 12-08 the update in force is not C3",
    )
    before = get_json(f"{BASE}?as_of=2026-11-30", token)
    check(before["total"] == 0 and before["rows"] == [], "a day before C1 is not an empty list")
    ok("as of 12-05 the update in force is C2; as of 12-08 it is C3; before C1 the list is empty")


def clause4() -> None:
    token = token_for("reader")
    for number in (2, 3):
        path = f"{BASE}/{SCHEDULE}/{number}/activities"
        total, rows, header = walk_json(path, token, PAGE)
        ids = [r["activity_id"] for r in rows]
        check(total > PAGE, f"C{number} has too few activities to page")
        check(
            len(ids) == total == header["activity_count"], f"C{number}: rows, total, count differ"
        )
        check(len(set(ids)) == total, f"C{number}: a row appears twice")
        check(
            [r["activity_id"] for r in walk_csv(path, token, PAGE)] == ids,
            f"C{number}: CSV differs",
        )
        status, _, _ = call("GET", f"{path}?limit=5001", token)
        check(status == 422, f"limit=5001 answered {status}, not 422")
        ok(f"C{number} activities: {total} rows, each once, JSON and CSV agree; 422 at 5001")


def clause5() -> None:
    token = token_for("reader")
    for number in (2, 3):
        path = f"{BASE}/{SCHEDULE}/{number}/relationships"
        total, rows, header = walk_json(path, token, PAGE)
        check(
            len(rows) == total == header["relationship_count"], f"C{number}: relationships differ"
        )
        as_csv = walk_csv(path, token, PAGE)
        pairs = [(r["pred_activity_id"], r["succ_activity_id"]) for r in rows]
        check(
            [(r["pred_activity_id"], r["succ_activity_id"]) for r in as_csv] == pairs,
            f"C{number}: relationship CSV differs from JSON",
        )
        check(len(pairs) == len(set(pairs)), f"C{number}: a relationship appears twice")
        ok(f"C{number} relationships: {total} rows, JSON and CSV agree")
    # the guard: a text cell that starts with "=" comes out with a leading apostrophe
    csv_rows = walk_csv(f"{BASE}/{SCHEDULE}/2/activities", token, PAGE)
    named = [r for r in csv_rows if r["activity_id"] == FORMULA_ACTIVITY]
    check(len(named) == 1, f"{FORMULA_ACTIVITY} is missing from the C2 CSV")
    check(named[0]["name"] == "'" + FORMULA_NAME, f"CSV name is {named[0]['name']!r}")
    check(
        not any(v.startswith("=") for r in csv_rows for v in r.values() if v),
        "a CSV cell starts with = unguarded",
    )
    guarded = "'" + FORMULA_NAME
    ok(f"the C2 CSV holds {FORMULA_NAME!r} as {guarded!r}; no cell starts with =")


def clause6() -> None:
    reader = token_for("reader")
    agent = os.environ["TL_DEMO_AGENT_TOKEN"]
    check(call("GET", f"{BASE}/{SCHEDULE}/2", reader)[0] == 200, "the reader cannot read C2")
    twins = {
        "other project": f"/projects/{OTHER}/certified-schedules/{SCHEDULE}/2",
        "unknown schedule": f"{BASE}/NOPE/2",
        "unknown number": f"{BASE}/{SCHEDULE}/99",
    }
    for leaf in ("", "/activities", "/relationships"):
        answers = {name: call("GET", path + leaf, reader) for name, path in twins.items()}
        for name, (status, _, _) in answers.items():
            check(status == 404, f"{name}{leaf or ''} answered {status}, not 404")
        bodies = {name: body for name, (_, body, _) in answers.items()}
        check(len(set(bodies.values())) == 1, f"the 404s differ for {leaf or 'the header'}")
        check(
            NOT_FOUND.encode() in next(iter(bodies.values())), "the 404 text is not the fixed one"
        )
    ok("other project, unknown schedule and unknown number: one 404 text, byte-identical")
    # the four routes, each with an existing schedule and with an unknown one: the agent holds the
    # word (its explicit user grant on P123), so it reads what the reader reads, and a schedule
    # that does not exist answers it with the reader's one 404
    pairs = (
        (f"{BASE}?schedule={SCHEDULE}", f"{BASE}?schedule=NOPE"),
        (f"{BASE}/{SCHEDULE}/2", f"{BASE}/NOPE/2"),
        (f"{BASE}/{SCHEDULE}/2/activities", f"{BASE}/NOPE/2/activities"),
        (f"{BASE}/{SCHEDULE}/2/relationships", f"{BASE}/NOPE/2/relationships"),
    )
    for present, missing in pairs:
        agent_ok, person_ok = call("GET", present, agent), call("GET", present, reader)
        check(
            agent_ok[0] == 200 and person_ok[0] == 200, f"{present}: {agent_ok[0]}/{person_ok[0]}"
        )
        check(agent_ok[1] == person_ok[1], f"the agent reads other rows than the reader: {present}")
        agent_miss, person_miss = call("GET", missing, agent), call("GET", missing, reader)
        check(agent_miss[0] == 404 and person_miss[0] == 404, f"{missing}: not a 404")
        check(
            agent_miss[1] == person_miss[1], f"the agent's 404 differs from the reader's: {missing}"
        )
    ok("the agent, holding the word, reads the same bytes as the reader on all four routes")
    ok("an unknown schedule answers the agent with the reader's one 404")


def clause7(ls_path: str, show_path: str, act_path: str, rel_path: str) -> None:
    token = token_for("reader")
    listed = Path(ls_path).read_text(encoding="utf-8").splitlines()
    cli_keys = {line.split()[0] for line in listed if line.startswith(f"{SCHEDULE}#C")}
    check(
        cli_keys == keys(get_json(f"{BASE}?status=current", token)), "tl ls differs from the route"
    )
    header = header_of(3, token)
    shown = dict(
        line.split(": ", 1) for line in Path(show_path).read_text(encoding="utf-8").splitlines()
    )
    for name, value in header.items():
        expected = "-" if value in (None, "") else " ".join(str(value).split())
        check(
            shown.get(name) == expected, f"tl show {name} is {shown.get(name)!r}, not {expected!r}"
        )
    for kind, path, file in (
        ("activities", f"{BASE}/{SCHEDULE}/3/activities", act_path),
        ("relationships", f"{BASE}/{SCHEDULE}/3/relationships", rel_path),
    ):
        cli_rows = list(
            csv.DictReader(io.StringIO(Path(file).read_text(encoding="utf-8"), newline=""))
        )
        check(cli_rows == walk_csv(path, token, PAGE), f"tl {kind} CSV differs from the route")
    ok("tl certified ls, show, activities and relationships give the routes' rows")


def clause8() -> None:
    """The four tools run through the real per-call authorizer (``token_authorizer``) as the agent.

    The agent holds ``schedule.view`` on P123 through its explicit grant, so it reads what the
    routes give the reader. On another project it holds the word only by derivation from its
    account role; the shipped table derives it for every account, so this process empties that
    derived word for the agent (as the walk tests do) and the tool refuses it there."""
    workdir = Path(os.environ["P2_SCH2_WORKDIR"])
    factory = make_uow_factory(target())
    server: Any = build_server(
        factory,
        actor=AGENT,
        authorize_hook=token_authorizer(factory, os.environ["TL_DEMO_AGENT_TOKEN"]),
        lake_dir=workdir / "lake",
    )
    names = {tool.name for tool in asyncio.run(server.list_tools())}
    four = {
        "list_certified_schedules",
        "get_certified_schedule",
        "list_certified_activities",
        "list_certified_relationships",
    }
    check(four <= names, f"the four certified tools are not registered: {sorted(four - names)}")
    check(CERTIFIED_MCP_ACTIONS <= MCP_ACTIONS, "a certified tool is closed to agents")
    reader = token_for("reader")
    routes = {
        "list_certified_schedules": f"{BASE}",
        "get_certified_schedule": f"{BASE}/{SCHEDULE}/2",
        "list_certified_activities": f"{BASE}/{SCHEDULE}/2/activities",
        "list_certified_relationships": f"{BASE}/{SCHEDULE}/2/relationships",
    }

    def calls(project: str) -> tuple[tuple[str, dict[str, Any]], ...]:
        return (
            ("list_certified_schedules", {"project": project}),
            ("get_certified_schedule", {"project": project, "schedule": SCHEDULE, "number": 2}),
            ("list_certified_activities", {"project": project, "schedule": SCHEDULE, "number": 2}),
            (
                "list_certified_relationships",
                {"project": project, "schedule": SCHEDULE, "number": 2},
            ),
        )

    for tool, arguments in calls(PROJECT):
        result = asyncio.run(server.call_tool(tool, arguments))
        check(not result.is_error, f"{tool} was refused to the agent that holds the word")
        got = json.loads(json.dumps(result.structured_content))
        check(got == get_json(routes[tool], reader), f"{tool}: not the rows the route gives")
    ok("the four certified MCP tools give the agent, which holds the word, the routes' rows")
    real = module_roles._derived  # pyright: ignore[reportPrivateUsage]

    def derived(table: Any, holder: Any, module: str) -> frozenset[str]:
        return frozenset() if holder.actor == AGENT else real(table, holder, module)

    module_roles._derived = derived  # pyright: ignore[reportPrivateUsage]
    try:
        texts: set[str] = set()
        for tool, arguments in calls(OTHER):
            try:
                asyncio.run(server.call_tool(tool, arguments))
            except Exception as refused:
                text = str(refused).removeprefix(f"Error executing tool {tool}: ")
                check("schedule.view needs the read access word" in text, f"{tool}: {text}")
                texts.add(text)
                continue
            miss(f"{tool} read for an agent without the word on {OTHER}")
        check(len(texts) == 1, "the refusal text differs between tools")
        for tool, arguments in calls(PROJECT):  # the grant on P123 still reads
            check(not asyncio.run(server.call_tool(tool, arguments)).is_error, f"{tool}: grant")
    finally:
        module_roles._derived = real  # pyright: ignore[reportPrivateUsage]
    ok("without the word on a project the four tools refuse the agent with one text; no row read")
    check(keys(get_json(f"{BASE}?status=current", reader)) == {"MAIN#C1", "MAIN#C3"}, "reader list")
    ok("the reporting reader reads the same rows through the routes")


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    args = sys.argv[2:]
    if mode == "prepare":
        prepare(args[0])
    elif mode == "certify":
        certify(int(args[0]), args[1], args[2])
    elif mode == "clause1":
        clause1()
    elif mode == "c2-record":
        c2_record(args[0])
    elif mode == "c2-check":
        c2_check(args[0])
    elif mode == "clause2":
        clause2()
    elif mode == "clause3":
        clause3()
    elif mode == "clause4":
        clause4()
    elif mode == "clause5":
        clause5()
    elif mode == "clause6":
        clause6()
    elif mode == "clause7":
        clause7(*args)
    elif mode == "clause8":
        clause8()
    else:
        miss(f"unknown mode {mode!r}")


if __name__ == "__main__":
    main()
