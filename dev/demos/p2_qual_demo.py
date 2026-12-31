"""Driver for dev/demos/P2-QUAL.sh: the nine clauses of the quality issues demo (P2-QUAL Q4).

``p2_qual_demo.py <mode>``; the modes run in the order of the clauses and hand ids to each other
in a JSON file of the work directory. Each mode prints ``ok <what>`` lines and a final
``RESULT <line>``; a miss prints ``FAIL`` and exits 1.

The work record of the demo is a drawing (a ``documents.Document``): of the records an issue may be
raised against it is the one with a class of its own, so clause 9 can restrict it by command.

The people: ``lhartmann`` and ``hsato`` (the two controllers: quality and route), ``cbrooks`` (the
user; route superuser too, so that he holds ``route.step.confirm`` and no sign-off word),
``pnair`` (quality superuser only: the sign-off words and not the route word), ``gwhitfield``
(read only), ``ipetrov`` (document controller) and the agent ``triage``.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_mod3_demo import check, miss, ok  # noqa: E402
from p2_rt1_demo_b import upload_photo  # noqa: E402
from p2_rt1_world import Api  # noqa: E402
from p2_rt1_world import World as ServedWorld  # noqa: E402
from tl_adapters.backend import open_backend  # noqa: E402
from tl_adapters.db import as_target  # noqa: E402
from tl_core.util import new_ulid  # noqa: E402

PROJECT = "P200"
SCOPE = f"project:{PROJECT}"
PACKAGE = "co.acme.quality-routes"
PACKAGE_FILE = (
    Path(__file__).resolve().parents[2]
    / "schema"
    / "fixtures"
    / "packages"
    / f"{PACKAGE}@1.0.0.yaml"
)
ADMIN, FIRST, SECOND, USER = "mokafor", "lhartmann", "hsato", "cbrooks"
WORD_ONLY, READ_ONLY, DC, AGENT = "pnair", "gwhitfield", "ipetrov", "triage"
REGISTER = f"/projects/{PROJECT}/registers/issues"
ACTS = (
    "RecordIssueStep",
    "SignIssueStep",
    "RefuseIssueStep",
    "ReopenIssueStep",
    "WaiveIssueStep",
)
MSG_DOER = "the person who did a step may not confirm it"
MSG_SIGN = "this step needs a sign-off word you do not hold"
MSG_LINKED = "this step waits for a linked record to be closed"
MSG_BEFORE = "the steps before this one are not signed yet: Correction (correct)"
MSG_BESIDE = "raise it against the issue itself"
MSG_NEEDS_STEP = (
    "this change needs the step Client concurrence (client-concurrence): a controller adds it "
    "first (Reopen step)"
)
MSG_AGENT_WRITE = "agents propose record changes through MCP (P0-I6 D4); a human accepts them"
MSG_CHANGED = "the form changed since it was recorded; refuse the step and have it recorded again"
ANSWERS: dict[str, dict[str, Any]] = {
    "ncr-disposition": {"disposition": "Repair", "technical_reason": "Weld undercut 2 mm"},
    "ncr-concurrence": {"answered_by": "R. Client", "answered_on": "2026-12-01", "concurs": "yes"},
    "ncr-correction": {"work_done": "Ground out and welded", "done_on": "2026-12-02"},
    "ncr-verify": {"accepted": "yes", "basis": "Visual and dye penetrant"},
    "car-root-cause": {"method": "5-why", "cause": "Welding current set too high"},
    "car-actions": {
        "actions": "Lock the current setting",
        "responsible": "Welding foreman",
        "planned_on": "2026-12-03",
        "check_on": "2026-12-04",
    },
    "car-effectiveness": {"effective": "yes", "basis": "Ten welds inspected"},
}


class World(ServedWorld):
    """``ServedWorld`` of P2-RT1 with this demo's settings, the CLI of each person and the state
    the clauses hand on."""

    def __init__(self) -> None:
        self.backend = open_backend(as_target(os.environ["TL_DB"]))
        self.url = os.environ["TL_DEMO_URL"]
        self.password = os.environ["P2_QUAL_PASSWORD"]
        self.workdir = Path(os.environ["P2_QUAL_WORKDIR"])
        self._apis: dict[str, Api] = {}
        self._state = self.workdir / "state.json"

    def get(self, name: str) -> str:
        found = json.loads(self._state.read_text()) if self._state.exists() else {}
        check(name in found, f"run the earlier clauses first ({name})")
        return str(found[name])

    def put(self, **values: str) -> None:
        found = json.loads(self._state.read_text()) if self._state.exists() else {}
        self._state.write_text(json.dumps({**found, **values}))

    def tl(self, who: str, *args: str) -> tuple[int, str]:
        """``tl`` with that person's session: the exit code and stdout followed by stderr."""
        env = {**os.environ, "TL_SESSION_FILE": str(self.workdir / f"session-{who}.json")}
        done = subprocess.run(
            ["tl", *args], env=env, capture_output=True, text=True, timeout=300, check=False
        )
        err = "\n".join(x for x in done.stderr.splitlines() if "UV_NATIVE_TLS" not in x)
        return done.returncode, done.stdout + err

    def tl_ok(self, who: str, *args: str) -> str:
        code, said = self.tl(who, *args)
        check(code == 0, f"tl {' '.join(args)} exited {code}: {said[-600:]}")
        return said

    def key(self, record_id: str) -> str:
        return str(self.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record_id))

    def issue(self, record_id: str) -> dict[str, Any]:
        return self.one("SELECT * FROM cur_quality_issue WHERE id = :i", i=record_id)


# --- shared steps ---------------------------------------------------------------------------------


def traveler_of(world: World, issue: str, who: str = FIRST) -> dict[str, Any]:
    key = world.key(str(world.issue(issue)["traveler_id"]))
    status, body = world.api(who).get(f"/projects/{PROJECT}/travelers/{key}")
    check(status == 200, f"the traveler {key} answered {status}")
    return body


def step_states(world: World, issue: str) -> dict[str, str]:
    return {s["step_key"]: s["state"] for s in traveler_of(world, issue)["steps"]}


def send_form(world: World, who: str, code: str, issue: str) -> str:
    """``who`` sends the published form of that code about the issue; its id."""
    template = world.one(
        "SELECT t.id AS id FROM cur_forms_template t JOIN cur_core_record r ON r.id = t.id "
        "WHERE t.form_code = :c AND r.status = 'Published'",
        c=code,
    )["id"]
    answers = [{"q": q, "value": v, "note": None} for q, v in ANSWERS[code].items()]
    sent = world.api(who).ok("SubmitForm", template_id=template, subject_id=issue, answers=answers)
    return str(sent["stream_id"])


def record(world: World, who: str, issue: str, step: str, form: str | None = None) -> str | None:
    sent = None if form is None else send_form(world, who, form, issue)
    world.api(who).ok("RecordIssueStep", issue=issue, step=step)
    return sent


def offers(world: World, who: str, issue: str) -> dict[str, dict[str, Any]]:
    status, body = world.api(who).get(f"/records/{issue}/actions")
    check(status == 200, f"the actions of the issue for {who}: {status}")
    return {a["command"]: a for a in body["actions"]}


def sign(world: World, who: str, issue: str, step: str) -> None:
    """Sign with what the offer carries: the step and the version that was read."""
    offer = offers(world, who, issue).get("SignIssueStep")
    check(offer is not None, f"{who} is offered no SignIssueStep for {step}")
    assert offer is not None
    # one step can be signed at a time here: a step that names ``sign`` is offered only when every
    # step before it is signed or waived (D20), and each step is signed as soon as it is recorded
    check(offer["carries"].get("step") == step, f"the sign offer carries {offer['carries']}")
    check(any(f"({step})" in line for line in offer["shows"]), f"the sign offer shows no {step}")
    version = int(offer["carries"]["traveler_version"])
    world.api(who).ok("SignIssueStep", issue=issue, step=step, traveler_version=version)


def refusal(world: World, who: str, command: str, want: str, **fields: Any) -> str:
    """``command`` is refused with ``want`` in the answer and nothing is written."""
    events = world.events()
    status, got = world.api(who).command(command, **fields)
    said = str(got.get("message")) if isinstance(got, dict) else str(got)
    check(status in (403, 409, 422) and want in said, f"{who} {command}: {status} {said}")
    check(world.events() == events, f"the refused {command} wrote events")
    return said


def raise_cli(world: World, who: str, *args: str) -> str:
    """``tl quality raise`` as ``who``; the id of the issue."""
    said = world.tl_ok(who, "quality", "raise", "--project", PROJECT, *args)
    found = re.search(r"raise (\S+)\s+version", said)
    if found is None:
        miss(f"raise printed {said}")
    return str(
        world.scalar(
            "SELECT id FROM cur_core_record WHERE key = :k AND scope = :s", k=found[1], s=SCOPE
        )
    )


def walk_car(world: World, car: str) -> None:
    """The five steps of a CAR. A traveler completes when every step is signed or waived, so each
    record is signed by the second controller."""
    for who, step, form in (
        (FIRST, "root-cause", "car-root-cause"),
        (FIRST, "actions", "car-actions"),
        (USER, "actions-done", None),
        (FIRST, "effectiveness", "car-effectiveness"),
        (FIRST, "close", None),
    ):
        record(world, who, car, step, form)
        sign(world, SECOND, car, step)


# --- clause 1 -------------------------------------------------------------------------------------


def publish(world: World) -> str:
    author, admin = world.api(FIRST), world.api(ADMIN)
    content = PACKAGE_FILE.read_text(encoding="utf-8")
    drafted = author.ok("DraftSchemaPackage", scope="company", content=content)
    package = str(drafted["stream_id"])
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
    forms = world.scalar(
        "SELECT COUNT(*) FROM cur_forms_template t JOIN cur_core_record r ON r.id = t.id "
        "WHERE r.status = 'Published'"
    )
    check(forms == 7, f"{forms} forms are published, not 7")
    doc = yaml.safe_load(
        world.scalar(
            "SELECT content FROM cur_schemareg_schema_package WHERE package = :n", n=PACKAGE
        )
    )
    routes = sorted(route["id"] for route in doc["routes"])
    check(routes == ["issue-car", "issue-ncr"], f"the published routes are {routes}")
    return f"{PACKAGE}@1.0.0 published and adopted by P200 with its 2 routes and 7 forms"


# --- clause 2 -------------------------------------------------------------------------------------


def raise_ncr(world: World) -> str:
    made = world.api(FIRST).ok(
        "RegisterDocument", number="P200-DWG-0001", title="Spool drawing of the reactor feed line"
    )
    work = str(made["stream_id"])
    ncr = raise_cli(
        world,
        USER,
        "--issue-type", "ncr", "--title", "Undercut on the feed line weld", "--severity", "major",
        "--about-id", world.key(work),
    )  # fmt: skip
    key = world.key(ncr)
    row = world.issue(ncr)
    check(re.fullmatch(r"P200-NCR-\d{4}", key) is not None, f"the key is {key}")
    check((row["about_id"], row["subject_id"]) == (work, work), "it is not raised against the work")
    check((row["issue_status"], row["stage"]) == ("Open", "disposition"), f"it is {row['stage']}")
    detail = traveler_of(world, ncr)
    check(detail["row"]["route_id"] == "issue-ncr", f"the route is {detail['row']}")
    states = step_states(world, ncr)
    check(states["disposition"] == "ready", f"the steps are {states}")
    check("client-concurrence" in states, "a major NCR has no client concurrence")
    shown = json.loads(
        world.tl_ok(USER, "quality", "show-issues", key, "--project", PROJECT, "--json")
    )
    check(shown["row"]["stage"] == "disposition", f"show says stage {shown['row']['stage']}")
    world.put(work=work, ncr=ncr)
    return (
        f"{key} raised by {USER} against {world.key(work)} with tl: traveler "
        f"{world.key(str(row['traveler_id']))} on issue-ncr, stage disposition"
    )


# --- clause 3 -------------------------------------------------------------------------------------


def disposition(world: World) -> str:
    ncr = world.get("ncr")
    form = record(world, FIRST, ncr, "disposition", "ncr-disposition")
    assert form is not None
    ok(f"3. {FIRST} sends ncr-disposition and records the step")
    refusal(world, FIRST, "SignIssueStep", MSG_DOER, issue=ncr, step="disposition")
    ok(f"3. refused: {FIRST} did the step and may not sign it ({MSG_DOER})")
    refusal(world, USER, "SignIssueStep", MSG_SIGN, issue=ncr, step="disposition")
    refusal(
        world,
        WORD_ONLY,
        "SignIssueStep",
        "the controller access word for route",
        issue=ncr,
        step="disposition",
    )
    ok(
        f"3. refused: {USER} (route word, no sign-off word) and {WORD_ONLY} (sign-off word, no "
        "route word) may not sign"
    )
    said = refusal(
        world, SECOND, "SignIssueStep", "to sign, read what follows", issue=ncr, step="disposition"
    )
    for part in ("recorded by Lena Hartmann at ", '"Weld undercut 2 mm"', "traveler_version "):
        check(part in said, f"the answer without a version lacks {part!r}: {said}")
    ok("3. refused without a version: the answer holds the record, the form and traveler_version")
    read = offers(world, SECOND, ncr)["SignIssueStep"]["carries"]
    check(f"traveler_version {read['traveler_version']}" in said, "the offer carries another one")

    world.api(ADMIN).ok("VoidFormSubmission", submission_id=form, reason="wrong disposition form")
    refusal(
        world,
        SECOND,
        "SignIssueStep",
        MSG_CHANGED,
        issue=ncr,
        step="disposition",
        traveler_version=int(read["traveler_version"]),
    )
    check("SignIssueStep" not in offers(world, SECOND, ncr), "a voided form is still offered")
    ok("3. refused after the form was voided, with the version read before; not offered")

    world.api(SECOND).ok(
        "RefuseIssueStep", issue=ncr, step="disposition", reason="The form was voided"
    )
    record(world, FIRST, ncr, "disposition", "ncr-disposition")
    sign(world, SECOND, ncr, "disposition")
    check(step_states(world, ncr)["disposition"] == "confirmed", "the disposition is not signed")
    ok(f"3. recorded again with a new form; {SECOND} signs with what the offer carries")

    record(world, FIRST, ncr, "client-concurrence", "ncr-concurrence")
    sign(world, SECOND, ncr, "client-concurrence")
    check(world.issue(ncr)["stage"] == "correct", f"the stage is {world.issue(ncr)['stage']}")
    ok(f"3. client concurrence recorded by {FIRST}, signed by {SECOND}; the stage is correct")
    return "the disposition signed by a second controller after 4 refusals; concurrence signed"


# --- clause 4 -------------------------------------------------------------------------------------


class Inputs(HTMLParser):
    """The hidden inputs of a page and its text."""

    def __init__(self, page: str) -> None:
        super().__init__()
        self.hidden: dict[str, str] = {}
        self.said: list[str] = []
        self.marks: list[tuple[str, str]] = []
        self.feed(page)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: v or "" for k, v in attrs}
        if tag == "input" and a.get("type") == "hidden":
            self.hidden[a["name"]] = a.get("value", "")
        if tag == "button":
            self.said.append("<button>")

    def handle_data(self, data: str) -> None:
        self.said.append(data)

    @property
    def text(self) -> str:
        return " ".join(" ".join(self.said).split())


def web_act(world: World, who: str, issue: str, command: str) -> tuple[Inputs, Callable[..., None]]:
    """The web form of the act on the issue page, and the press of its button."""
    web = world.web(who)
    url = f"/web/p/{PROJECT}/records/{issue}/do/{command}"
    status, body = web.get(f"{url}/form")
    check(status == 200, f"the {command} form for {who}: {status}")
    page = Inputs(body.decode("utf-8"))

    def press(**typed: str) -> None:
        fields = {**page.hidden, **typed}
        token = fields.pop("csrf")
        status, _, got = web.post(url, list(fields.items()), {"X-CSRF-Token": token})
        check(status == 200, f"{command} from the web: {status} {got[:400]!r}")

    return page, press


def correct(world: World) -> str:
    ncr = world.get("ncr")
    photo = upload_photo(world.api(USER), ncr)
    send_form(world, USER, "ncr-correction", ncr)
    page, press = web_act(world, USER, ncr, "RecordIssueStep")
    check(page.hidden.get("step") == "correct", f"the form carries {page.hidden.get('step')}")
    check("traveler_version" in page.hidden, "the record form carries no version")
    press()
    fact = world.one(
        "SELECT payload FROM events WHERE stream_id = :t AND event_type = 'Step.Recorded' "
        "ORDER BY seq DESC LIMIT 1",
        t=str(world.issue(ncr)["traveler_id"]),
    )["payload"]
    fact = json.loads(fact) if isinstance(fact, str) else fact
    check(fact["evidence"]["file_ids"] == [photo], f"the evidence is {fact['evidence']}")
    check(step_states(world, ncr)["correct"] == "done", "the correction is not done")
    ok(f"4. {USER} records the correction on the web form of the issue; its photo is the evidence")

    record(world, FIRST, ncr, "verify", "ncr-verify")
    ok(f"4. {FIRST} records the verification over the API")
    refusal(world, SECOND, "SignIssueStep", MSG_BEFORE, issue=ncr, step="verify")
    ok(f"4. refused: verify is not signed before correct ({MSG_BEFORE})")
    sign(world, SECOND, ncr, "correct")
    page, press = web_act(world, SECOND, ncr, "SignIssueStep")
    shown = page.text
    for part in ("recorded by Lena Hartmann", "Is the corrected work accepted?: yes"):
        check(part in shown, f"the sign page lacks {part!r}")
    check(
        shown.index("Is the corrected work accepted?") < shown.rindex("<button>"),
        "the answers do not stand before the button",
    )
    check("(correct)" not in shown, "the page still shows the signed correction")
    check(page.hidden.get("step") == "verify", f"the page carries {page.hidden}")
    check("traveler_version" in page.hidden, f"the page carries {page.hidden}")
    press()
    check(step_states(world, ncr)["verify"] == "confirmed", "the verification is not signed")
    check(world.issue(ncr)["stage"] == "close", f"the stage is {world.issue(ncr)['stage']}")
    ok(f"4. {SECOND} reads the form's answers above the button and signs verify on the web")
    return "correction with a photo recorded on the web and signed; verification signed on the web"


# --- clause 5 -------------------------------------------------------------------------------------


def car(world: World) -> str:
    ncr = world.get("ncr")
    child = raise_cli(
        world,
        FIRST,
        "--issue-type", "car", "--title", "Stop the undercut recurring", "--severity", "minor",
        "--about-id", world.key(ncr),
    )  # fmt: skip
    ok(f"5. {world.key(child)} raised against {world.key(ncr)}")
    refusal(
        world, FIRST, "RaiseIssue", MSG_BESIDE, issue_type="car", title="Beside",
        severity="minor", about_id=str(world.issue(ncr)["traveler_id"]),
    )  # fmt: skip
    ok(f"5. refused: a CAR raised against the NCR's traveler ({MSG_BESIDE})")
    refusal(world, FIRST, "RecordIssueStep", MSG_LINKED, issue=ncr, step="close")
    offered = offers(world, FIRST, ncr)
    check(not {"RecordIssueStep", "SignIssueStep", "WaiveIssueStep"} & set(offered), str(offered))
    ok(f"5. close of the NCR is refused and not offered: {MSG_LINKED}")
    walk_car(world, child)
    row = world.issue(child)
    check(row["issue_status"] == "Closed", f"the CAR is {row['issue_status']}")
    ok("5. the CAR walked: root cause, actions, done, effectiveness and close signed; Closed")
    record(world, FIRST, ncr, "close")
    check(world.issue(ncr)["issue_status"] == "Open", "one person closed the NCR")
    sign(world, SECOND, ncr, "close")
    row = world.issue(ncr)
    check(row["issue_status"] == "Closed" and row["closed_on"], f"the NCR is {row['issue_status']}")
    check(traveler_of(world, ncr)["row"]["state"] == "Complete", "the traveler is not done")
    world.put(car=child)
    return f"close waited for {world.key(child)}; CAR Closed, then the NCR Closed by two people"


# --- clause 6 -------------------------------------------------------------------------------------


def second(world: World) -> str:
    title = ("--issue-type", "ncr", "--severity", "minor", "--title", "Paint damage on a support")
    ncr = raise_cli(world, USER, *title)
    refusal(world, FIRST, "EditIssue", MSG_NEEDS_STEP, issue=ncr, severity="major")
    ok(f"6. refused: the minor NCR edited to major ({MSG_NEEDS_STEP})")
    record(world, FIRST, ncr, "disposition", "ncr-disposition")
    world.api(SECOND).ok(
        "RefuseIssueStep", issue=ncr, step="disposition", reason="Say what is repaired"
    )
    check(step_states(world, ncr)["disposition"] == "ready", "the refusal left the step done")
    record(world, FIRST, ncr, "disposition", "ncr-disposition")
    sign(world, SECOND, ncr, "disposition")
    world.api(SECOND).ok("ReopenIssueStep", issue=ncr, step="disposition")
    found = {s["step_key"]: s for s in traveler_of(world, ncr)["steps"]}["disposition"]
    check((found["state"], found["attempt"]) == ("ready", 3), f"reopened: {found}")
    ok("6. disposition refused, recorded again, signed and reopened (attempt 3)")
    for step in ("disposition", "correct", "verify"):
        world.api(SECOND).ok("WaiveIssueStep", issue=ncr, step=step, reason="Touch-up only")
    child = raise_cli(
        world,
        FIRST,
        "--issue-type", "car", "--title", "Protect painted supports", "--severity", "minor",
        "--about-id", world.key(ncr),
    )  # fmt: skip
    refusal(world, FIRST, "RecordIssueStep", MSG_LINKED, issue=ncr, step="close")
    world.api(FIRST).ok("VoidIssue", issue=child, reason="Not a recurring cause")
    row = world.issue(child)
    check(row["issue_status"] == "Void", f"the CAR is {row['issue_status']}")
    record(world, FIRST, ncr, "close")
    ok(f"6. {world.key(child)} held close; voided with a reason, close is recorded")
    world.api(SECOND).ok("VoidIssue", issue=ncr, reason="Raised in error")
    row = world.issue(ncr)
    check(row["issue_status"] == "Void", f"the NCR is {row['issue_status']}")
    state = traveler_of(world, ncr)["row"]["state"]
    check(state == "Void", f"its traveler is {state}")
    refusal(
        world, SECOND, "SignIssueStep", "only an open issue can be changed", issue=ncr, step="close"
    )
    world.put(second=ncr, voided_car=child)
    return f"the void of the CAR released {world.key(ncr)}; VoidIssue voided it and its traveler"


# --- clause 7 -------------------------------------------------------------------------------------


def register_rows(world: World) -> str:
    def open_issue(kind: str, title: str, due: str) -> str:
        args = ("--issue-type", kind, "--severity", "minor", "--title", title, "--due-on", due)
        return raise_cli(world, USER, *args)

    # raised in the other order than they fall due
    plain = open_issue("ncr", "Missing handrail clip", "2027-01-31")
    late = open_issue("car", "Check the clip schedule", "2026-01-31")

    def listed(*verb: str) -> list[dict[str, Any]]:
        said = world.tl_ok(USER, "quality", *verb, "--project", PROJECT)
        found = json.loads(said.splitlines()[0])
        check(found["total"] == len(found["rows"]), f"{verb}: not all rows are shown")
        return list(found["rows"])

    def exported(*more: str) -> list[dict[str, Any]]:
        said = world.tl_ok(
            USER, "quality", "export-issues", "--project", PROJECT, "--format", "jsonl", *more
        )
        return [json.loads(line) for line in said.splitlines() if line.startswith("{")]

    every = listed("list-issues", "--all-columns", "--json")
    opened = listed("open-issues", "--all-columns", "--json")

    for name, rows, export in (
        ("list", every, exported()),
        ("open", opened, exported("--list", "open")),
    ):
        check(bool(rows and export), f"{name}: no rows")
        # whole rows: the command line prints the columns alone, as the export does
        check(rows == export, f"{name} and its export differ")
    all_keys = {r["key"] for r in every}
    want = {world.key(str(r["id"])) for r in world.rows("SELECT id FROM cur_quality_issue")}
    check(all_keys == want, f"the register holds {sorted(all_keys)}, the ledger {sorted(want)}")
    open_keys = [r["key"] for r in opened]
    check(
        open_keys == [world.key(late), world.key(plain)],
        f"open holds {open_keys}, not the two open issues by due date",
    )
    check(
        open_keys == [r["key"] for r in opened if r["issue_status"] == "Open"]
        and {r["key"] for r in every if r["issue_status"] == "Open"} == set(open_keys),
        "open is not the Open issues of the register",
    )
    return (
        f"the register and its export hold the same {len(every)} rows; list open and its export "
        f"the same {len(opened)} Open ones"
    )


# --- clause 8 -------------------------------------------------------------------------------------


def agent_session(calls: list[tuple[str, dict[str, Any]]]) -> tuple[list[str], list[Any]]:
    """One MCP session of the agent on the stdio server: the tool names, and for each call
    ``(failed, structured result, text)``."""
    from mcp import Client, StdioServerParameters

    env = {
        "TL_AGENT_TOKEN": os.environ["P2_QUAL_AGENT_TOKEN"],
        **{k: os.environ[k] for k in ("TL_DB", "TL_ENV", "TL_OBJECT_ROOT", "TL_SCHEMA_DIR")},
        "PATH": os.environ.get("PATH", ""),
    }
    params = StdioServerParameters(command=sys.executable, args=["-m", "tl_mcp"], env=env)

    async def session() -> tuple[list[str], list[Any]]:
        async with Client(params) as mcp:
            names = [t.name for t in (await mcp.list_tools()).tools]
            done: list[Any] = []
            for tool, arguments in calls:
                result = await mcp.call_tool(tool, arguments)
                said = " ".join(getattr(block, "text", "") for block in result.content)
                done.append((result.is_error, result.structured_content, said))
            return names, done

    return asyncio.run(session())


def agent_call(tool: str, arguments: dict[str, Any]) -> Any:
    return agent_session([(tool, arguments)])[1][0]


def agent_api(world: World) -> Api:
    return Api(world.url, os.environ["P2_QUAL_AGENT_TOKEN"])


def act_fields(command: str, issue: str, step: str) -> dict[str, Any]:
    fields: dict[str, Any] = {"issue": issue, "step": step}
    if command in ("RefuseIssueStep", "WaiveIssueStep"):
        fields["reason"] = "x"
    return fields


def agent(world: World) -> str:
    tools = agent_session([])[0]
    found = [t for t in tools if "issue" in t.lower() or "step" in t.lower()]
    # the second is for travelers of tags and scope items; that it finds no issue's is shown below
    check(
        found == ["propose_issue", "propose_step_record"],
        f"the agent's issue and step tools are {found}",
    )
    events = world.events()
    before = world.scalar("SELECT COUNT(*) FROM cur_quality_issue")
    failed, got, said = agent_call(
        "propose_issue",
        {
            "project": PROJECT,
            "issue_type": "ncr",
            "title": "Gasket face scratched",
            "severity": "minor",
        },
    )
    check(not failed, f"propose_issue: {said}")
    made = got["proposal"]
    check(made["status"] == "pending", f"the proposal is {made['status']}")
    check(world.scalar("SELECT COUNT(*) FROM cur_quality_issue") == before, "it raised at once")
    check(world.events() > events, "the proposal was not written")
    ok("8. the agent's propose_issue files a pending proposal; no issue is raised")
    status, done = world.api(USER).raw(
        "POST", f"/proposals/{made['proposal_id']}/accept", b"{}", "application/json"
    )
    check(status == 200 and done["status"] == "accepted", f"accept: {status} {done}")
    row = world.one(
        "SELECT i.id AS id, i.raised_by AS who, i.issue_status AS s FROM cur_quality_issue i "
        "JOIN cur_core_record r ON r.id = i.id WHERE r.title = :t",
        t="Gasket face scratched",
    )
    check((row["who"], row["s"]) == (f"user:{USER}", "Open"), f"raised as {row}")
    ok(f"8. {USER} accepts it: {world.key(str(row['id']))} is Open, raised by {USER}")
    api = agent_api(world)
    events = world.events()
    for command in ACTS:
        status, got = api.command(command, **act_fields(command, str(row["id"]), "disposition"))
        check(
            status == 403
            and got.get("error") == "agent_must_propose"
            and got.get("message") == MSG_AGENT_WRITE,
            f"the agent's {command}: {status} {got}",
        )
    check(world.events() == events, "an agent's step command wrote events")
    ok("8. the five step commands answer the agent 403 agent_must_propose with its message")
    traveler = world.one(
        "SELECT id FROM cur_route_traveler WHERE subject_id = :i", i=str(row["id"])
    )["id"]
    key = world.key(str(traveler))
    never = f"{key[:-4]}9999"
    said_of = []
    for one in (key, never):
        failed, _, said = agent_call(
            "propose_step_record",
            {"project": PROJECT, "traveler_key": one, "step_key": "disposition"},
        )
        check(failed, f"propose_step_record took {one}")
        said_of.append(said.replace(one, "KEY"))
    check(said_of[0] == said_of[1], f"the traveler of the issue shows: {said_of}")
    check(world.events() == events, "a refused propose_step_record wrote events")
    ok("8. propose_step_record answers for the issue's traveler as for one that was never made")
    world.put(proposed=str(row["id"]))
    return "the agent proposed, a person accepted; no tool and no command lets it act on a step"


# --- clause 9 -------------------------------------------------------------------------------------

Answer = tuple[int, str]


def normal(text: str) -> str:
    """A page without what differs from request to request."""
    text = re.sub(r'(<meta name="csrf-token" content=")[^"]*', r"\1", text)
    text = re.sub(r'(name="csrf" value=")[^"]*', r"\1", text)
    text = re.sub(r'("request_id":\s*")[^"]*', r"\1", text)
    return re.sub(r'(name="idempotency_key" value=")[^"]*', r"\1", text)


@dataclass
class Surface:
    """One way to ask about a record: ``ask(value)`` with an id or a key. ``never`` is a value of
    the same shape that was never made. ``tool`` names the MCP tool of an MCP surface."""

    name: str
    who: str
    ask: Callable[[str], Answer]
    hidden: str
    never: str
    tool: str | None = None

    def alike(self) -> bool:
        got, none = self.ask(self.hidden), self.ask(self.never)
        return got == (none[0], none[1].replace(self.never, self.hidden))


def alike(surfaces: list[Surface]) -> list[Surface]:
    """Those that answer the record as the never-made value; a few are asked at a time (reads
    and refused commands only)."""
    with ThreadPoolExecutor(max_workers=4) as pool:
        said = list(pool.map(Surface.alike, surfaces))
    return [s for s, same in zip(surfaces, said, strict=True) if same]


class Doors:
    def __init__(self, world: World) -> None:
        self.world = world
        self.web = world.web(READ_ONLY)
        self._mcp: dict[str, Answer] = {}
        for who in (READ_ONLY, SECOND):
            world.api(who)  # signed in before the threads ask

    def api(self, who: str) -> Api:
        return agent_api(self.world) if who == AGENT else self.world.api(who)

    def get(self, who: str, path: str, **query: Any) -> Answer:
        status, body = self.api(who).get(path, **query)
        return status, normal(json.dumps(body) if not isinstance(body, str) else body)

    def command(self, who: str, name: str, **fields: Any) -> Answer:
        status, body = self.api(who).command(name, **fields)
        return status, normal(json.dumps(body))

    def page(self, who: str, path: str) -> Answer:
        check(who == READ_ONLY, "only the read-only person has a browser here")
        status, data = self.web.get(path)
        return status, normal(data.decode("utf-8", "replace"))

    def cli(self, who: str, *args: str) -> Answer:
        return self.world.tl(who, *args)

    def prime(self, calls: list[tuple[str, dict[str, Any]]]) -> None:
        """Ask the agent's MCP server all of these in one session."""
        for (tool, arguments), done in zip(calls, agent_session(calls)[1], strict=True):
            failed, got, said = done
            answer = (int(failed), said if failed else json.dumps(got, sort_keys=True))
            self._mcp[json.dumps([tool, arguments], sort_keys=True)] = answer

    def mcp(self, tool: str, arguments: dict[str, Any]) -> Answer:
        return self._mcp[json.dumps([tool, arguments], sort_keys=True)]


def record_surfaces(doors: Doors, world: World, records: dict[str, str]) -> list[Surface]:
    """Every read of each record, by id and by key, for the read-only person and the agent, and
    ``tl qr label`` for the person. No card is produced: an issue has none."""
    out: list[Surface] = []
    scope = {"scope": SCOPE}

    def add(
        name: str,
        who: str,
        ask: Callable[[str], Answer],
        hidden: str,
        never: str,
        tool: str | None = None,
    ) -> None:
        out.append(Surface(name, who, ask, hidden, never, tool))

    for label, record_id in records.items():
        key = world.key(record_id)
        never_id = new_ulid()
        never_key = re.sub(r"\d+$", lambda m: "9" * len(m[0]), key)
        check(never_key != key, f"no never-made key for {key}")
        for who in (READ_ONLY, AGENT):
            for suffix in ("", "/history", "/links", "/trace", "/files", "/activity", "/thread",
                           "/actions"):  # fmt: skip
                extra = scope if suffix == "/files" else {}
                add(
                    f"{who}: GET /records/{{id}}{suffix} ({label})",
                    who,
                    lambda v, w=who, s=suffix, q=extra: doors.get(w, f"/records/{v}{s}", **q),
                    record_id,
                    never_id,
                )
            add(
                f"{who}: GET /records/lookup ({label})",
                who,
                lambda v, w=who: doors.get(w, "/records/lookup", scope=SCOPE, key=v),
                key,
                never_key,
            )
            if "traveler" in label:
                add(
                    f"{who}: GET travelers/{{key}} ({label})",
                    who,
                    lambda v, w=who: doors.get(w, f"/projects/{PROJECT}/travelers/{v}"),
                    key,
                    never_key,
                )
            else:
                add(
                    f"{who}: GET travelers?subject_key ({label})",
                    who,
                    lambda v, w=who: doors.get(w, f"/projects/{PROJECT}/travelers", subject_key=v),
                    key,
                    never_key,
                )
                add(
                    f"{who}: GET register record ({label})",
                    who,
                    lambda v, w=who: doors.get(w, f"{REGISTER}/records/{v}"),
                    key,
                    never_key,
                )
        add(
            f"web record page ({label})",
            READ_ONLY,
            lambda v: doors.page(READ_ONLY, f"/web/p/{PROJECT}/records/{v}"),
            record_id,
            never_id,
        )
        if "traveler" in label:
            add(
                f"web traveler page ({label})",
                READ_ONLY,
                lambda v: doors.page(READ_ONLY, f"/web/p/{PROJECT}/travelers/{v}"),
                key,
                never_key,
            )
            add(
                f"tl traveler show ({label})",
                READ_ONLY,
                lambda v: doors.cli(READ_ONLY, "traveler", "show", v, "--project", PROJECT),
                key,
                never_key,
            )
        else:
            add(
                f"web register panel ({label})",
                READ_ONLY,
                lambda v: doors.page(READ_ONLY, f"/web/p/{PROJECT}/registers/issues/panel/{v}"),
                key,
                never_key,
            )
            add(
                f"tl quality show-issues ({label})",
                READ_ONLY,
                lambda v: doors.cli(READ_ONLY, "quality", "show-issues", v, "--project", PROJECT),
                key,
                never_key,
            )
        label_file = str(world.workdir / f"label-{key}.html")
        add(
            f"tl qr label ({label})",
            READ_ONLY,
            lambda v, out_file=label_file: doors.cli(
                READ_ONLY, "qr", "label", v, "--project", PROJECT, "-o", out_file, "--force"
            ),
            key,
            never_key,
        )
        for tool in ("get_record", "get_links"):
            add(
                f"MCP {tool} ({label})",
                AGENT,
                lambda v, t=tool: doors.mcp(t, {"record": v}),
                record_id,
                never_id,
                tool,
            )
    return out


SEARCH: tuple[str, dict[str, Any]] = (
    "search_records",
    {"scope": SCOPE, "q": "type:quality.Issue"},
)


def mcp_calls(surfaces: list[Surface]) -> list[tuple[str, dict[str, Any]]]:
    asked = [(s.tool, v) for s in surfaces if s.tool is not None for v in (s.hidden, s.never)]
    return [(tool, {"record": value}) for tool, value in asked] + [SEARCH]


def lists(doors: Doors) -> dict[str, Callable[[], Answer]]:
    """The surfaces that list: each must name the records before the restriction and not after."""
    out: dict[str, Callable[[], Answer]] = {}
    for who in (READ_ONLY, AGENT):
        out[f"{who}: GET the register"] = lambda w=who: doors.get(w, REGISTER)
        out[f"{who}: GET the register, list open"] = lambda w=who: doors.get(
            w, REGISTER, **{"list": "open"}
        )
        for fmt in ("csv", "jsonl"):
            out[f"{who}: GET the export ({fmt})"] = lambda w=who, f=fmt: doors.get(
                w, f"{REGISTER}/export", format=f
            )
        out[f"{who}: GET travelers"] = lambda w=who: doors.get(
            w, f"/projects/{PROJECT}/travelers", limit=500
        )
        out[f"{who}: GET /records"] = lambda w=who: doors.get(
            w, "/records", scope=SCOPE, record_type="quality.Issue", limit=200
        )
    out["web register page"] = lambda: doors.page(READ_ONLY, f"/web/p/{PROJECT}/registers/issues")
    out["web register export"] = lambda: doors.page(
        READ_ONLY, f"/web/p/{PROJECT}/registers/issues/export?format=csv"
    )
    for verb in ("list-issues", "open-issues", "export-issues"):
        out[f"tl quality {verb}"] = lambda v=verb: doors.cli(
            READ_ONLY, "quality", v, "--project", PROJECT
        )
    out["tl traveler ls"] = lambda: doors.cli(READ_ONLY, "traveler", "ls", "--project", PROJECT)
    out["MCP search_records"] = lambda: doors.mcp(*SEARCH)
    return out


# What answers a record, before the restriction, as it answers a never-made value, and why. The
# control of clause 9 is that this table is exact: every other door must tell the records apart and
# every other list must name one, or the comparison after the restriction would prove nothing.
ISSUE_LABELS = ("closed NCR", "closed CAR", "open NCR", "open CAR")
TRAVELER_LABELS = tuple(f"traveler of the {label}" for label in ISSUE_LABELS)
ALL_LABELS = ISSUE_LABELS + TRAVELER_LABELS
#: Only the closed NCR has a file (the photo of its correction).
FILELESS = tuple(label for label in ALL_LABELS if label != "closed NCR")
NO_TRAVELER = (404, "no traveler")  # to an agent the traveler of an issue is a missing one
NO_REGISTER = (403, "this register is not open to agents")
NO_ISSUE_TRAVELERS = (200, '"total": 0')  # the traveler log leaves out the travelers of issues
NO_FILES = (200, "[]")  # a record without files lists none, as a never-made id does

#: door -> (the records it is silent about, the status and text of that answer)
SILENT_DOORS: dict[str, tuple[tuple[str, ...], tuple[int, str]]] = {
    f"{READ_ONLY}: GET /records/{{id}}/files": (FILELESS, NO_FILES),
    f"{AGENT}: GET /records/{{id}}/files": (FILELESS, NO_FILES),
    f"{READ_ONLY}: GET travelers?subject_key": (ISSUE_LABELS, NO_ISSUE_TRAVELERS),
    f"{AGENT}: GET travelers?subject_key": (ISSUE_LABELS, NO_ISSUE_TRAVELERS),
    f"{AGENT}: GET travelers/{{key}}": (TRAVELER_LABELS, NO_TRAVELER),
    f"{AGENT}: GET register record": (ISSUE_LABELS, NO_REGISTER),
    f"{AGENT}: GET /records/{{id}}/activity": (
        ALL_LABELS,
        (403, "activity.read is not open to agents"),
    ),
}
#: list -> the status and text of the answer that names no issue
SILENT_LISTS: dict[str, tuple[int, str]] = {
    f"{READ_ONLY}: GET travelers": NO_ISSUE_TRAVELERS,
    "tl traveler ls": (0, "travelers: 0"),
    f"{AGENT}: GET the register": NO_REGISTER,
    f"{AGENT}: GET the register, list open": NO_REGISTER,
    f"{AGENT}: GET the export (csv)": NO_REGISTER,
    f"{AGENT}: GET the export (jsonl)": NO_REGISTER,
    f"{AGENT}: GET travelers": NO_ISSUE_TRAVELERS,
}


def check_silent(surfaces: list[Surface]) -> int:
    """The surfaces that do not tell the records apart are exactly those of ``SILENT_DOORS``, each
    with the answer named there; how many."""
    expected: dict[str, tuple[int, str]] = {}
    for s in surfaces:
        door, label = re.fullmatch(r"(.*?) \((.*)\)", s.name).groups()  # type: ignore[union-attr]
        labels, answer = SILENT_DOORS.get(door, ((), (0, "")))
        if label in labels:
            expected[s.name] = answer
    found = {s.name for s in alike(surfaces)}
    check(
        not found - set(expected), f"do not tell the records apart: {sorted(found - set(expected))}"
    )
    check(not set(expected) - found, f"listed as silent, but tell: {sorted(set(expected) - found)}")
    for s in surfaces:
        if s.name in expected:
            status, body = s.ask(s.hidden)
            want, text = expected[s.name]
            check(status == want and text in body, f"{s.name}: {status} {body[:200]}")
    return len(expected)


def check_lists(listing: dict[str, Callable[[], Answer]], named: set[str], before: bool) -> None:
    """Each list succeeds, or is refused exactly as ``SILENT_LISTS`` says. Before the restriction
    every other list names an issue; after it none does."""
    unknown = set(SILENT_LISTS) - set(listing)
    check(not unknown, f"no such lists: {sorted(unknown)}")
    for name, ask in listing.items():
        status, body = ask()
        ok_status = 0 if name.startswith(("tl ", "MCP ")) else 200
        want, text = SILENT_LISTS.get(name, (ok_status, ""))
        check(status == want, f"{name}: status {status}, not {want}: {body[:200]}")
        if name in SILENT_LISTS:
            # the empty answers of a log that leaves issues out stay as they were
            check(text in body, f"{name}: the answer lacks {text!r}: {body[:200]}")
        found = sorted(v for v in named if v in body)
        if before and name not in SILENT_LISTS:
            check(bool(found), f"{name} names no issue before the restriction")
        else:
            when = "before" if before else "after"
            check(not found, f"LEAK {name} {when} the restriction: names {found[:4]}")


def step_surfaces(doors: Doors, issue: str) -> list[Surface]:
    out: list[Surface] = []
    for who in (READ_ONLY, SECOND, AGENT):
        for command in ACTS:
            out.append(
                Surface(
                    f"{who}: {command}",
                    who,
                    lambda v, w=who, c=command: doors.command(
                        w, c, **act_fields(c, v, "disposition")
                    ),
                    issue,
                    new_ulid(),
                )
            )
    return out


def hidden(world: World) -> str:
    work = world.get("work")
    closed, closed_car = world.get("ncr"), world.get("car")
    title = ("--issue-type", "ncr", "--severity", "major", "--title", "Porosity in the root run")
    live = raise_cli(world, USER, *title, "--about-id", world.key(work))
    child = raise_cli(
        world,
        FIRST,
        "--issue-type", "car", "--title", "Purge procedure", "--severity", "minor",
        "--about-id", world.key(live),
    )  # fmt: skip
    record(world, FIRST, live, "disposition", "ncr-disposition")
    issues = {"closed NCR": closed, "closed CAR": closed_car, "open NCR": live, "open CAR": child}
    records = dict(issues)
    for label, record_id in issues.items():
        records[f"traveler of the {label}"] = str(world.issue(record_id)["traveler_id"])
    doors = Doors(world)
    surfaces = record_surfaces(doors, world, records)
    listing = lists(doors)
    named = {v for i in records.values() for v in (i, world.key(i))}

    events = world.events()
    doors.prime(mcp_calls(surfaces))
    quiet = check_silent(surfaces)
    check_lists(listing, named, before=True)
    ok(
        f"9. before the restriction {len(surfaces) - quiet} of {len(surfaces)} reads and "
        f"{len(listing) - len(SILENT_LISTS)} of {len(listing)} lists tell the records apart; the "
        f"other {quiet} and {len(SILENT_LISTS)} are exactly those listed, each with its answer"
    )
    # before the restriction only a command that is refused may be asked: the controller's
    # commands could write, so the step commands are asked afterwards alone
    check(world.events() == events, "a read wrote events")

    world.api(DC).ok(
        "SetDocumentConfidentiality",
        stream_id=work,
        confidentiality="restricted",
        reason="demo clause 9",
    )
    ok(f"9. {DC} sets {world.key(work)} restricted")

    doors = Doors(world)
    surfaces = record_surfaces_again(surfaces, doors, world, records)
    steps = step_surfaces(doors, live)
    events = world.events()
    doors.prime(mcp_calls(surfaces))
    asked = [*surfaces, *steps]
    same = {s.name for s in alike(asked)}
    leaks = [s.name for s in asked if s.name not in same]
    for name in leaks:
        print(f"LEAK {name}", file=sys.stderr, flush=True)
    check(not leaks, f"{len(leaks)} surfaces tell a restricted issue from one never made")
    listing = lists(doors)
    check_lists(listing, named, before=False)
    check(world.events() == events, "a compared command wrote events")
    ok(
        f"9. {len(surfaces)} reads, {len(steps)} step commands: hidden equals "
        f"never-made; {len(listing)} lists succeed or are refused as before and name none of them"
    )
    for s in [s for s in steps if s.who == SECOND]:
        status, body = s.ask(s.hidden)
        check(status == 404, f"{s.name}: {status} {body[:200]}")
    ok(f"9. the five step commands answer {SECOND}, a controller who may not read it, 404")

    refused = []
    for value in (world.key(work), "P200-DWG-9999"):
        failed, _, said = agent_call(
            "propose_issue",
            {
                "project": PROJECT,
                "issue_type": "ncr",
                "title": "x",
                "severity": "minor",
                "about_key": value,
            },
        )
        check(failed, f"propose_issue about {value} was accepted")
        refused.append(said.replace(value, "X"))
    check(refused[0] == refused[1], f"propose_issue tells them apart: {refused}")
    check("no record with that key" in refused[0], f"propose_issue says {refused[0]}")
    check(world.events() == events, "a refused proposal wrote events")
    ok("9. propose_issue answers one text for the restricted drawing and a never-made one")
    for who in (DC, ADMIN):
        status, _ = world.api(who).get(f"/records/{live}")
        check(status == 200, f"{who} no longer reads the open NCR: {status}")
    ok(f"9. {DC} and {ADMIN} still read the open NCR")
    return (
        f"{world.key(work)} restricted: its NCRs, CARs and travelers answer the read-only person "
        f"and the agent as never-made ids on API, CLI, web and MCP"
    )


def record_surfaces_again(
    before: list[Surface], doors: Doors, world: World, records: dict[str, str]
) -> list[Surface]:
    """The same table over fresh sessions: the never-made values are those asked before."""
    again = record_surfaces(doors, world, records)
    check([s.name for s in again] == [s.name for s in before], "the table changed")
    return [replace(s, never=o.never) for s, o in zip(again, before, strict=True)]


MODES: dict[str, Callable[[World], str]] = {
    "publish": publish,
    "raise": raise_ncr,
    "disposition": disposition,
    "correct": correct,
    "car": car,
    "second": second,
    "register": register_rows,
    "agent": agent,
    "hidden": hidden,
}


def main(argv: list[str]) -> int:
    if len(argv) != 1 or argv[0] not in MODES:
        print(f"usage: p2_qual_demo.py {'|'.join(MODES)}", file=sys.stderr)
        return 2
    world = World()
    try:
        print(f"RESULT {MODES[argv[0]](world)}", flush=True)
    finally:
        world.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
