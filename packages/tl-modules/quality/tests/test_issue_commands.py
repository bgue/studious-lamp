"""RaiseIssue and EditIssue (P2-QUAL U1a; ADR-0050 decisions 1 to 4, ADR-0051 d5, d7, d10)."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow, rebuild_projections
from tl_core import confidentiality as cf
from tl_core.auth import accounts
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.queries import find_account
from tl_core.auth.types import AccountKind
from tl_core.modules import ConfidentialSource
from tl_core.projection.subject import subject_drift
from tl_core.services.errors import RecordNotFoundError
from tl_core.util import new_ulid
from tl_mod_assign.testing import RtWorld, now
from tl_mod_quality.errors import MSG_CATEGORY_A, PunchRuleError, PunchStateError
from tl_mod_quality.handlers import issue as handlers
from tl_mod_quality.testing import PACKAGE, provider, write_routes
from tl_mod_route import errors as route_errors
from tl_mod_route.handlers import acts, create
from tl_testkit.quality.insp_world import answers, coded_checklist


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        yield directory


@pytest.fixture
def world(new_db: Callable[[], DbTarget], schema_dir: Path) -> RtWorld:
    target = new_db()
    create_schema(target)
    made = RtWorld(target)
    made.people()
    made.editions()
    return made


def raise_issue(world: RtWorld, kind: str = "ncr", who: str = "uma", **more: Any) -> str:
    fields: dict[str, Any] = {"issue_type": kind, "title": "Cracked slab", **more}
    if kind != "deficiency":
        fields.setdefault("severity", "minor")
    return str(world.call(who, "RaiseIssue", **fields).stream_id)


def row(world: RtWorld, issue: str) -> dict[str, Any]:
    return world.rows("SELECT * FROM cur_quality_issue WHERE id = :i", i=issue)[0]


def item(world: RtWorld) -> str:
    return world.scope_item()


def traveler_of(world: RtWorld, issue: str) -> str:
    return str(row(world, issue)["traveler_id"])


def refused(run: Callable[[], Any], error: type[Exception], text: str) -> None:
    with pytest.raises(error) as caught:
        run()
    assert str(caught.value) == text


def counts(world: RtWorld) -> tuple[int, int]:
    return world.count("cur_core_record"), world.count("events")


# --- raising ------------------------------------------------------------------------------------


def test_a_raise_makes_the_issue_its_link_its_traveler_and_its_gate(world: RtWorld) -> None:
    about = item(world)
    issue = raise_issue(world, about_id=about, area="A1", system="CW")
    made = row(world, issue)
    assert (made["subject_id"], made["about_id"], made["issue_status"]) == (about, about, "Open")
    assert (made["stage"], made["closed_on"], made["raised_by"]) == ("fix", None, "user:uma")
    key = world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=issue)
    assert key == "P123-NCR-0001"
    link = world.rows("SELECT * FROM cur_links WHERE from_id = :i", i=issue)
    assert [(x["to_id"], x["relation"]) for x in link] == [(about, "raised_against")]
    traveler = world.traveler_row(str(made["traveler_id"]))
    assert (traveler["subject_id"], traveler["route_id"]) == (issue, "issue-ncr")
    assert traveler["route_package"] == PACKAGE
    (gate,) = world.traveler_gates(str(made["traveler_id"])).values()
    planned = world.rows("SELECT * FROM cur_quality_inspection WHERE id = :i", i=gate)[0]
    assert planned["subject_id"] == about  # the root, not the traveler or the issue (d5)


def test_each_kind_counts_its_own_prefix(world: RtWorld) -> None:
    kinds = ("ncr", "car", "ncr", "qsr", "deficiency", "calibration")
    made = [raise_issue(world, kind) for kind in kinds]
    keys = [world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=i) for i in made]
    assert [k.removeprefix("P123-") for k in keys] == [
        "NCR-0001",
        "CAR-0001",
        "NCR-0002",
        "QSR-0001",
        "DEF-0001",
        "CAL-0001",
    ]


def test_an_issue_about_nothing_has_no_subject_and_its_gate_names_the_traveler(
    world: RtWorld,
) -> None:
    issue = raise_issue(world)
    assert (row(world, issue)["subject_id"], row(world, issue)["about_id"]) == (None, None)
    traveler = traveler_of(world, issue)
    (gate,) = world.traveler_gates(traveler).values()
    assert world.rows("SELECT subject_id FROM cur_quality_inspection WHERE id = :i", i=gate) == [
        {"subject_id": traveler}
    ]


def test_the_root_is_the_end_of_the_chain_and_an_issue_hands_on_its_root(world: RtWorld) -> None:
    base = item(world)
    inspection = str(
        world.call("uma", "PlanInspection", title="Check", subject_id=base, point="hold").stream_id
    )
    on_inspection = raise_issue(world, about_id=inspection)
    assert row(world, on_inspection)["subject_id"] == base  # one step up
    car = raise_issue(world, "car", about_id=on_inspection)
    assert row(world, car)["subject_id"] == base  # copied from the issue it comes from
    traveler = traveler_of(world, on_inspection)
    refused(  # it would not hold the issue (SR1 F1)
        lambda: raise_issue(world, about_id=traveler), PunchRuleError, handlers.MSG_BESIDE
    )


def plan(world: RtWorld, about: str) -> str:
    made = world.call("uma", "PlanInspection", title="Check", subject_id=about, point="hold")
    return str(made.stream_id)


def test_a_chain_that_still_names_a_subject_after_two_steps_is_refused(world: RtWorld) -> None:
    """A chain over a scope item has nothing to hide, so ``PlanInspection`` takes any length of
    it; the raise stops after two steps and never stores a record in the middle."""
    base = item(world)
    second = plan(world, plan(world, base))
    assert row(world, raise_issue(world, about_id=second))["subject_id"] == base
    third = plan(world, second)
    before = counts(world)
    refused(lambda: raise_issue(world, about_id=third), PunchRuleError, handlers.MSG_ROOT)
    assert counts(world) == before


def test_a_constraint_is_never_in_the_chain(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    constraint = world.block(traveler_of(world, raise_issue(world)))
    before = counts(world)
    refused(lambda: raise_issue(world, about_id=constraint), PunchRuleError, handlers.MSG_BESIDE)
    # its chain names an issue (SR1 F7): that rule is taken out to reach the ones below
    monkeypatch.setattr(handlers, "_require_not_beside", lambda *a: None)
    refused(lambda: raise_issue(world, about_id=constraint), PunchRuleError, handlers.MSG_ROOT)
    assert counts(world) == before
    monkeypatch.setattr(handlers, "require_depth", lambda *a, **k: None)  # the type rule alone
    refused(lambda: raise_issue(world, about_id=constraint), PunchRuleError, handlers.MSG_ROOT)


@pytest.mark.parametrize("record_type", ["forms.Submission", "models.Scope", "models.Viewpoint"])
def test_a_type_that_hides_by_more_than_its_chain_is_refused(
    world: RtWorld, record_type: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The type rule alone (the depth rule is taken out): a bare record of the type."""
    monkeypatch.setattr(handlers, "require_depth", lambda *a, **k: None)
    made = world.record(record_type, "X-1")
    with open_uow(world.db, readonly=True) as uow, cf.system_view():
        with pytest.raises(PunchRuleError):
            handlers.root_of(uow.conn(), made)


@pytest.mark.parametrize(
    ("fields", "text"),
    [
        ({"issue_type": "ncr", "title": "x"}, handlers.MSG_SEVERITY),
        ({"issue_type": "ncr", "title": "x", "severity": "minor", "category": "A"}, None),
        ({"issue_type": "deficiency", "title": "x", "severity": "minor"}, handlers.MSG_CATEGORY),
        ({"issue_type": "car", "title": "x", "severity": "minor", "owner_kind": "person"}, None),
    ],
)
def test_the_fields_that_do_not_fit_the_kind_are_refused(
    world: RtWorld, fields: dict[str, Any], text: str | None
) -> None:
    before = counts(world)
    with pytest.raises(PunchRuleError) as caught:
        world.call("uma", "RaiseIssue", **fields)
    if text:
        assert str(caught.value) == text
    assert counts(world) == before


def test_punch_is_not_raised_here_yet(world: RtWorld) -> None:
    with pytest.raises(ValueError):
        world.call("uma", "RaiseIssue", issue_type="punch", title="x")


def test_a_deficiency_is_category_b_unless_named(world: RtWorld) -> None:
    assert row(world, raise_issue(world, "deficiency"))["category"] == "B"


def test_an_owner_is_a_person_or_a_party_that_can_be_named(world: RtWorld) -> None:
    with open_uow(world.db, readonly=True) as uow:
        found = find_account(uow.conn(), username="rob")
        assert found is not None
    account = found.account_id
    issue = raise_issue(world, owner_kind="person", owner_ref=account)
    assert row(world, issue)["owner_ref"] == account
    for kind, ref in (("person", new_ulid()), ("party", new_ulid()), ("party", account)):
        refused(
            lambda k=kind, r=ref: raise_issue(world, owner_kind=k, owner_ref=r),
            PunchRuleError,
            handlers.MSG_OWNER,
        )


def test_no_route_in_force_or_two_packages_with_one_refuse(
    world: RtWorld, schema_dir: Path
) -> None:
    write_routes(schema_dir, ("car",))
    world_provider = schema_dir / f"{PACKAGE}.yaml"
    assert world_provider.is_file()
    from tl_core.schema_provider import DirectorySchemaProvider, use_provider

    with use_provider(DirectorySchemaProvider(schema_dir)):
        refused(lambda: raise_issue(world), PunchRuleError, handlers.MSG_NO_ROUTE)
        assert raise_issue(world, "car")
    other = schema_dir / "co.test.other-routes@1.0.0.yaml"
    other.write_text(
        world_provider.read_text(encoding="utf-8").replace("quality-routes", "other-routes"),
        encoding="utf-8",
    )
    with use_provider(DirectorySchemaProvider(schema_dir)):
        refused(lambda: raise_issue(world, "car"), PunchRuleError, handlers.MSG_TWO_ROUTES)


def test_the_word_alone_raises_no_inspection_word_is_asked(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """d10: the gate inspection is not a nested PlanInspection; a reader raises nothing."""

    def never(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("an issue's traveler asks no other word")

    monkeypatch.setattr(create, "run_nested_command", never)
    assert raise_issue(world)
    before = counts(world)
    from tl_core.auth.errors import ForbiddenError

    with pytest.raises(ForbiddenError):
        raise_issue(world, who="walt")
    assert counts(world) == before


# --- the route's own commands -------------------------------------------------------------------


def test_the_route_commands_neither_make_nor_void_an_issues_traveler(world: RtWorld) -> None:
    issue = raise_issue(world)
    traveler = traveler_of(world, issue)
    fields = {
        "route_package": PACKAGE.partition("@")[0],
        "route_id": "issue-ncr",
        "route_version": 1,
    }
    before = counts(world)
    for subject in (issue,):
        refused(
            lambda s=subject: world.call("uma", "CreateTraveler", subject_id=s, **fields),
            route_errors.RouteRuleError,
            route_errors.MSG_ISSUE_TRAVELER,
        )
    refused(
        lambda: world.call("con", "VoidTraveler", traveler_id=traveler, reason="no"),
        route_errors.RouteRuleError,
        route_errors.MSG_ISSUE_TRAVELER,
    )
    assert counts(world) == before


def test_the_evidence_of_an_issues_step_names_the_issue(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tl_mod_route.handlers import step

    for about in (None, item(world)):
        issue = raise_issue(world, about_id=about)
        traveler = traveler_of(world, issue)
        with open_uow(world.db, readonly=True) as uow, cf.system_view():
            conn = uow.conn()
            assert step._names_subject(conn, traveler, issue)  # pyright: ignore[reportPrivateUsage]
            for other in (None, traveler, about or new_ulid()):
                assert not step._names_subject(conn, traveler, other)  # pyright: ignore[reportPrivateUsage]


# --- editing ------------------------------------------------------------------------------------


def test_an_edit_changes_fields_and_never_the_links_or_the_kind(world: RtWorld) -> None:
    about = item(world)
    # major from the start: an edit does not add the step that minor leaves out (SR1 F4)
    issue = raise_issue(world, about_id=about, severity="major")
    world.call(
        "uma", "EditIssue", issue=issue, title="Spalled slab", area="A2", severity="critical"
    )
    made = row(world, issue)
    assert (made["area"], made["severity"], made["subject_id"]) == ("A2", "critical", about)
    title = world.scalar("SELECT title FROM cur_core_record WHERE id = :i", i=issue)
    assert title == "Spalled slab"
    world.call("uma", "EditIssue", issue=issue, area=None)
    assert row(world, issue)["area"] is None
    for name in ("subject_id", "about_id", "from_issue_id", "issue_type"):
        with pytest.raises(ValueError):
            world.call("uma", "EditIssue", issue=issue, **{name: new_ulid()})
    for fields, error, message in (
        ({}, PunchRuleError, handlers.MSG_NOTHING),
        ({"title": None}, PunchRuleError, handlers.MSG_NO_TITLE),
        ({"severity": None}, PunchRuleError, handlers.MSG_SEVERITY),
        ({"category": "A"}, PunchRuleError, handlers.MSG_SEVERITY),
        ({"owner_ref": new_ulid()}, PunchRuleError, handlers.MSG_OWNER),
    ):
        refused(lambda f=fields: world.call("uma", "EditIssue", issue=issue, **f), error, message)
    with pytest.raises(Exception, match="changed since"):
        world.call("uma", "EditIssue", issue=issue, area="A3", expected_version=1)


@pytest.mark.parametrize("who", ["uma", "rob"])
def test_a_user_may_not_take_an_issue_out_of_category_a(world: RtWorld, who: str) -> None:
    """Also the raiser (``uma``); to another category or to null, with or without another field."""
    issue = raise_issue(world, "deficiency", category="A", area="A1")
    before = counts(world)
    for to in ("B", "C", None):
        for more in ({}, {"area": "A2", "title": "Other"}):
            refused(
                lambda f={"category": to, **more}: world.call(who, "EditIssue", issue=issue, **f),
                ForbiddenError,
                MSG_CATEGORY_A,
            )
    assert counts(world) == before
    assert (row(world, issue)["category"], row(world, issue)["area"]) == ("A", "A1")


def test_a_controller_takes_an_issue_out_of_category_a_but_not_to_null(world: RtWorld) -> None:
    issue = raise_issue(world, "deficiency", category="A")
    refused(
        lambda: world.call("con", "EditIssue", issue=issue, category=None),
        PunchRuleError,
        handlers.MSG_CATEGORY,
    )
    world.call("con", "EditIssue", issue=issue, category="B")
    assert row(world, issue)["category"] == "B"


def test_a_user_still_edits_an_issue_into_a_between_others_and_beside_a(world: RtWorld) -> None:
    issue = raise_issue(world, "deficiency", category="B")
    for category in ("C", "B", "A"):
        world.call("uma", "EditIssue", issue=issue, category=category)
        assert row(world, issue)["category"] == category
    world.call("uma", "EditIssue", issue=issue, category="A", area="A2")
    assert (row(world, issue)["category"], row(world, issue)["area"]) == ("A", "A2")


def test_an_issue_that_is_not_open_is_not_edited(world: RtWorld) -> None:
    issue = raise_issue(world)
    finish(world, issue)
    refused(
        lambda: world.call("uma", "EditIssue", issue=issue, area="A3"),
        PunchStateError,
        handlers.MSG_NOT_OPEN,
    )


# --- the projector ------------------------------------------------------------------------------


def finish(world: RtWorld, issue: str, result: str = "yes") -> list[tuple[str, str | None]]:
    """Run the traveler of a minor issue to its end; ``(status, stage)`` after each act."""
    traveler = traveler_of(world, issue)
    seen: list[tuple[str, str | None]] = []

    def note() -> None:
        made = row(world, issue)
        seen.append((made["issue_status"], made["stage"]))

    def confirm(key: str) -> None:
        world.step("rob", traveler, key, done_at=now())
        note()
        world.call(
            "con",
            "ConfirmStep",
            traveler_id=traveler,
            step_key=key,
            attempt=1,
            seen_fact_event_ids=world.fact_ids(traveler, key),
        )
        note()

    confirm("fix")
    (inspection,) = world.traveler_gates(traveler).values()
    checklist = coded_checklist(world, "issue-verify", title="Verify")
    world.call(
        "uma",
        "ScheduleInspection",
        inspection=inspection,
        checklist=checklist,
        scheduled_for="2026-12-01",
        inspector="M. Okafor",
    )
    world.call("rob", "RecordInspectionResult", inspection=inspection, answers=answers(q1=result))
    note()
    world.call("con", "VerifyInspection", inspection=inspection)
    note()
    if result == "yes":
        confirm("close")
    return seen


def test_stage_and_status_follow_the_traveler(world: RtWorld) -> None:
    issue = raise_issue(world)
    seen = finish(world, issue)
    assert seen == [
        ("Open", "fix"),
        ("Open", "verify"),
        ("Open", "verify"),
        ("Open", "close"),
        ("Open", "close"),
        ("Closed", None),
    ]
    assert row(world, issue)["closed_on"] == now().date().isoformat()


def test_a_rejected_gate_stays_the_stage(world: RtWorld) -> None:
    issue = raise_issue(world)
    seen = finish(world, issue, result="no")
    assert seen[-1] == ("Open", "verify")


def test_a_step_taken_again_is_the_stage_again(world: RtWorld) -> None:
    issue = raise_issue(world)
    traveler = traveler_of(world, issue)
    world.call("con", "WaiveStep", traveler_id=traveler, step_key="fix", attempt=1, reason="n/a")
    assert row(world, issue)["stage"] == "verify"
    cause = item(world)
    world.call("con", "AddStep", traveler_id=traveler, step_key="fix", cause_ref=cause)
    assert row(world, issue)["stage"] == "fix"
    world.call("con", "AddStep", traveler_id=traveler, step_key="concur", cause_ref=cause)
    steps = json.loads(row(world, issue)["steps_json"])
    assert [s["included"] for s in steps] == [True, True, True, True]


def _snapshot(world: RtWorld) -> list[list[dict[str, Any]]]:
    return [
        world.rows("SELECT * FROM cur_quality_issue ORDER BY id"),
        world.rows("SELECT * FROM cur_core_subject ORDER BY id"),
    ]


def test_the_stored_subjects_are_right_at_once_and_after_a_rebuild(world: RtWorld) -> None:
    about = item(world)
    issue = raise_issue(world, about_id=about)
    finish(world, issue)
    other = raise_issue(world)
    traveler = traveler_of(world, issue)
    (gate,) = world.traveler_gates(traveler).values()
    stored = {r["id"]: r["subject_id"] for r in world.rows("SELECT * FROM cur_core_subject")}
    assert (stored[issue], stored[traveler], stored[gate]) == (about, issue, about)
    assert stored[other] is None
    with open_uow(world.db, readonly=True) as uow:
        assert not subject_drift(uow.conn())
    live = _snapshot(world)
    rebuild_projections(world.db, types=["quality_issue"])
    assert _snapshot(world) == live
    rebuild_projections(world.db)
    assert _snapshot(world) == live


# --- the guards of the review fix round ---------------------------------------------------------


@pytest.mark.parametrize("day", ["2026-02-31", "2026-13-45", "0000-00-00"])
def test_a_due_day_that_no_calendar_has_is_never_stored(world: RtWorld, day: str) -> None:
    issue = raise_issue(world, due_on="2028-02-29")
    before = counts(world)
    for run in (
        lambda: raise_issue(world, due_on=day),
        lambda: world.call("uma", "EditIssue", issue=issue, due_on=day),
    ):
        refused(run, PunchRuleError, handlers.MSG_DUE)
    assert counts(world) == before
    assert row(world, issue)["due_on"] == "2028-02-29"


def test_an_edit_of_a_hidden_issue_answers_as_one_that_never_was(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    about = world.record("awp.IWP", "I-1")
    issue = raise_issue(world, about_id=about)
    _class_type(world, monkeypatch, "awp.IWP", shut=about)
    before = counts(world)
    seen: list[str] = []
    for target in (issue, new_ulid()):
        with pytest.raises(RecordNotFoundError) as caught:
            world.call("uma", "EditIssue", issue=target, area="A9")
        seen.append(str(caught.value))
    assert seen[0] == seen[1]
    assert counts(world) == before


def _class_type(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch, record_type: str, *, shut: str
) -> None:
    """A stand-in source (as the kit suite's) over a type no module classes: every record of it
    is ``internal`` but ``shut``, which nobody here is cleared for."""
    with open_uow(world.db) as uow:
        conn = uow.conn()
        conn.execute(text("CREATE TABLE tmp_class (id TEXT PRIMARY KEY, class TEXT)"))
        conn.execute(
            text(
                "INSERT INTO tmp_class (id, class) SELECT id, CASE WHEN id = :shut THEN "
                "'restricted' ELSE 'internal' END FROM cur_core_record WHERE type = :type"
            ),
            {"shut": shut, "type": record_type},
        )
    stood = ConfidentialSource(frozenset({record_type}), "tmp_class", "id", "class")
    real = cf.confidential_sources  # pyright: ignore[reportPrivateImportUsage]
    monkeypatch.setattr(cf, "confidential_sources", lambda: (*real(), stood))


def test_a_party_owner_is_a_party_the_actor_reads(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    party = world.record("correspondence.Party", "PA-1")
    company = world.record("correspondence.Party", "PA-2", scope="company")
    shut = world.record("correspondence.Party", "PA-3")
    elsewhere = world.record("correspondence.Party", "PA-4", scope="project:P999")
    voided = world.record("correspondence.Party", "PA-5")
    not_a_party = world.record("awp.IWP", "I-9")
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET voided = :v WHERE id = :i"),
            {"v": True, "i": voided},
        )
    _class_type(world, monkeypatch, "correspondence.Party", shut=shut)
    issue = raise_issue(world, owner_kind="party", owner_ref=party)
    raise_issue(world, owner_kind="party", owner_ref=company)
    before = counts(world)
    for ref in (shut, elsewhere, voided, not_a_party, new_ulid()):
        for run in (
            lambda r=ref: raise_issue(world, owner_kind="party", owner_ref=r),
            lambda r=ref: world.call("uma", "EditIssue", issue=issue, owner_ref=r),
        ):
            refused(run, PunchRuleError, handlers.MSG_OWNER)
    assert counts(world) == before


def test_a_person_owner_is_the_account_of_a_person(world: RtWorld) -> None:
    ids: dict[str, str] = {}
    kinds: tuple[tuple[str, AccountKind], ...] = (("pat", "person"), ("bot", "agent"))
    for name, kind in kinds:
        with open_uow(world.db) as uow:
            ids[kind] = accounts.create_account(
                uow,
                username=name,
                display_name=name,
                kind=kind,
                roles=["user"],
                password=None,
                by="svc:test",
            ).account_id
    raise_issue(world, owner_kind="person", owner_ref=ids["person"])
    before = counts(world)
    refused(
        lambda: raise_issue(world, owner_kind="person", owner_ref=ids["agent"]),
        PunchRuleError,
        handlers.MSG_OWNER,
    )
    assert counts(world) == before


def test_a_refused_confirm_does_not_pass_the_step(world: RtWorld) -> None:
    issue = raise_issue(world)
    traveler = traveler_of(world, issue)
    world.step("rob", traveler, "fix", done_at=now())
    world.call("con", "RefuseStep", traveler_id=traveler, step_key="fix", attempt=1, reason="no")
    assert row(world, issue)["stage"] == "fix"


def test_the_void_of_its_traveler_voids_the_issue(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No command voids an issue's traveler yet (that guard is lifted here); the projector is
    ready for the one that will."""
    issue = raise_issue(world)
    monkeypatch.setattr(acts, "OWNED_TRAVELER", {})
    world.call("con", "VoidTraveler", traveler_id=traveler_of(world, issue), reason="dup")
    made = row(world, issue)
    assert (made["issue_status"], made["stage"], made["closed_on"]) == ("Void", None, None)
    live = _snapshot(world)
    rebuild_projections(world.db, types=["quality_issue"])
    assert _snapshot(world) == live
    rebuild_projections(world.db)
    assert _snapshot(world) == live


def test_a_version_adopted_during_the_act_raises_no_issue(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = counts(world)
    other = PACKAGE.partition("@")[0] + "@9.9.9"
    monkeypatch.setattr(create, "adopted_package", lambda scope, name: other)
    refused(
        lambda: raise_issue(world), route_errors.RouteRuleError, route_errors.MSG_ROUTE_NOT_IN_FORCE
    )
    assert counts(world) == before
