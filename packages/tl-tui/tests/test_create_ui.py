"""``tl_tui.create_ui``: the table of create forms, without the terminal (P2-VP1-S1).

The web client reads this table (``tl_web.create``): a fresh ``import tl_tui.create_ui`` must load
no ``textual`` and nothing from ``tl_tui.widgets``. S1 ships the table empty; a form ticket adds a
row, its name to ``EXPECTED_ROWS`` and valid answers to ``VALID_ANSWERS``.
"""

from __future__ import annotations

import subprocess
import sys
from typing import Any

import pytest
from pydantic import ValidationError
from tl_api.commands import command_spec
from tl_core.services.commands import Command
from tl_tui import create_ui
from tl_tui.action_ui import ENVELOPE, FormField
from tl_tui.create_ui import CREATE_UI, CreateUi

#: The ``(command, variant)`` rows of the table; each form ticket adds its rows under its marker.
EXPECTED_ROWS: frozenset[tuple[str, str]] = frozenset(
    [
        ("RaiseRequisition", "labor"),  # --- T01a labour (marker)
        # --- T01b material (marker)
        ("RaiseRequisition", "material"),
        # --- T01c general (marker)
        ("RaiseRequisition", "general"),
        ("RaisePunchItem", ""),  # --- T14 punch (marker)
        # --- T14b rfi (marker)
        ("RaiseTechnical", "rfi"),
        ("PlanInspection", ""),  # --- T4b inspection (marker)
    ]
)
#: Valid answers of each row (what a form posts, a ``record`` answer being the record's id).
VALID_ANSWERS: dict[tuple[str, str], dict[str, str]] = {
    ("RaiseRequisition", "labor"): {  # --- T01a labour (marker)
        "subject": "Pipefitters wave one",
        "craft": "Pipefitter",
        "headcount": "6",
        "start_date": "2026-11-02",
        "end_date": "2026-11-13",
        "priority": "normal",
        "for_record_id": "",
    },
    # --- T01b material (marker)
    ("RaiseRequisition", "material"): {
        "subject": "Pipe, 2 in",
        "item_id": "ITEM-1",
        "qty": "2.5",
        "uom": "m",
        "need_by": "",
        "priority": "normal",
        "for_record_id": "",
    },
    # --- T01c general (marker)
    ("RaiseRequisition", "general"): {
        "subject": "Crane for the rack",
        "general_type": "hot_work_support",
        "need_by": "",
        "priority": "normal",
        "for_record_id": "",
    },
    ("RaisePunchItem", ""): {  # --- T14 punch (marker)
        "subject": "Touch up paint, grid C4",
        "description": "",
        "area": "Level 2",
        "system": "",
        "due_on": "2026-12-20",
        "category": "B",
    },
    # --- T14b rfi (marker)
    ("RaiseTechnical", "rfi"): {
        "subject": "Beam B4 clash with duct",
        "question": "Can the duct drop below the beam at grid B4?",
        "proposed_solution": "",
        "discipline": "",
        "required_by": "2026-12-20",
        "potential_cost_impact": "unknown",
        "potential_schedule_impact": "no",
    },
    # --- T4b inspection (marker)
    ("PlanInspection", ""): {
        "title": "Hold point, rebar grid B4",
        "subject_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P8",
        "point": "hold",
        "area": "",
        "planned_on": "2026-12-21",
    },
}


def test_a_fresh_import_loads_no_textual_and_nothing_from_the_widgets() -> None:
    code = (
        "import sys, tl_tui.create_ui\n"
        "bad = sorted(m for m in sys.modules if m.split('.')[0] == 'textual'"
        " or m.startswith('tl_tui.widgets'))\n"
        "print(bad)\nsys.exit(1 if bad else 0)"
    )
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


def test_the_table_has_exactly_the_expected_rows() -> None:
    assert set(CREATE_UI) == EXPECTED_ROWS


def test_a_row_is_keyed_by_its_command_and_variant_and_names_a_command() -> None:
    for (command, variant), row in CREATE_UI.items():
        assert (row.command, row.variant) == (command, variant)
        assert command_spec(command) is not None, command


def test_every_row_builds_a_command_of_its_own_name_from_valid_answers() -> None:
    assert set(VALID_ANSWERS) == set(CREATE_UI), "every row needs valid answers here"
    for key, row in CREATE_UI.items():
        built = row.build(VALID_ANSWERS[key])
        assert isinstance(built, Command)
        assert type(built).__name__ == row.command
        assert (built.actor, built.source, built.scope) == tuple(ENVELOPE.values()), key
        type(built).model_validate(built.model_dump())  # it validates again as a whole


def test_the_rfi_row_builds_a_raise_technical_of_subtype_rfi() -> None:
    from tl_mod_correspondence.handlers.technical import RaiseTechnical

    built = CREATE_UI[("RaiseTechnical", "rfi")].build(VALID_ANSWERS[("RaiseTechnical", "rfi")])
    assert isinstance(built, RaiseTechnical) and built.subtype == "rfi"
    assert (built.to, built.cc, built.references) == ([], [], [])


def test_a_row_never_asks_for_the_requester_or_any_person() -> None:
    for row in CREATE_UI.values():
        names = {f.name for f in row.fields}
        assert not names & {"requester", "actor", "source", "scope", "csrf", "variant"}, row.command


def test_a_record_field_names_its_record_types_and_no_other_field_does() -> None:
    for row in CREATE_UI.values():
        for field in row.fields:
            assert bool(field.record_types) == (field.kind == "record"), (row.command, field.name)


def test_a_row_holds_a_module_read_word() -> None:
    for row in CREATE_UI.values():
        module, _, word = row.view_word.partition(".")
        assert module and word, row.command


# --- the shapes, without a row of the table -----------------------------------------------------


def test_a_form_field_has_the_three_new_kinds_and_a_default_with_no_record_types() -> None:
    plain = FormField("a", "A")
    assert plain.kind == "line" and plain.record_types == ()
    for kind in ("number", "date", "record"):
        field: Any = FormField("x", "X", kind=kind)  # type: ignore[arg-type]
        assert field.kind == kind
    pick = FormField("for", "For", kind="record", record_types=("awp.IWP", "awp.CWP"))
    assert pick.record_types == ("awp.IWP", "awp.CWP")


def test_a_create_ui_row_takes_keywords_and_is_frozen() -> None:
    def build(answers: dict[str, str]) -> Command:
        return Command.model_validate({**ENVELOPE})

    row = CreateUi(
        command="X", label="Make an X", page="xs", view_word="xs.view", fields=(), build=build
    )
    assert row.variant == ""
    with pytest.raises(TypeError):
        CreateUi("X", "", "Make an X", "xs", "xs.view", (), build)  # type: ignore[misc]  # noqa: PLE1120
    with pytest.raises(AttributeError):
        row.label = "Y"  # type: ignore[misc]


def test_the_module_exports_the_table_and_the_row_type() -> None:
    assert create_ui.__all__ == ["CREATE_UI", "CreateUi"]


def test_only_the_punch_inspection_and_requisition_rows_carry_a_prefill() -> None:
    with_prefill = {key: dict(row.prefill) for key, row in CREATE_UI.items() if row.prefill}
    assert with_prefill == {
        ("RaiseRequisition", "labor"): {"for_record_id": "link_record_id"},
        ("RaiseRequisition", "material"): {"for_record_id": "link_record_id"},
        ("RaiseRequisition", "general"): {"for_record_id": "link_record_id"},
        ("RaisePunchItem", ""): {"area": "location_text"},
        ("PlanInspection", ""): {"subject_id": "link_record_id", "area": "location_text"},
    }
    assert CREATE_UI[("RaiseTechnical", "rfi")].prefill == {}


def test_a_build_that_the_model_refuses_raises_validation_error_with_the_models_text() -> None:
    from tl_mod_requisitions.commands import RaiseRequisition

    with pytest.raises(ValidationError) as caught:
        RaiseRequisition.model_validate(
            {**ENVELOPE, "requisition": {"kind": "labor", "subject": "x", "headcount": 0}}
        )
    assert "headcount" in str(caught.value)


# --- the terminal's form widget is unchanged ------------------------------------------------------


def test_the_terminals_form_widget_asks_a_new_kind_as_a_line() -> None:
    from textual.widgets import Input
    from tl_tui.widgets.action_form import ActionFormScreen, ChoiceField

    for kind in ("number", "date", "record"):
        field: Any = FormField("x", "X", kind=kind, record_types=("awp.IWP",))  # type: ignore[arg-type]
        editor = ActionFormScreen("t", (field,))._editor(field)  # pyright: ignore[reportPrivateUsage]
        assert type(editor) is Input and not isinstance(editor, ChoiceField), kind
