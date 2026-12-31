"""Driver for dev/demos/P2-COMPLETIONS.sh: clauses 1 to 8 of the completions demo (T2, T4).

``p2_completions_demo.py <mode>``; the modes run in the order of the clauses and hand ids to each
other in the state file of the work directory (``World.put`` and ``World.get``). Each mode prints
``ok <what>`` lines and a final ``RESULT <line>``; a miss prints ``FAIL`` and exits 1.

The people: ``mokafor`` (admin), ``lhartmann`` (route superuser: drafts the package, generates the
ITRs, refuses and confirms steps), ``hsato`` and ``cbrooks`` (route superusers; the second
controller and the user; ``hsato`` also the completions word, the signer), ``pnair`` (route and
completions superuser; the walkdown and the doer of ``mc``), and the agent ``triage`` (clause 8).
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_mod3_demo import check, ok  # noqa: E402
from p2_qual_demo import (  # noqa: E402
    MSG_AGENT_WRITE,
    MSG_LINKED,
    MSG_SIGN,
    SCOPE,
    World,
    agent_api,
    agent_call,
    agent_session,
    refusal,
    sign,
)
from p2_qual_demo import record as issue_step  # noqa: E402

PROJECT = "P200"
PACKAGE = "co.acme.completions"
PACKAGE_FILE = (
    Path(__file__).resolve().parents[2]
    / "dev"
    / "seed"
    / "demo_project"
    / "data"
    / f"{PACKAGE}@1.0.0.yaml"
)
ADMIN, FIRST, SECOND, USER = "mokafor", "lhartmann", "hsato", "cbrooks"
ROUTES = [
    "itr-motor",
    "itr-pump",
    "itr-valve-control",
    "itr-valve-manual",
    "itr-valve-safety",
    "subsystem-turnover",
]
FORMS = ["itr-motor-a01", "itr-pump-a01", "itr-pump-a02", "itr-valve-a01", "mc-walkdown"]
# the yes-no fields of the two pump sheets; every answer is ``yes``
PUMP_FIELDS = {
    "itr-pump-a01": ["nameplate_matches", "grouting_complete", "piping_connected"],
    "itr-pump-a02": ["alignment_in_tolerance", "guard_fitted"],
}
ENDED = ("Superseded", "Deleted")
QUALITY = "co.acme.quality-routes"
QUALITY_FILE = (
    Path(__file__).resolve().parents[2]
    / "schema"
    / "fixtures"
    / "packages"
    / f"{QUALITY}@1.2.0.yaml"
)
WORD = "pnair"  # route and completions superuser: the walkdown, the doer of mc
# the step of each ITR route that a sheet of the route records
SHEET_OF = {
    ("itr-pump", "a-install"): "itr-pump-a01",
    ("itr-pump", "a-align"): "itr-pump-a02",
    ("itr-motor", "a-install"): "itr-motor-a01",
    ("itr-valve-manual", "a-install"): "itr-valve-a01",
}
MSG_DOER = "the person who did a step may not confirm it"
MSG_CODE = "this signature is sent with its sign code; look at the step again"
MSG_WAITING = "no tag of this subsystem is waiting for ITRs"
MSG_NO_ROUTE = "no ITR route"


# --- helpers --------------------------------------------------------------------------------------


def record_id(world: World, key: str) -> str:
    return str(
        world.scalar("SELECT id FROM cur_core_record WHERE key = :k AND scope = :s", k=key, s=SCOPE)
    )


def events_of(world: World, record: str) -> list[dict[str, Any]]:
    """The events of a record's history, as the lhartmann API reads them (the step facts)."""
    status, body = world.api(FIRST).get(f"/records/{record}/history")
    check(status == 200, f"the history of {record}: {status}")
    return list(body)


def fact_ids(world: World, record: str, step: str, attempt: int | None = None) -> list[str]:
    """The recorded fact of a step; with ``attempt``, the fact of that attempt only."""
    facts = [
        str(e["event_id"])
        for e in events_of(world, record)
        if e["event_type"] == "Step.Recorded"
        and e["payload"]["step_key"] == step
        and (attempt is None or int(e["payload"]["attempt"]) == attempt)
    ]
    check(len(facts) == 1, f"{step} of {record} has {len(facts)} recorded facts")
    return facts


def traveler_body(world: World, key: str) -> dict[str, Any]:
    status, body = world.api(FIRST).get(f"/projects/{PROJECT}/travelers/{key}")
    check(status == 200, f"the traveler {key} answered {status}")
    return body


def steps_by_key(world: World, key: str) -> dict[str, dict[str, Any]]:
    return {s["step_key"]: s for s in traveler_body(world, key)["steps"]}


def travelers_of(world: World, subject: str) -> list[dict[str, Any]]:
    """The live travelers on a subject: the route and the id of each."""
    return world.rows(
        "SELECT t.id AS id, t.route_id AS route FROM cur_route_traveler t "
        "JOIN cur_core_record r ON r.id = t.id WHERE t.subject_id = :s AND r.voided = :no",
        s=subject,
        no=False,
    )


def links_to(world: World, system: str) -> list[dict[str, Any]]:
    return world.rows(
        "SELECT l.from_id AS tag, l.source AS source FROM cur_links l WHERE l.to_id = :s "
        "AND l.relation = 'belongs_to' AND l.status <> 'retracted'",
        s=system,
    )


def area_tags(world: World) -> list[dict[str, Any]]:
    """The tags of area 200 in number order, without the spares (a number ending in a letter)."""
    rows = world.rows(
        "SELECT t.id AS id, t.number AS number, t.class_code AS cls, r.status AS status "
        "FROM cur_engineering_tag t JOIN cur_core_record r ON r.id = t.id "
        "WHERE t.scope = :s AND t.area = :a AND r.voided = :no ORDER BY t.sequence, t.number",
        s=SCOPE,
        a="200",
        no=False,
    )
    return [
        r for r in rows if r["status"] not in ENDED and not re.search(r"[A-Za-z]$", r["number"])
    ]


def pick(tags: list[dict[str, Any]], cls: str, n: int) -> list[dict[str, Any]]:
    found = [t for t in tags if t["cls"] == cls][:n]
    check(len(found) == n, f"area 200 holds {len(found)} live {cls} tags, not {n}")
    return found


def form_id(world: World, code: str) -> str:
    row = world.one(
        "SELECT t.id AS id FROM cur_forms_template t JOIN cur_core_record r ON r.id = t.id "
        "WHERE t.form_code = :c AND r.status = 'Published'",
        c=code,
    )
    return str(row["id"])


SHEET_FIELDS = {
    **PUMP_FIELDS,
    "itr-motor-a01": ["nameplate_matches", "earthing_connected", "terminations_complete"],
    "itr-valve-a01": ["tag_matches", "flow_direction_correct", "accessible"],
    "mc-walkdown": ["boundary_checked"],
    "deficiency-fix": ["done"],  # a text answer
}


def submit_pump_sheet(
    world: World, who: str, code: str, traveler: str, values: dict[str, str] | None = None
) -> str:
    """``who`` submits the published sheet of that code about the traveler; every answer is
    ``yes`` unless ``values`` names another (the text of ``deficiency-fix``)."""
    given = values or {}
    answers = [{"q": q, "value": given.get(q, "yes"), "note": None} for q in SHEET_FIELDS[code]]
    sent = world.api(who).ok(
        "SubmitForm", template_id=form_id(world, code), subject_id=traveler, answers=answers
    )
    return str(sent["stream_id"])


# --- clause 1 -------------------------------------------------------------------------------------


def publish(world: World) -> str:
    author, admin = world.api(FIRST), world.api(ADMIN)
    content = PACKAGE_FILE.read_text(encoding="utf-8")
    package = str(author.ok("DraftSchemaPackage", scope="company", content=content)["stream_id"])
    author.ok("AnalyseSchemaPackage", scope="company", package_id=package)
    author.ok("SubmitSchemaPackage", scope="company", package_id=package)
    admin.ok("ApproveSchemaPackage", scope="company", package_id=package)
    admin.ok("PublishSchemaPackage", scope="company", package_id=package, auto_adopt=False)
    ok(f"1. {PACKAGE}@1.0.0 drafted by {FIRST}, approved and published by {ADMIN}")
    admin.ok(
        "AdoptSchemaPackage", scope="company", project=PROJECT, package=PACKAGE, version="1.0.0"
    )
    row = world.one(
        "SELECT semver AS v FROM cur_schemareg_adoption WHERE project = :p AND package = :n",
        p=PROJECT,
        n=PACKAGE,
    )
    check(row["v"] == "1.0.0", f"P200 pins {row['v']}")
    forms = sorted(
        str(r["code"])
        for r in world.rows(
            "SELECT t.form_code AS code FROM cur_forms_template t "
            "JOIN cur_core_record r ON r.id = t.id "
            "WHERE r.status = 'Published'"
        )
    )
    check(forms == FORMS, f"the published forms are {forms}")
    doc = yaml.safe_load(
        world.scalar(
            "SELECT content FROM cur_schemareg_schema_package WHERE package = :n", n=PACKAGE
        )
    )
    routes = sorted(route["id"] for route in doc["routes"])
    check(routes == ROUTES, f"the published routes are {routes}")
    return f"{PACKAGE}@1.0.0 adopted by P200 with its {len(ROUTES)} routes and {len(FORMS)} forms"


# --- clause 2 -------------------------------------------------------------------------------------


def systems(world: World) -> str:
    cb = USER
    world.tl_ok(
        cb,
        "completions",
        "create",
        "--project",
        PROJECT,
        "--kind",
        "system",
        "--key",
        "200",
        "--title",
        "Unit 200",
    )
    world.tl_ok(
        cb,
        "completions",
        "create",
        "--project",
        PROJECT,
        "--kind",
        "subsystem",
        "--key",
        "200-01",
        "--title",
        "Subsystem 200-01",
        "--parent-id",
        "200",
    )
    system, sub1 = record_id(world, "200"), record_id(world, "200-01")
    ok(f"2. {cb} creates system 200 and subsystem 200-01 (tl completions create)")
    sub2 = str(
        world.api(cb).ok(
            "CreateSystem",
            kind="subsystem",
            key="200-02",
            title="Subsystem 200-02",
            parent_id=system,
        )["stream_id"]
    )
    ok("2. the subsystem 200-02 by the API under system 200")
    for name, rec in (("200", system), ("200-01", sub1), ("200-02", sub2)):
        live = travelers_of(world, rec)
        turnover = [t for t in live if t["route"] == "subsystem-turnover"]
        if name == "200":
            check(turnover == [], f"system 200 has {len(turnover)} turnover travelers")
        else:
            check(len(turnover) == 1, f"subsystem {name} has {len(turnover)} turnover travelers")
    ok("2. one live subsystem-turnover traveler for 200-01 and for 200-02; none for 200")

    tags = area_tags(world)
    pumps = pick(tags, "Pump", 5)
    motors = pick(tags, "Motor", 4)
    valves = pick(tags, "ManualValve", 4)
    vessel = pick(tags, "Vessel", 1)[0]
    first13 = pumps[:4] + motors + valves + [vessel]
    numbers = [t["number"] for t in first13]
    fifth = pumps[4]
    world.tl_ok(
        cb,
        "completions",
        "assign-members",
        "200-01",
        "--project",
        PROJECT,
        "--tags",
        ",".join(numbers),
    )
    module_links = [x for x in links_to(world, sub1) if x["source"] == "module"]
    check(len(module_links) == 13, f"200-01 holds {len(module_links)} module links, not 13")
    world.api(cb).ok("AssignMembers", system=sub2, tags=fifth["number"])
    check(len(links_to(world, sub2)) == 1, "200-02 does not hold its pump")
    ok(
        f"2. {cb} assigns 13 tags to 200-01 (tl completions assign-members); "
        f"{fifth['number']} joins 200-02"
    )

    events = world.events()
    code, said = world.tl(
        cb,
        "completions",
        "assign-members",
        "200-01",
        "--project",
        PROJECT,
        "--tags",
        fifth["number"],
    )
    check(code != 0, f"the pump of 200-02 joined 200-01: exit {code}")
    check(
        f"{fifth['number']} is already in subsystem 200-02" in said,
        f"the refusal said {said[-300:]}",
    )
    check(world.events() == events, "the refused assignment wrote events")
    check(
        len([x for x in links_to(world, sub1) if x["source"] == "module"]) == 13,
        "200-01 changed after the refusal",
    )
    ok(f"2. {fifth['number']} is refused for 200-01: already in subsystem 200-02; no event written")

    world.put(
        system=system,
        subsystem_1=sub1,
        subsystem_2=sub2,
        tags_1=",".join(numbers),
        vessel=vessel["number"],
        pump_2=fifth["number"],
    )
    return (
        "system 200 holds 200-01 (13 tags) and 200-02 (1 pump); "
        "the pump of 200-02 is refused for 200-01"
    )


# --- clause 3 -------------------------------------------------------------------------------------


def generate(world: World) -> str:
    lh = FIRST
    numbers = world.get("tags_1").split(",")
    vessel = world.get("vessel")
    tags = [t for t in area_tags(world) if t["number"] in numbers]
    check(len(tags) == 13, f"{len(tags)} of the 13 tags are readable")
    out = world.tl_ok(lh, "completions", "generate-itrs", "200-01", "--project", PROJECT)
    check("200-01" in out, f"the generate output names no subsystem: {out[-300:]}")
    ok(f"3. {lh} generates the ITRs of 200-01 (tl completions generate-itrs)")

    by_route: Counter[str] = Counter()
    travelers: dict[str, dict[str, Any]] = {}
    for tag in tags:
        for trav in travelers_of(world, tag["id"]):
            check(
                str(trav["route"]).startswith("itr-"),
                f"{tag['number']} has traveler {trav['route']}",
            )
            by_route[str(trav["route"])] += 1
            travelers[tag["number"]] = trav
    check(
        dict(by_route) == {"itr-pump": 4, "itr-motor": 4, "itr-valve-manual": 4},
        f"the ITR travelers by route are {dict(by_route)}",
    )
    the_vessel = [t for t in tags if t["cls"] == "Vessel"]
    check(
        len(the_vessel) == 1 and travelers_of(world, the_vessel[0]["id"]) == [],
        f"{vessel} has an ITR traveler",
    )
    ok(f"3. {vessel} ({MSG_NO_ROUTE}): no traveler in the ledger")
    included = 0
    for trav in travelers.values():
        raw = world.scalar("SELECT steps_json FROM cur_route_traveler WHERE id = :i", i=trav["id"])
        steps = json.loads(raw) if isinstance(raw, str) else raw
        included += sum(1 for s in steps if s.get("included"))
    check(included == 16, f"the ITR travelers hold {included} included steps, not 16")
    ok("3. 12 ITR travelers: itr-pump 4, itr-motor 4, itr-valve-manual 4; 16 included steps")

    events = world.events()
    code, said = world.tl(lh, "completions", "generate-itrs", "200-01", "--project", PROJECT)
    check(code != 0 and MSG_WAITING in said, f"the second run: exit {code}, {said[-300:]}")
    check(world.events() == events, "the second run wrote events")
    ok(f"3. a second run is refused: {MSG_WAITING}; no event written")

    first = travelers[[t for t in tags if t["cls"] == "Pump"][0]["number"]]
    world.put(first_pump_traveler=str(first["id"]), first_pump_key=world.key(str(first["id"])))
    return (
        f"200-01 holds 12 ITR travelers (16 included steps); {vessel} has no ITR route; "
        "a second run is refused"
    )


# --- clause 4 -------------------------------------------------------------------------------------


def itr(world: World) -> str:
    hs, cb, lh = SECOND, USER, FIRST
    trav = world.get("first_pump_traveler")
    key = world.get("first_pump_key")

    sheet_a01 = submit_pump_sheet(world, hs, "itr-pump-a01", trav)
    world.api(hs).ok(
        "RecordStep", traveler_id=trav, step_key="a-install", evidence={"submission_id": sheet_a01}
    )
    sheet_a02 = submit_pump_sheet(world, cb, "itr-pump-a02", trav)
    world.api(hs).ok(
        "RecordStep", traveler_id=trav, step_key="a-align", evidence={"submission_id": sheet_a02}
    )
    ok(
        f"4. {hs} submits itr-pump-a01 and records a-install; "
        f"{cb} submits itr-pump-a02, {hs} records a-align"
    )

    install_fact = fact_ids(world, trav, "a-install")
    align_fact = fact_ids(world, trav, "a-align")
    refusal(
        world,
        hs,
        "ConfirmStep",
        MSG_DOER,
        traveler_id=trav,
        step_key="a-install",
        attempt=1,
        seen_fact_event_ids=install_fact,
    )
    ok(f"4. {hs} may not confirm a-install: {MSG_DOER}")
    refusal(
        world,
        cb,
        "ConfirmStep",
        MSG_DOER,
        traveler_id=trav,
        step_key="a-align",
        attempt=1,
        seen_fact_event_ids=align_fact,
    )
    ok(f"4. {cb}, the author of the a-align sheet, may not confirm a-align: {MSG_DOER}")

    world.api(lh).ok(
        "RefuseStep",
        traveler_id=trav,
        step_key="a-install",
        attempt=1,
        reason="The installation check sheet is not signed: check it again",
    )
    world.api(lh).ok(
        "ConfirmStep",
        traveler_id=trav,
        step_key="a-align",
        attempt=1,
        seen_fact_event_ids=align_fact,
    )
    ok(f"4. {lh} refuses a-install with a reason and confirms a-align")

    steps = steps_by_key(world, key)
    check(steps["a-align"]["state"] == "confirmed", f"a-align is {steps['a-align']['state']}")
    check(
        steps["a-install"]["state"] == "ready" and int(steps["a-install"]["attempt"]) == 2,
        f"a-install is {steps['a-install']['state']} at attempt {steps['a-install']['attempt']}",
    )
    return "first pump of 200-01: a-align confirmed; a-install refused once, ready at attempt 2"


# --- clauses 5 to 8 -------------------------------------------------------------------------------


def refused(world: World, who: str, status: int, want: str, command: str, **fields: Any) -> None:
    """``command`` answers ``status`` with exactly ``want``, and nothing is written."""
    events = world.events()
    found, got = world.api(who).command(command, **fields)
    said = got.get("message") if isinstance(got, dict) else got
    check((found, said) == (status, want), f"{who} {command}: {found} {said}")
    check(world.events() == events, f"the refused {command} wrote events")


def adopt_quality_routes(world: World) -> None:
    """The quality routes (deficiency and the rest) drafted, approved, published and adopted."""
    author, admin = world.api(FIRST), world.api(ADMIN)
    content = QUALITY_FILE.read_text(encoding="utf-8")
    package = str(author.ok("DraftSchemaPackage", scope="company", content=content)["stream_id"])
    author.ok("AnalyseSchemaPackage", scope="company", package_id=package)
    author.ok("SubmitSchemaPackage", scope="company", package_id=package)
    admin.ok("ApproveSchemaPackage", scope="company", package_id=package)
    admin.ok("PublishSchemaPackage", scope="company", package_id=package, auto_adopt=False)
    admin.ok(
        "AdoptSchemaPackage", scope="company", project=PROJECT, package=QUALITY, version="1.2.0"
    )
    row = world.one(
        "SELECT semver AS v FROM cur_schemareg_adoption WHERE project = :p AND package = :n",
        p=PROJECT,
        n=QUALITY,
    )
    check(row["v"] == "1.2.0", f"P200 pins {QUALITY} {row['v']}")
    ok(f"5. {QUALITY}@1.2.0 drafted by {FIRST}, published by {ADMIN}, adopted by {PROJECT}")


def turnover_of(world: World, subsystem: str) -> str:
    """The one live turnover traveler of a subsystem."""
    live = [t for t in travelers_of(world, subsystem) if t["route"] == "subsystem-turnover"]
    check(len(live) == 1, f"the subsystem holds {len(live)} turnover travelers")
    return str(live[0]["id"])


def itr_travelers(world: World, tags: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The live ITR travelers of the tags: the id and the route of each."""
    found: list[dict[str, Any]] = []
    for tag in tags:
        found.extend(
            t for t in travelers_of(world, tag["id"]) if str(t["route"]).startswith("itr-")
        )
    return found


def next_ready(
    world: World, travelers: list[dict[str, Any]], skip: tuple[str, str]
) -> tuple[str, str, str] | None:
    """The first ready step of the travelers, other than ``skip``: (traveler id, route, step)."""
    for trav in travelers:
        tid = str(trav["id"])
        for key, st in steps_by_key(world, world.key(tid)).items():
            if st["state"] == "ready" and (tid, key) != skip:
                return tid, str(trav["route"]), key
    return None


def do_step(
    world: World, tid: str, route: str, key: str, values: dict[str, str] | None = None
) -> None:
    """``hsato`` submits the sheet of the step and records it; ``lhartmann`` confirms it."""
    attempt = int(steps_by_key(world, world.key(tid))[key]["attempt"])
    sheet = submit_pump_sheet(world, SECOND, SHEET_OF[(route, key)], tid, values)
    world.api(SECOND).ok(
        "RecordStep", traveler_id=tid, step_key=key, evidence={"submission_id": sheet}
    )
    world.api(FIRST).ok(
        "ConfirmStep",
        traveler_id=tid,
        step_key=key,
        attempt=attempt,
        seen_fact_event_ids=fact_ids(world, tid, key, attempt),
    )


def page(world: World, subsystem: str) -> dict[str, list[dict[str, Any]]]:
    """The sections of ``tl completions show`` as cbrooks reads them, by section name."""
    said = world.tl_ok(USER, "completions", "show", subsystem, "--project", PROJECT, "--json")
    lines = [x for x in said.splitlines() if x.startswith("{")]
    check(len(lines) == 1, f"the page printed no JSON line: {said[-300:]}")
    sections: dict[str, list[dict[str, Any]]] = {}
    for section in json.loads(lines[0])["sections"]:
        cols = section["columns"]
        sections[section["name"]] = [
            dict(zip(cols, row, strict=True))
            if isinstance(row, list)
            else {c: row[c] for c in cols}
            for row in section["rows"]
        ]
    return sections


def row_of(rows: list[dict[str, Any]], label: str) -> dict[str, Any] | None:
    found = [r for r in rows if r["Check"] == label]
    check(len(found) <= 1, f"the row {label!r} appears {len(found)} times")
    return found[0] if found else None


def expect(
    rows: list[dict[str, Any]],
    label: str,
    state: str,
    count: str | None = None,
    items: tuple[str, ...] = (),
) -> dict[str, Any]:
    """The row ``label`` of the before-mc section: its state, its count, the items it holds."""
    found = row_of(rows, label)
    check(found is not None, f"no row {label!r}: {rows}")
    assert found is not None
    check(found["State"] == state, f"{label}: state {found['State']}, not {state}")
    if count is not None:
        check(found["Count"] == count, f"{label}: count {found['Count']}, not {count}")
    for item in items:
        check(item in str(found["Items"]), f"{label}: items {found['Items']!r} hold no {item}")
    return found


def certificate_facts(world: World, subsystem: str) -> dict[str, str]:
    facts: dict[str, str] = {}
    for r in page(world, subsystem)["certificate"]:
        check(r["Fact"] not in facts, f"the certificate names {r['Fact']} twice")
        facts[str(r["Fact"])] = str(r["Value"])
    return facts


def holds(world: World) -> str:
    hs, lh, cb = SECOND, FIRST, USER
    numbers = world.get("tags_1").split(",")
    tags = [t for t in area_tags(world) if t["number"] in numbers]
    check(len(tags) == 13, f"{len(tags)} of the 13 tags are readable")
    sub1 = record_id(world, "200-01")
    itr = itr_travelers(world, tags)
    check(len(itr) == 12, f"the 13 tags hold {len(itr)} ITR travelers, not 12")
    first = world.get("first_pump_traveler")
    pumps = [t for t in tags if t["cls"] == "Pump"]
    motors = [t for t in tags if t["cls"] == "Motor"]

    # every ITR step not confirmed, except the first pump's a-install (refused below)
    confirmed = 0
    while (nxt := next_ready(world, itr, (first, "a-install"))) is not None:
        tid, route, key = nxt
        do_step(world, tid, route, key)
        confirmed += 1
    check(confirmed == 14, f"{confirmed} ITR steps were confirmed, not 14")
    ok(f"5. {hs} submits and records {confirmed} ITR steps; {lh} confirms each one")

    # the failed ITR: the first pump's a-install, recorded at attempt 2 with grouting not complete
    st = steps_by_key(world, world.key(first))["a-install"]
    check(st["state"] == "ready" and int(st["attempt"]) == 2, f"a-install is {st}")
    sheet = submit_pump_sheet(world, hs, "itr-pump-a01", first, {"grouting_complete": "no"})
    world.api(hs).ok(
        "RecordStep", traveler_id=first, step_key="a-install", evidence={"submission_id": sheet}
    )
    world.api(lh).ok(
        "RefuseStep",
        traveler_id=first,
        step_key="a-install",
        attempt=2,
        reason="Grouting is not complete: the pump is checked again",
    )
    st = steps_by_key(world, world.key(first))["a-install"]
    check(st["state"] == "ready" and int(st["attempt"]) == 3, f"a-install is {st} after refusal")
    ok(f"5. {hs} records the first pump's a-install with grouting not complete; {lh} refuses it")

    punch = str(
        world.api(cb).ok(
            "RaisePunchItem", subject="Gasket face damaged", category="A", from_record_id=sub1
        )["stream_id"]
    )
    ok(f"5. {cb} raises a category A punch item on 200-01: {world.key(punch)}")
    adopt_quality_routes(world)
    issue = str(
        world.api(cb).ok(
            "RaiseIssue",
            issue_type="deficiency",
            title="Motor terminations not torqued",
            about_id=str(motors[0]["id"]),
            category="A",
        )["stream_id"]
    )
    ok(f"5. {cb} raises a category A deficiency on the first motor: {world.key(issue)}")

    tid = turnover_of(world, sub1)
    sheet = submit_pump_sheet(world, WORD, "mc-walkdown", tid)
    refused(
        world,
        WORD,
        409,
        MSG_LINKED,
        "RecordStep",
        traveler_id=tid,
        step_key="mc",
        evidence={"submission_id": sheet},
    )
    ok(f"5. {WORD} submits mc-walkdown (yes); RecordStep of mc: {MSG_LINKED}; no event written")

    rows = page(world, "200-01")["before-mc"]
    expect(rows, "Tags in the subsystem", "ok", "13")
    expect(rows, "Tags replaced or deleted", "ok")
    expect(rows, "ITRs complete", "blocked", "11 of 12", (pumps[0]["number"],))
    expect(rows, "Category A items open", "blocked", "2", (world.key(punch), world.key(issue)))
    expect(rows, "Walkdown has no failed answer", "ok")
    every = row_of(rows, "Every tag and item can be checked")
    check(every is None, f"the row shows only when it is blocked: {every}")
    ok("5. the page's before-mc rows: the ITRs complete 11 of 12, two category A items open")
    world.put(turnover=tid, punch=punch, issue=issue)
    return (
        "14 ITR steps confirmed; the first pump's a-install refused, ready at attempt 3; "
        "the walkdown waits"
    )


def sign_off(world: World) -> str:
    hs, lh, cb = SECOND, FIRST, USER
    first = world.get("first_pump_traveler")
    punch, issue, tid = world.get("punch"), world.get("issue"), world.get("turnover")

    do_step(world, first, "itr-pump", "a-install")
    st = steps_by_key(world, world.key(first))["a-install"]
    check(st["state"] == "confirmed" and int(st["attempt"]) == 3, f"a-install is {st}")
    ok(f"6. {hs} submits and records the first pump's a-install (attempt 3); {lh} confirms it")

    world.api(cb).ok("ClearPunchItem", punch_item=punch, note="Gasket face replaced")
    world.api(hs).ok("VerifyPunchItem", punch_item=punch)
    ok(f"6. {cb} clears the punch item; {hs} verifies it")
    submit_pump_sheet(
        world, lh, "deficiency-fix", issue, {"done": "Terminations torqued and tested"}
    )
    issue_step(world, lh, issue, "fix")
    sign(world, hs, issue, "fix")
    issue_step(world, hs, issue, "verify")
    sign(world, lh, issue, "verify")
    ok(f"6. the deficiency is fixed by {lh} and verified by {hs} (fix and verify signed)")

    rows = page(world, "200-01")["before-mc"]
    expect(rows, "ITRs complete", "ok", "12 of 12")
    for r in rows:
        check(r["State"] == "ok", f"{r['Check']} is {r['State']}, not ok")
    ok("6. the page: ITRs complete 12 of 12; every row ok")

    sheet = submit_pump_sheet(world, WORD, "mc-walkdown", tid, {"boundary_checked": "no"})
    world.api(WORD).ok(
        "RecordStep", traveler_id=tid, step_key="mc", evidence={"submission_id": sheet}
    )
    refused(
        world,
        hs,
        409,
        MSG_LINKED,
        "ConfirmStep",
        traveler_id=tid,
        step_key="mc",
        attempt=1,
        seen_fact_event_ids=fact_ids(world, tid, "mc", 1),
    )
    ok(f"6. {WORD} submits mc-walkdown (no) and records mc; {hs} may not confirm it: {MSG_LINKED}")
    expect(page(world, "200-01")["before-mc"], "Walkdown has no failed answer", "blocked")
    world.api(hs).ok(
        "RefuseStep",
        traveler_id=tid,
        step_key="mc",
        attempt=1,
        reason="The boundary check failed: check the walkdown again",
    )
    ok(f"6. {hs} refuses mc with a reason; the walkdown row is blocked")

    sheet = submit_pump_sheet(world, WORD, "mc-walkdown", tid, {"boundary_checked": "yes"})
    world.api(WORD).ok(
        "RecordStep", traveler_id=tid, step_key="mc", evidence={"submission_id": sheet}
    )
    for who, want in ((WORD, MSG_DOER), (lh, MSG_SIGN)):
        refused(
            world,
            who,
            403,
            want,
            "ConfirmStep",
            traveler_id=tid,
            step_key="mc",
            attempt=2,
            seen_fact_event_ids=fact_ids(world, tid, "mc", 2),
        )
    ok(f"6. {WORD} may not confirm mc: {MSG_DOER}; {lh} may not: {MSG_SIGN}")
    seen = fact_ids(world, tid, "mc", 2)
    refused(
        world,
        hs,
        409,
        MSG_CODE,
        "ConfirmStep",
        traveler_id=tid,
        step_key="mc",
        attempt=2,
        seen_fact_event_ids=seen,
    )
    code = steps_by_key(world, world.key(tid))["mc"]["attest"]["hash"]
    ok(f"6. {hs} may not confirm mc without the sign code of the traveler: {MSG_CODE}")
    world.api(hs).ok(
        "ConfirmStep",
        traveler_id=tid,
        step_key="mc",
        attempt=2,
        seen_fact_event_ids=seen,
        attest_hash=code,
    )
    status = world.scalar("SELECT status FROM cur_core_record WHERE id = :i", i=tid)
    check(status == "Complete", f"the turnover traveler is {status}, not Complete")
    ok(f"6. {hs} confirms mc: the turnover traveler of 200-01 is Complete")
    return (
        "the first pump signed; punch and deficiency closed; the walkdown refused, then mc "
        "confirmed; turnover Complete"
    )


COVERED = ("Tags covered", "ITR steps verified", "ITR steps waived", "Records covered")
#: What the signature of clause 6 covered of 200-01.
SIGNED_COVER = dict(zip(COVERED, ("13", "16", "0", "no change"), strict=True))


def certificate(world: World) -> str:
    sub1 = record_id(world, "200-01")
    numbers = world.get("tags_1").split(",")
    tags = [t for t in area_tags(world) if t["number"] in numbers]
    facts = certificate_facts(world, "200-01")
    check(facts["Recorded by"] == "Priya Nair", f"Recorded by {facts['Recorded by']}")
    check(facts["Signed by"] == "Hana Sato", f"Signed by {facts['Signed by']}")
    check(facts.get("Signed on", "") != "", "Signed on is empty")
    check(facts["Changed since signing"] == "no change", facts["Changed since signing"])
    check(facts["Open now"] == "0", f"Open now {facts['Open now']}")
    ok("7. certificate: recorded by Priya Nair, signed by Hana Sato, no change, open now 0")
    covered = {name: facts.get(name) for name in COVERED}
    check(covered == SIGNED_COVER, f"covered {covered}")
    said = ", ".join(f"{name} {value}" for name, value in covered.items())
    ok(f"7. certificate: {said}")

    pump = [t for t in tags if t["cls"] == "Pump"][0]
    world.api(USER).ok(
        "RaisePunchItem", subject="Pump seal weeping", category="A", from_record_id=str(pump["id"])
    )
    facts = certificate_facts(world, "200-01")
    check(facts["Open now"] == "1", f"Open now {facts['Open now']} after a punch item")
    check(facts["Signed by"] == "Hana Sato", f"Signed by {facts['Signed by']} after a change")
    check(facts["Records covered"] == "no change", facts["Records covered"])
    ok(f"7. {USER} raises a category A punch item on a pump: open now 1; signed by unchanged")

    vessel = [t for t in tags if t["cls"] == "Vessel"][0]
    world.api(USER).ok(
        "RemoveMembers",
        system=sub1,
        tags=vessel["number"],
        reason="The vessel moves to another subsystem",
    )
    facts = certificate_facts(world, "200-01")
    check(
        facts["Changed since signing"] == f"removed: {vessel['number']}",
        f"Changed since signing is {facts['Changed since signing']}",
    )
    check(facts["Records covered"] == "changed since signing", facts["Records covered"])
    check(facts["Tags covered"] == SIGNED_COVER["Tags covered"], facts["Tags covered"])
    ok(f"7. {USER} removes {vessel['number']} with a reason: {facts['Changed since signing']}")
    return (
        "the certificate shows the signers; a later punch item and a removal are shown as changes"
    )


def record_exists(world: World, key: str) -> bool:
    return bool(
        world.scalar(
            "SELECT COUNT(*) FROM cur_core_record WHERE key = :k AND scope = :s", k=key, s=SCOPE
        )
    )


def accept(world: World, proposal: str) -> None:
    status, done = world.api(USER).raw(
        "POST", f"/proposals/{proposal}/accept", b"{}", "application/json"
    )
    check(status == 200 and done["status"] == "accepted", f"accept: {status} {done}")


def agent(world: World) -> str:
    names = agent_session([])[0]
    found = sorted(t for t in names if "system" in t or "member" in t)
    check(found == ["propose_members", "propose_system"], f"the agent's tools are {found}")
    words = [t for t in names if {"sign", "confirm", "verify", "waive"} & set(t.split("_"))]
    check(words == [], f"the agent has step tools {words}")
    ok("8. the agent's system and member tools: propose_members, propose_system; no step word")

    check(not record_exists(world, "200-03"), "200-03 exists before the proposal")
    failed, got, said = agent_call(
        "propose_system",
        {
            "project": PROJECT,
            "kind": "subsystem",
            "key": "200-03",
            "title": "Subsystem 200-03",
            "parent_key": "200",
        },
    )
    check(not failed, f"propose_system: {said}")
    check(got["proposal"]["status"] == "pending", f"the proposal is {got['proposal']['status']}")
    check(not record_exists(world, "200-03"), "200-03 exists before it is accepted")
    accept(world, str(got["proposal"]["proposal_id"]))
    sub3 = record_id(world, "200-03")
    turnover_of(world, sub3)
    ok(f"8. propose_system 200-03 is pending; {USER} accepts it: subsystem and turnover exist")

    pump_2 = world.get("pump_2")
    events = world.events()
    failed, _, said = agent_call(
        "propose_members", {"project": PROJECT, "system_key": "200-01", "tags": [pump_2]}
    )
    check(failed and "already in subsystem 200-02" in said, f"propose_members {pump_2}: {said}")
    check(world.events() == events, "the refused proposal wrote events")
    ok(f"8. propose_members of {pump_2} for 200-01 is refused: already in subsystem 200-02")

    free = [t for t in area_tags(world) if not membership(world, str(t["id"]))][:2]
    check(len(free) == 2, f"area 200 holds {len(free)} tags without a link")
    failed, got, said = agent_call(
        "propose_members",
        {
            "project": PROJECT,
            "system_key": "200-03",
            "tags": [t["number"] for t in free],
        },
    )
    check(not failed, f"propose_members: {said}")
    check(got["proposal"]["status"] == "pending", f"the proposal is {got['proposal']['status']}")
    check(links_to(world, sub3) == [], "a member link exists before the proposal is accepted")
    accept(world, str(got["proposal"]["proposal_id"]))
    check(len(links_to(world, sub3)) == 2, f"200-03 holds {len(links_to(world, sub3))} links")
    ok("8. propose_members of two unlinked tags for 200-03 is pending; accepted: 2 links")

    listed = agent_call("list_register", {"project": PROJECT, "register": "systems"})[1]
    keys = {str(r.get("key")) for r in listed["rows"]}
    check({"200", "200-01", "200-02", "200-03"} <= keys, f"list_register shows {sorted(keys)}")
    read = agent_call(
        "get_register_record",
        {"project": PROJECT, "register": "systems", "key": "200-01"},
    )[1]
    check(read["row"]["key"] == "200-01", f"get_register_record read {read['row']}")
    ok("8. list_register shows 200, 200-01, 200-02, 200-03; get_register_record reads 200-01")

    events = world.events()
    fid = world.get("first_pump_traveler")
    status, got = agent_api(world).command(
        "ConfirmStep",
        traveler_id=fid,
        step_key="a-install",
        attempt=3,
        seen_fact_event_ids=fact_ids(world, fid, "a-install", 3),
    )
    check(
        status == 403
        and got.get("error") == "agent_must_propose"
        and got.get("message") == MSG_AGENT_WRITE,
        f"the agent's ConfirmStep: {status} {got}",
    )
    check(world.events() == events, "the agent's ConfirmStep wrote events")
    ok("8. the agent's ConfirmStep answers 403 agent_must_propose, its text; no event")
    return (
        "the agent proposed a subsystem and two members, a person accepted; it cannot confirm "
        "a step"
    )


def membership(world: World, tag: str) -> int:
    return int(
        world.scalar(
            "SELECT COUNT(*) FROM cur_links WHERE from_id = :t AND relation = 'belongs_to' "
            "AND status <> 'retracted'",
            t=tag,
        )
    )


MODES = {
    "publish": publish,
    "systems": systems,
    "generate": generate,
    "itr": itr,
    "holds": holds,
    "sign": sign_off,
    "certificate": certificate,
    "agent": agent,
}


def main(argv: list[str]) -> int:
    if len(argv) != 1 or argv[0] not in MODES:
        print(f"usage: p2_completions_demo.py {'|'.join(MODES)}", file=sys.stderr)
        return 2
    world = World()
    try:
        print(f"RESULT {MODES[argv[0]](world)}", flush=True)
    finally:
        world.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
