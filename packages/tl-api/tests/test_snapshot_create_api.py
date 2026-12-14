"""The API start-up wires the snapshot attach, so a create over HTTP lands the picture on the
Viewpoint (P2-MOD3 S2, orchestrator ruling Q1).

The app is built the way ``tl serve`` builds it (``create_app`` with a file service and an object
store); the module is not told anything else. The upload is held as the web route holds it
(``PendingUploads.prepare_snapshot`` with a fake re-encode, then ``receive``).
"""

from __future__ import annotations

import io
from collections.abc import Iterator
from typing import Any

import pytest
from tl_adapters.db import open_uow
from tl_api.app import create_app
from tl_api.tokens import TokenStore, add_token
from tl_core import confidentiality as cf
from tl_core.files.queries import list_files
from tl_core.files.uploads import PendingUploads
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_mod_models import snapshot_attach
from tl_testkit.api.harness import Harness
from tl_testkit.models.world import FIXTURES, SCOPE, World, viewpoint_body

PROJECT = "P123"
PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + b"00000001").ljust(300, b"p")


@pytest.fixture(autouse=True)
def unwired() -> Iterator[None]:
    """The wiring is process-wide: leave none behind for a test that expects none."""
    snapshot_attach.configure(None, None)
    yield
    snapshot_attach.configure(None, None)


def send(h: Harness, actor: str = "user:uma") -> str:
    held = PendingUploads(h.store)
    source = PendingUploads.prepare_snapshot(
        io.BytesIO(PNG), declared_sha256=None, reencode=lambda sent: sent
    )
    with open_uow(h.db) as uow:
        return held.receive(
            uow, actor=actor, project=PROJECT, source=source, kind="snapshot"
        ).upload_id


def held_of(h: Harness, upload_id: str, actor: str = "user:uma") -> Any:
    with open_uow(h.db) as uow:
        return PendingUploads(h.store).find(uow, actor=actor, project=PROJECT, upload_id=upload_id)


def files_of(h: Harness, record_id: str) -> list[Any]:
    with open_uow(h.db, readonly=True) as uow, cf.system_view():
        return list_files(uow, SCOPE, record_id)


def body(model: str, upload: str) -> dict[str, Any]:
    return {
        "scope": SCOPE,
        "source": "api",
        "target_command": "RaisePunchItem",
        "target_args": {"subject": "Crack"},
        "fragment": f"tlf:1/m/{model}@~",
        "viewpoint": {"body": viewpoint_body()},
        "snapshot_upload_id": upload,
    }


@pytest.fixture
def rig(harness: Harness) -> Iterator[tuple[Harness, World, Any]]:
    with use_provider(DirectorySchemaProvider(FIXTURES)):
        world = World(harness.db)
        token = add_token(harness.settings.tokens_path, "user:uma")
        client = harness.client_for(None)
        client.headers.update({"Authorization": f"Bearer {token}"})
        yield harness, world, client


def test_a_create_over_http_puts_the_snapshot_on_the_viewpoint_and_not_on_the_record(
    rig: tuple[Harness, World, Any],
) -> None:
    h, world, client = rig
    model = world.register()
    upload = send(h)
    made = client.post("/commands/CreateFromFragment", json=body(model, upload))
    assert made.status_code == 200, made.text
    [viewpoint] = [r["id"] for r in world.rows("SELECT id FROM cur_models_viewpoint")]
    record = made.json()["stream_id"]
    [file] = files_of(h, viewpoint)
    assert (file.slot, file.record_id, file.status) == ("snapshot", viewpoint, "available")
    assert files_of(h, record) == []
    assert held_of(h, upload) is None  # released with the unit


def test_a_create_naming_another_accounts_upload_is_refused_whole(
    rig: tuple[Harness, World, Any],
) -> None:
    h, world, client = rig
    model = world.register()
    upload = send(h, actor="user:dora")
    before = (world.count(), world.count("cur_files"))
    refused = client.post("/commands/CreateFromFragment", json=body(model, upload))
    assert refused.status_code >= 400
    assert (world.count(), world.count("cur_files")) == before
    assert held_of(h, upload, actor="user:dora") is not None


def test_an_app_with_no_file_service_leaves_the_snapshot_off(harness: Harness) -> None:
    snapshot_attach.configure(None, None)
    create_app(
        harness.backend,
        settings=harness.settings,
        tokens=TokenStore(harness.settings.tokens_path),
        files_service=None,
        object_store=harness.store,
    )
    with pytest.raises(Exception) as caught:
        snapshot_attach.attach_snapshot(None, None, "v", "u")  # type: ignore[arg-type]
    assert str(caught.value) == snapshot_attach.SNAPSHOT_NOT_AVAILABLE
