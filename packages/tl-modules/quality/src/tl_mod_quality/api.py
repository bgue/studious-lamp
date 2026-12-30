"""What other modules read from the punch list and the issues: the open items raised from a record.

Imports only ``tl_core`` and this module's own names. The viewer default is the lowest clearance
(``confidentiality.LOWEST``), never the ambient viewer and never widened: a caller that reads for a
person says so. A punch item whose source the viewer may not read is hidden whole
(its subject link, ``ModuleSpec.subjects``). The hidden filter is in the query, before the
limit; an answer holds at most ``MAX_ROWS`` items, more is a ``ValueError`` with a fixed message.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Final, Literal

from sqlalchemy import Connection, bindparam, text
from tl_core import confidentiality

from tl_mod_quality.names import CATEGORIES, CLEARED, ISSUE_TABLE, OPEN, PUNCH_ITEM_TABLE

MAX_ROWS: Final = 500
MSG_TOO_MANY: Final = "more than 500 punch items: narrow the question"
MSG_CATEGORY: Final = "unknown punch category"


@dataclass(frozen=True)
class PunchRef:
    """A punch item as a reader sees it in a list."""

    id: str
    key: str
    state: str
    category: str
    due_on: str | None


def open_punch_for(
    conn: Connection,
    record_id: str,
    *,
    categories: Collection[str] | None = None,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> list[PunchRef]:
    """The punch items raised from ``record_id`` that are not final (``Open`` and ``Cleared``), by
    key. ``categories`` limits them (an unknown one is a ``ValueError``). Hidden ones are left
    out."""
    if categories is not None and set(categories) - set(CATEGORIES):
        raise ValueError(MSG_CATEGORY)
    wanted = tuple(c for c in CATEGORIES if categories is None or c in set(categories))
    if not wanted:
        return []
    visible, extra = confidentiality.not_hidden_each("r.id", viewer)
    marks = ", ".join(f":c{n}" for n in range(len(wanted)))
    statement = text(
        "SELECT t.id, r.key, COALESCE(r.status, :open) AS state, t.category, t.due_on "
        f"FROM {PUNCH_ITEM_TABLE} t JOIN cur_core_record r ON r.id = t.id "
        "WHERE t.source_id = :record AND r.voided = :no "
        f"AND COALESCE(r.status, :open) IN (:s_open, :s_cleared) AND t.category IN ({marks}) "
        f"AND {visible} ORDER BY r.key, r.id LIMIT :limit"
    )
    params = {
        "record": record_id,
        "no": False,
        "open": OPEN,
        "s_open": OPEN,
        "s_cleared": CLEARED,
        "limit": MAX_ROWS + 1,
        **{f"c{n}": c for n, c in enumerate(wanted)},
        **extra,
    }
    found = [
        PunchRef(
            id=str(row.id),
            key=str(row.key),
            state=str(row.state),
            category=str(row.category),
            due_on=None if row.due_on is None else str(row.due_on),
        )
        for row in conn.execute(statement, params)
    ]
    if len(found) > MAX_ROWS:
        raise ValueError(MSG_TOO_MANY)
    return found


#: The most record ids one statement of ``open_category_a`` names.
BATCH: Final = 200


@dataclass(frozen=True)
class OpenItem:
    id: str
    key: str
    kind: Literal["punch", "deficiency"]
    state: str


@dataclass(frozen=True)
class OpenItems:
    items: tuple[OpenItem, ...]  # by key
    #: ``False``: an item of the record was left out because the viewer may not read it.
    complete: bool


def _of_records(table: str, source: str, state: str, where: str) -> str:
    """The items of ``table`` whose ``source`` column is one of the records, or a member of one
    (a live ``belongs_to`` link of the caller's source): each in the scope of its record."""
    select = f"t.id AS id, r.key AS key, {state} AS state FROM"
    typed = f"{table} t JOIN cur_core_record r ON r.id = t.id"
    own = f"r.scope = w.scope AND r.voided = :no AND {where}"
    return (
        f"SELECT w.id AS record_id, {select} {typed} "
        f"JOIN cur_core_record w ON w.id = t.{source} WHERE t.{source} IN :records AND {own} "
        f"UNION SELECT w.id AS record_id, {select} cur_links l "
        f"JOIN {table} t ON t.{source} = l.from_id JOIN cur_core_record r ON r.id = t.id "
        "JOIN cur_core_record w ON w.id = l.to_id WHERE l.to_id IN :records "
        "AND l.relation = 'belongs_to' AND l.source = :link_source "
        f"AND l.status <> 'retracted' AND {own}"
    )


_PUNCH: Final = "t.category = 'A' AND COALESCE(r.status, :open) IN (:open, :cleared)"
_DEFICIENCY: Final = "t.issue_type = 'deficiency' AND t.category = 'A' AND t.issue_status = :open"
_CATEGORY_A: Final[tuple[tuple[Literal["punch", "deficiency"], str], ...]] = (
    ("punch", _of_records(PUNCH_ITEM_TABLE, "source_id", "COALESCE(r.status, :open)", _PUNCH)),
    ("deficiency", _of_records(ISSUE_TABLE, "subject_id", "t.issue_status", _DEFICIENCY)),
)


def open_category_a(
    conn: Connection,
    record_ids: Sequence[str],
    *,
    link_source: str,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> dict[str, OpenItems]:
    """The open category A punch items (``Open``, ``Cleared``) and deficiencies of each record and
    of its members, with an entry for every record id. Items the viewer may not read are dropped
    and make their record's answer not ``complete``. No limit on the number of items."""
    records = sorted(set(record_ids))
    params = {"no": False, "open": OPEN, "cleared": CLEARED, "link_source": link_source}
    found: list[tuple[str, OpenItem]] = []
    for kind, sql in _CATEGORY_A:
        statement = text(sql).bindparams(bindparam("records", expanding=True))
        for start in range(0, len(records), BATCH):
            chunk = {**params, "records": records[start : start + BATCH]}
            for row in conn.execute(statement, chunk):
                item = OpenItem(str(row.id), str(row.key), kind, str(row.state))
                found.append((str(row.record_id), item))
    hidden = confidentiality.hidden_among(conn, [item.id for _, item in found], viewer)
    items: dict[str, list[OpenItem]] = {record: [] for record in records}
    dropped: set[str] = set()
    for record, item in sorted(found, key=lambda pair: (pair[1].key, pair[1].id)):
        if item.id in hidden:
            dropped.add(record)
        else:
            items[record].append(item)
    return {r: OpenItems(tuple(items[r]), r not in dropped) for r in records}


__all__ = ["MAX_ROWS", "OpenItem", "OpenItems", "PunchRef", "open_category_a", "open_punch_for"]
