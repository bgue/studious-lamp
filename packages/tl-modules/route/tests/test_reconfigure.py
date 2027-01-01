"""ReconfigureTraveler (P2-RT2A S6a; ADR-0070 d5): the plan, the composed route, the command.

Version 1 of the concrete pour is the fixture's, with a quantity on ``formwork`` and on
``client-hold`` too. Each test builds the later versions it needs as packages of its own.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy import text
from tl_adapters.db import open_uow, rebuild_projections
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_core.modules import ConfidentialSource, load_modules, use_modules
from tl_core.routes import StepDef, route_hash
from tl_core.services.errors import RecordNotFoundError, ServiceError
from tl_mod_assign.testing import PACKAGE, RtWorld
from tl_mod_route import errors as e
from tl_mod_route import reconfigure as rc
from tl_mod_route.credit_source import subject_fractions, traveler_fraction
from tl_mod_route.handlers.confirm import steps_before
from tl_mod_route.readiness import load_row
from tl_mod_route.route_source import resolve_route, route_of
from tl_mod_route.subject_reads import live_step_states
from tl_mod_route.views import Pinned, steps_of
from tl_testkit.quality.insp_world import answers, coded_checklist

Steps = list[dict[str, Any]]
ASSIGNEE = "the person a step was assigned to may not confirm it"
CANNOT = "this traveler cannot be reconfigured"
AGAIN = "the traveler changed; preview again"
COMBINE = "these route versions cannot be combined"
REASONS = ("work", "assignment", "inspection", "linked")


# --- versions ------------------------------------------------------------------------------------


def step(steps: Steps, key: str) -> dict[str, Any]:
    return next(s for s in steps if s["key"] == key)


def drop(*keys: str) -> Callable[[Steps], None]:
    def change(steps: Steps) -> None:
        steps[:] = [s for s in steps if s["key"] not in keys]
        for s in steps:
            if "after" in s:
                s["after"] = [a for a in s["after"] if a not in keys]

    return change


def reword(*keys: str) -> Callable[[Steps], None]:
    def change(steps: Steps) -> None:
        for key in keys:
            step(steps, key)["instruction"] = "Do it the new way."

    return change


def new_step(key: str, **more: Any) -> dict[str, Any]:
    return {"key": key, "name": key.title(), "instruction": "Do it.", **more}


def publish(schema_dir: Path, version: int, change: Callable[[Steps], None] | None = None) -> None:
    """Route version ``version`` (package ``1.<version - 1>.0``): version 1 with ``change``."""
    data = yaml.safe_load((schema_dir / f"{PACKAGE}.yaml").read_text(encoding="utf-8"))
    data["version"] = f"1.{version - 1}.0"
    route = data["routes"][0]
    route["version"] = version
    if change is not None:
        change(route["steps"])
    path = schema_dir / f"co.acme.routes@{data['version']}.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


@pytest.fixture(autouse=True)
def version_one(schema_dir: Path) -> None:
    path = schema_dir / f"{PACKAGE}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    for key in ("formwork", "client-hold"):
        step(data["routes"][0]["steps"], key)["quantity"] = {"unit": "m3"}
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


# --- acts ----------------------------------------------------------------------------------------


def preview(world: RtWorld, traveler: str, target: int = 2) -> rc.Plan:
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        with cf.use_viewer(cf.viewer_for_actor(conn, "user:con")):
            row = load_row(conn, traveler)
            assert row is not None
            return rc.plan(conn, row, target)


def act(
    world: RtWorld,
    traveler: str,
    found: rc.Plan | None = None,
    *,
    who: str = "con",
    target: int = 2,
    digest: str | None = None,
) -> Any:
    digest = digest or (found or preview(world, traveler, target)).delta_hash
    return world.call(
        who,
        "ReconfigureTraveler",
        traveler_id=traveler,
        target_version=target,
        delta_hash=digest,
        reason="new revision",
    )


def refused(world: RtWorld, error: type[Exception], words: str, call: Callable[[], Any]) -> None:
    events = world.count("events")
    with pytest.raises(error) as caught:
        call()
    assert str(caught.value) == words
    assert world.count("events") == events


def lines(world: RtWorld, traveler: str) -> dict[str, dict[str, Any]]:
    raw = world.traveler_row(traveler)["steps_json"]
    return {s["key"]: s for s in (json.loads(raw) if isinstance(raw, str) else raw)}


def payload(world: RtWorld, traveler: str) -> dict[str, Any]:
    found = world.rows(
        "SELECT payload FROM events WHERE stream_id = :i AND event_type = 'Traveler.Reconfigured' "
        "ORDER BY stream_version DESC",
        i=traveler,
    )[0]["payload"]
    return json.loads(found) if isinstance(found, str) else found


def offer(world: RtWorld, traveler: str, key: str, to: str = "rob") -> str:
    made = world.call(
        "uma",
        "OfferAssignment",
        assignee_id=f"user:{to}",
        window_start="2026-12-02",
        window_end="2026-12-03",
        lines=[{"kind": "step", "traveler_id": traveler, "step_key": key}],
    )
    return str(made.stream_id)


def ended(world: RtWorld, traveler: str, key: str, to: str = "rob") -> None:
    """An assignment line that was accepted and then cancelled."""
    assignment = offer(world, traveler, key, to)
    world.call(to, "AcceptAssignment", assignment_id=assignment)
    world.call("uma", "CancelAssignment", assignment_id=assignment, reason="changed plan")


def result_on_gate(world: RtWorld, traveler: str) -> None:
    inspection = world.gate_inspection(traveler)
    checklist = coded_checklist(world, "pre-pour-hold", title="Pre-pour hold")
    world.call(
        "uma",
        "ScheduleInspection",
        inspection=inspection,
        checklist=checklist,
        scheduled_for="2026-12-01",
        inspector="M. Okafor",
    )
    world.call("rob", "RecordInspectionResult", inspection=inspection, answers=answers(q1="yes"))


def set_qty(world: RtWorld, item: str, qty: str) -> None:
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_awp_scope_item SET qty = :q WHERE id = :i"), {"q": qty, "i": item}
        )


def inspection_state(world: RtWorld, inspection: str) -> str:
    return world.state_of(inspection, "Planned")


# --- the plan table ------------------------------------------------------------------------------


def holder(world: RtWorld, traveler: str, reason: str, monkeypatch: pytest.MonkeyPatch) -> str:
    """Make ``reason`` hold a step that has a quantity, and say which."""
    if reason == "inspection":
        result_on_gate(world, traveler)
        return "client-hold"
    if reason == "work":
        world.step("rob", traveler, "formwork", quantity="12")
    elif reason == "assignment":
        offer(world, traveler, "formwork")
    else:
        monkeypatch.setattr(rc, "linked_of", lambda *_: {"formwork"})
    return "formwork"


@pytest.mark.parametrize("reason", REASONS)
def test_same_definition_keeps_the_planned_quantity_of_a_touched_or_open_step(
    world: RtWorld, schema_dir: Path, monkeypatch: pytest.MonkeyPatch, reason: str
) -> None:
    item = world.scope_item()
    traveler = world.traveler(item=item)
    held = holder(world, traveler, reason, monkeypatch)
    free = "client-hold" if held == "formwork" else "formwork"
    planned = lines(world, traveler)[held]["quantity_planned"]
    set_qty(world, item, "20")
    publish(schema_dir, 2)
    found = preview(world, traveler)
    after = {line["key"]: line for line in found.steps}
    assert after[held]["quantity_planned"] == planned
    assert after[free]["quantity_planned"] != planned
    assert (found.added, found.dropped, found.changed, found.kept) == ((), (), (), ())
    assert all("from" not in line for line in found.steps)


@pytest.mark.parametrize("reason", REASONS)
def test_a_redefined_step_that_is_touched_or_open_keeps_its_definition(
    world: RtWorld, schema_dir: Path, monkeypatch: pytest.MonkeyPatch, reason: str
) -> None:
    traveler = world.traveler()
    held = holder(world, traveler, reason, monkeypatch)
    publish(schema_dir, 2, reword(held, "rebar"))
    found = preview(world, traveler)
    assert found.kept == (rc.Kept(held, reason),) and found.changed == ("rebar",)
    after = {line["key"]: line for line in found.steps}
    assert after[held]["from"] == [PACKAGE, 1] and "from" not in after["rebar"]
    told = {s.key: s.instruction for s in found.route.steps}
    assert told["rebar"] == "Do it the new way." and told[held] != "Do it the new way."


@pytest.mark.parametrize("reason", REASONS)
def test_a_removed_step_that_is_touched_or_lined_stays(
    world: RtWorld, schema_dir: Path, monkeypatch: pytest.MonkeyPatch, reason: str
) -> None:
    traveler = world.traveler()
    held = holder(world, traveler, reason, monkeypatch)
    publish(schema_dir, 2, drop(held, "embeds"))
    found = preview(world, traveler)
    assert found.kept == (rc.Kept(held, reason),) and found.dropped == ("embeds",)
    # each kept step after its nearest earlier old neighbour, else first
    assert [line["key"] for line in found.steps][:3] == ["formwork", "rebar", "client-hold"]
    act(world, traveler, found)
    assert lines(world, traveler)[held]["included"] is True
    assert ("embeds", 1) not in world.step_rows(traveler) and (held, 1) in world.step_rows(traveler)


def test_a_kept_step_without_an_earlier_neighbour_goes_first(
    world: RtWorld, schema_dir: Path
) -> None:
    traveler = world.traveler()
    world.step("rob", traveler, "rebar")
    publish(schema_dir, 2, drop("formwork", "rebar"))
    assert [line["key"] for line in preview(world, traveler).steps][:2] == ["rebar", "embeds"]


@pytest.mark.parametrize("kind", ["when", "gone"])
def test_an_untouched_step_is_changed_dropped_or_added(
    world: RtWorld, schema_dir: Path, kind: str
) -> None:
    traveler = world.traveler()

    def change(steps: Steps) -> None:
        reword("formwork")(steps)
        if kind == "when":  # excluded by the new version; the excluded cold step is now included
            step(steps, "rebar")["when"] = {"q": "commodity", "is": "steel"}
            del step(steps, "cold-weather-protection")["when"]
        else:
            drop("rebar")(steps)
            steps.append(new_step("screed"))

    publish(schema_dir, 2, change)
    found = preview(world, traveler)
    assert found.changed == ("formwork",) and found.dropped == ("rebar",) and found.kept == ()
    assert found.added == (("cold-weather-protection",) if kind == "when" else ("screed",))
    act(world, traveler, found)
    rows = world.step_rows(traveler)
    assert ("rebar", 1) not in rows and rows[(found.added[0], 1)]["state"] == "not_ready"
    after = lines(world, traveler)
    assert ("rebar" in after) is (kind == "when")
    assert kind == "gone" or after["rebar"]["included"] is False
    said = payload(world, traveler)
    assert said["changed"] == ["formwork"] and said["dropped"] == ["rebar"]
    assert said["reconfigured_by"] == "user:con" and said["feed_policy"] == "none"


# --- who was barred stays barred -----------------------------------------------------------------


def confirm(world: RtWorld, who: str, traveler: str, key: str) -> None:
    world.call(
        who,
        "ConfirmStep",
        traveler_id=traveler,
        step_key=key,
        attempt=1,
        seen_fact_event_ids=world.fact_ids(traveler, key),
    )


def test_a_declined_line_and_a_lifted_hold_survive_removal(
    world: RtWorld, schema_dir: Path
) -> None:
    traveler = world.traveler()
    assignment = offer(world, traveler, "embeds")
    world.call("rob", "DeclineAssignment", assignment_id=assignment, reason="no")
    ended(world, traveler, "formwork", to="con2")
    world.call("con", "HoldStep", traveler_id=traveler, step_key="rebar", reason="wait")
    world.call("con2", "LiftHold", traveler_id=traveler, step_key="rebar", reason="ok")
    publish(schema_dir, 2, drop("formwork", "rebar", "embeds"))
    found = preview(world, traveler)
    assert {k.key: k.reason for k in found.kept} == {
        "formwork": "assignment",
        "rebar": "work",
        "embeds": "assignment",
    }
    act(world, traveler, found)
    world.step("ria", traveler, "formwork", quantity="12")
    refused(world, ForbiddenError, ASSIGNEE, lambda: confirm(world, "con2", traveler, "formwork"))


def test_an_ended_line_keeps_a_step_that_would_gain_an_inspection(
    world: RtWorld, schema_dir: Path
) -> None:
    traveler = world.traveler()
    ended(world, traveler, "formwork", to="con2")
    ended(world, traveler, "rebar", to="con2")

    def change(steps: Steps) -> None:
        step(steps, "formwork")["inspection"] = {
            "point": "hold",
            "checklist": "pre-pour-hold",
            "party": "client",
        }
        reword("rebar")(steps)

    publish(schema_dir, 2, change)
    found = preview(world, traveler)
    assert found.kept == (rc.Kept("formwork", "assignment"),) and found.changed == ("rebar",)
    assert found.plan_inspections == ()
    act(world, traveler, found)
    world.step("ria", traveler, "formwork", quantity="12")
    refused(world, ForbiddenError, ASSIGNEE, lambda: confirm(world, "con2", traveler, "formwork"))


def test_an_assignment_the_actor_cannot_read_still_keeps_its_step(
    world: RtWorld, schema_dir: Path
) -> None:
    traveler = world.traveler()
    assignment = offer(world, traveler, "formwork")
    publish(schema_dir, 2, drop("formwork"))
    secret = world.hidden_record()
    with open_uow(world.db) as uow:  # hidden with a restricted record; its line stays
        conn = uow.conn()
        conn.execute(
            text("UPDATE cur_core_subject SET subject_id = :s WHERE id = :i"),
            {"s": secret, "i": assignment},
        )
        assert cf.is_hidden(conn, assignment, cf.viewer_for_actor(conn, "user:con"))
    assert preview(world, traveler).kept == (rc.Kept("formwork", "assignment"),)


# --- what a kept step reads ----------------------------------------------------------------------


def test_a_kept_step_reads_its_old_text_evidence_and_credit_until_it_returns(
    world: RtWorld, schema_dir: Path
) -> None:
    item = world.scope_item()
    traveler = world.traveler(item=item)
    world.step("rob", traveler, "formwork", quantity="12")

    def change(steps: Steps) -> None:
        formwork = step(steps, "formwork")
        formwork["name"] = "Shutters"
        formwork["credit"] = {"weight": 60}
        formwork["evidence"] = {"form": "shutter-record", "version": 1, "min_photos": 1}

    def further(steps: Steps) -> None:
        change(steps)
        step(steps, "formwork")["name"] = "Moulds"

    publish(schema_dir, 2, change)
    act(world, traveler)
    publish(schema_dir, 3, further)
    act(world, traveler, target=3)

    assert lines(world, traveler)["formwork"]["from"] == [PACKAGE, 1]
    world.step("ria", traveler, "formwork", quantity="12")  # no evidence asked
    confirm(world, "con", traveler, "formwork")
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        row = load_row(conn, traveler)
        assert row is not None
        pinned = Pinned(
            row.id,
            row.route_package,
            row.route_id,
            row.route_version,
            row.route_hash,
            row.steps,
            row.gate_inspections,
            row.subject_id,
            row.subject_type,
        )
        page = {s.step_key: s for s in steps_of(conn, [pinned])[traveler]}
        figure = traveler_fraction(conn, row)
        many = subject_fractions(conn, [item])
        read = live_step_states(conn, [item])[item]
    assert page["formwork"].name == "Formwork" and page["formwork"].evidence is None
    assert figure is not None and str(figure.fraction) == "3/20" == str(many[item])
    assert read.route is not None and read.route.steps[0].name == "Formwork"

    publish(schema_dir, 4)  # the old definition returns
    act(world, traveler, target=4)
    assert "from" not in lines(world, traveler)["formwork"]


def test_without_from_the_route_is_the_published_one(world: RtWorld, schema_dir: Path) -> None:
    traveler = world.traveler()
    publish(schema_dir, 2, reword("rebar"))
    for target, package in ((None, PACKAGE), (2, "co.acme.routes@1.1.0")):
        if target is not None:
            act(world, traveler, target=target)
        with open_uow(world.db, readonly=True) as uow:
            row = load_row(uow.conn(), traveler)
        assert row is not None and row.route_package == package
        published = resolve_route(package, "concrete-pour", target or 1)
        assert route_of(row) is published and row.route_hash == route_hash(published)


# --- stale, twice, damaged -----------------------------------------------------------------------


@pytest.mark.parametrize("change", ["fact", "offer", "value"])
def test_a_preview_older_than_the_traveler_is_refused(
    world: RtWorld, schema_dir: Path, change: str
) -> None:
    item = world.scope_item()
    traveler = world.traveler(item=item)
    publish(schema_dir, 2, drop("embeds"))
    found = preview(world, traveler)
    if change == "fact":
        world.step("rob", traveler, "embeds")
    elif change == "offer":
        offer(world, traveler, "embeds")
    else:
        set_qty(world, item, "20")
    refused(world, e.RouteStateError, AGAIN, lambda: act(world, traveler, found))
    assert lines(world, traveler)["embeds"]["included"] is True


def test_one_preview_used_twice_never_plans_an_inspection_twice(
    world: RtWorld, schema_dir: Path
) -> None:
    traveler = world.traveler()

    def change(steps: Steps) -> None:
        inspection = {"point": "witness", "checklist": "pre-pour-hold", "party": "client"}
        steps.append(new_step("post-hold", gate=True, inspection=inspection))

    publish(schema_dir, 2, change)
    found = preview(world, traveler)
    act(world, traveler, found)
    planned = world.count("cur_quality_inspection")
    refused(world, e.RouteStateError, AGAIN, lambda: act(world, traveler, found))
    same = preview(world, traveler)
    act(world, traveler, same)
    act(world, traveler, same)  # nothing to change, so the preview still holds
    assert world.count("cur_quality_inspection") == planned


@pytest.mark.parametrize("damage", ["changed", "missing"])
def test_an_old_package_that_is_damaged_or_gone_refuses(
    world: RtWorld, schema_dir: Path, damage: str
) -> None:
    traveler = world.traveler()
    publish(schema_dir, 2)
    old = schema_dir / f"{PACKAGE}.yaml"
    if damage == "changed":
        old.write_text(old.read_text(encoding="utf-8").replace("Embeds", "Inserts"), "utf-8")
        words = e.MSG_ROUTE_CHANGED
    else:
        old.unlink()
        words = e.MSG_ROUTE_UNKNOWN
    refused(world, e.RouteRuleError, words, lambda: act(world, traveler, digest="0" * 64))


# --- gates ---------------------------------------------------------------------------------------


def swap_gate(steps: Steps) -> None:
    drop("client-hold")(steps)
    inspection = {"point": "witness", "checklist": "pre-pour-hold", "party": "client"}
    steps.append(new_step("post-hold", gate=True, inspection=inspection))


def test_a_gate_added_is_planned_and_a_gate_dropped_is_cancelled(
    world: RtWorld, schema_dir: Path
) -> None:
    traveler = world.traveler()
    old = world.gate_inspection(traveler)
    publish(schema_dir, 2, swap_gate)
    act(world, traveler)
    gates = world.traveler_gates(traveler)
    assert set(gates) == {"post-hold"} and inspection_state(world, old) == "Cancelled"
    assert inspection_state(world, gates["post-hold"]) == "Planned"


@pytest.mark.parametrize("field", ["point", "checklist", "party"])
def test_a_changed_inspection_is_cancelled_and_planned_again(
    world: RtWorld, schema_dir: Path, field: str
) -> None:
    traveler = world.traveler()
    old = world.gate_inspection(traveler)
    new = {"point": "witness", "checklist": "other-list", "party": "engineer"}

    def change(steps: Steps) -> None:
        step(steps, "client-hold")["inspection"][field] = new[field]

    publish(schema_dir, 2, change)
    found = preview(world, traveler)
    assert found.changed == ("client-hold",)
    assert found.plan_inspections == ("client-hold",) and found.cancel_inspections == (old,)
    with open_uow(world.db, readonly=True) as uow:
        row = load_row(uow.conn(), traveler)
    assert row is not None
    for without in ("plan_inspections", "cancel_inspections"):
        assert rc._delta_hash(row, replace(found, **{without: ()})) != found.delta_hash  # pyright: ignore[reportPrivateUsage, reportArgumentType]
    act(world, traveler, found)
    assert inspection_state(world, old) == "Cancelled"
    assert world.gate_inspection(traveler) != old


def test_a_reworded_gate_keeps_its_inspection(world: RtWorld, schema_dir: Path) -> None:
    traveler = world.traveler()
    old = world.gate_inspection(traveler)
    publish(schema_dir, 2, reword("client-hold"))
    act(world, traveler)
    assert world.gate_inspection(traveler) == old and inspection_state(world, old) == "Planned"


def test_without_the_cancel_word_nothing_is_written(world: RtWorld, schema_dir: Path) -> None:
    traveler = world.traveler()
    old = world.gate_inspection(traveler)
    world.person("rex", ("user",))
    world.grant("rex", "route", "superuser")
    world.grant("rex", "quality", "user")
    publish(schema_dir, 2, drop("client-hold"))
    with pytest.raises(ForbiddenError) as own:
        world.call("rex", "CancelInspection", inspection=old, reason="new revision")
    assert "quality" in str(own.value)
    refused(world, ForbiddenError, str(own.value), lambda: act(world, traveler, who="rex"))
    assert world.gate_inspection(traveler) == old


def test_without_the_plan_word_nothing_is_written(world: RtWorld, schema_dir: Path) -> None:
    traveler = world.traveler()
    world.person("vic", ("user",))
    world.grant("vic", "route", "superuser")
    world.grant("vic", "quality", "viewer")
    publish(schema_dir, 2, swap_gate)
    events = world.count("events")
    with pytest.raises(ServiceError):
        act(world, traveler, who="vic")
    assert world.count("events") == events


# --- the order ------------------------------------------------------------------------------------


def test_after_entries_that_would_lock_refuse(world: RtWorld, schema_dir: Path) -> None:
    path = schema_dir / f"{PACKAGE}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    step(data["routes"][0]["steps"], "embeds")["after"] = ["rebar"]
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    traveler = world.traveler()
    world.call("con", "HoldStep", traveler_id=traveler, step_key="embeds", reason="wait")

    def change(steps: Steps) -> None:
        del step(steps, "embeds")["after"]
        step(steps, "rebar")["after"] = ["embeds"]

    publish(schema_dir, 2, change)
    refused(world, e.RouteRuleError, COMBINE, lambda: preview(world, traveler))


def test_a_signing_order_that_would_lock_through_a_gate_refuses(
    world: RtWorld, schema_dir: Path
) -> None:
    """``formwork`` waits for ``rebar``, ``rebar`` for the gate before it, and the gate is signed
    after all that is before it: ``formwork``."""
    traveler = world.traveler()

    def change(steps: Steps) -> None:
        steps[:] = [
            new_step("formwork", after=["rebar"]),
            new_step("sign-off", gate=True, sign="awp.roc.publish"),
            new_step("rebar"),
        ]

    publish(schema_dir, 2, change)
    route = resolve_route("co.acme.routes@1.1.0", "concrete-pour", 2)
    assert "sign-off" in steps_before(route, "sign-off")
    refused(world, e.RouteRuleError, COMBINE, lambda: preview(world, traveler))


# --- guards --------------------------------------------------------------------------------------


@contextmanager
def hidden_scope_items(world: RtWorld) -> Iterator[None]:
    """Every scope item, and so its traveler, hidden from everyone."""
    with open_uow(world.db) as uow:
        uow.conn().execute(text("CREATE TABLE demo_hidden (id TEXT PRIMARY KEY, cls TEXT)"))
    source = ConfidentialSource(
        record_types=frozenset({"awp.ScopeItem"}),
        table="demo_hidden",
        id_column="id",
        class_column="cls",
    )
    with use_modules(
        [
            replace(m, confidential=(*m.confidential, source)) if m.name == "awp" else m
            for m in load_modules()
        ]
    ):
        yield


def test_only_a_controller_may_and_hidden_answers_as_absent(
    world: RtWorld, schema_dir: Path
) -> None:
    traveler = world.traveler()
    publish(schema_dir, 2)
    found = preview(world, traveler)
    with pytest.raises(ForbiddenError):
        act(world, traveler, found, who="uma")
    with hidden_scope_items(world):
        for wanted in (traveler, "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"):
            refused(
                world,
                RecordNotFoundError,
                e.MSG_UNKNOWN,
                lambda wanted=wanted: act(world, wanted, digest=found.delta_hash),
            )


@pytest.mark.parametrize("case", ["void", "complete", "issue", "long"])
def test_a_traveler_that_cannot_be_reconfigured(
    world: RtWorld, schema_dir: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    traveler = world.traveler()
    publish(schema_dir, 2)
    if case == "void":
        world.call("con", "VoidTraveler", traveler_id=traveler, reason="wrong")
    elif case == "long":
        monkeypatch.setattr(rc, "is_long_traveler", lambda *_: True)
    else:
        sql = (
            "UPDATE cur_core_record SET status = 'Complete' WHERE id = :i"
            if case == "complete"
            else "UPDATE cur_route_traveler SET subject_type = 'quality.Issue' WHERE id = :i"
        )
        with open_uow(world.db) as uow:
            uow.conn().execute(text(sql), {"i": traveler})
    refused(world, e.RouteStateError, CANNOT, lambda: act(world, traveler, digest="0" * 64))


# --- what follows --------------------------------------------------------------------------------


def test_dropping_the_last_open_step_completes_and_a_rebuild_agrees(
    world: RtWorld, schema_dir: Path
) -> None:
    traveler = world.traveler()
    world.verify_gate(traveler)
    for key in ("formwork", "rebar", "embeds", "pour"):
        world.call("con", "WaiveStep", traveler_id=traveler, step_key=key, attempt=1, reason="done")
    publish(schema_dir, 2, drop("cure", "cold-weather-protection"))
    act(world, traveler)
    assert world.state_of(traveler, "Open") == "Complete"

    def live() -> list[Any]:
        return [
            world.rows("SELECT * FROM cur_route_traveler ORDER BY id"),
            world.rows(
                "SELECT * FROM cur_route_traveler_step ORDER BY traveler_id, step_key, attempt"
            ),
        ]

    before = live()
    rebuild_projections(world.db)
    assert live() == before


# --- the sign word (ADR-0051 d3) -----------------------------------------------------------------

SIGN = "awp.iwp.signoff"
OTHER_SIGN = "awp.iwp.issue"


def edit_version_one(schema_dir: Path, change: Callable[[dict[str, Any]], None]) -> None:
    """Change the route of version 1, before a traveler is made from it."""
    path = schema_dir / f"{PACKAGE}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(data["routes"][0])
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def signed(key: str, word: str | None) -> Callable[[Steps], None]:
    def change(steps: Steps) -> None:
        if word is None:
            del step(steps, key)["sign"]
        else:
            step(steps, key)["sign"] = word

    return change


@pytest.mark.parametrize("case", ["drop", "unsign", "other", "gain", "add"])
def test_a_reconfigure_asks_the_sign_word_of_the_steps_it_moves(
    world: RtWorld, schema_dir: Path, case: str
) -> None:
    if case in ("drop", "unsign", "other"):
        edit_version_one(schema_dir, lambda route: signed("embeds", SIGN)(route["steps"]))
    traveler = world.traveler()
    changes: dict[str, Callable[[Steps], None]] = {
        "drop": drop("embeds"),
        "unsign": signed("embeds", None),
        "other": signed("embeds", OTHER_SIGN),
        "gain": signed("embeds", SIGN),
        "add": lambda steps: steps.append(new_step("release", sign=SIGN)),
    }
    publish(schema_dir, 2, changes[case])
    found = preview(world, traveler)
    refused(world, ForbiddenError, e.MSG_SIGN, lambda: act(world, traveler, found, who="con"))
    world.grant("con2", "awp", "superuser")
    act(world, traveler, found, who="con2")
    assert world.traveler_row(traveler)["route_version"] == 2


def test_a_signed_step_that_is_only_reworded_needs_no_sign_word(
    world: RtWorld, schema_dir: Path
) -> None:
    edit_version_one(schema_dir, lambda route: signed("embeds", SIGN)(route["steps"]))
    traveler = world.traveler()
    publish(schema_dir, 2, reword("embeds"))
    act(world, traveler)


# --- an Open traveler with nothing left ----------------------------------------------------------


@pytest.mark.parametrize("blocked", [False, True])
def test_an_open_traveler_with_nothing_left_starts_and_completes(
    world: RtWorld, schema_dir: Path, blocked: bool
) -> None:
    traveler = world.traveler()
    world.verify_gate(traveler)  # a gate does not start a traveler with work left
    assert world.state_of(traveler, "Open") == "Open"
    publish(
        schema_dir,
        2,
        drop("formwork", "rebar", "embeds", "pour", "cure", "cold-weather-protection"),
    )
    found = preview(world, traveler)
    assert found.completes is True
    if blocked:
        world.block(traveler)
        refused(world, e.RouteStateError, e.MSG_BLOCKED, lambda: act(world, traveler, found))
        assert world.state_of(traveler, "Open") == "Open"
    else:
        act(world, traveler, found)
        assert world.state_of(traveler, "Open") == "Complete"


# --- the dial ------------------------------------------------------------------------------------


def dial(schema_dir: Path, value: str) -> None:
    path = schema_dir / "co.acme.routes@1.1.0.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["routes"][0]["dial"] = value
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


@pytest.mark.parametrize("held", ["work", "assignment", None])
def test_a_strict_route_is_not_loosened_over_touched_or_open_steps(
    world: RtWorld, schema_dir: Path, held: str | None
) -> None:
    edit_version_one(schema_dir, lambda route: route.update(dial="strict"))
    traveler = world.traveler()
    if held == "work":
        world.step("rob", traveler, "formwork", quantity="12")
    elif held == "assignment":
        offer(world, traveler, "formwork")
    publish(schema_dir, 2)
    dial(schema_dir, "controlled")
    if held is None:
        act(world, traveler)
    else:
        refused(world, e.RouteRuleError, COMBINE, lambda: preview(world, traveler))


def test_a_route_may_become_strict_over_worked_steps(world: RtWorld, schema_dir: Path) -> None:
    traveler = world.traveler()
    world.step("rob", traveler, "formwork", quantity="12")
    publish(schema_dir, 2)
    dial(schema_dir, "strict")
    act(world, traveler)


# --- what the hash covers ------------------------------------------------------------------------


def test_the_hash_covers_the_traveler_the_completion_and_the_inspections_to_cancel(
    world: RtWorld, schema_dir: Path
) -> None:
    traveler = world.traveler()
    publish(schema_dir, 2, drop("client-hold"))
    found = preview(world, traveler)
    assert found.completes is False and found.cancel_seen == (("Planned", None),)
    with open_uow(world.db, readonly=True) as uow:
        row = load_row(uow.conn(), traveler)
    assert row is not None
    others = [
        rc._delta_hash(replace(row, id="another"), found),  # pyright: ignore[reportPrivateUsage]
        rc._delta_hash(row, replace(found, completes=True)),  # pyright: ignore[reportPrivateUsage]
        rc._delta_hash(row, replace(found, cancel_seen=(("Scheduled", None),))),  # pyright: ignore[reportPrivateUsage]
        rc._delta_hash(row, replace(found, cancel_seen=(("Planned", "accept"),))),  # pyright: ignore[reportPrivateUsage]
    ]
    assert found.delta_hash not in others and len(set(others)) == len(others)
    assert rc._delta_hash(row, found) == found.delta_hash  # pyright: ignore[reportPrivateUsage]


def test_a_scheduled_inspection_is_cancelled_and_scheduling_makes_a_preview_stale(
    world: RtWorld, schema_dir: Path
) -> None:
    traveler = world.traveler()
    old = world.gate_inspection(traveler)
    publish(schema_dir, 2, drop("client-hold"))
    before = preview(world, traveler)
    checklist = coded_checklist(world, "pre-pour-hold", title="Pre-pour hold")
    world.call(
        "uma",
        "ScheduleInspection",
        inspection=old,
        checklist=checklist,
        scheduled_for="2026-12-01",
        inspector="M. Okafor",
    )
    refused(world, e.RouteStateError, AGAIN, lambda: act(world, traveler, before))
    assert inspection_state(world, old) == "Scheduled"
    act(world, traveler)
    assert inspection_state(world, old) == "Cancelled"


def test_a_target_for_another_commodity_refuses(world: RtWorld, schema_dir: Path) -> None:
    traveler = world.traveler()
    publish(schema_dir, 2)
    path = schema_dir / "co.acme.routes@1.1.0.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["routes"][0]["applies_to"]["commodity"] = "steel"
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    refused(
        world,
        e.RouteRuleError,
        e.MSG_COMMODITY,
        lambda: act(world, traveler, digest="0" * 64),
    )


# --- what a record and a preview hold (P2-RT2A S11 F1, F3) ----------------------------------------


def route_hash_of(world: RtWorld, traveler: str) -> str:
    return str(world.traveler_row(traveler)["route_hash"])


def record(world: RtWorld, traveler: str, seen: str | None, **more: Any) -> Any:
    extra = {} if seen is None else {"route_hash": seen}
    return world.call(
        "uma", "RecordStep", traveler_id=traveler, step_key="rebar", attempt=1, **extra, **more
    )


def test_a_record_with_the_hash_of_another_route_is_refused(
    world: RtWorld, schema_dir: Path
) -> None:
    traveler = world.traveler()
    seen = route_hash_of(world, traveler)
    publish(schema_dir, 2, reword("formwork"))
    act(world, traveler)
    assert route_hash_of(world, traveler) != seen
    refused(world, e.RouteStateError, e.MSG_ROUTE_MOVED, lambda: record(world, traveler, seen))
    record(world, traveler, route_hash_of(world, traveler))
    stored = world.rows("SELECT payload FROM events WHERE event_type = 'Step.Recorded'")[0]
    assert "route_hash" not in str(stored["payload"])


def test_a_record_that_names_no_hash_is_taken(world: RtWorld, schema_dir: Path) -> None:
    traveler = world.traveler()
    publish(schema_dir, 2, reword("formwork"))
    act(world, traveler)
    record(world, traveler, None)


def test_a_preview_says_which_planned_quantities_move_and_its_hash_holds_what_they_were(
    world: RtWorld, schema_dir: Path
) -> None:
    traveler = world.traveler()
    item = str(world.traveler_row(traveler)["subject_id"])
    was = lines(world, traveler)["formwork"]["quantity_planned"]
    publish(schema_dir, 2)
    set_qty(world, item, "20")
    found = preview(world, traveler)
    assert (found.changed, found.differences) == ((), ())
    moved = {q.step_key: (q.before, q.after, q.unit) for q in found.quantities}
    assert moved["formwork"] == (was, "20", "m3")
    act(world, traveler, found)
    assert lines(world, traveler)["formwork"]["quantity_planned"] == "20"

    set_qty(world, item, "30")
    seen = preview(world, traveler)
    act(world, traveler, seen)
    # the same route, lines and figures again, but nothing moves now
    now = preview(world, traveler)
    assert now.quantities == () and now.steps == seen.steps
    assert now.delta_hash != seen.delta_hash
    refused(world, e.RouteStateError, AGAIN, lambda: act(world, traveler, seen))


def test_a_preview_says_that_a_step_loses_its_form_and_photos(
    world: RtWorld, schema_dir: Path
) -> None:
    path = schema_dir / f"{PACKAGE}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    step(data["routes"][0]["steps"], "pour")["evidence"] = {
        "form": "pour-record",
        "version": 1,
        "min_photos": 2,
    }
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    traveler = world.traveler()
    publish(schema_dir, 2, lambda steps: step(steps, "pour").pop("evidence"))
    found = preview(world, traveler)
    assert found.differences == (rc.StepDifference("pour", ["evidence"]),)


def test_every_part_of_a_definition_is_named() -> None:
    def defined(**more: Any) -> StepDef:
        return StepDef.model_validate({"key": "a", "name": "A", "instruction": "Do.", **more})

    changes: dict[str, dict[str, Any]] = {
        "name": {"name": "B"},
        "instruction": {"instruction": "Do more."},
        "unit": {"quantity": {"unit": "t"}},
        "evidence": {"evidence": {"form": "f", "version": 1}},
        "inspection": {"inspection": {"point": "hold", "checklist": "c", "party": "client"}},
        "signature": {"sign": "awp.controller"},
        "order": {"gate": True},
        "credit": {"credit": {"weight": 2}},
        "condition": {"when": {"q": "commodity", "is": "x"}},
        "other": {"dial": {"x": 1}},
    }
    for part, change in changes.items():
        assert rc._parts(defined(), defined(**change)) == [part], part  # pyright: ignore[reportPrivateUsage]
    assert rc._parts(defined(), defined(after=["b"])) == ["order"]  # pyright: ignore[reportPrivateUsage]


def test_a_preview_says_that_the_route_itself_changed(world: RtWorld, schema_dir: Path) -> None:
    traveler = world.traveler()
    publish(schema_dir, 2)
    path = schema_dir / "co.acme.routes@1.1.0.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    was = data["routes"][0]["title"]
    data["routes"][0] |= {"dial": "strict", "title": "Concrete pour, strict"}
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    found = preview(world, traveler)
    assert (found.changed, found.quantities) == ((), ())
    assert found.route_changes == (
        rc.RouteChange("title", was, "Concrete pour, strict"),
        rc.RouteChange("strictness", "controlled", "strict"),
    )
