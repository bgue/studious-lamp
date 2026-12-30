"""The link source ``module`` (ADR-0090 d4): written and ended only by a module's own path."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from tl_adapters.db import DbTarget, as_target, create_schema, open_uow
from tl_core import confidentiality
from tl_core.services.commands import CreateRecord
from tl_core.services.errors import (
    LinkNotFoundError,
    ReservedLinkSourceError,
    UnsupportedRecordTypeError,
)
from tl_core.services.links import (
    AcceptLink,
    AddLink,
    DeclineLink,
    FlagLink,
    RepinLink,
    RetractLink,
    SuggestLink,
    VerifyLink,
    handle_accept_link,
    handle_add_link,
    handle_decline_link,
    handle_flag_link,
    handle_repin_link,
    handle_retract_link,
    handle_suggest_link,
    handle_verify_link,
)
from tl_core.services.records import handle_create_record

SCOPE = "project:P123"
KEPT = "this link is kept by its module; change it there"
#: act, its command, its own fields, and whether it needs a suggested link
ACTS: list[tuple[Any, Any, dict[str, Any], bool]] = [
    (handle_accept_link, AcceptLink, {}, True),
    (handle_decline_link, DeclineLink, {}, True),
    (handle_repin_link, RepinLink, {"pin": "B"}, False),
    (handle_verify_link, VerifyLink, {}, False),
    (handle_flag_link, FlagLink, {"status": "stale", "reason": "r"}, False),
    (handle_retract_link, RetractLink, {"reason": "r"}, False),
]


@pytest.fixture
def db(new_db: Callable[[], str], seed_actor: Callable[..., None]) -> DbTarget:
    target = as_target(str(new_db()))
    create_schema(target)
    seed_actor(target)
    return target


def run(db: DbTarget, handler: Any, model: Any, *, by_module: bool = False, **fields: Any) -> Any:
    cmd = model(actor="user:u", source="test", scope=SCOPE, **fields)
    more = {"by_module": True} if by_module else {}
    with open_uow(db) as uow:
        return handler(uow, cmd, **more)


def ends(db: DbTarget) -> dict[str, Any]:
    made: dict[str, Any] = {}
    for name, key in (("from_id", "M-1"), ("to_id", "S-1")):
        fields: dict[str, Any] = {"record_type": "core.Record", "title": key, "key": key}
        made[name] = run(db, handle_create_record, CreateRecord, **fields).stream_id
    return made


def events(db: DbTarget, link: str) -> list[str]:
    with open_uow(db, readonly=True) as uow:
        return [e.event_type for e in uow.ledger.read_stream(link)]


@pytest.mark.parametrize(
    ("handler", "model"), [(handle_add_link, AddLink), (handle_suggest_link, SuggestLink)]
)
def test_only_a_module_writes_a_module_link(db: DbTarget, handler: Any, model: Any) -> None:
    pair = ends(db)
    with pytest.raises(ReservedLinkSourceError):
        run(db, handler, model, link_source="module", **pair)
    made = run(db, handler, model, by_module=True, link_source="module", **pair)
    assert made.events[0].payload["source"] == "module"


@pytest.mark.parametrize(("handler", "model", "fields", "suggested"), ACTS)
def test_no_generic_act_changes_a_module_link(
    db: DbTarget, handler: Any, model: Any, fields: dict[str, Any], suggested: bool
) -> None:
    make, command = (handle_suggest_link, SuggestLink) if suggested else (handle_add_link, AddLink)
    link = run(db, make, command, by_module=True, link_source="module", **ends(db)).stream_id
    before = events(db, link)
    with pytest.raises(UnsupportedRecordTypeError) as seen:
        run(db, handler, model, link_id=link, **fields)
    assert str(seen.value) == KEPT
    assert events(db, link) == before


def test_a_hidden_module_link_answers_as_a_missing_one(
    db: DbTarget, monkeypatch: pytest.MonkeyPatch
) -> None:
    pair = ends(db)
    link = run(db, handle_add_link, AddLink, by_module=True, link_source="module", **pair).stream_id
    monkeypatch.setattr(confidentiality, "hidden_among", lambda conn, ids, viewer=None: set(ids))
    with pytest.raises(LinkNotFoundError):
        run(db, handle_retract_link, RetractLink, link_id=link, reason="r")


def test_the_module_retracts_and_the_same_ends_link_again(db: DbTarget) -> None:
    pair = ends(db)
    fields: dict[str, Any] = {"link_source": "module", **pair}
    link = run(db, handle_add_link, AddLink, by_module=True, **fields).stream_id
    run(db, handle_retract_link, RetractLink, by_module=True, link_id=link, reason="moved")
    assert events(db, link)[-1] == "Link.Retracted"
    again = run(db, handle_add_link, AddLink, by_module=True, **fields).stream_id
    assert again != link


def test_a_manual_link_is_changed_as_before(db: DbTarget) -> None:
    link = run(db, handle_add_link, AddLink, **ends(db)).stream_id
    run(db, handle_retract_link, RetractLink, link_id=link, reason="wrong")
    assert events(db, link)[-1] == "Link.Retracted"
