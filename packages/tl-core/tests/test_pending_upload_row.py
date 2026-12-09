"""The pending-upload table (P2-VP2 S6): its generated DDL and constraints; no code reads it."""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_schema import generated
from tl_schema.ddl_loader import statements
from tl_schema.generated.models import PendingUpload, UploadKind
from tl_schema.generators.ddl_types import Dialect

DDL = Path(generated.__file__).parent / "ddl"
COLUMNS = [
    "id",
    "project_id",
    "account_id",
    "content_sha256",
    "size_bytes",
    "media_type",
    "object_key",
    "kind",
    "received_at",
]
SHA = "a" * 64


def row(n: int, **over: object) -> dict[str, object]:
    fields: dict[str, object] = {
        "id": f"01J9Z6Q4W3X2Y1V0T9S8R7Q6{n:02d}",
        "project_id": "project:P1",
        "account_id": "user:alice",
        "content_sha256": SHA,
        "size_bytes": 12,
        "media_type": "image/jpeg",
        "object_key": "objects/aa/" + SHA,
        "kind": "photo",
        "received_at": "2026-12-09T10:00:00.000000Z",
    }
    fields.update(over)
    return fields


INSERT = text(
    "INSERT INTO pending_upload (id, project_id, account_id, content_sha256, size_bytes, "
    "media_type, object_key, kind, received_at) VALUES (:id, :project_id, :account_id, "
    ":content_sha256, :size_bytes, :media_type, :object_key, :kind, :received_at)"
)


@pytest.mark.parametrize("dialect", ["sqlite", "postgres"])
def test_the_generated_ddl_has_the_nine_columns_and_the_three_indexes(dialect: str) -> None:
    sql = (DDL / dialect / "pending_upload.sql").read_text(encoding="utf-8")
    body = sql.split("(", 1)[1].split(");", 1)[0]
    assert [line.split()[0] for line in body.strip().splitlines()] == COLUMNS
    indexes = re.findall(
        r"CREATE (UNIQUE )?INDEX IF NOT EXISTS (\w+) ON pending_upload \(([^)]*)\)", sql
    )
    assert sorted(indexes) == [
        ("", "ix_pending_upload_account_id", "account_id"),
        ("", "ix_pending_upload_received_at", "received_at"),
        (
            "UNIQUE ",
            "ux_pending_upload_account_project_sha",
            "account_id, project_id, content_sha256",
        ),
    ]


def with_table(new_db: Callable[[], DbTarget], dialect: Dialect) -> DbTarget:
    """A fresh database with the generated DDL of the table applied directly."""
    db = new_db()
    create_schema(db)
    with open_uow(db) as uow:
        for statement in statements("pending_upload", dialect):
            uow.conn().execute(text(statement))
    return db


def test_the_table_is_made_by_the_normal_bootstrap(new_db: Callable[[], DbTarget]) -> None:
    db = new_db()
    create_schema(db)  # nothing else: no table is applied by hand here
    with open_uow(db) as uow:
        uow.conn().execute(INSERT, row(1))
    with open_uow(db, readonly=True) as uow:
        found = uow.conn().execute(text("SELECT kind, content_sha256 FROM pending_upload")).all()
    assert [tuple(r) for r in found] == [("photo", SHA)]


def test_the_unique_index_refuses_a_repeat_for_the_same_account_and_project(
    new_db: Callable[[], DbTarget], dialect: str
) -> None:
    db = with_table(new_db, cast(Dialect, dialect))
    with open_uow(db) as uow:
        uow.conn().execute(INSERT, row(1))
    with pytest.raises(IntegrityError), open_uow(db) as uow:
        uow.conn().execute(INSERT, row(2))
    with open_uow(db) as uow:  # the same bytes for another account or another project is fine
        uow.conn().execute(INSERT, row(3, account_id="user:bob"))
        uow.conn().execute(INSERT, row(4, project_id="project:P2"))
    with open_uow(db, readonly=True) as uow:
        assert uow.conn().execute(text("SELECT COUNT(*) FROM pending_upload")).scalar_one() == 3


def test_kind_is_photo_or_snapshot_and_the_hash_is_64_lower_case_hex() -> None:
    # The generated DDL carries no CHECK for an enum (like every other table): the enum and the
    # pattern are the generated model's, which the upload route will validate with.
    assert [k.value for k in UploadKind] == ["photo", "snapshot"]
    assert PendingUpload.model_validate(row(1, kind="snapshot")).kind == UploadKind.snapshot
    for bad in (row(1, kind="video"), row(1, content_sha256="A" * 64), row(1, content_sha256="ab")):
        with pytest.raises(ValidationError):
            PendingUpload.model_validate(bad)
