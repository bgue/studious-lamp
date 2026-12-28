"""Demo clauses 5 and 6 of P2-RT1 (ticket P2-RT1-T5c2): ``CLAUSES`` of ``p2_rt1_demo.py``.

``hold`` (5) and ``confirm`` (6); clauses 7 and 8 are in ``p2_rt1_demo_c.py``. Each is
``Callable[[World], str]`` and returns its RESULT line; ``ok <what>`` lines are printed as the
checks pass. A clause may be run twice: it looks before it makes. The shared contract is
``p2_rt1_world.py``.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_mod3_demo import ok, png_bytes  # noqa: E402
from p2_rt1_world import (  # noqa: E402
    PROJECT,
    SCOPE,
    TODAY,
    Api,
    World,
    assignment_key,
    check,
    json_of,
    refused,
    steps_of,
)
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role  # noqa: E402
from tl_core.auth.queries import find_account  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[2] / "schema" / "fixtures"
FORM_CODE = "concrete-pour-record"
EVIDENCE_TEXT = "the evidence is missing or does not fit the step"
DOER_TEXT = "the person who did the work may not confirm it"
BOTH_TEXT = "that confirmation needs both words"
CLASS_TABLE = "rt1_demo_class"
STATE_SQL = "SELECT COALESCE(s.state, 'Planned') AS s FROM cur_core_record r LEFT JOIN cur_workflow_state s ON s.record_id = r.id WHERE r.id = :i"  # noqa: E501
HIDDEN_FIELD = re.compile(r'<input type="hidden" name="([^"]+)" value="([^"]*)"')


def fixture(*path: str) -> dict[str, Any]:
    return yaml.safe_load((FIXTURES.joinpath(*path)).read_text(encoding="utf-8"))


def published_id(world: World, sql: str, **params: Any) -> str | None:
    rows = world.rows(sql, **params)
    return str(rows[0]["id"]) if rows else None


def traveler_gate(world: World, traveler_id: str) -> str:
    sql = "SELECT gate_inspections_json AS g FROM cur_route_traveler WHERE id = :t"
    return str(json_of(world.one(sql, t=traveler_id)["g"])["client-hold"])


def upload_photo(api: Api, record: str) -> str:
    """The photo of the pour as an upload on a record that takes files (the IWP); its file id.

    A form in Draft and a traveler take no file (P2-RT1-T5c2 D44), so the photo is attached to the
    IWP that holds the pour; the form's photo answer and the route evidence name the file id."""
    data = png_bytes()
    ticket = {"scope": SCOPE, "record_id": record, "filename": "pour.png"}
    ticket |= {
        "content_type": "image/png",
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    status, got = api.raw("POST", "/uploads", json.dumps(ticket).encode(), "application/json")
    check(status == 200, f"POST /uploads answered {status} {got}")
    path = f"/uploads/{got['upload_id']}"
    if got["exists"]:
        status, done = api.raw("POST", f"{path}/complete", scope=SCOPE)
    else:
        status, done = api.raw(
            "PUT", f"{path}/content", data, "application/octet-stream", scope=SCOPE
        )
    check(status == 200 and isinstance(done, dict), f"the upload answered {status} {done}")
    check(done["status"] != "quarantined", f"the upload is {done['status']}: {done}")
    return str(done["file_id"])


def record_pour(world: World, work_id: str, iwp_id: str) -> None:
    mo, pn = world.api("mokafor"), world.api("pnair")
    template = published_id(
        world,
        "SELECT t.id AS id FROM cur_forms_template t JOIN cur_core_record r ON r.id = t.id "
        "WHERE t.form_code = :c AND r.status = 'Published'",
        c=FORM_CODE,
    )
    if template is None:
        spec = fixture("forms", "templates", f"{FORM_CODE}.yaml")
        body = {k: spec[k] for k in ("title", "format_version", "form_code", "fields")}
        template = str(mo.ok("DraftFormTemplate", scope="company", **body)["stream_id"])
        mo.ok("PublishFormTemplate", scope="company", template_id=template)
    ok(f"the form template {FORM_CODE} is published")
    answers = [
        {"q": "truck_ticket", "value": "TT-4471", "note": None},
        {"q": "slump_mm", "value": 120, "note": None},
        {"q": "air_pct", "value": 5, "note": None},
        {"q": "cylinders_taken", "value": "yes", "note": None},
    ]
    submission = str(pn.ok("SaveFormDraft", template_id=template, answers=answers)["stream_id"])
    file_id = upload_photo(pn, iwp_id)
    photo = {"q": "pour_photo", "value": [file_id], "note": None}
    pn.ok("SubmitForm", draft_id=submission, answers=[*answers, photo])
    ok("the pour form is submitted with its photo")
    step = {"traveler_id": work_id, "step_key": "pour", "quantity": "12"}
    before = world.events()
    status, got = pn.command("RecordStep", **step)
    check(
        status == 422 and EVIDENCE_TEXT in str(got.get("message")), f"no evidence: {status} {got}"
    )
    check(world.events() == before, "the refused pour wrote events")
    ok("the pour without evidence is refused (422), nothing written")
    evidence = {"submission_id": submission, "file_ids": [file_id]}
    pn.ok("RecordStep", **step, evidence=evidence)


def hold(world: World) -> str:
    work = world.work()
    lh, hs = world.api("lhartmann"), world.api("hsato")
    inspection = traveler_gate(world, work.id)
    state = str(world.one(STATE_SQL, i=inspection)["s"])
    if state == "Planned":
        checklist = published_id(
            world,
            "SELECT c.id AS id FROM cur_quality_checklist c JOIN cur_core_record r ON r.id = c.id "
            "WHERE c.code = 'pre-pour-hold' AND r.status = 'Published' AND r.scope = :s",
            s=SCOPE,
        )
        if checklist is None:
            spec = fixture("quality", "checklists", "pre-pour-hold.yaml")
            body = {k: spec[k] for k in ("code", "title", "discipline", "questions")}
            checklist = str(lh.ok("CreateChecklist", **body)["stream_id"])
            lh.ok("PublishChecklist", checklist=checklist)
        hs.ok("ScheduleInspection", inspection=inspection, checklist=checklist,
              scheduled_for=TODAY.isoformat(), inspector="user:hsato")  # fmt: skip
        state = "Scheduled"
    if state == "Scheduled":
        answers = [{"q": q, "value": "yes", "note": None} for q in ("q1", "q2", "q4", "q5")]
        answers += [
            {"q": "q3", "value": 55, "note": None},
            {"q": "q6", "value": "As found", "note": None},
        ]
        hs.ok("RecordInspectionResult", inspection=inspection, answers=answers, note=None)
        state = "Done"
    if state == "Done":
        lh.ok("VerifyInspection", inspection=inspection)
    steps = steps_of(world, work.key)
    check(
        steps["client-hold"]["state"] == "confirmed", f"the hold is {steps['client-hold']['state']}"
    )
    check(steps["pour"]["state"] in ("ready", "done"), f"the pour is {steps['pour']['state']}")
    ok("the hold inspection is verified; the pour is ready")
    if steps["pour"]["state"] == "ready":
        record_pour(world, work.id, work.iwp_id)
    pour = steps_of(world, work.key)["pour"]
    check(pour["state"] == "done" and Decimal(str(pour["quantity"])) == 12, f"the pour: {pour}")
    ok("the pour is done with quantity 12 and the form evidence")
    return "hold verified; pour ready; pour recorded with 12 m3 and form evidence"


def grant(world: World, who: str, module: str) -> None:
    with world.backend(False) as uow:
        account = find_account(uow.conn(), username=who)
        check(account is not None, f"no account {who}")
        assert account is not None
        cmd = GrantModuleRole(
            actor="user:mokafor", source="demo", scope="company", account_id=account.account_id,
            project=SCOPE, module=module, role="superuser", reason="demo",
        )  # fmt: skip
        grant_module_role(uow, cmd)


def confirm_post(world: World, who: str, akey: str) -> tuple[int, dict[str, str], bytes]:
    web = world.web(who)
    status, page = web.get(f"/web/p/{PROJECT}/assignments/{akey}/confirm")
    check(status == 200, f"the confirm page for {who} answered {status}")
    fields = HIDDEN_FIELD.findall(page.decode("utf-8", "replace"))
    check(any(n.startswith("attempt_") for n, _ in fields), "the confirm page has no lines")
    return web.post(f"/web/p/{PROJECT}/assignments/{akey}/confirm", fields)


def status_of(world: World, key: str) -> str:
    return str(world.one("SELECT status AS s FROM cur_core_record WHERE key = :k", k=key)["s"])


def confirm(world: World) -> str:
    work = world.work()
    akey = assignment_key(world, work.id, "formwork")
    check(akey is not None, "run clause 4 (record) first")
    assert akey is not None
    if status_of(world, akey) == "Confirmed":
        ok("the assignment is already Confirmed")
    else:
        if status_of(world, akey) != "Done":
            pn = world.web("pnair")
            status, _, _ = pn.post(
                f"/web/p/{PROJECT}/assignments/{akey}/done", [("csrf", pn.csrf())]
            )
            check(status == 200, f"marking the assignment done answered {status}")
        grant(world, "pnair", "assign")
        grant(world, "pnair", "route")
        grant(world, "lhartmann", "assign")
        for who, text_ in (("pnair", DOER_TEXT), ("lhartmann", BOTH_TEXT)):
            before = world.events()
            status, _, body = confirm_post(world, who, akey)
            check(
                status in (403, 409, 422) and refused(body, text_),
                f"{who}: {status} {body[:200]!r}",
            )
            check(world.events() == before, f"{who}'s refused confirm wrote events")
            check(status_of(world, akey) == "Done", f"the assignment is not Done after {who}")
            ok(f"{who} is refused ({status}: {text_}), nothing written")
        status, headers, body = confirm_post(world, "mokafor", akey)
        check(
            status == 200 and b"Confirmed" in body and "hx-redirect" in headers,
            f"mokafor: {status}",
        )
    check(status_of(world, akey) == "Confirmed", f"the assignment is {status_of(world, akey)}")
    steps = steps_of(world, work.key)
    for step in ("formwork", "rebar", "embeds"):
        check(steps[step]["state"] == "confirmed", f"{step} is {steps[step]['state']}")
    ok("the assignment is Confirmed; formwork, rebar and embeds are confirmed")
    return "doer and assignee refused; one word refused; both words confirmed the assignment"


CLAUSES: dict[str, Callable[[World], str]] = {"hold": hold, "confirm": confirm}
