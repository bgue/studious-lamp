"""The conformance suite every kit module runs (``docs/build-spec/module-kit.md`` section 1).

A module says what only its author knows in a :class:`KitCase`; ``kit_tests(case)`` gives the
test class. Each rule runs the module's real commands and reads on an empty ledger, and each
failure reads ``rule <name>: ...``. :func:`check` runs one rule, for a test of the suite itself.

One case covers one record that is acted on: the one ``make`` makes. A value of ``answers`` may
be a function of the :class:`~tl_testkit.kit.world.KitWorld`, for what only a run knows (the id
of a record a command takes).
"""

from __future__ import annotations

import csv
import importlib.util
import io
import json
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema, open_uow, rebuild_projections
from tl_core import confidentiality as cf
from tl_core.actions import allowed_actions
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor, normalise_word
from tl_core.kit import reads, registry
from tl_core.kit.engine import closed_text
from tl_core.kit.errors import MSG_STALE, KitStateError
from tl_core.kit.offers import readable_types
from tl_core.ledger import ConcurrencyError
from tl_core.modules import ModuleSpec, load_modules, use_modules
from tl_core.services.errors import (
    RecordNotFoundError,
    ServiceError,
    UnsupportedRecordTypeError,
)
from tl_core.util import new_ulid
from tl_schema.kit.ir import CommandIR, KitModule, RecordIR
from tl_schema.kit.load import load_module
from tl_schema.modules import ModuleRoot
from tl_schema.resources import schema_root
from tl_tui import kit_ui
from tl_tui.display import Labels

from tl_testkit.kit.review import review_lines
from tl_testkit.kit.world import LEAD, OTHER_SCOPE, READER, SCOPE, WORKER, KitWorld

__all__ = ["KitCase", "RULES", "check", "kit_tests", "review_lines"]

MAX_LINE = 100
#: The types a "wrong type" id may have, the first the module does not declare.
_OTHER_TYPES = ("awp.IWP", "engineering.Tag")


@dataclass(frozen=True)
class KitCase:
    """What only the author knows."""

    spec: Callable[[], ModuleSpec]
    make: Callable[[KitWorld], str]  # a record in its first state: its id
    answers: Mapping[str, Mapping[str, Any]]  # valid inputs per command
    paths: Mapping[str, tuple[str, ...]]  # state -> commands that reach it from ``make``
    #: event type -> who appends it, for a declared event no command reaches (a job, an import)
    unreached: Mapping[str, str] = field(default_factory=dict[str, str])


class _Suite:
    """One case on one empty ledger."""

    def __init__(self, case: KitCase, spec: ModuleSpec, db: DbTarget) -> None:
        kit = spec.kit
        assert kit is not None, "the spec has no kit declaration"
        self.case = case
        self.spec = spec
        self.kit: KitModule = kit
        self.world = KitWorld(db, kit.name)

    # --- running commands -------------------------------------------------------------------

    def fields(self, name: str) -> dict[str, Any]:
        given = self.case.answers.get(name, {})
        return {k: v(self.world) if callable(v) else v for k, v in given.items()}

    def make(self) -> str:
        return self.case.make(self.world)

    def act(
        self,
        command: CommandIR,
        record_id: str,
        *,
        who: str = LEAD,
        scope: str = SCOPE,
        version: int | None = None,
        fields: dict[str, Any] | None = None,
    ) -> Any:
        given = self.fields(command.name) if fields is None else fields
        if command.target:
            given = {**given, command.target: record_id}
            if version is not None:
                given["expected_version"] = version
        return self.world.call(command.name, who=who, scope=scope, **given)

    def state(self, record_id: str) -> str:
        found = self.world.scalar("SELECT status FROM cur_core_record WHERE id = :i", i=record_id)
        if found is not None:
            return str(found)
        states = self.record_of(record_id).states
        return states[0] if states else ""

    def record_of(self, record_id: str) -> RecordIR:
        found = self.world.scalar("SELECT type FROM cur_core_record WHERE id = :i", i=record_id)
        for record in self.kit.records:
            if record.record_type == found:
                return record
        raise AssertionError(f"make gave a {found}, which is no record of the module")

    def acted(self) -> RecordIR:
        """The record ``make`` makes; every command with a target acts on it."""
        record = self.record_of(self.make())
        for command in self.kit.commands:
            if command.target and command.record != record.name:
                raise AssertionError(
                    f"{command.name} acts on {command.record}, but make gives a {record.name}: "
                    "one case covers one acted record"
                )
        return record

    def states(self) -> tuple[str, ...]:
        return self.acted().states or ("",)

    def reach(self, state: str) -> str:
        record_id = self.make()
        first = self.record_of(record_id).states[:1]
        path = self.case.paths.get(state)
        if path is None:
            assert state == "".join(first), f"paths has no way to the state {state!r}"
            path = ()
        for name in path:
            self.act(self.kit.command(name), record_id)
        assert self.state(record_id) == state, (
            f"paths[{state!r}] reaches the state {self.state(record_id)!r}"
        )
        return record_id

    def acts(self) -> tuple[CommandIR, ...]:
        return tuple(c for c in self.kit.commands if c.target)

    def creates(self) -> tuple[CommandIR, ...]:
        return tuple(c for c in self.kit.commands if not c.target)

    def walk(self) -> None:
        """Every create, and every act from every state it takes, each on its own record."""
        for command in self.creates():
            self.act(command, "")
        self.make()
        for command in self.acts():
            for state in command.states or ("",):
                self.act(command, self.reach(state))

    def refusal(self, run: Callable[[], Any]) -> Exception | None:
        """The service refusal ``run`` raises, ``None`` when it succeeds."""
        try:
            run()
        except (ServiceError, ConcurrencyError) as exc:
            return exc
        return None

    def wrong_type_id(self) -> str:
        mine = {r.record_type for r in self.kit.records}
        installed = {t for spec in load_modules() for t in spec.record_types}
        return self.world.record(next(t for t in _OTHER_TYPES if t in installed - mine))

    # --- reads ------------------------------------------------------------------------------

    @contextmanager
    def reading(self, who: str = LEAD) -> Iterator[tuple[Any, cf.Viewer]]:
        with open_uow(self.world.db, readonly=True) as uow:
            viewer = cf.viewer_for_actor(uow.conn(), f"user:{who}")
            with cf.use_viewer(viewer):
                yield uow, viewer

    def page(
        self,
        record: RecordIR,
        list_name: str = "all",
        limit: int = 500,
        filters: Mapping[str, str] | None = None,
    ) -> reads.KitPage:
        with self.reading() as (uow, viewer):
            return reads.list_register(
                uow.conn(),
                record,
                SCOPE,
                today=date.today().isoformat(),
                list_name=list_name,
                filters=filters,
                limit=limit,
                viewer=viewer,
            )

    def detail(self, record: RecordIR, key: str) -> reads.KitDetail | None:
        with self.reading() as (uow, viewer):
            return reads.read_register(uow.conn(), self.kit, record, SCOPE, key, viewer=viewer)

    def key(self, record_id: str) -> str:
        return str(self.world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record_id))

    def options(self, command: CommandIR, name: str) -> set[str]:
        wanted = next(i for i in command.inputs if i.name == name)
        with self.reading() as (uow, viewer):
            holder = holder_for_actor(uow.conn(), f"user:{LEAD}")
            types = readable_types(uow.conn(), holder, wanted, SCOPE)
            found = reads.record_options(
                uow.conn(), wanted, SCOPE, types=types, limit=500, viewer=viewer
            )
        return {o.id for o in found}

    def registers(self) -> tuple[registry.Register, ...]:
        return tuple(r for r in registry.registers() if r.kit == self.kit)


# --- the rules -----------------------------------------------------------------------------------


def _package_dir(kit: KitModule) -> Path:
    found = importlib.util.find_spec(f"tl_mod_{kit.name}")
    assert found is not None and found.origin is not None, f"tl_mod_{kit.name} is not importable"
    return Path(found.origin).parent


def _kit_file(kit: KitModule) -> Path:
    return _package_dir(kit) / "_kit.py"


def _module_root(kit: KitModule) -> ModuleRoot:
    """``schema/modules/<name>`` beside the package, else the installed schema."""
    for parent in _package_dir(kit).parents:
        directory = parent / "schema" / "modules" / kit.name
        if (directory / "module.yaml").is_file():
            return ModuleRoot(kit.name, directory)
    return ModuleRoot(kit.name, schema_root() / "modules" / kit.name)


def review(s: _Suite) -> None:
    lines = review_lines(s.kit)
    assert not lines, "the review lists still need:\n" + "\n".join(lines)


def events_declared(s: _Suite) -> None:
    root = _module_root(s.kit)
    source = load_module(root, root.directory.parent.parent / "fixtures" / "workflows")
    missing = sorted(set(source.events) - {e.event_type for e in s.kit.events})
    assert not missing, (
        f"no entry under events in kit.yaml for {', '.join(missing)}: its first append would "
        "move no row and no version"
    )


def generated_lines(s: _Suite) -> None:
    text = _kit_file(s.kit).read_text(encoding="utf-8")
    long = [str(n) for n, line in enumerate(text.splitlines(), 1) if len(line) > MAX_LINE]
    assert not long, (
        f"_kit.py line {', '.join(long)} is longer than {MAX_LINE} characters (ruff E501): "
        "shorten that doc or label in kit.yaml"
    )


def commands_work(s: _Suite) -> None:
    known = {c.name for c in s.kit.commands}
    named = {*s.case.answers, *(n for path in s.case.paths.values() for n in path)}
    assert named <= known, f"answers or paths name no command: {sorted(named - known)}"
    s.acted()
    for command in s.creates():
        made = s.act(command, "")
        record = s.kit.record(command.record)
        assert s.record_of(made.stream_id) == record, f"{command.name} made another record"
        if record.states:
            assert s.state(made.stream_id) == record.states[0], (
                f"{command.name} did not leave the record in {record.states[0]}"
            )
        if record.slug:
            found = s.detail(record, s.key(made.stream_id))
            assert found is not None, f"{command.name} made a record its register does not show"
    for command in s.acts():
        for state in command.states or ("",):
            record_id = s.reach(state)
            before = s.world.version(record_id)
            try:
                result = s.act(command, record_id, version=before)
            except (ServiceError, ConcurrencyError) as exc:
                raise AssertionError(
                    f"{command.name} is refused in {state}, a state it takes: {exc}"
                ) from exc
            assert result.version == s.world.version(record_id) > before, (
                f"{command.name} in {state} did not move the record's version"
            )
            types = [e.event_type for e in result.events]
            assert not command.event or command.event in types, (
                f"{command.name} in {state} appended no {command.event}"
            )


def other_states(s: _Suite) -> None:
    record = s.acted()
    for state in s.states():
        closed = [c for c in s.acts() if state not in c.states or state in record.closed]
        if not record.states or not closed:
            continue
        record_id = s.reach(state)
        for command in closed:
            before = s.world.event_count()
            exc = s.refusal(lambda: s.act(command, record_id))  # noqa: B023
            assert exc is not None, f"{command.name} ran on a {record.noun} that is {state}"
            if command.kind != "custom":
                text = str(exc)
                assert (
                    text == closed_text(record, state) or f"does not take {command.name}" in text
                ), f"{command.name} in {state} is refused, but not for its state: {text}"
            assert s.world.event_count() == before, f"{command.name} appended though refused"


def stale_version(s: _Suite) -> None:
    for command in s.acts():
        if "expected_version" not in s.world.command_row(command.name).model.model_fields:
            continue
        state = (command.states or ("",))[0]
        record_id = s.reach(state)
        before = s.world.event_count()
        version = s.world.version(record_id) + 1
        exc = s.refusal(lambda: s.act(command, record_id, version=version))  # noqa: B023
        assert exc is not None, f"{command.name} ran on a version the record does not have"
        assert (
            str(exc) == MSG_STALE
            or isinstance(exc, ConcurrencyError)
            or "Stale" in type(exc).__name__
        ), f"{command.name} with a stale version is refused for another reason: {exc}"
        assert s.world.event_count() == before, f"{command.name} appended though refused"


def _answer(s: _Suite, run: Callable[[], Any]) -> tuple[str, str]:
    exc = s.refusal(run)
    return ("ran", "") if exc is None else (type(exc).__name__, str(exc))


def _alike(command: CommandIR, what: str, answers: Mapping[str, tuple[str, str]]) -> None:
    missing = answers["missing"]
    assert missing[0] == RecordNotFoundError.__name__, (
        f"{command.name} with a missing {what} answers {missing}, not 'record not found'"
    )
    for name, answer in answers.items():
        assert answer == missing, (
            f"{command.name} answers a {name} {what} as {answer}, a missing one as {missing}"
        )


def not_found(s: _Suite) -> None:
    for command in s.acts():
        state = (command.states or ("",))[0]
        record_id = s.reach(state)
        fields = s.fields(command.name)

        def run(target: str, scope: str = SCOPE) -> tuple[str, str]:
            return _answer(
                s,
                lambda: s.act(command, target, scope=scope, fields=fields),  # noqa: B023
            )

        answers = {
            "missing": run(new_ulid()),
            "wrong type": run(s.wrong_type_id()),
            "other project's": run(record_id, OTHER_SCOPE),
        }
        hidden = s.reach(state)
        if s.world.hide(hidden):
            assert not s.world.readable(hidden), f"the suite could not hide a {command.record}"
            answers["hidden"] = run(hidden)
        _alike(command, "record", answers)
    for command in s.kit.commands:
        for item in command.inputs:
            if item.kind != "record" or item.name not in s.case.answers.get(command.name, {}):
                continue
            target = s.reach((command.states or ("",))[0]) if command.target else ""

            def give(value: str, scope: str = SCOPE) -> tuple[str, str]:
                fields = {**s.fields(command.name), item.name: value}  # noqa: B023
                return _answer(
                    s,
                    lambda: s.act(command, target, scope=scope, fields=fields),  # noqa: B023
                )

            answers = {"missing": give(new_ulid()), "wrong type": give(s.wrong_type_id())}
            if not command.target:
                answers["other project's"] = give(s.fields(command.name)[item.name], OTHER_SCOPE)
            value = s.fields(command.name)[item.name]
            if s.world.hide(value):
                answers["hidden"] = give(value)
            _alike(command, item.label, answers)


def word_missing(s: _Suite) -> None:
    record_id = s.reach(s.states()[0])
    for command in s.kit.commands:
        level = normalise_word(s.world.command_row(command.name).access)
        short = [READER, *([WORKER] if level in ("controller", "admin") else [])]
        for who in short:
            holds = "only reads" if who == READER else "is a plain user"
            for target in (record_id, new_ulid()) if command.target else ("",):
                exc = s.refusal(lambda: s.act(command, target, who=who))  # noqa: B023
                assert isinstance(exc, ForbiddenError), (
                    f"{command.name} (word {command.word}) is not refused for its word to a person "
                    f"who {holds}: {exc or 'it ran'}"
                )


def _offers(s: _Suite, record_id: str, who: str) -> list[str]:
    with s.reading(who) as (uow, _):
        found = allowed_actions(
            uow,
            record_id,
            actor=f"user:{who}",
            holds=lambda level: False,
            holder=holder_for_actor(uow.conn(), f"user:{who}"),
        )
    return [o.command for o in found.actions]


def offers(s: _Suite) -> None:
    record = s.acted()
    mine = {c.name: c for c in s.acts()}
    state_errors: set[type[Exception]] = {KitStateError, UnsupportedRecordTypeError}
    for command in s.acts():
        outside = [x for x in record.states if x not in command.states and x not in record.closed]
        if outside:  # the module's own class of a state refusal
            try:
                record_id = s.reach(outside[0])
            except (ServiceError, ConcurrencyError):
                continue  # this path runs through a refusal: the loop below meets it
            exc = s.refusal(lambda: s.act(command, record_id))  # noqa: B023
            if exc is not None:
                state_errors.add(type(exc))
                break
    for state in s.states():
        for who in (LEAD, WORKER, READER):
            record_id = s.reach(state)
            offered = _offers(s, record_id, who)
            assert set(offered) <= set(mine), f"{state} offers no command of the module: {offered}"
            if who == LEAD:
                expected = {
                    c.name
                    for c in mine.values()
                    if state in (c.states or ("",))
                    and state not in record.closed
                    and normalise_word(c.word) != "admin"
                }
                assert set(offered) == expected, (
                    f"a {record.noun} that is {state} offers {sorted(offered)}, "
                    f"but takes {sorted(expected)}"
                )
            for name in offered:
                fresh = s.reach(state)
                exc = s.refusal(lambda: s.act(mine[name], fresh, who=who))  # noqa: B023
                refused = (ForbiddenError, *state_errors)
                assert not isinstance(exc, refused), (
                    f"{name} is offered to {who} on a {record.noun} that is {state} and then "
                    f"refused for its state or word: {exc}"
                )


def _tables(kit: KitModule) -> list[str]:
    names = [r.table for r in kit.records]
    names += [c.table for r in kit.records for c in r.children]
    names += [t for e in kit.events for t in (*(op.table for op in e.ops), *e.tables)]
    return list(dict.fromkeys(names))


def _dump(s: _Suite) -> dict[str, list[str]]:
    found = {
        table: sorted(repr(sorted(row.items())) for row in s.world.rows(f"SELECT * FROM {table}"))
        for table in _tables(s.kit)
    }
    types = {r.record_type for r in s.kit.records}
    found["cur_core_record"] = sorted(
        repr(sorted(row.items()))
        for row in s.world.rows("SELECT * FROM cur_core_record")
        if row["type"] in types
    )
    return found


def rebuild(s: _Suite) -> None:
    s.walk()
    live = _dump(s)
    rebuild_projections(s.world.db)
    again = _dump(s)
    differ = [table for table in live if live[table] != again[table]]
    assert not differ, f"rows after a rebuild differ from the live rows in {', '.join(differ)}"


def events_reached(s: _Suite) -> None:
    s.walk()
    declared = {e.event_type for e in s.kit.events}
    reached = {str(r["event_type"]) for r in s.world.rows("SELECT event_type FROM events")}
    missing = sorted(declared - reached - set(s.case.unreached))
    assert not missing, (
        f"no command in paths and answers reached {', '.join(missing)}; "
        "reach it or name it in KitCase.unreached with who appends it"
    )
    wrong = sorted(set(s.case.unreached) - (declared - reached))
    assert not wrong, f"unreached names an event that is reached or not declared: {wrong}"


def _text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _deepest(s: _Suite) -> str:
    """The state with the longest path: its record has the most behind it."""
    return max(s.states(), key=lambda x: len(s.case.paths.get(x, ())))


def register_reads(s: _Suite) -> None:
    s.walk()
    made = [s.reach(s.states()[0]), s.reach(_deepest(s))]
    for register in s.registers():
        record = register.record
        page = s.page(record)
        keys = [r[_key_name(record)] for r in page.rows]
        assert page.total == len(page.rows) > 0, f"no {record.noun} to read in {record.slug}"
        state_column = next((c.name for c in record.columns if c.kind == "state"), "")
        for record_id in made:
            if s.record_of(record_id) != record:
                continue
            key = s.key(record_id)
            assert key in keys, f"the list of {record.slug} lacks {key}"
            found = s.detail(record, key)
            assert found is not None and found.row["id"] == record_id, f"no detail for {key}"
            if state_column:
                assert found.row[state_column] == s.state(record_id), f"{key}: wrong state shown"
        assert s.detail(record, "no-such-key") is None, "a missing key has a detail"
        assert s.page(record, limit=1).total == page.total, "the total follows the limit"
        for listing in record.lists:
            ids = {r["id"] for r in s.page(record, listing.name).rows}
            assert ids <= {r["id"] for r in page.rows}, f"list {listing.name} shows more than all"
        for flt in record.filters:
            if flt.kind == "flag":
                narrowed = s.page(record, filters={flt.name: "true"})
                assert narrowed.total <= page.total, f"filter {flt.name} widens the list"
                continue
            term = flt.terms[0]
            shown = next(
                (
                    c.name
                    for c in record.columns
                    if (c.source, c.column) == (term.source, term.column)
                ),
                None,
            )
            for value in flt.choices:
                s.page(record, filters={flt.name: value})
            for row in page.rows:
                if shown is None or row[shown] is None:
                    continue
                value = _text(row[shown])
                assert not flt.choices or value in flt.choices, (
                    f"filter {flt.name} does not offer {value!r}, which a {record.noun} has"
                )
                narrowed = s.page(record, filters={flt.name: value})
                assert row["id"] in {r["id"] for r in narrowed.rows}, (
                    f"filter {flt.name}={value} loses a {record.noun} that has it"
                )
                assert all(_text(r[shown]) == value for r in narrowed.rows), (
                    f"filter {flt.name}={value} lets other values through"
                )
        _exports(record, page)


def _key_name(record: RecordIR) -> str:
    return next(c.name for c in record.columns if (c.source, c.column) == ("envelope", "key"))


def _exports(record: RecordIR, page: reads.KitPage) -> None:
    key = _key_name(record)
    keys = [str(r[key]) for r in page.rows]
    as_csv = reads.export_register(record, page, "csv")
    as_jsonl = reads.export_register(record, page, "jsonl")
    assert [r[key] for r in csv.DictReader(io.StringIO(as_csv))] == keys, "csv loses a record"
    assert [json.loads(line)[key] for line in as_jsonl.splitlines()] == keys, "jsonl loses one"
    for row in page.rows:
        assert row["id"] not in as_csv + as_jsonl or row["id"] in keys, "an export carries an id"


def _left_out(s: _Suite, record: RecordIR, hidden: str, key: str, before: int) -> None:
    for name in ("all", *(li.name for li in record.lists if li.name != "all")):
        page = s.page(record, name)
        assert hidden not in {r["id"] for r in page.rows}, f"list {name} shows a hidden record"
    page = s.page(record)
    assert page.total == before - 1, "the total counts a hidden record"
    assert s.detail(record, key) is None, "the detail shows a hidden record"
    assert key not in reads.export_register(record, page, "csv"), "an export holds a hidden one"
    for command in s.kit.commands:
        for item in command.inputs:
            if item.kind == "record" and record.record_type in item.record_types:
                assert hidden not in s.options(command, item.name), (
                    f"the {item.label} picker offers a hidden record"
                )


def _reference_columns(s: _Suite, record: RecordIR) -> None:
    for column in record.columns:
        if column.source not in ("ref_key", "ref_title"):
            continue
        record_id = s.reach(_deepest(s))
        if s.record_of(record_id) != record:
            continue
        referenced = s.world.scalar(
            f"SELECT {column.column} FROM {record.table} WHERE id = :i", i=record_id
        )
        if referenced is None or not s.world.hide(str(referenced)):
            continue
        row = next((r for r in s.page(record).rows if r["id"] == record_id), None)
        assert row is None or row[column.name] is None, (
            f"column {column.name} names a record the reader may not read"
        )


def hidden_left_out(s: _Suite) -> None:
    s.walk()
    for register in s.registers():
        record = register.record
        if record.hidden.kind == "open":
            continue
        acted = record == s.acted()
        visible = s.reach(_deepest(s)) if acted else s.page(record).rows[0]["id"]
        s.make()
        key = s.key(visible)
        found = s.detail(record, key)
        assert found is not None, f"no detail for {key} before it is hidden"
        children = [
            row["id"]
            for child in record.children
            if child.record
            for row in found.children[child.name]
        ]
        before = s.page(record).total
        assert s.world.hide(visible) and not s.world.readable(visible), (
            f"a {record.noun} could not be hidden: nothing classes it, so everyone reads it"
        )
        _left_out(s, record, visible, key, before)
        for child_id in children:
            assert not s.world.readable(child_id), "a child of a hidden record is still readable"
        _reference_columns(s, record)
    _hidden_options(s)


def _hidden_options(s: _Suite) -> None:
    """A record a command may name, hidden, is offered by no picker."""
    for command in s.kit.commands:
        for item in command.inputs:
            if item.kind != "record" or item.name not in s.case.answers.get(command.name, {}):
                continue
            value = s.fields(command.name)[item.name]
            assert value in s.options(command, item.name), (
                f"the {item.label} picker lacks a record the answers name"
            )
            if s.world.hide(value):
                assert value not in s.options(command, item.name), (
                    f"the {item.label} picker offers a hidden record"
                )


def _typed(fields: Mapping[str, Any]) -> dict[str, str]:
    """The answers as a person types them into a form."""
    found: dict[str, str] = {}
    for name, value in fields.items():
        if value is None:
            continue
        if isinstance(value, bool):
            found[name] = "yes" if value else "no"
        elif isinstance(value, datetime | date):
            found[name] = value.isoformat()
        else:
            found[name] = str(value)
    return found


def screens(s: _Suite) -> None:
    s.walk()
    labels = Labels()
    today = date.today().isoformat()
    records = {state: s.reach(state) for state in s.states()}
    for register in s.registers():
        record = register.record
        for name in ("all", *(li.name for li in record.lists)):
            headers = kit_ui.columns(register, name)
            assert headers and set(kit_ui.drop_order(register, name)) <= set(headers), name
            for row in s.page(record, name).rows:
                assert len(kit_ui.cells(register, row, labels, name)) == len(headers)
        keys = kit_ui.filter_keys(register)
        assert all(keys.values()) and len(set(keys.values())) == len(keys), "filter keys run out"
        page = s.page(record)
        for filters in (None, *({f.name: (*f.choices, "true")[0]} for f in record.filters)):
            line = kit_ui.summary(register, page.rows, page.total, today=today, filters=filters)
            assert line.startswith(f"{page.total} "), line
        for state, record_id in records.items():
            if s.record_of(record_id) != record:
                continue
            key = s.key(record_id)
            detail = s.detail(record, key)
            assert detail is not None
            for technical in (False, True):
                for panel in (False, True):
                    built = kit_ui.page(register, detail, labels, technical=technical, panel=panel)
                    assert key in built.identity, f"the page of {key} does not name it"
                    assert state.replace("_", " ") in built.state, f"the page lacks {state}"
        rows = kit_ui.action_rows(register)
        bound = [row.key for row in rows.values()]
        assert all(bound) and len(set(bound)) == len(bound), "action keys run out"
        for command in register.acts:
            state = (command.states or ("",))[0]
            record_id = records[state]
            typed = _typed(s.fields(command.name))
            built_command = rows[command.name].build(typed, record_id, s.world.version(record_id))
            assert type(built_command).__name__ == command.name
        forms = {row.command: row for row in kit_ui.create_rows(register)}
        for command in register.creates:
            made = forms[command.name].build(_typed(s.fields(command.name)))
            assert type(made).__name__ == command.name


RULES: Mapping[str, Callable[[_Suite], None]] = {
    "review_lines": review,
    "events_declared": events_declared,
    "generated_lines": generated_lines,
    "commands_work": commands_work,
    "other_states": other_states,
    "stale_version": stale_version,
    "not_found": not_found,
    "word_missing": word_missing,
    "offers": offers,
    "rebuild": rebuild,
    "events_reached": events_reached,
    "register_reads": register_reads,
    "hidden_left_out": hidden_left_out,
    "screens": screens,
}
#: Rules that only read the declaration's files.
_STATIC = frozenset({"review_lines", "events_declared", "generated_lines"})


def check(case: KitCase, rule: str, db: DbTarget) -> None:
    """Run one rule on the empty target ``db``; every failure reads ``rule <name>: ...``."""
    try:
        spec = case.spec()
        others = [m for m in load_modules() if m.name != spec.name]
        with use_modules([*others, spec]):
            suite = _Suite(case, spec, db)
            if rule not in _STATIC:
                lines = review_lines(suite.kit)
                assert not lines, "the review lists still need:\n" + "\n".join(lines)
                create_schema(db)
                suite.world.people()
            RULES[rule](suite)
    except AssertionError as exc:
        raise AssertionError(f"rule {rule}: {exc}") from exc
    except Exception as exc:
        raise AssertionError(f"rule {rule}: {type(exc).__name__}: {exc}") from exc


def kit_tests(case: KitCase) -> type:
    """A class of tests for the module's test file: ``TestConformance = kit_tests(CASE)``."""

    class KitConformance:
        @pytest.mark.parametrize("rule", list(RULES))
        def test_rule(self, rule: str, new_db: Callable[[], DbTarget]) -> None:
            check(case, rule, new_db())

    return KitConformance
