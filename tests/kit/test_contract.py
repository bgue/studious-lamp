"""The frozen contract of the module kit: scaffold's ``_kit.py`` against the hand-written module.

These hold before any piece is built, so a wrong expected output is found here and not by a piece.
"""

from __future__ import annotations

import inspect
from typing import Any

import pytest
import yaml
from tl_core.services.commands import Command
from tl_mod_scaffold import _kit, commands
from tl_mod_scaffold.guards import STATES
from tl_mod_scaffold.module import SCAFFOLD_COMMANDS, SCAFFOLD_GENERIC_COMMANDS
from tl_mod_scaffold.names import RECORD_TYPES, SCAFFOLD, SCAFFOLD_EVENTS
from tl_mod_scaffold.projectors import ScaffoldProjector
from tl_mod_scaffold.views import EXPORT_COLUMNS
from tl_schema.resources import schema_root

KIT = _kit.KIT
ROWS = {row.model.__name__: row for row in SCAFFOLD_COMMANDS}


def test_the_records_events_and_commands_are_the_modules() -> None:
    assert {r.record_type for r in KIT.records} == RECORD_TYPES
    assert {e.event_type for e in KIT.events} == SCAFFOLD_EVENTS
    assert [c.name for c in KIT.commands] == list(ROWS) == [m.__name__ for m in _kit.MODELS]
    assert KIT.projector == ScaffoldProjector.name


@pytest.mark.parametrize("model", _kit.MODELS, ids=lambda m: m.__name__)
def test_a_generated_model_is_the_published_one(model: type[Command]) -> None:
    """The same JSON schema and the same docstring, so ``openapi.json`` does not move."""
    old: Any = getattr(commands, model.__name__)
    assert model.model_json_schema() == old.model_json_schema()
    assert inspect.getdoc(model) == inspect.getdoc(old)


@pytest.mark.parametrize("command", KIT.commands, ids=lambda c: c.name)
def test_a_command_has_the_word_and_the_states_of_the_module(command: Any) -> None:
    assert command.word == ROWS[command.name].access
    assert command.states == STATES.get(command.name, ())
    assert {state for state, _ in command.transitions} <= set(command.states)


def test_the_generic_commands_and_the_export_columns_are_the_modules() -> None:
    scaffold = KIT.record("Scaffold")
    assert scaffold.record_type == SCAFFOLD
    assert set(scaffold.while_open) == SCAFFOLD_GENERIC_COMMANDS
    assert tuple(c.name for c in scaffold.columns)[: len(EXPORT_COLUMNS)] == EXPORT_COLUMNS


def test_the_spec_file_names_what_the_output_holds() -> None:
    spec = yaml.safe_load((schema_root() / "modules/scaffold/kit.yaml").read_text())
    assert list(spec["records"]) == [r.name for r in KIT.records]
    assert list(spec["events"]) == [e.event_type for e in KIT.events]
    assert list(spec["commands"]) == [c.name for c in KIT.commands]
    for command in KIT.commands:
        assert list(spec["commands"][command.name].get("inputs", {})) == [
            i.name for i in command.inputs
        ]
        assert spec["commands"][command.name]["label"] == command.label
