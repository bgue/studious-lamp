"""The five readers walk the create route with photos (P2-VP2 S9, ADR-0016).

``boss`` (admin), ``ctl`` (document controller), ``bob`` (user), ``amy`` (the person named on the
privileged items) and ``bot`` (the agent behind the cookie); the sixth, "system", has no cookie and
no HTTP path: the no-session test is its own. The world is the module's requisition world; the
general row is patched with a photo field, as in ``test_web_create_photos.py``.

What is pinned: each person's own photos attach and only theirs; a project hidden from the reader is
the 404 page byte for byte as a never-existing one; another person's upload id answers
``upload_missing`` exactly as an id that never existed, an expired one and a released one do (no
disclosure); the agent is the 401; nothing leaks an id or a hash.
"""

from __future__ import annotations

import dataclasses
import io
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import text
from tl_core.auth import module_roles
from tl_core.files.photo_attach import UPLOAD_MISSING
from tl_core.files.uploads import PendingUploads
from tl_tui.action_ui import FormField
from tl_web import present

NEW = "/web/p/P123/new/RaiseRequisition"
GENERAL = ("RaiseRequisition", "general")
PEOPLE = ("boss", "ctl", "bob", "amy")
READERS = (*PEOPLE, "bot")
IGNORED_HEADERS = {"date", "set-cookie"}
NEVER_ID = "01J9Z6Q4W3X2Y1V0T9S8R7Q6AA"
JPEG_HEAD = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01"


def jpeg(tag: str) -> bytes:
    return (JPEG_HEAD + tag.encode()).ljust(120, b"x")


@pytest.fixture
def req_world(req_world_ro: Any) -> Any:
    return req_world_ro


@pytest.fixture(autouse=True)
def _photo_row(monkeypatch: pytest.MonkeyPatch) -> None:
    real = present.CREATE_UI[GENERAL]
    row = dataclasses.replace(
        real, fields=(*real.fields, FormField("photo", "Photos", kind="photo", required=False))
    )
    monkeypatch.setattr(present, "CREATE_UI", {GENERAL: row})


class Walk:
    def __init__(self, rw: Any) -> None:
        self.w = rw.world
        self.seq = int(self.w.corr.scalar("SELECT COALESCE(MAX(seq), 0) FROM events"))
        self.old = {r["file_id"] for r in self.w.corr.rows("SELECT file_id FROM cur_files")}

    def hold(self, actor: str, tag: str, project: str = "P123") -> str:
        with self.w.backend(False) as uow:
            return (
                PendingUploads(self.w.store)
                .receive(uow, actor=actor, project=project, source=io.BytesIO(jpeg(tag)))
                .upload_id
            )

    def post(self, web: Any, ids: list[str], *, path: str = NEW, **more: str) -> Any:
        data: dict[str, Any] = {
            "variant": "general", "subject": "Walk subject", "general_type": "other",
            "priority": "normal", "upload_ids": ids, **more,
        }  # fmt: skip
        return web.client.post(path, data=data, headers=web.headers())

    def made(self) -> int:
        return len(
            self.w.corr.rows(
                "SELECT seq FROM events WHERE event_type = 'Requisition.Raised' AND seq > :s",
                s=self.seq,
            )
        )

    def files(self) -> list[dict[str, Any]]:
        rows = self.w.corr.rows("SELECT * FROM cur_files")
        return [r for r in rows if r["file_id"] not in self.old]

    def held(self, upload_id: str) -> bool:
        rows = self.w.corr.rows("SELECT id FROM pending_upload WHERE id = :i", i=upload_id)
        return bool(rows)


@pytest.fixture
def walk(req_world: Any) -> Walk:
    return Walk(req_world)


def same(a: Any, b: Any) -> None:
    assert a.status_code == b.status_code
    ha = {k: v for k, v in a.headers.items() if k not in IGNORED_HEADERS}
    hb = {k: v for k, v in b.headers.items() if k not in IGNORED_HEADERS}
    assert ha == hb
    assert a.content == b.content


@pytest.mark.parametrize("reader", PEOPLE)
def test_each_person_attaches_their_own_photos_and_only_theirs(walk: Walk, reader: str) -> None:
    web = walk.w.web(reader)
    mine = [walk.hold(f"user:{reader}", f"{reader}-1"), walk.hold(f"user:{reader}", f"{reader}-2")]
    answer = walk.post(web, mine)
    assert answer.status_code == 200 and walk.made() == 1
    assert {f["uploaded_by"] for f in walk.files()} == {f"user:{reader}"}
    assert len(walk.files()) == 2 and not any(walk.held(i) for i in mine)


@pytest.mark.parametrize("reader", PEOPLE)
def test_another_persons_id_answers_as_an_id_that_never_existed(walk: Walk, reader: str) -> None:
    others = [name for name in PEOPLE if name != reader]
    web = walk.w.web(reader)
    owner = walk.hold(f"user:{others[0]}", f"theirs-{reader}")
    expired = walk.hold(f"user:{reader}", f"expired-{reader}")
    released = walk.hold(f"user:{reader}", f"released-{reader}")
    old = (datetime.now(UTC) - timedelta(hours=25)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    with walk.w.backend(False) as uow:
        uow.conn().execute(
            text("UPDATE pending_upload SET received_at = :a WHERE id = :i"),
            {"a": old, "i": expired},
        )
        PendingUploads(walk.w.store).release(uow, [released])
    never = walk.post(web, [NEVER_ID])
    assert never.status_code == 422 and never.headers["X-Refusal-Reason"] == "upload_missing"
    assert UPLOAD_MISSING in never.text
    for label, upload_id in (("other", owner), ("expired", expired), ("released", released)):
        got = walk.post(web, [upload_id])
        same(got, never)  # byte for byte: nothing tells the four apart
        assert upload_id not in got.text, label
    assert walk.made() == 0 and walk.files() == []
    assert walk.held(owner)  # the owner's upload is untouched by the attempt


def test_the_other_persons_upload_still_attaches_for_its_owner(walk: Walk) -> None:
    owner = walk.hold("user:bob", "bobs")
    assert walk.post(walk.w.web("amy"), [owner]).status_code == 422
    assert walk.post(walk.w.web("bob"), [owner]).status_code == 200
    assert [f["uploaded_by"] for f in walk.files()] == ["user:bob"]


@pytest.mark.parametrize("reader", PEOPLE)
def test_a_project_hidden_from_the_reader_is_the_404_page_of_a_missing_one(
    walk: Walk, monkeypatch: pytest.MonkeyPatch, reader: str
) -> None:
    real = module_roles.holds_word

    def no_role_in_other(conn: Any, holder: Any, **kwargs: Any) -> bool:
        return False if kwargs.get("scope") == "project:OTHER" else real(conn, holder, **kwargs)

    monkeypatch.setattr(module_roles, "holds_word", no_role_in_other)
    web = walk.w.web(reader)
    held = walk.hold(f"user:{reader}", f"other-{reader}", project="OTHER")
    hidden = walk.post(web, [held], path="/web/p/OTHER/new/RaiseRequisition")
    never = walk.post(web, [held], path="/web/p/P123/new/NoSuchCommand")
    assert hidden.status_code == 404
    same(hidden, never)
    assert "X-Refusal-Reason" not in hidden.headers
    assert walk.made() == 0 and walk.held(held)


def test_the_agent_behind_the_cookie_is_the_401_and_writes_nothing(walk: Walk) -> None:
    web = walk.w.web("bot")
    held = walk.hold("user:bob", "for-the-agent")
    for path in (NEW, f"{NEW}/form"):
        answer = walk.post(web, [held], path=path)
        assert answer.status_code == 401, path
        assert held not in answer.text
    assert walk.made() == 0 and walk.held(held)


def test_no_session_is_no_create_and_no_attach(walk: Walk) -> None:
    held = walk.hold("user:bob", "no-session")
    client = walk.w.client()  # the sixth reader, "system": no cookie, no HTTP path
    answer = client.post(
        NEW,
        data={"variant": "general", "subject": "x", "general_type": "other", "upload_ids": [held]},
        headers={"Origin": "http://127.0.0.1"},
    )
    assert answer.status_code in {303, 401, 403}
    assert walk.made() == 0 and walk.held(held)


def test_a_csrf_less_post_is_refused_before_any_upload_is_looked_at(walk: Walk) -> None:
    web = walk.w.web("bob")
    held = walk.hold("user:bob", "csrf")
    data = {"variant": "general", "subject": "x", "general_type": "other", "upload_ids": [held]}
    answer = web.client.post(NEW, data=data, headers={"Origin": "http://127.0.0.1"})
    assert answer.status_code == 403
    assert walk.made() == 0 and walk.held(held)
