"""F3: a binding is in no generic record list, search or feed card (P2-FIELD S2b)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from channel_support import SMS_A
from tl_adapters.db import DbTarget, open_uow
from tl_core.query.api import QuerySpec, run_query
from tl_core.services.feed_queries import list_feed
from tl_core.services.link_queries import search_linkable
from tl_core.services.queries import list_records
from tl_core.unlisted import UNLISTED_RECORD_TYPES
from tl_mod_channel.names import BINDING
from tl_testkit.channels.fake_sms import FakeSms

Bind = Callable[..., str]


def test_the_unlisted_type_is_the_binding_type() -> None:
    assert UNLISTED_RECORD_TYPES == frozenset({BINDING})


def test_no_generic_list_search_or_feed_shows_a_binding(
    db: DbTarget, sms: FakeSms, bind: Bind
) -> None:
    binding_id = bind("rgarcia", sms, SMS_A)
    with open_uow(db, readonly=True) as uow:
        listed = list_records(uow, "company")
        first_page = list_records(uow, "company", limit=10)
        by_type = list_records(uow, "company", record_type=BINDING)
        queried = run_query(uow, QuerySpec(scope="company"))
        typed = run_query(uow, QuerySpec(scope="company", record_type=BINDING))
        linkable = search_linkable(uow, "company", "BND")
        everything = search_linkable(uow, "company", "")
        page = list_feed(uow, "company")
    for rows in (listed, first_page, by_type, queried, typed):
        assert all(r["id"] != binding_id and r["type"] != BINDING for r in rows)
    assert linkable == [] and all(t.id != binding_id for t in everything)
    assert page.items == [] and binding_id not in page.labels
    assert all(binding_id not in item.record_ids for item in page.items)


def test_the_binding_is_still_a_record_for_its_own_stream(
    db: DbTarget, sms: FakeSms, bind: Bind, sql: Callable[..., list[Any]]
) -> None:
    binding_id = bind("rgarcia", sms, SMS_A)
    (row,) = sql("SELECT type, key FROM cur_core_record WHERE id = :i", i=binding_id)
    assert (row.type, row.key) == (BINDING, "BND-0001")
    assert sql(
        "SELECT seq FROM events WHERE stream_id = :i AND event_type = 'Record.Created'",
        i=binding_id,
    )


def test_other_records_still_list_and_make_cards(db: DbTarget, bind: Bind, sms: FakeSms) -> None:
    from tl_core.services.commands import CreateRecord
    from tl_core.services.records import handle_create_record

    bind("rgarcia", sms, SMS_A)
    with open_uow(db) as uow:
        handle_create_record(
            uow,
            CreateRecord(
                actor="user:ada",
                source="test",
                scope="company",
                record_type="core.Record",
                title="T",
                key="K-1",
            ),
        )
    with open_uow(db, readonly=True) as uow:
        assert [r["key"] for r in list_records(uow, "company")] == ["K-1"]
        assert [t.key for t in search_linkable(uow, "company", "")] == ["K-1"]
        assert len(list_feed(uow, "company").items) == 1
