"""The claim of a held upload into a signature answer (P2-SITEFORMS S9, Sec-18).

The page sends the id of the submitter's held upload; ``SubmitForm`` turns it into a file of the
submission and stores the file id. Anything else a client may send in its place (another account's
upload, an expired one, a JPEG, a big PNG, a file of another record, a made-up id, a replay) is
refused with one text and writes nothing.
"""

from __future__ import annotations

import hashlib
import io
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any, BinaryIO

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.files import ObjectNotFound
from tl_core.files.queries import get_file, list_files
from tl_core.files.service import FileService
from tl_core.files.uploads import PendingUploads, Reencoded
from tl_core.services.errors import UnknownFileError
from tl_core.util import new_ulid
from tl_mod_forms.errors import MSG_SIGNATURE, FormAnswersError, FormRuleError
from tl_mod_forms.signature_claim import MAX_SIGNATURE_BYTES, use_signature_store
from tl_testkit.forms.forms_world import SCOPE, World, answer, field

PNG_HEAD = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
JPEG_HEAD = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01"
PROJECT = "P123"


def png(n: int, size: int = 80) -> bytes:
    return (PNG_HEAD + b"%08d" % n).ljust(size, b"x")


class Store:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, key: str, data: BinaryIO, *, size: int, sha256: str, content_type: str) -> None:
        body = data.read()
        assert len(body) == size and hashlib.sha256(body).hexdigest() == sha256
        self.objects.setdefault(key, body)

    def get(self, key: str) -> BinaryIO:
        try:
            return io.BytesIO(self.objects[key])
        except KeyError:
            raise ObjectNotFound(key) from None

    def exists(self, key: str) -> bool:
        return key in self.objects

    def presign_put(self, key: str, *, expires_s: int) -> str:
        return f"fake://put/{key}"

    def presign_get(self, key: str, *, expires_s: int) -> str:
        return f"fake://get/{key}"

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)


class Env:
    """The held store, the file service, a clock the test moves, and the world."""

    def __init__(self, world: World) -> None:
        self.world = world
        self.store = Store()
        self.files = FileService(self.store, secret=b"s")
        self.at = datetime.now(UTC)
        self.held = PendingUploads(self.store, clock=lambda: self.at)

    def receive(self, body: bytes, who: str = "uma", *, snapshot: bool = False) -> str:
        with open_uow(self.world.db) as uow:
            if snapshot:
                return self.held.receive(
                    uow, actor=f"user:{who}", project=PROJECT, source=Reencoded(body),
                    kind="snapshot",
                ).upload_id  # fmt: skip
            return self.held.receive(
                uow, actor=f"user:{who}", project=PROJECT, source=io.BytesIO(body)
            ).upload_id

    @contextmanager
    def wired(self) -> Iterator[None]:
        with use_signature_store(self.files, self.store, clock=lambda: self.at):
            yield

    def submit(self, template: str, value: Any, who: str = "uma", **more: Any) -> Any:
        with self.wired():
            return self.world.submit(who, template, answers=[answer("sig", value)], **more)

    def counts(self) -> dict[str, int]:
        return {
            t: self.world.count(t)
            for t in ("events", "cur_core_record", "cur_files", "pending_upload")
        }

    def file_of(self, record: str) -> Any:
        with open_uow(self.world.db, readonly=True) as uow, cf.system_view():
            return list_files(uow, SCOPE, record)


@pytest.fixture
def env(world: World) -> Env:
    return Env(world)


def sig_template(world: World, **more: Any) -> str:
    return world.template(fields=[field("sig", "signature")], **more)


def answers_of(world: World, record: str) -> list[dict[str, Any]]:
    return world.events(record, "Submission.Submitted")[0]["payload"]["answers"]


def refused(env: Env, template: str, value: Any, who: str = "uma", **more: Any) -> str:
    before = env.counts()
    with pytest.raises(FormRuleError) as caught:
        env.submit(template, value, who, **more)
    assert env.counts() == before, "a refused signature wrote something"
    return str(caught.value)


def test_a_held_png_of_the_submitter_becomes_a_file_of_the_submission(env: Env) -> None:
    world = env.world
    tpl = sig_template(world)
    upload = env.receive(png(1))
    made = env.submit(tpl, upload)
    stored = answers_of(world, made.stream_id)
    assert [a["q"] for a in stored] == ["sig"]
    file_id = stored[0]["value"]
    assert file_id != upload and len(file_id) == 26
    (info,) = env.file_of(made.stream_id)
    assert info.file_id == file_id and info.content_type == "image/png"
    assert info.record_id == made.stream_id and info.uploaded_by == "user:uma"
    assert info.filename == f"signature-{upload[:8]}.png" and info.status == "available"
    assert env.counts()["pending_upload"] == 0, "the held upload is released"
    assert env.store.objects, "the bytes are in the object store"
    assert world.state(made.stream_id) == "Submitted" and made.key == "P123-FRM-0001"
    kinds = [e["event_type"] for e in world.events(made.stream_id)]
    assert kinds[:2] == ["Record.Created", "Submission.DraftSaved"]
    assert kinds[-2:] == ["Submission.Submitted", "Workflow.Transitioned"]
    saved = world.events(made.stream_id, "Submission.DraftSaved")[0]["payload"]
    assert saved["answers"][0]["value"] == upload, "the draft event keeps the upload id"
    assert saved["record_id"] == made.stream_id


def test_the_file_is_read_by_whoever_reads_the_submission_and_by_nobody_else(env: Env) -> None:
    world = env.world
    tpl = sig_template(world, answer_class="restricted")
    made = env.submit(tpl, env.receive(png(2)))
    (info,) = env.file_of(made.stream_id)
    seen: dict[str, tuple[bool, bool]] = {}
    for who in ("ada", "bea", "uma", "rob", "dora", "vera"):
        with open_uow(world.db, readonly=True) as uow:
            viewer = cf.viewer_for_actor(uow.conn(), f"user:{who}")
            with cf.use_viewer(viewer):
                hidden = cf.is_hidden(uow.conn(), made.stream_id, viewer)
                try:
                    get_file(uow, SCOPE, info.file_id)
                    readable = True
                except UnknownFileError:
                    readable = False
        seen[who] = (not hidden, readable)
    assert all(sub == file for sub, file in seen.values()), seen
    assert any(file for _, file in seen.values()) and not all(file for _, file in seen.values())


def test_every_other_id_is_refused_with_the_same_text_and_nothing_is_written(env: Env) -> None:
    world = env.world
    tpl = sig_template(world)
    first = env.submit(tpl, env.receive(png(3)))
    made_file = answers_of(world, first.stream_id)[0]["value"]
    spent = env.receive(png(4))
    env.submit(tpl, spent)  # released: a replay of it finds nothing
    fresh = {
        "another account's upload": env.receive(png(6), "rob"),
        "a JPEG": env.receive(JPEG_HEAD + b"x" * 64),
        "a 2 MiB PNG": env.receive(png(7, 2 * 1024 * 1024)),
        "a snapshot": env.receive(png(8), snapshot=True),
    }
    cases: dict[str, Any] = {
        **fresh,
        "a replay of a released upload": spent,
        "a file id of another record": made_file,
        "a made-up id": new_ulid(),
    }
    texts = {name: refused(env, tpl, value) for name, value in cases.items()}
    assert set(texts.values()) == {MSG_SIGNATURE}, texts
    assert MSG_SIGNATURE == "that signature could not be used"
    still = env.counts()["pending_upload"]
    assert still == len(fresh), "a refusal keeps every held upload (the unit rolled back)"


def test_an_expired_upload_is_refused_before_any_sweep(env: Env) -> None:
    tpl = sig_template(env.world)
    old = env.receive(png(5))
    env.at += timedelta(hours=25)  # past the 24 hours of the hold; no receive swept it yet
    assert env.counts()["pending_upload"] == 1
    assert refused(env, tpl, old) == MSG_SIGNATURE
    assert env.counts()["pending_upload"] == 1


def test_the_bytes_are_looked_at_not_only_the_type_the_row_says(env: Env) -> None:
    """The held row's ``media_type`` came from the bytes at receive; the claim looks at the bytes
    again, so a row that says PNG over JPEG bytes is still refused."""
    tpl = sig_template(env.world)
    upload = env.receive(JPEG_HEAD + b"x" * 64)
    with open_uow(env.world.db) as uow:
        uow.conn().execute(text("UPDATE pending_upload SET media_type = 'image/png'"))
    assert refused(env, tpl, upload) == MSG_SIGNATURE


def test_the_size_bound_is_one_mebibyte(env: Env) -> None:
    tpl = sig_template(env.world)
    exact = env.receive(png(9, MAX_SIGNATURE_BYTES))
    assert env.submit(tpl, exact).key is not None
    over = env.receive(png(10, MAX_SIGNATURE_BYTES + 1))
    assert refused(env, tpl, over) == MSG_SIGNATURE


def test_a_process_with_no_store_refuses_a_signature_and_writes_nothing(env: Env) -> None:
    world = env.world
    tpl = sig_template(world)
    upload = env.receive(png(11))
    before = env.counts()
    with pytest.raises(FormRuleError) as caught:  # the JSON API and the terminal are not wired
        world.submit("uma", tpl, answers=[answer("sig", upload)])
    assert str(caught.value) == MSG_SIGNATURE and env.counts() == before


def test_a_draft_keeps_the_upload_id_and_submits_within_the_hold_not_after(env: Env) -> None:
    world = env.world
    tpl = sig_template(world)
    upload = env.receive(png(12))
    draft = world.save(template=tpl, answers=[answer("sig", upload)]).stream_id  # not claimed
    assert env.counts()["pending_upload"] == 1 and env.counts()["cur_files"] == 0
    env.at += timedelta(hours=25)
    before = env.counts()
    with pytest.raises(FormRuleError) as caught, env.wired():
        world.submit("uma", draft_id=draft, answers=[answer("sig", upload)])
    assert str(caught.value) == MSG_SIGNATURE and env.counts() == before
    assert world.state(draft) == "Draft"
    env.at -= timedelta(hours=2)  # within the hold: the same draft is submitted
    with env.wired():
        done = world.submit("uma", draft_id=draft, answers=[answer("sig", upload)])
    assert done.stream_id == draft and world.state(draft) == "Submitted"
    (info,) = env.file_of(draft)
    assert answers_of(world, draft)[0]["value"] == info.file_id


def test_a_signature_is_claimed_for_the_actors_own_project_only(env: Env) -> None:
    world = env.world
    tpl = sig_template(world)
    other = env.receive(png(13))
    with open_uow(world.db) as uow:  # the same account holds it, but for another project
        uow.conn().execute(text("UPDATE pending_upload SET project_id = 'P999'"))
    assert refused(env, tpl, other) == MSG_SIGNATURE


def test_a_required_signature_missing_is_the_existing_required_answer_refusal(env: Env) -> None:
    world = env.world
    tpl = sig_template(world)
    before = env.counts()
    with pytest.raises(FormAnswersError) as caught, env.wired():
        world.submit("uma", tpl, answers=[])
    assert "sig" in str(caught.value) and MSG_SIGNATURE not in str(caught.value)
    assert env.counts() == before


def test_an_optional_signature_left_out_needs_no_store(env: Env) -> None:
    world = env.world
    tpl = world.template(fields=[field("sig", "signature", required=False), field("topic")])
    made = world.submit("uma", tpl, answers=[answer("topic", "Ladders")])
    assert made.key == "P123-FRM-0001" and env.counts()["cur_files"] == 0
    kinds = [e["event_type"] for e in world.events(made.stream_id)]
    assert "Submission.DraftSaved" not in kinds, "no signature: the old path is unchanged"


def test_a_returned_form_keeps_its_own_signature_file_and_no_other(env: Env) -> None:
    world = env.world
    tpl = sig_template(world)
    first = env.submit(tpl, env.receive(png(14)))
    mine = answers_of(world, first.stream_id)[0]["value"]
    other = env.submit(tpl, env.receive(png(15)))
    theirs = answers_of(world, other.stream_id)[0]["value"]
    world.call("bea", "ReturnFormSubmission", submission_id=first.stream_id, note="again")
    before = env.counts()
    with pytest.raises(FormRuleError) as caught, env.wired():
        world.submit("uma", draft_id=first.stream_id, answers=[answer("sig", theirs)])
    assert str(caught.value) == MSG_SIGNATURE and env.counts() == before
    with env.wired():
        world.submit("uma", draft_id=first.stream_id, answers=[answer("sig", mine)])
    assert env.counts()["cur_files"] == before["cur_files"], "the file is kept, not made again"
    kept = world.events(first.stream_id, "Submission.Submitted")[-1]["payload"]["answers"]
    assert kept[0]["value"] == mine
