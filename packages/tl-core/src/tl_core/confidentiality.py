"""Confidentiality: who may read a record of which class (ADR-0016).

A module declares what it makes confidential (``ModuleSpec.confidential``). This file turns those
declarations into one SQL fragment that lists the records a viewer must not see, and into the small
helpers every read path uses. The rules, in short:

* classes are ``internal`` < ``restricted`` < ``privileged``; any other value is **hidden from
  everyone** and so is a confidential record that has no row in its module table;
* a record that is about another record (its subject) is hidden with it. The subject is read from
  ``cur_core_subject``, one row per record (ADR-0041, ``tl_core.projection.subject``), followed
  ``_HOPS`` times by primary key; a constraint is followed to its subject first. A record with a
  record on the way that has **no stored row**, the one that ends the chain included, is hidden from
  everyone, administrators and named accounts included (the ``system`` viewer reads everything). So
  is a constraint with no row in ``cur_core_constraint``. Only a constraint's own row in
  ``cur_core_subject`` is not looked up: its subject is read from ``cur_core_constraint``;
* an agent reads ``internal``; a person reads ``internal``; a document controller or an admin also
  reads ``restricted``; ``privileged`` is read only by the accounts named in the module's clearance
  table (an admin is not special) and never by an agent;
* the viewer is held in a context variable whose default is the **lowest** clearance, so code that
  forgets to set it hides too much, never too little. The faces set it from the authenticated
  principal (``use_viewer(viewer_for(principal))``); code that must see everything (projectors,
  rebuilds, the derivation worker) does not use the filtered reads or runs under ``system_view()``.

``not_hidden(column)`` gives ``(sql, params)`` for a ``WHERE`` clause; ``is_hidden`` and
``require_visible`` answer for one record; ``hidden_among`` filters a small list in Python.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Generator, Iterable, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar, Token
from dataclasses import dataclass, replace
from typing import Any, Final

from sqlalchemy import Connection, bindparam, text

from tl_core.auth.types import Principal
from tl_core.ledger import Event
from tl_core.modules import (
    ChildSource,
    ConfidentialSource,
    SubjectLink,
    confidential_sources,
    is_module_record_type,
    load_modules,
)
from tl_core.services.errors import RecordNotFoundError

INTERNAL: Final = "internal"
RESTRICTED: Final = "restricted"
PRIVILEGED: Final = "privileged"
#: The classes, least strict first.
CLASSES: Final = (INTERNAL, RESTRICTED, PRIVILEGED)
#: The clearance level that reads each class that has one (``privileged`` has none: it is named).
_LEVELS: Final = {INTERNAL: 0, RESTRICTED: 1}
ACCOUNT_PARAM: Final = "_cf_acct"
#: The bind parameter that carries the viewer's actor for the author-only draft rule.
ACTOR_PARAM: Final = "_cf_actor"


@dataclass(frozen=True)
class Viewer:
    """Who is reading. ``level`` is 0 (internal) or 1 (restricted); ``account`` is the name a
    clearance row can carry, empty for a viewer that can never be named (an agent, the default)."""

    actor: str = ""
    level: int = 0
    account: str = ""
    system: bool = False


#: The viewer when nobody set one: reads ``internal`` only, can never be named.
LOWEST: Final = Viewer()
_SYSTEM: Final = Viewer(actor="system", level=1, account="", system=True)

_VIEWER: ContextVar[Viewer] = ContextVar("tl_viewer", default=LOWEST)


def viewer_for(principal: Principal) -> Viewer:
    """The viewer a principal is: agents read ``internal``; a document controller or admin reads
    ``restricted``; only a person or a simulated person can be named on a privileged item."""
    agent = principal.kind == "agent"
    return Viewer(
        actor=principal.actor,
        level=1 if principal.is_controller else 0,
        account="" if agent else principal.actor,
    )


def current_viewer() -> Viewer:
    return _VIEWER.get()


@contextmanager
def use_viewer(viewer: Viewer) -> Generator[None]:
    """Read as ``viewer`` inside the block. A system viewer is refused: use ``system_view``."""
    if viewer.system:
        raise ValueError("use system_view() to read without filters")
    token = _VIEWER.set(viewer)
    try:
        yield
    finally:
        _VIEWER.reset(token)


def set_viewer(viewer: Viewer) -> Token[Viewer]:
    """Read as ``viewer`` until ``reset_viewer``; for a process that reads for one person (the CLI).

    Prefer ``use_viewer``; this exists for entry points that cannot wrap the whole command in a
    ``with`` block. A system viewer is refused.
    """
    if viewer.system:
        raise ValueError("use system_view() to read without filters")
    return _VIEWER.set(viewer)


def reset_viewer(token: Token[Viewer]) -> None:
    _VIEWER.reset(token)


@contextmanager
def system_view() -> Generator[None]:
    """Read everything inside the block. Jobs and operator tools only; a test lists the callers."""
    token = _VIEWER.set(_SYSTEM)
    try:
        yield
    finally:
        _VIEWER.reset(token)


def _types(types: Iterable[str]) -> str:
    return ", ".join(f"'{t}'" for t in sorted(types))  # names were checked by ConfidentialSource


def _allowed(source: ConfidentialSource, viewer: Viewer) -> str:
    null = source.null_class or ""
    cls = f"COALESCE(s.{source.class_column}, '{null}')"
    classes = ", ".join(f"'{c}'" for c in sorted(_LEVELS) if _LEVELS[c] <= viewer.level)
    clause = f"{cls} IN ({classes})"
    if source.clearance_table is not None and viewer.account:
        clause += (
            f" OR ({cls} = '{PRIVILEGED}' AND EXISTS (SELECT 1 FROM {source.clearance_table} c "
            f"WHERE c.{source.clearance_record_column} = s.{source.id_column} "
            f"AND c.{source.clearance_account_column} = :{ACCOUNT_PARAM}))"
        )
    return clause


def _only(only: str | None) -> str:
    """The extra condition that limits the statement to the records asked about."""
    return f" AND {only}" if only else ""


# A part also answers for the records that name a subject (ADR-0024 constraints; requisitions,
# their work orders (P2-I4A F1), punch items (P2-PUNCH) and scaffolds with their inspections
# (P2-I4B)): such a record is hidden when its subject is, class by join, no copy. Each link of
# ``subject_links()`` is a module's table with one row per record of a type and the column naming
# that record's subject; a module declares its own (``ModuleSpec.subjects``). The statement does
# not read those tables: the subject projector copies the column into ``cur_core_subject``, and the
# statement follows that table ``_HOPS`` times (constraint -> work order -> requisition -> work
# package), each hop one flat LEFT JOIN on its primary key, so its text does not grow with the
# modules. ``_cf_k`` is the constraint row (NULL for any other record). A record with no subject,
# or whose subject is not a record, is its own subject (a null subject falls back to the record's
# own class). ``_cf_rr`` is the record that governs.
#
# The links of the models package, whose module does not declare them yet (DEFERRED): the core
# keeps them until it does. models (P2-VP2 S4, ADR-0033): a stored model is hidden with its
# document (an external one has none and is its own subject, with the class of its source). An
# external revision and a scope are hidden with their model; a viewpoint takes the class of its
# model, by join, and so of the model's document on the second hop. No class is copied. A scope
# with a document of its own is also hidden with that document, and a viewpoint with its pinned
# scope's own document (``ALSO_SUBJECT_LINKS``; the viewpoint holds the id).
_CORE_SUBJECTS: Final = (
    SubjectLink("models.Model", "cur_models_model", "id", "document_id"),
    SubjectLink("models.ModelRevision", "cur_models_model_revision", "id", "model_id"),
    SubjectLink("models.Scope", "cur_models_scope", "id", "model_id"),
    SubjectLink("models.Viewpoint", "cur_models_viewpoint", "id", "model_id"),
)


def core_subject_links() -> tuple[SubjectLink, ...]:
    """The subject links the core declares itself; no module may declare one of their types
    again."""
    return _CORE_SUBJECTS


def subject_links() -> tuple[SubjectLink, ...]:
    """Every subject link: the core's own, then those the loaded modules declare, in module
    order. Read at call time; a caller keeps the links of installed types. The statement reads
    the stored copy of these columns, not the links."""
    return (*_CORE_SUBJECTS, *(link for spec in load_modules() for link in spec.subjects))


_HOPS: Final = 2
#: A second subject (P2-VP2 S4 review F1). A record of one of these types has one governing subject
#: in ``subject_links()`` and a second record that must be readable too: a scope is hidden with its
#: model and also with its own document (a scope may be a stored mini-model with a document of its
#: own); a viewpoint is hidden with the own document of its pinned scope, copied onto it when it is
#: recorded (second review F2). ``(type, table, id column, column naming the second record, the
#: types that record can have)``; only the sources of those types get a part (the statement stays
#: small); the stricter class of the two wins and a NULL column adds nothing. The second record is
#: the root of a source (a document); no class is copied and the hops of ``_HOPS`` are not used.
ALSO_SUBJECT_LINKS: Final = (
    ("models.Scope", "cur_models_scope", "id", "document_id", frozenset({"documents.Document"})),
    (
        "models.Viewpoint",
        "cur_models_viewpoint",
        "id",
        "scope_document_id",
        frozenset({"documents.Document"}),
    ),
)
#: Record types whose own source row is also checked when a subject governs: a submission's
#: ``answer_class`` may be higher than its subject's class, and then it hides the submission from
#: a viewer who may not read that class even when the subject is readable. A record of such a
#: type is also hidden by its own source row alone, whatever its subject (one flat part, no join).
#: Only types of a source a module declared count.
OWN_CLASS_TYPES: Final = frozenset({"forms.Submission"})
#: The author-only draft rule (P2-FORMS CR1, ADR-0032 decision 6): a submission with no
#: ``submitted_on`` (a draft, kept or discarded) is read by its author alone. It is the one rule
#: that depends on who asks and not on a class. The ``system`` viewer hides nothing, so jobs and
#: rebuilds read drafts; no reader serves a person through it.
DRAFT_TYPE: Final = "forms.Submission"
_DRAFT_TABLE: Final = "cur_forms_submission"
#: A draft's own events (owner D44, D45), ``Submission.DraftSaved`` and ``DraftDiscarded``,
#: carry the draft answers in clear. Of a ``forms.Submission`` stream they are read by the
#: submission's author alone, before and after submit; to everyone else but the ``system`` viewer
#: they look as if never recorded. Webhooks never deliver them to anyone.
DRAFT_EVENT_TYPES: Final = frozenset({"Submission.DraftSaved", "Submission.DraftDiscarded"})
#: The template table: its ``answer_class`` is what a proposed submission's answers will be.
_TEMPLATE_TABLE: Final = "cur_forms_template"
_TEMPLATE_ID: Final = "id"
_TEMPLATE_CLASS: Final = "answer_class"


@dataclass(frozen=True)
class _Chain:
    """How a part reads the record whose class governs each record. ``source`` is the FROM item
    whose rows are the records under test (alias ``hr``; the other aliases of the chain are
    ``_c``-prefixed, so an outer alias of the same name is never captured); ``subj`` is the id
    of the governing record, ``rid`` and ``rtype`` that record's id and type (NULL when it is no
    record). ``lost`` is the id read by the lookup of the governing record's stored row, NULL when
    a record on the way has no row. ``shared`` (the whole-ledger form) reads the chain from one
    ``WITH`` table, its ``prefix``, and tests each source by a set (``rid NOT IN (SELECT ...)``,
    read once); otherwise the chain is inline and a source is tested for the one record
    (``NOT EXISTS``, a lookup)."""

    source: str
    subj: str
    rid: str
    rtype: str
    lost: str
    prefix: str = ""
    shared: bool = False


def _chain_sql() -> tuple[str, str, str]:
    """``(joins, id expression, lost)``: the constraint row, the ``_HOPS`` lookups in
    ``cur_core_subject`` from ``hr`` and one more by the id they end at (each a flat LEFT JOIN on
    its primary key), the id of the record that governs ``hr``, and the id read by that last lookup.
    Its ``subject_id`` is never followed. A missing row earlier on the way leaves the governing id
    at that same record, so ``lost`` is NULL when any record on the way has no row."""
    joins = (
        " LEFT JOIN cur_core_constraint _cf_k ON _cf_k.id = hr.id AND hr.type = 'core.Constraint'"
    )
    found = ["_cf_k.subject_id", "hr.id"]  # the subjects reached so far, the latest hop first
    for hop in range(_HOPS):
        alias = f"_c{hop}s"  # ``_c``: the reserved prefix, never an outer alias
        key = f"COALESCE({', '.join(found)})"
        joins += f" LEFT JOIN cur_core_subject {alias} ON {alias}.id = {key}"
        found = [f"{alias}.subject_id", *found]
    final = f"COALESCE({', '.join(found)})"
    end = f"_c{_HOPS}s"
    joins += f" LEFT JOIN cur_core_subject {end} ON {end}.id = {final}"
    return joins, final, f"{end}.id"


def _subject_chain(shared: bool) -> _Chain:
    """The chain every part reads, in one ``SELECT`` whose parts are the alternatives of its
    ``WHERE`` (V3-P1). ``shared`` (the whole-ledger form): the chain is one ``WITH`` table, read
    by the one ``FROM`` item and ``MATERIALIZED``, so it is computed once and the planner does not
    look through it. Otherwise (``only`` names the records asked about) the chain is inline and the
    database follows it for those records.

    The table is read once, not by each part (P2-TOOLS-CF1): SQLite 3.54 refuses ("VIEWs and/or
    subqueries nested too deep") a statement that embeds three copies of a table read by twenty
    parts; with one read per copy it accepts sixteen, and without a table, hundreds."""
    joins, final, lost = _chain_sql()
    source = f"cur_core_record hr{joins} LEFT JOIN cur_core_record _cf_rr ON _cf_rr.id = {final}"
    if shared:
        table = (
            f"_cf_chain AS MATERIALIZED (SELECT hr.id AS id, hr.type AS type, {final} AS subj, "
            f"_cf_rr.id AS rid, _cf_rr.type AS rtype, {lost} AS lost FROM {source})"
        )
        read = ("hr.subj", "hr.rid", "hr.rtype", "hr.lost")
        return _Chain("_cf_chain hr", *read, prefix=f"WITH {table} ", shared=True)
    return _Chain(source, final, "_cf_rr.id", "_cf_rr.type", lost)


def _row_missing(chain: _Chain) -> _Part:
    """A record on the way has no stored subject row: hidden, whatever the viewer. A subject that
    is no record has no row either and hides nothing (``rid`` is NULL then)."""
    return f"{chain.rid} IS NOT NULL AND {chain.lost} IS NULL"


def _constraint_missing(chain: _Chain) -> _Part:
    """A constraint with no row in ``cur_core_constraint`` names no subject to follow: hidden,
    whatever the viewer, and not taken for its own subject."""
    return "hr.type = 'core.Constraint' AND " + _no_row(
        chain, "hr.id", "id", "cur_core_constraint", "1 = 1"
    )


def _of_types(chain: _Chain, types: frozenset[str]) -> str:
    return f"{chain.rtype} IN ({_types(types)})"


def _own_draft(viewer: Viewer) -> str:
    """SQL that is true when ``hr`` is a submission the viewer wrote, a draft or submitted: its
    class does not hide it from its author, who knows the answers (its subject still can)."""
    if not viewer.account or not is_module_record_type(DRAFT_TYPE):
        return "1 = 0"
    return (
        f"hr.id IN (SELECT d.id FROM {_DRAFT_TABLE} d "
        f"WHERE d.id IS NOT NULL AND d.author = :{ACTOR_PARAM})"
    )


# A part is the condition that makes ``hr`` hidden. Where a
# part names the governing record it uses ``chain.rid``: every part tests the governing record's
# type first, so ``rid`` is then the subject itself, and the text stays short.
_Part = str


def _no_row(chain: _Chain, key: str, column: str, source: str, where: str) -> str:
    """True when no row of ``source`` (a FROM item) has ``column`` equal to ``key`` and meets
    ``where``. ``key`` is never NULL where this is read (every part tests a type first). The set
    form (``NOT IN``) leaves out NULL columns: SQLite lets a primary key hold NULL, and one NULL in
    the set would make ``NOT IN`` NULL for every key, showing every hidden record of the source.
    The whole-ledger form reads each set once, the per-record form looks the record up."""
    if chain.shared:
        return (
            f"{key} NOT IN (SELECT {column} FROM {source} WHERE {column} IS NOT NULL AND ({where}))"
        )
    return f"NOT EXISTS (SELECT 1 FROM {source} WHERE {column} = {key} AND ({where}))"


def _some_row(chain: _Chain, key: str, column: str, source: str, where: str) -> str:
    """The opposite of ``_no_row``: some row of ``source`` has ``column`` equal to ``key`` and
    meets ``where``."""
    if chain.shared:
        return f"{key} IN (SELECT {column} FROM {source} WHERE ({where}))"
    return f"EXISTS (SELECT 1 FROM {source} WHERE {column} = {key} AND ({where}))"


def _source_hidden(source: ConfidentialSource, viewer: Viewer, chain: _Chain) -> _Part:
    exempt = (
        f" AND NOT (hr.id = {chain.rid} AND {_own_draft(viewer)})"
        if source.record_types & OWN_CLASS_TYPES
        else ""
    )
    return f"{_of_types(chain, source.record_types)}{exempt} AND " + _no_row(
        chain,
        chain.rid,
        f"s.{source.id_column}",
        f"{source.table} s",
        _allowed(source, viewer),
    )


def _child_hidden(
    source: ConfidentialSource, child: ChildSource, viewer: Viewer, chain: _Chain
) -> _Part:
    """The children whose root is not readable. A flat join to the root: nesting one subquery
    inside another per level overflows SQLite's parser stack."""
    if child.hop is None:
        via, root_key = "", f"ch.{child.root_column}"
    else:
        table, key, root = child.hop
        via = f" JOIN {table} hop ON hop.{key} = ch.{child.root_column}"
        root_key = f"hop.{root}"
    return f"{_of_types(chain, child.record_types)} AND " + _no_row(
        chain,
        chain.rid,
        f"ch.{child.id_column}",
        f"{child.table} ch{via} JOIN {source.table} s ON s.{source.id_column} = {root_key}",
        _allowed(source, viewer),
    )


def _own_hidden(source: ConfidentialSource, viewer: Viewer, chain: _Chain) -> _Part:
    """The records of ``OWN_CLASS_TYPES`` whose own row is not readable (no subject, no join); a
    draft is its author's whatever its class."""
    types = source.record_types & OWN_CLASS_TYPES
    return f"hr.type IN ({_types(types)}) AND NOT {_own_draft(viewer)} AND " + _no_row(
        chain, "hr.id", f"s.{source.id_column}", f"{source.table} s", _allowed(source, viewer)
    )


def _also_parts(viewer: Viewer, chain: _Chain) -> list[_Part]:
    """For each ``ALSO_SUBJECT_LINKS`` row of an installed module and each source: the record is
    hidden when its second subject is a root record of the source that the viewer may not read
    (flat anti-join on the source, one subquery, no nesting)."""
    parts: list[_Part] = []
    for record_type, table, id_column, column, targets in ALSO_SUBJECT_LINKS:
        if not is_module_record_type(record_type):
            continue
        for source in confidential_sources():
            if not source.record_types & targets:
                continue  # that source owns no record the column can name
            denied = (
                f"SELECT x.{id_column} FROM {table} x JOIN cur_core_record xr "
                f"ON xr.id = x.{column} LEFT JOIN {source.table} s "
                f"ON s.{source.id_column} = xr.id AND ({_allowed(source, viewer)}) "
                f"WHERE xr.type IN ({_types(source.record_types & targets)}) "
                f"AND s.{source.id_column} IS NULL"
            )
            test = (
                f"hr.id IN ({denied})"
                if chain.shared
                else f"EXISTS ({denied} AND x.{id_column} = hr.id)"
            )
            parts.append(f"hr.type = '{record_type}' AND {test}")
    return parts


def _draft_parts(viewer: Viewer, chain: _Chain) -> list[_Part]:
    """The drafts the viewer is not the author of: the draft itself, and a record whose governing
    subject is such a draft. Nothing when the forms module is not installed."""
    if not is_module_record_type(DRAFT_TYPE):
        return []
    # a viewer with no account (the default, an agent) is nobody's author; a draft with no
    # author is nobody's too
    other = f"(d.author IS NULL OR d.author <> :{ACTOR_PARAM})" if viewer.account else "1 = 1"
    undecided = f"d.submitted_on IS NULL AND {other}"
    own = f"hr.type = '{DRAFT_TYPE}' AND " + _some_row(
        chain, "hr.id", "d.id", f"{_DRAFT_TABLE} d", undecided
    )
    governed = f"hr.id <> {chain.rid} AND {chain.rtype} = '{DRAFT_TYPE}' AND " + _some_row(
        chain, chain.rid, "d.id", f"{_DRAFT_TABLE} d", undecided
    )
    return [own, governed]


def _source_parts(source: ConfidentialSource, viewer: Viewer, chain: _Chain) -> list[_Part]:
    """The root's hidden records, then each child's, then the records of an own-class type whose
    own row is not readable."""
    parts = [_source_hidden(source, viewer, chain)] + [
        _child_hidden(source, child, viewer, chain) for child in source.children
    ]
    if source.record_types & OWN_CLASS_TYPES:
        parts.append(_own_hidden(source, viewer, chain))
    return parts


def hidden_sql(viewer: Viewer | None = None, *, only: str | None = None) -> str | None:
    """A ``SELECT id`` of every record ``viewer`` must not read; ``None`` for a system viewer
    alone, which hides nothing (the author-only draft rule included). Every other viewer is refused
    a record with no stored subject row, and a constraint with no constraint row, whatever modules
    are installed.

    The text holds only names the modules declared and the bind parameter ``_cf_acct`` (see
    ``params_for``).

    ``only`` is a condition on ``hr.id`` (``hr`` is the record under test) written by the caller
    (``hr.id = :_cf_id``, ``hr.id IN :_cf_ids`` or ``hr.id = l.from_id``, never user input): the
    answer is then the hidden records that also meet it, the same ids as the whole set would
    hold, but the database looks at those records and not at every confidential record.

    The text is one ``SELECT`` over the subject chain, joined once (a lookup by primary key at
    each hop), and the parts are the alternatives of one ``WHERE``, each led by a test of type, so a
    record is read once, not once for each part (V3-P1). With ``only`` the chain is inline and each
    source is looked up for the records asked about. Without it the text starts with one
    ``WITH`` of the ``MATERIALIZED`` table ``_cf_chain`` that the one ``FROM`` reads, so the chain
    of the whole ledger is computed once (P2-IP-PERF1), and each source is tested by a set read
    once. There is no ``UNION``, and a statement can embed it sixteen times within SQLite 3.54's
    limit (P2-TOOLS-CF1).
    """
    who = viewer if viewer is not None else current_viewer()
    if who.system:
        return None
    chain = _subject_chain(shared=only is None)
    parts: list[_Part] = [_row_missing(chain), _constraint_missing(chain)]
    for source in confidential_sources():
        parts.extend(_source_parts(source, who, chain))
    parts.extend(_also_parts(who, chain))
    parts.extend(_draft_parts(who, chain))
    alternatives = " OR ".join(f"({cond})" for cond in parts)
    return f"{chain.prefix}SELECT hr.id FROM {chain.source} WHERE ({alternatives}){_only(only)}"


def params_for(sql: str, viewer: Viewer | None = None) -> dict[str, Any]:
    """The bind parameters ``sql`` (from this module) needs: the account and the actor, when it
    names them. A viewer with no account (the default, an agent) has no actor to match, and the
    draft rule then does not bind it at all."""
    who = viewer if viewer is not None else current_viewer()
    found: dict[str, Any] = {}
    if f":{ACCOUNT_PARAM}" in sql:
        found[ACCOUNT_PARAM] = who.account
    if f":{ACTOR_PARAM}" in sql:
        found[ACTOR_PARAM] = who.actor
    return found


def not_hidden(id_expr: str, viewer: Viewer | None = None) -> tuple[str, dict[str, Any]]:
    """``(clause, params)``: ``id_expr`` is a record the viewer may read.

    ``id_expr`` is SQL written by the caller (a column such as ``r.id``), never user input. Merge
    ``params`` into the statement's parameters. For a system viewer the clause is ``1 = 1``.
    """
    sql = hidden_sql(viewer)
    if sql is None:
        return "1 = 1", {}
    return f"{id_expr} NOT IN ({sql})", params_for(sql, viewer)


def not_hidden_each(id_expr: str, viewer: Viewer | None = None) -> tuple[str, dict[str, Any]]:
    """Like ``not_hidden``, for a statement whose other conditions already narrow the rows to a
    few (the links of one record, say): the test is made for each row that reaches it, by looking
    that row's record up, not by listing every hidden record of the ledger first. The same
    records pass; ``id_expr`` must be a column of the statement's own rows, never user input.

    ``id_expr`` must not be NULL: the lookup of a NULL finds nothing, so a NULL passes here (the
    set form drops it as soon as any record is hidden). Every caller names a NOT NULL id column
    (``l.from_id``, ``l.to_id``, ``r.id``, ``d.id``, ``x.id``)."""
    sql = hidden_sql(viewer, only=f"hr.id = {id_expr}")
    if sql is None:
        return "1 = 1", {}
    return f"{id_expr} NOT IN ({sql})", params_for(sql, viewer)


#: Up to this many rows ``not_hidden_for`` looks each row's record up; above it, listing the
#: ledger's hidden records once costs less (on Postgres a lookup is about 180 us, the list about
#: 16 us for each record of the ledger).
EACH_ROWS_MAX = 1000


def not_hidden_for(
    conn: Connection,
    id_expr: str,
    rows_sql: str,
    params: Mapping[str, Any],
    viewer: Viewer | None = None,
) -> tuple[str, dict[str, Any]]:
    """``not_hidden_each`` or ``not_hidden``, whichever costs less for the statement whose own
    ``FROM ... WHERE ...`` is ``rows_sql``. The same records pass; ``id_expr`` is as for
    ``not_hidden_each``. ``rows_sql`` holds constants and binds only and ``params`` its parameters
    (a list is bound as an ``IN`` list).

    The rows are counted here, no further than ``EACH_ROWS_MAX + 1``. The count holds hidden rows:
    it chooses the form and is not returned, logged, raised or kept. A viewer who hides nothing
    costs no count."""
    who = viewer if viewer is not None else current_viewer()
    if hidden_sql(who) is None:
        return "1 = 1", {}
    count = text(f"SELECT COUNT(*) FROM (SELECT 1 {rows_sql} LIMIT {EACH_ROWS_MAX + 1}) AS k_rows")
    for name, value in params.items():
        if isinstance(value, list):
            count = count.bindparams(bindparam(name, expanding=True))
    few = conn.execute(count, dict(params)).scalar_one() <= EACH_ROWS_MAX
    return (not_hidden_each if few else not_hidden)(id_expr, who)


#: The answers of `is_hidden` and `hidden_among` for one pass; `None` outside `remembered`.
_REMEMBERED: ContextVar[dict[tuple[Viewer, str], bool] | None] = ContextVar(
    "tl_remembered_hidden", default=None
)


@contextmanager
def remembered() -> Generator[None]:
    """For the length of the block, ``is_hidden`` and ``hidden_among`` remember each answer (by
    viewer and record id) and ask the database once.

    For a worker that judges many rows in one pass (the webhook dispatcher), where the same few
    records are asked about for each subscription and each audience, and every question is a
    statement over all the confidential sources. The answers are as of the first question of the
    block, so a block is one short pass, never a request or a session: a record that is
    reclassified while it runs is judged by the class it had when it was first asked about
    (P2-TOOLS-PG2)."""
    token = _REMEMBERED.set({})
    try:
        yield
    finally:
        _REMEMBERED.reset(token)


def is_hidden(conn: Connection, record_id: str, viewer: Viewer | None = None) -> bool:
    """True when the record exists and the viewer must not read it (a missing one is not hidden)."""
    sql = hidden_sql(viewer, only="hr.id = :_cf_id")
    if sql is None:
        return False
    memo = _REMEMBERED.get()
    who = viewer if viewer is not None else current_viewer()
    if memo is not None and (who, record_id) in memo:
        return memo[(who, record_id)]
    statement = text(f"SELECT 1 FROM cur_core_record x WHERE x.id = :_cf_id AND x.id IN ({sql})")
    found = conn.execute(statement, {"_cf_id": record_id, **params_for(sql, viewer)}).first()
    if memo is not None:
        memo[(who, record_id)] = found is not None
    return found is not None


def require_visible(conn: Connection, record_id: str, viewer: Viewer | None = None) -> None:
    """Raise ``RecordNotFoundError`` (404, the same text as a record that does not exist) when the
    record is hidden from the viewer. A write that names a hidden record answers like this too."""
    if is_hidden(conn, record_id, viewer):
        raise RecordNotFoundError(f"no record {record_id!r}")


def hidden_among(
    conn: Connection, record_ids: Sequence[str], viewer: Viewer | None = None
) -> set[str]:
    """The ids among ``record_ids`` that the viewer must not read (for a small list).

    Each id is tested by a lookup of its record (the ids are listed once in the statement); the
    hidden records of the whole ledger are not listed."""
    ids = sorted({i for i in record_ids if i})
    sql = hidden_sql(viewer, only="hr.id = x.id")
    if sql is None or not ids:
        return set()
    memo = _REMEMBERED.get()
    who = viewer if viewer is not None else current_viewer()
    found: set[str] = set()
    if memo is not None:  # ``remembered``: ask only about the ids not asked before
        found = {i for i in ids if memo.get((who, i))}
        ids = [i for i in ids if (who, i) not in memo]
    asked = list(ids)
    for start in range(0, len(ids), 500):
        chunk = ids[start : start + 500]
        statement = text(
            f"SELECT x.id FROM cur_core_record x WHERE x.id IN :_cf_ids AND x.id IN ({sql})"
        ).bindparams(bindparam("_cf_ids", expanding=True))
        rows = conn.execute(statement, {"_cf_ids": chunk, **params_for(sql, viewer)})
        found.update(str(row[0]) for row in rows)
    if memo is not None:
        for i in asked:
            memo[(who, i)] = i in found
    return found


#: Pages above this many rows are filtered in SQL (one ``NOT IN``): checking that many rows one
#: statement of 500 at a time costs more than listing the hidden records once.
PAGE_ROWS_MAX = 1000


def visible_rows(
    conn: Connection,
    sql: str,
    params: dict[str, Any],
    *,
    limit: int,
    id_expr: str = "id",
    id_of: Callable[[Any], str] = lambda row: str(row.id),
    viewer: Viewer | None = None,
) -> list[Any]:
    """The first ``limit`` rows of ``sql`` that the viewer may read, in the order ``sql`` gives.

    ``sql`` is a ``SELECT ... WHERE ... ORDER BY`` with a total order (ties broken, so two reads of
    it agree), no ``LIMIT`` and no confidentiality condition of its own; ``id_expr`` is the record
    id as the statement names it and ``id_of`` reads it from a row. A page of more than
    ``PAGE_ROWS_MAX`` rows has the condition added to the statement instead.
    The answer is what ``... AND id NOT IN (hidden) ... LIMIT limit`` gives: hidden rows never use
    up a place, and a viewer who hides nothing gets one plain read. But the hidden records are
    looked up for the rows read (``hidden_among``), not listed for the whole ledger, so the cost
    follows the page and not the number of confidential records.
    """
    who = viewer if viewer is not None else current_viewer()
    if limit > PAGE_ROWS_MAX and hidden_sql(who) is not None:
        visible, extra = not_hidden(id_expr, who)
        head, order = sql.rsplit(" ORDER BY ", 1)
        everything = f"{head} AND {visible} ORDER BY {order} LIMIT :_cf_limit OFFSET 0"
        return list(conn.execute(text(everything), {**params, **extra, "_cf_limit": limit}))
    ordered = f"{sql} LIMIT :_cf_limit OFFSET :_cf_skip"
    if hidden_sql(who) is None:
        return list(conn.execute(text(ordered), {**params, "_cf_limit": limit, "_cf_skip": 0}))
    kept: list[Any] = []
    skip, batch = 0, limit
    while len(kept) < limit:
        rows = conn.execute(text(ordered), {**params, "_cf_limit": batch, "_cf_skip": skip}).all()
        hidden = hidden_among(conn, [id_of(row) for row in rows], who)
        kept.extend(row for row in rows if id_of(row) not in hidden)
        if len(rows) < batch:
            break  # that was the last of them
        skip += len(rows)
        batch = min(max((limit - len(kept)) * 4, 64), 5000)  # hidden rows are many: look wider
    return kept[:limit]


def hidden_item_events(viewer: Viewer | None = None) -> tuple[str | None, dict[str, Any]]:
    """``(statement, params)``: the ``(item_id, seq)`` of each event of a feed item or post that
    has a record tag the viewer must not read; ``None`` when the viewer hides nothing.

    A card has one record tag per record and event, so a link event is here when either end is
    hidden, and an action event when any of its targets is. The other end of a link can be a post:
    a post that tags a hidden record is hidden (``not_hidden_item``), and so is the event.

    A caller that names the statement in a ``WITH`` writes ``AS MATERIALIZED``: SQLite otherwise
    runs it once per row it is joined to.
    """
    sql = hidden_sql(viewer)
    if sql is None:
        return None, {}
    statement = (
        # both lists are made once: a union written inside the ``IN`` is run again per tag row
        f"WITH _cf_hid(id) AS MATERIALIZED ({sql}), "
        "_cf_out(id) AS MATERIALIZED (SELECT id FROM _cf_hid UNION ALL "
        "SELECT p.item_id FROM cur_feed_tags p "
        "JOIN cur_feed_items q ON q.item_id = p.item_id AND q.item_type = 'post' "
        "WHERE p.kind = 'record' AND p.record_id IN (SELECT id FROM _cf_hid)) "
        "SELECT h.item_id, h.seq FROM cur_feed_tags h "
        "WHERE h.kind = 'record' AND h.record_id IN (SELECT id FROM _cf_out)"
    )
    return statement, params_for(sql, viewer)


def not_hidden_item(item_expr: str, viewer: Viewer | None = None) -> tuple[str, dict[str, Any]]:
    """``(clause, params)``: the viewer may see the feed item or post ``item_expr``.

    An item is hidden when it has record tags and every tagged event of it has a hidden record.
    A card with a readable event stays and is counted per reader at read time
    (``services.feed_queries``). A post is one event, so one hidden record hides it: its text may
    hold that record's title.
    """
    events, params = hidden_item_events(viewer)
    if events is None:
        return "1 = 1", {}
    clause = (
        f"{item_expr} NOT IN (WITH _cf_ev AS MATERIALIZED ({events}) "
        "SELECT t.item_id FROM cur_feed_tags t "
        "LEFT JOIN _cf_ev e ON e.item_id = t.item_id AND e.seq = t.seq "
        "WHERE t.kind = 'record' AND t.item_id IN (SELECT item_id FROM _cf_ev) "
        "GROUP BY t.item_id HAVING COUNT(DISTINCT t.seq) = COUNT(DISTINCT e.seq))"
    )
    return clause, params


def hidden_event_streams(
    conn: Connection, streams: Sequence[tuple[str, str]], viewer: Viewer | None = None
) -> set[str]:
    """The ids among ``(stream_id, stream_type)`` pairs whose events the viewer must not read.

    A stream is hidden when it is a hidden record, a link with a hidden end, a file of a hidden
    record, or a feed item with any hidden record (a post; a card is no ledger stream). An end of
    a link that is such a post is a hidden end. Account, webhook, proposal and setting streams are
    not records and are never hidden here.
    """
    who = viewer if viewer is not None else current_viewer()
    ids = sorted({stream for stream, _ in streams if stream})
    if who.system or not ids or hidden_sql(who) is None:
        return set()
    # a record's thread is the stream ``thread:<record id>`` (P1-I7): as hidden as its record
    threads = {
        stream: stream.partition(":")[2]
        for stream, kind in streams
        if kind == "core.Thread" and stream.startswith("thread:")
    }
    # the streams and the records of their threads are asked about in one statement
    unreadable = hidden_among(conn, [*ids, *threads.values()], who)
    hidden = {stream for stream in ids if stream in unreadable}
    hidden.update(stream for stream, record in threads.items() if record in unreadable)
    # One plain lookup per table names the records each stream is about; the records are then
    # asked about once (``hidden_among``, which chunks and never caps) and not once per column
    # inside each statement: Postgres planned the inlined chain again for every one (P2-UX2-TW1).
    # A NULL column names nothing, as ``col IN (...)`` never matched it.
    about: dict[str, set[str]] = {}  # record id -> the streams that are about it
    ends: dict[str, set[str]] = {}  # end of a link -> the links that have it
    for start in range(0, len(ids), 500):
        chunk = ids[start : start + 500]
        queries = (
            "SELECT l.link_id, l.from_id, l.to_id FROM cur_links l WHERE l.link_id IN :_cf_ids",
            "SELECT f.file_id, f.record_id, NULL FROM cur_files f WHERE f.file_id IN :_cf_ids",
            "SELECT DISTINCT t.item_id, t.record_id, NULL FROM cur_feed_tags t "
            "WHERE t.item_id IN :_cf_ids AND t.kind = 'record'",
            # P1-I7: an enrichment value is about its target record, an action invocation about
            # the records it ran on; their events carry the value, the parameters and the result.
            "SELECT v.value_id, v.target_id, NULL FROM cur_enrichment_value v "
            "WHERE v.value_id IN :_cf_ids",
            "SELECT g.invocation_id, g.record_id, NULL FROM cur_action_invocation_target g "
            "WHERE g.invocation_id IN :_cf_ids",
        )
        for query in queries:
            statement = text(query).bindparams(bindparam("_cf_ids", expanding=True))
            for row in conn.execute(statement, {"_cf_ids": chunk}):
                for record in row[1:]:
                    if record is not None:
                        about.setdefault(str(record), set()).add(str(row[0]))
                        if query == queries[0]:  # the links: an end may be a post
                            ends.setdefault(str(record), set()).add(str(row[0]))
    # A link from or to a post is about the records the post tags (P2-READY S7). The tags are
    # read once for each end, however many links share it: a join of links and tags would give a
    # row for every pair.
    tags = text(
        "SELECT t.item_id, t.record_id FROM cur_feed_tags t "
        "WHERE t.item_id IN :_cf_ids AND t.kind = 'record'"
    ).bindparams(bindparam("_cf_ids", expanding=True))
    items = sorted(ends)
    for start in range(0, len(items), 500):
        for item, record in conn.execute(tags, {"_cf_ids": items[start : start + 500]}):
            if record is not None:
                about.setdefault(str(record), set()).update(ends[str(item)])
    for record in hidden_among(conn, sorted(about), who):
        hidden.update(about[record])
    return hidden


#: Streams that are not records but whose events *name* records in their payload: the numbering
#: counters (`Numbering.Allocated` holds the key and the id of the record it numbered) and the
#: proposals (the command an agent proposed). An event of such a stream is hidden when any record
#: it names is. (Found by the walking test of the routes.) A transmittal is a record, and is read
#: when its own document is; but its ``Defined`` event lists the documents and revisions it was
#: made of, so a reader who may not read one of them must not be given that event. A record thread
#: is the stream of its own record, but a message in it may tag other records (`record_refs`): a
#: reader who may read the thread but not a tagged record is not given that message (P1-I7 review).
#: A register item's event can name another item (``Item.Superseded`` names the successor), which
#: may be restricted while this one is not (P2-REGISTER SX1).
#: A traveler's event names a record too (``Step.Added`` its ``cause_ref``), which may be restricted
#: after it was written (P2-QUAL U0b).
#: An offer names the assignment it replaces (``reassigned_from``), which may be hidden while the
#: new one is not (P2-RT2A S5).
SCANNED_STREAM_TYPES: Final = frozenset(
    {
        "numbering.Counter",
        "core.Proposal",
        "documents.Transmittal",
        "core.Thread",
        "awp.IWP",
        "awp.WeeklyPlan",
        "techreg.Item",
        "route.Traveler",
        "assign.Assignment",
    }
)
_ULID = re.compile(r"(?<![0-9A-Za-z])[0-9A-HJKMNP-TV-Z]{26}(?![0-9A-Za-z])")


def payload_record_ids(payload: Any) -> set[str]:
    """Every id-shaped (26-character ULID) token in a payload given as text or as a mapping."""
    raw = payload if isinstance(payload, str) else json.dumps(payload, default=str)
    return set(_ULID.findall(raw))


#: A feed post (``tl_core.services.feed``). Its events are hidden with the tags the post has today
#: (``hidden_event_streams``) and each also with the tags of its own payload (P2-READY S8).
POST_STREAM_TYPE: Final = "core.ActivityPost"
#: The stream types whose events are also judged one by one, by what their payload names.
PAYLOAD_JUDGED_TYPES: Final = SCANNED_STREAM_TYPES | {POST_STREAM_TYPE}


def named_record_ids(stream_type: str, payload: Any) -> set[str]:
    """The ids an event of ``stream_type`` names, for the reader to be allowed to read: of a post
    only the records its own record tags resolved to (never the body, which would tell what a typed
    id is), of a scanned stream type every id-shaped token, of any other type none."""
    if stream_type in SCANNED_STREAM_TYPES:
        return payload_record_ids(payload)
    if stream_type != POST_STREAM_TYPE:
        return set()
    data = json.loads(payload) if isinstance(payload, str) else payload
    return {
        str(tag["record_id"])
        for tag in data.get("tags") or ()
        if tag.get("kind") == "record" and tag.get("record_id")
    }


def hidden_answer_templates(
    conn: Connection, ids: Iterable[str], viewer: Viewer | None = None
) -> set[str]:
    """The ids among ``ids`` that are form templates whose answer class the viewer may not read.

    A proposed submission (``cur_proposals.command_json``, the ``Proposal.Created`` event) holds
    the answers of a form that does not exist yet, so it is classed by its template: the proposal
    is as hidden as the answers will be (P2-FORMS CR1). Empty when no module declares an
    own-class type (forms is not installed) or for the system viewer.
    """
    who = viewer if viewer is not None else current_viewer()
    wanted = sorted({i for i in ids if i})
    sources = [c for c in confidential_sources() if c.record_types & OWN_CLASS_TYPES]
    if who.system or not wanted or not sources or not is_module_record_type(DRAFT_TYPE):
        return set()
    found: set[str] = set()
    for source in sources:
        # the template table names its own columns: its id and its ``answer_class``
        on_template = replace(
            source, table=_TEMPLATE_TABLE, id_column=_TEMPLATE_ID, class_column=_TEMPLATE_CLASS
        )
        sql = (
            f"SELECT s.{_TEMPLATE_ID} FROM {_TEMPLATE_TABLE} s "
            f"WHERE s.{_TEMPLATE_ID} IN :_cf_ids AND NOT ({_allowed(on_template, who)})"
        )
        statement = text(sql).bindparams(bindparam("_cf_ids", expanding=True))
        for start in range(0, len(wanted), 500):
            chunk = wanted[start : start + 500]
            rows = conn.execute(statement, {"_cf_ids": chunk, **params_for(sql, who)})
            found.update(str(row[0]) for row in rows)
    return found


def names_hidden_record(
    conn: Connection, stream_type: str, payload: Any, viewer: Viewer | None = None
) -> bool:
    """True when an event of a scanned stream type names a record the viewer must not read, or
    (a proposal) a form template whose answer class the viewer must not read; for a post event,
    when one of its own record tags does."""
    if hidden_sql(viewer) is None:
        return False
    ids = sorted(named_record_ids(stream_type, payload))
    if not ids:
        return False
    if hidden_among(conn, ids, viewer):
        return True
    return stream_type == "core.Proposal" and bool(hidden_answer_templates(conn, ids, viewer))


def hidden_draft_event_ids(
    conn: Connection, events: Iterable[Any], viewer: Viewer | None = None
) -> set[str]:
    """The ``event_id`` of each draft event (any object with ``event_id``, ``stream_id``,
    ``stream_type`` and ``event_type``) the viewer did not write (owner D45). A viewer with no
    account (the default, an agent) is nobody's author; a draft with no author is nobody's."""
    who = viewer if viewer is not None else current_viewer()
    drafts = [
        e for e in events if e.stream_type == DRAFT_TYPE and e.event_type in DRAFT_EVENT_TYPES
    ]
    if who.system or not drafts or not is_module_record_type(DRAFT_TYPE):
        return set()
    own: set[str] = set()
    if who.account:
        ids = sorted({e.stream_id for e in drafts})
        for start in range(0, len(ids), 500):
            statement = text(
                f"SELECT d.id FROM {_DRAFT_TABLE} d WHERE d.id IN :_cf_ids "
                f"AND d.author = :{ACTOR_PARAM}"
            ).bindparams(bindparam("_cf_ids", expanding=True))
            rows = conn.execute(
                statement, {"_cf_ids": ids[start : start + 500], ACTOR_PARAM: who.account}
            )
            own.update(str(r[0]) for r in rows)
    return {e.event_id for e in drafts if e.stream_id not in own}


def hidden_event_ids(
    conn: Connection, events: Iterable[Any], viewer: Viewer | None = None
) -> set[str]:
    """The ``event_id`` of each event (any object with ``event_id``, ``stream_id``,
    ``stream_type`` and ``payload``) the viewer must not read: it is of a hidden stream, or it is
    of a scanned stream type and names a hidden record, or of a post and one of its own record tags
    does."""
    who = viewer if viewer is not None else current_viewer()
    items = list(events)
    if who.system or not items:
        return set()
    drafts = hidden_draft_event_ids(conn, items, who)
    if hidden_sql(who) is None:
        return drafts
    streams = hidden_event_streams(conn, [(e.stream_id, e.stream_type) for e in items], who)
    hidden = {e.event_id for e in items if e.stream_id in streams} | drafts
    # the events that name records: ask about all those records at once (what
    # ``names_hidden_record`` asks of one event), then judge each event by its own ids
    named = {
        e.event_id: named_record_ids(e.stream_type, e.payload)
        for e in items
        if e.event_id not in hidden and e.stream_type in PAYLOAD_JUDGED_TYPES
    }
    every = sorted({i for found in named.values() for i in found})
    if not every:
        return hidden
    unreadable = hidden_among(conn, every, who)
    proposed = sorted(
        {
            i
            for e in items
            if e.event_id in named and e.stream_type == "core.Proposal"
            for i in named[e.event_id]
        }
    )
    templates: set[str] = hidden_answer_templates(conn, proposed, who) if proposed else set()
    for e in items:
        found = named.get(e.event_id)
        if not found:
            continue
        if found & unreadable or (e.stream_type == "core.Proposal" and found & templates):
            hidden.add(e.event_id)
    return hidden


def filter_events(
    conn: Connection, events: Sequence[Event], viewer: Viewer | None = None
) -> list[Event]:
    """``events`` without those the viewer must not read (ADR-0016): the events of hidden streams
    and those of a counter or a proposal that name a hidden record.

    Give the viewer explicitly when the call runs in a worker thread: a thread started with
    ``run_in_executor`` does not inherit the context variable.
    """
    hidden = hidden_event_ids(conn, events, viewer)
    return [e for e in events if e.event_id not in hidden] if hidden else list(events)


def hidden_row_ids(
    conn: Connection, rows: Sequence[Mapping[str, Any]], viewer: Viewer | None = None
) -> set[str]:
    """Like ``hidden_event_ids`` for ledger rows (mappings with ``event_id``, ``stream_id``,
    ``stream_type``, ``event_type`` and ``payload``; the payload may be the stored JSON text)."""

    class _Row:
        def __init__(self, row: Mapping[str, Any]) -> None:
            self.event_id = str(row["event_id"])
            self.stream_id = str(row["stream_id"])
            self.stream_type = str(row["stream_type"])
            self.event_type = str(row["event_type"])
            self.payload = row["payload"]

    return hidden_event_ids(conn, [_Row(r) for r in rows], viewer)


def viewer_for_actor(conn: Connection, actor: str) -> Viewer:
    """The viewer a named account is, read from the account projection (``LOWEST`` when it is not
    an active person or simulated person). For deliveries made on someone's behalf, such as the
    webhooks of a subscription: the audience is the owner, not the process that sends."""
    from tl_core.auth.queries import find_account

    if not actor.startswith("user:"):
        return LOWEST
    account = find_account(conn, username=actor[len("user:") :])
    if account is None or account.status != "active" or account.kind == "agent":
        return LOWEST
    controller = "admin" in account.roles or "document_controller" in account.roles
    return Viewer(actor=actor, level=1 if controller else 0, account=actor)


#: The viewer that reads restricted records and can never be named: used to tell a restricted
#: record from a privileged or unknown one.
RESTRICTED_ONLY: Final = Viewer(actor="", level=1, account="")
