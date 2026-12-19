"""Demo clauses 5 to 8 of P2-RT1 (ticket P2-RT1-T5c2): ``CLAUSES`` of ``p2_rt1_demo.py``.

``hold`` (5), ``confirm`` (6), ``credit`` (7), ``hidden`` (8). Each is ``Callable[[World], str]``
and returns its RESULT line; ``ok <what>`` lines are printed as the checks pass. A clause may be run
twice: it looks before it makes. The shared contract is ``p2_rt1_world.py``.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest import mock

import yaml
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_mod3_demo import normal, ok, png_bytes  # noqa: E402
from p2_rt1_world import (  # noqa: E402
    PROJECT,
    SCOPE,
    TODAY,
    Api,
    World,
    assignment_key,
    check,
    issue_code,
    json_of,
    refused,
    steps_of,
)
from sqlalchemy import text  # noqa: E402
from tl_adapters.db import as_target  # noqa: E402
from tl_api.app import create_app  # noqa: E402
from tl_api.settings import ApiSettings  # noqa: E402
from tl_api.tokens import TokenStore  # noqa: E402
from tl_cli import session  # noqa: E402
from tl_cli.main import app as cli_app  # noqa: E402
from tl_core import confidentiality as cf  # noqa: E402
from tl_core.auth import sessions  # noqa: E402
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role  # noqa: E402
from tl_core.auth.queries import find_account  # noqa: E402
from tl_core.modules import ConfidentialSource, confidential_sources  # noqa: E402
from typer.testing import CliRunner  # noqa: E402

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


def earned(world: World, iwp: str) -> Decimal:
    rows = world.rows("SELECT earned_pct FROM cur_awp_iwp_progress WHERE iwp_id = :i", i=iwp)
    return Decimal(str(rows[0]["earned_pct"])) if rows else Decimal(0)


def traveler_gate(world: World, traveler_id: str) -> str:
    sql = "SELECT gate_inspections_json AS g FROM cur_route_traveler WHERE id = :t"
    return str(json_of(world.one(sql, t=traveler_id)["g"])["client-hold"])


def upload_photo(api: Api, submission: str) -> str:
    """The photo of the pour as an upload on the submission; the id of its file."""
    data = png_bytes()
    ticket = {"scope": SCOPE, "record_id": submission, "filename": "pour.png"}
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


def record_pour(world: World, work_id: str) -> None:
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
    file_id = upload_photo(pn, submission)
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
            "WHERE r.title = 'Pre-pour hold' AND r.status = 'Published' AND r.scope = :s",
            s=SCOPE,
        )
        if checklist is None:
            spec = fixture("quality", "checklists", "pre-pour-hold.yaml")
            body = {k: spec[k] for k in ("title", "discipline", "questions")}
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
        record_pour(world, work.id)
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


def credit(world: World) -> str:
    work = world.work()
    mo = world.api("mokafor")
    pour = steps_of(world, work.key)["pour"]
    if pour["state"] != "confirmed":
        check(pour["state"] == "done", f"run clause 5 first: the pour is {pour['state']}")
        got = earned(world, work.iwp_id)
        check(
            got == 50, f"BLOCKED: the stored figure is {got}, expected 50 before the pour confirm"
        )
        ok("earned 50: the unconfirmed pour moved nothing")
        status, history = mo.get(f"/records/{work.id}/history")
        check(status == 200, f"the history answered {status}")
        seen = [
            e["event_id"]
            for e in history
            if e["event_type"] == "Step.Recorded"
            and e["payload"]["step_key"] == "pour"
            and e["payload"]["attempt"] == pour["attempt"]
        ]
        check(bool(seen), "no Step.Recorded event for the pour")
        mo.ok("ConfirmStep", traveler_id=work.id, step_key="pour", attempt=pour["attempt"],
              seen_fact_event_ids=seen)  # fmt: skip
    got = earned(world, work.iwp_id)
    check(got == 90, f"BLOCKED: the stored figure is {got}, expected 90 after the pour confirm")
    n = world.scalar(
        "SELECT COUNT(*) AS n FROM events "
        "WHERE stream_id = :i AND event_type = 'IWP.ProgressRecorded'",
        i=work.iwp_id,
    )
    check(int(n) >= 2, f"the IWP has {n} IWP.ProgressRecorded events")
    ok(f"earned 90 after the pour; {n} IWP.ProgressRecorded events")
    return "earned 50 after the confirmed steps, 90 after the pour; unconfirmed work moved nothing"


@contextmanager
def classes(world: World) -> Iterator[None]:
    """The class table (Q9 a): ``restricted`` for the first seeded traveler's item, ``internal`` for
    every other scope item; the source is patched in for the block, the table dropped after."""
    secret = os.environ["P2_RT1_SECRET_ITEM"]
    source = ConfidentialSource(
        record_types=frozenset({"awp.ScopeItem"}),
        table=CLASS_TABLE,
        id_column="id",
        class_column="cls",
    )
    with world.backend(False) as uow:
        conn = uow.conn()
        conn.execute(text(f"DROP TABLE IF EXISTS {CLASS_TABLE}"))
        conn.execute(text(f"CREATE TABLE {CLASS_TABLE} (id TEXT PRIMARY KEY, cls TEXT NOT NULL)"))
        for row in conn.execute(text("SELECT id FROM cur_awp_scope_item")).all():
            cls = "restricted" if row.id == secret else "internal"
            conn.execute(
                text(f"INSERT INTO {CLASS_TABLE} (id, cls) VALUES (:i, :c)"),
                {"i": row.id, "c": cls},
            )
    try:
        with mock.patch.object(
            cf, "confidential_sources", lambda: [*confidential_sources(), source]
        ):
            yield
    finally:
        with world.backend(False) as uow:
            uow.conn().execute(text(f"DROP TABLE IF EXISTS {CLASS_TABLE}"))


def hidden(world: World) -> str:
    work = world.work()
    target = world.one(
        "SELECT t.id AS id, r.key AS key, t.subject_id AS item FROM cur_route_traveler t "
        "JOIN cur_core_record r ON r.id = t.id WHERE r.scope = :s AND t.id != :w ORDER BY r.key",
        s=SCOPE, w=work.id,
    )  # fmt: skip
    key, tid = str(target["key"]), str(target["id"])
    gone = re.sub(r"\d+$", "9999", work.key)
    akey = assignment_key(world, tid, "formwork")
    check(akey is not None, "the first seeded traveler has no assignment")
    assert akey is not None
    agone = re.sub(r"\d+$", "9999", akey)
    code = issue_code(world, tid)
    nonsense = "2" * len(code)
    os.environ["TL_WEB"] = "on"
    os.environ["P2_RT1_SECRET_ITEM"] = str(target["item"])
    target_db = as_target(os.environ["TL_DB"])
    tokens = Path(os.environ["P2_RT1_WORKDIR"]) / "hidden-tokens.json"
    cli_env = {
        "TL_ENV": "dev",
        "TL_DB": str(target_db),
        "TL_SESSION_FILE": str(tokens.parent / "hidden-session.json"),
    }

    def reader(who: str) -> TestClient:
        client = TestClient(app, raise_server_exceptions=False)
        _, token = sessions.sign_in(world.backend, username=who, password=world.password)
        client.headers.update({"Authorization": f"Bearer {token}"})
        return client

    def pair(client: TestClient, path: str, a: str, b: str) -> tuple[Any, Any]:
        return client.get(path.format(a)), client.get(path.format(b))

    def alike(got: Any, want: Any, a: str, b: str, what: str) -> None:
        check(
            got.status_code == want.status_code, f"{what}: {got.status_code} vs {want.status_code}"
        )
        check(
            normal(got.content).replace(a, b) == normal(want.content), f"{what}: the bodies differ"
        )

    with classes(world), mock.patch.dict(os.environ, cli_env):
        settings = ApiSettings(db_path=target_db, tokens_path=tokens)
        app = create_app(world.backend, settings=settings, tokens=TokenStore(tokens))
        pn, mo = reader("pnair"), reader("mokafor")
        for path, a, b in (
            (f"/projects/{PROJECT}/travelers/{{}}", key, gone),
            (f"/projects/{PROJECT}/assignments/{{}}", akey, agone),
        ):
            alike(*pair(pn, path, a, b), a, b, path)
            check(mo.get(path.format(a)).status_code == 200, f"the controller reads {path}")
        ok("JSON: the hidden traveler and assignment answer as missing ones; the controller reads")
        listed = pn.get(f"/projects/{PROJECT}/travelers").json()
        full = mo.get(f"/projects/{PROJECT}/travelers").json()
        check(
            key not in json.dumps(listed) and key in json.dumps(full), "the list shows the traveler"
        )
        check(listed["total"] == full["total"] - 1, f"total {listed['total']} vs {full['total']}")
        ok("the list and its total leave the hidden traveler out")
        web = TestClient(app, raise_server_exceptions=False)
        body = {"username": "pnair", "password": world.password}
        signed = web.post(
            "/web/sign-in",
            data=body,
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        check(
            signed.status_code == 303, f"the in-process web sign-in answered {signed.status_code}"
        )
        for path, a, b in (
            (f"/web/p/{PROJECT}/travelers/{{}}", key, gone),
            (f"/web/p/{PROJECT}/assignments/{{}}", akey, agone),
            ("/web/q/{}", code, nonsense),
        ):
            alike(*pair(web, path, a, b), a, b, path)
        ok("web: the traveler, assignment and QR card answer as missing ones")
        feed = pn.get("/feed", params={"scope": SCOPE, "limit": 200})
        check(feed.status_code == 200, f"the feed answered {feed.status_code}")
        check(key not in feed.text and tid not in feed.text, "the feed names the hidden traveler")
        ok("the feed has no line of the hidden traveler")
        runner = CliRunner()
        sess = sessions.sign_in(world.backend, username="pnair", password=world.password)
        session.save(session.StoredSession(
            target=session.db_target(target_db), username="pnair", actor=sess[0].actor,
            expires_at=session.expires_at_from(sessions.SESSION_TTL), token=sess[1],
        ))  # fmt: skip

        def show(k: str) -> Any:
            args = [
                "--db",
                str(target_db),
                "traveler",
                "show",
                k,
                "--project",
                PROJECT,
                "--actor",
                "user:pnair",
            ]
            return runner.invoke(cli_app, args)

        h, m = show(key), show(gone)
        check(
            h.exit_code == m.exit_code == 1 and h.stdout == m.stdout,
            f"CLI: {h.exit_code} {m.exit_code}",
        )
        check(h.stderr.replace(key, gone) == m.stderr, f"CLI: {h.stderr!r} vs {m.stderr!r}")
        ok("CLI: tl traveler show prints for the hidden key what it prints for the missing key")
    return "hidden equals missing on JSON, web, card, feed and CLI; the controller still reads it"


CLAUSES: dict[str, Callable[[World], str]] = {
    "hold": hold,
    "confirm": confirm,
    "credit": credit,
    "hidden": hidden,
}
