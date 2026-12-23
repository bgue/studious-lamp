"""The hand-written ``CreateItem`` and the declared inputs name the same fields (S1b)."""

from __future__ import annotations

from tl_core.services.commands import Command
from tl_mod_techreg._kit import KIT
from tl_mod_techreg.commands import CreateItem


def test_the_model_and_the_declaration_have_the_same_fields() -> None:
    declared = KIT.command("CreateItem").inputs
    fields = {k: v for k, v in CreateItem.model_fields.items() if k not in Command.model_fields}
    assert {i.name for i in declared} == set(fields)
    assert {i.name for i in declared if i.required} == {
        name for name, field in fields.items() if field.is_required()
    }
