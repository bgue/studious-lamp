"""A rebuild of any selection also rebuilds ``core_subject`` (P2-HSQL-T)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters._unit import selected_projectors
from tl_adapters.db import DbTarget, create_schema, open_uow, rebuild_projections
from tl_core.ledger import NewEvent
from tl_core.projection import InMemoryRegistry
from tl_core.projection.defaults import default_registry
from tl_core.projection.testing import CounterProjector
from tl_core.util import new_ulid


def names(types: list[str] | None, registry: InMemoryRegistry) -> list[str]:
    return [p.name for p in selected_projectors(registry, types)]


def test_a_selection_includes_the_subject_projector_in_registry_order() -> None:
    registry = default_registry()
    assert names(["outbox", "links"], registry) == ["links", "core_subject", "outbox"]
    assert names(None, registry) == [p.name for p in registry.all()]


def test_a_registry_without_the_subject_projector_is_left_as_it_is() -> None:
    counter = CounterProjector()
    registry = InMemoryRegistry([counter])
    assert names([counter.name], registry) == [counter.name]


def test_an_unknown_name_is_still_refused() -> None:
    with pytest.raises(KeyError, match="nothing"):
        names(["nothing"], default_registry())


@pytest.mark.parametrize("name", ["core_record", "pset_values"])
def test_a_projector_whose_table_others_write_is_rebuilt_with_all(name: str) -> None:
    registry = default_registry()
    assert names([name], registry) == [p.name for p in registry.all()]


def test_a_removed_pset_value_stays_removed(new_db: Callable[[], DbTarget]) -> None:
    db, stream = new_db(), new_ulid()
    create_schema(db)
    psets = {"p": {"x": 1}}
    steps: list[tuple[str, dict[str, Any]]] = [
        ("Record.Created", {"record_type": "core.Record", "title": "t", "psets": psets}),
        ("Pset.ValuesSet", {"pset": "p", "layer": "standard", "values": {"y": 2}, "units": {}}),
        ("Record.Updated", {"changes": {"psets": [{"p": {"x": 1, "y": 2}}, psets]}}),
    ]
    for version, (event_type, payload) in enumerate(steps):
        with open_uow(db) as uow:
            uow.append(
                stream_id=stream,
                stream_type="core.Record",
                scope="project:P123",
                expected_version=version,
                events=[NewEvent(event_type=event_type, payload=payload)],
                actor="user:ada",
                source="test",
                correlation_id=new_ulid(),
            )

    def paths() -> list[str]:
        with open_uow(db, readonly=True) as uow:
            return list(uow.conn().execute(text("SELECT path FROM cur_pset_values")).scalars())

    assert paths() == ["psets.p.x"]
    rebuild_projections(db, types=["pset_values"])
    assert paths() == ["psets.p.x"]


def test_a_partial_rebuild_repairs_the_table(new_db: Callable[[], DbTarget]) -> None:
    db = new_db()
    create_schema(db)
    with open_uow(db) as uow:
        uow.conn().execute(text("INSERT INTO cur_core_subject (id) VALUES ('stray')"))
    rebuild_projections(db, types=["links"])
    with open_uow(db, readonly=True) as uow:
        assert uow.conn().execute(text("SELECT count(*) FROM cur_core_subject")).scalar_one() == 0
