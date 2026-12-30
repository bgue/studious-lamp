"""The late window of a create with photos (P2-VP2 S9): per command, setting bounds, the edge."""

from __future__ import annotations

import hashlib
import io
from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_adapters.objectstore.fs import FsObjectStore
from tl_core.files import photo_window
from tl_core.files.photo_window import TooLate, check_window, late_window_hours
from tl_core.files.uploads import HELD_FOR, PendingUploads, Reencoded, holds_unclaimed
from tl_core.services.settings import ChangeSetting
from tl_core.services.settings import handle_change_setting as _handle_change_setting
from tl_core.settings import resolver

handle_change_setting = partial(_handle_change_setting, check_writer=False)

NOW = datetime(2026, 12, 9, 12, 0, 0, tzinfo=UTC)
WINDOWED = ("RaisePunchItem", "RaiseTechnical", "RaiseRequisition", "RecordStep")
HOUR = timedelta(hours=1)
SECOND = timedelta(seconds=1)


@pytest.fixture
def db(new_db: Callable[[], DbTarget]) -> DbTarget:
    target = new_db()
    create_schema(target)
    return target


@pytest.fixture(autouse=True)
def _clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(photo_window, "CLOCK", lambda: NOW)


def setting(db: DbTarget, key: str, value: int) -> None:
    with open_uow(db) as uow:
        handle_change_setting(
            uow,
            ChangeSetting(
                actor="user:ada", source="test", scope="company", key=key, layer="company",
                value=value, reason="test", accept_risk=True,
            ),
        )  # fmt: skip


def hours(db: DbTarget, command: str) -> int:
    with open_uow(db, readonly=True) as uow:
        return late_window_hours(uow.conn(), command)


def check(db: DbTarget, command: str, age: timedelta, *, uploads: int = 1, tz: Any = UTC) -> None:
    with open_uow(db, readonly=True) as uow:
        check_window(uow.conn(), command, captured_at=(NOW - age).astimezone(tz), uploads=uploads)


# --- the window per command ---------------------------------------------------------------------


@pytest.mark.parametrize("command", WINDOWED)
def test_the_windowed_commands_use_the_setting(db: DbTarget, command: str) -> None:
    assert hours(db, command) == 168  # the default
    setting(db, "forms.late_accept_hours_with_photo", 100)
    assert hours(db, command) == 100


@pytest.mark.parametrize("command", ["RaiseInspection", "CreateRecord", "PostToFeed", "Anything"])
def test_every_other_command_keeps_72(db: DbTarget, command: str) -> None:
    setting(db, "forms.late_accept_hours_with_photo", 200)
    assert hours(db, command) == 72


# --- the bounds of the setting ------------------------------------------------------------------


def test_the_widest_setting_below_the_default_retention_is_used(db: DbTarget) -> None:
    setting(db, "forms.late_accept_hours_with_photo", 335)  # 14 days x 24 = 336
    assert hours(db, "RaiseRequisition") == 335


def test_a_setting_at_or_over_retention_times_24_falls_back_to_72(db: DbTarget) -> None:
    setting(db, "idempotency.retention_days", 4)  # 96 hours
    setting(db, "forms.late_accept_hours_with_photo", 95)
    assert hours(db, "RaiseRequisition") == 95
    setting(db, "forms.late_accept_hours_with_photo", 96)  # equal: not below
    assert hours(db, "RaiseRequisition") == 72
    setting(db, "forms.late_accept_hours_with_photo", 200)
    assert hours(db, "RaiseRequisition") == 72


def test_a_setting_of_72_is_72(db: DbTarget) -> None:
    setting(db, "forms.late_accept_hours_with_photo", 72)
    assert hours(db, "RaiseRequisition") == 72


@pytest.mark.parametrize("value", [0, 71, -5])
def test_a_setting_below_72_falls_back_to_72(
    db: DbTarget, monkeypatch: pytest.MonkeyPatch, value: int
) -> None:
    """The row's own bounds refuse these on save; the reader checks again (a value that got in)."""
    real = resolver.value_of
    monkeypatch.setattr(
        photo_window,
        "value_of",
        lambda conn, key: value if key == photo_window.SETTING_WINDOW else real(conn, key),
    )
    assert hours(db, "RaiseRequisition") == 72


# --- the age: exactly the window passes, one second over does not -------------------------------


@pytest.mark.parametrize("command", WINDOWED)
def test_age_edge_at_the_window(db: DbTarget, command: str) -> None:
    w = hours(db, command) * HOUR
    check(db, command, w - SECOND)  # accepted
    check(db, command, w)  # exactly the window: accepted
    with pytest.raises(
        TooLate, match=r"^This was raised too long ago to be accepted\. Raise it again\.$"
    ):
        check(db, command, w + SECOND)


def test_the_edge_follows_the_command_not_the_setting_alone(db: DbTarget) -> None:
    other = "RaiseInspection"
    check(db, other, 72 * HOUR)
    with pytest.raises(TooLate):
        check(db, other, 72 * HOUR + SECOND)
    check(db, "RaiseRequisition", 72 * HOUR + SECOND)  # the windowed command still has 168


def test_the_offset_of_captured_at_does_not_change_the_age(db: DbTarget) -> None:
    plus = timezone(timedelta(hours=-8))
    check(db, "RaiseRequisition", 168 * HOUR, tz=plus)
    with pytest.raises(TooLate):
        check(db, "RaiseRequisition", 168 * HOUR + SECOND, tz=plus)


def test_a_future_captured_at_is_an_age_of_zero(db: DbTarget) -> None:
    check(db, "RaiseRequisition", -3 * HOUR)


# --- nothing to refuse -------------------------------------------------------------------------


def test_no_captured_at_never_refuses(db: DbTarget) -> None:
    with open_uow(db, readonly=True) as uow:
        check_window(uow.conn(), "RaiseRequisition", captured_at=None, uploads=3)


def test_no_upload_never_refuses(db: DbTarget) -> None:
    check(db, "RaiseRequisition", 1000 * HOUR, uploads=0)


# --- an unclaimed upload of one's own (P2-RT2A S9) ----------------------------------------------

BODY = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x0100000001".ljust(80, b"x")
SHA = hashlib.sha256(BODY).hexdigest()


def holds(db: DbTarget, *, actor: str = "user:rob", project: str = "P123", sha: str = SHA,
          at: datetime = NOW) -> bool:  # fmt: skip
    with open_uow(db, readonly=True) as uow:
        return holds_unclaimed(uow.conn(), actor=actor, project=project, sha256=sha, now=at)


def hold(db: DbTarget, root: Path, *, kind: str = "photo") -> str:
    held = PendingUploads(FsObjectStore(root, secret=b"k"), clock=lambda: NOW)
    source = Reencoded(BODY) if kind == "snapshot" else io.BytesIO(BODY)
    with open_uow(db) as uow:
        return held.receive(
            uow, actor="user:rob", project="P123", source=source, kind=kind
        ).upload_id


def test_only_the_actors_upload_of_these_bytes_in_this_project(
    db: DbTarget, tmp_path: Path
) -> None:
    assert not holds(db)
    hold(db, tmp_path)
    assert holds(db)
    assert not holds(db, actor="user:uma")
    assert not holds(db, project="P999")
    assert not holds(db, sha="0" * 64)


def test_the_upload_counts_while_it_is_held(db: DbTarget, tmp_path: Path) -> None:
    upload_id = hold(db, tmp_path)
    assert holds(db, at=NOW + HELD_FOR - SECOND)
    assert not holds(db, at=NOW + HELD_FOR)  # as ``find``: gone at exactly 24 hours
    with open_uow(db) as uow:
        PendingUploads(FsObjectStore(tmp_path, secret=b"k")).release(uow, [upload_id])
    assert not holds(db)


def test_a_snapshot_is_not_a_photo(db: DbTarget, tmp_path: Path) -> None:
    hold(db, tmp_path, kind="snapshot")
    assert not holds(db)
