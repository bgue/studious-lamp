"""RecordStep (P2-RT1 S3): readiness, the first fact, corroboration, the refusals."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from tl_core.auth.errors import ForbiddenError
from tl_core.services.errors import RecordNotFoundError
from tl_mod_assign.testing import RtWorld, now, write_package
from tl_mod_route import errors as e
from tl_mod_route.commands import RecordStep
from tl_mod_route.readiness import (
    InspectionFact,
    StepRow,
    StepSpec,
    effective_states,
)
from tl_testkit.quality.punch_world import SCOPE


def _json(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


# --- readiness ---------------------------------------------------------------------------------


def test_pour_is_not_ready_before_the_hold_is_verified_and_ready_after(world: RtWorld) -> None:
    traveler = world.traveler()
    views = world.views(traveler)
    assert views["formwork"].state == "ready" and views["rebar"].state == "ready"
    assert views["pour"].state == "not_ready" and views["pour"].why == "after"
    assert views["cure"].state == "not_ready" and views["cure"].why == "after"
    assert "cold-weather-protection" not in views
    world.verify_gate(traveler)
    after = world.views(traveler)
    assert after["client-hold"].state == "confirmed"
    assert after["pour"].state == "ready"
    # ready is computed: no row holds it
    assert {r["state"] for r in world.step_rows(traveler).values()} == {"not_ready"}


def test_a_failing_gate_result_is_a_failed_step_and_the_pour_stays_blocked(world: RtWorld) -> None:
    traveler = world.traveler()
    world.verify_gate(traveler, result="no")
    views = world.views(traveler)
    assert views["client-hold"].state == "failed"
    assert views["pour"].state == "not_ready" and views["pour"].why == "after"


def test_the_pour_waits_for_the_gate_even_when_the_earlier_steps_are_done(world: RtWorld) -> None:
    traveler = world.traveler()
    world.step("rob", traveler, "formwork")
    with pytest.raises(e.RouteStateError, match=e.MSG_NOT_READY):
        world.step("rob", traveler, "pour", quantity="12")


def test_effective_states_is_pure_and_never_ready_for_a_held_or_done_step() -> None:
    steps = [
        StepSpec("a"),
        StepSpec("g", gate=True, inspection=True),
        StepSpec("b", after=("a",)),
        StepSpec("x", included=False),
        StepSpec("c", after=("x",)),
    ]
    rows = {"a": StepRow(1, "done"), "b": StepRow(1, "not_ready"), "c": StepRow(1, "held")}
    out = effective_states(steps, rows, {"g": InspectionFact("Verified", "accept")}, False)
    assert [(v.key, v.state) for v in out] == [
        ("a", "done"),
        ("g", "confirmed"),
        ("b", "ready"),
        ("c", "held"),
    ]
    # a blocking constraint holds every step that would be ready; the rest keep their state
    held = effective_states(steps, rows, {"g": InspectionFact("Verified", "accept")}, True)
    assert [(v.key, v.state, v.why) for v in held][2] == ("b", "not_ready", "blocked")
    assert held[0].state == "done"
    # an excluded `after` step does not hold a step
    assert (
        effective_states([StepSpec("x", False), StepSpec("c", after=("x",))], {}, {}, False)[
            0
        ].state
        == "ready"
    )
    # a cancelled inspection never makes its step ready
    cancelled = effective_states(
        [StepSpec("g", inspection=True, gate=True)], {}, {"g": InspectionFact("Cancelled")}, False
    )
    assert cancelled[0].state == "not_ready" and cancelled[0].why == "inspection_cancelled"


# --- the first fact ----------------------------------------------------------------------------


def test_the_first_fact_is_stamped_and_takes_the_traveler_in_progress(world: RtWorld) -> None:
    traveler = world.traveler()
    at = now() - timedelta(hours=2)
    made = world.step("rob", traveler, "formwork", done_at=at)
    types = [ev.event_type for ev in made.events]
    assert types[0] == "Step.Recorded" and "Workflow.Transitioned" in types[-1] or len(types) >= 2
    row = world.step_rows(traveler)[("formwork", 1)]
    assert row["state"] == "done"
    assert _json(row["recorded_by_json"]) == ["user:rob"]
    assert _json(row["fact_event_ids_json"]) == [made.events[0].event_id]
    assert world.state(traveler) == "In progress"
    payload = world.rows(
        "SELECT payload FROM events WHERE event_id = :i", i=made.events[0].event_id
    )
    fact = _json(payload[0]["payload"])
    assert fact["recorded_by"] == "user:rob" and fact["proposal"] is None
    assert fact["attempt"] == 1 and fact["done_at"].startswith(at.strftime("%Y-%m-%dT%H:%M"))
    assert world.step_state(traveler, "formwork") == "done"


def test_a_body_cannot_name_the_recorder_or_a_proposal() -> None:
    for field in ("recorded_by", "proposal", "confirmed_by", "actor_roles"):
        with pytest.raises(ValidationError):
            RecordStep.model_validate(
                {
                    "actor": "user:rob",
                    "source": "t",
                    "scope": SCOPE,
                    "traveler_id": "x",
                    "step_key": "y",
                    field: "user:ada",
                }
            )


def test_the_actor_is_the_recorder_whatever_the_body_says(world: RtWorld) -> None:
    traveler = world.traveler()
    world.step("rob", traveler, "rebar")
    assert _json(world.step_rows(traveler)[("rebar", 1)]["recorded_by_json"]) == ["user:rob"]


def test_a_quantity_is_needed_exactly_where_the_step_has_one(world: RtWorld) -> None:
    traveler = world.ready_pour()
    with pytest.raises(e.RouteRuleError, match=e.MSG_QUANTITY_NEEDED):
        world.step("rob", traveler, "pour")
    with pytest.raises(e.RouteRuleError, match=e.MSG_NO_QUANTITY):
        world.step("rob", traveler, "formwork", quantity="1")
    world.step("rob", traveler, "pour", quantity="12")
    assert world.step_rows(traveler)[("pour", 1)]["quantity"] in ("12", "12.000")


def test_the_late_window_and_the_future(world: RtWorld) -> None:
    traveler = world.traveler()
    events = world.count("events")
    with pytest.raises(e.RouteRuleError, match=e.MSG_TOO_LATE):
        world.step("rob", traveler, "formwork", done_at=now() - timedelta(hours=73))
    with pytest.raises(e.RouteRuleError, match=e.MSG_FUTURE):
        world.step("rob", traveler, "formwork", done_at=now() + timedelta(minutes=10))
    assert world.count("events") == events
    world.step("rob", traveler, "formwork", done_at=now() - timedelta(hours=71))
    world.step("rob", traveler, "rebar", done_at=now() + timedelta(minutes=2))


def test_a_blocking_constraint_of_phase_start_refuses_the_first_fact(world: RtWorld) -> None:
    traveler = world.traveler()
    world.block(traveler)
    views = world.views(traveler)
    assert views["formwork"].state == "not_ready" and views["formwork"].why == "blocked"
    events = world.count("events")
    with pytest.raises(e.RouteStateError, match=e.MSG_BLOCKED):
        world.step("rob", traveler, "formwork")
    assert world.count("events") == events and world.state(traveler) == "Open"


def test_an_advisory_constraint_does_not_block(world: RtWorld) -> None:
    traveler = world.traveler()
    world.advisory(traveler, who="con")
    world.step("rob", traveler, "formwork")
    assert world.state(traveler) == "In progress"


def test_an_inspection_step_a_missing_step_and_an_excluded_step_are_refused(world: RtWorld) -> None:
    traveler = world.traveler()
    with pytest.raises(e.RouteRuleError, match=e.MSG_INSPECTION_STEP):
        world.step("rob", traveler, "client-hold")
    with pytest.raises(e.RouteRuleError, match=e.MSG_NO_STEP):
        world.step("rob", traveler, "cold-weather-protection")
    with pytest.raises(e.RouteRuleError, match=e.MSG_NO_STEP):
        world.step("rob", traveler, "nope")


# --- corroboration ----------------------------------------------------------------------------


def test_the_same_account_may_not_record_an_attempt_twice(world: RtWorld) -> None:
    traveler = world.traveler()
    world.step("rob", traveler, "formwork")
    with pytest.raises(e.RouteStateError, match=e.MSG_ALREADY_RECORDED):
        world.step("rob", traveler, "formwork")


def test_a_second_account_corroborates_and_the_first_fact_counts(world: RtWorld) -> None:
    traveler = world.ready_pour()
    first = world.step("rob", traveler, "pour", quantity="12")
    second = world.step("ria", traveler, "pour", quantity="12")
    row = world.step_rows(traveler)[("pour", 1)]
    assert _json(row["recorded_by_json"]) == ["user:rob", "user:ria"]
    assert _json(row["fact_event_ids_json"]) == [
        first.events[0].event_id,
        second.events[0].event_id,
    ]
    assert not row["disagrees"]
    assert world.step_state(traveler, "pour") == "done"


def test_a_disagreeing_quantity_is_kept_and_flagged(world: RtWorld) -> None:
    traveler = world.ready_pour()
    world.step("rob", traveler, "pour", quantity="12")
    world.step("ria", traveler, "pour", quantity="11")
    row = world.step_rows(traveler)[("pour", 1)]
    assert row["disagrees"]
    assert row["quantity"] in ("12", "12.000")  # the first counts
    assert world.views(traveler)["pour"].disagrees is True
    assert len(world.fact_ids(traveler, "pour")) == 2


def test_a_held_step_takes_no_fact(world: RtWorld) -> None:
    traveler = world.traveler()
    world.call("rob", "HoldStep", traveler_id=traveler, step_key="formwork", reason="wrong forms")
    with pytest.raises(e.RouteStateError, match=e.MSG_HELD):
        world.step("ria", traveler, "formwork")


# --- the refusals about who and where ----------------------------------------------------------


def test_a_hidden_a_missing_and_another_projects_traveler_answer_alike(world: RtWorld) -> None:
    hidden = world.hidden_record()
    answers: list[str] = []
    for wanted in (hidden, "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9", world.record("awp.IWP", "IWP-2")):
        with pytest.raises(RecordNotFoundError) as caught:
            world.step("rob", wanted, "formwork")
        answers.append(str(caught.value))
    assert set(answers) == {e.MSG_UNKNOWN}


def test_another_projects_traveler_answers_as_missing(world: RtWorld) -> None:
    from tl_adapters.db import open_uow
    from tl_mod_route.handlers.step import handle_record_step

    traveler = world.traveler()
    cmd = RecordStep(
        actor="user:rob",
        source="t",
        scope="project:P999",
        traveler_id=traveler,
        step_key="formwork",
    )
    with open_uow(world.db) as uow, pytest.raises(RecordNotFoundError, match=e.MSG_UNKNOWN):
        handle_record_step(uow, cmd)


def test_without_the_record_word_the_command_is_refused(world: RtWorld) -> None:
    traveler = world.traveler()
    with pytest.raises(ForbiddenError):
        world.step("vera", traveler, "formwork")


def test_an_assignment_that_does_not_give_this_person_this_step_is_a_mismatch(
    world: RtWorld,
) -> None:
    traveler = world.traveler()
    with pytest.raises(e.RouteRuleError, match=e.MSG_ASSIGNMENT_MISMATCH):
        world.step("rob", traveler, "formwork", assignment_id="01J9Z6Q4W3X2Y1V0T9S8R7Q6P9")
    # an assignment that is only offered, or that names another step or another person
    offered = str(
        world.call(
            "uma",
            "OfferAssignment",
            assignee_id="user:rob",
            window_start="2026-12-02",
            window_end="2026-12-03",
            lines=[{"kind": "step", "traveler_id": traveler, "step_key": "formwork"}],
        ).stream_id
    )
    with pytest.raises(e.RouteRuleError, match=e.MSG_ASSIGNMENT_MISMATCH):
        world.step("rob", traveler, "formwork", assignment_id=offered)
    world.call("rob", "AcceptAssignment", assignment_id=offered)
    with pytest.raises(e.RouteRuleError, match=e.MSG_ASSIGNMENT_MISMATCH):
        world.step("rob", traveler, "rebar", assignment_id=offered)
    with pytest.raises(e.RouteRuleError, match=e.MSG_ASSIGNMENT_MISMATCH):
        world.step("ria", traveler, "formwork", assignment_id=offered)
    world.step("rob", traveler, "formwork", assignment_id=offered)
    assert world.step_rows(traveler)[("formwork", 1)]["assignment_id"] == offered


# --- evidence ----------------------------------------------------------------------------------


def test_evidence_the_step_asks_for_is_checked(world: RtWorld, schema_dir: Path) -> None:
    from tl_testkit.forms.forms_world import World as Forms

    forms = Forms(world.db)
    # the route names the template by its form code, set through the real draft and publish path
    template = forms.template(form_code="pour-record")
    version = world.scalar(
        "SELECT template_version FROM cur_forms_template WHERE id = :i", i=template
    )
    write_package(schema_dir, {"form": "pour-record", "version": int(version), "min_photos": 0})
    traveler = world.traveler()
    world.verify_gate(traveler)
    other = forms.template(form_code="another-form")  # a template with another code
    wrong = str(forms.submit("rob", other).stream_id)
    uncoded = str(forms.submit("rob", forms.template()).stream_id)  # a template with no code
    events = world.count("events")
    with pytest.raises(e.RouteRuleError, match=e.MSG_EVIDENCE):
        world.step("rob", traveler, "pour", quantity="12")
    with pytest.raises(e.RouteRuleError, match=e.MSG_EVIDENCE):
        world.step(
            "rob",
            traveler,
            "pour",
            quantity="12",
            evidence={"submission_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"},
        )
    for refused in (wrong, uncoded):
        with pytest.raises(e.RouteRuleError, match=e.MSG_EVIDENCE):
            world.step("rob", traveler, "pour", quantity="12", evidence={"submission_id": refused})
    assert world.count("events") == events
    made = str(forms.submit("rob", template).stream_id)
    world.step("rob", traveler, "pour", quantity="12", evidence={"submission_id": made})
    row = world.step_rows(traveler)[("pour", 1)]
    assert _json(row["evidence_json"])["submission_id"] == made


def test_a_form_key_is_not_a_form_code(world: RtWorld, schema_dir: Path) -> None:
    """The generated ``TPL-<n>`` key no longer stands for the code: a step that names a code the
    key could spell (lower case) is not met by the template that holds that key."""
    from tl_testkit.forms.forms_world import World as Forms

    forms = Forms(world.db)
    template = forms.template()
    key = str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=template))
    version = world.scalar(
        "SELECT template_version FROM cur_forms_template WHERE id = :i", i=template
    )
    write_package(schema_dir, {"form": key.lower(), "version": int(version), "min_photos": 0})
    traveler = world.traveler()
    world.verify_gate(traveler)
    made = str(forms.submit("rob", template).stream_id)
    with pytest.raises(e.RouteRuleError, match=e.MSG_EVIDENCE):
        world.step("rob", traveler, "pour", quantity="12", evidence={"submission_id": made})


def test_the_version_of_the_step_is_checked_with_the_code(world: RtWorld, schema_dir: Path) -> None:
    """A revised template keeps its code; a submission of version 1 does not meet a step that
    pins version 2 (and the revised version, submitted, does)."""
    from tl_testkit.forms.forms_world import World as Forms

    forms = Forms(world.db)
    first = forms.template(form_code="pour-record")
    old = str(forms.submit("rob", first).stream_id)
    revised = str(forms.call("ada", "ReviseFormTemplate", template_id=first).stream_id)
    forms.call("ada", "PublishFormTemplate", template_id=revised)
    assert world.scalar("SELECT form_code FROM cur_forms_template WHERE id = :i", i=revised) == (
        "pour-record"
    )
    new = str(forms.submit("rob", revised).stream_id)
    write_package(schema_dir, {"form": "pour-record", "version": 2, "min_photos": 0})
    traveler = world.traveler()
    world.verify_gate(traveler)
    with pytest.raises(e.RouteRuleError, match=e.MSG_EVIDENCE):
        world.step("rob", traveler, "pour", quantity="12", evidence={"submission_id": old})
    world.step("rob", traveler, "pour", quantity="12", evidence={"submission_id": new})
    assert _json(world.step_rows(traveler)[("pour", 1)]["evidence_json"])["submission_id"] == new


def test_photos_the_step_needs_must_exist(world: RtWorld, schema_dir: Path) -> None:
    write_package(schema_dir, {"form": "any-form", "version": 1, "min_photos": 1})
    traveler = world.traveler()
    world.verify_gate(traveler)
    with pytest.raises(e.RouteRuleError, match=e.MSG_EVIDENCE):
        world.step("rob", traveler, "pour", quantity="12", evidence={"file_ids": ["nope"]})


def test_files_and_lots_that_do_not_exist_are_refused_on_any_step(world: RtWorld) -> None:
    traveler = world.traveler()
    with pytest.raises(e.RouteRuleError, match=e.MSG_EVIDENCE):
        world.step("rob", traveler, "formwork", evidence={"file_ids": ["nope"]})
    with pytest.raises(e.RouteRuleError, match=e.MSG_EVIDENCE):
        world.step(
            "rob", traveler, "formwork", evidence={"lot_ids": ["01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"]}
        )


def test_evidence_ids_are_checked_as_the_lowest_viewer_not_the_recorder(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The ids go into ``Step.Recorded``, which every reader of the traveler sees. A file or a lot
    only a controller can see is refused to an admin recording, as one that does not exist
    (S4 F2); the same ids a plain reader can see are kept."""
    from tl_core import confidentiality as cf
    from tl_core.services.errors import UnknownFileError
    from tl_mod_route.handlers import step as step_module

    def file_only_a_controller_sees(uow: Any, scope: str, file_id: str) -> object:
        if cf.current_viewer().level < 1 and file_id == "secret-file":
            raise UnknownFileError(file_id)
        return object()

    def lot_only_a_controller_sees(uow: Any, scope: str, lot_id: str, types: Any = None) -> object:
        if cf.current_viewer().level < 1 and lot_id == "secret-lot":
            raise RecordNotFoundError(e.MSG_UNKNOWN)
        return object()

    monkeypatch.setattr(step_module, "get_file", file_only_a_controller_sees)
    monkeypatch.setattr(step_module, "load_record", lot_only_a_controller_sees)
    world.grant("ada", "route", "superuser")  # ada is an admin: a viewer who reads restricted
    traveler = world.traveler()
    events = world.count("events")
    for evidence in ({"file_ids": ["secret-file"]}, {"lot_ids": ["secret-lot"]}):
        with pytest.raises(e.RouteRuleError, match=e.MSG_EVIDENCE):
            world.step("ada", traveler, "formwork", evidence=evidence)
    assert world.count("events") == events
    world.step("ada", traveler, "formwork", evidence={"file_ids": ["open-file"]})
    row = world.step_rows(traveler)[("formwork", 1)]
    assert _json(row["evidence_json"])["file_ids"] == ["open-file"]


def test_a_submission_a_plain_reader_cannot_read_is_refused_as_evidence(world: RtWorld) -> None:
    """The submission id goes into ``Step.Recorded`` like the file and lot ids (S4 F1): checked as
    the lowest viewer, so a submission with restricted answers answers as one never made, even to
    the admin who wrote it (an author reads their own submission whatever its class)."""
    from tl_testkit.forms.forms_world import World as Forms

    forms = Forms(world.db)
    world.grant("ada", "route", "superuser")
    traveler = world.traveler()
    secret = str(forms.submit("ada", forms.template(answer_class="restricted")).stream_id)
    events = world.count("events")
    for given in (secret, "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"):  # the same refusal as a never-made id
        with pytest.raises(e.RouteRuleError, match=e.MSG_EVIDENCE):
            world.step("ada", traveler, "formwork", evidence={"submission_id": given})
    assert world.count("events") == events
    open_one = str(forms.submit("ada", forms.template()).stream_id)
    world.step("ada", traveler, "formwork", evidence={"submission_id": open_one})
    assert _json(world.step_rows(traveler)[("formwork", 1)]["evidence_json"])["submission_id"] == (
        open_one
    )


@pytest.mark.parametrize("class_of_traveler", ["restricted", "privileged"])
def test_evidence_is_checked_as_the_lowest_viewer_who_reads_the_traveler(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch, class_of_traveler: str
) -> None:
    """S4 F2. On a traveler a plain reader cannot read, the recorder who can read it is not held to
    the plain reader's view of the files: a restricted traveler is read from level 1 up, so a file
    of that level is accepted (checked as a level 1 viewer that can never be named). A privileged
    traveler is read by named accounts, no one of whom stands for the rest: any evidence id is
    refused (fail closed) and a fact with no ids is recorded."""
    from tl_core import confidentiality as cf
    from tl_core.services.errors import UnknownFileError
    from tl_mod_route.handlers import step as step_module

    traveler = world.traveler()
    real_hidden = cf.is_hidden

    def hidden(conn: Any, record_id: str, viewer: Any = None) -> bool:
        who = viewer if viewer is not None else cf.current_viewer()
        if record_id == traveler:
            if class_of_traveler == "restricted":
                return who.level < 1
            return who.account != "user:ada"  # named: only ada
        return real_hidden(conn, record_id, viewer)

    seen: list[cf.Viewer] = []

    def file_of_level_one(uow: Any, scope: str, file_id: str) -> object:
        seen.append(cf.current_viewer())
        if cf.current_viewer().level < 1 and file_id == "secret-file":
            raise UnknownFileError(file_id)
        return object()

    from tl_mod_route.handlers.common import load_record
    from tl_mod_route.names import STOCK_LOT

    real_load = load_record

    def any_lot(uow: Any, scope: str, record_id: str, types: Any = None) -> object:
        return object() if types == (STOCK_LOT,) else real_load(uow, scope, record_id, types)

    from tl_testkit.forms.forms_world import World as Forms

    forms = Forms(world.db)
    open_submission = str(forms.submit("ada", forms.template()).stream_id)
    monkeypatch.setattr(cf, "is_hidden", hidden)
    monkeypatch.setattr(step_module, "get_file", file_of_level_one)
    monkeypatch.setattr(step_module, "load_record", any_lot)
    world.grant("ada", "route", "superuser")
    fields = {"evidence": {"file_ids": ["secret-file"]}}
    if class_of_traveler == "privileged":
        for evidence in (
            {"file_ids": ["open-file"]},
            {"lot_ids": ["a-lot"]},
            {"submission_id": open_submission},
        ):  # each kind exists and is readable by level 0: all the same refused
            with pytest.raises(e.RouteRuleError, match=e.MSG_EVIDENCE):
                world.step("ada", traveler, "formwork", evidence=evidence)
        assert not seen  # refused before any id was read
        world.step("ada", traveler, "formwork")
        return
    world.step("ada", traveler, "formwork", **fields)
    assert seen == [cf.RESTRICTED_ONLY]
    row = world.step_rows(traveler)[("formwork", 1)]
    assert _json(row["evidence_json"])["file_ids"] == ["secret-file"]
