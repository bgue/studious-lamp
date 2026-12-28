"""``sign`` on a route step and the ready blocker of a traveler subject (P2-QUAL Q1; ADR-0051
d3, d4, d6).

The route package is this file's own: ``fix``, then ``disposition`` and ``close``, the last two
signed. The blocker is a stand-in: ``subjects()`` is patched so the issue's entry asks ``Holds``.

People beside ``RtWorld``'s: ``qco`` holds the quality controller word only; ``rco`` holds the
route words only (``route.step.confirm`` and waive, no quality sign word); ``con`` holds both.
"""

from __future__ import annotations

import dataclasses
import shutil
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy import Connection, text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_core.modules import ConfidentialSource, ModuleHookError
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.settings import resolver
from tl_core.subject_chain import is_issue_traveler
from tl_core.util import new_ulid
from tl_mod_assign.errors import MSG_LONG_TRAVELER as MSG_NO_OFFER
from tl_mod_assign.testing import FIXTURES, RtWorld, now
from tl_mod_qr import service
from tl_mod_qr.commands import IssueScanCode
from tl_mod_qr.errors import MSG_LONG_TRAVELER as MSG_NO_CODE
from tl_mod_route import errors, readiness, views
from tl_mod_route import subjects as subject_registry
from tl_testkit.quality.punch_world import SCOPE

PACKAGE = "co.test.sign-routes@1.0.0"
DISPOSITION = "quality.ncr.disposition"
CLOSE = "quality.issue.close"


def _package() -> dict[str, Any]:
    plain = {"instruction": "Do it."}
    steps = [
        {"key": "fix", "name": "Fix", **plain},
        {"key": "disposition", "name": "Disposition", "after": ["fix"], "sign": DISPOSITION}
        | plain,
        {"key": "close", "name": "Close", "after": ["disposition"], "sign": CLOSE} | plain,
    ]
    route = {
        "id": "issue-ncr",
        "version": 1,
        "title": "Signed NCR",
        "applies_to": {"record_type": "quality.Issue", "subtype": "ncr"},
        "dial": "controlled",
        "steps": steps,
    }
    return {
        "package": "co.test.sign-routes",
        "version": "1.0.0",
        "kind": "company",
        "title": "Signed routes",
        "description": "Routes of the sign tests.",
        "routes": [route],
    }


class Holds:
    """The stand-in blocker: the step keys it holds for every subject asked, and each call."""

    def __init__(self) -> None:
        self.keys: set[str] = set()
        self.calls: list[list[str]] = []
        self.fails = False

    def __call__(self, conn: Connection, ids: Sequence[str]) -> Mapping[str, Collection[str]]:
        self.calls.append(sorted(ids))
        if self.fails:
            raise RuntimeError("the blocker failed")
        return {i: set(self.keys) for i in ids} if self.keys else {}


@pytest.fixture
def holds(monkeypatch: pytest.MonkeyPatch) -> Holds:
    stand = Holds()
    real = subject_registry.subjects

    def patched() -> dict[str, Any]:
        found = real()
        found["quality.Issue"] = dataclasses.replace(found["quality.Issue"], blockers=stand)
        return found

    monkeypatch.setattr(subject_registry, "subjects", patched)
    return stand


@pytest.fixture
def world(new_db: Callable[[], DbTarget], tmp_path: Path) -> Iterator[RtWorld]:
    directory = tmp_path / "schema"
    directory.mkdir()
    for path in FIXTURES.glob("*.yaml"):
        shutil.copy(path, directory / path.name)
    (directory / f"{PACKAGE}.yaml").write_text(yaml.safe_dump(_package(), sort_keys=False), "utf-8")
    with use_provider(DirectorySchemaProvider(directory)):
        target = new_db()
        create_schema(target)
        made = RtWorld(target)
        made.people()
        made.person("qco", ("user",))
        made.grant("qco", "route", "user")
        made.grant("qco", "quality", "superuser")
        made.editions()
        yield made


def raise_ncr(world: RtWorld, about: str | None = None, severity: str = "critical") -> str:
    """A new NCR's traveler."""
    issue = str(
        world.call(
            "uma",
            "RaiseIssue",
            issue_type="ncr",
            title="Cracked slab",
            severity=severity,
            about_id=about,
        ).stream_id
    )
    found = world.rows("SELECT traveler_id FROM cur_quality_issue WHERE id = :i", i=issue)
    return str(found[0]["traveler_id"])


def record(world: RtWorld, traveler: str, key: str, who: str = "rob") -> None:
    world.step(who, traveler, key, done_at=now())


def confirm(world: RtWorld, traveler: str, key: str, who: str = "con") -> None:
    world.call(
        who,
        "ConfirmStep",
        traveler_id=traveler,
        step_key=key,
        attempt=1,
        seen_fact_event_ids=world.fact_ids(traveler, key),
    )


def refuse(world: RtWorld, traveler: str, key: str, who: str = "con") -> None:
    world.call(who, "RefuseStep", traveler_id=traveler, step_key=key, attempt=1, reason="no")


def waive(world: RtWorld, traveler: str, key: str, who: str = "con") -> None:
    world.call(who, "WaiveStep", traveler_id=traveler, step_key=key, attempt=1, reason="n/a")


def done(world: RtWorld, traveler: str, key: str) -> None:
    record(world, traveler, key)
    confirm(world, traveler, key)


def says(run: Callable[[], Any], error: type[Exception], message: str) -> None:
    with pytest.raises(error) as caught:
        run()
    assert str(caught.value) == message


# --- sign ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("act", [confirm, refuse])
def test_a_signed_step_needs_the_command_word_and_the_sign_word(
    world: RtWorld, act: Callable[..., None]
) -> None:
    traveler = raise_ncr(world)
    done(world, traveler, "fix")
    record(world, traveler, "disposition")
    events = world.count("events")
    says(lambda: act(world, traveler, "disposition", "rco"), ForbiddenError, errors.MSG_SIGN)
    with pytest.raises(ForbiddenError) as caught:  # the sign word alone: the command word refuses
        act(world, traveler, "disposition", "qco")
    assert str(caught.value) != errors.MSG_SIGN
    assert world.count("events") == events
    act(world, traveler, "disposition", "con")
    assert world.count("events") > events


def test_a_plain_step_asks_no_sign_word(world: RtWorld) -> None:
    traveler = raise_ncr(world)
    record(world, traveler, "fix")
    confirm(world, traveler, "fix", "rco")


@pytest.mark.parametrize("key", ["disposition", "close"])
def test_a_waiver_of_a_signed_step_of_a_critical_ncr_needs_the_word(
    world: RtWorld, key: str
) -> None:
    """The release stop of the U1a review: a controller without the sign word may waive neither."""
    traveler = raise_ncr(world)
    done(world, traveler, "fix")
    if key == "close":
        done(world, traveler, "disposition")
    events = world.count("events")
    says(lambda: waive(world, traveler, key, "rco"), ForbiddenError, errors.MSG_SIGN)
    assert world.count("events") == events
    waive(world, traveler, key, "con")
    assert world.step_state(traveler, key) == "waived"


def test_a_holder_of_the_word_does_not_waive_a_step_they_did(world: RtWorld) -> None:
    traveler = raise_ncr(world)
    done(world, traveler, "fix")
    record(world, traveler, "disposition", "con")
    says(lambda: waive(world, traveler, "disposition"), ForbiddenError, errors.MSG_DOER)
    waive(world, traveler, "disposition", "con2")


def test_a_signed_step_is_added_again_only_with_the_word(world: RtWorld) -> None:
    traveler = raise_ncr(world)
    done(world, traveler, "fix")
    done(world, traveler, "disposition")
    cause = world.scope_item()

    def add(who: str) -> None:
        world.call(who, "AddStep", traveler_id=traveler, step_key="disposition", cause_ref=cause)

    events = world.count("events")
    says(lambda: add("rco"), ForbiddenError, errors.MSG_SIGN)
    assert world.count("events") == events
    add("con")
    assert world.views(traveler)["disposition"].attempt == 2


@pytest.mark.parametrize("word", ["quality.issue.edit", "route.step.confirm", "quality.view"])
def test_a_word_that_publish_would_refuse_signs_for_nobody(
    world: RtWorld, tmp_path: Path, word: str
) -> None:
    """A package read from a file never went through R008: ``con`` holds each of these words."""
    package = _package()
    package["routes"][0]["steps"][0]["sign"] = word
    directory = tmp_path / "schema"
    (directory / f"{PACKAGE}.yaml").write_text(yaml.safe_dump(package, sort_keys=False), "utf-8")
    with use_provider(DirectorySchemaProvider(directory)):
        traveler = raise_ncr(world)
        record(world, traveler, "fix")
        events = world.count("events")
        for act in (confirm, refuse, waive):
            says(lambda a=act: a(world, traveler, "fix"), ForbiddenError, errors.MSG_SIGN)
        assert world.count("events") == events


# --- the ready blocker --------------------------------------------------------------------------


def test_a_blocked_step_is_neither_recorded_confirmed_nor_waived(
    world: RtWorld, holds: Holds
) -> None:
    traveler = raise_ncr(world)
    done(world, traveler, "fix")
    done(world, traveler, "disposition")
    holds.keys = {"close"}
    view = world.views(traveler)["close"]
    assert (view.state, view.why) == ("not_ready", readiness.WHY_LINKED)
    events = world.count("events")
    says(lambda: record(world, traveler, "close"), errors.RouteStateError, errors.MSG_LINKED)
    says(lambda: waive(world, traveler, "close"), errors.RouteStateError, errors.MSG_LINKED)
    assert world.count("events") == events
    holds.keys = set()
    record(world, traveler, "close")
    holds.keys = {"close"}
    events = world.count("events")
    says(lambda: confirm(world, traveler, "close"), errors.RouteStateError, errors.MSG_LINKED)
    says(lambda: waive(world, traveler, "close"), errors.RouteStateError, errors.MSG_LINKED)
    assert world.count("events") == events
    holds.keys = set()
    confirm(world, traveler, "close")
    assert world.step_state(traveler, "close") == "confirmed"


def test_a_blocked_step_may_still_be_refused(world: RtWorld, holds: Holds) -> None:
    traveler = raise_ncr(world)
    done(world, traveler, "fix")
    record(world, traveler, "disposition")
    holds.keys = {"disposition"}
    refuse(world, traveler, "disposition")


def test_the_blocker_is_asked_once_for_a_list(world: RtWorld, holds: Holds) -> None:
    travelers = [raise_ncr(world), raise_ncr(world)]
    pinned = []
    for traveler in travelers:
        row = world.traveler_row(traveler)
        pinned.append(
            views.Pinned(
                id=traveler,
                route_package=row["route_package"],
                route_id=row["route_id"],
                route_version=row["route_version"],
                route_hash=row["route_hash"],
                steps=readiness.parse_json(row["steps_json"], []),
                gate_inspections={},
                subject_id=row["subject_id"],
                subject_type=row["subject_type"],
            )
        )
    holds.keys = {"fix"}
    holds.calls.clear()
    with open_uow(world.db, readonly=True) as uow:
        found = views.steps_of(uow.conn(), pinned)
    assert [found[t][0].state for t in travelers] == ["not_ready", "not_ready"]
    assert holds.calls == [sorted(p.subject_id for p in pinned)]


def test_a_blocker_that_fails_fails_the_read_and_the_act(world: RtWorld, holds: Holds) -> None:
    traveler = raise_ncr(world)
    holds.fails = True
    events = world.count("events")
    for run in (
        lambda: world.views(traveler),
        lambda: record(world, traveler, "fix"),
    ):
        with pytest.raises(RuntimeError):
            run()
    assert world.count("events") == events


def test_a_subject_type_no_module_declares_fails_the_read_and_the_act(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    traveler = raise_ncr(world)
    real = subject_registry.subjects
    monkeypatch.setattr(
        subject_registry,
        "subjects",
        lambda: {k: v for k, v in real().items() if k != "quality.Issue"},
    )
    events = world.count("events")
    for run in (lambda: world.views(traveler), lambda: record(world, traveler, "fix")):
        says(run, ModuleHookError, readiness.MSG_NO_SUBJECT_TYPE)
    assert world.count("events") == events


def test_a_step_with_an_inspection_is_not_held() -> None:
    specs = [readiness.StepSpec("verify", inspection=True), readiness.StepSpec("close")]
    found = readiness.effective_states(specs, {}, {}, False, {"verify", "close", "gone"})
    assert [(v.key, v.why) for v in found] == [("verify", None), ("close", readiness.WHY_LINKED)]


# --- a restricted root --------------------------------------------------------------------------


def restrict(world: RtWorld, monkeypatch: pytest.MonkeyPatch, root: str) -> None:
    """A stand-in source over ``awp.IWP``: ``root`` is restricted, nobody here is cleared."""
    with open_uow(world.db) as uow:
        conn = uow.conn()
        conn.execute(text("CREATE TABLE tmp_class (id TEXT PRIMARY KEY, class TEXT)"))
        conn.execute(
            text("INSERT INTO tmp_class (id, class) VALUES (:id, 'restricted')"), {"id": root}
        )
    stood = ConfidentialSource(frozenset({"awp.IWP"}), "tmp_class", "id", "class")
    real = cf.confidential_sources  # pyright: ignore[reportPrivateImportUsage]
    monkeypatch.setattr(cf, "confidential_sources", lambda: (*real(), stood))


def _acts(world: RtWorld, traveler: str, cause: str, seen: list[str]) -> list[Callable[[], Any]]:
    step = {"traveler_id": traveler, "step_key": "close"}
    lines = [{"kind": "step", **step}]
    return [
        lambda: world.step("con", traveler, "close", done_at=now()),
        lambda: world.call("con", "ConfirmStep", attempt=1, seen_fact_event_ids=seen, **step),
        lambda: world.call("con", "RefuseStep", attempt=1, reason="no", **step),
        lambda: world.call("con", "WaiveStep", attempt=1, reason="no", **step),
        lambda: world.call("con", "AddStep", cause_ref=cause, **step),
        lambda: world.call("con", "HoldStep", reason="no", **step),
        lambda: world.call("con", "LiftHold", reason="no", **step),
        lambda: world.call("con", "VoidTraveler", traveler_id=traveler, reason="no"),
        lambda: world.call(
            "con",
            "OfferAssignment",
            assignee_id="user:rob",
            window_start="2026-12-01",
            window_end="2026-12-02",
            lines=lines,
        ),
        lambda: world.views(traveler, "con"),
    ]


def _answer(run: Callable[[], Any]) -> tuple[type[Exception], str]:
    with pytest.raises(Exception) as caught:  # noqa: PT011 - the two answers are compared
        run()
    return type(caught.value), str(caught.value)


@pytest.mark.parametrize("blocked", [False, True])
def test_under_a_restricted_root_every_act_and_read_answers_as_a_missing_id(
    world: RtWorld, holds: Holds, monkeypatch: pytest.MonkeyPatch, blocked: bool
) -> None:
    root = world.record("awp.IWP", "I-1")
    traveler = raise_ncr(world, about=root)
    done(world, traveler, "fix")
    done(world, traveler, "disposition")
    record(world, traveler, "close")
    seen = world.fact_ids(traveler, "close")
    key = str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=traveler))
    cause = world.scope_item()
    holds.keys = {"close"} if blocked else set()
    restrict(world, monkeypatch, root)
    events = world.count("events")
    real = [_answer(run) for run in _acts(world, traveler, cause, seen)]
    missing = [_answer(run) for run in _acts(world, new_ulid(), cause, seen)]
    assert real == missing
    assert world.count("events") == events
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        assert views.traveler_detail(conn, SCOPE, key) is None
        assert views.next_ready_step(conn, SCOPE, key) is None
        assert views.traveler_list(conn, SCOPE).total == 0


# --- no assignment, no scan code, not in the log -------------------------------------------------


@pytest.mark.parametrize("rooted", [True, False])
def test_an_issues_traveler_takes_no_assignment_and_no_scan_code(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch, rooted: bool
) -> None:
    traveler = raise_ncr(world, about=world.scope_item() if rooted else None)
    real = resolver.value_of
    monkeypatch.setattr(
        service,
        "value_of",
        lambda conn, key, **kw: (
            "https://example.org" if key == service.BASE_URL else real(conn, key, **kw)
        ),
    )
    events = world.count("events")
    says(
        lambda: world.call(
            "uma",
            "OfferAssignment",
            assignee_id="user:rob",
            window_start="2026-12-01",
            window_end="2026-12-02",
            lines=[{"kind": "step", "traveler_id": traveler, "step_key": "fix"}],
        ),
        Exception,
        MSG_NO_OFFER,
    )

    def issue_code() -> None:
        cmd = IssueScanCode(actor="user:uma", source="test", scope=SCOPE, target_id=traveler)
        with open_uow(world.db) as uow:
            viewer = cf.viewer_for_actor(uow.conn(), cmd.actor)
            with cf.use_viewer(viewer):
                service.issue(uow, cmd)

    says(issue_code, Exception, MSG_NO_CODE)
    assert world.count("events") == events


def test_only_the_traveler_of_an_issue_is_an_issue_traveler(world: RtWorld) -> None:
    mine = raise_ncr(world)
    item = world.scope_item()
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        assert is_issue_traveler(conn, mine)
        subject = world.traveler_row(mine)["subject_id"]
        for other in (item, subject, new_ulid()):
            assert not is_issue_traveler(conn, other)


def test_the_log_omits_issue_travelers_and_the_detail_reads_one(world: RtWorld) -> None:
    traveler = raise_ncr(world)
    key = str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=traveler))
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        page = views.traveler_list(conn, SCOPE)
        assert (page.rows, page.total) == ([], 0)
        detail = views.traveler_detail(conn, SCOPE, key)
        assert detail is not None
        assert [s.step_key for s in detail.steps] == ["fix", "disposition", "close"]
