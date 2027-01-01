"""WaiveStep, AddStep and VoidTraveler (ADR-0051 decision 8)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError
from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow, rebuild_projections
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.errors import RecordNotFoundError
from tl_core.text import MSG_RECORD_ID
from tl_mod_assign.testing import PACKAGE, RtWorld
from tl_mod_assign.walk_world import MISSING_ID, WalkWorld
from tl_mod_route import errors as e
from tl_mod_route.commands import (
    AddStep,
    CreateTraveler,
    HoldStep,
    LiftHold,
    ReconfigureTraveler,
    RefuseStep,
    SetTravelerLocation,
    VoidTraveler,
    WaiveStep,
)
from tl_mod_route.credit_source import traveler_fraction
from tl_mod_route.handlers import acts
from tl_mod_route.readiness import load_row
from tl_mod_route.subject_reads import SubjectTraveler, live_step_states
from tl_testkit.quality.punch_world import SCOPE

LOW = cf.Viewer(actor="user:rob", level=0, account="user:rob")
COLD = "cold-weather-protection"


@contextmanager
def edited(schema_dir: Path, **changes: Any) -> Iterator[None]:
    """The route package rewritten: ``dial``, and per step key a dict of keys to set (``None``
    removes one)."""
    path = schema_dir / f"{PACKAGE}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    route = data["routes"][0]
    route["dial"] = changes.pop("dial", route["dial"])
    for step in route["steps"]:
        for name, value in changes.get(step["key"].replace("-", "_"), {}).items():
            if value is None:
                step.pop(name, None)
            else:
                step[name] = value
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    with use_provider(DirectorySchemaProvider(schema_dir)):
        yield


def waive(world: RtWorld, traveler: str, key: str, who: str = "con", attempt: int = 1) -> Any:
    return world.call(
        who,
        "WaiveStep",
        traveler_id=traveler,
        step_key=key,
        attempt=attempt,
        reason="Not needed",
    )


def add(world: RtWorld, traveler: str, key: str, cause: str, who: str = "con") -> Any:
    return world.call(who, "AddStep", traveler_id=traveler, step_key=key, cause_ref=cause)


def void(world: RtWorld, traveler: str, who: str = "con") -> Any:
    return world.call(who, "VoidTraveler", traveler_id=traveler, reason="Wrong item")


def confirm(world: RtWorld, traveler: str, key: str, attempt: int = 1, who: str = "con") -> Any:
    return world.call(
        who,
        "ConfirmStep",
        traveler_id=traveler,
        step_key=key,
        attempt=attempt,
        seen_fact_event_ids=world.fact_ids(traveler, key, attempt),
    )


def done_and_confirmed(world: RtWorld, traveler: str, key: str = "formwork") -> None:
    world.step("rob", traveler, key)
    confirm(world, traveler, key)


def item_of(world: RtWorld, traveler: str) -> str:
    return str(world.traveler_row(traveler)["subject_id"])


def live(world: RtWorld, item: str) -> SubjectTraveler | None:
    with open_uow(world.db, readonly=True) as uow, cf.use_viewer(LOW):
        return live_step_states(uow.conn(), [item]).get(item)


def now_of(world: RtWorld, traveler: str) -> dict[str, tuple[str, int]]:
    """``key: (state, attempt)`` as ``live_step_states`` reads them; the read must be complete."""
    found = live(world, item_of(world, traveler))
    assert found is not None and found.complete
    return {s.key: (s.state, s.attempt) for s in found.steps}


def payload_of(world: RtWorld, made: Any, event_type: str) -> dict[str, Any]:
    event = next(x for x in made.events if x.event_type == event_type)
    raw = world.rows("SELECT payload FROM events WHERE event_id = :i", i=event.event_id)[0]
    return dict(json.loads(raw["payload"]) if isinstance(raw["payload"], str) else raw["payload"])


def steps_line(world: RtWorld, traveler: str, key: str) -> dict[str, Any]:
    raw = world.traveler_row(traveler)["steps_json"]
    lines = json.loads(raw) if isinstance(raw, str) else raw
    return dict(next(s for s in lines if s["key"] == key))


def refused(world: RtWorld, error: type[Exception], message: str, call: Any) -> None:
    before = world.count("events")
    with pytest.raises(error) as caught:
        call()
    assert str(caught.value) == message
    assert world.count("events") == before


# --- the command models ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("model", "fields"),
    [
        (WaiveStep, {"step_key": "a", "attempt": 1, "reason": "r"}),
        (AddStep, {"step_key": "a", "cause_ref": "c"}),
        (VoidTraveler, {"reason": "r"}),
    ],
)
def test_the_actor_fields_and_a_blank_or_long_reason_are_refused(
    model: Any, fields: dict[str, str]
) -> None:
    base = {"actor": "user:con", "source": "t", "scope": SCOPE, "traveler_id": "x", **fields}
    model.model_validate(base)
    if "attempt" in fields:  # required
        with pytest.raises(ValidationError):
            model.model_validate({k: v for k, v in base.items() if k != "attempt"})
    for name in ("waived_by", "added_by", "voided_by", "attempt", "quantity_planned", "at"):
        if name in fields:
            continue
        with pytest.raises(ValidationError):
            model.model_validate({**base, name: "1"})
    if "reason" in fields:
        for bad in ("", "  ", "two\nlines", "x" * 301):
            with pytest.raises(ValidationError):
                model.model_validate({**base, "reason": bad})


# --- WaiveStep ---------------------------------------------------------------------------------


def test_a_waiver_starts_an_open_traveler_and_reads_waived(world: RtWorld) -> None:
    traveler = world.traveler()
    made = waive(world, traveler, "formwork")
    assert payload_of(world, made, "Step.Waived") == {
        "record_id": traveler,
        "step_key": "formwork",
        "attempt": 1,
        "reason": "Not needed",
        "waived_by": "user:con",
        "feed_policy": "none",
    }
    assert world.state(traveler) == "In progress"
    assert world.step_rows(traveler)[("formwork", 1)]["state"] == "waived"
    assert now_of(world, traveler)["formwork"] == ("waived", 1)


def test_a_waiver_needs_the_waive_word(world: RtWorld) -> None:
    traveler = world.traveler()
    before = world.count("events")
    for who in ("rob", "uma", "aco"):
        with pytest.raises(ForbiddenError):
            waive(world, traveler, "formwork", who)
    assert world.count("events") == before


def test_a_waived_step_satisfies_after(world: RtWorld) -> None:
    traveler = world.traveler()
    world.verify_gate(traveler)
    assert world.step_state(traveler, "cure") == "not_ready"
    waive(world, traveler, "pour")
    assert world.step_state(traveler, "cure") == "ready"


def test_a_waived_gate_satisfies_the_steps_after_it(world: RtWorld, schema_dir: Path) -> None:
    with edited(schema_dir, client_hold={"inspection": None}, pour={"after": []}):
        traveler = world.traveler()
        assert world.views(traveler)["pour"].why == "gate"
        waive(world, traveler, "client-hold")
        assert world.step_state(traveler, "pour") == "ready"


def test_the_traveler_completes_on_confirmed_and_waived_steps(world: RtWorld) -> None:
    traveler = world.traveler()
    world.verify_gate(traveler)
    done_and_confirmed(world, traveler)
    for key in ("rebar", "embeds", "pour"):
        waive(world, traveler, key)
    assert world.state(traveler) == "In progress"
    made = waive(world, traveler, "cure")
    assert [x.event_type for x in made.events] == ["Step.Waived", "Workflow.Transitioned"]
    assert world.state(traveler) == "Complete"
    refused(
        world,
        e.RouteStateError,
        e.MSG_TRAVELER_STATE,
        lambda: waive(world, traveler, "rebar"),
    )


def test_a_waived_step_earns_nothing_and_stays_in_the_denominator(world: RtWorld) -> None:
    traveler = world.traveler()
    done_and_confirmed(world, traveler)
    waive(world, traveler, "rebar")
    with open_uow(world.db, readonly=True) as uow:
        row = load_row(uow.conn(), traveler)
        assert row is not None
        figure = traveler_fraction(uow.conn(), row)
    assert figure is not None and figure.fraction == Fraction(15, 100)


def test_a_strict_route_takes_no_waiver(world: RtWorld, schema_dir: Path) -> None:
    with edited(schema_dir, dial="strict"):
        traveler = world.traveler()
        refused(world, e.RouteRuleError, e.MSG_STRICT, lambda: waive(world, traveler, "formwork"))


def test_a_step_with_an_inspection_is_not_waived(world: RtWorld) -> None:
    traveler = world.traveler()
    refused(
        world,
        e.RouteRuleError,
        e.MSG_INSPECTION_STEP,
        lambda: waive(world, traveler, "client-hold"),
    )


def test_a_step_the_traveler_leaves_out_is_no_step(world: RtWorld) -> None:
    traveler = world.traveler()
    for key in (COLD, "no-such-step"):
        refused(world, e.RouteRuleError, e.MSG_NO_STEP, lambda k=key: waive(world, traveler, k))


def test_a_confirmed_a_waived_and_a_held_step_are_not_waived(world: RtWorld) -> None:
    traveler = world.traveler()
    done_and_confirmed(world, traveler)
    waive(world, traveler, "rebar")
    world.call("rob", "HoldStep", traveler_id=traveler, step_key="embeds", reason="Wrong bolts")
    for key, message in (
        ("formwork", e.MSG_NOT_WAIVABLE),
        ("rebar", e.MSG_NOT_WAIVABLE),
        ("embeds", e.MSG_HELD),
    ):
        refused(world, e.RouteStateError, message, lambda k=key: waive(world, traveler, k))


def test_a_done_step_is_waived_by_someone_who_did_not_do_it(world: RtWorld) -> None:
    traveler = world.traveler()
    world.step("con", traveler, "formwork")
    refused(world, ForbiddenError, e.MSG_DOER, lambda: waive(world, traveler, "formwork"))
    waive(world, traveler, "formwork", "con2")
    assert world.step_state(traveler, "formwork") == "waived"


def third_controller(world: RtWorld) -> str:
    world.person("cyn", ("user",))
    for module in ("route", "assign", "quality"):
        world.grant("cyn", module, "superuser")
    return "cyn"


def test_who_did_a_refused_attempt_does_not_waive_the_next(world: RtWorld) -> None:
    traveler = world.traveler()
    world.step("con", traveler, "formwork")
    world.call(
        "con2", "RefuseStep", traveler_id=traveler, step_key="formwork", attempt=1, reason="Out"
    )
    refused(
        world, ForbiddenError, e.MSG_DOER, lambda: waive(world, traveler, "formwork", attempt=2)
    )
    waive(world, traveler, "formwork", third_controller(world), attempt=2)
    assert now_of(world, traveler)["formwork"] == ("waived", 2)


def test_who_did_a_confirmed_attempt_does_not_waive_an_added_one(world: RtWorld) -> None:
    traveler = world.traveler()
    world.step("con", traveler, "formwork")
    confirm(world, traveler, "formwork", who="con2")
    add(world, traveler, "formwork", item_of(world, traveler))
    refused(
        world, ForbiddenError, e.MSG_DOER, lambda: waive(world, traveler, "formwork", attempt=2)
    )
    waive(world, traveler, "formwork", third_controller(world), attempt=2)


def test_a_waiver_of_an_attempt_that_is_past_is_stale(world: RtWorld) -> None:
    traveler = world.traveler()
    world.step("rob", traveler, "formwork")
    world.call(
        "con2", "RefuseStep", traveler_id=traveler, step_key="formwork", attempt=1, reason="Out"
    )
    for attempt in (1, 3):
        refused(
            world,
            e.RouteStateError,
            e.MSG_NOT_DONE,
            lambda n=attempt: waive(world, traveler, "formwork", attempt=n),
        )
    waive(world, traveler, "formwork", attempt=2)


def test_the_person_a_step_is_assigned_to_does_not_waive_it(world: RtWorld) -> None:
    traveler = world.traveler()
    world.call(
        "uma",
        "OfferAssignment",
        assignee_id="user:con2",
        window_start="2026-12-02",
        window_end="2026-12-03",
        lines=[{"kind": "step", "traveler_id": traveler, "step_key": "formwork"}],
    )
    refused(world, ForbiddenError, e.MSG_DOER, lambda: waive(world, traveler, "formwork", "con2"))
    waive(world, traveler, "formwork")


def test_a_blocked_open_traveler_takes_no_waiver(world: RtWorld) -> None:
    traveler = world.traveler()
    world.block(traveler)
    refused(world, e.RouteStateError, e.MSG_BLOCKED, lambda: waive(world, traveler, "formwork"))


# --- AddStep -----------------------------------------------------------------------------------


def test_an_excluded_step_is_included_at_attempt_one(world: RtWorld) -> None:
    traveler = world.traveler()
    cause = world.record("materials.StockLot", "LOT-1")
    assert COLD not in now_of(world, traveler)
    made = add(world, traveler, COLD, cause)
    assert payload_of(world, made, "Step.Added") == {
        "record_id": traveler,
        "step_key": COLD,
        "attempt": 1,
        "cause_ref": cause,
        "added_by": "user:con",
        "feed_policy": "none",
    }
    assert steps_line(world, traveler, COLD) == {"key": COLD, "included": True, "reason": None}
    assert world.step_rows(traveler)[(COLD, 1)]["state"] == "not_ready"
    assert now_of(world, traveler)[COLD] == ("not_ready", 1)  # complete, and after pour
    assert world.views(traveler)[COLD].why == "after"
    assert world.state(traveler) == "Open"


def test_an_added_step_by_quantity_takes_the_subjects_quantity(
    world: RtWorld, schema_dir: Path
) -> None:
    with edited(schema_dir, cold_weather_protection={"quantity": {"unit": "m3"}}):
        traveler = world.traveler()
        made = add(world, traveler, COLD, item_of(world, traveler))
        assert payload_of(world, made, "Step.Added")["quantity_planned"] == "12"
        assert steps_line(world, traveler, COLD)["quantity_planned"] == "12"
        found = live(world, item_of(world, traveler))
        assert found is not None and found.planned[COLD] == "12"


def test_a_confirmed_step_takes_another_attempt_and_the_figure_follows(world: RtWorld) -> None:
    item = world.scope_item()
    iwp = str(
        world.call(
            "uma",
            "CreateIwp",
            discipline="PIP",
            title="Pour package",
            planned_start="2026-12-01",
            foreman="user:uma",
        ).stream_id
    )
    world.call("uma", "AddIwpScope", iwp=iwp, items=[item])
    traveler = world.traveler(item=item)
    done_and_confirmed(world, traveler)
    stored = "SELECT earned_pct FROM cur_awp_iwp_progress WHERE iwp_id = :i"
    assert Decimal(str(world.scalar(stored, i=iwp))) == 15
    add(world, traveler, "formwork", item)
    assert Decimal(str(world.scalar(stored, i=iwp))) == 0
    assert now_of(world, traveler)["formwork"] == ("not_ready", 2)
    assert world.step_state(traveler, "formwork") == "ready"
    assert world.step_rows(traveler)[("formwork", 1)]["state"] == "confirmed"
    refused(
        world,
        e.RouteStateError,
        e.MSG_ATTEMPT_OPEN,
        lambda: add(world, traveler, "formwork", item),
    )
    world.step("rob", traveler, "formwork")
    confirm(world, traveler, "formwork", 2)
    add(world, traveler, "formwork", item)
    assert now_of(world, traveler)["formwork"] == ("not_ready", 3)


def test_a_waived_step_takes_another_attempt(world: RtWorld) -> None:
    traveler = world.traveler()
    waive(world, traveler, "formwork")
    add(world, traveler, "formwork", item_of(world, traveler))
    assert now_of(world, traveler)["formwork"] == ("not_ready", 2)


def test_an_open_attempt_takes_no_other(world: RtWorld) -> None:
    traveler = world.traveler()
    cause = item_of(world, traveler)
    world.step("rob", traveler, "formwork")  # done, not confirmed
    world.step("rob", traveler, "rebar")
    world.call(
        "con", "RefuseStep", traveler_id=traveler, step_key="rebar", attempt=1, reason="Spacing"
    )  # failed, with its next attempt open
    world.call("rob", "HoldStep", traveler_id=traveler, step_key="embeds", reason="Wrong bolts")
    for key in ("formwork", "rebar", "embeds", "cure"):
        refused(
            world,
            e.RouteStateError,
            e.MSG_ATTEMPT_OPEN,
            lambda k=key: add(world, traveler, k, cause),
        )


def test_no_inspection_step_and_no_unknown_step_is_added(world: RtWorld, schema_dir: Path) -> None:
    traveler = world.traveler()
    cause = item_of(world, traveler)
    for key, message in (("client-hold", e.MSG_INSPECTION_STEP), ("nope", e.MSG_NO_STEP)):
        refused(world, e.RouteRuleError, message, lambda k=key: add(world, traveler, k, cause))
    # an excluded step with an inspection is refused too
    point = {"point": "hold", "checklist": "pre-pour-hold", "party": "client"}
    with edited(
        schema_dir, cold_weather_protection={"inspection": point, "gate": True, "after": []}
    ):
        other = world.traveler()
        refused(
            world,
            e.RouteRuleError,
            e.MSG_INSPECTION_STEP,
            lambda: add(world, other, COLD, item_of(world, other)),
        )


def test_adding_a_step_needs_the_confirm_word(world: RtWorld) -> None:
    traveler = world.traveler()
    cause = item_of(world, traveler)
    before = world.count("events")
    for who in ("rob", "uma", "aco"):
        with pytest.raises(ForbiddenError):
            add(world, traveler, COLD, cause, who)
    assert world.count("events") == before


# --- AddStep: the cause is read by every reader of the history ----------------------------------


@pytest.fixture
def walk(db: DbTarget, monkeypatch: pytest.MonkeyPatch) -> WalkWorld:
    w = WalkWorld(db)
    w.people()
    w.editions()
    w.build()
    w.classify(monkeypatch)
    return w


def test_a_cause_the_actor_or_a_reader_of_the_traveler_cannot_read_is_missing(
    walk: WalkWorld,
) -> None:
    def no(who: str, cause: str) -> None:
        refused(
            walk,
            RecordNotFoundError,
            e.MSG_UNKNOWN,
            lambda: add(walk, walk.open_traveler, COLD, cause, who),
        )

    no("con", MISSING_ID)
    no("con", walk.secret_item)  # the actor cannot read it
    no("dora", walk.secret_item)  # the actor can; a reader of the open traveler cannot
    no("dora", walk.secret_traveler)
    add(walk, walk.open_traveler, COLD, walk.open_item, "dora")


def test_the_traveler_is_not_its_own_cause(world: RtWorld) -> None:
    traveler = world.traveler()
    refused(
        world,
        RecordNotFoundError,
        e.MSG_UNKNOWN,
        lambda: add(world, traveler, COLD, traveler),
    )


def test_a_restricted_traveler_takes_a_restricted_cause(walk: WalkWorld) -> None:
    add(walk, walk.secret_traveler, COLD, walk.secret_item, "dora")


def test_a_traveler_only_named_accounts_read_takes_no_cause(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    traveler = world.traveler()
    monkeypatch.setattr(acts, "evidence_audience", lambda conn, traveler_id: None)
    refused(
        world,
        RecordNotFoundError,
        e.MSG_UNKNOWN,
        lambda: add(world, traveler, COLD, item_of(world, traveler)),
    )


def test_a_cause_of_another_project_or_voided_is_missing(world: RtWorld) -> None:
    traveler = world.traveler()
    cause = world.record("materials.StockLot", "LOT-1")
    change = text("UPDATE cur_core_record SET scope = :s, voided = :v WHERE id = :i")
    for scope, voided in (("project:P999", False), (SCOPE, True)):
        with open_uow(world.db) as uow:
            uow.conn().execute(change, {"s": scope, "v": voided, "i": cause})
        refused(
            world,
            RecordNotFoundError,
            e.MSG_UNKNOWN,
            lambda: add(world, traveler, COLD, cause),
        )


# --- VoidTraveler ------------------------------------------------------------------------------


def test_a_voided_traveler_is_live_no_more_and_the_subject_takes_another(world: RtWorld) -> None:
    traveler = world.traveler()
    item = item_of(world, traveler)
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
    gate = world.gate_inspection(traveler)
    gate_before = world.rows("SELECT * FROM cur_core_record WHERE id = :i", i=gate)
    made = void(world, traveler)
    assert payload_of(world, made, "Traveler.Voided") == {
        "record_id": traveler,
        "reason": "Wrong item",
        "voided_by": "user:con",
        "feed_policy": "none",
    }
    assert world.state(traveler) == "Void"
    assert live(world, item) is None
    assert world.rows("SELECT * FROM cur_core_record WHERE id = :i", i=gate) == gate_before
    assert world.state_of(offered, "Offered") == "Offered"
    for call in (
        lambda: void(world, traveler),
        lambda: waive(world, traveler, "formwork"),
        lambda: add(world, traveler, COLD, item),
        lambda: world.step("rob", traveler, "formwork"),
    ):
        refused(world, e.RouteStateError, e.MSG_TRAVELER_STATE, call)
    again = world.traveler(item=item)
    found = live(world, item)
    assert found is not None and found.traveler_id == again


def test_voiding_needs_the_controller_word(world: RtWorld) -> None:
    traveler = world.traveler()
    before = world.count("events")
    for who in ("rob", "uma", "aco"):
        with pytest.raises(ForbiddenError):
            void(world, traveler, who)
    assert world.count("events") == before


def test_voiding_gives_the_item_back_to_the_rules_of_credit(world: RtWorld) -> None:
    item = world.scope_item()
    iwp = str(
        world.call(
            "uma",
            "CreateIwp",
            discipline="PIP",
            title="Pour package",
            planned_start="2026-12-01",
            foreman="user:uma",
        ).stream_id
    )
    world.call("uma", "AddIwpScope", iwp=iwp, items=[item])
    traveler = world.traveler(item=item)
    done_and_confirmed(world, traveler)
    made = void(world, traveler)
    assert "IWP.ProgressRecorded" in [x.event_type for x in made.events]
    stored = world.scalar("SELECT earned_pct FROM cur_awp_iwp_progress WHERE iwp_id = :i", i=iwp)
    assert Decimal(str(stored)) == 0


# --- the ledger gives the same rows again -------------------------------------------------------


def test_a_rebuild_gives_the_same_rows(world: RtWorld) -> None:
    traveler = world.traveler()
    item = item_of(world, traveler)
    waive(world, traveler, "formwork")
    add(world, traveler, "formwork", item)
    add(world, traveler, COLD, item)
    other = world.traveler()
    void(world, other)
    queries = (
        "SELECT * FROM cur_route_traveler ORDER BY id",
        "SELECT * FROM cur_route_traveler_step ORDER BY traveler_id, step_key, attempt",
        "SELECT * FROM cur_core_record ORDER BY id",
    )
    before = [world.rows(q) for q in queries]
    rebuild_projections(world.db)
    assert before == [world.rows(q) for q in queries]


# --- record ids in free text (P2-READY S3) -------------------------------------------------------


@pytest.mark.parametrize(
    ("model", "field", "rest"),
    [
        (RefuseStep, "reason", {"step_key": "a", "attempt": 1}),
        (HoldStep, "reason", {"step_key": "a"}),
        (LiftHold, "reason", {"step_key": "a"}),
        (WaiveStep, "reason", {"step_key": "a", "attempt": 1}),
        (ReconfigureTraveler, "reason", {"target_version": 2, "delta_hash": "a" * 64}),
        (SetTravelerLocation, "location_ref", {}),
        (VoidTraveler, "reason", {}),
        (CreateTraveler, "location_ref", {}),
        (CreateTraveler, "activity_ref", {}),
        (CreateTraveler, "inputs", {}),
    ],
)
def test_a_record_id_in_a_travelers_free_text_is_refused_by_the_model(
    model: Any, field: str, rest: dict[str, Any]
) -> None:
    base: dict[str, Any] = {"actor": "user:con", "source": "t", "scope": SCOPE, **rest}
    if model is CreateTraveler:
        base |= {"subject_id": "s", "route_package": "p@1", "route_id": "r", "route_version": 1}
    else:
        base["traveler_id"] = "x"
    text_ = f"see {MISSING_ID}"
    value: Any = {"note": text_} if field == "inputs" else text_
    with pytest.raises(ValidationError) as caught:
        model.model_validate({**base, field: value})
    assert MSG_RECORD_ID in str(caught.value) and MISSING_ID not in str(caught.value)
    model.model_validate({**base, field: {"note": "0" * 26} if field == "inputs" else "0" * 26})
