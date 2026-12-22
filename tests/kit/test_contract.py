"""The frozen contract of the module kit: scaffold's ``_kit.py`` against the hand-written module.

These hold before any piece is built, so a wrong expected output is found here and not by a piece.
"""

from __future__ import annotations

import inspect
from typing import Any

import pytest
import yaml
from tl_core.services.commands import Command
from tl_mod_scaffold import _kit
from tl_schema.resources import schema_root

from tests.kit import s8_oracle as s8

KIT = _kit.KIT
#: What the hand-written module had, recorded before it was removed.
OLD = s8.recorded()["contract"]


def test_the_records_events_and_commands_are_the_modules() -> None:
    assert sorted(r.record_type for r in KIT.records) == OLD["record_types"]
    assert sorted(e.event_type for e in KIT.events) == OLD["events"]
    assert [c.name for c in KIT.commands] == OLD["commands"] == [m.__name__ for m in _kit.MODELS]
    assert KIT.projector == OLD["projector"]


@pytest.mark.parametrize("model", _kit.MODELS, ids=lambda m: m.__name__)
def test_a_generated_model_is_the_published_one(model: type[Command]) -> None:
    """The same JSON schema and the same docstring, so ``openapi.json`` does not move."""
    old = OLD["models"][model.__name__]
    assert model.model_json_schema() == old["schema"]
    assert inspect.getdoc(model) == old["doc"]


@pytest.mark.parametrize("command", KIT.commands, ids=lambda c: c.name)
def test_a_command_has_the_word_and_the_states_of_the_module(command: Any) -> None:
    assert command.word == OLD["words"][command.name]
    assert list(command.states) == OLD["states"].get(command.name, [])
    assert {state for state, _ in command.transitions} <= set(command.states)


def test_the_generic_commands_and_the_export_columns_are_the_modules() -> None:
    scaffold = KIT.record("Scaffold")
    assert scaffold.record_type == OLD["scaffold_type"]
    assert sorted(scaffold.while_open) == OLD["generic_commands"]
    exported = OLD["export_columns"]
    assert [c.name for c in scaffold.columns][: len(exported)] == exported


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
