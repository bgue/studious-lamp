"""The field-added item number `{parent.key}-FW{seq:02}` (P2-REGISTER S1, owner item A-REG-5)."""

from __future__ import annotations

import contextvars
import json
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from tl_core.ledger import ConcurrencyError
from tl_core.services.errors import RecordNotFoundError, RetryableTransactionError
from tl_mod_techreg.names import FW_PATTERN
from tl_mod_techreg.testing import PACK, ItemWorld


def _iso(world: ItemWorld, key: str = "200-1045-01") -> str:
    line = (
        world.scalar("SELECT id FROM cur_core_record WHERE key = '6-P-200'")
        if world.has("6-P-200")
        else world.item("6-P-200", "piping.line")
    )
    return world.item(key, "piping.iso", str(line))


def _weld(world: ItemWorld, iso: str, who: str = "uma") -> Any:
    return world.create(who, item_type="piping.weld", pack=PACK, parent_id=iso)


def test_the_first_field_weld_is_fw01_and_the_next_fw02(world: ItemWorld) -> None:
    iso = _iso(world)
    first, second = _weld(world, iso), _weld(world, iso)
    assert (first.key, second.key) == ("200-1045-01-FW01", "200-1045-01-FW02")
    row = world.item_row(first.stream_id)
    assert row["local_no"] == "FW01" and row["parent_id"] == iso and row["origin"] == "created"
    assert world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=first.stream_id) == (
        first.key
    )
    assert world.created_payload(second.stream_id)["local_no"] == "FW02"


def test_the_count_is_per_parent(world: ItemWorld) -> None:
    one, two = _iso(world, "200-1045-01"), _iso(world, "200-1045-02")
    assert _weld(world, one).key == "200-1045-01-FW01"
    assert _weld(world, two).key == "200-1045-02-FW01"
    assert _weld(world, one).key == "200-1045-01-FW02"
    assert _weld(world, two).key == "200-1045-02-FW02"


def test_a_failed_create_burns_no_number(world: ItemWorld) -> None:
    iso = _iso(world)
    assert _weld(world, iso).key.endswith("-FW01")
    with pytest.raises(RecordNotFoundError):  # the number is taken, then the scope item is refused
        world.create("uma", item_type="piping.weld", pack=PACK, parent_id=iso, scope_item="NOPE")
    assert _weld(world, iso).key.endswith("-FW02")
    last = world.scalar("SELECT max(last_sequence) FROM cur_numbering")
    assert int(last) == 2


def test_a_number_whose_key_is_held_is_skipped_unrecorded(world: ItemWorld) -> None:
    iso = _iso(world)
    world.record("awp.IWP", "200-1045-01-FW01")  # a key typed by hand elsewhere
    made = _weld(world, iso)
    assert made.key == "200-1045-01-FW02"
    events = world.rows(
        "SELECT payload FROM events WHERE event_type = 'Numbering.Allocated'",
    )
    assert len(events) == 1  # FW01 was never recorded as allocated


def test_the_allocation_names_the_new_item_and_no_parent_id_or_key(world: ItemWorld) -> None:
    iso = _iso(world)
    made = _weld(world, iso)
    row = world.rows(
        "SELECT stream_id, payload FROM events WHERE event_type = 'Numbering.Allocated'"
    )[0]
    payload = json.loads(row["payload"]) if isinstance(row["payload"], str) else row["payload"]
    assert payload["record_id"] == made.stream_id and payload["pattern"] == FW_PATTERN
    assert payload["sequence"] == 1
    for text in (row["stream_id"], json.dumps(payload)):
        assert iso not in text and "200-1045-01" not in text


def test_an_allocated_item_with_a_restricted_parent_hides_its_allocation(world: ItemWorld) -> None:
    from tl_adapters.db import open_uow
    from tl_core import confidentiality as cf

    iso = _iso(world)
    world.set_class(iso, "restricted")
    made = _weld(world, iso, "dora")
    assert world.item_row(made.stream_id)["class"] == "restricted"
    rows = world.rows("SELECT event_id, stream_id, stream_type, event_type, payload FROM events")
    mine = {r["event_id"] for r in rows if r["event_type"] == "Numbering.Allocated"}
    assert len(mine) == 1
    with open_uow(world.db, readonly=True) as uow:
        assert cf.hidden_row_ids(uow.conn(), rows, cf.LOWEST) >= mine
        cleared = cf.Viewer(actor="user:dora", level=1, account="user:dora")
        assert not cf.hidden_row_ids(uow.conn(), rows, cleared) & mine


def _create_with_retry(world: ItemWorld, iso: str) -> str:
    for _ in range(40):
        try:
            return str(_weld(world, iso).key)
        except (ConcurrencyError, RetryableTransactionError):
            continue
    raise AssertionError("never got a number")


def test_concurrent_creates_get_distinct_numbers_without_a_gap(world: ItemWorld) -> None:
    iso = _iso(world)
    with ThreadPoolExecutor(max_workers=4) as pool:  # a thread does not inherit the installed rules
        jobs = [pool.submit(contextvars.copy_context().run, _create_with_retry, world, iso)
                for _ in range(8)]  # fmt: skip
        keys = [job.result() for job in jobs]
    assert sorted(keys) == [f"200-1045-01-FW{n:02d}" for n in range(1, 9)]
    assert (
        world.scalar("SELECT count(*) FROM cur_core_record WHERE key LIKE :k", k="200-1045-01-FW%")
        == 8
    )
