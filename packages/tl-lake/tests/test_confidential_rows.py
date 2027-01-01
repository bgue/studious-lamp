"""The lake holds nothing of a record that is not `internal` (ADR-0016, brief 18.10).

The lake is read by every user and by agents, so an item of any other class (restricted,
privileged, an unknown class), its clock and thread, and the numbering events that name it are
redacted like account events: the row stays so ``seq`` has no gap, and says nothing.
"""

from __future__ import annotations

from datetime import date

import pytest
from builder import SCOPE, LedgerBuilder
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.ledger import NewEvent
from tl_core.services.commands import Command
from tl_core.services.feed import EditPost, handle_edit_post
from tl_core.util import new_ulid
from tl_lake import LakeConfig, read_snapshot, sync_lake
from tl_lake.duck import open_lake
from tl_mod_correspondence.handlers.confidentiality import (
    SetCorrespondenceConfidentiality,
    handle_set_confidentiality,
)
from tl_mod_correspondence.handlers.create import create_item
from tl_mod_correspondence.testing import CorrWorld, frozen_today


class _Cmd(Command):
    """A command carrier for seeding."""


def all_text(lake: LakeConfig) -> str:
    with open_lake(lake, write=False) as con:
        tables = [
            r[0]
            for r in con.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = 'main'"
            ).fetchall()
        ]
        parts: list[str] = []
        for name in tables:
            for row in con.execute(f'SELECT * FROM "{name}"').fetchall():  # noqa: S608
                parts.append(" ".join(str(v) for v in row))
    return "\n".join(parts)


def test_the_lake_has_no_row_of_a_hidden_item(ledger: LedgerBuilder, lake: LakeConfig) -> None:
    cmd = _Cmd(actor="user:seed", source="test", scope=SCOPE)
    made: dict[str, tuple[str, str]] = {}
    corr = CorrWorld(ledger.db)
    with frozen_today("2026-10-19"), cf.system_view():
        for kind in ("internal", "restricted", "privileged", "bogus"):
            with open_uow(ledger.db) as uow:
                result = create_item(
                    uow,
                    cmd,
                    subject=f"{kind.upper()}LAKESUBJECT",
                    direction="in",
                    medium="letter",
                    received_via="manual",
                    confidentiality=kind,
                    received_on="2026-10-19",
                    received=True,
                )
            made[kind] = (result.stream_id, result.key or "")
            corr.start_clock(result.stream_id, label=f"{kind.upper()}LAKECLOCK")
    engine = ledger.engine()
    try:
        with read_snapshot(engine) as conn:
            sync_lake(lake, conn)
    finally:
        engine.dispose()
    everything = all_text(lake)
    assert "INTERNALLAKESUBJECT" in everything and made["internal"][1] in everything
    for kind in ("restricted", "privileged", "bogus"):
        item_id, number = made[kind]
        assert item_id not in everything, kind
        assert number not in everything, kind
        assert f"{kind.upper()}LAKESUBJECT" not in everything, kind
        assert f"{kind.upper()}LAKECLOCK" not in everything, kind
    with open_lake(lake, write=False) as con:  # the rows stay, so seq has no gap
        seqs = [r[0] for r in con.execute("SELECT seq FROM events ORDER BY seq").fetchall()]
    assert seqs == list(range(1, len(seqs) + 1))


def _item(ledger: LedgerBuilder, klass: str) -> tuple[str, str]:
    cmd = _Cmd(actor="user:seed", source="test", scope=SCOPE)
    with cf.system_view(), open_uow(ledger.db) as uow:
        made = create_item(
            uow,
            cmd,
            subject="subject",
            direction="in",
            medium="letter",
            received_via="manual",
            confidentiality=klass,
            received_on=date.today().isoformat(),
            received=True,
        )
    return made.stream_id, made.key or ""


def _reclassify(ledger: LedgerBuilder, record_id: str, klass: str) -> None:
    cmd = SetCorrespondenceConfidentiality(
        actor="user:ctl",
        source="test",
        scope=SCOPE,
        stream_id=record_id,
        to_class=klass,  # type: ignore[arg-type]
        reason="test",
    )
    controller = cf.Viewer(actor="user:ctl", level=1, account="user:ctl")
    with cf.use_viewer(controller), open_uow(ledger.db) as uow:
        handle_set_confidentiality(uow, cmd)


def _post(ledger: LedgerBuilder, record_ids: list[str]) -> str:
    post_id = new_ulid()
    tags = [
        {"text": "x", "kind": "record", "start": 3 * n, "end": 3 * n + 2, "record_id": rid}
        for n, rid in enumerate(record_ids)
    ]
    payload = {
        "post_id": post_id,
        "body": "#x",
        "author": "user:seed",
        "importance": "normal",
        "tags": tags,
        "record_ids": record_ids,
    }
    with open_uow(ledger.db) as uow:
        uow.append(
            stream_id=post_id,
            stream_type="core.ActivityPost",
            scope=SCOPE,
            expected_version=0,
            events=[NewEvent(event_type="Feed.Posted", payload=payload)],
            actor="user:seed",
            source="test",
            correlation_id=new_ulid(),
        )
    ledger.scopes[post_id] = SCOPE
    return post_id


def _link(ledger: LedgerBuilder, post_id: str, record_id: str) -> str:
    with cf.system_view():  # the command refuses a hidden post to everyone else
        return ledger.link(post_id, record_id, "references")


def _sync(ledger: LedgerBuilder, lake: LakeConfig) -> None:
    engine = ledger.engine()
    try:
        with read_snapshot(engine) as conn:
            sync_lake(lake, conn)
    finally:
        engine.dispose()


def _lake_links(lake: LakeConfig) -> tuple[set[str], set[str]]:
    """The link ids in silver, and the link streams with a readable event in bronze."""
    with open_lake(lake, write=False) as con:
        silver = {r[0] for r in con.execute("SELECT link_id FROM links").fetchall()}
        bronze = con.execute("SELECT stream_id FROM events WHERE stream_type = 'core.Link'")
        return silver, {r[0] for r in bronze.fetchall()}


def test_the_lake_has_no_link_of_a_hidden_post(ledger: LedgerBuilder, lake: LakeConfig) -> None:
    """A post that tags a hidden record is not there for the lake's readers, nor are its links."""
    open_id = ledger.record("P123-REC-0001")
    secret, _ = _item(ledger, "restricted")
    hidden_post = _post(ledger, [open_id, secret])
    _link(ledger, hidden_post, open_id)
    plain = _link(ledger, _post(ledger, [open_id]), open_id)
    _sync(ledger, lake)
    assert _lake_links(lake) == ({plain}, {plain})


@pytest.mark.parametrize("lower", ["declassify", "edit the tag away"])
def test_a_copied_link_leaves_with_its_post_and_comes_back(
    ledger: LedgerBuilder, lake: LakeConfig, lower: str
) -> None:
    open_id = ledger.record("P123-REC-0001")
    other, _ = _item(ledger, "internal")
    post_id = _post(ledger, [open_id, other])
    link_id = _link(ledger, post_id, open_id)
    _sync(ledger, lake)
    assert _lake_links(lake) == ({link_id}, {link_id})
    _reclassify(ledger, other, "restricted")
    _sync(ledger, lake)
    assert _lake_links(lake)[0] == set()
    if lower == "declassify":
        _reclassify(ledger, other, "internal")
    else:  # the record stays hidden; the post no longer tags it
        with cf.system_view(), open_uow(ledger.db) as uow:
            handle_edit_post(
                uow,
                EditPost(
                    actor="user:seed",
                    source="test",
                    scope=SCOPE,
                    post_id=post_id,
                    body="nothing tagged now",
                ),
            )
    _sync(ledger, lake)
    assert _lake_links(lake) == ({link_id}, {link_id})


def test_a_post_that_changes_without_an_event_is_followed(
    ledger: LedgerBuilder, lake: LakeConfig
) -> None:
    """As a rebuilt projection: the head does not move, and the sync still acts."""
    open_id = ledger.record("P123-REC-0001")
    secret, _ = _item(ledger, "restricted")
    post_id = _post(ledger, [open_id])
    link_id = _link(ledger, post_id, open_id)
    _sync(ledger, lake)

    def retag(old: str, new: str) -> None:
        with open_uow(ledger.db) as uow:
            uow.conn().execute(
                text("UPDATE cur_feed_tags SET record_id = :n WHERE item_id = :i"),
                {"n": new, "i": post_id},
            )

    retag(open_id, secret)
    _sync(ledger, lake)
    assert _lake_links(lake)[0] == set()
    retag(secret, open_id)
    _sync(ledger, lake)
    assert _lake_links(lake)[0] == {link_id}
