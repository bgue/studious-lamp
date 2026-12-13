"""The snapshot joins the viewpoint in the unit of work of the command (P2-MOD3 S2).

The upload is made the way the web route makes it (``PendingUploads.prepare_snapshot`` with a fake
re-encode, then ``receive`` of kind ``snapshot``); the commands are played as the door plays them.
The picture is a file of the saved ``models.Viewpoint`` in slot ``snapshot``, never of the target.
"""

from __future__ import annotations

import hashlib
import io
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow
from tl_adapters.objectstore.fs import FsObjectStore
from tl_core import confidentiality as cf
from tl_core.auth.module_roles import require_command_access
from tl_core.files.queries import list_files
from tl_core.files.service import FileService
from tl_core.files.slots import default_file_slots
from tl_core.files.uploads import PendingUploads
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.commands import Command
from tl_core.services.errors import UnknownFileError
from tl_mod_models.create_from_fragment import AttachView, CreateFromFragment, ViewpointInput
from tl_mod_models.errors import ModelsRuleError
from tl_mod_models.handlers import handle_attach_view, handle_create_from_fragment
from tl_mod_models.snapshot_attach import (
    SNAPSHOT_NOT_AVAILABLE,
    UploadMissingError,
    attach_snapshot,
    configure,
    use_files,
)
from tl_testkit.models.world import (
    FIXTURES,
    SCOPE,
    World,
    restricted_model,
    viewpoint_body,
    write_viewpoint,
)

PROJECT = "P123"
MISSING = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
UPLOAD_MISSING_TEXT = "One of the photos is no longer available. Add it again."
READERS = {"user": "uma", "controller": "dora", "agent": "bot", "admin": "ada", "system": "dora"}


def picture(n: int) -> bytes:
    """What the server's re-encode would answer: a PNG-looking body (the store sniffs the head)."""
    return (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + b"%08d" % n).ljust(300, b"p")


class Held:
    """The held store and the file service of one test, wired into the module for its length."""

    def __init__(self, db: DbTarget, root: Path) -> None:
        self.db = db
        self.store = FsObjectStore(root, secret=b"s")
        self.files = FileService(self.store, secret=b"s")
        self.uploads = PendingUploads(self.store)

    def send(self, n: int, *, actor: str = "user:uma", kind: str = "snapshot") -> str:
        """What the upload route does with one picture of this account."""
        body = picture(n)
        source: Any = io.BytesIO(body)
        if kind == "snapshot":
            source = PendingUploads.prepare_snapshot(
                io.BytesIO(body), declared_sha256=None, reencode=lambda sent: sent
            )
        with open_uow(self.db) as uow:
            return self.uploads.receive(
                uow, actor=actor, project=PROJECT, source=source, kind=kind
            ).upload_id

    def held(self) -> list[str]:
        with open_uow(self.db, readonly=True) as uow:
            rows = uow.conn().execute(_HELD_IDS)
            return [str(r[0]) for r in rows]


_HELD_IDS = text("SELECT id FROM pending_upload ORDER BY id")


@pytest.fixture(autouse=True)
def fixture_schemas() -> Iterator[None]:
    with use_provider(DirectorySchemaProvider(FIXTURES)):
        yield


@pytest.fixture
def world(db: DbTarget) -> World:
    return World(db)


@pytest.fixture
def held(db: DbTarget, tmp_path: Path) -> Iterator[Held]:
    env = Held(db, tmp_path / "objects")
    with use_files(env.files, env.store):
        yield env


def play(world: World, cmd: Any, handler: Any) -> Any:
    with open_uow(world.db) as uow:
        require_command_access(uow.conn(), cmd)
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), cmd.actor)):
            return handler(uow, cmd)


def viewpoint() -> ViewpointInput:
    return ViewpointInput.model_validate({"body": viewpoint_body()})


def create(world: World, who: str = "uma", **fields: Any) -> Any:
    fields = {
        "target_command": "RaisePunchItem",
        "target_args": {"subject": "Crack"},
        "viewpoint": viewpoint(),
        **fields,
    }
    cmd = CreateFromFragment(actor=f"user:{who}", source="test", scope=SCOPE, **fields)
    return play(world, cmd, handle_create_from_fragment)


def attach(world: World, who: str = "uma", **fields: Any) -> Any:
    cmd = AttachView(
        actor=f"user:{who}", source="test", scope=SCOPE, **{"viewpoint": viewpoint(), **fields}
    )
    return play(world, cmd, handle_attach_view)


def frag(model: str) -> str:
    return f"tlf:1/m/{model}@~"


def state(world: World) -> tuple[int, int, int, int]:
    """The ledger length, the records, the viewpoints and the files: a refusal changes none."""
    return (
        world.count(),
        world.count("cur_core_record"),
        world.count("cur_models_viewpoint"),
        world.count("cur_files"),
    )


def files_of(world: World, record_id: str, slot: str | None = None) -> list[Any]:
    with open_uow(world.db, readonly=True) as uow, cf.system_view():
        return list_files(uow, SCOPE, record_id, slot=slot)


def viewpoints(world: World) -> list[str]:
    return [r["id"] for r in world.rows("SELECT id FROM cur_models_viewpoint ORDER BY id")]


# --- the unit: record, xref, viewpoint and picture together ---------------------------------


def test_create_from_fragment_writes_record_xref_viewpoint_and_snapshot_together(
    world: World, held: Held
) -> None:
    model = world.register()
    upload = held.send(1)
    made = create(world, fragment=frag(model), snapshot_upload_id=upload)
    [viewpoint_id] = viewpoints(world)
    record = str(made.stream_id)
    [file] = files_of(world, viewpoint_id)
    assert (file.slot, file.record_id, file.content_type) == ("snapshot", viewpoint_id, "image/png")
    assert file.sha256 == hashlib.sha256(picture(1)).hexdigest() and file.status == "available"
    assert file.filename == f"snapshot-{upload[:8]}.png"
    assert files_of(world, record) == []  # never on the target record
    assert held.held() == []  # released once the file is attached
    assert world.count("cur_files") == 1
    with open_uow(world.db, readonly=True) as uow, cf.system_view():
        opened = held.files.open_file(uow, SCOPE, file.file_id, actor="user:uma")
        assert opened.data.read() == picture(1)
    assert world.scalar("SELECT psets_json FROM cur_core_record WHERE id = :i", i=record)


def test_attach_view_writes_xref_viewpoint_and_snapshot_together(world: World, held: Held) -> None:
    model = world.register()
    record = str(create(world, fragment=frag(model), viewpoint=None).stream_id)
    upload = held.send(2)
    attach(world, record_id=record, fragment=frag(model), snapshot_upload_id=upload)
    [viewpoint_id] = viewpoints(world)
    assert [f.slot for f in files_of(world, viewpoint_id)] == ["snapshot"]
    assert files_of(world, record) == [] and held.held() == []


def test_a_second_attach_view_saves_a_new_viewpoint_and_replaces_nothing_on_the_old_one(
    world: World, held: Held
) -> None:
    model = world.register()
    record = str(create(world, fragment=frag(model), viewpoint=None).stream_id)
    first, second = held.send(3), held.send(4)
    attach(world, record_id=record, fragment=frag(model), snapshot_upload_id=first)
    attach(world, record_id=record, fragment=frag(model), snapshot_upload_id=second)
    old, new = viewpoints(world)
    assert len(files_of(world, old, "snapshot")) == 1 and len(files_of(world, new, "snapshot")) == 1
    assert {f.sha256 for v in (old, new) for f in files_of(world, v)} == {
        hashlib.sha256(picture(3)).hexdigest(),
        hashlib.sha256(picture(4)).hexdigest(),
    }
    assert files_of(world, record) == []


def test_a_viewpoint_without_a_snapshot_has_no_file(world: World, held: Held) -> None:
    model = world.register()
    create(world, fragment=frag(model))
    assert files_of(world, viewpoints(world)[0]) == [] and held.held() == []


# --- upload_missing: the whole unit is refused ---------------------------------------------


def one_unit(world: World, command: str, model: str, upload: str, who: str = "uma") -> None:
    if command == "create":
        create(world, who, fragment=frag(model), snapshot_upload_id=upload)
    else:
        record = world.scalar("SELECT id FROM cur_core_record WHERE type = 'quality.PunchItem'")
        attach(world, who, record_id=record, fragment=frag(model), snapshot_upload_id=upload)


@pytest.fixture(params=["create", "attach"])
def command(request: pytest.FixtureRequest, world: World) -> str:
    if request.param == "attach":
        create(world, fragment=frag(world.register("dora", "Other")), viewpoint=None)
    return str(request.param)


@pytest.mark.parametrize("case", ["unknown", "removed", "other_account", "photo"])
def test_a_missing_upload_refuses_the_whole_unit_and_writes_nothing(
    world: World, held: Held, command: str, case: str
) -> None:
    model = world.register()
    mine = held.send(5)
    upload = {
        "unknown": MISSING,
        "removed": mine,
        "other_account": held.send(6, actor="user:dora"),
        "photo": held.send(7, kind="photo"),
    }[case]
    if case == "removed":
        with open_uow(world.db) as uow:
            held.uploads.release(uow, [mine])
    before, rows = state(world), held.held()
    with pytest.raises(UploadMissingError) as caught:
        one_unit(world, command, model, upload)
    assert (caught.value.reason, str(caught.value)) == ("upload_missing", UPLOAD_MISSING_TEXT)
    assert isinstance(caught.value, ModelsRuleError)
    assert state(world) == before and held.held() == rows  # the held rows are all still there


def test_a_held_snapshot_is_released_once_and_a_second_use_is_upload_missing(
    world: World, held: Held
) -> None:
    model = world.register()
    upload = held.send(8)
    create(world, fragment=frag(model), snapshot_upload_id=upload)
    assert held.held() == [] and not held.store.exists(f"staging/p-{upload}")
    before = state(world)
    with pytest.raises(UploadMissingError):
        create(world, fragment=frag(model), snapshot_upload_id=upload)
    assert state(world) == before


def test_the_find_is_the_same_account_in_the_same_project(world: World, held: Held) -> None:
    upload = held.send(9, actor="user:uma")
    other = Command(actor="user:uma", source="test", scope="project:P999")
    with open_uow(world.db) as uow, pytest.raises(UploadMissingError):
        attach_snapshot(uow, other, MISSING, upload)  # another project
    with open_uow(world.db) as uow, pytest.raises(UploadMissingError):
        attach_snapshot(
            uow, Command(actor="user:uma", source="t", scope="company"), MISSING, upload
        )
    assert held.held() == [upload]


def test_a_process_with_no_file_service_refuses_a_snapshot_whole(world: World, held: Held) -> None:
    model = world.register()
    upload = held.send(10)
    configure(None, None)
    before = state(world)
    with pytest.raises(ModelsRuleError) as caught:
        create(world, fragment=frag(model), snapshot_upload_id=upload)
    assert str(caught.value) == SNAPSHOT_NOT_AVAILABLE and state(world) == before


# --- the class of the file (Sec7) -----------------------------------------------------------


@pytest.mark.parametrize("reader", sorted(READERS))
def test_the_snapshot_of_a_restricted_model_reads_as_its_viewpoint_reads(
    world: World, held: Held, reader: str
) -> None:
    model, _ = restricted_model(world)
    viewpoint_id = str(write_viewpoint(world, "dora", model).stream_id)
    upload = held.send(11, actor="user:dora")
    ctx = Command(actor="user:dora", source="test", scope=SCOPE)
    with open_uow(world.db) as uow, cf.use_viewer(cf.viewer_for_actor(uow.conn(), ctx.actor)):
        attach_snapshot(uow, ctx, viewpoint_id, upload)
    [file_id] = [f.file_id for f in files_of(world, viewpoint_id)]
    actor = f"agent:{READERS[reader]}" if reader == "agent" else f"user:{READERS[reader]}"
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        viewer = (
            cf.system_view()
            if reader == "system"
            else cf.use_viewer(cf.viewer_for_actor(conn, actor))
        )
        with viewer:
            sees_viewpoint = not cf.is_hidden(conn, viewpoint_id)
            listed = list_files(uow, SCOPE, viewpoint_id, slot="snapshot")
            gone = list_files(uow, SCOPE, MISSING, slot="snapshot")
            hidden_text = ""
            try:
                held.files.open_file(uow, SCOPE, file_id, actor=actor)
                opened = True
            except UnknownFileError as hidden:
                opened = False
                hidden_text = str(hidden).replace(file_id, "<id>")
            with pytest.raises(UnknownFileError) as absent:
                held.files.open_file(uow, SCOPE, MISSING, actor=actor)
    assert (len(listed) == 1, opened) == (sees_viewpoint, sees_viewpoint)
    assert gone == []
    if not sees_viewpoint:
        assert listed == gone  # a hidden model and a missing one answer a snapshot read alike
        assert hidden_text == str(absent.value).replace(MISSING, "<id>")
    assert sees_viewpoint == (reader in {"controller", "admin", "system"})


def test_a_reader_of_the_target_and_not_of_the_model_finds_no_snapshot_on_the_target(
    world: World, held: Held
) -> None:
    model = world.register()
    upload = held.send(12)
    record = str(create(world, fragment=frag(model), snapshot_upload_id=upload).stream_id)
    for who in ("uma", "dora", "bot"):
        actor = f"agent:{who}" if who == "bot" else f"user:{who}"
        with (
            open_uow(world.db, readonly=True) as uow,
            cf.use_viewer(cf.viewer_for_actor(uow.conn(), actor)),
        ):
            assert list_files(uow, SCOPE, record) == []


# --- the slot -------------------------------------------------------------------------------


def test_the_viewpoint_has_one_snapshot_slot_with_its_limits() -> None:
    registry = default_file_slots()
    assert [s.name for s in registry.for_type("models.Viewpoint")] == ["snapshot"]
    slot = registry.get("models.Viewpoint", "snapshot")
    assert slot is not None
    assert (slot.cardinality, slot.max_count, slot.max_size) == ("one", 1, 2 * 1024 * 1024)
    assert slot.accepted_types == ["image/png", "image/jpeg"]
    assert slot.processing == ["thumbnail"] and slot.retention_class == "project"
    assert slot.accepts("image/png") and slot.accepts("image/jpeg")
    for media in ("image/webp", "image/gif", "application/pdf"):
        assert not slot.accepts(media)


@pytest.mark.parametrize(
    "target",
    [
        "quality.PunchItem",
        "correspondence.TechnicalItem",
        "requisitions.LaborRequisition",
        "requisitions.MaterialRequisition",
        "requisitions.GeneralRequisition",
        "quality.Inspection",
    ],
)
def test_no_target_type_has_a_snapshot_slot_and_the_viewpoint_has_no_photo_slot(
    target: str,
) -> None:
    registry = default_file_slots()
    assert registry.get(target, "snapshot") is None
    assert registry.get("models.Viewpoint", "photo") is None


def test_a_second_snapshot_on_the_same_viewpoint_is_refused_slot_full(
    world: World, held: Held
) -> None:
    model = world.register()
    viewpoint_id = str(write_viewpoint(world, "uma", model).stream_id)
    ctx = Command(actor="user:uma", source="test", scope=SCOPE)
    first, second = held.send(13), held.send(14)
    with open_uow(world.db) as uow, cf.use_viewer(cf.viewer_for_actor(uow.conn(), ctx.actor)):
        attach_snapshot(uow, ctx, viewpoint_id, first)
    before = state(world)
    with (
        pytest.raises(Exception, match="slot 'snapshot' holds at most 1 files"),
        open_uow(world.db) as uow,
        cf.use_viewer(cf.viewer_for_actor(uow.conn(), ctx.actor)),
    ):
        attach_snapshot(uow, ctx, viewpoint_id, second)
    assert state(world) == before and held.held() == [second]
