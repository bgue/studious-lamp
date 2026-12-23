"""The class word of a hand-appended ``Item.Created`` (P2-REGISTER S1b).

``Item.Created`` is a declared insert, so the word of the payload is stored as it is: a hiding
column takes no conversion (module-kit C9). ``CreateItem`` writes NULL or ``restricted`` only; a
later writer goes through ``classes.normal``. These tests hold what any other word does.
"""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.ledger import NewEvent
from tl_core.services import queries
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.link_queries import links_of
from tl_core.services.links import AddLink, handle_add_link
from tl_core.util import new_ulid
from tl_mod_techreg.names import ITEM
from tl_mod_techreg.testing import PACK, ItemWorld
from tl_testkit.quality.punch_world import SCOPE

READERS = {
    "user": cf.Viewer(actor="user:uma", level=0, account="user:uma"),
    "controller": cf.Viewer(actor="user:con", level=0, account="user:con"),
    "nobody": cf.LOWEST,
    "cleared": cf.Viewer(actor="user:dora", level=1, account="user:dora"),
    "admin": cf.Viewer(actor="user:ada", level=1, account="user:ada"),
}


def _append(world: ItemWorld, key: str, word: str | None, parent: str) -> str:
    """``Record.Created`` and ``Item.Created`` by hand, as no command writes them."""
    item = new_ulid()
    created: dict[str, Any] = {
        "record_type": ITEM,
        "key": key,
        "title": key,
        "description": None,
        "psets": {},
    }
    payload: dict[str, Any] = {
        "record_id": item,
        "item_type": "piping.iso",
        "pack": PACK,
        "key": key,
        "parent_id": parent,
        "origin": "created",
        "class": word,
        "feed_policy": "none",
    }
    with cf.system_view(), open_uow(world.db) as uow:
        uow.append(
            stream_id=item,
            stream_type=ITEM,
            scope=SCOPE,
            expected_version=0,
            events=[
                NewEvent(event_type="Record.Created", payload=created),
                NewEvent(event_type="Item.Created", payload=payload),
            ],
            actor="user:con",
            source="test",
            correlation_id=new_ulid(),
            causation_id=None,
        )
    return item


def _link(world: ItemWorld, item: str, to: str) -> None:
    with cf.system_view(), open_uow(world.db) as uow:
        handle_add_link(
            uow,
            AddLink(
                actor="user:con",
                source="test",
                scope=SCOPE,
                from_id=item,
                to_id=to,
                relation="belongs_to",
                link_source="rule",
            ),
            by_module=True,
        )


def _links(uow: Any, item: str) -> list[str] | str:
    try:
        return [link.relation for link in links_of(uow, item)]
    except RecordNotFoundError:
        return "not found"


def _answers(world: ItemWorld, item: str, budget: str, viewer: cf.Viewer) -> dict[str, Any]:
    """What ``viewer`` is told of ``item``: hidden, list, get, history, events, links."""
    with open_uow(world.db, readonly=True) as uow, cf.use_viewer(viewer):
        conn = uow.conn()
        clause, params = cf.not_hidden("r.id", viewer)
        listed = conn.execute(
            text(f"SELECT r.id FROM cur_techreg_item r WHERE {clause}"), params
        ).scalars()
        events = uow.ledger.read_after(0, scope=SCOPE, limit=1000)
        record = queries.get_record_by_id(uow, item)
        history = queries.record_history(uow, item)
        return {
            "hidden": cf.is_hidden(conn, item, viewer),
            "listed": item in set(listed),
            "got": None
            if record is None
            else (record["type"], record["status"], record["version"]),
            "history": [e.event_type for e in history],
            "events": [
                e.event_type for e in cf.filter_events(conn, events, viewer) if e.stream_id == item
            ],
            "links": _links(uow, item),
            "linked_from": sum(link.other_id == item for link in links_of(uow, budget)),
        }


def test_the_word_internal_reads_as_null_does(world: ItemWorld) -> None:
    line = world.item("6-P-200", "piping.line")
    budget = world.record("awp.ScopeItem", "P123-SCI-000001")
    null = _append(world, "I-NULL", None, line)
    word = _append(world, "I-WORD", "internal", line)
    for item in (null, word):
        _link(world, item, budget)
    for name, viewer in READERS.items():
        expected = _answers(world, null, budget, viewer)
        assert expected["hidden"] is False and expected["listed"] is True, name
        assert expected["links"] == ["belongs_to"] and expected["linked_from"] == 1, name
        assert _answers(world, word, budget, viewer) == expected, name
    child = world.create("uma", item_type="piping.weld", pack=PACK, parent_id=word)
    assert world.item_row(child.stream_id)["class"] is None
    assert world.created_payload(child.stream_id)["class"] is None


@pytest.mark.parametrize("word", ["secret", "privileged", "Internal", ""])
def test_any_other_word_hides_the_item_from_every_reader(world: ItemWorld, word: str) -> None:
    """The old projector raised in ``normal``; nothing checks the word at append now, so the row
    is written and the class filter must close it, to a cleared reader and an admin too."""
    line = world.item("6-P-200", "piping.line")
    budget = world.record("awp.ScopeItem", "P123-SCI-000001")
    item = _append(world, "I-ODD", word, line)
    _link(world, item, budget)
    assert world.item_row(item)["class"] == word
    ghost = new_ulid()
    for name, viewer in READERS.items():
        answers = _answers(world, item, budget, viewer)
        assert answers == _answers(world, ghost, budget, viewer) | {"hidden": True}, name
        assert answers["listed"] is False and answers["got"] is None, name
    with pytest.raises(RecordNotFoundError):
        world.create("dora", item_type="piping.weld", pack=PACK, parent_id=item)
