"""Nothing that serves readers, sends, or stores for sending runs on stale stored subjects
(P2-HSQL-S). ``ENTRIES`` runs each guarded command; ``CLASSES`` says for every ``tl`` command and
``tl-*`` entry point why it is guarded or not, so a new one fails here until someone classes it.
``tl channel relay send`` is tested beside the channel module."""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Callable
from importlib.metadata import entry_points
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import click
import pytest
import tl_cli.lake
import tl_mcp.main
import tl_mcp.server
import tl_tui.main
import typer.main
from sqlalchemy import Connection, text
from tl_adapters.db import DbTarget, open_uow
from tl_api import main as api_main
from tl_api import startup
from tl_cli.main import app
from tl_core.modules import load_modules, use_modules
from typer.testing import CliRunner
from typer.testing import Result as RunResult


def run(target: DbTarget, *args: str) -> RunResult:
    env = {"TL_DB": str(target), "TL_ENV": "dev", "TL_WEBHOOK_ALLOWLIST": "example.net"}
    return CliRunner().invoke(app, list(args), env=env)


def ok(result: RunResult) -> RunResult:
    assert result.exit_code == 0, result.output
    return result


def raise_punch(target: DbTarget) -> None:
    """A punch item raised from a record: the record type with a subject."""
    ok(run(target, "record", "create", "--project", "P1", "--key", "R-1", "--title", "SECRETONE"))
    ok(run(target, "punch", "raise", "--project", "P1", "--subject", "SECRETTWO", "--from", "R-1"))


def empty_table(target: DbTarget) -> int:
    raise_punch(target)
    with open_uow(target) as uow:
        uow.conn().execute(text("DELETE FROM cur_core_subject"))
    return 2


def one_stale_row(target: DbTarget) -> int:
    raise_punch(target)
    with open_uow(target) as uow:
        done = uow.conn().execute(
            text("UPDATE cur_core_subject SET subject_id = NULL WHERE subject_id IS NOT NULL")
        )
        assert done.rowcount == 1
    return 1


def a_type_gained_a_link(target: DbTarget) -> int:
    """Written by a release whose punch items named no subject; read by this one."""
    before = [
        dataclasses.replace(
            spec,
            subjects=tuple(s for s in spec.subjects if s.record_type != "quality.PunchItem"),
        )
        for spec in load_modules()
    ]
    with use_modules(before):
        raise_punch(target)
    return 1


STATES = [empty_table, one_stale_row, a_type_gained_a_link]


@dataclasses.dataclass
class Start:
    code: int
    said: str
    served: bool


@dataclasses.dataclass
class Entry:
    start: Callable[..., Start]
    refused: int  # the exit code of a refusal
    prepare: Callable[[DbTarget, Path], dict[str, str]]  # before the ledger goes stale


def api_server(target: DbTarget, tmp_path: Path, mp: pytest.MonkeyPatch, capsys) -> Start:
    served: list[bool] = []
    fake = SimpleNamespace(started=True, run=lambda: served.append(True))
    mp.setattr(api_main, "started_server", lambda *a: fake)
    mp.setenv("TL_ENV", "dev")
    capsys.readouterr()
    code = api_main.main(["--db", str(target), "--tokens", str(tmp_path / "tokens.json")])
    return Start(code, capsys.readouterr().err, bool(served))


def mcp_server(target: DbTarget, tmp_path: Path, mp: pytest.MonkeyPatch, capsys) -> Start:
    served: list[bool] = []
    fake = SimpleNamespace(run=lambda transport: served.append(True))
    mp.setattr(tl_mcp.server, "build_server", lambda *a, **k: fake)
    mp.setattr(tl_mcp.main, "token_from_env", lambda: "token")
    mp.setattr(tl_mcp.main, "resolve_agent", lambda *a: SimpleNamespace(actor="agent:a"))
    capsys.readouterr()
    code = tl_mcp.main.main(["--db", str(target)])
    return Start(code, capsys.readouterr().err, bool(served))


def nothing(target: DbTarget, tmp_path: Path) -> dict[str, str]:
    return {}


def subscription(target: DbTarget, tmp_path: Path) -> dict[str, str]:
    hook = ("--project", "P1", "--name", "n", "--url", "http://127.0.0.1:9/h")
    added = ok(run(target, "webhook", "add", *hook))
    (found,) = [
        line.removeprefix("subscription ")
        for line in added.stdout.splitlines()
        if line.startswith("subscription ")
    ]
    return {"SUB": found}


HOOK = {
    "name": "send_out",
    "label": "Send",
    "executor": "webhook",
    "executor_config": {"url": "https://nde.example.net/h"},
    "side_effect_class": "external",
}


def action(target: DbTarget, tmp_path: Path) -> dict[str, str]:
    file = tmp_path / "action.json"
    file.write_text(json.dumps(HOOK))
    ok(run(target, "action", "define", "--project", "P1", "--file", str(file)))
    return {}


def command(
    *args: str, prepare: Callable[..., dict[str, str]] = nothing, past: str | None = None
) -> Entry:
    """A ``tl`` command. ``past``: with the made-up name these arguments carry, getting past the
    check ends in this refusal of the command's own."""

    def start(words: dict[str, str], target: DbTarget, tmp_path: Path, mp, capsys) -> Start:
        words = {"LAKE": str(tmp_path / "lake"), **words}
        result = run(target, *[words.get(a, a) for a in args])
        served = result.exit_code == 0 or (past is not None and past in result.stderr)
        code = 0 if served else result.exit_code
        return Start(code, result.stderr, served)

    return Entry(start, 1, prepare)


def screen(how: str) -> Entry:
    """The embedded terminal app: ``tl-tui`` or ``tl tui``; served when a screen would open."""

    def start(words: dict[str, str], target: DbTarget, tmp_path: Path, mp, capsys) -> Start:
        opened: list[bool] = []

        def sign_in(**_: object) -> None:
            opened.append(True)

        def make(**_: object) -> object:
            opened.append(True)
            return SimpleNamespace(client=None, run=lambda: None)

        mp.setattr(tl_tui.main, "sign_in_first", sign_in)
        mp.setattr(tl_tui.main, "make_app", make)
        mp.delenv("TL_REMOTE", raising=False)
        if how == "tl tui":
            result = run(target, "tui")
            return Start(result.exit_code, result.stderr, bool(opened))
        capsys.readouterr()
        try:
            code = tl_tui.main.main(["--db", str(target)])
        except SystemExit as exc:
            code = int(str(exc.code))
        return Start(code, capsys.readouterr().err, bool(opened))

    return Entry(start, 1, nothing)


def server(start: Callable[..., Start]) -> Entry:
    def go(words: dict[str, str], target: DbTarget, tmp_path: Path, mp, capsys) -> Start:
        return start(target, tmp_path, mp, capsys)

    return Entry(go, 2, nothing)


LAKE = ("lake", "--lake-dir", "LAKE")
INVOKE = ("action", "invoke", "send_out", "--project", "P1")
REPLAY = ("webhook", "replay", "SUB", "--from-seq", "1", "--to-seq", "99")
PACK = ("awp", "iwp", "pack", "NOPE", "--project", "P1", "--attach", "--out", "LAKE")
ENTRIES: dict[str, Entry] = {
    "tl-api": server(api_server),
    "tl-mcp": server(mcp_server),
    "tl-tui": screen("tl-tui"),
    "tui": screen("tl tui"),
    "lake sync": command(*LAKE, "sync"),
    "lake sync --watch": command(*LAKE, "sync", "--watch", "--max-runs", "1"),
    "lake rebuild": command(*LAKE, "rebuild", "--yes"),
    "webhook run": command("webhook", "run", "--once"),
    "webhook replay": command(*REPLAY, prepare=subscription),
    "integration serve": command("integration", "serve", "--once"),
    "action invoke": command(*INVOKE, prepare=action),
    "proposal accept": command("proposal", "accept", "NOPE", past="NOPE"),
    "thread reminders": command("thread", "reminders"),
    "awp iwp pack": command(*PACK, past="no IWP NOPE"),
}


@pytest.fixture
def target(new_db: Callable[[], DbTarget]) -> DbTarget:
    db = new_db()
    ok(run(db, "init"))
    return db


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("entry", ENTRIES)
def test_an_entry_refuses_and_starts_after_the_rebuild(
    target: DbTarget,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    entry: str,
    state: Callable[[DbTarget], int],
) -> None:
    found = ENTRIES[entry]
    words = found.prepare(target, tmp_path)
    count = state(target)

    before = found.start(words, target, tmp_path, monkeypatch, capsys)

    assert (before.code, before.served) == (found.refused, False), before.said
    assert f"{count} records differ" in before.said
    assert "projections rebuild --only core_subject" in before.said
    with open_uow(target, readonly=True) as uow:
        ids = [str(r[0]) for r in uow.conn().execute(text("SELECT id FROM cur_core_record"))]
    assert ids and not any(one in before.said for one in [*ids, "SECRET", "R-1"])

    ok(run(target, "projections", "rebuild", "--only", "core_subject"))
    after = found.start(words, target, tmp_path, monkeypatch, capsys)
    assert (after.code, after.served) == (0, True), after.said


@pytest.mark.parametrize("entry", ENTRIES)
def test_a_check_that_fails_in_the_database_is_a_refusal_at_every_entry(
    target: DbTarget,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    entry: str,
) -> None:
    def broken(conn: Connection) -> None:
        conn.execute(text("SELECT 1 FROM no_such_SECRET"))

    found = ENTRIES[entry]
    words = found.prepare(target, tmp_path)
    monkeypatch.setattr(startup, "subject_drift", broken)

    result = found.start(words, target, tmp_path, monkeypatch, capsys)

    assert (result.code, result.served) == (found.refused, False), result.said
    assert "could not be checked" in result.said
    assert "SECRET" not in result.said and "Traceback" not in result.said


@pytest.mark.parametrize("entry", ENTRIES)
def test_a_new_empty_ledger_starts(
    target: DbTarget,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    entry: str,
) -> None:
    found = ENTRIES[entry]
    words = found.prepare(target, tmp_path)
    after = found.start(words, target, tmp_path, monkeypatch, capsys)
    assert (after.code, after.served) == (0, True), after.said


def files_of(folder: Path) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_a_refused_lake_rebuild_leaves_the_old_lake_byte_for_byte(
    target: DbTarget, tmp_path: Path
) -> None:
    lake = tmp_path / "lake"
    words = ("lake", "--lake-dir", str(lake), "rebuild")
    raise_punch(target)
    ok(run(target, *words, "--yes"))
    before = files_of(lake)
    with open_uow(target) as uow:
        uow.conn().execute(text("UPDATE cur_core_subject SET subject_id = NULL"))

    for extra in (["--yes"], []):  # refused before the question about --yes
        result = run(target, *words, *extra)
        assert result.exit_code == 1 and "1 records differ" in result.stderr, result.output
        assert before and files_of(lake) == before

    ok(run(target, "projections", "rebuild", "--only", "core_subject"))
    ok(run(target, *words, "--yes"))


@pytest.mark.parametrize(
    "span",
    [["--from-seq", "1", "--to-seq", "99"], ["--since", "2000-01-01", "--until", "2999-01-01"]],
)
def test_a_webhook_replay_is_refused_and_queues_nothing(target: DbTarget, span: list[str]) -> None:
    hook = ("--project", "P1", "--name", "n", "--url", "http://127.0.0.1:9/h")
    added = ok(run(target, "webhook", "add", *hook))
    (subscription,) = [
        line.removeprefix("subscription ")
        for line in added.stdout.splitlines()
        if line.startswith("subscription ")
    ]
    one_stale_row(target)

    def queued() -> int:
        with open_uow(target, readonly=True) as uow:
            return uow.conn().execute(text("SELECT COUNT(*) FROM wh_delivery")).scalar_one()

    result = run(target, "webhook", "replay", subscription, *span)
    assert result.exit_code == 1 and "1 records differ" in result.stderr, result.output
    assert queued() == 0

    ok(run(target, "projections", "rebuild", "--only", "core_subject"))
    ok(run(target, "webhook", "replay", subscription, *span))
    assert queued() > 0


def test_a_repair_command_is_not_refused_by_the_start_check(target: DbTarget) -> None:
    one_stale_row(target)
    result = run(target, "ledger", "verify")
    assert result.exit_code == 1 and "start again" not in result.output, result.output


def test_a_later_watch_round_on_a_stale_table_stops_the_watch(
    target: DbTarget, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raise_punch(target)
    lake = tmp_path / "lake"
    before: dict[str, bytes] = {}

    def go_stale(_: float) -> None:
        before.update(files_of(lake))
        with open_uow(target) as uow:
            uow.conn().execute(text("DELETE FROM cur_core_subject"))

    monkeypatch.setattr(tl_cli.lake, "_sleep", go_stale)
    result = run(target, "lake", "--lake-dir", str(lake), "sync", "--watch", "--max-runs", "3")

    assert result.exit_code == 1 and "2 records differ" in result.stderr, result.output
    after = files_of(lake)
    assert before and {k: v for k, v in after.items() if not k.endswith(".lock")} == {
        k: v for k, v in before.items() if not k.endswith(".lock")
    }


def test_a_refused_invoke_stores_nothing(target: DbTarget, tmp_path: Path) -> None:
    action(target, tmp_path)
    one_stale_row(target)
    with open_uow(target, readonly=True) as uow:
        key = (
            uow.conn()
            .execute(text("SELECT key FROM cur_core_record WHERE type = 'quality.PunchItem'"))
            .scalar_one()
        )

    def requested() -> int:
        with open_uow(target, readonly=True) as uow:
            sql = "SELECT COUNT(*) FROM events WHERE event_type = 'Action.Requested'"
            return uow.conn().execute(text(sql)).scalar_one()

    result = run(target, *INVOKE, "--target", str(key))
    assert result.exit_code == 1 and str(key) not in result.output, result.output
    assert requested() == 0

    ok(run(target, "projections", "rebuild", "--only", "core_subject"))
    ok(run(target, *INVOKE, "--target", str(key)))
    assert requested() == 1


def test_a_pack_written_to_a_file_only_is_not_guarded(target: DbTarget, tmp_path: Path) -> None:
    one_stale_row(target)
    result = run(
        target, "awp", "iwp", "pack", "NOPE", "--project", "P1", "--out", str(tmp_path / "p.html")
    )
    assert "no IWP NOPE" in result.stderr, result.output


# --- every command and entry point has a class ------------------------------------------------

GUARDED = "guarded"
READS = "reads only, the operator's own ledger"
REPAIR = "repair"
NO_JUDGING = "no judging"

#: (class, reason) -> lines of ``group: verb verb``; ``-`` is the top level.
CLASSES: dict[tuple[str, str], str] = {
    (GUARDED, "serves readers, sends, or stores what a worker or another reader gets"): """
        -: serve tui
        lake: sync rebuild
        webhook: run replay
        integration: serve
        action: invoke
        proposal: accept
        thread: reminders
        channel relay: send
        awp iwp: pack
    """,
    (REPAIR, "what an operator fixes or recovers a ledger with"): """
        -: init restore
        projections: rebuild
        ledger: verify
        admin: bootstrap unlock audit
        admin user: ls show add roles disable enable reset-password
        admin token: ls issue revoke
        admin roles: grant revoke ls effective
        archive: keygen seal verify
        backup: sqlite
        file: reconcile sweep-held
        xer: reconcile
    """,
    (READS, "shows or exports for the person at the keyboard; stores nothing for others"): """
        -: evidence report whoami
        action: ls show invocations
        agent: stopped
        assign: ls show-assignment today list show
        awp: look-ahead report
        awp cwa: ls
        awp cwp: ls show
        awp export: progress
        awp iwp: ls show hash
        awp package: ls
        awp path: show versions
        awp readiness: ls show
        awp roc: ls show
        awp wbs: tree show
        awp week: open ls show ppc reasons
        certified: ls show activities relationships
        channel: bindings status
        checklist: ls show
        comm: ls show assess export
        config: ls get history diff export
        constraint: ls show groups
        corr: ls show domains
        corr class: ls
        corr clause: ls
        corr clearance: ls
        corr clock: ls
        corr party: ls
        corr report: register due clocks
        corr thread: ls show
        cost: snapshots codes show
        cost report: budget uncoded
        delivery: ls show dry-run
        derive: content ls jobs show report rows diff check validate
        derive schema: ls show
        doc: show ls stale diff
        doc rendition: ls
        doc report: register history overdue transmittals stale
        doc rev: ls
        endpoint: ls show
        enrich: ls show
        enricher: ls show
        events: tail
        feed: ls
        file: get ls
        form: ls show drafts my distributions for record
        gastest: ls
        insp: ls show export impact
        intake: ls show
        intake code: ls
        integration: status
        integration app: ls
        isolation: verify ls show export
        lake: status tables query
        lake mart: ls show
        link: list trace
        load: loaders targets ls show
        mat: stock movements report item-projects
        mat mto: list show ls
        mat receipt: list show ls
        model: list show
        model scope: list show
        permit: ls show board export kinds
        proposal: ls show
        pset: get
        punch: ls show
        qr: ls export resolve
        quality: list-issues open-issues show-issues export-issues list-instruments
        quality: due-instruments show-instruments export-instruments
        record: show
        req: ls show
        completions: list show export
        review: ls
        rfi: ls show
        rule: ls show dry-run
        scaffold: list due show export
        schema: hash lint validate adoptions drift conformance crosswalk
        schema package: diff classify impact test ls show
        schema waiver: ls
        sim: status assert
        standards: ls show values
        standards class: ls show
        tag: show ls
        tag report: summary missing violations
        techreg: list reconfiguration show export
        thread: show preview
        transmittal: ls show
        traveler: ls show preview due
        types: ls show validate
        types quarantine: ls
        webhook: ls
        webhook dlq: ls
        wf: show
        wo: ls show
        xer: ls show activities activity resolve health compare look-ahead trend unscheduled
    """,
    (NO_JUDGING, "builds from its own record or file and keeps ids; judged when read"): """
        awp: rollup worker
        derive: worker
        xer: worker
    """,
    (NO_JUDGING, "sends a catalog sample, or re-queues a body already judged"): """
        webhook: test
        webhook dlq: redrive
    """,
    (NO_JUDGING, "one named record, run at once, its result judged again when read"): """
        enrich: run
    """,
    (NO_JUDGING, "sign-in, local files or developer tooling: no record is judged"): """
        -: login logout
        dev token: add
        new: module record-type projector
    """,
    (NO_JUDGING, "writes to the ledger: each later read and checked send judges it"): """
        action: define retire rotate-secret
        agent: stop resume
        assign: form add-member end-member set-foreman disband
        awp cwa: define revise retire
        awp cwp: create revise allocate move void
        awp iwp: scope create item-create add-scope remove-scope pin split move cancel sign-off
        awp iwp: issue hold release-hold start-work complete-field item-move step progress
        awp package: record update void
        awp path: define move
        awp roc: set
        awp wbs: define revise retire map
        awp week: commit outcome close
        certified: certify
        channel relay: optin optout
        checklist: create edit publish revise retire
        comm: raise update submit review return issue close legal
        config: set reset lock revert import
        constraint: raise assign clear withdraw
        corr: receive update suggest triage reclassify draft issue respond close void supersede
        corr class: set grant withdraw
        corr clause: add retire
        corr clock: start pause resume restart meet cancel sweep
        corr mail: ingest
        corr party: add contact-add contact-end retire
        corr thread: assign
        cost: import
        delivery: retry
        derive: open start cancel publish compensate
        derive schema: register retire
        doc: register update confidentiality supersede void link repin import
        doc rendition: add register-signed replace-signed
        doc rev: create issue supersede void
        endpoint: create enable disable mode rotate-secret
        enrich: accept reject
        enricher: register enable disable
        feed: post retract react
        file: put
        form: publish fill submit distribute review
        gastest: record
        insp: plan schedule record verify reinspect cancel
        intake: accept reject purge
        intake code: issue revoke
        integration app: add enable disable
        isolation: apply remove link unlink
        link: add suggest accept decline verify repin retract flag
        load: open extract profile bronze plan load reconcile compensate void
        mat: item loc po lot move
        mat mto: assign
        mat receipt: receive inspect accept reject void
        model: register add-revision retire
        model scope: add retire
        permit: request approve reject issue revalidate suspend resume handback close cancel
        proposal: reject
        pset: set
        punch: raise edit clear verify reopen void
        qr: label rotate revoke
        quality: raise edit-issue void record-step sign-step refuse-step reopen-step waive-step
        quality: register edit-instrument record-calibration fail-calibration retire
        completions: create assign-members remove-members generate-itrs
        completions: redo-itrs withdraw-certificate
        record: create void
        req: raise-labor raise-material raise-general raise-scaffold edit approve reject cancel
        req: fulfil
        review: open answer on-behalf close override
        rfi: raise update submit return issue answer review reissue close escalate
        rule: create enable disable mode
        scaffold: register design erect inspect tag-green release modify dismantle remove
        schema: reload adopt export-git import-git
        schema package: draft revise analyse submit changes approve publish deprecate retire
        schema waiver: request approve revoke
        sim: create advance inject run seed
        standards: load add-value close close-value
        standards class: define revise close
        tag: create reclassify rename split merge import
        techreg: import create set-class revise-register supersede void
        techreg: apply-register-import create-travelers
        traveler: confirm refuse void reconfigure location
        thread: post edit retract dispatch
        transmittal: create issue answer close void
        types: sync lock deprecate watch
        types quarantine: recheck
        webhook: add disable enable rotate-secret
        wf: transition
        wo: schedule assign start complete close
        xer: define upload start publish void link
    """,
}
#: The console scripts. ``tl`` is classed command by command.
SCRIPTS = {"tl": None, "tl-api": GUARDED, "tl-mcp": GUARDED, "tl-tui": GUARDED}


def classed() -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for (kind, _), block in CLASSES.items():
        for line in filter(None, (one.strip() for one in block.splitlines())):
            group, _, verbs = line.partition(":")
            prefix = "" if group == "-" else f"{group} "
            found.extend((f"{prefix}{verb}", kind) for verb in verbs.split())
    return found


def commands_of(group: Any, path: tuple[str, ...] = ()) -> set[str]:
    """The path of every command under ``group`` (typer's own click objects)."""
    if hasattr(group, "list_commands"):
        context = click.Context(group)
        names = group.list_commands(context)
        if names:
            return set().union(
                *(commands_of(group.get_command(context, n), (*path, n)) for n in names)
            )
    return {" ".join(path)}


def test_every_tl_command_has_a_class() -> None:
    names = [name for name, _ in classed()]
    assert sorted(names) == sorted(set(names)), "a command is classed twice"
    real = commands_of(typer.main.get_command(app))
    assert real - set(names) == set(), "class these new commands in CLASSES"
    assert set(names) - real == set(), "these commands are gone"


def test_every_entry_point_has_a_class() -> None:
    found = {e.name for e in entry_points(group="console_scripts") if e.value.startswith("tl_")}
    assert found == set(SCRIPTS)


def test_every_guarded_command_has_a_test() -> None:
    guarded = {name for name, kind in classed() if kind == GUARDED}
    guarded |= {name for name, kind in SCRIPTS.items() if kind == GUARDED}
    tested = {name.partition(" --")[0] for name in ENTRIES} | {"serve", "channel relay send"}
    assert guarded == tested  # ``serve`` runs ``tl-api``
