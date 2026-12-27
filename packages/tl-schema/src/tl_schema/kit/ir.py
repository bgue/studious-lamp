"""What a module declares, as data (ADR-0046, docs/build-spec/module-kit.md).

``schema/modules/<m>/kit.yaml`` plus the module's LinkML classes compile to one ``KitModule``, which
is written into the module's package as ``_kit.py`` and checked in. The interpreters in
``tl_core.kit`` and the screens read this and nothing else: no YAML is read at run time.

FROZEN for the P2-KIT fanout: a change here is the orchestrator's, never a piece's (P2-KIT-K1 added
``RecordIR.export`` and ``export_word``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Scalar = str | int | float | bool | None

# --- values: where one column of a projected row comes from ---------------------------------------

#: ``payload``: a payload field. ``change``: the new half of ``changes[name] = [old, new]``.
#: ``item``: a field of the list element of an ``insert_rows``. ``position``: that element's place
#: from 1. ``const``: ``Value.const``. The rest are the event's own fields; ``recorded_at`` and
#: ``effective_at`` are the UTC text form.
Source = Literal[
    "payload",
    "change",
    "item",
    "position",
    "const",
    "stream",
    "scope",
    "actor",
    "seq",
    "event_id",
    "correlation_id",
    "recorded_at",
    "effective_at",
]
#: ``json``: canonical JSON text, ``None`` stays NULL. ``utc``: ISO text to the UTC form (a naive
#: time is refused). ``date``: the first ten characters. ``count``: the length of a list.
Convert = Literal["int", "bool", "float", "text", "json", "utc", "date", "count"]


@dataclass(frozen=True)
class Value:
    source: Source
    name: str = ""  # the field, for payload, change and item
    const: Scalar = None  # for const
    required: bool = False  # payload, change, item: a missing field raises KeyError
    default: Scalar = None  # used when the value is absent or null, before ``convert``
    convert: Convert | None = None


# --- projections: what one event does to the module's tables --------------------------------------

#: ``insert`` one row; ``update`` the row ``key`` names (missing: LookupError); ``delete_rows`` the
#: child rows ``key`` names (none is fine); ``insert_rows`` one row per element of ``rows``.
Op = Literal["insert", "update", "delete_rows", "insert_rows"]


@dataclass(frozen=True)
class RowOp:
    op: Op
    table: str
    key: tuple[tuple[str, Value], ...]  # the WHERE columns; empty for insert and insert_rows
    set: tuple[tuple[str, Value], ...] = ()
    add: tuple[tuple[str, int], ...] = ()  # update: ``column = column + n``
    keep_if_null: tuple[str, ...] = ()  # update: a NULL value leaves these columns as they are
    if_present: tuple[str, ...] = ()  # update: set these only when their field is in the payload
    rows: str = ""  # insert_rows: the payload field that holds the list


@dataclass(frozen=True)
class EventIR:
    """One event type. ``last_seq`` of every inserted or updated row and the envelope row of the
    stream (version, last_seq, updated_at) always move; they are never written in ``kit.yaml``."""

    event_type: str
    ops: tuple[RowOp, ...]
    custom: bool = False  # the module's own ``apply`` function handles it; ``ops`` is empty
    tables: tuple[str, ...] = ()  # custom: the tables that function writes (DDL and reset)
    feed_policy: str = ""  # the fixed ``feed_policy`` the engine puts in the payload; "": none


# --- reads: columns, filters, lists, the detail ---------------------------------------------------

#: ``envelope``: a ``cur_core_record`` column (``status`` reads as the state, the initial one when
#: NULL). ``typed``: a column of the record's table. ``ref_key`` / ``ref_title``: the key or title
#: of the record whose id is in ``column``; None when the viewer may not read that record.
ColumnSource = Literal["envelope", "typed", "ref_key", "ref_title"]
ColumnKind = Literal["text", "int", "decimal", "bool", "date", "datetime", "enum", "actor", "state"]


@dataclass(frozen=True)
class ColumnIR:
    name: str  # the field name in rows, exports and filters
    label: str
    source: ColumnSource
    column: str
    kind: ColumnKind = "text"


@dataclass(frozen=True)
class Term:
    """One condition on an envelope or typed column. ``today`` is the caller's date text."""

    source: Literal["envelope", "typed"]
    column: str
    op: Literal["eq", "ne", "in", "lt", "lte", "gt", "gte", "null", "not_null"]
    values: tuple[Scalar, ...] = ()
    today: bool = False  # compare with ``today`` instead of ``values``


@dataclass(frozen=True)
class FilterIR:
    """``choice``: equality with the caller's value, which must be in ``choices`` when there are
    any. ``flag``: ``terms`` apply when the caller says true. ``ref``: the caller gives the key of
    the record a ``ref_key`` column names; its one term is the typed column that holds the id."""

    name: str
    label: str
    kind: Literal["choice", "flag", "ref"]
    terms: tuple[Term, ...]  # choice, ref: exactly one ``eq`` term with no values
    choices: tuple[str, ...] = ()


@dataclass(frozen=True)
class ListIR:
    name: str  # "all" is the register itself and always exists
    label: str
    columns: tuple[str, ...]  # ColumnIR names shown on screens, in order
    drop: tuple[str, ...] = ()  # left out first on a narrow screen
    where: tuple[Term, ...] = ()  # always applied
    order: tuple[tuple[str, Literal["asc", "desc"]], ...] = (("key", "asc"),)  # then the record id


@dataclass(frozen=True)
class ChildIR:
    """Rows shown under the record: records of the module (``record``) or plain child rows."""

    name: str
    label: str
    table: str
    parent_column: str
    columns: tuple[ColumnIR, ...]
    order: tuple[str, ...]  # column names of ``table`` or, for records, ``key``
    record: str = ""  # the RecordIR name when each row is a record: it has an envelope and a class


@dataclass(frozen=True)
class Hidden:
    """Who hides the record (ADR-0016). ``own_class``: ``column`` holds the class. ``with_record``:
    hidden exactly as the record in ``column`` is. Without ``root`` that needs the type's subject
    link (a kit record with ``with_record`` gets it by itself) and a NULL column hides nothing; with
    ``root`` (an ``own_class`` record of the same module, named by a required column) it is a
    ``ChildSource`` and needs no link. ``open``:
    never hidden, and ``reason`` says why."""

    kind: Literal["own_class", "with_record", "open"]
    column: str = ""
    root: str = ""  # with_record: the RecordIR name of the ``own_class`` record
    reason: str = ""


@dataclass(frozen=True)
class RecordIR:
    name: str  # the LinkML class: "Scaffold"
    record_type: str  # "scaffold.Scaffold"
    table: str
    view: str
    noun: str
    plural: str
    hidden: Hidden
    slug: str = ""  # the register's address in every surface; empty: no register of its own
    view_word: str = ""  # required with a slug
    agent_read: bool = False  # an agent may read this register through the MCP tools
    states: tuple[str, ...] = ()  # the workflow's, in its order; empty: no workflow
    closed: tuple[str, ...] = ()  # states that take no command and no generic command
    while_open: tuple[str, ...] = ()  # generic commands it takes while not closed
    columns: tuple[ColumnIR, ...] = ()
    filters: tuple[FilterIR, ...] = ()
    lists: tuple[ListIR, ...] = ()
    detail: tuple[str, ...] = ()  # ColumnIR names of the record's page, in order
    #: (title, ColumnIR names) groups of ``detail``, in its order; empty: the page has one group
    sections: tuple[tuple[str, tuple[str, ...]], ...] = ()
    children: tuple[ChildIR, ...] = ()
    #: where the register's bulk export is offered. ``all``: every surface; ``cli``: only
    #: ``tl <module> export``; ``none``: nowhere
    export: Literal["all", "cli", "none"] = "all"
    export_word: str = ""  # the word the export needs beside ``view_word``; empty: that one only


# --- commands -------------------------------------------------------------------------------------

InputKind = Literal[
    "line", "text", "int", "decimal", "bool", "date", "datetime", "choice", "record", "json"
]


@dataclass(frozen=True)
class InputIR:
    name: str
    label: str
    kind: InputKind
    required: bool = False
    max_length: int | None = None
    pattern: str = ""
    choices: tuple[str, ...] = ()
    record_types: tuple[str, ...] = ()  # record: the types it may name; the value is a record id
    record_states: tuple[str, ...] = ()  # record: the states it must be in; empty: any
    help: str = ""


@dataclass(frozen=True)
class LinkIR:
    """A link written after a create: from the new record to the record in input ``to``."""

    relation: str
    to: str


HookName = Literal["check", "prepare", "after"]


@dataclass(frozen=True)
class CommandIR:
    name: str  # "ErectScaffold"
    kind: Literal["create", "act", "custom"]
    record: str  # RecordIR name
    word: str  # the fine access word
    label: str  # what a screen's button says
    doc: str  # the model's docstring as written; show it through ``inspect.cleandoc``
    inputs: tuple[InputIR, ...]  # without the target and ``expected_version`` of an act
    target: str = ""  # act: the input that names the record by id ("scaffold")
    states: tuple[str, ...] = ()  # act: the states it takes, in the order a refusal names them
    #: act: (state, transition) pairs, run when the record is in that state; none: no move.
    transitions: tuple[tuple[str, str], ...] = ()
    event: str = ""  # the module event it appends; empty only for custom
    payload: tuple[str, ...] = ()  # event fields copied from the inputs of the same name
    computed: tuple[str, ...] = ()  # event fields ``prepare`` must return, exactly these
    title: str = ""  # create: the input that is the record's title; empty: ``prepare`` gives it
    links: tuple[LinkIR, ...] = ()
    hooks: tuple[HookName, ...] = ()
    delegation: str = "excluded:act"  # the ADR-0029 mark: "eligible" or "excluded:<reason>"
    propose_tool: str = ""  # the MCP proposal's name; empty: an agent cannot propose it
    confirm: str = ""  # a question a screen asks first


@dataclass(frozen=True)
class KitModule:
    name: str
    projector: str  # the projector's name: what ``tl projections rebuild --only`` takes
    records: tuple[RecordIR, ...]
    events: tuple[EventIR, ...]
    commands: tuple[CommandIR, ...]

    def record(self, name: str) -> RecordIR:
        return next(r for r in self.records if r.name == name)

    def command(self, name: str) -> CommandIR:
        return next(c for c in self.commands if c.name == name)
