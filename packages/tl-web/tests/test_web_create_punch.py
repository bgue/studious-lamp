"""The punch item create form on the web (P2-VP2 T14): ``RaisePunchItem``, the real row.

The row is ``("RaisePunchItem", "")`` with its photo field; nothing here patches the table. The
photo flow (``Env``, ``hold``, ``jpeg``) is a copy of the one in ``test_web_create_photos.py`` so
this file imports no other test module. The window is ``photo_window.CLOCK`` (168 hours for this
command, ADR-0033 decision 7a).
"""

from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from tl_core.auth import module_roles
from tl_core.files import photo_window
from tl_core.files.photo_window import TOO_LATE
from tl_core.files.uploads import PendingUploads
from tl_tui.create_ui import CREATE_UI

P = "/web/p/P123"
NEW = f"{P}/new/RaisePunchItem"
RAISED = "PunchItem.Raised"
NOW = datetime(2026, 12, 9, 12, 0, 0, tzinfo=UTC)
HOUR = timedelta(hours=1)
SECOND = timedelta(seconds=1)
JPEG_HEAD = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01"
FIELDS = ["f-subject", "f-description", "f-area", "f-system", "f-due_on", "f-category", "f-photo"]


def jpeg(n: int) -> bytes:
    return (JPEG_HEAD + b"%08d" % n).ljust(120, b"x")


@pytest.fixture
def req_world(req_world_ro: Any) -> Any:
    """One world for the module: every test counts events relative to its own start."""
    return req_world_ro


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(photo_window, "CLOCK", lambda: NOW)


@pytest.fixture
def vic_has_no_word(monkeypatch: pytest.MonkeyPatch) -> None:
    """``vic`` holds no ``quality.view`` (every account role derives ``user``); only he lacks it."""
    real = module_roles.holds_word

    def without_word(conn: Any, holder: Any, **kwargs: Any) -> bool:
        return False if holder.actor == "user:vic" else real(conn, holder, **kwargs)

    monkeypatch.setattr(module_roles, "holds_word", without_word)


class Env:
    def __init__(self, req_world: Any) -> None:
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
            "subject": "Touch up paint, grid C4", "category": "B", **more,
        }  # fmt: skip
        if upload_ids is not None:
            data["upload_ids"] = upload_ids
        return data

    def send(self, web: Any, data: dict[str, Any], path: str = NEW) -> Any:
        return web.client.post(path, data=data, headers=web.headers())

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

    def untouched(self) -> None:
        assert (len(self.raised()), len(self.files())) == (0, 0)


@pytest.fixture
def env(req_world: Any, clock: None) -> Env:
    return Env(req_world)


def status_of(htmlkit: Any, response: Any) -> str:
    return str(htmlkit.parse(response.text).status())


# --- the form ---------------------------------------------------------------------------------


def test_the_form_shows_the_seven_fields_in_order_and_a_fresh_key_each_render(
    env: Env, htmlkit: Any
) -> None:
    web = env.w.web("uma")
    keys = []
    for _ in range(2):
        doc = htmlkit.parse(web.client.post(f"{NEW}/form", data={}, headers=web.headers()).text)
        ids = [n.attrs["id"] for n in doc.all() if str(n.attrs.get("id", "")).startswith("f-")]
        assert ids == FIELDS
        photo = doc.by_id("f-photo")
        assert photo.attrs["type"] == "file" and "data-photo" in photo.attrs
        assert photo.attrs["data-upload-url"] == "/web/uploads/p/P123"
        assert "name" not in photo.attrs  # the browser sends nothing of its own: ids only
        by_name = {n.attrs["name"]: n for n in doc.all() if n.attrs.get("name")}
        keys.append(by_name["idempotency_key"].attrs["value"])
        assert "photo" not in by_name and "upload_ids" not in by_name
    assert keys[0] != keys[1]


def test_a_person_without_the_view_word_and_a_bad_project_id_get_the_one_404_page(
    env: Env, vic_has_no_word: None
) -> None:
    w = env.w
    vic = w.web("vic")  # one session: the page carries its csrf token
    missing = env.send(vic, env.form(), path=f"{P}/new/NoSuchCommand")
    refused = env.send(vic, env.form(), path=f"{NEW}/form")
    unknown = env.send(vic, env.form(), path="/web/p/-bad/new/RaisePunchItem/form")
    assert missing.status_code == refused.status_code == unknown.status_code == 404
    assert refused.content == missing.content
    assert unknown.content == missing.content
    env.untouched()


# --- a post -----------------------------------------------------------------------------------


def test_a_post_with_no_photo_raises_one_punch_item(env: Env, htmlkit: Any) -> None:
    answer = env.send(env.w.web("uma"), env.form())
    assert answer.status_code == 200 and answer.headers["HX-Refresh"] == "true"
    assert status_of(htmlkit, answer) == "Raise a punch item: done"
    (made,) = env.raised()
    assert made["actor"] == "user:uma" and made["scope"] == "project:P123"
    assert env.files() == []


def test_two_uploaded_photos_attach_to_the_new_item_and_show_on_its_record(env: Env) -> None:
    ids = [env.hold(jpeg(1)), env.hold(jpeg(2))]
    assert env.send(env.w.web("uma"), env.form(ids)).status_code == 200
    (made,) = env.raised()
    files = env.files()
    assert len(files) == 2
    assert {f["record_id"] for f in files} == {made["stream_id"]}  # the PunchItem's own record
    for f in files:
        assert f["slot"] == "photo" and f["status"] == "available"
        assert f["uploaded_by"] == "user:uma"
    assert env.pending() == []


def test_the_same_key_twice_writes_once(env: Env, htmlkit: Any) -> None:
    web = env.w.web("uma")
    ids = [env.hold(jpeg(1))]
    data = env.form(ids, idempotency_key="punch-render-1")
    first = env.send(web, data)
    second = env.send(web, data)  # the upload is gone now: a replay must not look at it
    assert first.status_code == second.status_code == 200
    assert status_of(htmlkit, second) == status_of(htmlkit, first) == "Raise a punch item: done"
    assert len(env.raised()) == 1 and len(env.files()) == 1


# --- refusals ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad",
    [{"category": "D"}, {"subject": ""}, {"subject": "   "}],
)
def test_a_bad_category_or_a_blank_subject_refuses_and_writes_nothing(
    env: Env, htmlkit: Any, bad: dict[str, str]
) -> None:
    answer = env.send(env.w.web("uma"), env.form(None, **bad))
    assert answer.status_code == 422
    assert status_of(htmlkit, answer).startswith("! ")
    env.untouched()


def test_a_posted_assignee_or_actor_is_ignored(env: Env) -> None:
    env.send(
        env.w.web("uma"), env.form(assignee="user:rob", actor="user:rob", requester="user:rob")
    )
    (made,) = env.raised()
    assert made["actor"] == "user:uma"
    assert "user:rob" not in made["payload"]


def test_an_eleventh_photo_is_refused_and_writes_nothing(env: Env, htmlkit: Any) -> None:
    ids = [env.hold(jpeg(n)) for n in range(11)]
    answer = env.send(env.w.web("uma"), env.form(ids))
    assert answer.status_code == 422
    assert status_of(htmlkit, answer) == "! Photos: at most 10 photos"
    env.untouched()
    assert sorted(env.pending()) == sorted(ids)


@pytest.mark.parametrize(
    ("age", "accepted"),
    [
        (100 * HOUR, True),
        (168 * HOUR - SECOND, True),
        (168 * HOUR, True),
        (168 * HOUR + SECOND, False),
    ],
)
def test_the_168_hour_window_of_this_command(
    env: Env, htmlkit: Any, age: timedelta, accepted: bool
) -> None:
    ids = [env.hold(jpeg(1))]
    captured = (NOW - age).isoformat()
    answer = env.send(env.w.web("uma"), env.form(ids, captured_at=captured))
    if accepted:
        assert answer.status_code == 200 and len(env.raised()) == 1 and len(env.files()) == 1
        return
    assert answer.status_code == 409 and answer.headers["X-Refusal-Reason"] == "too_late"
    assert status_of(htmlkit, answer) == f"! {TOO_LATE}"
    env.untouched()
    assert env.pending() == []  # the uploads it named are freed at once


def test_a_row_is_the_real_one_and_offers_the_photo_field() -> None:
    row = CREATE_UI[("RaisePunchItem", "")]
    assert row.page == "punch" and row.view_word == "quality.view"
    assert [f.name for f in row.fields][-1] == "photo" and row.fields[-1].kind == "photo"
