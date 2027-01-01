"""Driver for dev/demos/P2-REGISTER.sh: demo clauses 1 to 5 (ticket P2-REGISTER-T11).

Modes, in the order the script runs them: ``publish`` (clause 1), ``load`` (2), ``travelers`` (4),
``revise`` (3), ``record`` (5). The revision comes after the travelers, because it must find them.
The shared contract is ``p2_register_world.py``. Each mode prints ``ok <what>`` lines and a final
``RESULT <line>``; a miss prints ``FAIL``. What slice 1 cannot do is printed by ``record`` as a
``KNOWN LIMIT:`` line (ticket T11, round 2).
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
from p2_mod3_demo import png_bytes  # noqa: E402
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
    ok,
    publish_and_adopt,
)
from p2_rt1_demo_b import upload_photo  # noqa: E402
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
PWHT_STEPS = ["fitup", "weld", "visual", "pwht"]  # a traveler made from rev D
VOID_REASON = "rev D requires heat treatment"
CHANGED = "CHANGED - check before work"
LIMITS = (
    "no reconfigure command exists yet (RT-2a); a flagged weld takes a new traveler after the old "
    "one is voided",
)
#: The answers of the step forms; the photo of the fit-up is added when it is uploaded.
ANSWERS: dict[str, tuple[tuple[str, Any], ...]] = {
    "weld-fitup-record": (("joint_fit", "yes"), ("gap_mm", 2), ("heat_marking_visible", "yes")),
    "weld-record": (
        ("welder_stamp", "W-07"),
        ("wps", "WPS-CS-01"),
        ("filler_batch", "B-4471"),
        ("weld_date", TODAY.isoformat()),
        ("shop_or_field", "shop"),
    ),
}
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
    publish_and_adopt(world, pack("1.0.0"), "1.0.0", additive=True)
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
    body = {k: spec[k] for k in ("code", "title", "discipline", "questions")}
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
    publish_and_adopt(world, pack("1.1.0"), "1.1.0", additive=False)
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


def record_id_of(world: World, key: str) -> str:
    sql = "SELECT id FROM cur_core_record WHERE key = :k AND scope = :s"
    return str(world.one(sql, k=key, s=SCOPE)["id"])


def web_page(world: World, who: str, key: str) -> str:
    status, page = world.web(who).get(f"/web/p/{PROJECT}/travelers/{key}")
    check(status == 200, f"{who}: the traveler page of {key} answered {status}")
    return page.decode("utf-8", "replace")


def record_form(text: str, path: str, step: str) -> str:
    """The record form of ``step`` on the traveler page."""
    found = text.split(f'action="{path}/steps/{step}/record"', 1)
    check(len(found) == 2, f"the page has no record form for {step}")
    return found[1].split("</form>", 1)[0]


def page_seen(form: str) -> list[tuple[str, str]]:
    """The attempt and the route hash a record form was rendered with; it posts both back."""
    return re.findall(r'name="(attempt|route_hash)" value="([^"]+)"', form)


def web_record(world: World) -> None:
    """a. A post of the web page without a form is refused; with a submission chosen from the
    page's list and a photo sent to the upload route, fit-up is recorded from the web page."""
    key = travelers_of(world, PLAIN)[0]["key"]
    record_id = record_id_of(world, key)
    path = f"/web/p/{PROJECT}/travelers/{key}"
    text = web_page(world, "cbrooks", key)
    forms = re.findall(rf'<form[^>]*action="{path}/steps/([a-z]+)/record".*?</form>', text, re.S)
    check(forms == ["fitup"], f"the record forms of the page are {forms}")
    web = world.web("cbrooks")
    web.get(path)
    before = world.events()
    bare = [("csrf", web.csrf()), *page_seen(record_form(text, path, "fitup"))]
    status, _, body = web.post(f"{path}/steps/fitup/record", bare)
    check(status == 422 and refused(body, EVIDENCE_TEXT), f"the record: {status} {body[:200]!r}")
    check(world.events() == before, "the refused record wrote events")
    ok(
        f"a. cbrooks sends fit-up of {PLAIN} from the web page without a form: 422 "
        f"{EVIDENCE_TEXT}; nothing written"
    )

    photo_on = record_id_of(world, steps_by_key(world, key)["visual"]["inspection_key"])
    made = filled_form(world, "weld-fitup-record", record_id, photo_on)["submission_id"]
    submission = str(world.one("SELECT key AS k FROM cur_core_record WHERE id = :i", i=made)["k"])
    status, page = web.get(path)
    check(status == 200, f"the traveler page of {key} answered {status}")
    block = record_form(page.decode("utf-8", "replace"), path, "fitup")
    offered = re.findall(r'<option value="([^"]+)">', block)
    check(submission in offered, f"the page offers {offered}, not {submission}")
    sent = re.search(r'name="idempotency_key" value="([^"]+)"', block)
    check(sent is not None, "the fit-up form has no idempotency key")
    assert sent is not None
    upload_id = web.upload_photo(png_bytes())
    fields = [("csrf", web.csrf()), ("submission", submission), ("upload_ids", upload_id)]
    fields += [("idempotency_key", sent[1]), *page_seen(block)]
    status, _, body = web.post(f"{path}/steps/fitup/record", fields)
    check(status == 200 and b"Step recorded" in body, f"the record: {status} {body[:300]!r}")
    facts = step_facts(world, record_id, "fitup")
    check(len(facts) == 1, f"fitup has {len(facts)} facts")
    fact = facts[0]["payload"]
    check(fact["recorded_by"] == "user:cbrooks", f"fit-up was recorded by {fact['recorded_by']}")
    check(facts[0]["source"] == "web", f"the source of the record is {facts[0]['source']}")
    held = fact["evidence"]
    check(held["submission_id"] == made, f"fit-up holds the submission {held['submission_id']}")
    check(len(held["file_ids"]) == 1, f"fit-up holds the files {held['file_ids']}")
    status, files = world.api("lhartmann").get(f"/records/{record_id}/files", scope=SCOPE)
    check(status == 200, f"the files of {key}: {status}")
    on_it = [f["file_id"] for f in files]
    check(on_it == held["file_ids"], f"{key} holds {on_it}, the step {held['file_ids']}")
    check(steps_by_key(world, key)["fitup"]["state"] == "done", "fit-up is not done")
    ok(
        f"a. cbrooks records fit-up of {PLAIN} from the web page: {submission} chosen from the "
        "page's list, a photo sent to the upload route and held by the step"
    )


def step_facts(world: World, record_id: str, step: str) -> list[dict[str, Any]]:
    return [
        e
        for e in history(world, record_id)
        if e["event_type"] == "Step.Recorded" and e["payload"]["step_key"] == step
    ]


def history(world: World, record_id: str) -> list[dict[str, Any]]:
    status, body = world.api("lhartmann").get(f"/records/{record_id}/history")
    check(status == 200, f"the history of {record_id}: {status}")
    return list(body)


def filled_form(world: World, form_code: str, traveler_id: str, photo_on: str) -> dict[str, Any]:
    """cbrooks submits the published form of that code about the traveler: the step evidence."""
    template = world.one(
        "SELECT t.id AS id FROM cur_forms_template t JOIN cur_core_record r ON r.id = t.id "
        "WHERE t.form_code = :c AND r.status = 'Published'",
        c=form_code,
    )["id"]
    foreman = world.api("cbrooks")
    answers = [{"q": q, "value": v, "note": None} for q, v in ANSWERS[form_code]]
    files: list[str] = []
    if form_code == "weld-fitup-record":
        # the weld item and its traveler take no file (P2-RT1-T5c2 D44): the photo is attached to
        # the weld's visual hold inspection, and the form and the evidence name the file id
        files = [upload_photo(foreman, photo_on)]
        answers.append({"q": "fitup_photo", "value": files, "note": None})
    sent = foreman.ok("SubmitForm", template_id=template, subject_id=traveler_id, answers=answers)
    return {"submission_id": str(sent["stream_id"]), "file_ids": files, "lot_ids": []}


def record_and_confirm(world: World) -> None:
    """b. Weld by the command route with form evidence; a quality inspector confirms fit-up
    (recorded on the web) and weld."""
    found = travelers_of(world, PLAIN)[0]
    key = found["key"]
    record_id = record_id_of(world, key)
    foreman, inspector = world.api("cbrooks"), world.api("hsato")
    photo_on = record_id_of(world, steps_by_key(world, key)["visual"]["inspection_key"])
    evidence = filled_form(world, "weld-record", record_id, photo_on)
    foreman.ok("RecordStep", traveler_id=record_id, step_key="weld", evidence=evidence)
    fact = step_facts(world, record_id, "weld")[0]["payload"]
    check(fact["recorded_by"] == "user:cbrooks", f"weld was recorded by {fact['recorded_by']}")
    check(fact["evidence"] == evidence, f"weld holds the evidence {fact['evidence']}")
    ok(f"b. cbrooks records weld of {PLAIN} with a weld-record")
    for step in ("fitup", "weld"):
        facts = step_facts(world, record_id, step)
        check(len(facts) == 1, f"{step} has {len(facts)} facts")
        state = steps_by_key(world, key)[step]["state"]
        check(state == "done", f"{step} is {state} after the record")
        inspector.ok(
            "ConfirmStep",
            traveler_id=record_id,
            step_key=step,
            attempt=1,
            seen_fact_event_ids=[facts[0]["event_id"]],
        )
        ok(f"b. hsato confirms {step} of {PLAIN}")
    text = web_page(world, "cbrooks", key)
    shown_states = dict(re.findall(r"<h2>([^<]+)</h2>.*?<p>State: ([a-z_ ]+)", text, re.S))
    said = (shown_states.get("Fit-up"), shown_states.get("Weld"))
    check(said == ("confirmed", "confirmed"), f"the page shows fit-up and weld as {said}")
    ok("b. the web traveler page shows Fit-up and Weld as confirmed")


def card(world: World, key: str, code: str, banner: str) -> None:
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


def pwht_state(world: World, key: str, wanted: str, when: str) -> None:
    state = steps_by_key(world, key)["pwht"]["state"]
    check(state == wanted, f"pwht is {state} {when}, not {wanted}")
    ok(f"c. pwht of {key} is {wanted} {when}")


def renew(world: World) -> str:
    """c. The flagged weld: the old traveler is voided, a new one has pwht behind the hold."""
    found = travelers_of(world, FLAGGED)
    check(len(found) == 1, f"{FLAGGED} has {len(found)} travelers")
    old = found[0]["key"]
    old_steps = steps_by_key(world, old)
    check(list(old_steps) == STEPS, f"the steps of the old traveler are {list(old_steps)}")
    states = [s["state"] for s in old_steps.values()]
    check("confirmed" not in states and "done" not in states, f"work on {old}: {states}")
    lead = world.api("lhartmann")
    old_id = record_id_of(world, old)
    lead.ok("VoidTraveler", traveler_id=old_id, reason=VOID_REASON)
    voided = [e for e in history(world, old_id) if e["event_type"] == "Traveler.Voided"]
    check(len(voided) == 1, f"{old} has {len(voided)} voids")
    said = (voided[0]["payload"]["reason"], voided[0]["payload"]["voided_by"])
    check(said == (VOID_REASON, "user:lhartmann"), f"the void of {old} says {said}")
    ok(f"c. lhartmann voids {old} with the reason '{VOID_REASON}'; no work was on it")
    left = old_steps["visual"]["inspection_key"]
    row = world.one(
        "SELECT COALESCE(s.state, 'Planned') AS s FROM cur_core_record r "
        "LEFT JOIN cur_workflow_state s ON s.record_id = r.id WHERE r.id = :i",
        i=record_id_of(world, left),
    )
    check(row["s"] == "Planned", f"the hold inspection {left} of {old} is {row['s']}")
    ok(f"c. the void leaves the old hold inspection {left} Planned")
    made = lead.ok(
        "CreateTraveler",
        subject_id=world.item(FLAGGED),
        route_package=f"{PACKAGE}@1.1.0",
        route_id="cs-butt-weld",
        route_version=1,
    )
    new = str(
        world.one("SELECT key AS k FROM cur_core_record WHERE id = :i", i=made["stream_id"])["k"]
    )
    check(new != old, "the new traveler has the old number")
    steps = steps_by_key(world, new)
    check(list(steps) == PWHT_STEPS, f"the steps of the new traveler are {list(steps)}")
    ok(f"c. the new traveler {new} has the step pwht; {old} had not")
    inspection = steps["visual"]["inspection_key"]
    check(inspection is not None, f"no inspection is linked to the hold of {new}")
    check(inspection != old_steps["visual"]["inspection_key"], "the old hold is linked again")
    pwht_state(world, new, "not_ready", "before the hold is recorded")
    hold(world, new, inspection)
    return new


def hold(world: World, key: str, inspection: str) -> None:
    record = record_id_of(world, inspection)
    checklist = world.one(
        "SELECT c.id AS id FROM cur_quality_checklist c JOIN cur_core_record r ON r.id = c.id "
        "WHERE c.code = 'weld-visual' AND r.status = 'Published' AND r.scope = :s",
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
    pwht_state(world, key, "not_ready", "with the hold recorded and not verified")
    before = world.events()
    status, got = inspector.command("VerifyInspection", inspection=record)
    check(status == 403 and got.get("message") == OWN_TEXT, f"hsato verifies: {status} {got}")
    check(world.events() == before, "the refused verification wrote events")
    ok(f"c. hsato may not verify what hsato recorded (403: {OWN_TEXT})")
    world.api("lhartmann").ok("VerifyInspection", inspection=record)
    state = steps_by_key(world, key)["visual"]["state"]
    check(state == "confirmed", f"the visual hold is {state} after the verification")
    ok(f"c. hsato records {inspection}, lhartmann verifies it: the hold of {key} is confirmed")
    pwht_state(world, key, "ready", "after the hold is verified")


def record(world: World) -> str:
    for limit in LIMITS:
        print(f"KNOWN LIMIT: {limit}")
    web_record(world)
    record_and_confirm(world)
    plain_code, flagged_code = issue_code(world, PLAIN), issue_code(world, FLAGGED)
    card(world, PLAIN, plain_code, "ACTIVE")
    card(world, FLAGGED, flagged_code, CHANGED)  # d. before the new traveler
    new = renew(world)
    card(world, FLAGGED, flagged_code, "ACTIVE")  # d. after it: cleared by the new traveler
    check(cells(shown(world, FLAGGED), "reconfig_due") == (False,), "the flag was not cleared")
    due = [r["key"] for r in rows_of(world, "reconfiguration")]
    check(due == [], f"reconfiguration due lists {due}")
    ok(f"d. {CHANGED} is cleared by the new traveler {new}; the reconfiguration list is empty")
    return (
        "web record of fit-up without a form refused, then recorded from the web page with its "
        f"form and photo; weld of {PLAIN} recorded with its form; both confirmed; {FLAGGED} "
        f"re-made with pwht behind the visual hold; {CHANGED} is cleared by the new traveler; "
        "the status cards record nothing"
    )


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
