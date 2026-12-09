"""Pin (P2-VP2 S5): no command of the module takes a class, so no writer of one exists to guard."""

from __future__ import annotations

from tl_mod_models.module import COMMANDS

CLASS_WORDS = ("confidentiality", "class", "classification")


def test_no_command_of_the_module_has_a_class_field() -> None:
    found = [
        f"{spec.model.__name__}.{name}"
        for spec in COMMANDS
        for name in spec.model.model_fields
        if any(word in name.lower() for word in CLASS_WORDS)
    ]
    assert not found, (
        f"{found} takes a class: P2-VP2 S5 "
        "(docs/tickets/P2-VP2/S5-models-class-rules.md) left the class rules as pure functions "
        "because no command takes a class. The writer of that field must call "
        "tl_mod_models.rules.check_model_class before the write (and the xref write "
        "xref_allowed); add a test that it does, then update this pin."
    )
