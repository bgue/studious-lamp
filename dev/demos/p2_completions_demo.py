"""Driver for dev/demos/P2-COMPLETIONS.sh: clauses 1 to 4 of the completions demo (T2).

``p2_completions_demo.py <mode>``; the modes run in the order of the clauses and hand ids to each
other in the state file of the work directory (``World.put`` and ``World.get``). Each mode prints
``ok <what>`` lines and a final ``RESULT <line>``; a miss prints ``FAIL`` and exits 1.

The people: ``mokafor`` (admin), ``lhartmann`` (route superuser: drafts the package, generates the
ITRs, refuses and confirms steps), ``hsato`` and ``cbrooks`` (route superusers; the second
controller and the user), ``pnair`` (route and completions superuser; signs in only).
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
from p2_qual_demo import SCOPE, World, refusal  # noqa: E402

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
MSG_DOER = "the person who did a step may not confirm it"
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


def fact_ids(world: World, record: str, step: str) -> list[str]:
    facts = [
        str(e["event_id"])
        for e in events_of(world, record)
        if e["event_type"] == "Step.Recorded" and e["payload"]["step_key"] == step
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


def submit_pump_sheet(world: World, who: str, code: str, traveler: str) -> str:
    """``who`` submits the published sheet of that code about the traveler, every answer ``yes``."""
    answers = [{"q": q, "value": "yes", "note": None} for q in PUMP_FIELDS[code]]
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


MODES = {"publish": publish, "systems": systems, "generate": generate, "itr": itr}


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
