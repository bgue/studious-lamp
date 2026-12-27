"""P2-SITEFORMS-S16: a saved readiness answer does not outlive its day.

The installed checks and real commands; every clock is fixed, nothing depends on when this runs.
The days are in 2027 so an inspection is never dated before its scaffold was registered.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from importlib.metadata import entry_points
from typing import Any

import pytest
from sqlalchemy import Engine, event, text
from tl_adapters.db import DbTarget, make_uow_factory, open_uow, rebuild_projections
from tl_core.readiness import CheckResult
from tl_core.readiness.types import CheckState
from tl_core.services.workflow import TransitionWorkflow, handle_transition_workflow
from tl_core.settings.service import set_setting
from tl_mod_awp import errors
from tl_mod_awp.handlers.signoff import MSG_NOT_READY
from tl_mod_awp.names import UNKNOWN_CHECKS_SETTING
from tl_mod_awp.readiness import engine, hooks
from tl_mod_awp.readiness.follow import Follower
from tl_mod_awp.worker import build_worker
from tl_testkit.awp.awp_world import SCOPE, refuses
from tl_testkit.awp.awp_world import World as AwpWorld
from tl_testkit.awp.s3_checks import ROLES, hash_of
from tl_testkit.scaffold.scaffold_world import World as ScaffoldWorld
from tl_testkit.subjects import fill_subjects

DUE = date(2027, 1, 15)
EVALUATED = "IWP.ReadinessEvaluated"
CLOCKS = (
    "tl_mod_awp.readiness.engine.utcnow",
    "tl_mod_awp.readiness.follow.utcnow",
    "tl_mod_scaffold.readiness.utcnow",
    "tl_core.kit.engine.utcnow",
)


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


class Clock:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.now = utc("2027-01-15T12:00")
        for name in CLOCKS:
            monkeypatch.setattr(name, self)

    def __call__(self) -> datetime:
        return self.now

    def at(self, text: str) -> None:
        self.now = utc(text)


class Site:
    """One ledger, seen by the awp and the scaffold test worlds."""

    def __init__(self, db: DbTarget, clock: Clock) -> None:
        self.db, self.clock = db, clock
        self.awp, self.scaffolds = AwpWorld(db), ScaffoldWorld(db)
        self.scaffolds.person("ada", ("admin",))
        self.scaffolds.person("uma", ("user",))
        both = {"scaffold": "superuser", "requisitions": "superuser", "awp": "superuser"}
        self.scaffolds.person("sue", ("user",), both)
        self.scaffolds.person("sam", ("user",), {"awp": "superuser"})
        self.awp.editions()
        self.setting(ROLES, ["superuser"])

    def setting(self, key: str, value: Any) -> None:
        with open_uow(self.db) as uow:
            set_setting(
                uow,
                key=key,
                layer=f"project:{SCOPE[8:]}",
                value=value,
                actor="user:ada",
                source="test",
                reason="t",
                accept_risk=True,
            )

    def iwp(self) -> str:
        """An IWP with scope, in Constraint check."""
        i = self.awp.iwp(title="Rack secret", foreman="user:sam")
        self.awp.call("uma", "AddIwpScope", iwp=i, items=self.awp.items(["10.0"]))
        for transition in ("develop", "check_constraints"):
            with open_uow(self.db) as uow:
                handle_transition_workflow(
                    uow,
                    TransitionWorkflow(
                        actor="user:uma",
                        source="test",
                        scope=SCOPE,
                        stream_id=i,
                        expected_version=self.awp.version(i),
                        transition=transition,
                    ),
                    by_module=True,
                )
        return i

    def standing_scaffold(self, iwp: str) -> str:
        """A scaffold the IWP requires, tagged green on 2027-01-08: next due 2027-01-15."""
        sid = self.scaffolds.advance(self.scaffolds.register(), "Erecting")
        self.scaffolds.call("sue", "TagScaffoldGreen", scaffold=sid, at=utc("2027-01-08T12:00"))
        self.scaffolds.require(iwp, sid)
        assert str(self.scaffolds.row(sid)["next_due_on"]) == DUE.isoformat()
        return sid

    def work(self) -> int:
        """One worker poll and every queued job; how many jobs ran."""
        with build_worker(self.db, clock=self.clock) as worker:
            worker.follower.poll()
            return len(worker.runner.run_until_idle())

    def call(self, who: str, name: str, i: str) -> Any:
        return self.awp.call(who, name, iwp=i, record_hash=hash_of(self.awp, i))

    def stored(self, i: str) -> tuple[str, bool]:
        rows = self.awp.rows("SELECT today, ready FROM cur_awp_readiness WHERE iwp_id = :i", i=i)
        return str(rows[0]["today"]), bool(rows[0]["ready"])

    def evaluations(self, i: str) -> int:
        return int(
            self.awp.scalar(
                "SELECT COUNT(*) FROM events WHERE stream_id = :i AND event_type = :t",
                i=i,
                t=EVALUATED,
            )
        )


@pytest.fixture(autouse=True)
def installed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every installed check but ``labour_requested``, which would need a requisition."""

    def without(**kw: Any) -> list[Any]:
        return [e for e in entry_points(**kw) if e.name != "labour_requested"]

    monkeypatch.setattr("tl_core.readiness.registry.entry_points", without)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    return Clock(monkeypatch)


@pytest.fixture
def site(db: DbTarget, clock: Clock) -> Site:
    return Site(db, clock)


def test_the_scaffold_lapses_overnight_and_the_package_cannot_be_signed_or_issued(
    site: Site, clock: Clock
) -> None:
    """The acceptance, end to end."""
    i = site.iwp()
    scaffold = site.standing_scaffold(i)
    site.work()
    assert site.awp.state(i) == "Ready" and site.stored(i) == (DUE.isoformat(), True)
    site.call("sue", "SignOffIwp", i)

    clock.at("2027-01-16T12:00")  # one site day later, no event in between
    assert site.stored(i)[1]  # the saved answer still says ready
    events = site.awp.scalar("SELECT COUNT(*) FROM events")
    said = str(refuses(errors.IwpNotReadyError, lambda: site.call("sam", "SignOffIwp", i)))
    assert said == MSG_NOT_READY
    assert site.awp.scalar("SELECT COUNT(*) FROM events") == events  # nothing written

    assert site.work() == 1
    assert site.awp.state(i) == "Constraint check"
    assert site.stored(i) == ("2027-01-16", False)

    site.scaffolds.call("sue", "TagScaffoldGreen", scaffold=scaffold)
    site.work()
    assert site.awp.state(i) == "Ready" and site.stored(i) == ("2027-01-16", True)
    before = site.awp.rows("SELECT * FROM cur_awp_readiness ORDER BY iwp_id")
    rebuild_projections(site.db)
    assert site.awp.rows("SELECT * FROM cur_awp_readiness ORDER BY iwp_id") == before


def test_issue_is_refused_the_day_after(site: Site, clock: Clock) -> None:
    i = site.iwp()
    site.standing_scaffold(i)
    site.work()
    site.call("sue", "SignOffIwp", i)
    site.call("sam", "SignOffIwp", i)
    clock.at("2027-01-16T12:00")
    said = str(refuses(errors.IwpNotReadyError, lambda: site.call("sue", "IssueIwp", i)))
    assert said == MSG_NOT_READY  # no check, key or title in the text
    assert site.awp.state(i) == "Ready"
    clock.at("2027-01-15T12:00")
    site.call("sue", "IssueIwp", i)  # the same package issues on the due day
    assert site.awp.state(i) == "Issued"


# --- the gate ----------------------------------------------------------------------------------


class Stand:
    """A check that answers ``state``, or raises when ``state`` is None."""

    name, version, watches = "zz_stand", "1", frozenset({"awp.IWP"})
    state: CheckState | None = "ok"

    def evaluate(self, conn: Any, iwp: Any, today: date) -> CheckResult:
        if self.state is None:
            raise RuntimeError("Rack secret")
        return CheckResult(name=self.name, version=self.version, state=self.state, detail="")


@pytest.fixture
def stand(monkeypatch: pytest.MonkeyPatch) -> Stand:
    """The only installed check."""
    made = Stand()
    monkeypatch.setattr(engine, "load_checks", lambda: {made.name: made})
    return made


def _ready_by_stand(site: Site, i: str, stand: Stand) -> None:
    """A saved answer that says ready (or not), and the IWP in Ready."""
    with open_uow(site.db) as uow:
        engine.evaluate_now(uow, i, DUE, {stand.name: stand})


def test_a_saved_not_ready_answer_is_refused_though_the_checks_pass_now(
    site: Site, stand: Stand
) -> None:
    i = site.iwp()
    stand.state = "blocked"
    _ready_by_stand(site, i, stand)
    site.awp.set_status(i, "Ready")
    stand.state = "ok"
    refuses(errors.IwpNotReadyError, lambda: site.call("sue", "SignOffIwp", i))


@pytest.mark.parametrize("state", [None, "unknown", "pending", "blocked"])
def test_a_fresh_answer_follows_the_unknown_setting(
    site: Site, stand: Stand, state: CheckState | None
) -> None:
    i = site.iwp()
    _ready_by_stand(site, i, stand)
    site.call("sue", "SignOffIwp", i)
    site.call("sam", "SignOffIwp", i)
    stand.state = state
    said = str(refuses(errors.IwpNotReadyError, lambda: site.call("sue", "IssueIwp", i)))
    assert said == MSG_NOT_READY
    site.setting(UNKNOWN_CHECKS_SETTING, True)
    if state in (None, "unknown"):  # a check that could not answer is allowed by the setting
        site.call("sue", "IssueIwp", i)
        assert site.awp.state(i) == "Issued"
    else:
        refuses(errors.IwpNotReadyError, lambda: site.call("sue", "IssueIwp", i))


# --- the day turns -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("zone", "before", "after"),
    [
        # Perth is UTC+8: its midnight is at 16:00 UTC the day before
        ("Australia/Perth", "2027-01-15T15:59", "2027-01-15T16:00"),
        # Toronto is UTC-5: its midnight is at 05:00 UTC, five hours into the next UTC day
        ("America/Toronto", "2027-01-16T04:59", "2027-01-16T05:00"),
    ],
)
def test_the_list_stops_showing_ready_at_the_sites_midnight(
    site: Site, clock: Clock, zone: str, before: str, after: str
) -> None:
    site.setting("project.time_zone", zone)
    clock.at("2027-01-15T12:00" if zone == "America/Toronto" else "2027-01-15T02:00")
    i = site.iwp()
    site.standing_scaffold(i)
    site.work()
    assert site.stored(i) == (DUE.isoformat(), True)
    with build_worker(site.db, clock=clock) as worker:
        worker.follower.poll()
        worker.runner.run_until_idle()
        count = site.evaluations(i)
        clock.at(before)
        worker.follower.poll()
        worker.runner.run_until_idle()
        # Toronto's last minute is already the 16th in UTC, but nothing asks before midnight
        assert site.evaluations(i) == count and site.awp.state(i) == "Ready"
        clock.at(after)
        assert worker.follower.poll() == 1
        assert len(worker.runner.run_until_idle()) == 1
    assert site.stored(i) == ("2027-01-16", False)
    assert site.awp.state(i) == "Constraint check"


@pytest.mark.parametrize(
    ("zone", "at", "day"),
    [
        ("Australia/Perth", "2027-01-15T16:00", "2027-01-16"),  # the site is ahead
        ("America/Toronto", "2027-01-16T02:00", "2027-01-16"),  # UTC is ahead: the later day
    ],
)
def test_the_job_and_the_gate_count_from_the_later_day(
    site: Site, clock: Clock, zone: str, at: str, day: str
) -> None:
    site.setting("project.time_zone", zone)
    i = site.iwp()
    clock.at(at)
    site.work()
    assert site.stored(i)[0] == day
    with open_uow(site.db, readonly=True) as uow:
        assert engine.evaluation_day(uow.conn(), SCOPE).isoformat() == day


def test_a_day_is_asked_once_and_a_restart_does_not_ask_again(site: Site, clock: Clock) -> None:
    i = site.iwp()
    site.work()
    first = site.evaluations(i)
    assert site.work() == 0  # a new worker, the same day
    clock.at("2027-01-16T12:00")
    with build_worker(site.db, clock=clock) as worker:
        assert worker.follower.poll() == 1
        assert worker.follower.poll() == 0  # queued, not run: not queued twice
    with build_worker(site.db, clock=clock) as worker:  # restarted before the job ran
        assert worker.follower.poll() == 0
        assert len(worker.runner.run_until_idle()) == 1
        assert worker.follower.poll() == 0
    assert site.work() == 0  # restarted after it ran
    assert site.evaluations(i) == first + 1


def test_more_packages_than_one_batch_are_asked_in_turn(
    site: Site, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    packages = [site.iwp() for _ in range(5)]
    site.work()
    before = [site.evaluations(i) for i in packages]
    monkeypatch.setattr(hooks, "FALLBACK_CAP", 2)
    clock.at("2027-01-16T12:00")
    with build_worker(site.db, clock=clock) as worker:
        # no job runs in between: each poll takes the next batch, not the first one again
        assert [worker.follower.poll() for _ in range(4)] == [2, 2, 1, 0]
        assert len(worker.runner.run_until_idle()) == 5
    assert [site.evaluations(i) for i in packages] == [n + 1 for n in before]
    assert {site.stored(i)[0] for i in packages} == {"2027-01-16"}


def test_only_constraint_check_and_ready_are_asked(site: Site, clock: Clock) -> None:
    issued, waiting = site.iwp(), site.iwp()
    draft = site.awp.iwp(title="Draft")
    site.work()
    site.awp.set_status(issued, "Issued")
    clock.at("2027-01-16T12:00")
    assert site.work() == 1
    assert site.stored(waiting)[0] == "2027-01-16"
    assert site.stored(issued)[0] == DUE.isoformat()
    assert not site.awp.rows("SELECT 1 FROM cur_awp_readiness WHERE iwp_id = :i", i=draft)


# --- the idle poll -----------------------------------------------------------------------------


class Counted:
    """A follower whose units of work and SQL statements are counted."""

    def __init__(self, db: DbTarget) -> None:
        self.factory = make_uow_factory(db)
        self.writes = 0
        self.statements = 0

    def __call__(self, readonly: bool = False) -> Any:
        self.writes += not readonly
        return self.factory(readonly)

    def on_execute(self, *_: object) -> None:
        self.statements += 1

    def poll(self, follower: Follower) -> tuple[int, int, int]:
        """``(queued, statements, write units of work)`` of one poll."""
        self.writes = self.statements = 0
        event.listen(Engine, "before_cursor_execute", self.on_execute)
        try:
            queued = follower.poll()
        finally:
            event.remove(Engine, "before_cursor_execute", self.on_execute)
        return queued, self.statements, self.writes


def copy_to_projects(site: Site, iwp: str, count: int) -> None:
    """``count`` more projects, each with a copy of the rows of ``iwp`` and its saved answer."""
    with open_uow(site.db) as uow:
        conn = uow.conn()
        for table, key in (("cur_core_record", "id"), ("cur_awp_readiness", "iwp_id")):
            query = text(f"SELECT * FROM {table} WHERE {key} = :i")
            row = dict(conn.execute(query, {"i": iwp}).mappings().one())
            columns = ", ".join(row)
            marks = ", ".join(f":{c}" for c in row)
            insert = text(f"INSERT INTO {table} ({columns}) VALUES ({marks})")
            copies = [{**row, key: f"copy-{n}", "scope": f"project:C{n}"} for n in range(count)]
            if copies:
                conn.execute(insert, copies)
        fill_subjects(conn, [f"copy-{n}" for n in range(count)])


@pytest.mark.parametrize("projects", [1, 200])
def test_an_idle_poll_reads_a_fixed_little_and_writes_nothing(
    site: Site, clock: Clock, projects: int
) -> None:
    i = site.iwp()
    site.work()
    site.work()  # the second poll passes the evaluation's own event
    copy_to_projects(site, i, projects - 1)
    counted = Counted(site.db)
    follower = Follower(counted)
    queued, _, writes = counted.poll(follower)  # a restart: only the start writes
    assert (queued, writes) == (0, 1)
    queued, statements, writes = counted.poll(follower)
    assert (queued, writes) == (0, 0) and statements <= 12

    clock.at("2027-01-16T12:00")
    queued, _, writes = counted.poll(follower)
    assert (queued, writes) == (projects, projects)
    # asked, no job run yet: the saved days are old but the day is done
    queued, statements, writes = counted.poll(follower)
    assert (queued, writes) == (0, 0) and statements <= 12
