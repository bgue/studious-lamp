"""Read queries over links: both directions of a record's links, counts, and picker search.

Links are read from ``cur_links`` (one row per link). A record sees a link from the ``from`` end as
``out`` (the relation label) and from the ``to`` end as ``in`` (the inverse label). Plain
dictionaries and models only: clients never write SQL (brief 16, "Web readiness").
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import Connection, bindparam, text

from tl_core import confidentiality, shown_state
from tl_core.links.provider import get_vocabulary
from tl_core.services.errors import RecordNotFoundError, UnknownRelationError
from tl_core.unlisted import not_unlisted
from tl_core.uow import UnitOfWork

Direction = Literal["out", "in"]


class LinkView(BaseModel):
    """One link as seen from one record."""

    link_id: str
    direction: Direction  # out: this record is the `from` end
    relation: str  # the stored forward code, e.g. "raised_against"
    label: str  # how it reads from this record: "raised against" (out) or "has raised" (in)
    other_id: str
    other_key: str | None
    other_title: str
    other_type: str
    other_status: str | None  # workflow state of the record at the other end
    other_voided: bool
    status: str  # suggested | active | stale | broken | retracted
    pin: str | None
    note: str | None
    source: str
    confidence: float | None
    reason: str | None
    declined: bool
    verified_by: str | None
    verified_at: str | None
    created_at: str
    version: int


class LinkCounts(BaseModel):
    record_id: str
    active_out: int = 0
    active_in: int = 0
    stale: int = 0
    broken: int = 0
    suggested: int = 0

    @property
    def active(self) -> int:
        return self.active_out + self.active_in


class LinkTarget(BaseModel):
    """A record offered by the link picker."""

    id: str
    key: str | None
    type: str
    title: str
    status: str | None
    scope: str
    link_total: int  # active links in either direction, for the preview line


# The other end of a link is a record or, for a `references` link made by a feed post (P0-I6), the
# post. A post has no key, its title is the start of its body, and "voided" means retracted.
POST_TYPE = "core.ActivityPost"  # what the other end of a link made by a feed post is
_ENDS_SQL = (
    "(SELECT id, key, title, type, status, voided FROM cur_core_record "
    "UNION ALL SELECT item_id AS id, NULL AS key, "
    "CASE WHEN retracted THEN '[retracted post]' ELSE SUBSTR(summary, 1, 80) END AS title, "
    "'core.ActivityPost' AS type, NULL AS status, retracted AS voided "
    "FROM cur_feed_items WHERE item_type = 'post')"
)
_LINKS_SQL = (
    "SELECT l.link_id, l.relation, l.status, l.pin, l.note, l.source, l.confidence, l.reason, "
    "l.declined, l.verified_by, l.verified_at, l.created_at, l.version, "
    "CASE WHEN l.from_id = :id THEN 'out' ELSE 'in' END AS direction, "
    "r.id AS other_id, r.key AS other_key, r.title AS other_title, r.type AS other_type, "
    "r.status AS other_status, r.voided AS other_voided "
    f"FROM cur_links l JOIN {_ENDS_SQL} r "
    "ON r.id = CASE WHEN l.from_id = :id THEN l.to_id ELSE l.from_id END "
    "WHERE (l.from_id = :id OR l.to_id = :id)"
)


def _label(relation: str, direction: Direction) -> str:
    """The label read from one end; a code that left the vocabulary reads as its name."""
    try:
        return get_vocabulary().label(relation, direction)
    except UnknownRelationError:
        return relation.replace("_", " ")


def _like(word: str) -> str:
    """A LIKE pattern for ``word`` anywhere in a value, case-insensitive, wildcards literal."""
    escaped = word.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def links_of(
    uow: UnitOfWork,
    record_id: str,
    *,
    include_retracted: bool = False,
    now: datetime | None = None,
) -> list[LinkView]:
    """Every link of a record in both directions, each with the label as read from this record.

    Retracted links (declined suggestions included) are left out unless ``include_retracted``.
    Order: outbound before inbound, then the relation's place in the vocabulary (unknown codes
    last), then the other record's key, then ``link_id``. ``other_status`` is the shown state at
    ``now`` (``tl_core.shown_state``). Raises ``RecordNotFoundError``.
    """
    now = now or shown_state.utcnow()
    conn = uow.conn()
    exists = conn.execute(text("SELECT 1 FROM cur_core_record WHERE id = :id"), {"id": record_id})
    if exists.first() is None:
        raise RecordNotFoundError(f"no record {record_id!r}")
    confidentiality.require_visible(conn, record_id)
    sql = _LINKS_SQL if include_retracted else _LINKS_SQL + " AND l.status <> 'retracted'"
    rows = list(conn.execute(text(sql), {"id": record_id}).mappings().all())
    if any(row["other_type"] == POST_TYPE for row in rows):
        # A post at the other end must tag no hidden record (ADR-0016): the whole test, in SQL.
        record_ok, params = confidentiality.not_hidden_each("r.id")
        item_ok, item_params = confidentiality.not_hidden_item("r.id")
        sql += f" AND {record_ok} AND {item_ok}"
        rows = list(
            conn.execute(text(sql), {"id": record_id, **params, **item_params}).mappings().all()
        )
    else:  # the other ends are records: the hidden ones among the few read are left out
        hidden = confidentiality.hidden_among(conn, [row["other_id"] for row in rows])
        rows = [row for row in rows if row["other_id"] not in hidden]
    views = [
        LinkView(
            link_id=row["link_id"],
            direction=row["direction"],
            relation=row["relation"],
            label=_label(row["relation"], row["direction"]),
            other_id=row["other_id"],
            other_key=row["other_key"],
            other_title=row["other_title"],
            other_type=row["other_type"],
            other_status=row["other_status"],
            other_voided=bool(row["other_voided"]),
            status=row["status"],
            pin=row["pin"],
            note=row["note"],
            source=row["source"],
            confidence=row["confidence"],
            reason=row["reason"],
            declined=bool(row["declined"]),
            verified_by=row["verified_by"],
            verified_at=row["verified_at"],
            created_at=row["created_at"],
            version=row["version"],
        )
        for row in rows
    ]
    shown_state.apply(
        conn,
        views,
        now,
        id_of=lambda v: v.other_id,
        type_of=lambda v: v.other_type,
        put=lambda v, state: setattr(v, "other_status", state),
    )
    codes = get_vocabulary().codes()
    rank = {code: index for index, code in enumerate(codes)}
    views.sort(
        key=lambda v: (
            v.direction != "out",
            rank.get(v.relation, len(codes)),
            v.other_key or "",
            v.link_id,
        )
    )
    return views


def link_counts(uow: UnitOfWork, record_ids: Sequence[str]) -> dict[str, LinkCounts]:
    """Counts for each id (all zero for a record with no links), over the links the viewer may see.

    A link counts only when both ends are readable (ADR-0016), so the numbers are computed from
    ``cur_links`` and not read from the stored ``cur_link_counts``, which count every link.
    """
    if not record_ids:
        return {}
    found: dict[str, LinkCounts] = {rid: LinkCounts(record_id=rid) for rid in record_ids}
    sql = text(
        "SELECT l.from_id AS rid, l.from_id, l.to_id, l.status, 1 AS outbound FROM cur_links l "
        "WHERE l.from_id IN :ids "
        "UNION ALL SELECT l.to_id AS rid, l.from_id, l.to_id, l.status, 0 AS outbound "
        "FROM cur_links l WHERE l.to_id IN :ids"
    ).bindparams(bindparam("ids", expanding=True))
    conn = uow.conn()
    rows = conn.execute(sql, {"ids": list(found)}).mappings().all()
    # A link counts only when both ends are readable: the hidden ones among the ends of the
    # links read (a few) are looked up, not every hidden record of the ledger listed.
    ends = [e for row in rows for e in (row["from_id"], row["to_id"])]
    hidden = confidentiality.hidden_among(conn, ends)
    hidden |= _hidden_posts(conn, ends)
    totals: dict[str, dict[str, int]] = {}
    for row in rows:
        if row["from_id"] in hidden or row["to_id"] in hidden:
            continue
        count = totals.setdefault(
            row["rid"], {"active_out": 0, "active_in": 0, "stale": 0, "broken": 0, "suggested": 0}
        )
        if row["status"] == "active":
            count["active_out" if row["outbound"] else "active_in"] += 1
        elif row["status"] in count:
            count[row["status"]] += 1
    for rid, count in totals.items():
        found[rid] = LinkCounts(record_id=rid, **count)
    return found


def _hidden_posts(conn: Connection, ids: Sequence[str]) -> set[str]:
    """The ids among ``ids`` of posts that tag a record the viewer must not read, as ``links_of``
    leaves them out."""
    clause, params = confidentiality.not_hidden_item("i.item_id")
    if clause == "1 = 1" or not ids:
        return set()
    sql = text(
        "SELECT i.item_id FROM cur_feed_items i "
        f"WHERE i.item_type = 'post' AND i.item_id IN :post_ids AND NOT ({clause})"
    ).bindparams(bindparam("post_ids", expanding=True))
    asked = sorted(set(ids))
    hidden: set[str] = set()
    for start in range(0, len(asked), 500):  # a database takes only so many parameters
        chunk = {**params, "post_ids": asked[start : start + 500]}
        hidden.update(conn.execute(sql, chunk).scalars())
    return hidden


def search_linkable(
    uow: UnitOfWork,
    scope: str,
    query: str,
    *,
    record_type: str | None = None,
    exclude_id: str | None = None,
    limit: int = 20,
) -> list[LinkTarget]:
    """Records a user may link to from ``scope``: that scope's and the company's, never voided.

    Every word of ``query`` must occur (case-insensitive) in the key or the title; an empty query
    lists everything. Keys that start with the first word come first, then by key. Optional filters
    on ``record_type`` and ``exclude_id`` (the record being linked from).
    """
    now = shown_state.utcnow()
    words = query.split()
    params: dict[str, Any] = {"no": False, "scope": scope, "limit": limit}
    clauses = ["r.voided = :no", "r.scope IN (:scope, 'company')"]
    visible, visible_params = confidentiality.not_hidden("r.id")
    clauses.append(visible)
    params.update(visible_params)
    unlisted, unlisted_params = not_unlisted("r.type")  # a channel binding is never a target (F3)
    clauses.append(unlisted)
    params.update(unlisted_params)
    if record_type is not None:
        clauses.append("r.type = :record_type")
        params["record_type"] = record_type
    if exclude_id is not None:
        clauses.append("r.id <> :exclude_id")
        params["exclude_id"] = exclude_id
    for index, word in enumerate(words):
        clauses.append(
            f"(LOWER(COALESCE(r.key, '')) LIKE :w{index} ESCAPE '\\' "
            f"OR LOWER(r.title) LIKE :w{index} ESCAPE '\\')"
        )
        params[f"w{index}"] = _like(word)
    # The first word as a prefix pattern: _like gives "%word%", so drop the leading "%".
    params["prefix"] = _like(words[0])[1:] if words else "%"
    sql = (
        "SELECT r.id, r.key, r.type, r.title, r.status, r.scope FROM cur_core_record r "
        f"WHERE {' AND '.join(clauses)} "
        "ORDER BY CASE WHEN LOWER(COALESCE(r.key, '')) LIKE :prefix ESCAPE '\\' THEN 0 ELSE 1 END, "
        "r.key, r.id LIMIT :limit"
    )
    rows = uow.conn().execute(text(sql), params).mappings().all()
    # not the stored count, which includes links to records this reader may not read (ADR-0016)
    counts = link_counts(uow, [row["id"] for row in rows])
    targets = [LinkTarget(**dict(row), link_total=counts[row["id"]].active) for row in rows]
    shown_state.apply(
        uow.conn(),
        targets,
        now,
        id_of=lambda t: t.id,
        type_of=lambda t: t.type,
        put=lambda t, state: setattr(t, "status", state),
    )
    return targets
