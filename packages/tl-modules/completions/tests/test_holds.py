"""What holds the certificate of a subsystem (P2-COMPLETIONS S4a; ADR-0090 d5, d8, d9).

The ``mc`` signature is neither recorded, confirmed nor waived while its ITRs are not complete, a
tag is replaced, a category A item is open or the recorded walkdown failed. A record the class
filter drops holds, and nothing about it is told.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager, nullcontext
from dataclasses import dataclass, replace
from typing import Any

import pytest
from completions_world import CompletionsWorld
from sqlalchemy import text
from tl_adapters.backend import open_backend
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.auth import accounts
from tl_core.auth.errors import ForbiddenError
from tl_core.kit.errors import KitRuleError
from tl_core.modules import ConfidentialSource, ModuleHookError, load_modules, use_modules
from tl_core.schema_provider import get_provider
from tl_core.services import proposals
from tl_core.services.errors import RecordNotFoundError
from tl_mod_assign.walk_world import count_statements
from tl_mod_completions import holds
from tl_mod_completions import members as completions_members
from tl_mod_completions._kit import AssignMembers
from tl_mod_completions.members import travelers_of
from tl_mod_completions.sections import system_sections
from tl_mod_completions.testing import REPO
from tl_mod_quality.errors import MSG_CATEGORY_A
from tl_mod_route.errors import (
    MSG_LINKED,
    MSG_SHEET_ENDED,
    MSG_WAIVE_UNDONE,
    RouteStateError,
)
from tl_mod_route.handlers.common import facts_of
from tl_mod_route.subject_reads import StepNow
from tl_mod_schemareg.handlers.adoption import AdoptSchemaPackage, handle_adopt_schema_package
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    SubmitSchemaPackage,
)
from tl_mod_schemareg.testing import ADMIN, BASE, RegistryWorld
from tl_schema.registry import PackageError
from tl_testkit.forms.forms_world import World as Forms
from tl_testkit.forms.forms_world import answer
from tl_testkit.quality.insp_world import answers as inspected
from tl_testkit.quality.insp_world import coded_checklist
from tl_testkit.quality.punch_world import SCOPE

ROUTES_PACKAGE = REPO / "schema" / "fixtures" / "packages" / "co.acme.quality-routes@1.2.0.yaml"
ACTS = ("record", "confirm", "waive")


@dataclass
class Plant:
    """A subsystem with one finished pump: nothing holds its certificate."""

    world: CompletionsWorld
    system: str
    sub: str
    pump: str
    mc: str  # the subsystem's turnover traveler

    def add(self, number: str, class_code: str = "Pump", *, sub: str | None = None) -> str:
        tag = self.world.tag(number, class_code)
        self.world.call("uma", "AssignMembers", system=sub or self.sub, tags=number)
        return tag

    def generate(self) -> None:
        self.world.call("uma", "GenerateItrs", system=self.sub)

    def sql(self, statement: str, **params: Any) -> None:
        """A projection write, to make a state no command makes."""
        with open_uow(self.world.db) as uow:
            uow.conn().execute(text(statement), params)

    def punch(self, record: str, category: str = "A") -> str:
        made = self.world.call(
            "uma", "RaisePunchItem", subject="Guard", category=category, from_record_id=record
        )
        return str(made.stream_id)

    def checks(self, sub: str | None = None, who: str | None = None) -> dict[str, holds.Check]:
        with open_uow(self.world.db, readonly=True) as uow:
            conn = uow.conn()
            viewer = cf.LOWEST if who is None else cf.viewer_for_actor(conn, f"user:{who}")
            with cf.use_viewer(viewer):
                found = holds.checks_of(conn, [sub or self.sub])[sub or self.sub]
        return {c.name: c for c in found}

    def failing(self, sub: str | None = None) -> set[str]:
        return {name for name, c in self.checks(sub).items() if not c.ok}

    def blockers(self, *subs: str) -> dict[str, set[str]]:
        with open_uow(self.world.db, readonly=True) as uow:
            return holds.blockers(uow.conn(), subs or (self.sub,))

    def sheet(self, value: str = "yes", who: str = "rob") -> Callable[[], None]:
        """Submit the walkdown now; the answer records the step with it."""
        evidence = {"submission_id": self.world.walkdown(self.mc, who, value)}

        def record() -> None:
            self.world.step(who, self.mc, "mc", evidence=evidence)

        return record

    def record(self, value: str = "yes", who: str = "rob") -> None:
        self.sheet(value, who)()

    def confirm(self, who: str = "con2", attempt: int = 1) -> None:
        self.world.call(
            who,
            "ConfirmStep",
            traveler_id=self.mc,
            step_key="mc",
            attempt=attempt,
            seen_fact_event_ids=self.world.fact_ids(self.mc, "mc", attempt),
            attest_hash=self.world.code(self.mc, who=who),
        )

    def waive(self, who: str = "con", attempt: int = 1) -> None:
        self.world.call(
            who,
            "WaiveStep",
            traveler_id=self.mc,
            step_key="mc",
            attempt=attempt,
            reason="not needed",
            attest_hash=self.world.code(self.mc, who=who),
        )

    def refuse(self, who: str = "con2") -> None:
        self.world.call(
            who, "RefuseStep", traveler_id=self.mc, step_key="mc", attempt=1, reason="again"
        )

    def held(self, act: Callable[[], None]) -> None:
        """The act is refused with the route's fixed text and writes nothing."""
        events = self.world.count("events")
        with pytest.raises(RouteStateError) as caught:
            act()
        assert str(caught.value) == MSG_LINKED
        assert self.world.count("events") == events


@pytest.fixture
def plant(world: CompletionsWorld) -> Plant:
    return planted(world)


def planted(world: CompletionsWorld) -> Plant:
    world.editions()
    world.grant("con", "quality", "superuser")
    world.grant("con2", "quality", "superuser")
    system = world.system()
    sub = world.subsystem(system)
    made = Plant(world, system, sub, "", world.traveler_of(sub))
    made.pump = made.add("47-P-0001")
    made.generate()
    world.finish_itrs(made.pump)
    return made


def _publish_issue_routes(world: CompletionsWorld) -> None:
    registry = RegistryWorld(world.db)
    content = ROUTES_PACKAGE.read_text(encoding="utf-8")
    made = str(registry.do(DraftSchemaPackage, content=content).stream_id)
    registry.do(AnalyseSchemaPackage, package_id=made)
    registry.do(SubmitSchemaPackage, package_id=made)
    registry.do(ApproveSchemaPackage, ADMIN, package_id=made)
    registry.do(PublishSchemaPackage, ADMIN, package_id=made)
    command = AdoptSchemaPackage(
        **{**BASE, "actor": ADMIN},
        project=SCOPE.partition(":")[2],
        package="co.acme.quality-routes",
        version="1.2.0",
    )
    with open_uow(world.db) as uow:
        handle_adopt_schema_package(uow, command)


def _deficiency(plant: Plant, about: str) -> str:
    _publish_issue_routes(plant.world)
    made = plant.world.call(
        "uma", "RaiseIssue", issue_type="deficiency", title="Loose", about_id=about, category="A"
    )
    return str(made.stream_id)


def _close(plant: Plant, issue: str) -> None:
    world = plant.world
    template = world.scalar("SELECT id FROM cur_forms_template WHERE form_code = 'deficiency-fix'")
    Forms(world.db).call(
        "rob",
        "SubmitForm",
        template_id=str(template),
        subject_id=issue,
        answers=[answer("done", "tightened")],
    )
    for step, doer, checker in (("fix", "rob", "con"), ("verify", "con", "con2")):
        world.call(doer, "RecordIssueStep", issue=issue, step=step)
        traveler = world.scalar("SELECT traveler_id FROM cur_quality_issue WHERE id = :i", i=issue)
        version = world.version(str(traveler))
        world.call(checker, "SignIssueStep", issue=issue, step=step, traveler_version=version)


# --- what holds ----------------------------------------------------------------------------------


@contextmanager
def changed_packages(monkeypatch: pytest.MonkeyPatch, change: str) -> Iterator[None]:
    """The packages in force as the member reads find them: with a second Motor route
    (``two_routes``), or with one more package that cannot be read (``unreadable``)."""
    real = get_provider()

    class Ref:
        name, version = "co.test.broken", "1.0.0"

    class Provider:
        def effective(self, scope: str) -> Any:
            refs = list(real.effective(scope).packages)
            if change == "unreadable":
                refs.append(Ref())  # type: ignore[arg-type]
            return type("Effective", (), {"packages": refs})

        def registry(self) -> Any:
            return self

        def get(self, name: str, version: str) -> Any:
            if name == Ref.name:
                raise PackageError("unreadable")
            doc = real.registry().get(name, version)  # type: ignore[attr-defined]
            motors = [r for r in doc.routes if r.id == "itr-motor"]
            if change != "two_routes" or not motors:
                return doc
            second = motors[0].model_copy(update={"id": "itr-motor-b"})
            return doc.model_copy(update={"routes": [*doc.routes, second]})

    monkeypatch.setattr(completions_members, "get_provider", Provider)
    yield


def _no_member(p: Plant) -> None:
    p.world.call("uma", "RemoveMembers", system=p.sub, tags="47-P-0001", reason="moved")


def _due(p: Plant) -> None:
    p.add("47-P-0002")


def _other_route(p: Plant) -> None:
    """A finished pump traveler on a tag that is now a motor."""
    tag = p.add("47-P-0002")
    p.generate()
    p.world.finish_itrs(tag)
    p.sql("UPDATE cur_engineering_tag SET class_code = 'Motor' WHERE id = :i", i=tag)


def _ambiguous(p: Plant) -> None:
    p.add("47-M-0001", "Motor")


def _ended(p: Plant) -> None:
    tag = p.add("47-P-0002")
    p.generate()
    p.world.finish_itrs(tag)
    p.world.rename(tag, "47-P-0009")


def _no_class(p: Plant) -> None:
    tag = p.add("47-V-0001", "Vessel")
    p.sql("UPDATE cur_engineering_tag SET class_code = NULL WHERE id = :i", i=tag)


def _only_a_vessel(p: Plant) -> None:
    _no_member(p)
    p.add("47-V-0001", "Vessel")


def _incomplete(p: Plant) -> None:
    """Every step confirmed, but the traveler cannot be read in full."""
    p.sql(
        "UPDATE cur_route_traveler SET gate_inspections_json = :v WHERE id = :i",
        v='{"ghost": "x"}',
        i=p.world.traveler_of(p.pump),
    )


def _unconfirmed(p: Plant) -> None:
    tag = p.add("47-P-0002")
    p.generate()
    traveler = p.world.traveler_of(tag)
    p.world.itr_step(traveler, "a-install")
    p.world.itr_step(traveler, "a-align", confirm=False)


def _punch_on_the_subsystem(p: Plant) -> None:
    p.punch(p.sub)


def _punch_on_a_member(p: Plant) -> None:
    p.punch(p.pump)


def _punch_cleared(p: Plant) -> None:
    p.world.call("con", "ClearPunchItem", punch_item=p.punch(p.pump), note="fitted")


def _deficiency_on_the_subsystem(p: Plant) -> None:
    _deficiency(p, p.sub)


def _deficiency_on_a_member(p: Plant) -> None:
    _deficiency(p, p.pump)


def _deficiency_on_an_itr_traveler(p: Plant) -> None:
    _deficiency(p, p.world.traveler_of(p.pump))


def _failed_inspection(p: Plant, subject: str) -> tuple[str, str]:
    """A hold point of ``subject`` fails: its category A item is raised from that same record.
    The inspection and the item."""
    call = p.world.call
    made = call("uma", "PlanInspection", title="Flange", subject_id=subject, point="hold")
    inspection, checklist = str(made.stream_id), coded_checklist(p.world, "flange", title="Flange")
    call(
        "uma",
        "ScheduleInspection",
        inspection=inspection,
        checklist=checklist,
        scheduled_for="2026-12-01",
        inspector="M. Roy",
    )
    call("rob", "RecordInspectionResult", inspection=inspection, answers=inspected(q1="no"))
    return inspection, str(p.world.scalar("SELECT max(id) FROM cur_quality_punch_item"))


def _void_item(p: Plant, item: str) -> None:
    p.world.call("con", "VoidPunchItem", punch_item=item, reason="replaced")


def _failed_inspection_of_an_item_of_an_itr_traveler(p: Plant) -> None:
    """The first item is voided, so only the one raised from it is left."""
    _, first = _failed_inspection(p, p.world.traveler_of(p.pump))
    _failed_inspection(p, first)
    _void_item(p, first)


def _three_failed_inspections_in_a_row(p: Plant) -> None:
    about = p.pump
    for last in (False, False, True):
        about, item = _failed_inspection(p, about)
        if not last:
            _void_item(p, item)


def _failed_inspection_of_an_itr_traveler(p: Plant) -> None:
    _failed_inspection(p, p.world.traveler_of(p.pump))


def _failed_inspection_of_the_turnover_traveler(p: Plant) -> None:
    _failed_inspection(p, p.mc)


#: case -> what makes the hold, and the check that says so
CASES: dict[str, tuple[Callable[[Plant], None], set[str]]] = {
    "no member": (_no_member, {"tags", "itrs"}),
    "due": (_due, {"itrs"}),
    "other route": (_other_route, {"itrs"}),
    "ambiguous": (_ambiguous, {"itrs"}),
    "ended": (_ended, {"current"}),
    "no class": (_no_class, {"itrs"}),
    "only a vessel": (_only_a_vessel, {"itrs"}),
    "incomplete traveler": (_incomplete, {"itrs"}),
    "unconfirmed ITR step": (_unconfirmed, {"itrs"}),
    "punch A on the subsystem": (_punch_on_the_subsystem, {"category_a"}),
    "punch A on a member": (_punch_on_a_member, {"category_a"}),
    "punch A cleared": (_punch_cleared, {"category_a"}),
    "deficiency on the subsystem": (_deficiency_on_the_subsystem, {"category_a"}),
    "deficiency on a member": (_deficiency_on_a_member, {"category_a"}),
    "deficiency on an ITR traveler": (_deficiency_on_an_itr_traveler, {"category_a"}),
    "failed inspection of an ITR traveler": (
        _failed_inspection_of_an_itr_traveler,
        {"category_a"},
    ),
    "failed inspection of an item of an ITR traveler": (
        _failed_inspection_of_an_item_of_an_itr_traveler,
        {"category_a"},
    ),
    "three failed inspections in a row": (_three_failed_inspections_in_a_row, {"category_a"}),
    "failed inspection of the turnover traveler": (
        _failed_inspection_of_the_turnover_traveler,
        {"category_a"},
    ),
    "unreadable package": (lambda p: None, {"readable", "itrs"}),
}


@pytest.mark.parametrize("act", ACTS)
@pytest.mark.parametrize("case", CASES)
def test_the_signature_is_held_and_nothing_is_written(
    plant: Plant, monkeypatch: pytest.MonkeyPatch, case: str, act: str
) -> None:
    """Record, confirm and waive are each refused; a confirm also when the hold came after the
    record."""
    make, failing = CASES[case]
    if act == "confirm":
        plant.record()
    make(plant)
    change = {"ambiguous": "two_routes", "unreadable package": "unreadable"}.get(case, "")
    with changed_packages(monkeypatch, change):
        assert plant.failing() == failing
        assert plant.blockers() == {plant.sub: {"mc"}}
        acts = {"confirm": plant.confirm, "waive": plant.waive}
        plant.held(plant.sheet() if act == "record" else acts[act])


def test_what_does_not_hold_lets_the_certificate_be_signed(plant: Plant) -> None:
    """A vessel beside finished pumps, a category B item, a verified or void one, a closed
    deficiency, an item of another subsystem or of a manually linked tag, a waived ITR step."""
    world = plant.world
    plant.add("47-V-0001", "Vessel")
    plant.punch(plant.pump, "B")
    verified = plant.punch(plant.pump)
    world.call("con", "ClearPunchItem", punch_item=verified, note="fitted")
    world.call("con2", "VerifyPunchItem", punch_item=verified)
    world.call("con", "VoidPunchItem", punch_item=plant.punch(plant.sub), reason="twice")
    _close(plant, _deficiency(plant, plant.pump))
    other = world.subsystem(plant.system, key="200-02")
    plant.punch(plant.add("47-P-0007", sub=other))
    plant.punch(other)
    manual = world.tag("47-P-0008", "Pump")
    world.manual_link(manual, plant.sub)
    plant.punch(manual)
    waived = plant.add("47-P-0002")
    plant.generate()
    traveler = world.traveler_of(waived)
    world.itr_step(traveler, "a-install")
    world.call(
        "con", "WaiveStep", traveler_id=traveler, step_key="a-align", attempt=1, reason="n/a"
    )
    assert plant.failing() == set()
    assert plant.blockers() == {}
    checks = plant.checks()
    assert [c.name for c in checks.values()] == [
        "readable",
        "tags",
        "current",
        "itrs",
        "sheets",
        "category_a",
        "walkdown",
    ]
    assert (checks["tags"].done, checks["tags"].total) == (3, None)
    assert (checks["itrs"].done, checks["itrs"].total, checks["itrs"].items) == (2, 2, ())
    plant.record()
    plant.confirm()
    assert world.state_of(plant.mc, "Open") == "Complete"


@pytest.mark.parametrize("kind", ["punch", "deficiency"])
def test_an_edit_ends_the_hold_for_a_controller_and_not_for_a_user(plant: Plant, kind: str) -> None:
    """``uma`` raised the item and holds no quality controller word."""
    if kind == "punch":
        name, on = "EditPunchItem", {"punch_item": plant.punch(plant.pump)}
    else:
        name, on = "EditIssue", {"issue": _deficiency(plant, plant.pump)}
    events = plant.world.count("events")
    with pytest.raises(ForbiddenError) as caught:
        plant.world.call("uma", name, **on, category="B")
    assert str(caught.value) == MSG_CATEGORY_A
    assert plant.world.count("events") == events
    assert plant.blockers() == {plant.sub: {"mc"}}
    plant.world.call("con", name, **on, category="B")
    assert plant.blockers() == {}


def test_the_checks_count_and_name_what_holds(plant: Plant) -> None:
    plant.add("47-P-0003")
    plant.add("47-P-0002")
    item = plant.punch(plant.pump)
    key = str(plant.world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=item))
    checks = plant.checks()
    assert checks["itrs"][3:] == (1, 3, ("47-P-0002", "47-P-0003"))
    assert checks["category_a"][3:] == (1, None, (key,))
    assert checks["current"][3:] == (0, None, ())


def test_a_system_and_a_subsystem_with_no_live_traveler_hold_no_step(plant: Plant) -> None:
    empty = plant.world.subsystem(plant.system, key="200-02")
    with open_uow(plant.world.db, readonly=True) as uow:
        found = holds.checks_of(uow.conn(), [plant.system, empty])
    assert set(found) == {empty}
    assert plant.blockers(plant.system, empty) == {empty: {"mc"}}
    plant.sql(
        "UPDATE cur_core_record SET voided = :v WHERE id = :i",
        v=True,
        i=plant.world.traveler_of(empty),
    )
    assert plant.blockers(plant.system, empty) == {}


def test_every_signed_step_is_held_and_every_step_of_a_lost_route(
    plant: Plant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Never the key ``mc`` by name: a later version of the route must not open by a new key."""
    _due(plant)
    real = travelers_of
    lost = False

    def travelers(conn: Any, ids: Any) -> Any:
        found = real(conn, ids)
        if plant.sub not in found:
            return found
        mine = found[plant.sub]
        steps = (*mine.steps, StepNow("later", "ready", 1, None))
        assert mine.route is not None
        [mc] = mine.route.steps
        route = mine.route.model_copy(
            update={"steps": [mc, mc.model_copy(update={"key": "later", "sign": None})]}
        )
        return {plant.sub: replace(mine, steps=steps, route=None if lost else route)}

    monkeypatch.setattr(completions_members, "travelers_of", travelers)
    assert plant.blockers() == {plant.sub: {"mc"}}
    lost = True
    assert plant.blockers() == {plant.sub: {"mc", "later"}}


# --- the walkdown --------------------------------------------------------------------------------


def test_a_walkdown_with_a_failed_answer_is_recorded_but_not_signed(plant: Plant) -> None:
    plant.record("no")
    assert plant.failing() == {"walkdown"}
    plant.held(plant.confirm)
    plant.held(plant.waive)
    plant.refuse()
    assert plant.world.step_state(plant.mc, "mc") == "ready"


def test_the_newest_walkdown_of_the_attempt_counts_for_both_answers(plant: Plant) -> None:
    plant.record("yes")
    plant.record("no", "uma")
    plant.held(plant.confirm)
    plant.record("yes", "con")
    assert plant.failing() == set()
    plant.confirm()
    assert plant.world.state_of(plant.mc, "Open") == "Complete"


def test_a_refusal_and_a_new_walkdown_clear_the_hold(plant: Plant) -> None:
    plant.record("no")
    plant.refuse()
    plant.record("yes")
    plant.confirm(attempt=2)
    assert plant.world.state_of(plant.mc, "Open") == "Complete"


@pytest.mark.parametrize(
    ("command", "words"),
    [("ReturnFormSubmission", {"note": "redo"}), ("VoidFormSubmission", {"reason": "wrong"})],
)
def test_a_sheet_returned_or_voided_after_the_record_holds(
    plant: Plant, command: str, words: dict[str, str]
) -> None:
    plant.record()
    sheet = plant.world.scalar(
        "SELECT id FROM cur_forms_submission WHERE subject_id = :s", s=plant.mc
    )
    Forms(plant.world.db).call("ada", command, submission_id=str(sheet), **words)
    assert plant.failing() == {"walkdown"}
    plant.held(plant.confirm)
    plant.held(plant.waive)


def test_a_sheet_returned_before_it_is_recorded_holds(plant: Plant) -> None:
    record = plant.sheet()
    sheet = plant.world.scalar(
        "SELECT id FROM cur_forms_submission WHERE subject_id = :s", s=plant.mc
    )
    Forms(plant.world.db).call("ada", "ReturnFormSubmission", submission_id=str(sheet), note="redo")
    record()
    assert plant.failing() == {"walkdown"}
    plant.held(plant.confirm)
    plant.held(plant.waive)


# --- a certificate step is recorded before it is waived ------------------------------------------


def _not_waived(plant: Plant, attempt: int, who: str = "con2") -> None:
    events = plant.world.count("events")
    with pytest.raises(RouteStateError) as caught:
        plant.waive(who, attempt)
    assert str(caught.value) == MSG_WAIVE_UNDONE
    assert plant.world.count("events") == events


def test_a_certificate_step_never_recorded_is_not_waived(plant: Plant) -> None:
    assert plant.failing() == set()
    _not_waived(plant, 1, "con")


def test_a_refused_walkdown_is_recorded_again_before_the_step_is_waived(plant: Plant) -> None:
    plant.record("no")
    plant.refuse("con2")
    _not_waived(plant, 2)
    plant.record("yes")
    plant.waive("con2", 2)
    assert plant.world.state_of(plant.mc, "Open") == "Complete"


def test_an_issue_step_is_not_confirmed_on_the_route_with_a_voided_sheet(plant: Plant) -> None:
    """Quality's sign says a changed form itself; the route's own confirm asks the sheet."""
    world = plant.world
    issue = _deficiency(plant, plant.pump)
    template = world.scalar("SELECT id FROM cur_forms_template WHERE form_code = 'deficiency-fix'")
    sheet = Forms(world.db).call(
        "rob",
        "SubmitForm",
        template_id=str(template),
        subject_id=issue,
        answers=[answer("done", "tightened")],
    )
    world.call("rob", "RecordIssueStep", issue=issue, step="fix")
    traveler = str(world.scalar("SELECT traveler_id FROM cur_quality_issue WHERE id = :i", i=issue))
    Forms(world.db).call(
        "ada", "VoidFormSubmission", submission_id=str(sheet.stream_id), reason="wrong"
    )
    events = world.count("events")
    with pytest.raises(RouteStateError) as caught:
        world.call(
            "con",
            "ConfirmStep",
            traveler_id=traveler,
            step_key="fix",
            attempt=1,
            seen_fact_event_ids=world.fact_ids(traveler, "fix"),
        )
    assert str(caught.value) == MSG_SHEET_ENDED
    assert world.count("events") == events


# --- what another subsystem's members are -------------------------------------------------------


def _subsystem_pair(plant: Plant) -> tuple[str, str]:
    """The planted subsystem, which holds 47-P-0001, and a second one."""
    return plant.sub, plant.world.subsystem(plant.system, key="200-02")


def test_no_key_of_a_subsystem_the_caller_does_not_read(plant: Plant) -> None:
    world = plant.world
    with open_uow(world.db) as uow:
        accounts.create_account(
            uow,
            username="bot",
            display_name="Bot",
            kind="agent",
            roles=["user"],
            password=None,
            by="svc:test",
        )
    world.grant("bot", "completions", "user")
    mine, other = _subsystem_pair(plant)
    for hidden, words in (
        (False, "47-P-0001 is already in subsystem 200-01"),
        (True, "47-P-0001 is already in another subsystem"),
    ):
        with _classed_system(plant, mine) if hidden else nullcontext():
            events = world.count("events")
            command = AssignMembers(
                actor="agent:bot", source="mcp:bot", scope=SCOPE, system=other, tags="47-P-0001"
            )
            acts: list[Callable[[], object]] = [
                lambda: world.call("uma", "AssignMembers", system=other, tags="47-P-0001"),
                lambda command=command: proposals.submit(
                    open_backend(world.db),
                    tool="propose_members",
                    agent="agent:bot",
                    command=command,
                    summary="Assign 1 tags to 200-02",
                ),
            ]
            for act in acts:
                with pytest.raises(KitRuleError) as caught:
                    act()
                assert str(caught.value) == words
            assert world.count("events") == events


# --- what the class filter drops -----------------------------------------------------------------


@contextmanager
def _classed(
    plant: Plant, restricted: str, record_type: str, module: str, table: str
) -> Iterator[None]:
    """Give a record type a real class source: one record restricted, every other internal."""
    plant.sql("CREATE TABLE demo_tag (id TEXT PRIMARY KEY, cls TEXT)")
    for row in plant.world.rows(f"SELECT id FROM {table}"):
        plant.sql(
            "INSERT INTO demo_tag VALUES (:i, :c)",
            i=row["id"],
            c="restricted" if row["id"] == restricted else "internal",
        )
    source = ConfidentialSource(
        record_types=frozenset({record_type}),
        table="demo_tag",
        id_column="id",
        class_column="cls",
    )
    specs = [
        replace(m, confidential=(*m.confidential, source)) if m.name == module else m
        for m in load_modules()
    ]
    with use_modules(specs):
        yield


def _classed_tags(plant: Plant, restricted: str) -> AbstractContextManager[None]:
    return _classed(plant, restricted, "engineering.Tag", "engineering", "cur_engineering_tag")


READERS = ("con2", "dora", "ada")  # a plain user, a document controller, an admin


@pytest.fixture
def cleared(plant: Plant) -> Plant:
    """Readers of three clearances who may all confirm a certificate."""
    plant.world.person("dora", ("user", "document_controller"))
    for who in ("dora", "ada"):
        for module in ("route", "completions"):
            plant.world.grant(who, module, "superuser")
    return plant


def _shut_for_all(plant: Plant, *told_apart: str) -> None:
    """One answer for every reader, no number, no item, and each is refused."""
    answers = [plant.checks(who=who) for who in READERS]
    assert answers[0] == answers[1] == answers[2] == plant.checks()
    assert not answers[0]["readable"].ok
    assert all((c.done, c.total, c.items) == (None, None, ()) for c in answers[0].values())
    for word in told_apart:
        assert word not in str(answers[0])
    for who in READERS:
        plant.held(lambda who=who: plant.confirm(who))


def test_a_restricted_member_holds_for_every_reader_and_is_not_told(cleared: Plant) -> None:
    tag = cleared.add("47-P-0002")
    cleared.generate()
    cleared.world.finish_itrs(tag)
    item = cleared.punch(tag, "B")
    key = str(cleared.world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=item))
    cleared.record()
    assert cleared.failing() == set()
    with _classed_tags(cleared, tag):
        _shut_for_all(cleared, "47-P-0002", key, tag)
        cleared.held(cleared.waive)


def _classed_system(plant: Plant, restricted: str) -> AbstractContextManager[None]:
    return _classed(
        plant, restricted, "completions.System", "completions", "cur_completions_system"
    )


def test_a_restricted_subsystem_is_signed_by_nobody(cleared: Plant) -> None:
    """A reader who reads it is refused with the hold's text; one who does not gets the refusal of
    a traveler that is not there."""
    cleared.record()
    before = cleared.world.count("events")
    with _classed_system(cleared, cleared.sub):
        for who in ("dora", "ada"):
            cleared.held(lambda who=who: cleared.confirm(who))
        with pytest.raises(RecordNotFoundError):
            cleared.confirm("con2")
        with open_uow(cleared.world.db, readonly=True) as uow:
            assert holds.checks_of(uow.conn(), [cleared.sub]) == {}
    assert cleared.world.count("events") == before
    cleared.confirm("dora")


def test_a_restricted_subsystem_holds_no_other_subsystem(cleared: Plant) -> None:
    other = cleared.world.subsystem(cleared.system, key="200-02")
    with _classed_system(cleared, other):
        with open_uow(cleared.world.db, readonly=True) as uow:
            conn = uow.conn()
            with cf.use_viewer(cf.viewer_for_actor(conn, "user:dora")):
                assert holds.blockers(conn, [cleared.sub, other]) == {other: {"mc"}}
            with cf.use_viewer(cf.LOWEST), pytest.raises(ModuleHookError):
                holds.blockers(conn, [cleared.sub, other])


def test_a_member_link_whose_tag_row_is_missing_holds(cleared: Plant) -> None:
    tag = cleared.add("47-V-0001", "Vessel")
    cleared.record()
    cleared.sql("DELETE FROM cur_engineering_tag WHERE id = :i", i=tag)
    assert cleared.failing() == {"readable"}
    _shut_for_all(cleared, "47-V-0001", tag)


def test_a_dropped_member_traveler_reads_as_not_generated(plant: Plant) -> None:
    plant.sql("DELETE FROM cur_core_subject WHERE id = :i", i=plant.world.traveler_of(plant.pump))
    assert plant.failing() == {"itrs"}
    plant.held(plant.sheet())


def test_a_restricted_walkdown_sheet_holds_for_every_reader(cleared: Plant) -> None:
    cleared.record()
    cleared.sql(
        "UPDATE cur_forms_submission SET answer_class = 'restricted' WHERE subject_id = :s",
        s=cleared.mc,
    )
    assert cleared.failing() == {"walkdown"}
    for who in READERS:
        assert cleared.checks(who=who) == cleared.checks()
        cleared.held(lambda who=who: cleared.confirm(who))


def test_a_walkdown_whose_template_is_dropped_holds(plant: Plant) -> None:
    plant.record()
    plant.sql(
        "DELETE FROM cur_core_subject WHERE id IN "
        "(SELECT id FROM cur_forms_template WHERE form_code = 'mc-walkdown')"
    )
    assert plant.failing() == {"walkdown"}
    plant.held(plant.confirm)


def test_a_dropped_item_holds_and_is_not_told(cleared: Plant) -> None:
    cleared.record()
    item = cleared.punch(cleared.pump)
    key = str(cleared.world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=item))
    cleared.sql("DELETE FROM cur_core_subject WHERE id = :i", i=item)
    assert cleared.failing() == {"readable"}
    _shut_for_all(cleared, key, item)


# --- cost ----------------------------------------------------------------------------------------


def _statements(plant: Plant, *subs: str) -> tuple[int, int]:
    with open_uow(plant.world.db, readonly=True) as uow:
        conn = uow.conn()
        with count_statements(conn) as checks:
            holds.checks_of(conn, subs)
        with count_statements(conn) as held:
            holds.blockers(conn, subs)
    return len(checks), len(held)


def test_the_statements_do_not_grow_with_the_tags(plant: Plant) -> None:
    for n in (2, 3):
        plant.add(f"47-P-{n:04d}")
    plant.generate()
    few = _statements(plant, plant.sub)
    for n in range(4, 61):
        plant.add(f"47-P-{n:04d}")
    plant.generate()
    plant.generate()
    assert plant.checks()["tags"].done == 60
    assert _statements(plant, plant.sub) == few


def test_the_statements_do_not_grow_with_the_subsystems(plant: Plant) -> None:
    subs = [plant.sub]
    for n in range(2, 6):
        subs.append(plant.world.subsystem(plant.system, key=f"200-{n:02d}"))
        tag = plant.add(f"47-P-{n:04d}", sub=subs[-1])
        plant.world.call("uma", "GenerateItrs", system=subs[-1])
        plant.world.itr_step(plant.world.traveler_of(tag), "a-install")  # its sheet is read too
    assert _statements(plant, *subs) == _statements(plant, plant.sub)


def test_a_walkdown_recorded_without_a_sheet_holds(
    plant: Plant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The step asks for a sheet today; a fact that names none must still not be signed."""
    plant.record()
    real = facts_of
    monkeypatch.setattr(
        holds, "facts_of", lambda c, t: [replace(f, submission_id=None) for f in real(c, t)]
    )
    assert plant.failing() == {"walkdown"}
    plant.held(plant.confirm)


@pytest.mark.parametrize("case", [*CASES, None])
def test_the_page_says_blocked_exactly_when_the_signature_is_held(
    plant: Plant, monkeypatch: pytest.MonkeyPatch, case: str | None
) -> None:
    """``case`` ``None``: nothing holds, and no row says ``blocked``."""
    if case is not None:
        CASES[case][0](plant)
    change = {"ambiguous": "two_routes", "unreadable package": "unreadable"}.get(case or "", "")
    with changed_packages(monkeypatch, change):
        with open_uow(plant.world.db, readonly=True) as uow:
            found = system_sections(uow.conn(), SCOPE, {"id": plant.sub, "kind": "subsystem"})
        (before,) = [s for s in found if s.name == "before-mc"]
        blocked = [row[0] for row in before.rows if row[1] == "blocked"]
        assert bool(plant.blockers()) == bool(blocked) == (case is not None)
