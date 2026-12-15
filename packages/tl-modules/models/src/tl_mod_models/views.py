"""The module's read function: models, their revisions and scopes, as a viewer reads them.

Every read takes the viewer (default ``LOWEST``) and filters with ``confidentiality.not_hidden``:
a hidden record is absent from a list and ``None`` from a ``get_*``, with the same counts and
texts as one that never existed. A scope of a retired model answers as retired. Nothing here
resolves or fetches an external address; the address is a text of the record, for display only.

Paging is a keyset on ``(created_at, id)``: ``after`` is the id of the last row of the previous
page. The viewer filter and the keyset are in the WHERE, before the ``LIMIT``; an ``after`` that is
hidden, unknown or of another project answers an empty page, the same for all three. No list has a
total: a count taken before the filter would tell a reader what it hides.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Connection, bindparam, text
from tl_core import confidentiality
from tl_core.confidentiality import LOWEST, Viewer

from tl_mod_models.names import MODEL_TABLE, REVISION_TABLE, SCOPE_TABLE, VIEWPOINT_TABLE
from tl_mod_models.notice import EXTERNAL_NOTICE, notice_for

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
    #: The current address of an external model (display only); ``None`` for a stored one.
    locator: str | None = None

    @property
    def notice(self) -> str | None:
        return notice_for(self.storage)


@dataclass(frozen=True)
class RevisionRow:
    """An address of an external model: a revision exists for an external model only."""

    id: str
    model_id: str
    seq: int
    locator: str
    note: str | None
    recorded_by: str

    @property
    def notice(self) -> str:
        return EXTERNAL_NOTICE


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

    @property
    def notice(self) -> str | None:
        return notice_for(self.storage)


@dataclass(frozen=True)
class ViewpointRow:
    """One saved view; ``storage`` is the storage of its model."""

    id: str
    model_id: str
    revision_id: str | None
    model_scope_id: str | None
    guid: str | None
    fragment: str | None
    viewpoint: str
    title: str
    storage: str
    recorded_by: str

    @property
    def notice(self) -> str | None:
        return notice_for(self.storage)


def _s(value: Any) -> str | None:
    return None if value is None else str(value)


def _cap(limit: int) -> int:
    return max(0, min(int(limit), LIMIT))


def _page(
    conn: Connection,
    scope: str,
    table: str,
    after: str | None,
    viewer: Viewer,
    key: str,
) -> tuple[str, dict[str, Any]] | None:
    """The keyset condition after the row ``after`` (rows of ``key`` ids), or ``None`` for an
    empty page: ``after`` must be a row of this project the viewer may read."""
    if after is None:
        return "1 = 1", {}
    visible, extra = confidentiality.not_hidden("a.id", viewer)
    found = (
        conn.execute(
            text(
                f"SELECT r.created_at FROM {table} a JOIN cur_core_record r ON r.id = a.id "
                f"WHERE a.id = :after_id AND r.scope = :scope AND r.voided = :no AND {visible}"
            ),
            {"after_id": after, "scope": scope, "no": False, **extra},
        )
        .mappings()
        .first()
    )
    if found is None:
        return None
    clause = f"(r.created_at > :after_at OR (r.created_at = :after_at AND {key} > :after_id))"
    return clause, {"after_at": found["created_at"], "after_id": after}


def _model_sql(where: str, scope_ok: str) -> str:
    """``scope_ok`` keeps the count of scopes to the ones the viewer may read (a scope may be
    hidden with a document of its own under a model that is not)."""
    return (
        "SELECT m.id, r.title, m.storage, m.document_id, m.lifecycle, m.registered_by, "
        "r.created_at, m.retired_by, m.retire_reason, "
        f"(SELECT COUNT(*) FROM {REVISION_TABLE} x WHERE x.model_id = m.id) AS revisions, "
        f"(SELECT COUNT(*) FROM {SCOPE_TABLE} y WHERE y.model_id = m.id AND {scope_ok}) AS scopes, "
        f"(SELECT z.locator FROM {REVISION_TABLE} z WHERE z.model_id = m.id "
        "ORDER BY z.seq DESC LIMIT 1) AS locator "
        f"FROM {MODEL_TABLE} m JOIN cur_core_record r ON r.id = m.id "
        f"WHERE r.scope = :scope AND r.voided = :no AND {where} "
        "ORDER BY r.created_at, m.id LIMIT :limit"
    )


def _model_row(raw: Any) -> ModelRow:
    external = notice_for(str(raw["storage"])) is not None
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
        locator=_s(raw["locator"]) if external else None,
    )


def list_models(
    conn: Connection,
    scope: str,
    *,
    viewer: Viewer = LOWEST,
    status: str | None = None,
    storage: str | None = None,
    limit: int = LIMIT,
    after: str | None = None,
) -> list[ModelRow]:
    """The models of a project the viewer may read, oldest first, one page of at most 200.

    ``status`` is the lifecycle (``active`` or ``retired``); ``after`` is the id of the last row
    of the previous page.
    """
    visible, extra = confidentiality.not_hidden("m.id", viewer)
    scope_ok, more = confidentiality.not_hidden_each("y.id", viewer)
    keyset = _page(conn, scope, MODEL_TABLE, after, viewer, "m.id")
    if keyset is None:
        return []
    where, params = visible, {"scope": scope, "no": False, "limit": _cap(limit), **extra, **more}
    where += f" AND {keyset[0]}"
    params.update(keyset[1])
    if status is not None:
        where += " AND m.lifecycle = :status"
        params["status"] = status
    if storage is not None:
        where += " AND m.storage = :storage"
        params["storage"] = storage
    return [
        _model_row(raw)
        for raw in conn.execute(text(_model_sql(where, scope_ok)), params).mappings()
    ]


def get_model(
    conn: Connection, scope: str, model_id: str, *, viewer: Viewer = LOWEST
) -> ModelRow | None:
    """One model, or ``None`` when it is absent, hidden or of another project."""
    visible, extra = confidentiality.not_hidden("m.id", viewer)
    scope_ok, more = confidentiality.not_hidden_each("y.id", viewer)
    statement = text(_model_sql(f"m.id = :id AND {visible}", scope_ok))
    params = {"scope": scope, "no": False, "id": model_id, "limit": 1, **extra, **more}
    raw = conn.execute(statement, params).mappings().first()
    return None if raw is None else _model_row(raw)


def get_models(
    conn: Connection, scope: str, ids: Iterable[str], *, viewer: Viewer = LOWEST
) -> dict[str, ModelRow]:
    """The models among ``ids`` the viewer may read, by id, in one statement; one that is absent,
    hidden or of another project is not in the answer (the same for all three). No ids, no read."""
    wanted = sorted({i for i in ids if isinstance(i, str) and i})
    if not wanted:
        return {}
    visible, extra = confidentiality.not_hidden("m.id", viewer)
    scope_ok, more = confidentiality.not_hidden_each("y.id", viewer)
    statement = text(_model_sql(f"m.id IN :ids AND {visible}", scope_ok)).bindparams(
        bindparam("ids", expanding=True)
    )
    params = {"scope": scope, "no": False, "ids": wanted, "limit": len(wanted), **extra, **more}
    rows = conn.execute(statement, params).mappings()
    return {row.id: row for row in map(_model_row, rows)}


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
        "ORDER BY r.created_at, s.id LIMIT :limit"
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
    conn: Connection,
    scope: str,
    model_id: str | None = None,
    *,
    viewer: Viewer = LOWEST,
    limit: int = LIMIT,
    after: str | None = None,
) -> list[ScopeRow]:
    """The scopes the viewer may read (of one model when given), oldest first, one page of at most
    200; ``after`` is the id of the last scope of the previous page."""
    visible, extra = confidentiality.not_hidden("s.id", viewer)
    keyset = _page(conn, scope, SCOPE_TABLE, after, viewer, "s.id")
    if keyset is None:
        return []
    where = f"{visible} AND {keyset[0]}"
    params: dict[str, Any] = {
        "scope": scope,
        "no": False,
        "limit": _cap(limit),
        **extra,
        **keyset[1],
    }
    if model_id is not None:
        where += " AND s.model_id = :m"
        params["m"] = model_id
    return [_scope_row(raw) for raw in conn.execute(text(_scope_sql(where)), params).mappings()]


def get_scope(
    conn: Connection, scope: str, scope_id: str, *, viewer: Viewer = LOWEST
) -> ScopeRow | None:
    """One scope, or ``None`` when it is absent, hidden or of another project."""
    visible, extra = confidentiality.not_hidden("s.id", viewer)
    statement = text(_scope_sql(f"s.id = :id AND {visible}"))
    raw = (
        conn.execute(statement, {"scope": scope, "no": False, "id": scope_id, "limit": 1, **extra})
        .mappings()
        .first()
    )
    return None if raw is None else _scope_row(raw)


def get_scopes(
    conn: Connection, scope: str, ids: Iterable[str], *, viewer: Viewer = LOWEST
) -> dict[str, ScopeRow]:
    """The scopes among ``ids`` the viewer may read, by id, in one statement; one that is absent,
    hidden or of another project is not in the answer (the same for all three). No ids, no read."""
    wanted = sorted({i for i in ids if isinstance(i, str) and i})
    if not wanted:
        return {}
    visible, extra = confidentiality.not_hidden("s.id", viewer)
    statement = text(_scope_sql(f"s.id IN :ids AND {visible}")).bindparams(
        bindparam("ids", expanding=True)
    )
    params = {"scope": scope, "no": False, "ids": wanted, "limit": len(wanted), **extra}
    return {row.id: row for row in map(_scope_row, conn.execute(statement, params).mappings())}


def get_viewpoint(
    conn: Connection, scope: str, viewpoint_id: str, *, viewer: Viewer = LOWEST
) -> ViewpointRow | None:
    """One viewpoint, or ``None`` when it is absent, hidden (with its model, its model's document
    or its scope's own document) or of another project."""
    visible, extra = confidentiality.not_hidden("v.id", viewer)
    statement = text(
        "SELECT v.id, v.model_id, v.revision_id, v.model_scope_id, v.guid, v.fragment, "
        "v.viewpoint, r.title, m.storage, v.created_by "
        f"FROM {VIEWPOINT_TABLE} v JOIN {MODEL_TABLE} m ON m.id = v.model_id "
        "JOIN cur_core_record r ON r.id = v.id "
        f"WHERE v.id = :id AND r.scope = :scope AND r.voided = :no AND {visible}"
    )
    raw = (
        conn.execute(statement, {"id": viewpoint_id, "scope": scope, "no": False, **extra})
        .mappings()
        .first()
    )
    if raw is None:
        return None
    return ViewpointRow(
        id=str(raw["id"]),
        model_id=str(raw["model_id"]),
        revision_id=_s(raw["revision_id"]),
        model_scope_id=_s(raw["model_scope_id"]),
        guid=_s(raw["guid"]),
        fragment=_s(raw["fragment"]),
        viewpoint=str(raw["viewpoint"]),
        title=str(raw["title"]),
        storage=str(raw["storage"]),
        recorded_by=str(raw["created_by"]),
    )
