"""The conformance suite's parts of P2-KIT-K1, each passed by scaffold and failed by a broken one:
``export_gate`` in every export mode, and the reference filter in ``register_reads`` and
``hidden_left_out``."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest
from tl_adapters.db import DbTarget
from tl_api.routes import registers as register_routes
from tl_core.auth.errors import ForbiddenError
from tl_core.kit import reads
from tl_core.modules import ModuleSpec, load_modules
from tl_schema.kit.ir import FilterIR, Term
from tl_testkit.kit.conformance import KitCase, check
from tl_testkit.kit.world import WORKER, KitWorld

NewDb = Callable[[], DbTarget]
WORD = "scaffold.tag.green"


def case(**changes: Any) -> KitCase:
    def spec() -> ModuleSpec:
        found = next(s for s in load_modules() if s.name == "scaffold")
        assert found.kit is not None
        first, *rest = found.kit.records
        return replace(found, kit=replace(found.kit, records=(replace(first, **changes), *rest)))

    return KitCase(spec=spec, make=lambda _: "", answers={}, paths={})


@pytest.mark.parametrize(
    "changes",
    [{}, {"export": "cli"}, {"export": "none"}, {"export_word": WORD}],
    ids=["all", "cli", "none", "word"],
)
def test_scaffold_passes(changes: dict[str, str], new_db: NewDb) -> None:
    check(case(**changes), "export_gate", new_db())


def fails(broken: KitCase, rule: str, new_db: NewDb, says: str) -> None:
    with pytest.raises(AssertionError) as caught:
        check(broken, rule, new_db())
    message = str(caught.value)
    assert message.startswith(f"rule {rule}: ") and says in message, message


def test_a_door_left_open_when_the_export_is_off_fails(
    new_db: NewDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = register_routes.register_of

    def open_door(slug: str) -> Any:
        found = real(slug)
        return replace(found, record=replace(found.record, export="all"))

    monkeypatch.setattr(register_routes, "register_of", open_door)
    fails(case(export="cli"), "export_gate", new_db, "is off, but answers")


def test_an_export_word_that_is_not_asked_fails(
    new_db: NewDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(register_routes, "_require_export_word", lambda *_: None)
    fails(case(export_word=WORD), "export_gate", new_db, "is not refused the export")


def test_an_export_nobody_can_use_fails(new_db: NewDb, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_: Any) -> None:
        raise ForbiddenError("no")

    monkeypatch.setattr(register_routes, "_require_export_word", refuse)
    fails(case(export_word=WORD), "export_gate", new_db, "cannot export")


def test_an_unknown_export_word_is_a_review_line(new_db: NewDb) -> None:
    fails(case(export_word="scaffold.nowhere"), "review_lines", new_db, "scaffold.nowhere")


# --- the reference filter (G1) in register_reads and hidden_left_out ------------------------------

REQUEST = {
    "kind": "scaffold",
    "subject": "Scaffold at unit 4",
    "purpose": "Access to the valve",
    "elevation": "+12.0",
    "gridline": "C-4",
    "load_class": "Light",
    "duration_days": 14,
}
BY_REFERENCE = (
    FilterIR("request_key", "Request", "ref", (Term("typed", "request_id", "eq"),)),
    FilterIR("for_key", "For", "ref", (Term("typed", "for_record_id", "eq"),)),
)


def approved_request(world: KitWorld) -> str:
    made = world.call(
        "RaiseRequisition",
        who=WORKER,
        requisition=REQUEST,
        for_record_id=world.record("awp.IWP"),
    ).stream_id
    world.call("ApproveRequisition", requisition=made, expected_version=world.version(made))
    return made


def made_scaffold(world: KitWorld) -> str:
    request = approved_request(world)
    return world.call("RegisterScaffold", request_id=request, title="Scaffold A").stream_id


def referring() -> KitCase:
    """Scaffold with a reference filter on each of its reference columns."""

    def spec() -> ModuleSpec:
        found = next(s for s in load_modules() if s.name == "scaffold")
        assert found.kit is not None
        first, *rest = found.kit.records
        first = replace(first, filters=(*first.filters, *BY_REFERENCE))
        return replace(found, kit=replace(found.kit, records=(first, *rest)))

    erected = ("DesignScaffold", "ErectScaffold")
    tagged = (*erected, "TagScaffoldGreen")
    return KitCase(
        spec=spec,
        make=made_scaffold,
        answers={
            "RegisterScaffold": {"request_id": approved_request, "title": "Scaffold A"},
            "DesignScaffold": {"note": "SD-12"},
            "ErectScaffold": {},
            "InspectScaffold": {"result": "conditional", "note": "One board short"},
            "TagScaffoldGreen": {},
            "ReleaseScaffold": {},
            "ModifyScaffold": {"reason": "A higher lift"},
            "DismantleScaffold": {"reason": "Work done"},
            "RemoveScaffold": {"reason": "Not needed"},
        },
        paths={
            "Requested": (),
            "Designed": ("DesignScaffold",),
            "Erecting": erected,
            "Inspected": tagged,
            "In Use": (*tagged, "ReleaseScaffold"),
            "Modify": (*tagged, "ModifyScaffold"),
            "Dismantle": (*tagged, "DismantleScaffold"),
            "Removed": ("RemoveScaffold",),
        },
        unreached={"Scaffold.InspectionDue": "the inspections-due job appends it"},
    )


@pytest.mark.parametrize("rule", ["register_reads", "hidden_left_out", "screens"])
def test_scaffold_passes_with_reference_filters(rule: str, new_db: NewDb) -> None:
    check(referring(), rule, new_db())


@pytest.mark.parametrize(
    ("lookup", "says"),
    [("1 = 1", "lets other values through"), ("1 = 0", "loses a scaffold that has it")],
)
def test_register_reads_fails_a_reference_filter_that_ignores_the_key(
    lookup: str, says: str, new_db: NewDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(reads, "_ref_lookup", lambda *_: lookup)
    fails(referring(), "register_reads", new_db, says)


def test_hidden_left_out_fails_a_lookup_that_skips_the_viewer(
    new_db: NewDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = reads._ref_lookup  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(reads, "_ref_lookup", lambda column, mark, _: real(column, mark, False))
    fails(referring(), "hidden_left_out", new_db, "the reader may not read")
