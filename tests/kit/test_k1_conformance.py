"""The ``export_gate`` rule of the conformance suite (P2-KIT-K1), passed by scaffold in every
export mode and failed by a door that does not hold."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest
from tl_adapters.db import DbTarget
from tl_api.routes import registers as register_routes
from tl_core.auth.errors import ForbiddenError
from tl_core.modules import ModuleSpec, load_modules
from tl_testkit.kit.conformance import KitCase, check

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
