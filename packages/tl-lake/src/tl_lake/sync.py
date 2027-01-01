"""``tl lake sync``: copy the ledger into the lake, incrementally by ``seq`` (brief 28.3).

One sync is one DuckLake transaction, so it is one snapshot, and the ``_tl_sync`` row that names
the snapshot is written in that same transaction. The watermark is therefore never ahead of or
behind the data: a crash anywhere before COMMIT leaves the lake exactly as it was.

Order inside the transaction:

1. create the tables on the first sync; add the columns that appeared in the ledger since (new
   promoted pset columns), which makes the affected silver table reload in full, because the
   ledger back-fills a new column without touching ``last_seq``;
2. bronze: append the events after the watermark, and fail on a gap in ``seq``;
3. silver: for every ledger row whose ``last_seq`` is after the watermark, replace the lake row;
4. write the ``_tl_sync`` row, then COMMIT.

A sync with no new event runs the same steps, with nothing to append, when step 3 has work: a record
to bring back or to remove (below). Otherwise it writes nothing.
A link of a post that tags a hidden record is hidden too, and is judged the same way.

The caller passes a ledger connection inside a read transaction that sees one consistent snapshot
(see :func:`tl_lake.source.read_snapshot`). Events and current-state rows are then from the same
instant, so silver is exactly the state at ``head`` and ``_tl_sync.last_seq`` is honest. A row with
``last_seq`` past the head means the connection is not a snapshot, and the sync refuses.

Who may be read can change without an event (ADR-0041: a stored subject is rebuilt, a module is
installed or removed), so every sync asks the whole ledger, the head moved or not: each record the
lowest reader may read and the lake lacks is copied, and each one the lake holds and that reader may
not read is removed. Nothing about the answer is kept outside the lake's tables.

Only one sync runs at a time (an exclusive file lock), so the snapshot id the row names, which is
the current snapshot plus one, is the one the commit produces. That is checked after COMMIT.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Connection, bindparam, text
from tl_core import confidentiality
from tl_core.intent import (
    Intent,
    intent_ids,
    intent_json,
    payload_ref_ids,
    redact_intent_ids,
    redacted_payload,
)
from tl_core.ledger.hashing import canonical_json
from tl_core.projection.promoted import table_columns
from tl_core.schema_provider import get_provider
from tl_schema.generators.ddl_types import column_type
from tl_schema.generators.promoted import promoted_columns

from tl_lake.config import LakeConfig
from tl_lake.doc_marts import build_document_marts
from tl_lake.duck import (
    LOCK_TIMEOUT_S,
    Duck,
    ident,
    lake_tables,
    open_lake,
    table_ref,
)
from tl_lake.errors import LakeAheadError, LakeDivergedError, LakeSyncError
from tl_lake.gold import build_gold_marts
from tl_lake.ingest import CHUNK_ROWS, delete_keys, insert_rows
from tl_lake.schema import (
    EVENTS_COLUMNS,
    EVENTS_TABLE,
    PG_TO_DUCK,
    RECORD_SOURCE,
    SILVER_TABLES,
    SYNC_COLUMNS,
    SYNC_TABLE,
    Column,
    SilverTable,
    generated_columns,
    inferred_duck_type,
    silver_columns,
)

KEY_BATCH = 500
"""How many keys go into one ``IN (...)`` query against the ledger."""


@dataclass(frozen=True)
class SyncResult:
    """What one sync did. ``snapshot_id`` is ``None`` when the lake was already up to date.

    A snapshot with no new event has ``first_seq == last_seq + 1``. ``brought_back`` counts the
    readable records the lake lacked (new ones included), ``removed`` the hidden ones it held.
    They are for the person who runs the sync; no lake table holds them.
    """

    snapshot_id: int | None
    first_seq: int | None
    last_seq: int
    events: int
    silver_rows: Mapping[str, int]
    brought_back: int = 0
    removed: int = 0

    @property
    def up_to_date(self) -> bool:
        return self.snapshot_id is None


def _pages(conn: Connection, statement: Any, size: int) -> Iterator[Sequence[Any]]:
    result = conn.execute(statement.execution_options(yield_per=size))
    try:
        yield from result.partitions(size)
    finally:
        result.close()


def _event_rows(
    conn: Connection, after: int, upto: int, size: int, seqs: Sequence[int] | None = None
) -> Iterator[Mapping[str, Any]]:
    """The events after ``after`` up to ``upto``, or those of them in ``seqs``, judged."""
    have = set(table_columns(conn, EVENTS_TABLE))  # a ledger made before ADR-0025 has no intent
    names = ", ".join(c.name if c.name in have else f"NULL AS {c.name}" for c in EVENTS_COLUMNS)
    among = "" if seqs is None else " AND seq IN :seqs"
    statement = text(
        f"SELECT {names} FROM {EVENTS_TABLE} "
        f"WHERE seq > :after AND seq <= :upto{among} ORDER BY seq"
    ).bindparams(after=after, upto=upto)
    if seqs is not None:
        statement = statement.bindparams(bindparam("seqs", value=list(seqs), expanding=True))
    for page in _pages(conn, statement, size):
        rows = [row._mapping for row in page]
        # The lake is read by every user and by agents: events of a record that is not `internal`
        # (restricted, privileged or of an unknown class) are redacted like account events
        # (ADR-0016, brief 18.10). A reclassification is applied at the next sync only.
        hidden = confidentiality.hidden_row_ids(conn, rows, confidentiality.LOWEST)
        shown = _redact_visible(conn, [r for r in rows if r["event_id"] not in hidden])
        for row in rows:
            if row["event_id"] in hidden:
                yield {**row, HIDDEN_KEY: True}
            else:
                yield shown[row["event_id"]]


def _redact_visible(
    conn: Connection, rows: Sequence[Mapping[str, Any]]
) -> dict[str, Mapping[str, Any]]:
    """The rows the lake keeps, with the references the lowest viewer may not read removed from
    the intent ("not available") and from the payload (``PAYLOAD_REFS``), like every other read."""
    parsed: dict[str, tuple[Any, Any]] = {}
    ids: set[str] = set()
    for row in rows:
        payload = row["payload"]
        data = json.loads(payload) if isinstance(payload, str) else payload
        raw = row.get("intent")
        found = Intent.model_validate_json(raw) if raw else None
        parsed[row["event_id"]] = (data, found)
        ids |= payload_ref_ids(row["stream_type"], row["event_type"], data)
        if found is not None:
            ids |= intent_ids(found)
    hidden = (
        confidentiality.hidden_among(conn, sorted(ids), confidentiality.LOWEST) if ids else set()
    )
    out: dict[str, Mapping[str, Any]] = {}
    for row in rows:
        data, found = parsed[row["event_id"]]
        if not hidden:
            out[row["event_id"]] = row
            continue
        changed: dict[str, Any] = {}
        new = redacted_payload(row["stream_type"], row["event_type"], data, hidden)
        if new is not data:
            changed["payload"] = canonical_json(new) if isinstance(row["payload"], str) else new
        if found is not None:
            changed["intent"] = intent_json(redact_intent_ids(found, hidden))
        out[row["event_id"]] = {**row, **changed} if changed else row
    return out


#: Streams whose events never reach the lake (usernames and roles of accounts, ADR-0009). The lake
#: is queryable by every user, so the row stays, for the gap-free `seq`, but says as little as a row
#: can: no stream, type, actor, payload, hash or exact time, and a constant version, so it reveals
#: neither how many accounts exist nor how many events each has (only that `seq` N was internal).
INTERNAL_STREAM_TYPES = frozenset({"core.Account"})
HIDDEN_KEY = "_confidential"  # set on an event row whose stream the lake viewer may not read
REDACTED_TYPE = "Internal." + "Redacted"
REDACTED_HASH = "redacted"


def _day(stamp: Any) -> str:
    """The day of a ledger timestamp, at midnight UTC, in the ledger's text form."""
    return str(stamp)[:10] + "T00:00:00.000000+00:00"


def _redacted(rows: Iterator[Mapping[str, Any]]) -> Iterator[Mapping[str, Any]]:
    for row in rows:
        if row["stream_type"] in INTERNAL_STREAM_TYPES or row.get(HIDDEN_KEY):
            marker = f"redacted-{row['seq']}"
            yield {
                **row,
                "event_id": marker,
                "stream_id": "internal",
                "stream_type": "internal",
                "stream_version": 1,
                "event_type": REDACTED_TYPE,
                "schema_version": 1,
                "payload": "{}",
                "actor": "internal",
                "recorded_at": _day(row["recorded_at"]),
                "effective_at": _day(row["effective_at"]),
                "correlation_id": marker,
                "causation_id": None,
                "source": "internal",
                "prev_hash": None,
                "hash": REDACTED_HASH,
                "intent": None,  # dropped where the payload is (ADR-0025 d5)
            }
        else:
            yield row


def _contiguous(
    rows: Iterator[Mapping[str, Any]], first: int, last: int
) -> Iterator[Mapping[str, Any]]:
    """Pass events through, failing on a gap or a stray seq: the ledger contract is gap-free."""
    expected = first
    for row in rows:
        if row["seq"] != expected:
            raise LakeSyncError(
                f"the ledger has a gap in seq: expected {expected}, found {row['seq']}"
            )
        expected += 1
        yield row
    if expected != last + 1:
        raise LakeSyncError(
            f"the ledger returned events up to seq {expected - 1}, but its head is {last}"
        )


@dataclass(frozen=True)
class LedgerTable:
    """A ledger table as the sync reads it: its name and its columns in table order."""

    name: str
    columns: list[str]


def _read_table(conn: Connection, name: str) -> LedgerTable:
    # Column names only: SQLAlchemy reflection fails on PostgreSQL, where the adapter returns JSON
    # as text (see tl_core.projection.promoted.table_columns).
    return LedgerTable(name, table_columns(conn, name))


def _q(conn: Connection, name: str) -> str:
    return conn.dialect.identifier_preparer.quote(name)


def _newest_seq(conn: Connection, table: LedgerTable, silver: SilverTable) -> int | None:
    """The newest event ``seq`` a ledger table names: ``last_seq``, or ``seq`` of an append-only
    table; ``None`` for a table that is empty or has no change column."""
    if silver.change == "whole":
        return None
    column = "seq" if silver.change == "seq" else "last_seq"
    row = conn.execute(text(f"SELECT MAX({column}) FROM {_q(conn, table.name)}")).scalar()
    return None if row is None else int(row)


def _changed_keys(conn: Connection, table: LedgerTable, key: str, watermark: int) -> list[str]:
    k = _q(conn, key)
    statement = text(
        f"SELECT DISTINCT {k} FROM {_q(conn, table.name)} WHERE last_seq > :w ORDER BY {k}"
    )
    return [str(v) for v in conn.execute(statement, {"w": watermark}).scalars()]


#: The columns of a silver source that name records the reader must be allowed to see.
_VISIBLE_ENDS: dict[str, tuple[str, ...]] = {
    "cur_core_record": ("id",),
    "cur_links": ("from_id", "to_id"),
    "cur_pset_values": ("record_id",),
    "cur_documents_document": ("id",),
    "cur_documents_revision": ("id", "document_id"),
    "cur_materials_movement": ("lot_id", "iwp_id", "requisition_id"),
    "cur_materials_stock": ("lot_id",),
}
#: Where a table keyed on something else than a record id finds the rows of a record that became
#: readable again: ``(column of the table, ...)`` that name records; the table's own key column
#: when it is itself a record id is added to the keys directly.
_RECORD_KEYED = frozenset({"cur_core_record", "cur_documents_document", "cur_documents_revision"})


def _hidden_ids(ledger: Connection) -> set[str]:
    """Every record the lowest reader may not read now: roots by class, children through roots."""
    sql = confidentiality.hidden_sql(confidentiality.LOWEST)
    if sql is None:
        return set()
    statement = text(f"SELECT x.id FROM cur_core_record x WHERE x.id IN ({sql})")
    params = confidentiality.params_for(sql, confidentiality.LOWEST)
    return {str(v) for v in ledger.execute(statement, params).scalars()}


def _post_guard() -> tuple[str, dict[str, Any]]:
    """``(clause, params)``: neither end of a ``cur_links`` row is a post about a record the
    lowest reader may not read: for that reader the post does not exist, nor do its links."""
    from_ok, params = confidentiality.not_hidden_item("from_id", confidentiality.LOWEST)
    to_ok, more = confidentiality.not_hidden_item("to_id", confidentiality.LOWEST)
    return f"{from_ok} AND {to_ok}", {**params, **more}


def _link_changes(
    con: Duck, ledger: Connection, tables: Mapping[str, Any]
) -> tuple[list[str], list[str]]:
    """``(back, gone)``: the ids of the links the lowest reader may read and the lake lacks, and of
    those it holds whose post became hidden. Compared as a whole: a link's own row does not change
    when its post or an end of it does (a hidden record's rows go by ``_purge_hidden``)."""
    if "links" not in tables:
        return [], []
    held = {str(r[0]) for r in con.execute(f"SELECT link_id FROM {table_ref('links')}").fetchall()}
    guard, params = _visible_guard(ledger, "cur_links")
    readable = text(f"SELECT link_id FROM cur_links WHERE {guard}").bindparams(**params)
    posts, post_params = _post_guard()
    hidden = text(f"SELECT link_id FROM cur_links WHERE NOT ({posts})").bindparams(**post_params)
    back = {str(v) for v in ledger.execute(readable).scalars()} - held
    gone = {str(v) for v in ledger.execute(hidden).scalars()} & held
    return sorted(back), sorted(gone)


def _visible_guard(conn: Connection, source: str) -> tuple[str, dict[str, Any]]:
    """``(clause, params)``: the row of ``source`` names no record the lowest reader may not read.

    Only what an `internal` reader may see goes to silver (ADR-0016): a hidden record, and a link,
    value or movement row of one, is left out. A row that was copied before it became hidden is
    deleted by the same pass (``_purge_hidden``). A NULL end names no record and is kept.
    """
    clauses: list[str] = []
    visible: dict[str, Any] = {}
    for column in _VISIBLE_ENDS.get(source, ()):
        quoted = _q(conn, column)
        clause, params = confidentiality.not_hidden(quoted, confidentiality.LOWEST)
        clauses.append(f"({quoted} IS NULL OR {clause})")
        visible.update(params)
    if source == "cur_links":
        clause, params = _post_guard()
        clauses.append(clause)
        visible.update(params)
    return " AND ".join(clauses), visible


def _silver_rows(
    conn: Connection, table: LedgerTable, key: str, keys: Sequence[Any] | None, size: int
) -> Iterator[Mapping[str, Any]]:
    """Ledger rows of ``table``: all of them (``keys`` is ``None``) or those with these keys."""
    cols = ", ".join(_q(conn, c) for c in table.columns)
    order = ", ".join(_q(conn, c) for c in (key, *(["path"] if "path" in table.columns else [])))
    base = f"SELECT {cols} FROM {_q(conn, table.name)}"
    guard, visible = _visible_guard(conn, table.name)
    if keys is None:
        where = f" WHERE {guard}" if guard else ""
        for page in _pages(
            conn, text(f"{base}{where} ORDER BY {order}").bindparams(**visible), size
        ):
            for row in page:
                yield row._mapping
        return
    extra = f" AND {guard}" if guard else ""
    statement = text(f"{base} WHERE {_q(conn, key)} IN :keys{extra} ORDER BY {order}").bindparams(
        bindparam("keys", expanding=True), **visible
    )
    for start in range(0, len(keys), KEY_BATCH):
        batch = list(keys[start : start + KEY_BATCH])
        for page in _pages(conn, statement.params(keys=batch), size):
            for row in page:
                yield row._mapping


def _extra_types(conn: Connection, table: LedgerTable, extra: list[str]) -> dict[str, str]:
    """DuckDB types for the ledger columns the generated DDL does not describe.

    These are promoted pset columns. Their type is the one the effective schema of any scope in
    the ledger gives the property (the same mapping that created the column); a column no schema
    knows any more is typed from its first non-null value, else VARCHAR.
    """
    types: dict[str, str] = {}
    if extra:
        scopes = conn.execute(text(f"SELECT DISTINCT scope FROM {_q(conn, table.name)}")).scalars()
        provider = get_provider()
        for scope in scopes:
            try:
                effective = provider.effective(str(scope))
                wanted = promoted_columns(effective)
            except Exception:  # noqa: BLE001 - a scope without a usable schema adds no types
                continue
            for column in wanted:
                types.setdefault(
                    column.name, PG_TO_DUCK[column_type(column.linkml_type, "postgres")]
                )
    for name in extra:
        if name not in types:
            quoted = _q(conn, name)
            probe = text(
                f"SELECT {quoted} FROM {_q(conn, table.name)} WHERE {quoted} IS NOT NULL LIMIT 1"
            )
            value = conn.execute(probe).scalars().first()
            types[name] = inferred_duck_type(value)
    return {name: types[name] for name in extra}


def _ensure_table(
    con: Duck, existing: Mapping[str, list[tuple[str, str]]], name: str, columns: Sequence[Column]
) -> bool:
    """Create ``name`` or add its missing columns. ``True`` when the table is new or grew."""
    have = existing.get(name)
    if have is None:
        defs = ", ".join(
            f"{ident(c.name)} {c.duck_type}{' NOT NULL' if c.not_null else ''}" for c in columns
        )
        con.execute(f"CREATE TABLE {table_ref(name)} ({defs})")
        return True
    known = {column for column, _ in have}
    new = [c for c in columns if c.name not in known]
    for column in new:
        con.execute(
            f"ALTER TABLE {table_ref(name)} ADD COLUMN {ident(column.name)} {column.duck_type}"
        )
    return bool(new)


def _current_snapshot(con: Duck) -> int:
    row = con.execute("SELECT id FROM lake.current_snapshot()").fetchone()
    assert row is not None
    return int(row[0])


def _watermark(con: Duck) -> int:
    row = con.execute(f"SELECT COALESCE(MAX(last_seq), 0) FROM {table_ref(SYNC_TABLE)}").fetchone()
    assert row is not None
    return int(row[0])


def _verify_tip(con: Duck, ledger: Connection, seq: int) -> None:
    """The newest event the lake holds in full must be the same event in the lake and the ledger.

    A redacted row has no hash to compare, so the check walks back to the newest row that is not
    redacted; with none (a lake of nothing but redacted rows) there is nothing to compare.
    """
    row = con.execute(
        f"SELECT seq, hash FROM {table_ref(EVENTS_TABLE)} "
        f"WHERE seq <= {int(seq)} AND hash <> '{REDACTED_HASH}' ORDER BY seq DESC LIMIT 1"
    ).fetchone()
    if row is None:
        held = con.execute(
            f"SELECT count(*) FROM {table_ref(EVENTS_TABLE)} WHERE seq = {int(seq)}"
        ).fetchone()
        if held is None or held[0] == 0:  # the tip is missing altogether: not the lake we built
            raise LakeDivergedError(
                f"the lake has no event at seq {seq}, where its watermark says it should. "
                "This is not the ledger the lake was built from; run `tl lake rebuild`."
            )
        return  # the lake holds nothing but redacted rows: nothing to compare
    at, theirs = int(row[0]), row[1]
    mine = ledger.execute(
        text(f"SELECT hash FROM {EVENTS_TABLE} WHERE seq = :seq"), {"seq": at}
    ).scalar()
    if mine != theirs:
        raise LakeDivergedError(
            f"the lake and the ledger disagree about the event at seq {at}: "
            f"ledger hash {mine}, lake hash {theirs}. This is not the ledger the lake was built "
            "from; run `tl lake rebuild`."
        )


def sync_lake(
    config: LakeConfig,
    ledger: Connection,
    *,
    now: Callable[[], datetime] | None = None,
    lock_timeout_s: float = LOCK_TIMEOUT_S,
    chunk: int = CHUNK_ROWS,
    rebuild: bool = False,
) -> SyncResult:
    """Bring the lake up to the ledger's head in one snapshot.

    ``ledger`` must be a connection in a read transaction that sees one consistent snapshot.
    ``rebuild=True`` first deletes the lake's catalog and data, so the sync reloads everything.
    """
    with open_lake(config, write=True, timeout_s=lock_timeout_s, wipe=rebuild) as con:
        return _sync(con, config, ledger, now or (lambda: datetime.now(UTC)), chunk)


def _sync(
    con: Duck,
    config: LakeConfig,
    ledger: Connection,
    now: Callable[[], datetime],
    chunk: int,
) -> SyncResult:
    head = int(
        ledger.execute(text(f"SELECT COALESCE(MAX(seq), 0) FROM {EVENTS_TABLE}")).scalar_one()
    )
    tables = lake_tables(con)
    watermark = _watermark(con) if SYNC_TABLE in tables else 0
    if watermark > head:
        raise LakeAheadError(
            f"the lake is at seq {watermark} but the ledger head is {head}: this is not the "
            "ledger the lake was built from; run `tl lake rebuild`."
        )
    if watermark > 0:
        _verify_tip(con, ledger, watermark)
    if head == 0:
        return SyncResult(None, None, head, 0, {})
    hidden_now = _hidden_ids(ledger)
    held = _held_records(con, tables)
    visible_again = _visible_again(ledger, hidden_now, held) if watermark > 0 else []
    removed = held & hidden_now
    links_back, links_gone = _link_changes(con, ledger, tables) if watermark > 0 else ([], [])
    if watermark == head and not any((visible_again, removed, links_back, links_gone)):
        return SyncResult(None, None, head, 0, {})

    sources = {t.source: _read_table(ledger, t.source) for t in SILVER_TABLES}
    for silver in SILVER_TABLES:
        source = sources[silver.source]
        newest = _newest_seq(ledger, source, silver)
        if newest is not None and newest > head:
            raise LakeSyncError(
                f"{source.name} has a row at seq {newest}, past the events head {head}: the "
                "ledger connection is not a consistent snapshot"
            )

    tmp = config.tmp_dir
    tmp.mkdir(parents=True, exist_ok=True)
    silver_rows: dict[str, int] = {}
    con.execute("BEGIN")
    try:
        predicted = _current_snapshot(con) + 1
        _ensure_table(con, tables, EVENTS_TABLE, EVENTS_COLUMNS)
        _ensure_table(con, tables, SYNC_TABLE, SYNC_COLUMNS)

        first = watermark + 1
        events = insert_rows(
            con,
            EVENTS_TABLE,
            EVENTS_COLUMNS,
            _contiguous(_redacted(_event_rows(ledger, watermark, head, chunk)), first, head),
            tmp,
            chunk=chunk,
        )

        # Who the lowest reader may read changes without a record's own row changing: a
        # document's class moves its revisions, and a stored subject is rebuilt (ADR-0016,
        # ADR-0041). A record that is readable now and not in the lake is copied (with its links,
        # values and events), and every record that is hidden now is deleted from every silver
        # table that holds one of its ends.
        if _had_events(ledger, [*visible_again, *links_back], watermark):
            _restore_events(con, ledger, watermark, tmp, chunk)
        record_keys = sorted(
            {*_changed_keys(ledger, sources[RECORD_SOURCE], "id", watermark), *visible_again}
        )
        again = _Again(visible_again, links_back)
        for silver in SILVER_TABLES:
            silver_rows[silver.name] = _sync_silver(
                con,
                ledger,
                silver,
                sources[silver.source],
                tables,
                watermark,
                record_keys,
                again,
                tmp,
                chunk,
            )
        _purge_hidden(con, hidden_now, links_gone, chunk)
        build_document_marts(con)
        build_gold_marts(con)

        con.execute(
            f"INSERT INTO {table_ref(SYNC_TABLE)} VALUES (?, ?, ?, ?)",
            [predicted, first, head, now().astimezone(UTC).replace(tzinfo=None)],
        )
        con.execute("COMMIT")
    except BaseException:
        try:
            con.execute("ROLLBACK")
        except Exception:  # noqa: BLE001 - the original error is the one worth reporting
            pass
        raise

    actual = _current_snapshot(con)
    if actual != predicted:
        raise LakeSyncError(
            f"the sync committed, but the committed snapshot id {actual} differs from the "
            f"{predicted} recorded in {SYNC_TABLE}: the lake may have a concurrent writer "
            "outside the lake lock. Run `tl lake rebuild --yes` if the lake looks wrong."
        )
    return SyncResult(actual, first, head, events, silver_rows, len(visible_again), len(removed))


def _held_records(con: Duck, tables: Mapping[str, Any]) -> set[str]:
    """The ids in the lake's ``cur_core_record``."""
    if RECORD_SOURCE not in tables:
        return set()
    return {str(r[0]) for r in con.execute(f"SELECT id FROM {table_ref(RECORD_SOURCE)}").fetchall()}


def _visible_again(ledger: Connection, hidden: set[str], held: set[str]) -> list[str]:
    """Records the lowest reader may read and the lake lacks.

    Nothing about a hidden record is stored in the lake (not even its id), so a record that
    becomes readable again (its document is declassified, its stored subject is rebuilt, its
    module is installed again) is found by what is missing: readable in the ledger, not in the
    lake's ``cur_core_record``. Records made since the last sync are among them.
    """
    known = {str(v) for v in ledger.execute(text("SELECT id FROM cur_core_record")).scalars()}
    return sorted(known - hidden - held)


def _had_events(ledger: Connection, record_ids: Sequence[str], watermark: int) -> bool:
    """Whether one of the records already had an event when the lake was last synced."""
    statement = text(
        f"SELECT seq FROM {EVENTS_TABLE} WHERE stream_id IN :ids AND seq <= :w LIMIT 1"
    ).bindparams(bindparam("ids", expanding=True), w=watermark)
    return any(
        ledger.execute(statement, {"ids": list(record_ids[start : start + KEY_BATCH])}).first()
        for start in range(0, len(record_ids), KEY_BATCH)
    )


def _restore_events(con: Duck, ledger: Connection, watermark: int, tmp: Path, chunk: int) -> None:
    """Copy again each redacted event up to ``watermark`` that the lowest reader may read now.

    The lake keeps only the ``seq`` of a redacted event, so every one of them is judged again. An
    event that was copied readable is never touched.
    """
    redacted = [
        int(r[0])
        for r in con.execute(
            f"SELECT seq FROM {table_ref(EVENTS_TABLE)} "
            f"WHERE event_type = ? AND seq <= ? ORDER BY seq",
            [REDACTED_TYPE, watermark],
        ).fetchall()
    ]
    for start in range(0, len(redacted), KEY_BATCH):
        batch = redacted[start : start + KEY_BATCH]
        rows = [
            row
            for row in _redacted(_event_rows(ledger, 0, watermark, chunk, batch))
            if row["event_type"] != REDACTED_TYPE
        ]
        if not rows:
            continue
        seqs = [str(row["seq"]) for row in rows]
        delete_keys(con, EVENTS_TABLE, "seq", seqs, chunk=chunk, key_type="BIGINT")
        insert_rows(con, EVENTS_TABLE, EVENTS_COLUMNS, rows, tmp, chunk=chunk)


@dataclass(frozen=True)
class _Again:
    """What is readable and was not in the lake: record ids and link ids."""

    records: list[str]
    links: list[str]


def _purge_hidden(con: Duck, hidden: set[str], links: list[str], chunk: int) -> None:
    """Delete from every silver table the rows that have a hidden record at one end, and the
    ``links`` of a hidden post."""
    if links:
        delete_keys(con, "links", "link_id", links, chunk=chunk)
    if not hidden:
        return
    for silver in SILVER_TABLES:
        for column in _VISIBLE_ENDS.get(silver.source, ()):
            delete_keys(con, silver.name, column, sorted(hidden), chunk=chunk)


def _seq_keys(
    con: Duck, ledger: Connection, silver: SilverTable, source: LedgerTable, watermark: int
) -> list[int]:
    """The ``seq`` of the rows an append-only table must copy now: those after the watermark, and
    the readable ones the lake lacks (their record was hidden when they were first met and has
    been declassified since). A row the lake holds is never copied again."""
    k = _q(ledger, silver.key)
    table = _q(ledger, source.name)
    new = [
        int(v)
        for v in ledger.execute(
            text(f"SELECT {k} FROM {table} WHERE {k} > :w ORDER BY {k}"), {"w": watermark}
        ).scalars()
    ]
    guard, params = _visible_guard(ledger, source.name)
    if not guard:
        return new
    statement = text(f"SELECT {k} FROM {table} WHERE {k} <= :w AND {guard} ORDER BY {k}")
    readable = {
        int(v) for v in ledger.execute(statement.bindparams(**params), {"w": watermark}).scalars()
    }
    held = {
        int(r[0])
        for r in con.execute(
            f"SELECT {ident(silver.key)} FROM {table_ref(silver.name)} "
            f"WHERE {ident(silver.key)} <= {int(watermark)}"
        ).fetchall()
    }
    return sorted({*new, *(readable - held)})


def _sync_silver(
    con: Duck,
    ledger: Connection,
    silver: SilverTable,
    source: LedgerTable,
    existing: Mapping[str, list[tuple[str, str]]],
    watermark: int,
    record_keys: list[str],
    again: _Again,
    tmp: Path,
    chunk: int,
) -> int:
    generated = {c.name for c in generated_columns(silver.source)}
    extra = [c for c in source.columns if c not in generated]
    columns = silver_columns(silver, source.columns, _extra_types(ledger, source, extra))
    reload_all = _ensure_table(con, existing, silver.name, columns) or watermark == 0
    keys: list[Any] | None
    if reload_all or silver.change == "whole":
        if silver.name in existing:
            con.execute(f"DELETE FROM {table_ref(silver.name)}")
        keys = None
    elif silver.change == "seq":
        keys = _seq_keys(con, ledger, silver, source, watermark)
        if not keys:
            return 0
    else:
        if silver.driver is None:
            keys = _changed_keys(ledger, source, silver.key, watermark)
            if silver.source in _RECORD_KEYED:
                keys = sorted({*keys, *again.records})
            elif silver.source == "cur_links":
                keys = sorted({*keys, *again.links})
        else:
            keys = record_keys
        if not keys:
            return 0
        delete_keys(con, silver.name, silver.key, keys, chunk=chunk)
    return insert_rows(
        con,
        silver.name,
        columns,
        _silver_rows(ledger, source, silver.key, keys, chunk),
        tmp,
        chunk=chunk,
    )
