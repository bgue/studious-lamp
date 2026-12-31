"""Driver for dev/demos/P2-COMPLETIONS.sh: clauses 9 to 13 of the completions demo (T7).

``p2_completions_demo_b.py <mode>``; the modes run after those of ``p2_completions_demo.py``, in the
order of the clauses, on the same ledger and state file. ``rpatel`` (completions superuser, no route
grant) withdraws the certificate; ``gwhitfield`` (a viewer) reads the report; ``odoyle``, whose
account is disabled here, holds no ``completions.view``: every live account role holds it.
"""

from __future__ import annotations

import csv
import io
import sys
from pathlib import Path
from typing import Any

import yaml
from tl_core import confidentiality
from tl_core.auth.errors import ForbiddenError
from tl_core.modules import module_reports
from tl_core.report_out import render

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_completions_demo import (  # noqa: E402
    ADMIN,
    FIRST,
    MSG_CODE,
    MSG_LINKED,
    PACKAGE,
    PACKAGE_FILE,
    PROJECT,
    SECOND,
    SIGNED_COVER,
    USER,
    WORD,
    World,
    area_tags,
    certificate_facts,
    check,
    do_step,
    events_of,
    expect,
    fact_ids,
    form_id,
    ok,
    page,
    record_id,
    refused,
    steps_by_key,
    submit_pump_sheet,
    travelers_of,
)

SIGNER_2, VIEWER, NO_VIEW = "rpatel", "gwhitfield", "odoyle"
CERT = "200-01"
SCOPE_NAME = f"project:{PROJECT}"
NEEDS_SIGN = (
    "control.command.WithdrawCertificate needs the controller access word or the admin role"
)
MSG_SIGNED = "withdraw the certificate before you redo ITRs"
WITHDRAW_WHY = "The pump grouting record is in question"
NEW_VERSION = "1.1.0"
OLD_QUESTION = "Are the baseplate, grouting and anchor bolts complete?"
NEW_QUESTION = "Are the baseplate, grouting and anchor bolts complete and the grout cured?"


def pumps_of(world: World) -> list[dict[str, Any]]:
    numbers = world.get("tags_1").split(",")
    return [t for t in area_tags(world) if t["number"] in numbers and t["cls"] == "Pump"]


def show_sheets_row(world: World) -> dict[str, Any]:
    found = [r for r in page(world, CERT)["before-mc"] if r["Check"] == "Check sheets still stand"]
    check(len(found) == 1, "the page has no row 'Check sheets still stand'")
    return found[0]


def live_of(world: World, tag: str) -> list[str]:
    """The ids of the tag's travelers that are not void (``travelers_of`` holds the void too)."""
    status = "SELECT status FROM cur_core_record WHERE id = :i"
    ids = [str(t["id"]) for t in travelers_of(world, tag)]
    return [i for i in ids if world.scalar(status, i=i) != "Void"]


# --- clause 9 -------------------------------------------------------------------------------------


def report_rows(world: World, who: str) -> list[dict[str, str]]:
    said = world.tl_ok(who, "report", "completions", "--project", PROJECT)
    return list(csv.DictReader(io.StringIO(said)))


def report_as(world: World, who: str) -> str:
    """The refusal of the report ``tl report completions`` writes, read as that person; empty when
    it is written. Called in process: the CLI of a disabled person on a dev ledger file reads as
    the file's owner."""
    with world.backend(True) as uow:
        viewer = confidentiality.viewer_for_actor(uow.conn(), f"user:{who}")
        report = module_reports()["completions"]
        with confidentiality.use_viewer(viewer):
            try:
                list(render(report, uow.conn(), SCOPE_NAME, viewer, "csv"))
            except ForbiddenError as refused_as:
                return str(refused_as)
    return ""


def covered(world: World) -> str:
    sub1, vessel = record_id(world, CERT), world.get("vessel")
    # clause 7 took the vessel out, so the records differ from what was signed; it goes back
    world.api(USER).ok("AssignMembers", system=sub1, tags=vessel)
    facts = certificate_facts(world, CERT)
    shown = {name: facts.get(name) for name in SIGNED_COVER}
    check(shown == SIGNED_COVER, f"covered {shown}")
    check(facts["Signed by"] == "Hana Sato", f"Signed by {facts['Signed by']}")
    said = ", ".join(f"{name} {value}" for name, value in shown.items())
    ok(f"9. {vessel} is back in {CERT}; the certificate: {said}")
    since = facts["Changed since signing"]
    check(since == f"added: {vessel}; removed: {vessel}", f"Changed since signing is {since}")
    ok(f"9. the page still lists what happened since signing: {since}")

    tags = world.get("tags_1").split(",")
    ledger: set[tuple[str, str, str]] = set()
    for one in area_tags(world):
        if one["number"] not in tags:
            continue
        for trav in live_of(world, str(one["id"])):
            for key, step in steps_by_key(world, world.key(trav)).items():
                ledger.add((str(one["number"]), key, str(step["state"])))
    rows = [r for r in report_rows(world, VIEWER) if r["subsystem"] == CERT]
    listed = {(r["tag"], r["step"], r["step_state"]) for r in rows if r["step"]}
    check(len(ledger) == 16, f"the ledger holds {len(ledger)} ITR steps of {CERT}")
    check(listed == ledger, f"the report differs from the ledger: {sorted(listed ^ ledger)}")
    check(len([r for r in rows if r["step"]]) == 16, "the report repeats an ITR step")
    rest = [r for r in rows if not r["step"]]
    check([r["tag"] for r in rest] == [vessel], f"the rows with no step are {rest}")
    ok(
        f"9. tl report completions as {VIEWER}, a viewer: all 16 ITR steps of {CERT}, "
        f"and {vessel} ({rest[0]['status']})"
    )

    world.tl_ok(ADMIN, "admin", "user", "disable", NO_VIEW, "--reason", "demo: no access")
    want = f"completions.view needs the read access word for completions on {SCOPE_NAME}"
    said = report_as(world, NO_VIEW)
    check(said == want, f"{NO_VIEW}: {said}")
    check(report_as(world, VIEWER) == "", f"the same call refuses {VIEWER}")
    ok(f"9. {NO_VIEW}, account disabled, holds no completions.view: the report refuses ({want})")
    return (
        "the certificate shows 13 tags, 16 ITR steps verified, 0 waived, no change; the viewer's "
        "report lists all 16 steps; without completions.view it is refused"
    )


# --- clause 10 ------------------------------------------------------------------------------------


def withdraw(world: World) -> str:
    sub1, turnover = record_id(world, CERT), world.get("turnover")
    refused(world, FIRST, 403, NEEDS_SIGN, "WithdrawCertificate", system=sub1, reason=WITHDRAW_WHY)
    ok(f"10. {FIRST}, without the sign word, may not withdraw: {NEEDS_SIGN}")
    world.api(SIGNER_2).ok("WithdrawCertificate", system=sub1, reason=WITHDRAW_WHY)
    facts = certificate_facts(world, CERT)
    check(facts.get("Withdrawn by") == "Riya Patel", f"Withdrawn by {facts.get('Withdrawn by')}")
    check(facts.get("Reason") == WITHDRAW_WHY, f"Reason {facts.get('Reason')}")
    check(facts.get("Withdrawn on", "") != "", "Withdrawn on is empty")
    check(facts["Signed by"] == "", f"Signed by {facts['Signed by']} after the withdrawal")
    step = steps_by_key(world, world.key(turnover))["mc"]
    held = (step["state"], int(step["attempt"]))
    check(held == ("not_ready", 3), f"mc is {held}")  # the punch item of clause 7 holds it
    ok(f"10. {SIGNER_2} withdraws with a reason; the page: withdrawn by Riya Patel, no signature")
    return "a person without the sign word is refused; rpatel withdraws and the page shows it"


# --- clause 11 ------------------------------------------------------------------------------------


def voided(world: World) -> str:
    turnover = world.get("turnover")
    # the punch item of clause 7 would hold the certificate too: close it, so the sheet alone does
    row = [r for r in page(world, CERT)["before-mc"] if r["Check"] == "Category A items open"][0]
    punch_key = str(row["Items"])
    punch = record_id(world, punch_key)
    world.api(USER).ok("ClearPunchItem", punch_item=punch, note="Pump seal replaced")
    world.api(SECOND).ok("VerifyPunchItem", punch_item=punch)
    rows = page(world, CERT)["before-mc"]
    for r in rows:
        check(r["State"] == "ok", f"{r['Check']} is {r['State']} before the void")
    ok(f"11. {USER} clears {punch_key} and {SECOND} verifies it: every row of the page is ok")

    tag = pumps_of(world)[1]
    number = str(tag["number"])
    trav = live_of(world, str(tag["id"]))[0]
    check(steps_by_key(world, world.key(trav))["a-install"]["state"] == "confirmed", "not verified")
    sheets = [
        e["payload"]["evidence"]["submission_id"]
        for e in events_of(world, trav)
        if e["event_type"] == "Step.Recorded" and e["payload"]["step_key"] == "a-install"
    ]
    world.api(ADMIN).ok(
        "VoidFormSubmission", submission_id=sheets[-1], reason="The sheet names the wrong pump"
    )
    ok(f"11. {ADMIN} voids the verified installation sheet of {number}")

    sheet = submit_pump_sheet(world, WORD, "mc-walkdown", turnover)
    refused(
        world,
        WORD,
        409,
        MSG_LINKED,
        "RecordStep",
        traveler_id=turnover,
        step_key="mc",
        evidence={"submission_id": sheet},
    )
    row = show_sheets_row(world)
    check((row["State"], row["Count"], row["Items"]) == ("blocked", "1", number), f"{row}")
    others = [r for r in page(world, CERT)["before-mc"] if r["State"] != "ok"]
    check([r["Check"] for r in others] == ["Check sheets still stand"], f"blocked: {others}")
    world.put(redo_tag=number, redo_traveler=trav)
    ok(f"11. recording the walkdown is refused: {MSG_LINKED}; the page names {number}")
    return f"a voided sheet of {number} holds the certificate: the walkdown is refused"


# --- clause 12 ------------------------------------------------------------------------------------


def redo(world: World) -> str:
    sub1, turnover = record_id(world, CERT), world.get("turnover")
    number, old = world.get("redo_tag"), world.get("redo_traveler")
    world.api(FIRST).ok("RedoItrs", system=sub1, tags=number, reason="The voided sheet")
    tag = [t for t in area_tags(world) if t["number"] == number][0]
    check(live_of(world, str(tag["id"])) == [], f"{number} still has a live traveler")
    ok(f"12. {FIRST} runs RedoItrs for {number}: its ITR traveler {world.key(old)} is void")

    world.tl_ok(FIRST, "completions", "generate-itrs", CERT, "--project", PROJECT)
    live = live_of(world, str(tag["id"]))
    check(len(live) == 1 and live[0] != old, f"{number} holds {live}")
    new = live[0]
    for step in ("a-install", "a-align"):
        do_step(world, new, "itr-pump", step)
    rows = page(world, CERT)["before-mc"]
    expect(rows, "ITRs complete", "ok", "12 of 12")
    for r in rows:
        check(r["State"] == "ok", f"{r['Check']} is {r['State']}")
    ok(f"12. {FIRST} generates again; {SECOND} records and {FIRST} verifies both ITR steps")

    sheet = submit_pump_sheet(world, WORD, "mc-walkdown", turnover)
    world.api(WORD).ok(
        "RecordStep", traveler_id=turnover, step_key="mc", evidence={"submission_id": sheet}
    )
    step = steps_by_key(world, world.key(turnover))["mc"]
    attempt = int(step["attempt"])
    seen = fact_ids(world, turnover, "mc", attempt)
    fields = {
        "traveler_id": turnover,
        "step_key": "mc",
        "attempt": attempt,
        "seen_fact_event_ids": seen,
    }
    refused(world, SECOND, 409, MSG_CODE, "ConfirmStep", **fields)
    ok(f"12. {WORD} records the walkdown; a confirm without the code is refused: {MSG_CODE}")
    world.api(SECOND).ok("ConfirmStep", **fields, attest_hash=step["attest"]["hash"])
    facts = certificate_facts(world, CERT)
    check(facts["Signed by"] == "Hana Sato", f"Signed by {facts['Signed by']}")
    check(facts["Records covered"] == "no change", facts["Records covered"])
    check("Withdrawn by" not in facts, "the page still says withdrawn")
    ok(f"12. {SECOND} signs again with the code of the traveler (attempt {attempt})")

    refused(world, FIRST, 422, MSG_SIGNED, "RedoItrs", system=sub1, tags=number, reason="Once more")
    ok(f"12. RedoItrs while signed is refused: {MSG_SIGNED}; no event written")
    return f"{number} redone, verified and {CERT} signed again with the code; redo refused after"


# --- clause 13 ------------------------------------------------------------------------------------


def next_package() -> str:
    """The sample package as 1.1.0 with one changed pump question: the form, the step's evidence,
    the route and the package each go up by one."""
    doc = yaml.safe_load(PACKAGE_FILE.read_text(encoding="utf-8"))
    doc["version"] = NEW_VERSION
    form = [f for f in doc["forms"] if f["form_code"] == "itr-pump-a01"][0]
    form["version"] = 2
    field = [f for f in form["fields"] if f["id"] == "grouting_complete"][0]
    check(field["text"] == OLD_QUESTION, f"the sample asks {field['text']}")
    field["text"] = NEW_QUESTION
    route = [r for r in doc["routes"] if r["id"] == "itr-pump"][0]
    route["version"] = 2
    step = [s for s in route["steps"] if s["key"] == "a-install"][0]
    step["evidence"]["version"] = 2
    return str(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True))


def new_version(world: World) -> str:
    author, admin = world.api(FIRST), world.api(ADMIN)
    drafted = author.ok("DraftSchemaPackage", scope="company", content=next_package())
    package = str(drafted["stream_id"])
    author.ok("AnalyseSchemaPackage", scope="company", package_id=package)
    author.ok("SubmitSchemaPackage", scope="company", package_id=package)
    admin.ok("ApproveSchemaPackage", scope="company", package_id=package)
    admin.ok("PublishSchemaPackage", scope="company", package_id=package, auto_adopt=False)
    # the changed route is a constraining change: the adoption names the impact report it read
    report = world.tl_ok(
        ADMIN,
        "schema",
        "package",
        "impact",
        f"{PACKAGE}@{NEW_VERSION}",
        "--project",
        PROJECT,
    )
    digest = [x.split()[1] for x in report.splitlines() if x.startswith("digest ")]
    check(len(digest) == 1, f"the impact report printed no digest: {report[-300:]}")
    admin.ok(
        "AdoptSchemaPackage",
        scope="company",
        project=PROJECT,
        package=PACKAGE,
        version=NEW_VERSION,
        impact_sha256=digest[0],
    )
    ok(f"13. {PACKAGE}@{NEW_VERSION}: one pump question changed, published, adopted by its digest")

    number = world.get("pump_2")
    tag = [t for t in area_tags(world) if t["number"] == number][0]
    check(live_of(world, str(tag["id"])) == [], f"{number} already has ITRs")
    world.tl_ok(FIRST, "completions", "generate-itrs", "200-02", "--project", PROJECT)
    live = travelers_of(world, str(tag["id"]))
    check([t["route"] for t in live] == ["itr-pump"], f"{number} holds {live}")
    trav = str(live[0]["id"])
    key = world.key(trav)
    asks = steps_by_key(world, key)["a-install"]["evidence"]
    check((asks["form"], int(asks["version"])) == ("itr-pump-a01", 2), f"the step asks {asks}")
    template = form_id(world, "itr-pump-a01")
    status, body = world.web(SECOND).get(f"/web/forms/t/{template}?project={PROJECT}&subject={key}")
    shown = body.decode("utf-8")
    check(status == 200, f"the form page answered {status}")
    check(NEW_QUESTION in shown, "the form page of the new ITR does not ask the new question")
    check(OLD_QUESTION not in shown, "the form page still asks the old question")
    sheet = submit_pump_sheet(world, SECOND, "itr-pump-a01", trav)
    world.api(SECOND).ok(
        "RecordStep", traveler_id=trav, step_key="a-install", evidence={"submission_id": sheet}
    )
    ok(f"13. the new ITR of {number} asks: {NEW_QUESTION}; its sheet is recorded")
    return f"{PACKAGE}@{NEW_VERSION} adopted; the new ITR of {number} asks the changed question"


MODES = {
    "covered": covered,
    "withdraw": withdraw,
    "voided": voided,
    "redo": redo,
    "version": new_version,
}


def main(argv: list[str]) -> int:
    if len(argv) != 1 or argv[0] not in MODES:
        print(f"usage: p2_completions_demo_b.py {'|'.join(MODES)}", file=sys.stderr)
        return 2
    world = World()
    try:
        print(f"RESULT {MODES[argv[0]](world)}", flush=True)
    finally:
        world.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
