"""The MCP server start-up wires the snapshot attach (P2-MOD3 S2, orchestrator ruling Q1).

``build_server`` given a file service and an object store tells ``tl_mod_models.snapshot_attach``
which pair holds the held uploads; given no object store it leaves the snapshot off.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from tl_adapters.objectstore.fs import FsObjectStore
from tl_core.files.service import FileService
from tl_mod_models import snapshot_attach
from tl_testkit.mcp.mcp_harness import McpHarness


@pytest.fixture(autouse=True)
def unwired() -> Iterator[None]:
    snapshot_attach.configure(None, None)
    yield
    snapshot_attach.configure(None, None)


def wired() -> tuple[object, object] | None:
    wiring = snapshot_attach._wiring  # pyright: ignore[reportPrivateUsage]
    return None if wiring is None else (wiring.files, wiring.store)


def test_the_server_start_up_configures_the_snapshot_attach(tmp_path: Path) -> None:
    store = FsObjectStore(tmp_path / "objects", secret=b"k")
    files = FileService(store, secret=b"s")
    harness = McpHarness.build(tmp_path, object_store=store, files=files)
    try:
        assert wired() == (files, store)
    finally:
        harness.close()


def test_a_server_with_no_object_store_leaves_the_snapshot_off(tmp_path: Path) -> None:
    store = FsObjectStore(tmp_path / "objects", secret=b"k")
    harness = McpHarness.build(tmp_path, files=FileService(store, secret=b"s"))
    try:
        assert wired() is None
    finally:
        harness.close()
