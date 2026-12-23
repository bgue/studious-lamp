"""Permit confidentiality rows (P2-PTW S2): a permit is hidden through the record the work is for,
a gas test through its permit (the second hop), an isolation through its own point record.

Rows are made through the permit commands and the ledger events S3 will one day write (a gas test
and an isolation have no command yet); a restricted record through the correspondence module's own
command. Five readers: nobody (the default), an agent, a viewer, an ordinary user and the foreman
who asked for the permit; the cleared reader sees all of it.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.modules import load_modules
from tl_core.services import queries
from tl_core.services.errors import RecordNotFoundError
from tl_core.util import new_ulid
from tl_mod_permits.handlers import permit as permit_handlers  # noqa: E402
from tl_mod_permits.names import GAS_TEST, ISOLATION, PERMIT  # noqa: E402
from tl_testkit.permits.permit_world import SCOPE, World  # noqa: E402

READERS = {
    "nobody": cf.LOWEST,
    "agent": cf.Viewer(actor="agent:bot", level=0, account=""),
    "viewer": cf.Viewer(actor="user:vera", level=0, account="user:vera"),
    "user": cf.Viewer(actor="user:uma", level=0, account="user:uma"),
    "foreman": cf.Viewer(actor="user:rob", level=0, account="user:rob"),
}
CLEARED = cf.Viewer(actor="user:dora", level=1, account="user:dora")
MISSING = "no record with that id"


@pytest.fixture
def world(new_db: Callable[[], DbTarget], monkeypatch: pytest.MonkeyPatch) -> World:
    target = new_db()
    create_schema(target)
    made = World(target)
    made.people()
    monkeypatch.setattr(permit_handlers, "now", lambda: made.at)
    return made


def hidden(world: World, record: str, viewer: cf.Viewer) -> bool:
    with open_uow(world.db, readonly=True) as uow:
        return cf.is_hidden(uow.conn(), record, viewer)


def listed(world: World, viewer: cf.Viewer, record_type: str) -> list[str]:
    with open_uow(world.db, readonly=True) as uow, cf.use_viewer(viewer):
        return [r["id"] for r in queries.list_records(uow, SCOPE, record_type=record_type)]


def secret_set(world: World) -> tuple[str, str, str, str]:
    """A permit for a restricted record, its gas test, an open permit and its gas test."""
    secret = world.hidden_record()
    iwp = world.record("awp.IWP", "IWP-1")
    hid = world.request("dora", "hot_work", for_record_id=secret)
    open_ = world.request("rob", "hot_work", for_record_id=iwp)
    return hid, world.gas_test(hid), open_, world.gas_test(open_)


def test_the_three_permits_rows_are_adjacent_subject_links() -> None:
    # found by type, so a row another module adds after them (models, P2-VP2 S4) does not move them
    types = [row[0] for row in cf.SUBJECT_LINKS]
    first = types.index(PERMIT)
    assert cf.SUBJECT_LINKS[first : first + 3] == (
        ("permits.Permit", "cur_permits_permit", "id", "for_record_id"),
        ("permits.Isolation", "cur_permits_isolation", "id", "point_record_id"),
        ("permits.GasTest", "cur_permits_gas_test", "id", "permit_id"),
    )
    assert {r[0] for r in cf.SUBJECT_LINKS[first : first + 3]} == {PERMIT, ISOLATION, GAS_TEST}


def test_a_permit_and_its_gas_test_on_a_restricted_record_are_absent_for_five_readers(
    world: World,
) -> None:
    hid, hid_gas, open_, open_gas = secret_set(world)
    ghost = new_ulid()
    with open_uow(world.db, readonly=True) as uow:
        rows = [
            dict(r)
            for r in uow.conn()
            .execute(
                text("SELECT event_id, stream_id, stream_type, event_type, payload FROM events")
            )
            .mappings()
        ]
    own = {r["event_id"] for r in rows if r["stream_id"] in (hid, hid_gas)}
    assert own
    for name, viewer in READERS.items():
        for record in (hid, hid_gas):
            assert hidden(world, record, viewer), (name, record)
        for record in (open_, open_gas):
            assert not hidden(world, record, viewer), (name, record)
        assert listed(world, viewer, PERMIT) == [open_], name
        assert listed(world, viewer, GAS_TEST) == [open_gas], name
        with open_uow(world.db, readonly=True) as uow, cf.use_viewer(viewer):
            for record in (hid, hid_gas):
                assert queries.get_record_by_id(uow, record) is None
                assert queries.record_history(uow, record) == queries.record_history(uow, ghost)
            assert cf.hidden_row_ids(uow.conn(), rows) & own == own, name
            feed = [r for r in rows if r["event_id"] not in cf.hidden_row_ids(uow.conn(), rows)]
            assert not {r["stream_id"] for r in feed} & {hid, hid_gas}, name
    for record in (hid, hid_gas):
        assert not hidden(world, record, CLEARED)
    assert sorted(listed(world, CLEARED, PERMIT)) == sorted([hid, open_])
    assert sorted(listed(world, CLEARED, GAS_TEST)) == sorted([hid_gas, open_gas])


def test_an_isolation_with_no_point_record_is_its_own_subject(world: World) -> None:
    free = world.isolation()
    for viewer in READERS.values():
        assert not hidden(world, free, viewer)


def test_a_hidden_permit_and_a_missing_id_answer_alike_on_approve_and_request(
    world: World,
) -> None:
    hid, _gas, _open, _og = secret_set(world)
    answers = set()
    for record in (hid, new_ulid()):
        with pytest.raises(RecordNotFoundError) as caught:
            world.call("sue", "ApprovePermit", permit=record)
        answers.add(str(caught.value))
    with pytest.raises(RecordNotFoundError) as caught:
        world.request("sue", for_record_id=world.hidden_record())
    answers.add(str(caught.value))
    assert answers == {MISSING}
    assert world.state(hid) == "Requested"


def test_the_hidden_sql_is_under_the_join_limit_with_the_permit_rows(world: World) -> None:
    assert "permits" in {spec.name for spec in load_modules()}
    for viewer in (*READERS.values(), CLEARED):
        sql = cf.hidden_sql(viewer)
        assert sql is not None
        assert sql.split(" WHERE ")[0].count("JOIN") < 64, viewer  # the joins of the one FROM
        statement = f"SELECT x.id FROM cur_core_record x WHERE x.id IN ({sql})"
        with open_uow(world.db, readonly=True) as uow:
            conn = uow.conn()
            conn.execute(text(f"EXPLAIN {statement}"), cf.params_for(sql, viewer)).all()
            conn.execute(text(statement), cf.params_for(sql, viewer)).all()


# --- the stages of a permit (P2-SITEFORMS S3, Sec-9): hidden answers as absent ---


def stage_set(world: World) -> tuple[str, str]:
    """An Active permit for a restricted record, signed on to by the cleared reader, and an open
    Active permit the five readers may read."""
    from tl_testkit.permits.permit_world import stage_pin

    secret = world.hidden_record()
    hid = world.request("dora", "general", for_record_id=secret)
    world.person("eve", ("user", "document_controller"), grant="superuser")
    world.call("eve", "ApprovePermit", permit=hid)
    world.issue(hid, who="eve")
    world.call(
        "dora",
        "SignOnPermit",
        permit=hid,
        form_pin=stage_pin(world.provider, "sign_on"),
        answers=[{"q": "note", "value": "secret words", "note": None}],
    )
    return hid, world.active("general", for_record_id=world.record("awp.IWP", "IWP-9"))


def test_the_stage_reads_answer_a_hidden_permit_as_an_absent_one_for_five_readers(
    world: World,
) -> None:
    from tl_core.schema_provider import use_provider
    from tl_mod_permits import views
    from tl_mod_permits.form_source import PermitFormSource

    hid, open_ = stage_set(world)
    ghost = new_ulid()
    source = PermitFormSource()
    hid_key = str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=hid))
    open_key = str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=open_))
    with use_provider(world.provider), open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        for name, viewer in READERS.items():
            for stage in ("sign_on", "hand_back"):
                absent = source.stage_binding(conn, ghost, stage, viewer, world.at)
                assert absent is None, (name, stage)
                assert source.stage_binding(conn, hid, stage, viewer, world.at) == absent, (
                    name,
                    stage,
                )
            rows = source.my_rows(conn, viewer, world.at, SCOPE)
            assert hid not in [r["record_id"] for r in rows], name  # no row for a hidden permit
            assert all(r["record_id"] == open_ for r in rows), name
            shown = views.permit_detail(conn, SCOPE, hid_key, now=world.at, viewer=viewer)
            gone = views.permit_detail(conn, SCOPE, "P123-PTW-9999", now=world.at, viewer=viewer)
            assert shown is None and gone is None, name
            opened = views.permit_detail(conn, SCOPE, open_key, now=world.at, viewer=viewer)
            assert opened is not None and opened.signons == [], name
        # the cleared reader reads it, its sign-on list and its stage forms
        cleared = views.permit_detail(conn, SCOPE, hid_key, now=world.at, viewer=CLEARED)
        assert cleared is not None and [s.person for s in cleared.signons] == ["user:dora"]
        assert "secret words" not in repr(cleared)
        assert source.stage_binding(conn, hid, "hand_back", CLEARED, world.at) is not None
        assert source.stage_binding(conn, hid, "sign_on", CLEARED, world.at) is not None
        assert hid in [r["record_id"] for r in source.my_rows(conn, CLEARED, world.at, SCOPE)]


def test_a_sign_on_and_a_hand_back_with_answers_answer_hidden_and_missing_alike(
    world: World,
) -> None:
    from tl_testkit.permits.permit_world import stage_pin

    hid, _open = stage_set(world)
    before = world.count()
    answers: set[str] = set()
    for who in ("uma", "rob"):  # an ordinary user and the foreman who asks for permits
        for record in (hid, new_ulid()):
            with pytest.raises(RecordNotFoundError) as caught:
                world.call(
                    who,
                    "SignOnPermit",
                    permit=record,
                    form_pin=stage_pin(world.provider, "sign_on"),
                    answers=[{"q": "note", "value": "x", "note": None}],
                )
            answers.add(str(caught.value))
            with pytest.raises(RecordNotFoundError) as caught:
                world.call(
                    who,
                    "HandBackPermit",
                    permit=record,
                    handback_note="clear",
                    form_pin=stage_pin(world.provider, "hand_back"),
                    answers=[],
                )
            answers.add(str(caught.value))
    assert answers == {MISSING}
    assert world.count() == before  # nothing was written
