"""The hand-written models and the declared inputs name the same fields (S1b, S5)."""

from __future__ import annotations

import pytest
from tl_core.services.commands import Command
from tl_mod_techreg._kit import KIT, VoidItem
from tl_mod_techreg.commands import (
    ApplyRegisterImport,
    CreateItem,
    CreateTravelers,
    ReviseRegisterItem,
    SetItemClass,
    SupersedeItem,
)


@pytest.mark.parametrize(
    "model",
    [
        CreateItem,
        SetItemClass,
        ReviseRegisterItem,
        SupersedeItem,
        VoidItem,
        ApplyRegisterImport,
        CreateTravelers,
    ],
)
def test_the_model_and_the_declaration_have_the_same_fields(model: type[Command]) -> None:
    command = KIT.command(model.__name__)
    declared = command.inputs
    engine = {*Command.model_fields, command.target, "expected_version"}
    fields = {k: v for k, v in model.model_fields.items() if k not in engine}
    assert {i.name for i in declared} == set(fields)
    assert {i.name for i in declared if i.required} == {
        name for name, field in fields.items() if field.is_required()
    }
