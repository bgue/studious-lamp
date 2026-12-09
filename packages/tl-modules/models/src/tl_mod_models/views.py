"""The module's read function: models, their revisions and scopes, as a viewer reads them.

Every read takes the viewer (default ``LOWEST``) and filters with ``confidentiality.not_hidden``:
a hidden record is absent from a list and ``None`` from a ``get_*``, with the same counts and
texts as one that never existed. A scope of a retired model answers as retired. Nothing here
resolves or fetches an external address; the address is a text of the record.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.confidentiality import LOWEST, Viewer

from tl_mod_models.names import MODEL_TABLE, REVISION_TABLE, SCOPE_TABLE

#: The most rows one listing returns.
LIMIT = 200


@dataclass(frozen=True)
class ModelRow:
    id: str
    title: str
    storage: str
    document_id: str | None
    lifecycle: str
    registered_by: str
    registered_at: str
    revisions: int
    scopes: int
    retired_by: str | None = None
    retire_reason: str | None = None


@dataclass(frozen=True)
class RevisionRow:
    id: str
    model_id: str
    seq: int
    locator: str
    note: str | None
    recorded_by: str


@dataclass(frozen=True)
class ScopeRow:
    id: str
    model_id: str
    title: str
    storage: str
    document_id: str | None
    locator: str | None
    link_id: str | None
    lifecycle: str
    added_by: str
    retire_reason: str | None = None


def _s(value: Any) -> str | None:
    return None if value is None else str(value)


def _model_sql(where: str, scope_ok: str) -> str:
    """``scope_ok`` keeps the count of scopes to the ones the viewer may read (a scope may be
    hidden with a document of its own under a model that is not)."""
    return (
        "SELECT m.id, r.title, m.storage, m.document_id, m.lifecycle, m.registered_by, "
        "r.created_at, m.retired_by, m.retire_reason, "
        f"(SELECT COUNT(*) FROM {REVISION_TABLE} x WHERE x.model_id = m.id) AS revisions, "
        f"(SELECT COUNT(*) FROM {SCOPE_TABLE} y WHERE y.model_id = m.id AND {scope_ok}) AS scopes "
        f"FROM {MODEL_TABLE} m JOIN cur_core_record r ON r.id = m.id "
        f"WHERE r.scope = :scope AND r.voided = :no AND {where} "
        f"ORDER BY r.created_at, m.id LIMIT {LIMIT}"
    )


def _model_row(raw: Any) -> ModelRow:
    return ModelRow(
        id=str(raw["id"]),
        title=str(raw["title"]),
        storage=str(raw["storage"]),
        document_id=_s(raw["document_id"]),
        lifecycle=str(raw["lifecycle"]),
        registered_by=str(raw["registered_by"]),
        registered_at=str(raw["created_at"]),
        revisions=int(raw["revisions"]),
        scopes=int(raw["scopes"]),
        retired_by=_s(raw["retired_by"]),
        retire_reason=_s(raw["retire_reason"]),
    )


def list_models(conn: Connection, scope: str, *, viewer: Viewer = LOWEST) -> list[ModelRow]:
    """The models of a project the viewer may read, oldest first, at most 200."""
    visible, extra = confidentiality.not_hidden("m.id", viewer)
    scope_ok, more = confidentiality.not_hidden_each("y.id", viewer)
    rows = conn.execute(
        text(_model_sql(visible, scope_ok)), {"scope": scope, "no": False, **extra, **more}
    ).mappings()
    return [_model_row(raw) for raw in rows]


def get_model(
    conn: Connection, scope: str, model_id: str, *, viewer: Viewer = LOWEST
) -> ModelRow | None:
    """One model, or ``None`` when it is absent, hidden or of another project."""
    visible, extra = confidentiality.not_hidden("m.id", viewer)
    scope_ok, more = confidentiality.not_hidden_each("y.id", viewer)
    statement = text(_model_sql(f"m.id = :id AND {visible}", scope_ok))
    raw = (
        conn.execute(statement, {"scope": scope, "no": False, "id": model_id, **extra, **more})
        .mappings()
        .first()
    )
    return None if raw is None else _model_row(raw)


def revisions_of(
    conn: Connection, scope: str, model_id: str, *, viewer: Viewer = LOWEST
) -> list[RevisionRow]:
    """The addresses an external model has had, oldest first; a hidden model has none."""
    visible, extra = confidentiality.not_hidden("v.id", viewer)
    statement = text(
        "SELECT v.id, v.model_id, v.seq, v.locator, v.note, v.recorded_by "
        f"FROM {REVISION_TABLE} v JOIN cur_core_record r ON r.id = v.id "
        f"WHERE v.model_id = :m AND r.scope = :scope AND r.voided = :no AND {visible} "
        "ORDER BY v.seq"
    )
    rows = conn.execute(statement, {"m": model_id, "scope": scope, "no": False, **extra}).mappings()
    return [
        RevisionRow(
            str(raw["id"]),
            str(raw["model_id"]),
            int(raw["seq"]),
            str(raw["locator"]),
            _s(raw["note"]),
            str(raw["recorded_by"]),
        )
        for raw in rows
    ]


def _scope_sql(where: str) -> str:
    return (
        "SELECT s.id, s.model_id, r.title, s.storage, s.document_id, s.locator, s.link_id, "
        "CASE WHEN s.lifecycle = 'retired' OR m.lifecycle = 'retired' THEN 'retired' "
        "ELSE 'active' END AS lifecycle, s.added_by, s.retire_reason "
        f"FROM {SCOPE_TABLE} s JOIN {MODEL_TABLE} m ON m.id = s.model_id "
        "JOIN cur_core_record r ON r.id = s.id "
        f"WHERE r.scope = :scope AND r.voided = :no AND {where} "
        f"ORDER BY r.created_at, s.id LIMIT {LIMIT}"
    )


def _scope_row(raw: Any) -> ScopeRow:
    return ScopeRow(
        id=str(raw["id"]),
        model_id=str(raw["model_id"]),
        title=str(raw["title"]),
        storage=str(raw["storage"]),
        document_id=_s(raw["document_id"]),
        locator=_s(raw["locator"]),
        link_id=_s(raw["link_id"]),
        lifecycle=str(raw["lifecycle"]),
        added_by=str(raw["added_by"]),
        retire_reason=_s(raw["retire_reason"]),
    )


def list_scopes(
    conn: Connection, scope: str, model_id: str | None = None, *, viewer: Viewer = LOWEST
) -> list[ScopeRow]:
    """The scopes the viewer may read (of one model when given), oldest first, at most 200."""
    visible, extra = confidentiality.not_hidden("s.id", viewer)
    where = f"s.model_id = :m AND {visible}" if model_id is not None else visible
    params: dict[str, Any] = {"scope": scope, "no": False, **extra}
    if model_id is not None:
        params["m"] = model_id
    return [_scope_row(raw) for raw in conn.execute(text(_scope_sql(where)), params).mappings()]


def get_scope(
    conn: Connection, scope: str, scope_id: str, *, viewer: Viewer = LOWEST
) -> ScopeRow | None:
    """One scope, or ``None`` when it is absent, hidden or of another project."""
    visible, extra = confidentiality.not_hidden("s.id", viewer)
    statement = text(_scope_sql(f"s.id = :id AND {visible}"))
    raw = (
        conn.execute(statement, {"scope": scope, "no": False, "id": scope_id, **extra})
        .mappings()
        .first()
    )
    return None if raw is None else _scope_row(raw)
