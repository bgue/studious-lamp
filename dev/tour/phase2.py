"""The Phase 2 tour: the wave 2 to 4 terminal screens on the full demo project P200.

    uv run python dev/tour/phase2.py [--out docs/reports/tour/phase-2]
    just tour phase2 [/tmp/phase2-tour]

Same method as `wave1.py` (see `tourkit.py`): a fresh SQLite ledger in a temporary directory, the
real TUI driven headless, the frozen clock, and the leak check on every plain screenshot. The
project is built once by the demo project generator (`seed_demo_project` from `wave1`); no
network, no Postgres. It writes twenty-eight SVGs. Every actor is written ``user:<name>``: a bare
name resolves to no account, so a screen that checks a read word (constraints, requisitions, work
orders, punch, scaffolds, the toolcrib) refuses it:

    01-iwps          the IWP register                          user:lhartmann
    02-constraints   the constraints                           user:gwhitfield (viewer, all modules)
    03-readiness     the readiness checks of one IWP          user:lhartmann
    04-lookahead     the look-ahead (weekly step 1)           user:lhartmann
    05-release       the release step (weekly step 3)         user:lhartmann
    06-commitments   the commitments of the open week         user:lhartmann
    07-progress      the progress of the IWPs in field work   user:lhartmann
    08-requisitions  the requisitions                          user:treyes
    08b-requisition-fulfilment  one material requisition, lines all short  user:treyes
    09-work-orders   the work order backlog                    user:treyes
    10-punch         the punch list                            user:hsato
    11-schedule      the schedules                            user:lhartmann
    12-packages      the packages                             user:lhartmann
    13-scaffolds     the scaffold register                     user:lhartmann
    14-scaffold-record  one scaffold with its inspections      user:lhartmann
    15-toolcrib      the toolcrib TC1 at the crib     user:treyes
    16-inspections   the inspection log                       user:hsato
    17-inspection    one Done inspection, with failed questions user:hsato (P200-INS-0009)
    18-permits       the permit register                      user:ipetrov
    19-permit        one Active permit, with its gas tests    user:ipetrov (P200-PTW-0001)
    20-forms-log    the form submissions log                   user:cbrooks
    21-form-submission  one accepted form, each answer in words  user:cbrooks (P200-PUC-0002)
    22-form-runner  the runner, mid-fill (question 3 of 7)     user:cbrooks (toolbox talk)
    23-intake-log   the Intake log (not made: no intake item exists yet, see the report)
    24-report-form-submissions  tl report form-submissions, CLI  user:cbrooks
    25-certified-certify  tl certified certify, ls  user:ipetrov (controller), user:lhartmann
    26-certified-read  tl certified show, activities, relationships  user:lhartmann
    27-models-cli    tl model register, add-revision, scope, list, show  user:lhartmann
    28-fragment-grammar  the tlf:1 parser on accepted and refused vectors (a library call)

The forms shots (20 to 22, 24) are P200's own generator section (`dev/seed/demo_project/forms.py`).
The shots 25 to 28 are transcripts, not screens: 25 and 26 run `tl certified` on the four published
snapshots the generator already built for MAIN (shot 11), as the document controller, who holds the
word `schedule.certify`; 27 runs `tl model` as the project engineer; 28 calls the fragment parser
of `tl_core.locators` on vectors read from `docs/reference/viewer-contract/fragment-vectors.json`.
The viewer pane, the preferences page, the web photo upload and the RFI create form are web
pages and have no shot yet.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:  # `dev` is not an installed package
    sys.path.append(str(REPO))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.append(str(Path(__file__).resolve().parent))

import tourkit as tk  # noqa: E402
from textual.pilot import Pilot  # noqa: E402
from tourkit import Workspace  # noqa: E402

from dev.seed.demo_project.world import PROJECT_ID as PROJECT  # noqa: E402
from dev.tour.wave1 import seed_demo_project  # noqa: E402

DEFAULT_OUT = REPO / "docs/reports/tour/phase-2"
TODAY = datetime(2026, 11, 6, 9, 0, 0, tzinfo=UTC)  # the project calendar's "today"
AWP = "lhartmann"  # the project engineer: awp (IWPs, readiness, weekly cycle), schedules, packages
IWP = "P200-IWP-CIV-0001"  # an IWP number from the 01-iwps shot
STORES = "treyes"  # the materials coordinator: requisitions, work orders, the toolcrib
SCAFFOLD = "P200-SCF-0001"  # the one scaffold of the demo project (scaffold section, T11a)
MATERIAL_REQ = "P200-REQ-MAT-0001"  # an Approved material requisition; the seed issues no stock
CRIB = "TC1"  # the toolcrib of P200
INSPECTION = "P200-INS-0009"  # a Done inspection with a failed question (the generator is fixed)
PERMIT = "P200-PTW-0001"  # an Active permit with three gas tests (the generator is fixed)
FILLER = "cbrooks"  # a foreman who fills forms: the forms log, the runner, the report
FORM_SUBMISSION = "P200-PUC-0002"  # an Accepted pre-use check (the generator's fixed position 5)
TOOLBOX_TALK = "Toolbox talk"  # the title: the number depends on what the seed publishes before it
CERTIFIER = "ipetrov"  # the document controller: holds schedule.certify through the role
SCHEDULE = "MAIN"  # the schedule of P200 (four published snapshots, shot 11)
MODELLER = AWP  # a plain `user` holds models.register; retiring a model needs the controller word
FRAGMENT_VECTORS = REPO / "docs/reference/viewer-contract/fragment-vectors.json"


async def _open(pilot: Pilot[Any], app: Any, make: Callable[[Any], Any], what: str) -> None:
    """Wait for the shell, push the screen on the app's client and wait for its rows."""
    await tk.until(pilot, lambda: len(app.query("RecordGrid")) > 0, "the shell")
    app.push_screen(make(app.client))
    await tk.until(pilot, lambda: len(app.screen.rows) > 0, what, timeout=60.0)
    await tk.settle(pilot, 3)


def scenario(
    ws: Workspace,
    name: str,
    title: str,
    actor: str,
    make: Callable[[Any], Any],
    what: str,
    *needles: str,
    technical: bool = False,
) -> None:
    """One screen of the tour: open it as ``actor`` and save the shot once ``needles`` show."""
    from tl_tui.main import build_app

    app = build_app(ws.db, PROJECT, live=False, actor=actor)

    async def run_it(pilot: Pilot[Any]) -> None:
        await _open(pilot, app, make, what)
        tk.shot_tui(ws, app, name, title, *needles, technical=technical)

    tk.run_tui(ws, app, run_it)


def record(
    ws: Workspace,
    name: str,
    title: str,
    actor: str,
    make: Callable[[Any], Any],
    what: str,
    *needles: str,
) -> None:
    """One record screen of the tour (a modal with no rows): push it on the app's client and save
    the shot once ``needles`` show. The record's key is pinned, as the log's keys are fixed."""
    from tl_tui.main import build_app

    app = build_app(ws.db, PROJECT, live=False, actor=actor)

    async def run_it(pilot: Pilot[Any]) -> None:
        await tk.until(pilot, lambda: len(app.query("RecordGrid")) > 0, "the shell")
        app.push_screen(make(app.client))
        await tk.until(pilot, lambda: all(n in tk.screen_text(app) for n in needles), what)
        await tk.settle(pilot, 3)
        tk.shot_tui(ws, app, name, title, *needles)

    tk.run_tui(ws, app, run_it)


def scaffold_record(ws: Workspace) -> None:
    """14: one scaffold opened on its record (the register's Enter does the same push)."""
    from tl_tui.main import build_app
    from tl_tui.widgets.scaffold_register import ScaffoldScreen

    app = build_app(ws.db, PROJECT, live=False, actor=f"user:{AWP}")

    async def run_it(pilot: Pilot[Any]) -> None:
        await tk.until(pilot, lambda: len(app.query("RecordGrid")) > 0, "the shell")
        app.push_screen(ScaffoldScreen(app.client, PROJECT, SCAFFOLD))
        await tk.until(pilot, lambda: "Inspections" in tk.screen_text(app), "the scaffold record")
        tk.shot_tui(
            ws,
            app,
            "14-scaffold-record",
            "One scaffold of P200 with its inspections",
            SCAFFOLD,
            "Inspections",
        )

    tk.run_tui(ws, app, run_it)


def toolcrib(ws: Workspace) -> None:
    """15: the toolcrib screen (a modal, so no ``rows``) at TC1, before any issue or return."""
    from tl_tui.main import build_app
    from tl_tui.widgets.toolcrib_screen import ToolcribScreen

    app = build_app(ws.db, PROJECT, live=False, actor=f"user:{STORES}")

    async def run_it(pilot: Pilot[Any]) -> None:
        await tk.until(pilot, lambda: len(app.query("RecordGrid")) > 0, "the shell")
        app.push_screen(ToolcribScreen(app.client, PROJECT, f"user:{STORES}", CRIB))
        await tk.until(pilot, lambda: len(app.screen.query("#tc-line")) > 0, "the toolcrib line")
        # before any issue or return: no done text, so no lot id on the screen
        tk.shot_tui(ws, app, "15-toolcrib", f"The toolcrib {CRIB} of P200", CRIB)

    tk.run_tui(ws, app, run_it)


def forms_log(ws: Workspace) -> None:
    """20: the form submissions log of P200 (the default view: submissions)."""
    from tl_tui.widgets.forms_log import FormsLogScreen

    scenario(
        ws,
        "20-forms-log",
        "The form submissions of P200: each form with its number and state",
        f"user:{FILLER}",
        lambda c: FormsLogScreen(c, PROJECT),
        "the form submissions",
        FORM_SUBMISSION,
        "Accepted",
    )


def form_submission(ws: Workspace) -> None:
    """21: one accepted submission in full, each question in words with its answer."""
    from tl_tui.widgets.forms_log import FormSubmissionScreen

    record(
        ws,
        "21-form-submission",
        "One form of P200: an accepted pre-use check, each question with its answer",
        f"user:{FILLER}",
        lambda c: FormSubmissionScreen(c, PROJECT, FORM_SUBMISSION),
        "the form submission",
        FORM_SUBMISSION,
        "Accepted",
    )


def form_runner(ws: Workspace) -> None:
    """22: the runner of the toolbox talk, opened from the templates view (key 2, then f), with
    two answers given and question 3 of 7 showing. Nothing is sent: the shot is not a write."""
    from textual.widgets import DataTable, Input
    from tl_tui.main import build_app
    from tl_tui.widgets.forms_log import FormRunnerScreen, FormsLogScreen

    app: Any = build_app(ws.db, PROJECT, live=False, actor=f"user:{FILLER}")

    async def run_it(pilot: Pilot[Any]) -> None:
        await tk.until(pilot, lambda: len(app.query("RecordGrid")) > 0, "the shell")
        app.push_screen(FormsLogScreen(app.client, PROJECT))
        await tk.until(pilot, lambda: len(app.screen.rows) > 0, "the form submissions")
        await pilot.press("2")
        # the list is longer than the screen: wait for its count, not for the row
        await tk.until(pilot, lambda: "form templates" in tk.screen_text(app), "the templates")
        table = app.screen.query_one("#log-table", DataTable)
        table.move_cursor(row=row_index(table, TOOLBOX_TALK))
        await tk.settle(pilot, 3)
        await pilot.press("f")
        await tk.until(pilot, lambda: isinstance(app.screen, FormRunnerScreen), "the runner")
        await tk.until(pilot, lambda: "Question 1 of" in tk.screen_text(app), "question 1")
        for value in ("Working at height", "2026-11-06"):
            field = app.screen.query_one("#fr-input", Input)
            field.value = value
            await pilot.press("enter")
            await tk.settle(pilot, 3)
        await tk.until(pilot, lambda: "Question 3 of" in tk.screen_text(app), "question 3")
        tk.shot_tui(
            ws,
            app,
            "22-form-runner",
            "The runner of the toolbox talk, mid-fill: question 3 of 7, two answers given",
            "Question 3 of 7",
            "Led by",
        )

    tk.run_tui(ws, app, run_it)


def row_index(table: Any, text: str) -> int:
    """The index of the row of ``table`` that shows ``text`` in some cell."""
    for index in range(table.row_count):
        if any(text in str(cell) for cell in table.get_row_at(index)):
            return index
    raise tk.TourFailed(f"no row shows {text!r}")


def report_cli(ws: Workspace) -> None:
    """24: `tl report form-submissions` for the filler, as CSV on the screen."""
    from dev.seed.demo_project.core import PASSWORD

    ws.tl("login", FILLER, "--password-stdin", stdin=PASSWORD + "\n", who=FILLER)
    out = ws.tl("report", "form-submissions", "--project", PROJECT, who=FILLER)
    ws.shot_cli(
        "24-report-form-submissions",
        "tl report form-submissions: one row per submission the signed-in person may read",
        [(f"tl report form-submissions --project {PROJECT}", out)],
    )


def sign_in(ws: Workspace, name: str) -> None:
    """Sign ``name`` in with the demo password; the session file is per person (``who``)."""
    from dev.seed.demo_project.core import PASSWORD

    ws.tl("login", name, "--password-stdin", stdin=PASSWORD + "\n", who=name)


def certified_certify(ws: Workspace) -> None:
    """25: certify published snapshots of MAIN (a refusal for a user, the controller's acts)."""
    sign_in(ws, CERTIFIER)
    sign_in(ws, AWP)
    sh = tk.Shell(ws, "Certify a published schedule snapshot: the controller's act", 118)
    sh.note(f"{SCHEDULE} has four published snapshots (shot 11). The number is the snapshot's.")
    base = ("certified", "certify")
    where = ("--project", PROJECT, "--schedule", SCHEDULE)
    sh.note("lhartmann, a project engineer, may read schedules but not certify one")
    sh.run(*base, "1", *where, "--kind", "baseline", who=AWP, ok=False)
    sh.note("ipetrov, the document controller, certifies the week 1 file as the baseline")
    sh.run(
        *base, "1", *where, "--kind", "baseline", "--note", "Baseline: week 1 file", who=CERTIFIER
    )
    sh.run(*base, "3", *where, "--kind", "update", "--note", "Week 3 update", who=CERTIFIER)
    sh.note("a newer snapshot certified as the same kind takes over; the week 3 one becomes past")
    sh.run(*base, "4", *where, "--kind", "update", "--note", "Week 4 update", who=CERTIFIER)
    sh.note("the same snapshot twice, and a kind that is not on the project's list, are refused")
    sh.run(*base, "4", *where, "--kind", "update", who=CERTIFIER, ok=False)
    sh.run(*base, "2", *where, "--kind", "handover", who=CERTIFIER, ok=False)
    sh.run(
        "certified", "ls", "--project", PROJECT, "--schedule", SCHEDULE, "--status", "all", who=AWP
    )
    sh.save("25-certified-certify")


def certified_read(ws: Workspace) -> None:
    """26: read what was certified: a past certification, a day before the first, the tables."""
    sh = tk.Shell(
        ws, "Read the schedule of record: a header, the activities, the relationships", 118
    )
    project = ("--project", PROJECT)
    sh.note("as of a day before the first certification the answer is none, not an error")
    sh.run("certified", "ls", *project, "--as-of", "2026-11-05", who=AWP)
    sh.note("the week 3 update is past now: its header says which number replaced it")
    sh.run("certified", "show", SCHEDULE, "2", *project, who=AWP)
    sh.note("the rows of the current update, a page at a time (use --all for every page)")
    sh.run("certified", "activities", SCHEDULE, "3", *project, "--limit", "4", who=AWP)
    sh.run("certified", "relationships", SCHEDULE, "3", *project, "--limit", "3", who=AWP)
    sh.save("26-certified-read")


def models_cli(ws: Workspace) -> None:
    """27: register an external and a stored model, add a revision and a scope, list, show."""
    sh = tk.Shell(ws, "Models: register, add a revision and a scope, list and show", 118)
    project = ("--project", PROJECT)
    external = "https://files.example.com/pipe-rack-l2.ifc"
    sh.note("an external model: the platform keeps the address and nothing else")
    out = sh.run(
        "model", "register", "Pipe rack, level 2 (vendor model)", *project,
        "--locator", external, "--note", "First issue", who=MODELLER,
    )  # fmt: skip
    model = out.split()[-1]
    sh.note("a stored model names a document of the project")
    sh.run(
        "model", "register", "Pipe rack general arrangement", *project,
        "--document", "P200-100-GA-0001", who=MODELLER,
    )  # fmt: skip
    sh.note("an address that is not https is refused before anything is written")
    sh.run(
        "model", "register", "Plain http", *project,
        "--locator", external.replace("https", "http"), who=MODELLER, ok=False,
    )  # fmt: skip
    sh.note("a new address of an external model is a new revision; a scope is a named part")
    sh.run(
        "model", "add-revision", model, *project,
        "--locator", external.replace(".ifc", "-v2.ifc"), "--note", "After the clash review",
        who=MODELLER,
    )  # fmt: skip
    sh.run(
        "model", "scope", "add", model, "Level 2 slice", *project,
        "--locator", external.replace(".ifc", "-slice.ifc"), "--link", IWP, who=MODELLER,
    )  # fmt: skip
    sh.run("model", "list", *project, who=MODELLER)
    sh.run("model", "show", model, *project, who=MODELLER)
    sh.note("retiring a model is a controller act")
    sh.run("model", "retire", model, *project, "--reason", "superseded", who=MODELLER, ok=False)
    sh.save("27-models-cli")


def fragment_grammar(ws: Workspace) -> None:
    """28: the tlf:1 parser on vectors of the kit: accepted ones print canonical, refused ones
    carry a reason class inside and the one text outside."""
    import json

    from tl_core.locators.fragment import (
        REFUSAL_TEXT,
        FragmentError,
        parse_fragment,
        print_fragment,
    )

    vectors = json.loads(FRAGMENT_VECTORS.read_text(encoding="utf-8"))
    accept = {v["id"]: v for v in vectors["accept"]}
    refuse = {v["id"]: v for v in vectors["refuse"]}
    sh = tk.Shell(ws, "The fragment grammar tlf:1: the parser on vectors of the kit", 130)
    sh.note("no tl command exists for this: the pure function of tl_core.locators.fragment")
    sh.note("vectors come from docs/reference/viewer-contract/fragment-vectors.json")
    for name in ("ex4", "ex8"):
        text = accept[name]["input"]
        parsed = parse_fragment(text)
        sh.line(f'parse_fragment("{text}")', repr(parsed))
        sh.line("print_fragment(_)", print_fragment(parsed))
        sh.blank()
    for name in ("r-key-order-e-before-s", "r-percent", "r-bad-camera-fov-0"):
        text = refuse[name]["input"]
        try:
            parse_fragment(text)
        except FragmentError as exc:
            reason = exc.reason
            shown = str(exc)
        else:
            raise tk.TourFailed(f"vector {name} was accepted")
        tk.expect(reason == refuse[name]["reason"], f"{name}: reason {reason}")
        tk.expect(shown == REFUSAL_TEXT, f"{name}: the text was {shown!r}")
        sh.line(
            f'parse_fragment("{text}")', f"FragmentError: {shown}  (class {reason}, kept inside)"
        )
    sh.save("28-fragment-grammar")


def shots(ws: Workspace) -> None:
    from tl_tui.widgets.constraint_screen import ConstraintScreen
    from tl_tui.widgets.inspection_log import InspectionLogScreen, InspectionScreen
    from tl_tui.widgets.iwp_register import IwpRegisterScreen
    from tl_tui.widgets.package_log import PackageLogScreen
    from tl_tui.widgets.permit_log import PermitLogScreen, PermitScreen
    from tl_tui.widgets.punch_log import PunchLogScreen
    from tl_tui.widgets.readiness_screen import ReadinessScreen
    from tl_tui.widgets.requisition_register import RequisitionLogScreen, RequisitionScreen
    from tl_tui.widgets.scaffold_register import ScaffoldLogScreen
    from tl_tui.widgets.schedule_screen import ScheduleScreen
    from tl_tui.widgets.weekly_screen import (
        CommitmentsScreen,
        LookAheadScreen,
        ProgressScreen,
        ReleaseScreen,
    )
    from tl_tui.widgets.work_order_backlog import WorkOrderBacklogScreen

    scenario(
        ws,
        "01-iwps",
        "The IWP register of P200: the work packages in their states",
        AWP,
        lambda c: IwpRegisterScreen(c, PROJECT),
        "the IWPs",
        "P200-IWP-CIV-0001",
        "Interim package 01 (CIV)",
    )
    scenario(
        ws,
        "02-constraints",
        "The constraints of P200",
        "user:gwhitfield",
        lambda c: ConstraintScreen(c, PROJECT),
        "the constraints",
        "P200-CON-0001",
        "Scaffold",
    )
    scenario(
        ws,
        "03-readiness",
        "The readiness checks of one IWP of P200",
        AWP,
        lambda c: ReadinessScreen(c, PROJECT, IWP),
        "the readiness checks",
        "Constraints cleared",
        "P200-CON-0001",
    )
    scenario(
        ws,
        "04-lookahead",
        "The look-ahead of P200: the activities of the next weeks",
        AWP,
        lambda c: LookAheadScreen(c, PROJECT),
        "the look-ahead",
        "A1110",
        "Fabricate valves",
    )
    scenario(
        ws,
        "05-release",
        "The release step of P200: the Ready IWPs",
        AWP,
        lambda c: ReleaseScreen(c, PROJECT),
        "the release",
        "P200-IWP-ISL-0001",
        "signoffs 0 of 2",
    )
    scenario(
        ws,
        "06-commitments",
        "The commitments of the open week of P200",
        AWP,
        lambda c: CommitmentsScreen(c, PROJECT),
        "the commitments",
        "2026-W45",
        "nothing committed",
    )
    scenario(
        ws,
        "07-progress",
        "The progress of P200: the IWPs in field work",
        AWP,
        lambda c: ProgressScreen(c, PROJECT),
        "the progress",
        "P200-IWP-INS-0005",
        "Interim package 09 (INS)",
    )
    scenario(
        ws,
        "08-requisitions",
        "The requisitions of P200",
        "user:treyes",
        lambda c: RequisitionLogScreen(c, PROJECT),
        "the requisitions",
        "P200-REQ-GEN-0001",
        "Crane lift for the pipe rack steel",
    )
    record(
        ws,
        "08b-requisition-fulfilment",
        "One material requisition of P200: asked, fulfilled and short on each line",
        f"user:{STORES}",
        lambda c: RequisitionScreen(c, PROJECT, MATERIAL_REQ),
        "the requisition",
        MATERIAL_REQ,
        "Fulfilment",
        "Short",
    )
    scenario(
        ws,
        "09-work-orders",
        "The work order backlog of P200",
        "user:treyes",
        lambda c: WorkOrderBacklogScreen(c, PROJECT),
        "the work orders",
        "P200-WO-0001",
        "Labour",
    )
    scenario(
        ws,
        "10-punch",
        "The punch list of P200",
        "user:hsato",
        lambda c: PunchLogScreen(c, PROJECT),
        "the punch items",
        "P200-PUN-0001",
        "Weld undersize at spool joint",
    )
    scenario(
        ws,
        "11-schedule",
        "The schedules of P200",
        AWP,
        lambda c: ScheduleScreen(c, PROJECT, f"user:{AWP}"),
        "the schedules",
        "MAIN",
        "schedule-week-4.xer",
    )
    scenario(
        ws,
        "12-packages",
        "The packages of P200",
        AWP,
        lambda c: PackageLogScreen(c, PROJECT),
        "the packages",
        "EWP-0101",
        "Pipe rack structural steel",
    )
    scenario(
        ws,
        "13-scaffolds",
        "The scaffold register of P200: the scaffolds in their states",
        f"user:{AWP}",
        lambda c: ScaffoldLogScreen(c, PROJECT),
        "the scaffolds",
        SCAFFOLD,
        "Designed",
    )
    scaffold_record(ws)
    toolcrib(ws)
    scenario(
        ws,
        "16-inspections",
        "The inspection log of P200",
        "user:hsato",
        lambda c: InspectionLogScreen(c, PROJECT),
        "the inspections",
        "P200-INS-0009",
        "Scaffold handover, substation roof",
    )
    record(
        ws,
        "17-inspection",
        "One inspection of P200: a Done inspection with failed questions",
        "user:hsato",
        lambda c: InspectionScreen(c, PROJECT, INSPECTION),
        "the inspection",
        INSPECTION,
        "to be fixed and shown again",
    )
    scenario(
        ws,
        "18-permits",
        "The permit register of P200",
        "user:ipetrov",
        lambda c: PermitLogScreen(c, PROJECT),
        "the permits",
        PERMIT,
        "Hot work",
    )
    record(
        ws,
        "19-permit",
        "One permit of P200: an Active permit with its gas tests",
        "user:ipetrov",
        lambda c: PermitScreen(c, PROJECT, PERMIT),
        "the permit",
        PERMIT,
        "Gas tests",
    )
    forms_log(ws)
    form_submission(ws)
    form_runner(ws)
    report_cli(ws)
    certified_certify(ws)
    certified_read(ws)
    models_cli(ws)
    fragment_grammar(ws)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="The Phase 2 tour: wave 2 to 4 screens on P200.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    out = args.out if args.out.is_absolute() else Path.cwd() / args.out
    for old in out.glob("*.svg"):
        old.unlink()
    ws = Workspace(out)
    try:
        print("building the project P200 with the generator", flush=True)
        seed_demo_project(ws)
        tk.freeze()
        tk.CLOCK.now = TODAY  # the calendar's today; the frozen clock is otherwise 2026-10-12
        print("the shots", flush=True)
        shots(ws)
    except tk.TourFailed as exc:
        print(f"TourFailed: {exc}", file=sys.stderr)
        return 1
    finally:
        ws.close()
    print(f"wrote {len(ws.written)} screenshots to {out}")
    return tk.report_leaks()


if __name__ == "__main__":
    sys.exit(main())
