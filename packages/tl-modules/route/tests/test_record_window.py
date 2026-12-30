"""The late window of ``RecordStep`` with the recorder's own fresh photo (P2-RT2A S9; ADR-0070 d8).

A step done up to 168 hours ago is recorded when the fact cites a file of this traveler whose bytes
the actor still holds as an unclaimed upload; otherwise the window is 72 hours. Every case that
does not earn the longer window answers with the one ``MSG_TOO_LATE``.
"""

from __future__ import annotations

import hashlib
import io
from datetime import datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import DbTarget, open_uow
from tl_adapters.objectstore.fs import FsObjectStore
from tl_core.files.service import CompleteUpload, FileService, RegisterUpload
from tl_core.files.uploads import PendingUploads
from tl_core.services.settings import ChangeSetting, handle_change_setting
from tl_mod_assign.testing import RtWorld, now
from tl_mod_assign.walk_world import WalkWorld
from tl_mod_route import errors as e
from tl_mod_route.handlers import step as step_module
from tl_testkit.quality.punch_world import SCOPE

PROJECT = "P123"
HOUR = timedelta(hours=1)
SECOND = timedelta(seconds=1)
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01"
NEVER_MADE = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"


def jpeg(n: int) -> bytes:
    return (JPEG + b"%08d" % n).ljust(120, b"x")


class Photos:
    """Held uploads and attached files over one filesystem object store."""

    def __init__(self, db: DbTarget, root: Path) -> None:
        self.db = db
        store = FsObjectStore(root, secret=b"k")
        self.held = PendingUploads(store)
        self.files = FileService(store, secret=b"s", scan_inline=True)

    def hold(self, body: bytes, actor: str = "rob") -> None:
        """``actor``'s unclaimed upload of ``body``."""
        with open_uow(self.db) as uow:
            self.held.receive(uow, actor=f"user:{actor}", project=PROJECT, source=io.BytesIO(body))

    def attach(self, record_id: str, body: bytes, actor: str = "uma") -> str:
        """A file of ``record_id`` with these bytes: its id."""
        who = f"user:{actor}"
        with open_uow(self.db) as uow:
            ticket = self.files.register_upload(
                uow,
                RegisterUpload(
                    actor=who, source="test", scope=SCOPE, record_id=record_id, slot=None,
                    filename="photo.jpg",
                    content_type="image/jpeg", size=len(body),
                    sha256=hashlib.sha256(body).hexdigest(),
                ),
                by_module=True,
            )  # fmt: skip
            made = self.files.complete_upload(
                uow,
                CompleteUpload(actor=who, source="test", scope=SCOPE, upload_id=ticket.upload_id),
                io.BytesIO(body),
                by_module=True,
            )
        return made.file_id

    def mine(self, traveler: str, n: int, actor: str = "rob") -> str:
        """A file of the traveler whose bytes ``actor`` still holds, as the web's hook leaves it."""
        self.hold(jpeg(n), actor)
        return self.attach(traveler, jpeg(n), actor)


@pytest.fixture
def photos(db: DbTarget, tmp_path: Path) -> Photos:
    return Photos(db, tmp_path / "objects")


def record(
    world: RtWorld,
    traveler: str,
    age: timedelta,
    files: list[str] | None = None,
    *,
    step: str = "formwork",
    at: datetime | None = None,
) -> Any:
    more: dict[str, Any] = {} if files is None else {"evidence": {"file_ids": files}}
    return world.step("rob", traveler, step, done_at=(at or now()) - age, **more)


def too_late(world: RtWorld, traveler: str, age: timedelta, files: list[str] | None = None) -> str:
    """The refusal's text; nothing is written."""
    events = world.count("events")
    with pytest.raises(e.RouteRuleError) as refused:
        record(world, traveler, age, files)
    assert world.count("events") == events
    return str(refused.value)


def setting(db: DbTarget, key: str, value: int) -> None:
    change = partial(handle_change_setting, check_writer=False)
    with open_uow(db) as uow:
        change(
            uow,
            ChangeSetting(
                actor="user:ada", source="test", scope="company", key=key, layer="company",
                value=value, reason="test", accept_risk=True,
            ),
        )  # fmt: skip


def test_with_an_own_upload_100_hours_is_recorded_and_200_is_too_late(
    world: RtWorld, photos: Photos
) -> None:
    traveler = world.traveler()
    cited = [photos.mine(traveler, 1)]
    assert too_late(world, traveler, 200 * HOUR, cited) == e.MSG_TOO_LATE
    record(world, traveler, 100 * HOUR, cited)
    assert world.step_rows(traveler)[("formwork", 1)]["state"] == "done"


@pytest.mark.parametrize("files", [None, []])
def test_without_a_photo_the_window_stays_72(
    world: RtWorld, photos: Photos, files: list[str] | None
) -> None:
    traveler = world.traveler()
    photos.hold(jpeg(2))  # held, but not cited
    assert too_late(world, traveler, 100 * HOUR, files) == e.MSG_TOO_LATE


def test_another_accounts_upload_does_not_widen(world: RtWorld, photos: Photos) -> None:
    traveler = world.traveler()
    cited = [photos.mine(traveler, 3, actor="uma")]
    assert too_late(world, traveler, 100 * HOUR, cited) == e.MSG_TOO_LATE


def test_a_claimed_file_with_no_upload_row_does_not_widen(world: RtWorld, photos: Photos) -> None:
    traveler = world.traveler()
    cited = [photos.attach(traveler, jpeg(4), actor="rob")]
    assert too_late(world, traveler, 100 * HOUR, cited) == e.MSG_TOO_LATE


def test_a_file_of_another_record_does_not_widen(world: RtWorld, photos: Photos) -> None:
    traveler, other = world.traveler(), world.traveler()
    photos.hold(jpeg(5))
    cited = [photos.attach(other, jpeg(5), actor="rob")]
    assert too_late(world, traveler, 100 * HOUR, cited) == e.MSG_TOO_LATE


def test_one_qualifying_file_among_others_is_enough_and_unknown_ids_are_refused_as_before(
    world: RtWorld, photos: Photos
) -> None:
    traveler = world.traveler()
    old = photos.attach(traveler, jpeg(6))
    mine = photos.mine(traveler, 7)
    assert too_late(world, traveler, 100 * HOUR, [NEVER_MADE, mine]) == e.MSG_EVIDENCE
    record(world, traveler, 100 * HOUR, [old, mine])


def test_the_setting_is_read_through_late_window_hours(
    world: RtWorld, photos: Photos, db: DbTarget
) -> None:
    traveler = world.traveler()
    cited = [photos.mine(traveler, 8)]
    setting(db, "forms.late_accept_hours_with_photo", 100)
    assert too_late(world, traveler, 101 * HOUR, cited) == e.MSG_TOO_LATE
    setting(db, "idempotency.retention_days", 4)  # 96 hours: 100 is past retention, so 72
    assert too_late(world, traveler, 73 * HOUR, cited) == e.MSG_TOO_LATE
    record(world, traveler, 71 * HOUR, cited)


@pytest.mark.parametrize(("hours", "with_photo"), [(168, True), (72, False)])
def test_the_edge_is_accepted_and_one_second_older_is_refused(
    world: RtWorld,
    photos: Photos,
    monkeypatch: pytest.MonkeyPatch,
    hours: int,
    with_photo: bool,
) -> None:
    traveler = world.traveler()
    cited = [photos.mine(traveler, 9)] if with_photo else None
    frozen = now()
    monkeypatch.setattr(step_module, "utcnow", lambda: frozen)
    with pytest.raises(e.RouteRuleError, match=e.MSG_TOO_LATE):
        record(world, traveler, hours * HOUR + SECOND, cited, at=frozen)
    record(world, traveler, hours * HOUR, cited, at=frozen)


def test_no_photo_another_upload_and_a_hidden_file_give_one_answer(
    db: DbTarget, photos: Photos, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sec-6: the refusal of the longer window tells nothing about other people's uploads or about
    files the actor cannot read: same class (so the same status) and same text in every case."""
    world = WalkWorld(db)
    world.people()
    world.editions()
    world.build()
    traveler = world.open_traveler
    theirs = photos.mine(traveler, 10, actor="uma")
    photos.hold(jpeg(11))  # rob holds the very bytes of the hidden record's file
    hidden = photos.attach(world.secret_traveler, jpeg(11), actor="uma")
    world.classify(monkeypatch)  # after the attach: from here rob cannot read that record
    cases: list[list[str] | None] = [None, [theirs], [hidden], [NEVER_MADE]]
    events = world.count("events")
    answers = set()
    for files in cases:
        with pytest.raises(Exception) as refused:  # noqa: PT011 - the class is the thing compared
            record(world, traveler, 100 * HOUR, files)
        answers.add((type(refused.value), str(refused.value)))
    assert answers == {(e.RouteRuleError, e.MSG_TOO_LATE)}
    assert world.count("events") == events
