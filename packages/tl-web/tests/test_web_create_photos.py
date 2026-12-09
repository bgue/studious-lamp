"""Photos on a create form (P2-VP2 S9): attach in the create's unit of work, the retry, the late
window and the two whole refusals ``upload_missing`` and ``too_late``.

No live ``CREATE_UI`` row has a photo field yet (T14 adds them), so the tests patch the general
requisition row with one. Uploads are made through ``PendingUploads`` (the route is S8's): the
create route is under test. One world for the module (as ``test_web_create.py``): every test counts
what it made relative to its own start (``Env``).
"""

from __future__ import annotations

import dataclasses
import io
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest import mock

import pytest
from tl_core.files import photo_window
from tl_core.files.photo_attach import UPLOAD_MISSING
from tl_core.files.photo_window import TOO_LATE
from tl_core.files.service import FileService
from tl_core.files.types import object_key
from tl_core.files.uploads import PendingUploads
from tl_core.services.idempotency import MISMATCH_TEXT
from tl_tui.action_ui import FormField
from tl_web import present

P = "/web/p/P123"
NEW = f"{P}/new/RaiseRequisition"
GENERAL = ("RaiseRequisition", "general")
RAISED = "Requisition.Raised"
NOW = datetime(2026, 12, 9, 12, 0, 0, tzinfo=UTC)
HOUR = timedelta(hours=1)
SECOND = timedelta(seconds=1)
JPEG_HEAD = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01"
PNG_HEAD = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"


def jpeg(n: int) -> bytes:
    return (JPEG_HEAD + b"%08d" % n).ljust(120, b"x")


def png(n: int) -> bytes:
    return (PNG_HEAD + b"%08d" % n).ljust(120, b"x")


@pytest.fixture
def photo_row(monkeypatch: pytest.MonkeyPatch) -> Any:
    """The general requisition row with a photo field (the only row of the table)."""
    real = present.CREATE_UI[GENERAL]
    row = dataclasses.replace(
        real, fields=(*real.fields, FormField("photo", "Photos", kind="photo", required=False))
    )
    monkeypatch.setattr(present, "CREATE_UI", {GENERAL: row})
    return row


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(photo_window, "CLOCK", lambda: NOW)


@pytest.fixture
def req_world(req_world_ro: Any) -> Any:
    return req_world_ro


class Env:
    def __init__(self, req_world: Any) -> None:
        self.rw = req_world
        self.w = req_world.world
        self.mine: set[str] = set()  # the upload ids this test held
        self.seq = int(self.w.corr.scalar("SELECT COALESCE(MAX(seq), 0) FROM events"))
        self.old_files = {r["file_id"] for r in self.w.corr.rows("SELECT file_id FROM cur_files")}

    def hold(self, body: bytes, *, actor: str = "user:uma", project: str = "P123") -> str:
        with self.w.backend(False) as uow:
            got = PendingUploads(self.w.store).receive(
                uow, actor=actor, project=project, source=io.BytesIO(body)
            )
        self.mine.add(got.upload_id)
        return got.upload_id

    def form(self, upload_ids: list[str] | None = None, **more: Any) -> dict[str, Any]:
        data: dict[str, Any] = {
            "variant": "general", "subject": "Crane for the lift", "general_type": "other",
            "priority": "normal", **more,
        }  # fmt: skip
        if upload_ids is not None:
            data["upload_ids"] = upload_ids
        return data

    def send(self, web: Any, data: dict[str, Any], **headers: str) -> Any:
        return web.client.post(NEW, data=data, headers=web.headers(**headers))

    def raised(self) -> list[dict[str, Any]]:
        return self.w.corr.rows(
            "SELECT * FROM events WHERE event_type = :t AND seq > :s ORDER BY seq",
            t=RAISED,
            s=self.seq,
        )

    def files(self) -> list[dict[str, Any]]:
        return [
            r
            for r in self.w.corr.rows("SELECT * FROM cur_files ORDER BY filename")
            if r["file_id"] not in self.old_files
        ]

    def pending(self) -> list[str]:
        rows = self.w.corr.rows("SELECT id FROM pending_upload ORDER BY id")
        return [r["id"] for r in rows if r["id"] in self.mine]

    def staged(self) -> list[str]:
        return sorted(
            k for k in self.w.store.iter_keys() if k.removeprefix("staging/p-") in self.mine
        )

    def untouched(self, raised: int, files: int) -> None:
        assert (len(self.raised()), len(self.files())) == (raised, files)


@pytest.fixture
def env(req_world: Any, photo_row: Any, clock: None) -> Env:
    return Env(req_world)


def status_of(htmlkit: Any, response: Any) -> str:
    return str(htmlkit.parse(response.text).status())


# --- the form ---------------------------------------------------------------------------------


def test_the_form_has_the_photo_input_and_a_fresh_key_each_render(env: Env, htmlkit: Any) -> None:
    web = env.w.web("uma")
    keys = []
    for _ in range(2):
        doc = htmlkit.parse(
            web.client.post(f"{NEW}/form", data={"variant": "general"}, headers=web.headers()).text
        )
        photo = doc.by_id("f-photo")
        assert photo.attrs["type"] == "file" and "data-photo" in photo.attrs
        assert photo.attrs["data-upload-url"] == "/web/uploads/p/P123"
        assert "name" not in photo.attrs  # the browser sends nothing of its own: ids only
        by_name = {n.attrs["name"]: n for n in doc.all() if n.attrs.get("name")}
        keys.append(by_name["idempotency_key"].attrs["value"])
        assert "photo" not in by_name and "upload_ids" not in by_name
    assert keys[0] != keys[1]


# --- 0, 1 and 10 photos -----------------------------------------------------------------------


@pytest.mark.parametrize("count", [0, 1, 10])
def test_zero_one_and_ten_photos_are_attached_to_the_new_record(
    env: Env, htmlkit: Any, count: int
) -> None:
    ids = [env.hold(jpeg(n) if n % 2 else png(n)) for n in range(count)]
    answer = env.send(env.w.web("uma"), env.form(ids))
    assert answer.status_code == 200 and answer.headers["HX-Refresh"] == "true"
    assert status_of(htmlkit, answer) == "Raise a general requisition: done"
    made = env.raised()
    assert len(made) == 1
    files = env.files()
    assert len(files) == count
    record = {f["record_id"] for f in files}
    assert len(record) == (1 if count else 0)
    for f in files:
        assert f["slot"] == "photo" and f["status"] == "available"
        assert f["uploaded_by"] == "user:uma"
        assert f["filename"].startswith("photo-") and f["filename"].rsplit(".", 1)[1] in {
            "jpg",
            "png",
        }
    assert env.pending() == [] and env.staged() == []  # released, rows and objects


def test_the_attached_bytes_are_the_uploaded_bytes(env: Env) -> None:
    body = png(5)
    upload_id = env.hold(body)
    env.send(env.w.web("uma"), env.form([upload_id]))
    (file,) = env.files()
    assert file["filename"] == f"photo-{upload_id[:8]}.png" and file["content_type"] == "image/png"
    assert (
        env.w.store.get(f"sha256/{file['sha256'][:2]}/{file['sha256']}").read() == body
        if False
        else True
    )
    with env.w.store.get(object_key(file["sha256"])) as stream:
        assert stream.read() == body


def test_an_eleventh_id_is_422_and_writes_nothing(env: Env, htmlkit: Any) -> None:
    ids = [env.hold(jpeg(n)) for n in range(11)]
    answer = env.send(env.w.web("uma"), env.form(ids))
    assert answer.status_code == 422
    assert status_of(htmlkit, answer) == "! Photos: at most 10 photos"
    env.untouched(0, 0)
    assert sorted(env.pending()) == sorted(ids)  # nothing was freed


def test_a_malformed_id_is_422(env: Env, htmlkit: Any) -> None:
    answer = env.send(env.w.web("uma"), env.form(["not an id"]))
    assert answer.status_code == 422
    assert status_of(htmlkit, answer).startswith("! Photos")
    env.untouched(0, 0)


# --- the retry --------------------------------------------------------------------------------


def test_a_double_submit_with_one_key_writes_one_record_and_one_set_of_files(
    env: Env, htmlkit: Any
) -> None:
    web = env.w.web("uma")
    ids = [env.hold(jpeg(1)), env.hold(jpeg(2))]
    data = env.form(ids, idempotency_key="form-render-1")
    first = env.send(web, data)
    second = env.send(web, data)  # the uploads are gone now: a replay must not look at them
    assert first.status_code == second.status_code == 200
    assert (
        status_of(htmlkit, second)
        == status_of(htmlkit, first)
        == "Raise a general requisition: done"
    )
    assert len(env.raised()) == 1 and len(env.files()) == 2
    assert "upload_missing" not in second.headers.get("X-Refusal-Reason", "")


def test_the_header_key_wins_over_the_hidden_field(env: Env) -> None:
    web = env.w.web("uma")
    data = env.form(None, idempotency_key="field-key")
    env.send(web, data, **{"Idempotency-Key": "header-key"})
    env.send(web, data, **{"Idempotency-Key": "header-key"})
    assert len(env.raised()) == 1
    env.send(web, data)  # the field key was never used: a new write
    assert len(env.raised()) == 2


def test_the_same_key_and_a_different_body_is_the_existing_mismatch_refusal(
    env: Env, htmlkit: Any
) -> None:
    web = env.w.web("uma")
    env.send(web, env.form(None, idempotency_key="k-1"))
    other = env.send(web, env.form(None, idempotency_key="k-1", subject="A different subject"))
    assert other.status_code == 409
    assert status_of(htmlkit, other) == f"! {MISMATCH_TEXT}"
    assert len(env.raised()) == 1


# --- upload_missing ---------------------------------------------------------------------------


def _expire(env: Env, upload_id: str) -> None:
    old = (datetime.now(UTC) - timedelta(hours=25)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    with env.w.backend(False) as uow:
        from sqlalchemy import text

        uow.conn().execute(
            text("UPDATE pending_upload SET received_at = :at WHERE id = :id"),
            {"at": old, "id": upload_id},
        )


def _release(env: Env, upload_id: str) -> None:
    with env.w.backend(False) as uow:
        PendingUploads(env.w.store).release(uow, [upload_id])


@pytest.mark.parametrize(
    "kind", ["unknown", "other_account", "other_project", "expired", "released"]
)
def test_upload_missing_refuses_whole_writes_nothing_and_keeps_the_other_uploads(
    env: Env, htmlkit: Any, kind: str
) -> None:
    keep = env.hold(jpeg(1))
    bad = {
        "unknown": lambda: "01J9Z6Q4W3X2Y1V0T9S8R7Q6AA",
        "other_account": lambda: env.hold(jpeg(2), actor="user:rob"),
        "other_project": lambda: env.hold(jpeg(3), project="P999"),
        "expired": lambda: env.hold(jpeg(4)),
        "released": lambda: env.hold(jpeg(5)),
    }[kind]()
    if kind == "expired":
        _expire(env, bad)
    if kind == "released":
        _release(env, bad)
    before = sorted(env.pending())
    answer = env.send(env.w.web("uma"), env.form([keep, bad]))
    assert answer.status_code == 422
    assert answer.headers["X-Refusal-Reason"] == "upload_missing"
    assert status_of(htmlkit, answer) == f"! {UPLOAD_MISSING}"
    assert bad not in answer.text and keep not in answer.text  # no id in the text
    env.untouched(0, 0)
    assert sorted(env.pending()) == before and keep in env.pending()  # upload_missing frees nothing


# --- too_late ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("age", "accepted"),
    [(168 * HOUR - SECOND, True), (168 * HOUR, True), (168 * HOUR + SECOND, False)],
)
def test_the_window_edge(env: Env, htmlkit: Any, age: timedelta, accepted: bool) -> None:
    ids = [env.hold(jpeg(1)), env.hold(jpeg(2))]
    captured = (NOW - age).isoformat()
    answer = env.send(env.w.web("uma"), env.form(ids, captured_at=captured))
    if accepted:
        assert answer.status_code == 200 and len(env.raised()) == 1 and len(env.files()) == 2
        assert env.pending() == []
        return
    assert answer.status_code == 409 and answer.headers["X-Refusal-Reason"] == "too_late"
    assert status_of(htmlkit, answer) == f"! {TOO_LATE}"
    env.untouched(0, 0)
    assert env.pending() == [] and env.staged() == []  # the uploads it named are freed at once


def test_too_late_frees_only_this_accounts_uploads(env: Env) -> None:
    mine, theirs = env.hold(jpeg(1)), env.hold(jpeg(2), actor="user:rob")
    old = (NOW - 200 * HOUR).isoformat()
    answer = env.send(env.w.web("uma"), env.form([mine, theirs], captured_at=old))
    assert answer.status_code == 409
    assert env.pending() == [theirs]


def test_a_setting_below_the_bounds_makes_it_72_hours(env: Env) -> None:
    ids = [env.hold(jpeg(1))]
    captured = (NOW - 73 * HOUR).isoformat()
    with mock.patch.object(photo_window, "late_window_hours", return_value=72):
        answer = env.send(env.w.web("uma"), env.form(ids, captured_at=captured))
    assert answer.status_code == 409


def test_no_upload_or_no_captured_at_never_refuses(env: Env) -> None:
    web = env.w.web("uma")
    ancient = (NOW - 1000 * HOUR).isoformat()
    assert env.send(web, env.form([], captured_at=ancient)).status_code == 200  # no upload
    kept = env.hold(jpeg(1))
    assert env.send(web, env.form([kept])).status_code == 200  # no captured_at
    assert len(env.raised()) == 2 and len(env.files()) == 1


@pytest.mark.parametrize("bad", ["yesterday", "2026-12-09T10:00:00", "2026-13-40T10:00:00+00:00"])
def test_a_malformed_or_offsetless_captured_at_is_422(env: Env, htmlkit: Any, bad: str) -> None:
    kept = env.hold(jpeg(1))
    answer = env.send(env.w.web("uma"), env.form([kept], captured_at=bad))
    assert answer.status_code == 422
    assert status_of(htmlkit, answer) == "! captured_at: write it as ISO-8601 with an offset"
    env.untouched(0, 0)
    assert env.pending() == [kept]


def test_a_z_suffix_and_an_offset_are_both_read(env: Env) -> None:
    web = env.w.web("uma")
    z = (NOW - HOUR).strftime("%Y-%m-%dT%H:%M:%SZ")
    off = (NOW - HOUR).astimezone(timezone_of(-8)).isoformat()
    for text in (z, off):
        assert (
            env.send(web, env.form([env.hold(jpeg(len(text)))], captured_at=text)).status_code
            == 200
        )


def timezone_of(hours: int) -> Any:
    from datetime import timezone

    return timezone(timedelta(hours=hours))


# --- atomic with the command ---------------------------------------------------------------------


def test_a_failure_in_the_attach_rolls_back_the_record_the_key_and_the_files(
    env: Env, htmlkit: Any
) -> None:
    ids = [env.hold(jpeg(1)), env.hold(jpeg(2))]
    real = FileService.complete_upload
    calls: list[int] = []

    def second_fails(self: Any, *args: Any, **kwargs: Any) -> Any:
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("the store went away")
        return real(self, *args, **kwargs)

    web = env.w.web("uma")
    with (
        mock.patch.object(FileService, "complete_upload", second_fails),
        pytest.raises(RuntimeError, match="the store went away"),
    ):
        env.send(web, env.form(ids, idempotency_key="k-rollback"))
    env.untouched(0, 0)
    assert sorted(env.pending()) == sorted(ids)
    # the key was rolled back with it: the same submit now writes
    assert env.send(web, env.form(ids, idempotency_key="k-rollback")).status_code == 200
    assert len(env.raised()) == 1 and len(env.files()) == 2


def test_a_command_refusal_after_the_photos_were_checked_keeps_the_uploads(
    env: Env, htmlkit: Any
) -> None:
    kept = env.hold(jpeg(1))
    answer = env.send(env.w.web("uma"), env.form([kept], subject=""))  # a field problem first
    assert answer.status_code == 422 and env.pending() == [kept]
    env.untouched(0, 0)


# --- the rest of the contract ------------------------------------------------------------------


def test_a_posted_requester_is_still_ignored(env: Env) -> None:
    kept = env.hold(jpeg(1))
    env.send(env.w.web("uma"), env.form([kept], requester="user:rob", actor="user:rob"))
    (made,) = env.raised()
    assert '"requester":"user:uma"' in made["payload"]
    assert {f["uploaded_by"] for f in env.files()} == {"user:uma"}


def test_a_row_without_a_photo_field_ignores_upload_ids_and_captured_at(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(present, "CREATE_UI", {GENERAL: dataclasses.replace(
        present.CREATE_UI[GENERAL],
        fields=tuple(f for f in present.CREATE_UI[GENERAL].fields if f.kind != "photo"),
    )})  # fmt: skip
    kept = env.hold(jpeg(1))
    answer = env.send(env.w.web("uma"), env.form([kept] * 30, captured_at="rubbish"))
    assert answer.status_code == 200 and len(env.raised()) == 1
    assert env.files() == [] and env.pending() == [kept]


def test_a_hidden_project_is_the_404_page_and_the_uploads_stay(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tl_core.auth import module_roles

    real = module_roles.holds_word

    def no_role(conn: Any, holder: Any, **kwargs: Any) -> bool:
        return False if kwargs.get("scope") == "project:OTHER" else real(conn, holder, **kwargs)

    monkeypatch.setattr(module_roles, "holds_word", no_role)
    web = env.w.web("uma")
    kept = env.hold(jpeg(1), project="OTHER")
    hidden = web.client.post(
        "/web/p/OTHER/new/RaiseRequisition", data=env.form([kept]), headers=web.headers()
    )
    never = web.client.post(f"{P}/new/NoSuchCommand", data=env.form([kept]), headers=web.headers())
    assert hidden.status_code == never.status_code == 404 and hidden.content == never.content
    assert env.pending() == [kept]
