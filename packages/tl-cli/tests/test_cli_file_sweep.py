"""`tl file sweep-held` on a temporary ledger and an fs object store (P2-VP2-T22).

Held rows are made by `PendingUploads.receive` with a clock: a row received 48 hours ago is past
the 24 hour hold. Fresh rows are received first, because a receive sweeps its own account's expired
rows before it stores anything.
"""

from __future__ import annotations

import io
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow
from tl_adapters.objectstore.fs import FsObjectStore
from tl_cli.main import app
from tl_core.files.uploads import PendingUploads
from typer.testing import CliRunner
from typer.testing import Result as RunResult

runner = CliRunner()
JPEG_HEAD = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01"
NOW = datetime.now(UTC)
ROWS = text("SELECT id, object_key FROM pending_upload ORDER BY id")


def jpeg(n: int) -> bytes:
    return (JPEG_HEAD + b"%08d" % n).ljust(64, b"x")


def run(env: Mapping[str, str | None], *args: str) -> RunResult:
    return runner.invoke(app, list(args), env=env)


@pytest.fixture
def env(new_db: Callable[[], DbTarget], tmp_path: Path) -> dict[str, str]:
    env = {
        "TL_DB": str(new_db()),
        "TL_OBJECT_ROOT": str(tmp_path / "objects"),
        "TL_ENV": "dev",
    }
    assert run(env, "init").exit_code == 0
    return env


def store_of(env: dict[str, str]) -> FsObjectStore:
    return FsObjectStore(Path(env["TL_OBJECT_ROOT"]), secret=b"unused")


def receive(env: dict[str, str], body: bytes, actor: str, at: datetime) -> str:
    """Hold one upload for ``actor`` as if it arrived at ``at``; answer its id."""
    uploads = PendingUploads(store_of(env), clock=lambda: at)
    with open_uow(env["TL_DB"]) as uow:
        return uploads.receive(uow, actor=actor, project="P1", source=io.BytesIO(body)).upload_id


def held(env: dict[str, str]) -> dict[str, str]:
    with open_uow(env["TL_DB"], readonly=True) as uow:
        return {r.id: r.object_key for r in uow.conn().execute(ROWS)}


def test_expired_rows_of_every_account_are_removed(env: dict[str, str]) -> None:
    old = NOW - timedelta(hours=48)
    fresh_a = receive(env, jpeg(1), "user:a", NOW)
    expired_a = receive(env, jpeg(2), "user:a", old)
    fresh_b = receive(env, jpeg(3), "user:b", NOW)
    expired_b = receive(env, jpeg(4), "user:b", old)
    store = store_of(env)
    assert store.path_for(f"staging/p-{expired_a}").exists()
    assert store.path_for(f"staging/p-{expired_b}").exists()

    result = run(env, "file", "sweep-held")
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == ["swept 2"]
    assert set(held(env)) == {fresh_a, fresh_b}
    assert not store.path_for(f"staging/p-{expired_a}").exists()
    assert not store.path_for(f"staging/p-{expired_b}").exists()
    assert store.path_for(f"staging/p-{fresh_a}").exists()
    assert store.path_for(f"staging/p-{fresh_b}").exists()


def test_a_second_run_sweeps_nothing(env: dict[str, str]) -> None:
    receive(env, jpeg(5), "user:a", NOW - timedelta(hours=30))
    assert run(env, "file", "sweep-held").stdout.splitlines() == ["swept 1"]
    result = run(env, "file", "sweep-held")
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == ["swept 0"]


def test_an_unconfigured_store_is_an_error_and_deletes_nothing(
    env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    expired = receive(env, jpeg(6), "user:a", NOW - timedelta(hours=48))
    # Remove the two settings rather than setting them to None: the Postgres sign-in helper in
    # conftest.py patches os.environ with the env it is given, and None is not a valid value there.
    monkeypatch.delenv("TL_OBJECT_ROOT", raising=False)
    monkeypatch.delenv("TL_ENV", raising=False)
    unset = {k: v for k, v in env.items() if k not in ("TL_OBJECT_ROOT", "TL_ENV")}
    result = run(unset, "file", "sweep-held")
    assert result.exit_code == 1
    assert "error:" in result.stderr
    assert set(held(env)) == {expired}
    assert store_of(env).path_for(f"staging/p-{expired}").exists()
