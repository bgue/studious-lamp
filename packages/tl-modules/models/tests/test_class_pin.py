"""Pin (P2-VP2 S5, rewritten in P2-MOD2 S6): the one writer of a class path is the ``xref`` guard.

No command of the module takes a class, so a model or scope is ``internal`` by absence. The only
write that meets a class is a record's ``xref`` (``SetPsetValues`` of the pset): the module's spec
names ``xref_guard:check_xref`` for it, and the function calls ``rules.xref_allowed``. A change
that drops the guard, or stops it asking the rule, fails here by name.
"""

from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest
from tl_adapters.db import DbTarget, open_uow
from tl_core import confidentiality as cf
from tl_core.modules import resolve_pset_guard
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.psets import SetPsetValues
from tl_mod_models import xref_guard
from tl_mod_models.module import COMMANDS, spec
from tl_testkit.models.world import FIXTURES, SCOPE, World

CLASS_WORDS = ("confidentiality", "class", "classification")


@pytest.fixture(autouse=True)
def fixture_schemas() -> Iterator[None]:
    with use_provider(DirectorySchemaProvider(FIXTURES)):
        yield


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
        "tl_mod_models.rules.check_model_class before the write; add a test that it does, then "
        "update this pin. The xref write is guarded by tl_mod_models.xref_guard.check_xref, which "
        "calls rules.xref_allowed (P2-MOD2 S6)."
    )


def test_the_spec_names_the_xref_guard_and_nothing_else() -> None:
    assert dict(spec().pset_guards) == {"xref": "tl_mod_models.xref_guard:check_xref"}
    assert resolve_pset_guard("xref") is xref_guard.check_xref


def test_the_guard_asks_xref_allowed_with_the_storage_and_both_classes(
    db: DbTarget, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pin text: the caller of ``rules.xref_allowed`` is ``xref_guard.check_xref``."""
    world = World(db)
    model = world.stored()
    seen: list[tuple[str, str | None, str]] = []

    def spy(storage: str, model_class: str | None, record_class: str) -> bool:
        seen.append((storage, model_class, record_class))
        return True

    monkeypatch.setattr(xref_guard, "xref_allowed", spy)
    cmd = SetPsetValues(
        actor="user:dora", source="test", scope=SCOPE, stream_id="R", expected_version=1,
        pset="xref", layer="standard", values={"kind": "model", "document_id": model},
    )  # fmt: skip
    row: Any = SimpleNamespace(id=world.open_doc)  # any readable record: internal
    merged = {"xref": {"kind": "model", "document_id": model}}
    with (
        open_uow(db, readonly=True) as uow,
        cf.use_viewer(cf.viewer_for_actor(uow.conn(), cmd.actor)),
    ):
        xref_guard.check_xref(uow, cmd, row, merged)
    assert seen == [("stored", "internal", "internal")], (
        "xref_guard.check_xref no longer calls tl_mod_models.rules.xref_allowed: the xref write "
        "has no class rule (ADR-0033 decision 6; P2-MOD2 S6)"
    )
