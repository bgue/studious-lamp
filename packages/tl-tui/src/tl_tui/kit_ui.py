"""A register's presentation from its declaration, for the terminal and the web (piece S7).

Pure functions: no client call, no I/O, no ``textual`` import. The web takes them through
``tl_web.present``, so both screens say the same words.
"""

from __future__ import annotations

import operator
from collections import Counter
from collections.abc import Mapping, Sequence
from decimal import Decimal
from string import ascii_lowercase
from typing import TYPE_CHECKING, Any, Final

from tl_api.errors import ApiValidationError
from tl_core.kit.answers import AnswerError, parse_answers
from tl_core.kit.reads import MSG_LIST
from tl_core.kit.registry import registers
from tl_core.modules import module_commands
from tl_core.services.commands import Command

from tl_tui.action_ui import ACTION_UI, ENVELOPE, ActionUi, FormField
from tl_tui.awp_text import date_text
from tl_tui.create_ui import CREATE_UI, CreateUi
from tl_tui.display import Labels, actor_label
from tl_tui.layout import (
    EMPTY,
    Page,
    Prop,
    Section,
    TableRow,
    identity_line,
    join_facts,
    limited,
    prop,
    shown,
    state_line,
    stated,
)
from tl_tui.text import format_value, timestamp

if TYPE_CHECKING:
    from tl_core.kit.reads import KitDetail
    from tl_core.kit.registry import Register
    from tl_schema.kit.ir import ColumnIR, CommandIR, FilterIR, InputIR, ListIR, RecordIR, Term


#: Keys every register screen keeps for itself: filter, panel, new, the next named list, exports.
RESERVED_KEYS = ("slash", "p", "n", "v", "x", "X")

DETAILS_HEADING: Final = "Details"
TECHNICAL_HEADING: Final = "Technical"
PANEL_ROWS: Final = 3  # child rows and summary facts a panel shows
NO_ANSWER: Final = EMPTY  # the choice that leaves an optional choice or yes-and-no unanswered
ZONE_FORM: Final = "YYYY-MM-DDTHH:MM+HH:MM"
_COMPARE: Final = {
    "eq": operator.eq,
    "ne": operator.ne,
    "lt": operator.lt,
    "lte": operator.le,
    "gt": operator.gt,
    "gte": operator.ge,
}


class _Unreadable(AnswerError, ApiValidationError):
    """An ``AnswerError`` that is also one of ``CLIENT_ERRORS``: a screen's refusal path shows its
    text instead of stopping the program."""

    def __init__(self, message: str) -> None:
        ApiValidationError.__init__(self, 422, "validation_error", message)


# --- keys ----------------------------------------------------------------------------------------


def _free_key(word: str, taken: set[str]) -> str:
    """The first letter of ``word`` not in ``taken``, else of the alphabet; ``""`` when none is."""
    for letter in (*word.lower(), *ascii_lowercase):
        if letter in ascii_lowercase and letter not in taken:
            taken.add(letter)
            return letter
    return ""


def filter_keys(register: Register) -> Mapping[str, str]:
    """One key per filter, by filter name, in declaration order: the first letter of the name
    free of ``RESERVED_KEYS`` and of the filters before it, else the next free letter a to z. For
    scaffold: ``state`` s, ``tag`` t, ``overdue`` o."""
    taken: set[str] = set(RESERVED_KEYS)
    return {f.name: _free_key(f.name, taken) for f in register.record.filters}


# --- forms ---------------------------------------------------------------------------------------


def _has_form(command: CommandIR) -> bool:
    return all(field.kind != "json" for field in command.inputs)


def _field(field: InputIR) -> FormField:
    name, label, required = field.name, field.label, field.required
    if field.kind in ("choice", "bool"):
        choices = field.choices if field.kind == "choice" else ("yes", "no")
        if required:
            return FormField(name, label, kind="choice", choices=choices)
        choices = (NO_ANSWER, *choices)
        return FormField(
            name, label, kind="choice", choices=choices, required=False, default=NO_ANSWER
        )
    if field.kind == "record":
        types = field.record_types
        return FormField(name, label, kind="record", required=required, record_types=types)
    if field.kind == "datetime":
        return FormField(name, f"{label} ({ZONE_FORM})", required=required)
    if field.kind in ("int", "decimal"):
        return FormField(name, label, kind="number", required=required)
    if field.kind == "text":
        return FormField(name, label, kind="text", required=required)
    if field.kind == "date":
        return FormField(name, label, kind="date", required=required)
    return FormField(name, label, required=required)


def _model(name: str) -> type[Command]:
    return next(row.model for row in module_commands() if row.model.__name__ == name)


def _parsed(command: CommandIR, values: Mapping[str, str]) -> dict[str, Any]:
    optional = {f.name for f in command.inputs if f.kind in ("choice", "bool") and not f.required}
    answers = {n: "" if n in optional and v == NO_ANSWER else v for n, v in values.items()}
    try:
        return parse_answers(command, answers)
    except AnswerError as exc:
        raise _Unreadable(str(exc)) from None


def _action(command: CommandIR, key: str) -> ActionUi:
    def build(values: dict[str, str], record_id: str, version: int | None) -> Command:
        parsed = _parsed(command, values)
        model = _model(command.name)
        body = {**ENVELOPE, **parsed, command.target: record_id}
        if "expected_version" in model.model_fields:  # a custom command may have none
            body["expected_version"] = version
        return model.model_validate(body)

    fields = tuple(_field(f) for f in command.inputs)
    return ActionUi(key, fields, confirm=command.confirm or None, build=build)


def _create(register: Register, command: CommandIR) -> CreateUi:
    def build(values: dict[str, str]) -> Command:
        parsed = _parsed(command, values)
        return _model(command.name).model_validate({**ENVELOPE, **parsed})

    return CreateUi(
        command=command.name,
        label=command.label,
        page=register.record.slug,
        view_word=register.record.view_word,
        fields=tuple(_field(f) for f in command.inputs),
        build=build,
    )


def action_rows(register: Register) -> Mapping[str, ActionUi]:
    """One row per act, by command name. Keys are given in declaration order: the first letter of
    the label free of ``RESERVED_KEYS``, ``filter_keys`` and the acts before it, else the next free
    letter a to z."""
    taken: set[str] = {*RESERVED_KEYS, *filter_keys(register).values()}
    return {c.name: _action(c, _free_key(c.label, taken)) for c in register.acts if _has_form(c)}


def create_rows(register: Register) -> tuple[CreateUi, ...]:
    """One row per create; ``page`` is the register's slug."""
    return tuple(_create(register, c) for c in register.creates if _has_form(c))


def find_action(command: str) -> ActionUi | None:
    """The row of ``command``: ``ACTION_UI`` first, then the installed registers."""
    found = ACTION_UI.get(command)
    if found is not None:
        return found
    for register in registers():
        row = action_rows(register).get(command)
        if row is not None:
            return row
    return None


def find_create(command: str, variant: str) -> CreateUi | None:
    """The row of ``command``: ``CREATE_UI`` first, then the installed registers."""
    found = CREATE_UI.get((command, variant))
    if found is not None:
        return found
    for register in registers():
        for row in create_rows(register):
            if (row.command, row.variant) == (command, variant):
                return row
    return None


# --- the log -------------------------------------------------------------------------------------


def _listing(record: RecordIR, name: str) -> ListIR | None:
    """The list ``name``; ``None`` for ``all`` when it is not declared (every column then)."""
    for listing in record.lists:
        if listing.name == name:
            return listing
    if name == "all":
        return None
    raise ValueError(MSG_LIST)


def _named(record: RecordIR, names: Sequence[str]) -> list[ColumnIR]:
    by_name = {c.name: c for c in record.columns}
    return [by_name[name] for name in names]


def _shown_columns(record: RecordIR, list_name: str) -> list[ColumnIR]:
    listing = _listing(record, list_name)
    if listing is None or not listing.columns:
        return list(record.columns)
    return _named(record, listing.columns)


def columns(register: Register, list_name: str = "all") -> tuple[str, ...]:
    return tuple(c.label for c in _shown_columns(register.record, list_name))


def drop_order(register: Register, list_name: str = "all") -> tuple[str, ...]:
    listing = _listing(register.record, list_name)
    drop = () if listing is None else listing.drop
    return tuple(c.label for c in _named(register.record, drop))


def _words(value: object) -> str:
    """A stored state or code as words; ``—`` for none."""
    return shown(value).replace("_", " ")


def _text(column: ColumnIR, value: Any, labels: Labels, *, technical: bool = False) -> str:
    if value is None or value == "":
        return EMPTY
    if column.kind == "date":
        return date_text(value)
    if column.kind == "datetime":
        return timestamp(value)
    if column.kind == "actor":
        return actor_label(labels, value, technical=technical)
    if column.kind in ("enum", "state"):
        return _words(value)
    if column.kind == "bool":
        return format_value(value)
    return shown(value)


def cells(
    register: Register, row: Mapping[str, Any], labels: Labels, list_name: str = "all"
) -> tuple[str, ...]:
    """One text per column, by its kind (dates, actors, states and enums in plain words)."""
    wanted = _shown_columns(register.record, list_name)
    return tuple(_text(c, row.get(c.name), labels) for c in wanted)


def _name_of(record: RecordIR, source: str, column: str) -> str | None:
    """The row's field that holds this envelope or typed column."""
    return next((c.name for c in record.columns if (c.source, c.column) == (source, column)), None)


def _meets(record: RecordIR, term: Term, row: Mapping[str, Any], today: str) -> bool:
    """``term`` on a held row, as the database judges it: a NULL compares with nothing. A term
    on the day is not judged without one (an older server sends none), so its flag counts no row."""
    name = _name_of(record, term.source, term.column)
    if name is None or name not in row or (term.today and not today):
        return False
    value = row[name]
    if term.op == "null":
        return value is None
    if value is None:
        return False
    if term.op == "not_null":
        return True
    wanted: Sequence[Any] = (today,) if term.today else term.values
    if any(c.name == name and c.kind == "decimal" for c in record.columns):
        value, wanted = Decimal(value), [Decimal(str(w)) for w in wanted]
    if term.op == "in":
        return value in wanted
    return _COMPARE[term.op](value, wanted[0])


def _count(record: RecordIR, flag: FilterIR, rows: Sequence[Mapping[str, Any]], today: str) -> int:
    return sum(1 for row in rows if all(_meets(record, t, row, today) for t in flag.terms))


def summary(
    register: Register,
    rows: Sequence[Mapping[str, Any]],
    total: int,
    *,
    today: str,
    filters: Mapping[str, str] | None = None,
) -> str:
    """``5 scaffolds: 2 In Use, 1 Modify; 1 overdue``: the states in the workflow's order, then each
    flag filter some held row meets (its terms, on ``today``), then the filters that are set."""
    record = register.record
    text = f"{total} {record.noun if total == 1 else record.plural}"
    if total:
        state = next((c.name for c in record.columns if c.kind == "state"), "")
        counts = Counter(row[state] for row in rows if row.get(state) is not None)
        known = [s for s in record.states if s in counts]
        ordered = [*known, *sorted(s for s in counts if s not in record.states)]
        if ordered:
            text += ": " + ", ".join(f"{counts[s]} {_words(s)}" for s in ordered)
        for flag in record.filters:
            met = _count(record, flag, rows, today) if flag.kind == "flag" else 0
            if met:
                text += f"; {met} {flag.label.lower()}"
    named: list[str] = []
    for flt in record.filters:
        value = (filters or {}).get(flt.name)
        if value is None:
            continue
        if flt.kind == "choice":
            named.append(f"{flt.label.lower()} {_words(value)}")
        elif flt.kind == "ref":
            named.append(f"{flt.label.lower()} {value}")  # a key, as typed
        elif value == "true":
            named.append(f"{flt.label.lower()} only")
    return ", ".join([text, *named])


# --- the record page -----------------------------------------------------------------------------


def page(
    register: Register, detail: KitDetail, labels: Labels, *, technical: bool, panel: bool = False
) -> Page:
    """The record's page: identity, state, the detail columns with a value under the record's
    section titles (one group when it declares none), then the children and the computed tables."""
    record, row = register.record, detail.row
    key = _name_of(record, "envelope", "key")
    title = _name_of(record, "envelope", "title")
    state = next((c.name for c in record.columns if c.kind == "state"), None)
    head = {key, title, state}
    every = record.detail or tuple(c.name for c in record.columns)
    sections: list[Section] = []
    for heading, names_of in record.sections or ((DETAILS_HEADING, every),):
        lines: list[Prop] = []
        for column in _named(record, names_of):
            text = _text(column, row.get(column.name), labels, technical=technical)
            if column.name not in head and text.strip() and text != EMPTY:
                lines.append(Prop(column.label, text))
        if lines:
            sections.append(Section(heading, tuple(lines)))
    if technical:
        sections.append(Section(TECHNICAL_HEADING, (prop("Version", row.get("version")),)))
    for child in record.children:
        names = tuple(c.label for c in child.columns)
        rows = [
            TableRow(
                names,
                tuple(
                    _text(c, item.get(c.name), labels, technical=technical) for c in child.columns
                ),
            )
            for item in detail.children.get(child.name, ())
        ]
        note = "" if rows else f"No {child.label.lower()} yet"
        items = limited(rows, PANEL_ROWS if panel else None)
        sections.append(Section(child.label, items, note))
    for extra in detail.sections:
        table = [TableRow(extra.columns, cells_of) for cells_of in extra.rows]
        lead = (extra.note,) if extra.note else ()
        shown_rows = limited(table, PANEL_ROWS if panel else None)
        sections.append(Section(extra.heading, (*lead, *shown_rows)))
    facts: list[str] = []
    if panel:
        for column in _shown_columns(record, "all"):
            value = row.get(column.name)
            if column.name not in head and value is not None and value != "":
                facts.append(f"{column.label} {_text(column, value, labels, technical=technical)}")
    return Page(
        identity=identity_line(shown(row.get(key or "")), str(row.get(title or "") or "")),
        state=state_line(stated(_words(row.get(state)))) if state else "",
        sections=tuple(sections),
        summary=join_facts(*facts[:PANEL_ROWS]),
    )
