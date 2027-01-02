"""The embedded terminal prints the shown state of a lapsed permit (P2-READY-T1).

The four client reads that the record grid, the context panel, the details tab and the record
screen use put the shown state in ``status``: ``Lapsed`` for a permit stored Active past its end,
``Active`` for one still valid, and a hidden permit reads as missing. The header of the workflow
menu leaves out ``since`` beside a state that is derived. The permit ledger is the permits
testkit's ``World`` on SQLite, read by the ``EmbeddedClient``.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from tl_adapters.backend import open_backend
from tl_adapters.db import as_target, create_schema, open_uow
from tl_core import shown_state
from tl_core.schema_provider import use_provider
from tl_core.services.workflow import WorkflowStatus
from tl_core.settings.service import set_setting
from tl_mod_permits.handlers import common as common_handlers
from tl_mod_permits.handlers import permit as permit_handlers
from tl_testkit.permits.permit_world import SCOPE, World, shared_provider
from tl_tui.embedded import EmbeddedClient
from tl_tui.widgets.workflow_menu import header_text

#: The clock the reads take as ``now``: the permit issued in 2020 is past its end on it.
AS_OF = datetime(2026, 3, 4, 5, 6, 59, tzinfo=UTC)
#: Long past on any clock: the permit issued then is stored Active and shown Lapsed.
THEN = datetime(2020, 1, 5, 7, 0, tzinfo=UTC)
PERMIT_TYPE = "permits.Permit"


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[World]:
    db = as_target(tmp_path / "permits.db")
    create_schema(db)
    made = World(db)
    monkeypatch.setattr(permit_handlers, "now", lambda: made.at)
    monkeypatch.setattr(common_handlers, "now", lambda: made.at)
    monkeypatch.setattr(shown_state, "utcnow", lambda: AS_OF)
    with use_provider(shared_provider()):
        made.people()
        with open_uow(db) as uow:
            set_setting(
                uow, key="project.time_zone", layer="company", value="UTC",
                actor="user:sue", source="test", reason="test",
            )  # fmt: skip
        yield made


def lapsed(world: World) -> str:
    """An Active permit whose validity ended in 2020, stored Active."""
    world.at = THEN
    permit = world.active(needed_from="2020-01-05", needed_until="2020-01-06")
    assert world.state(permit) == "Active"
    return permit


def current(world: World) -> str:
    """An Active permit valid until 2099."""
    world.at = datetime(2099, 1, 5, 7, 0, tzinfo=UTC)
    return world.active(needed_from="2099-01-05", needed_until="2099-01-06")


def key_of(world: World, record: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))


def client_for(world: World, actor: str = "user:sue") -> EmbeddedClient:
    factory = open_backend(world.db)
    return EmbeddedClient(factory, actor=actor)


def test_get_record_and_get_record_by_id_show_a_lapsed_permit_lapsed(world: World) -> None:
    permit = lapsed(world)
    client = client_for(world)
    try:
        by_key = client.get_record(SCOPE, key_of(world, permit))
        by_id = client.get_record_by_id(permit)
        assert by_key is not None and by_key["status"] == "Lapsed"
        assert by_id is not None and by_id["status"] == "Lapsed"
    finally:
        client.close()


def test_get_record_and_get_record_by_id_show_a_current_permit_active(world: World) -> None:
    permit = current(world)
    client = client_for(world)
    try:
        by_key = client.get_record(SCOPE, key_of(world, permit))
        by_id = client.get_record_by_id(permit)
        assert by_key is not None and by_key["status"] == "Active"
        assert by_id is not None and by_id["status"] == "Active"
    finally:
        client.close()


def test_list_records_shows_each_permit_by_its_shown_state(world: World) -> None:
    old = lapsed(world)
    new = current(world)
    client = client_for(world)
    try:
        rows = {r["id"]: r["status"] for r in client.list_records(SCOPE, record_type=PERMIT_TYPE)}
        assert rows == {old: "Lapsed", new: "Active"}
    finally:
        client.close()


def test_query_records_shows_a_lapsed_permit_lapsed(world: World) -> None:
    permit = lapsed(world)
    client = client_for(world)
    try:
        rows = client.query_records(SCOPE, "")
        assert [r["status"] for r in rows if r["id"] == permit] == ["Lapsed"]
    finally:
        client.close()


def test_a_hidden_permit_reads_as_missing(world: World) -> None:
    secret = world.hidden_record()
    hidden = world.request("dora", for_record_id=secret)
    client = client_for(world, actor="user:uma")
    try:
        assert client.get_record(SCOPE, key_of(world, hidden)) is None
        assert client.get_record_by_id(hidden) is None
        assert hidden not in {r["id"] for r in client.list_records(SCOPE)}
    finally:
        client.close()


def test_header_text_of_a_lapsed_state_has_no_since() -> None:
    status = WorkflowStatus(
        record_id="r1",
        key="P123-PTW-0001",
        workflow="permits.permit",
        workflow_version=1,
        state="Active",
        state_label="Lapsed",
        entered_at="2020-01-05T07:00:00+00:00",
        version=3,
        options=[],
    )
    assert header_text(status) == "P123-PTW-0001  permits.permit v1\nState: Lapsed"


def test_header_text_of_a_stored_state_keeps_since() -> None:
    status = WorkflowStatus(
        record_id="r1",
        key="P123-PTW-0002",
        workflow="permits.permit",
        workflow_version=1,
        state="Suspended",
        state_label="Suspended",
        entered_at="2026-10-09T09:05:00+00:00",
        version=2,
        options=[],
    )
    assert header_text(status) == (
        "P123-PTW-0002  permits.permit v1\nState: Suspended  (since 2026-10-09 09:05)"
    )
