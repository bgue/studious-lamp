"""Driver for dev/demos/P2-READY.sh: the six clauses of "fixed before any site uses the system".

``p2_ready_demo.py <mode>``, modes in the order of the clauses: ``lapsed`` (1), ``feed`` (2),
``donedate`` (3), ``text`` (4), ``checkpage`` (5), ``impact`` (6). Each prints ``ok <what>`` lines
and a final ``RESULT <line>``; a miss prints ``FAIL`` and exits 1. Clause 3 makes the traveler that
clause 5 finishes and clauses 4 and 6 read; ``text`` uses the hidden document of clause 2.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import p2_rt1_demo  # noqa: E402
import p2_rt1_demo_b  # noqa: E402
from p2_mod3_demo import Web, ok, png_bytes  # noqa: E402
from p2_ready_world import PROJECT, SCOPE, World, agent_calls  # noqa: E402
from p2_rt1_world import assignment_key, check, miss, steps_of  # noqa: E402
from tl_adapters.db import as_target, open_uow  # noqa: E402
from tl_core import sitetime  # noqa: E402
from tl_core.confidentiality import use_viewer, viewer_for_actor  # noqa: E402
from tl_core.schema_provider import DirectorySchemaProvider, use_provider  # noqa: E402
from tl_core.util import new_ulid, utcnow  # noqa: E402
from tl_mod_correspondence.testing import at  # noqa: E402
from tl_mod_permits.commands import ApprovePermit, IssuePermit, RequestPermit  # noqa: E402
from tl_mod_permits.handlers.permit import (  # noqa: E402
    handle_approve_permit,
    handle_issue_permit,
    handle_request_permit,
)
from tl_mod_permits.kinds import adopted_kinds  # noqa: E402
from tl_mod_schemareg.source import LedgerRegistrySource  # noqa: E402
from tl_schema.registry import default_schema_dir  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
ROUTES = REPO / "schema" / "fixtures" / "packages" / "co.acme.routes@1.0.0.yaml"
TEXT_REFUSAL = "use the record's key, not its address or id"
NUL_MESSAGE = "the request must not hold a null character"
NO_ROUTE_MESSAGE = "no route is in force for that kind of issue"
#: Nothing listens there and no worker runs: the action is only asked for.
ACTION = {
    "name": "ready_notify",
    "label": "Notify",
    "description": "Ask an outside system to look at a document",
    "executor": "webhook",
    "executor_config": {"kind": "webhook", "url": "http://127.0.0.1:9/hook", "timeout_s": 5},
    "side_effect_class": "external",
    "parameters": [],
}


def site_now(world: World) -> datetime:
    with world.backend(True) as uow:
        zone = sitetime.zone_of(uow.conn(), SCOPE)
    return utcnow().astimezone(zone)


# --- clause 1: a permit past its time -------------------------------------------------------------


def issue_permit(world: World, days_ago: int, title: str) -> tuple[str, str]:
    """A work-at-height permit asked, approved and issued ``days_ago`` days ago by the real
    handlers under a patched clock: it is valid to the end of that day's shift, so a permit of
    three days ago has ended. Id and key."""
    day = utcnow().date() - timedelta(days=days_ago)
    target = as_target(os.environ["TL_DB"])
    provider = DirectorySchemaProvider(default_schema_dir())
    provider.attach_registry(
        LedgerRegistrySource(lambda readonly=False: open_uow(target, readonly=readonly), ttl=0)
    )

    def run(handler: Callable[[Any, Any], Any], model: Any, who: str, **fields: Any) -> Any:
        actor = f"user:{who}"
        with open_uow(target, readonly=True) as uow:
            viewer = viewer_for_actor(uow.conn(), actor)
        with use_viewer(viewer), open_uow(target) as uow:
            return handler(uow, model(actor=actor, source="demo", scope=SCOPE, **fields))

    def body() -> tuple[str, str]:
        rule = next(k for k in adopted_kinds(SCOPE) if k.code == "work_at_height")
        made = run(
            handle_request_permit,
            RequestPermit,
            "cbrooks",
            permit_kind=rule.code,
            area="Area 200",
            location_text="Pipe rack, bay 3",
            work_description=title,
            holder="C Brooks",
            needed_from=(day if days_ago else day - timedelta(days=1)).isoformat(),
            needed_until=(day + timedelta(days=1)).isoformat(),
        )
        permit = str(made.stream_id)
        run(handle_approve_permit, ApprovePermit, "ipetrov", permit=permit)
        ticks = [p.id for p in rule.precautions]
        run(handle_issue_permit, IssuePermit, "ipetrov", permit=permit, precautions=ticks)
        return permit, str(made.key)

    with use_provider(provider):
        if days_ago:
            with at(day):
                return body()
        return body()


def lapsed(world: World) -> str:
    old_id, old_key = issue_permit(world, 3, "Demo permit whose time ran out")
    now_id, now_key = issue_permit(world, 0, "Demo permit valid now")
    for record_id in (old_id, now_id):
        row = world.one("SELECT status AS s FROM cur_core_record WHERE id = :i", i=record_id)
        check(row["s"] == "Active", f"the stored state is {row['s']}, not Active")
    ok(f"two permits stored Active: {old_key} ended days ago, {now_key} runs now")
    api = world.api("lhartmann")
    for record_id, shown in ((old_id, "Lapsed"), (now_id, "Active")):
        status, got = api.get(f"/records/{record_id}")
        check(status == 200 and got["status"] == shown, f"API record: {status} {got}")
    ok("API record: Lapsed; the running one Active")
    status, rows = api.get("/records", scope=SCOPE, q="status:Active", record_type="permits.Permit")
    check(status == 200, f"the search answered {status} {rows}")
    found = {r["key"]: r["status"] for r in rows}
    check(found.get(old_key) == "Lapsed" and found.get(now_key) == "Active", f"search: {found}")
    ok("API search status:Active still finds the ended permit and prints it Lapsed")
    got_mcp = agent_calls(
        [
            ("get_record", {"record": old_id}),
            ("get_record", {"record": now_id}),
            ("search_records", {"scope": SCOPE, "q": "status:Active", "limit": 500}),
        ]
    )
    check(not any(failed for failed, _, _ in got_mcp), f"MCP: {[t for _, _, t in got_mcp]}")
    check(got_mcp[0][1]["status"] == "Lapsed", f"MCP record: {got_mcp[0][1]}")
    check(got_mcp[1][1]["status"] == "Active", f"MCP record, running: {got_mcp[1][1]}")
    listed = {r["key"]: r["status"] for r in got_mcp[2][1]["records"]}
    check(listed.get(old_key) == "Lapsed", f"MCP search: {listed.get(old_key)}")
    ok("MCP record and MCP search: Lapsed")
    for command in (("record", "show"), ("wf", "show")):
        for key, shown, other in ((old_key, "Lapsed", "Active"), (now_key, "Active", "Lapsed")):
            said = world.tl_ok("lhartmann", *command, key, "--project", PROJECT)
            label = "status:" if command[0] == "record" else "state:"
            line = next((x for x in said.splitlines() if x.strip().startswith(label)), "")
            check(shown in line and other not in line, f"tl {' '.join(command)} {key}: {said}")
        ok(f"tl {' '.join(command)}: Lapsed; the running one Active")
    return "a permit past its time reads Lapsed on API, MCP, search, tl record show and tl wf show"


# --- clause 2: a burst with a hidden act ----------------------------------------------------------


def register_document(world: World, number: str) -> str:
    made = world.api("ipetrov").ok(
        "RegisterDocument", number=f"P200-200-PID-{number}", title=f"Demo drawing {number}"
    )
    return str(made["stream_id"])


def action_cards(world: World, who: str) -> list[dict[str, Any]]:
    status, page = world.api(who).get("/feed", scope=SCOPE, item_type="card", limit=200)
    check(status == 200, f"the feed answered {status} for {who}")
    return [c for c in page["items"] if "requested" in c["summary"] and "action" in c["summary"]]


def feed(world: World) -> str:
    first, second, secret = (register_document(world, n) for n in ("9101", "9102", "9103"))
    world.api("ipetrov").ok(
        "SetDocumentConfidentiality",
        stream_id=secret,
        confidentiality="restricted",
        reason="demo clause 2",
    )
    world.put(secret=secret)
    world.tl_ok(
        "mokafor", "config", "set", "webhooks.egress.allowlist", "127.0.0.1", "--company",
        "--reason", "demo clause 2", "--accept-risk",
    )  # fmt: skip
    admin = world.api("mokafor")
    status, got = admin.raw(
        "POST",
        "/admin/integration/actions",
        json.dumps({"scope": SCOPE, **ACTION}).encode(),
        "application/json",
    )
    check(status == 200, f"defining the action answered {status} {got}")

    def invoke(target: str) -> None:
        world.api("ipetrov").ok("InvokeAction", action=ACTION["name"], targets=[target])

    for target in (first, secret, second):
        invoke(target)
    low = action_cards(world, "pnair")
    full = action_cards(world, "ipetrov")
    check(len(low) == 1 and len(full) == 1, f"cards: low {low}, cleared {full}")
    check(low[0]["summary"].endswith("requested an action on 2 records"), low[0]["summary"])
    check(full[0]["summary"].endswith("requested an action on 3 records"), full[0]["summary"])
    check(low[0]["event_count"] == 2 and secret not in json.dumps(low), f"{low[0]}")
    ok("pnair sees one card counting 2; the document controller sees the same card counting 3")
    # a post closes the card; the next burst is on the restricted document alone
    world.api("lhartmann").ok("PostToFeed", body="Demo: a post closes the card")
    invoke(secret)
    invoke(secret)
    low_after, full_after = action_cards(world, "pnair"), action_cards(world, "ipetrov")
    check(len(full_after) == 2, f"the cleared reader sees {full_after}")
    check(low_after == low, f"pnair's cards changed with a hidden-only burst: {low_after}")
    ok("a burst on the restricted document alone: a card for the controller, none for pnair")
    said = world.tl_ok("pnair", "feed", "ls", "--project", PROJECT, "--events", "-n", "200")
    lines = [x for x in said.splitlines() if "requested an action" in x]
    check(len(lines) == 1 and "on 2 records" in lines[0], f"tl feed ls: {lines}")
    check("PID-9103" not in said, "tl feed ls names the restricted document")
    ok("tl feed ls as pnair: the one Action card of 2, no restricted number")
    return (
        "a burst with a hidden act is a card of 2; a hidden-only burst of Action events shows none"
    )


# --- clause 3: "Done on" yesterday ----------------------------------------------------------------


def donedate(world: World) -> str:
    p2_rt1_demo.create(world)
    p2_rt1_demo.offer(world)
    work = world.work()
    akey = assignment_key(world, work.id, "formwork")
    check(akey is not None, "no assignment for formwork")
    assert akey is not None
    web = world.web("pnair")
    yesterday = (site_now(world) - timedelta(days=1)).replace(second=0, microsecond=0)
    seen = p2_rt1_demo.seen_fields(web, work.key, "formwork")
    fields = [("csrf", web.csrf()), ("assignment", akey), *seen]
    fields.append(("done_on", yesterday.strftime("%Y-%m-%dT%H:%M")))
    path = f"/web/p/{PROJECT}/travelers/{work.key}/steps/formwork/record"
    status, _, body = web.post(path, fields)
    check(status == 200 and b"Step recorded" in body, f"the record: {status} {body[:300]!r}")
    status, history = world.api("lhartmann").get(f"/records/{work.id}/history")
    check(status == 200, f"the history answered {status}")
    facts = [e for e in history if e["event_type"] == "Step.Recorded"]
    check(len(facts) == 1, f"{len(facts)} Step.Recorded events")
    done_at = datetime.fromisoformat(str(facts[0]["payload"]["done_at"]))
    stored = done_at.astimezone(yesterday.tzinfo)
    check(stored == yesterday, f"done_at is {stored}, asked {yesterday}")
    ok(f"formwork recorded today with Done on yesterday: done_at is {stored:%Y-%m-%d %H:%M}")
    shown = str(steps_of(world, work.key)["formwork"]["done_at"])
    check(datetime.fromisoformat(shown) == yesterday, f"the traveler read says {shown}")
    ok("the traveler read shows that time for the step")
    return "a plain step recorded with Done on yesterday is dated yesterday"


# --- clause 4: null character and typed ids -------------------------------------------------------


def text(world: World) -> str:
    api = world.api("lhartmann")
    for path in ("travelers", "assignments", "registers/welds"):
        status, got = api.get(f"/projects/%00/{path}")
        want = {"error": "invalid_argument", "message": NUL_MESSAGE}
        check(status == 422 and got == want, f"%00 in {path}: {status} {got}")
    ok("%00 as the project of travelers, assignments and a register: 422, fixed body")
    for path in ("records", "records/count", "feed", "events"):
        status, got = api.get(f"/{path}?scope=project:%00")
        check(status == 422 and got == want, f"%00 in the query of {path}: {status} {got}")
    ok("%00 in the project a query names, records, count, feed and events: the same")
    [(failed, _, said)] = agent_calls([("list_register", {"project": "\x00", "register": "welds"})])
    check(failed and "must not hold a null character" in said, f"MCP: {failed} {said}")
    ok("MCP list_register with a null character: the fixed refusal")
    secret = str(world.saved().get("secret", ""))
    check(secret, "run clause 2 first")
    check(api.get(f"/records/{secret}")[0] == 404, "lhartmann reads the restricted document")
    work = world.work()
    before = world.events()
    answers = []
    for record_id in (secret, new_ulid()):
        status, got = api.command(
            "VoidTraveler", traveler_id=work.id, reason=f"entered by mistake, see {record_id}"
        )
        check(status == 422 and TEXT_REFUSAL in str(got.get("message")), f"void: {status} {got}")
        check(record_id not in json.dumps(got), "the refusal echoes the id")
        answers.append(got)
    check(answers[0] == answers[1], f"hidden and never made answer differently: {answers}")
    ok(f"API void reason with an id, hidden and never made: 422 {answers[0]['message']!r}")
    said_cli = []
    for record_id in (secret, new_ulid()):
        code, said = world.tl(
            "lhartmann", "traveler", "void", work.key, "--project", PROJECT, "--yes",
            "--reason", f"entered by mistake, see {record_id}",
        )  # fmt: skip
        check(code != 0 and record_id not in said, f"tl traveler void: {code} {said}")
        check(TEXT_REFUSAL in said, f"tl traveler void says {said}")
        said_cli.append(said)
    check(said_cli[0] == said_cli[1], f"the CLI answers differ: {said_cli}")
    check(world.events() == before, "a refused void wrote events")
    ok("tl traveler void: the same text for both; nothing written")
    return "%00 in a path or a query is 422; a record id in a void reason is refused, hidden or not"


# --- clause 5: the check page ---------------------------------------------------------------------


def record_pour(world: World, work_id: str, iwp_id: str) -> None:
    """The pour, recorded from the web page with a form sheet about a drawing and a photo. Takes
    the place of the P2-RT1 demo's API record."""
    admin, assignee = world.api("mokafor"), world.api("pnair")
    spec = p2_rt1_demo_b.fixture("forms", "templates", "concrete-pour-record.yaml")
    body = {k: spec[k] for k in ("title", "format_version", "form_code", "fields")}
    made = admin.ok("DraftFormTemplate", scope="company", **body)
    template = str(made["stream_id"])
    admin.ok("PublishFormTemplate", scope="company", template_id=template)
    answers = [
        {"q": "truck_ticket", "value": "TT-4471", "note": None},
        {"q": "slump_mm", "value": 120, "note": None},
        {"q": "air_pct", "value": 5, "note": None},
        {"q": "cylinders_taken", "value": "yes", "note": None},
    ]
    drawing = register_document(world, "9501")
    draft = {"template_id": template, "answers": answers, "subject_id": drawing}
    sheet = str(assignee.ok("SaveFormDraft", **draft)["stream_id"])
    file_id = p2_rt1_demo_b.upload_photo(assignee, iwp_id)
    photo = {"q": "pour_photo", "value": [file_id], "note": None}
    assignee.ok("SubmitForm", draft_id=sheet, subject_id=drawing, answers=[*answers, photo])
    key = str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=work_id))
    web = world.web("pnair")
    path = f"/web/p/{PROJECT}/travelers/{key}"
    status, page = web.get(path)
    parts = page.decode("utf-8", "replace").split(f'action="{path}/steps/pour/record"', 1)
    check(status == 200 and len(parts) == 2, "the page has no record form for the pour")
    block = parts[1].split("</form>", 1)[0]
    sheet_key = str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=sheet))
    offered = dict(
        (label, value) for value, label in re.findall(r'value="([^"]+)">([^<]*)<', block)
    )
    choice = next((v for label, v in offered.items() if sheet_key in label or v == sheet_key), None)
    check(choice is not None, f"the page does not offer the sheet {sheet_key}: {offered}")
    assert choice is not None
    fields = [("csrf", web.csrf()), ("submission", choice), ("quantity", "12")]
    fields.append(("upload_ids", web.upload_photo(png_bytes())))
    fields += re.findall(r'name="(attempt|route_hash|idempotency_key)" value="([^"]+)"', block)
    status, _, answer = web.post(f"{path}/steps/pour/record", fields)
    check(status == 200 and b"Step recorded" in answer, f"the pour: {status} {answer[:300]!r}")
    world.put(sheet=sheet_key, sheet_id=sheet, drawing=drawing)


def links(page: bytes) -> dict[str, str]:
    found = re.findall(r'<a href="([^"]+)"[^>]*>([^<]+)</a>', page.decode("utf-8", "replace"))
    return {label.strip(): href.replace("&amp;", "&") for href, label in found}


def read_page(web: Web, path: str) -> tuple[bytes, dict[str, str]]:
    status, headers, page = web.send("GET", path)
    if status == 303:  # a record key opens the page of its type
        status, page = web.get(headers["location"])
    else:
        status, page = web.get(path)  # keeps the page's CSRF token
    check(status == 200, f"{path} answered {status}")
    return page, links(page)


def checkpage(world: World) -> str:
    work = world.work()
    akey = assignment_key(world, work.id, "formwork")
    assert akey is not None
    pn = world.web("pnair")
    for step in ("embeds", "rebar"):
        p2_rt1_demo.record_step(world, pn, work.key, step, akey, "by the web form")
    p2_rt1_demo_b.record_pour = record_pour
    p2_rt1_demo_b.hold(world)
    sheet = str(world.saved().get("sheet", ""))
    check(sheet, "the pour was not recorded by this run")
    traveler = f"/web/p/{PROJECT}/travelers/{work.key}"
    check_url = f"{traveler}/steps/pour/confirm"
    cleared = world.web("mokafor")
    page, found = read_page(cleared, check_url)
    sheet_label = f"Check sheet {sheet}"
    photos = "Files (1), in the traveler's files"
    check(sheet_label in found and photos in found, f"the check page links {sorted(found)}")
    ok("the check page of the pour links to the check sheet and the photo")
    listed, _ = read_page(cleared, found[sheet_label])
    check(f'data-number="{sheet}"'.encode() in listed, "the sheet link does not open the sheet")
    files, _ = read_page(cleared, found[photos])
    check(re.search(rb"photo-\w+\.png", files), "the photo link does not list the photo")
    ok("both links open what was done")
    _, found = read_page(cleared, traveler)
    check(sheet_label in found, f"the traveler page links {sorted(found)}")
    ok("the traveler page links to the check sheet too")
    # the drawing the sheet is about is restricted afterwards: the sheet goes with it
    world.api("ipetrov").ok(
        "SetDocumentConfidentiality",
        stream_id=str(world.saved()["drawing"]),
        confidentiality="restricted",
        reason="demo clause 5",
    )
    low = world.web("lhartmann")
    sheet_id = str(world.saved()["sheet_id"])
    status, _ = world.api("lhartmann").get(f"/records/{sheet_id}")
    check(status == 404, f"lhartmann reads the restricted sheet: {status}")
    for url in (check_url, traveler):
        page, found = read_page(low, url)
        check(sheet_label not in found and sheet.encode() not in page, f"{url} names the sheet")
    ok("a reader without access to the sheet gets no link and no sheet number on either page")
    return "the check page links to sheet and photos; no sheet link for a reader without access"


# --- clause 6: impact report and failed calibration -----------------------------------------------


def impact(world: World) -> str:
    author, admin = world.api("ipetrov"), world.api("mokafor")
    # a later edition with one changed instruction of the version the travelers are on
    edition = yaml.safe_load(ROUTES.read_text(encoding="utf-8"))
    edition["version"] = "1.1.0"
    edition["routes"][0]["steps"][0]["instruction"] = "Erect and brace the formwork, then check it."
    content = yaml.safe_dump(edition, sort_keys=False)
    drafted = author.ok("DraftSchemaPackage", scope="company", content=content)
    package = str(drafted["stream_id"])
    for command in ("AnalyseSchemaPackage", "SubmitSchemaPackage"):
        author.ok(command, scope="company", package_id=package)
    admin.ok("ApproveSchemaPackage", scope="company", package_id=package)
    admin.ok("PublishSchemaPackage", scope="company", package_id=package, auto_adopt=False)
    status, report = admin.get(
        f"/projects/{PROJECT}/schema/impact", package="co.acme.routes", version="1.1.0"
    )
    check(status == 200, f"the impact report answered {status} {report}")
    open_travelers = world.scalar(
        "SELECT COUNT(*) AS n FROM cur_core_record WHERE type = 'route.Traveler' AND scope = :s "
        "AND COALESCE(status, 'Open') IN ('Open', 'In progress') AND NOT voided",
        s=SCOPE,
    )
    rows = [
        (e["target"], e["change"], e["count"])
        for e in report["entries"]
        if e["target"].startswith("routes.")
    ]
    check(open_travelers > 0, "no open traveler")
    want = [("routes.concrete-pour.v1", "route_changed", open_travelers)]
    check(rows == want, f"{open_travelers} open travelers, route rows {rows}")
    ok(f"the impact report of the changed route counts its {open_travelers} open travelers")

    controller = world.api("lhartmann")
    made = controller.ok(
        "RegisterInstrument",
        title="Demo pressure gauge",
        serial="PG-READY-1",
        instrument_kind="pressure gauge",
        interval_days=365,
    )
    gauge = str(made["stream_id"])
    controller.ok(
        "FailCalibration",
        instrument=gauge,
        failed_on=site_now(world).date().isoformat(),
        reason="reads 2 bar high",
    )
    status, history = controller.get(f"/records/{gauge}/history")
    failed = [e for e in history if e["event_type"] == "Instrument.CalibrationFailed"]
    check(status == 200 and len(failed) == 1, f"the history holds {len(failed)} failures")
    check(failed[0]["payload"]["issue_id"] is None, f"an issue was raised: {failed[0]}")
    raised = world.scalar("SELECT COUNT(*) AS n FROM cur_quality_issue")
    check(raised == 0, f"{raised} issues")
    status, got = controller.command(
        "RaiseIssue", issue_type="calibration", title="Gauge reads high", severity="major",
        about_id=gauge,
    )  # fmt: skip
    check(
        status == 422 and NO_ROUTE_MESSAGE in str(got.get("message")),
        f"a calibration issue by hand: {status} {got}",
    )
    ok(
        f"no quality route in force (raise by hand: {status} {got.get('message')}); the failed "
        "calibration is recorded, with no issue"
    )
    return (
        "the impact report counts the travelers; the failed calibration is recorded with no route"
    )


MODES: dict[str, Callable[[World], str]] = {
    "lapsed": lapsed,
    "feed": feed,
    "donedate": donedate,
    "text": text,
    "checkpage": checkpage,
    "impact": impact,
}


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in MODES:
        miss(f"usage: p2_ready_demo.py {'|'.join(MODES)}")
    world = World()
    try:
        line = MODES[sys.argv[1]](world)
    finally:
        world.close()
    print(f"RESULT {line}")


if __name__ == "__main__":
    main()
