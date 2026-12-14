"""The CLI's ``configure_files`` wires the snapshot attach (P2-MOD3 S2, orchestrator ruling Q1).

A command that reads or writes files calls ``configure_files`` first; it tells the derivation
module and ``tl_mod_models.snapshot_attach`` the one file service and the one object store of the
process, so a command of the models module that names a snapshot attaches it.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from tl_cli.derive_support import configure_files, file_service
from tl_mod_documents.derivation import store
from tl_mod_models import snapshot_attach


@pytest.fixture(autouse=True)
def unwired() -> Iterator[None]:
    snapshot_attach.configure(None, None)
    with store.use_files(None):
        yield
    snapshot_attach.configure(None, None)


def test_configure_files_wires_the_snapshot_attach_with_the_process_object_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TL_OBJECT_ROOT", str(tmp_path / "objects"))
    assert snapshot_attach._wiring is None  # pyright: ignore[reportPrivateUsage]
    service = configure_files()
    wiring = snapshot_attach._wiring  # pyright: ignore[reportPrivateUsage]
    assert wiring is not None and wiring.files is service
    assert wiring.store is service._store  # pyright: ignore[reportPrivateUsage]
    assert store.configured() is service  # and the derivation module is still wired


def test_file_service_alone_wires_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TL_OBJECT_ROOT", str(tmp_path / "objects"))
    file_service()
    assert snapshot_attach._wiring is None  # pyright: ignore[reportPrivateUsage]
