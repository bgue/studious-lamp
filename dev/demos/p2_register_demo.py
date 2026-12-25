"""Driver for dev/demos/P2-REGISTER.sh: demo clauses 1 to 5 (ticket P2-REGISTER-T11).

Modes, in the order the script runs them: ``publish`` (clause 1), ``load`` (2), ``travelers`` (4),
``revise`` (3), ``record`` (5). The revision comes after the travelers, because it must find them.
The shared contract is ``p2_register_world.py``. Each mode prints ``ok <what>`` lines and a final
``RESULT <line>``; a miss prints ``FAIL``. A part of a clause the product cannot do yet is printed
as ``BLOCKED <what>``: the script then prints no PASS for the clause.
"""

from __future__ import annotations

import copy
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_register_world import (  # noqa: E402
    ADMIN,
    PACK_DIR,
    PACKAGE,
    PROJECT,
    REPO,
    SCOPE,
    World,
    cells,
    check,
    issue_code,
    miss,
    ok,
    publish_and_adopt,
)
from p2_rt1_world import TODAY, refused  # noqa: E402

PACK_1 = f"{PACKAGE}@1.0.0"
LEGACY = REPO / "dev" / "seed" / "legacy"
MAPS = REPO / "dev" / "seed" / "templates"
FIXTURES = REPO / "schema" / "fixtures"
FORMS = ("weld-fitup-record", "weld-record", "nde-report-record")
STEPS = ["fitup", "weld", "visual"]  # pwht and nde are left out: rev C has no heat treatment
LINE, OTHER_LINE, FLAGGED, SIZE_ONLY = "PG-7101", "ST-7301", "ST-7301-02-W03", "PG-7101-01-W02"
PLAIN = "PG-7101-01-W01"  # the weld of clause 5
EVIDENCE_TEXT = "the evidence is missing or does not fit the step"
EXISTS_TEXT = "that record already has a traveler for that route"
NONE_DUE_TEXT = "no item here needs a traveler"
OWN_TEXT = "the person who recorded an inspection may not verify it"
INVALID_TEXT = "the file has invalid rows; fix them or skip them"


def pack(version: str) -> str:
    return (PACK_DIR / f"{PACKAGE}@{version}.yaml").read_text(encoding="utf-8")


# --- clause 1 -------------------------------------------------------------------------------------


def _unknown_parent(doc: dict[str, Any]) -> None:
    doc["techreg.item_types"][1]["parents"] = ["piping.system"]


def _unbuilt_key(doc: dict[str, Any]) -> None:
    doc["routes"][0]["steps"][1]["labour"] = {"crew": 2}


def _unknown_pset(doc: dict[str, Any]) -> None:
    doc["techreg.item_types"][0]["required_psets"] = ["pipe_class"]


#: label, the pack version the variant is cut from, its own version, the change, the fixed text
VARIANTS: tuple[tuple[str, str, str, Callable[[dict[str, Any]], None], str], ...] = (
    (
        "an unknown parent type",
        "1.0.0",
        "1.0.1",
        _unknown_parent,
        "item types: a parent is not an item type of this package",
    ),
    (
        "a route key not built (labour)",
        "1.1.0",
        "1.1.1",
        _unbuilt_key,
        "routes: step weld names labour, which is not published yet",
    ),
    (
        "a property set not in the package",
        "1.0.0",
        "1.0.2",
        _unknown_pset,
        "item types: a required property set is not in this package",
    ),
)


def publish(world: World) -> str:
    publish_and_adopt(world, pack("1.0.0"), "1.0.0")
    author = world.api("lhartmann")
    for label, base, version, change, text in VARIANTS:
        doc = yaml.safe_load(pack(base))
        doc["version"] = version
        change(doc)
        content = yaml.safe_dump(copy.deepcopy(doc), sort_keys=False)
        drafted = author.ok("DraftSchemaPackage", scope="company", content=content)
        package = str(drafted["stream_id"])
        author.ok("AnalyseSchemaPackage", scope="company", package_id=package)
        before = world.events()
        status, got = author.command("SubmitSchemaPackage", scope="company", package_id=package)
        shown = json.dumps(got)
        check(status == 422 and text in shown, f"{label}: {status} {shown[:300]}")
        check(world.events() == before, f"{label}: the refused submit wrote events")
        ok(f"{label} is refused (422: {text}), nothing written")
    return f"{PACK_1} published and adopted by P200; 3 bad packs refused with their texts"


# --- clause 2 -------------------------------------------------------------------------------------


def import_args(sample: str, kind: str, pack_ref: str) -> tuple[str, ...]:
    return (
        "techreg", "import", str(LEGACY / f"{sample}.csv"),
        "--map", str(MAPS / f"register-piping-{kind}.yaml"),
        "--pack", pack_ref, "--project", PROJECT,
    )  # fmt: skip


def rows_of(world: World, verb: str, *filters: str) -> list[dict[str, Any]]:
    args = ["techreg", verb, "--project", PROJECT, "--json", "--limit", "500"]
    for value in filters:
        args += ["--filter", value]
    out = world.tl_ok("lhartmann", *args)
    found = json.loads(out[-1])
    check(found["total"] == len(found["rows"]), f"{verb}: {found['total']} rows, not all shown")
    return list(found["rows"])


def load(world: World) -> str:
    sizes = (("p200-line-list", "lines", 6), ("p200-iso-list", "isos", 15))
    sizes += (("p200-weld-list-rev-c", "welds", 60),)
    for sample, kind, size in sizes:
        args = import_args(sample, kind, PACK_1)
        new = f"new={size}  changed=0  unchanged=0  removed=0  invalid=0"
        before = world.events()
        plan = world.tl_ok("lhartmann", *args)
        check(plan[0] == new, f"the {kind} plan says {plan[0]}")
        check(world.events() == before, f"the {kind} plan wrote events")
        done = world.tl_ok("lhartmann", *args, "--apply")
        said = f"created={size}  changed=0  skipped=0  nonconforming=0"
        check(done[-1].endswith(said), f"the {kind} apply says {done[-1]}")
        again = world.tl_ok("lhartmann", *args)
        same = f"new=0  changed=0  unchanged={size}  removed=0  invalid=0"
        check(again[0] == same, f"the second {kind} plan says {again[0]}")
        ok(f"{kind}: {new}; applied; a second plan says unchanged={size}")
    found = rows_of(world, "list", "item_type=piping.weld", "parent_key=PG-7101-01")
    keys = [row["key"] for row in found]
    check(keys == [f"PG-7101-01-W0{n}" for n in range(1, 5)], f"the list holds {keys}")
    ok("the list of the welds of PG-7101-01 holds 4: W01 to W04")
    return "new 6 lines, 15 isos, 60 welds; second plans unchanged; the welds of PG-7101-01 are 4"


# --- clause 4 -------------------------------------------------------------------------------------


def travelers_of(world: World, subject_key: str) -> list[dict[str, Any]]:
    status, body = world.api("lhartmann").get(
        f"/projects/{PROJECT}/travelers", subject_key=subject_key
    )
    check(status == 200, f"the travelers of {subject_key}: {status}")
    return list(body["rows"])


def traveler_count(world: World) -> int:
    status, body = world.api("lhartmann").get(f"/projects/{PROJECT}/travelers", limit=500)
    check(status == 200, f"the traveler list answered {status}")
    return int(body["total"])


def steps_by_key(world: World, key: str) -> dict[str, dict[str, Any]]:
    status, body = world.api("lhartmann").get(f"/projects/{PROJECT}/travelers/{key}")
    check(status == 200, f"the traveler {key} answered {status}")
    return {step["step_key"]: step for step in body["steps"]}


def fixture(*path: str) -> dict[str, Any]:
    return yaml.safe_load(FIXTURES.joinpath(*path).read_text(encoding="utf-8"))


def publish_forms(world: World) -> None:
    admin, lead = world.api(ADMIN), world.api("lhartmann")
    for code in FORMS:
        spec = fixture("forms", "templates", f"{code}.yaml")
        body = {k: spec[k] for k in ("title", "format_version", "form_code", "fields")}
        template = str(admin.ok("DraftFormTemplate", scope="company", **body)["stream_id"])
        admin.ok("PublishFormTemplate", scope="company", template_id=template)
        row = world.one("SELECT status AS s FROM cur_core_record WHERE id = :i", i=template)
        check(row["s"] == "Published", f"the form {code} is {row['s']}")
    ok(f"the forms {', '.join(FORMS)} are published")
    spec = fixture("quality", "checklists", "weld-visual.yaml")
    body = {k: spec[k] for k in ("title", "discipline", "questions")}
    checklist = str(lead.ok("CreateChecklist", **body)["stream_id"])
    lead.ok("PublishChecklist", checklist=checklist)
    ok("the checklist weld-visual is published")


def check_line(world: World, line: str, welds: list[str]) -> None:
    """Each weld has one traveler with the three steps and its visual hold planned and linked."""
    for weld in welds:
        found = travelers_of(world, weld)
        check(len(found) == 1, f"{weld} has {len(found)} travelers")
        steps = steps_by_key(world, found[0]["key"])
        check(list(steps) == STEPS, f"{weld} has the steps {list(steps)}")
        held = steps["visual"]["inspection_key"]
        check(held is not None, f"{weld}: no inspection is linked to the visual hold")
        row = world.one(
            "SELECT COALESCE(s.state, 'Planned') AS s FROM cur_core_record r "
            "LEFT JOIN cur_workflow_state s ON s.record_id = r.id "
            "WHERE r.key = :k AND r.scope = :p",
            k=held,
            p=SCOPE,
        )
        check(row["s"] == "Planned", f"{weld}: the hold inspection {held} is {row['s']}")


def travelers(world: World) -> str:
    publish_forms(world)
    publish_and_adopt(world, pack("1.1.0"), "1.1.0")
    api = world.api("lhartmann")
    made: dict[str, list[str]] = {}
    for line, size in ((LINE, 12), (OTHER_LINE, 8)):
        rows = rows_of(world, "list", "item_type=piping.weld")
        welds = [row["key"] for row in rows if row["key"].startswith(f"{line}-")]
        check(len(welds) == size, f"{line} has {len(welds)} welds, not {size}")
        before = traveler_count(world)
        api.ok("CreateTravelers", under=world.item(line))
        added = traveler_count(world) - before
        check(added == size, f"CreateTravelers under {line} made {added}, not {size}")
        check_line(world, line, welds)
        made[line] = welds
        ok(f"{line}: {size} travelers, each with its visual hold inspection Planned and linked")
    weld = world.item(PLAIN)
    before = world.events()
    status, got = api.command(
        "CreateTraveler",
        subject_id=weld,
        route_package=f"{PACKAGE}@1.1.0",
        route_id="cs-butt-weld",
        route_version=1,
    )
    check(status != 200 and got.get("message") == EXISTS_TEXT, f"a second: {status} {got}")
    status, got = api.command("CreateTravelers", under=weld)
    check(status != 200 and got.get("message") == NONE_DUE_TEXT, f"again: {status} {got}")
    check(world.events() == before, "a refused second traveler wrote events")
    ok(f"a second traveler on {PLAIN} is refused ({EXISTS_TEXT}), nothing written")
    check(traveler_count(world) == 20, f"there are {traveler_count(world)} travelers, not 20")
    return (
        f"{len(made[LINE])} travelers under {LINE} and {len(made[OTHER_LINE])} under {OTHER_LINE}, "
        "each with its visual hold linked; a second traveler on a weld is refused"
    )


# --- clause 3 -------------------------------------------------------------------------------------


def traveler_row(world: World, weld: str) -> dict[str, Any]:
    return world.one(
        "SELECT * FROM cur_route_traveler t JOIN cur_core_record r ON r.id = t.id "
        "WHERE t.subject_id = :i",
        i=world.item(weld),
    )


def shown(world: World, key: str) -> dict[str, Any]:
    out = world.tl_ok("lhartmann", "techreg", "show", key, "--project", PROJECT, "--json")
    return dict(json.loads(out[-1])["row"])


def revise(world: World) -> str:
    args = import_args("p200-weld-list-rev-d", "welds", f"{PACKAGE}@1.1.0")
    plan = world.tl_ok("lhartmann", *args)
    head = "new=3  changed=3  unchanged=56  removed=1  invalid=1"
    check(plan[0] == head, f"the rev D plan says {plan[0]}")
    changes = {line.split()[1]: line for line in plan if line.startswith("~ ")}
    wanted = {
        "CW-7201-01-W01": ('psets.weld.schedule: "40" -> "80"', 'revision: "C" -> "D"'),
        SIZE_ONLY: ("psets.weld.size_in: 6 -> 8", 'revision: "C" -> "D"'),
        FLAGGED: ("psets.weld.pwht_required: false -> true", 'revision: "C" -> "D"'),
    }
    check(sorted(changes) == sorted(wanted), f"the changed rows are {sorted(changes)}")
    for key, parts in wanted.items():
        check(all(p in changes[key] for p in parts), f"the change line: {changes[key]}")
    ok(f"the rev D plan: {head}; {FLAGGED} shows pwht false -> true, revision C -> D")
    before, old = world.events(), traveler_row(world, FLAGGED)
    code, said = world.tl("lhartmann", *args, "--apply")
    check(code != 0 and any(INVALID_TEXT in line for line in said), f"apply: {code} {said[-3:]}")
    check(world.events() == before, "the refused apply wrote events")
    ok("without --skip-invalid the apply is refused, nothing written")
    done = world.tl_ok("lhartmann", *args, "--apply", "--skip-invalid")
    check("created=3  changed=3  skipped=1" in done[-1], f"the apply says {done[-1]}")
    row = shown(world, FLAGGED)
    check(cells(row, "revision", "reconfig_due") == ("D", True), f"{FLAGGED} shows {row}")
    status, history = world.api("lhartmann").get(f"/records/{world.item(FLAGGED)}/history")
    check(status == 200, f"the history of {FLAGGED}: {status}")
    revised = [e for e in history if e["event_type"] == "Item.Revised"]
    check(len(revised) == 1, f"{FLAGGED} has {len(revised)} revisions")
    held = revised[0]["payload"]["changes"]
    want = {"psets.weld.pwht_required": [False, True], "revision": ["C", "D"]}
    check(held == want, f"the revision of {FLAGGED} holds {held}")
    ok(f"{FLAGGED} shows rev D; its history holds before and after")
    check(traveler_row(world, FLAGGED) == old, f"the traveler of {FLAGGED} changed")
    due = [r["key"] for r in rows_of(world, "reconfiguration")]
    check(due == [FLAGGED], f"reconfiguration due lists {due}")
    row = shown(world, SIZE_ONLY)
    check(cells(row, "revision", "reconfig_due") == ("D", False), f"{SIZE_ONLY} shows {row}")
    ok(f"the traveler row is unchanged; reconfiguration lists {FLAGGED} only, not {SIZE_ONLY}")
    return (
        f"rev D new=3 changed=3 unchanged=56 removed=1 invalid=1; {FLAGGED} is rev D, its "
        f"traveler unchanged and listed for reconfiguration; {SIZE_ONLY} is not listed"
    )


# --- clause 5 -------------------------------------------------------------------------------------


def web_record(world: World) -> None:
    """The foreman on the web traveler page. The page sends no evidence, so a step that takes a
    form cannot be recorded there."""
    key = travelers_of(world, PLAIN)[0]["key"]
    web = world.web("cbrooks")
    path = f"/web/p/{PROJECT}/travelers/{key}"
    status, page = web.get(path)
    text = page.decode("utf-8", "replace")
    check(status == 200, f"cbrooks: the traveler page answered {status}")
    forms = re.findall(rf'<form[^>]*action="{path}/steps/([a-z]+)/record".*?</form>', text, re.S)
    check(forms == ["fitup"], f"the record forms of the page are {forms}")
    block = text.split(f'{path}/steps/fitup/record"', 1)[1].split("</form>", 1)[0]
    names = re.findall(r'name="([^"]+)"', block)
    check(names == ["csrf"], f"the fit-up form sends {names}")
    before = world.events()
    status, _, body = web.post(f"{path}/steps/fitup/record", [("csrf", web.csrf())])
    check(status == 422 and refused(body, EVIDENCE_TEXT), f"the record: {status} {body[:200]!r}")
    check(world.events() == before, "the refused record wrote events")
    print(
        "BLOCKED cbrooks cannot record fit-up and weld from the web traveler page: its form sends "
        f"no evidence (422 {EVIDENCE_TEXT}); packages/tl-web/src/tl_web/pages/steps.py:54-64"
    )


def hold(world: World) -> None:
    key = travelers_of(world, FLAGGED)[0]["key"]
    steps = steps_by_key(world, key)
    check(list(steps) == STEPS, f"the steps of {FLAGGED} are {list(steps)}")
    print(
        f"BLOCKED the traveler of {FLAGGED} has no pwht step (made from rev C; no reconfiguration "
        "command exists), so 'pwht is not ready until the visual hold' cannot be shown"
    )
    inspection = steps["visual"]["inspection_key"]
    record = world.one(
        "SELECT id FROM cur_core_record WHERE key = :k AND scope = :s", k=inspection, s=SCOPE
    )["id"]
    checklist = world.one(
        "SELECT c.id AS id FROM cur_quality_checklist c JOIN cur_core_record r ON r.id = c.id "
        "WHERE r.title = 'Weld visual hold' AND r.status = 'Published' AND r.scope = :s",
        s=SCOPE,
    )["id"]
    inspector = world.api("hsato")
    inspector.ok(
        "ScheduleInspection",
        inspection=record,
        checklist=checklist,
        scheduled_for=TODAY.isoformat(),
        inspector="user:hsato",
    )
    values: list[tuple[str, Any]] = [("q1", "yes"), ("q2", "yes"), ("q3", 2), ("q4", 0.5)]
    values += [("q5", "yes"), ("q6", "yes"), ("q7", "As found")]
    answers = [{"q": q, "value": v, "note": None} for q, v in values]
    inspector.ok("RecordInspectionResult", inspection=record, answers=answers, note=None)
    state = steps_by_key(world, key)["visual"]["state"]
    check(state != "confirmed", "the visual hold is confirmed before it is verified")
    before = world.events()
    status, got = inspector.command("VerifyInspection", inspection=record)
    check(status == 403 and got.get("message") == OWN_TEXT, f"hsato verifies: {status} {got}")
    check(world.events() == before, "the refused verification wrote events")
    ok(f"hsato may not verify what hsato recorded (403: {OWN_TEXT})")
    world.api("lhartmann").ok("VerifyInspection", inspection=record)
    state = steps_by_key(world, key)["visual"]["state"]
    check(state == "confirmed", f"the visual hold is {state} after the verification")
    ok(f"hsato records {inspection}, lhartmann verifies it: the hold of {FLAGGED} is confirmed")


def card(world: World, key: str, banner: str) -> None:
    code = issue_code(world, key)
    web = world.web("cbrooks")
    before = world.events()
    status, page = web.get(f"/web/q/{code}")
    text = page.decode("utf-8", "replace")
    check(status == 200, f"the card of {key} answered {status}")
    found = re.search(r'class="tl-scan-banner [^"]*" role="status">([^<]*)<', text)
    check(found is not None and found[1] == banner, f"the banner of {key}: {found}")
    check(f"<h1>{key}</h1>" in text, f"the card does not name {key}")
    body = text.split('class="tl-card tl-scan"', 1)[1].split("</main>", 1)[0]
    check("<form" not in body and "<button" not in body, f"the card of {key} can record")
    record = f"/web/p/{PROJECT}/records/{world.item(key)}"
    check(f'href="{record}"' in body, f"the card of {key} has no link to {record}")
    status, detail = web.get(record)
    check(status == 200 and key.encode() in detail, f"the record page of {key}: {status}")
    check(world.events() == before, f"reading the card of {key} wrote events")
    ok(f"the card of {key} says {banner}, links to its record page and records nothing")


def record(world: World) -> str:
    web_record(world)
    hold(world)
    card(world, PLAIN, "ACTIVE")
    card(world, FLAGGED, "CHANGED - check before work")
    if traveler_count(world) != 20:
        miss("the travelers changed")
    return "the visual hold and the two status cards; fit-up, weld and pwht gating are blocked"


CLAUSES: dict[str, Callable[[World], str]] = {
    "publish": publish,
    "load": load,
    "travelers": travelers,
    "revise": revise,
    "record": record,
}


def main(argv: list[str]) -> int:
    if len(argv) != 1 or argv[0] not in CLAUSES:
        print(f"usage: p2_register_demo.py {'|'.join(CLAUSES)}", file=sys.stderr)
        return 2
    world = World()
    try:
        line = CLAUSES[argv[0]](world)
    finally:
        world.close()
    print(f"RESULT {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
