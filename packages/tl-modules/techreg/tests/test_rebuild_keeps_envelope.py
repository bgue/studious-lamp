"""A rebuild of one kit projector leaves the envelope as it was (P2-QUAL SR2b, F4)."""

from __future__ import annotations

from tl_adapters.db import open_uow, rebuild_projections
from tl_core import confidentiality as cf
from tl_core.ledger import NewEvent
from tl_core.util import new_ulid
from tl_mod_techreg.names import ITEM
from tl_mod_techreg.testing import PACK, ItemWorld
from tl_testkit.quality.punch_world import SCOPE

ENVELOPE = "SELECT * FROM cur_core_record ORDER BY id"


def retitle(world: ItemWorld, record: str) -> None:
    version = int(world.scalar("SELECT version FROM cur_core_record WHERE id = :i", i=record))
    with cf.system_view(), open_uow(world.db) as uow:
        uow.append(
            stream_id=record,
            stream_type=ITEM,
            scope=SCOPE,
            expected_version=version,
            events=[
                NewEvent(
                    event_type="Record.Updated",
                    payload={"changes": {"title": [None, "Retitled"]}},
                )
            ],
            actor="user:uma",
            source="test",
            correlation_id=new_ulid(),
        )


def test_a_command_still_runs_after_a_rebuild_of_the_item_projector(world: ItemWorld) -> None:
    line = world.item("6-P-100", "piping.line")
    world.set_class(line, "restricted")
    retitle(world, line)  # an event the item projector does not replay, after its own
    live = world.rows(ENVELOPE)
    rebuild_projections(world.db, types=["techreg_item"])
    assert world.rows(ENVELOPE) == live
    world.set_class(line, "internal")
    assert world.create("uma", item_type="piping.line", pack=PACK, key="6-P-101").stream_id
