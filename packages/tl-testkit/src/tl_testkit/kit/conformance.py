"""The conformance suite every kit module runs (``docs/build-spec/module-kit.md`` section 1).

A module says what only its author knows in a :class:`KitCase`; ``kit_tests(case)`` gives the
test class. Each rule runs the module's real commands and reads on an empty ledger, and each
failure reads ``rule <name>: ...``. :func:`check` runs one rule, for a test of the suite itself.

One case covers one record that is acted on: the one ``make`` makes. A module that acts on several
records gives one case each, ``kit_tests(first, second)``. A value of ``answers`` may
be a function of the :class:`~tl_testkit.kit.world.KitWorld`, for what only a run knows (the id
of a record a command takes).

Commands run as ``lead``, who reads no restricted record. A command that refuses such a person
names ``CLEARED`` in ``KitCase.actors``.
"""

from __future__ import annotations

import csv
import importlib.util
import io
import json
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
from datetime import date, datetime
from functools import cache
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import bindparam
from sqlalchemy import text as sql_text
from tl_adapters.db import DbTarget, create_schema, open_uow, rebuild_projections
from tl_api.errors import ApiError
from tl_api.routes import registers as register_routes
from tl_core import confidentiality as cf
from tl_core.actions import allowed_actions
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor, holds_word, normalise_word
from tl_core.kit import reads, registry
from tl_core.kit.engine import closed_text
from tl_core.kit.errors import MSG_STALE, KitStateError
from tl_core.kit.offers import readable_types
from tl_core.ledger import ConcurrencyError
from tl_core.modules import ModuleSpec, load_modules, use_modules
from tl_core.services import queries
from tl_core.services.errors import (
    RecordNotFoundError,
    ServiceError,
    UnsupportedRecordTypeError,
)
from tl_core.util import new_ulid
from tl_schema.kit.ir import CommandIR, FilterIR, InputIR, KitModule, RecordIR
from tl_schema.kit.load import load_module
from tl_schema.modules import ModuleRoot
from tl_schema.resources import schema_root
from tl_tui import kit_ui
from tl_tui.display import Labels

from tl_testkit.kit.review import review_lines
from tl_testkit.kit.world import (
    CLEARED,
    LEAD,
    OTHER_SCOPE,
    READER,
    SCOPE,
    WORKER,
    KitWorld,
)

__all__ = ["KitCase", "RULES", "UNION", "check", "check_union", "kit_tests", "review_lines"]

MAX_LINE = 100
#: The types a "wrong type" id may have, the first the module does not declare.
_OTHER_TYPES = ("awp.IWP", "engineering.Tag", "awp.CWA")
#: ``KitCase.exempt``: the key of a record input plus this leaves out its wrong type alone.
_WRONG_TYPE = " wrong type"
#: ``KitCase.exempt``: an act's name plus one of these: the act writes another stream, so the
#: record's version stays; the act is offered by a rule of its own.
_VERSION, _OFFERS = " version", " offers"
#: The most records hidden together with one above them.
MAX_BELOW = 1000


@dataclass(frozen=True)
class KitCase:
    """What only the author knows."""

    spec: Callable[[], ModuleSpec]
    make: Callable[[KitWorld], str]  # a record in its first state: its id
    answers: Mapping[str, Mapping[str, Any]]  # valid inputs per command
    paths: Mapping[str, tuple[str, ...]]  # state -> commands that reach it from ``make``
    #: event type -> who appends it, for a declared event no command reaches (a job, an import)
    unreached: Mapping[str, str] = field(default_factory=dict[str, str])
    #: why a check cannot be made (never blank): ``"<Record>"`` (a record that is not ``open``
    #: and that ``make`` and ``paths`` make no row of), ``"<Command>.<input>"`` (a record nothing
    #: hides), ``"<Record>.<column>"`` or ``"<Record>.<child>.<column>"`` (a reference column
    #: that ``make`` and ``paths`` leave empty). ``"<Command>.<input> wrong type"``: the handler
    #: takes a record of a type off the input's list, so that one leg of ``not_found`` is not tried.
    #: ``"<Command> version"`` and ``"<Command> offers"``: see ``_VERSION`` and ``_OFFERS``
    exempt: Mapping[str, str] = field(default_factory=dict[str, str])
    #: state -> how to bring a record of ``make`` there, only for a state that no command of the
    #: kit reaches and ``paths`` does not name: through the workflow transition, never a row write
    moves: Mapping[str, Callable[[KitWorld, str], None]] = field(
        default_factory=dict[str, Callable[[KitWorld, str], None]]
    )
    #: act -> how to bring the record ``make`` gives to where that act can run, run before the path
    #: to the state, by every rule that runs the act
    before: Mapping[str, Callable[[KitWorld, str], None]] = field(
        default_factory=dict[str, Callable[[KitWorld, str], None]]
    )
    #: command -> who runs it in place of ``lead``: ``CLEARED``, who reads restricted records and
    #: holds the module's ``superuser``. Only for a command that refuses an uncleared person. The
    #: refusals of ``not_found``, ``word_missing`` and the offers of others are asked as before
    actors: Mapping[str, str] = field(default_factory=dict[str, str])


class _Suite:
    """One case on one empty ledger."""

    def __init__(
        self, case: KitCase, spec: ModuleSpec, db: DbTarget, partial: bool = False
    ) -> None:
        self.partial = partial  # one of several cases: it covers its own record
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
        who: str | None = None,  # the case's actor of the command
        scope: str = SCOPE,
        version: int | None = None,
        fields: dict[str, Any] | None = None,
    ) -> Any:
        given = self.fields(command.name) if fields is None else fields
        if command.target:
            given = {**given, command.target: record_id}
            if version is not None:
                given["expected_version"] = version
        who = who or self.case.actors.get(command.name, LEAD)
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
            if not self.partial and command.target and command.record != record.name:
                raise AssertionError(
                    f"{command.name} acts on {command.record}, but make gives a {record.name}: "
                    "one case covers one acted record (kit_tests takes one case for each)"
                )
        for state in self.case.moves:
            assert state in record.states, (
                f"moves names {state!r}, which is no state of a {record.noun}"
            )
            assert state != record.states[0], (
                f"moves[{state!r}] is not used: make gives a record in that state"
            )
            assert state not in self.case.paths, (
                f"{state!r} is in paths and in moves; keep the paths entry"
            )
        acts = {c.name for c in self.kit.commands if c.target and c.record == record.name}
        stray = sorted(set(self.case.before) - acts)
        assert not stray, f"before names no act on a {record.noun}: {stray}"
        return record

    def states(self) -> tuple[str, ...]:
        """The states of the acted record; where no command acts on it, the first and those
        ``paths`` names, as nothing can reach another."""
        found = self.acted().states or ("",)
        if self.acts():
            return found
        named = {*self.case.paths, *self.case.moves}
        return (*found[:1], *(state for state in found[1:] if state in named))

    def ready(self, act: str, record_id: str) -> str:
        """``before`` of the act, on the record it is about to run on."""
        if act in self.case.before:
            self.case.before[act](self.world, record_id)
        return record_id

    def reach(self, state: str, act: str = "") -> str:
        """A record in ``state``, ready for ``act`` to run on it."""
        record_id = self.ready(act, self.make())
        first = self.record_of(record_id).states[:1]
        move = self.case.moves.get(state)
        if move is not None:
            self._move(move, state, record_id)
            return record_id
        path = self.case.paths.get(state)
        if path is None:
            assert state == "".join(first), f"paths has no way to the state {state!r}"
            path = ()
        for name in path:
            self.act(self.kit.command(name), self.ready(name, record_id))
        assert self.state(record_id) == state, (
            f"paths[{state!r}] reaches the state {self.state(record_id)!r}"
        )
        return record_id

    def _move(self, move: Callable[[KitWorld, str], None], state: str, record_id: str) -> None:
        move(self.world, record_id)
        assert self.state(record_id) == state, (
            f"moves[{state!r}] reaches the state {self.state(record_id)!r}"
        )
        transitions = self.world.rows(
            "SELECT payload FROM events WHERE stream_id = :i "
            "AND event_type = 'Workflow.Transitioned'",
            i=record_id,
        )
        payloads = [r["payload"] for r in transitions]
        assert any(
            (json.loads(p) if isinstance(p, str) else p)["to_state"] == state for p in payloads
        ), f"moves[{state!r}] set the state without a workflow transition"

    def not_moved(self, command: CommandIR, record_id: str, before: str) -> None:
        """A command that brings a record to a state of ``moves`` makes the move needless."""
        state = self.state(record_id)
        assert state == before or state not in self.case.moves, (
            f"moves[{state!r}] is not needed: {command.name} reaches that state; name it in paths"
        )

    def commands(self) -> tuple[CommandIR, ...]:
        """What this case runs: every command, or as one of several cases those that act on its
        record, that make it, and the other creates ``answers`` names."""
        if not self.partial:
            return self.kit.commands
        mine = self.acted().name
        return tuple(
            c
            for c in self.kit.commands
            if c.record == mine or (not c.target and c.name in self.case.answers)
        )

    def acts(self) -> tuple[CommandIR, ...]:
        return tuple(c for c in self.commands() if c.target)

    def creates(self) -> tuple[CommandIR, ...]:
        return tuple(c for c in self.commands() if not c.target)

    def walk(self) -> None:
        """Every create, and every act from every state it takes, each on its own record."""
        for command in self.creates():
            self.act(command, "")
        self.make()
        for command in self.acts():
            for state in command.states or ("",):
                self.act(command, self.reach(state, command.name))

    def refusal(self, run: Callable[[], Any]) -> Exception | None:
        """The service refusal ``run`` raises, ``None`` when it succeeds."""
        try:
            run()
        except (ServiceError, ConcurrencyError) as exc:
            return exc
        return None

    def wrong_type_id(self, taken: tuple[str, ...] = ()) -> str:
        """A record of a type that is neither the module's nor in ``taken``."""
        mine = {r.record_type for r in self.kit.records} | set(taken)
        installed = {t for spec in load_modules() for t in spec.record_types}
        return self.world.record(next(t for t in _OTHER_TYPES if t in installed - mine))

    # --- hiding -----------------------------------------------------------------------------

    def hide(self, record_id: str) -> tuple[str, ...]:
        """Hide the record as ``KitWorld.hide`` does, and with it every record below it that
        holds a class of its own, as the module copies the class down: the ids hidden, none when
        nothing hides the record."""
        below = self._classed_below(record_id)
        if not self.world.hide(record_id):
            return ()
        for child_id in below:
            assert self.world.hide(child_id), f"the record {child_id} below could not be hidden"
        return (record_id, *below)

    def _classed_below(self, record_id: str) -> list[str]:
        """The ids of the child records with their own class under a record with its own class,
        theirs too, whatever their table."""
        found: dict[str, None] = {}

        def walk(parent: str, above: tuple[str, ...]) -> None:
            of = self.world.scalar("SELECT type FROM cur_core_record WHERE id = :i", i=parent)
            record = next((r for r in self.kit.records if r.record_type == of), None)
            if record is None or record.hidden.kind != "own_class":
                return
            for child in record.children:
                if not child.record or self.kit.record(child.record).hidden.kind != "own_class":
                    continue
                for row in self.world.rows(
                    f"SELECT id FROM {child.table} WHERE {child.parent_column} = :p", p=parent
                ):
                    child_id = str(row["id"])
                    assert child_id not in (*above, parent), (
                        f"the child records repeat: {child_id} is under itself"
                    )
                    if child_id in found:
                        continue
                    found[child_id] = None
                    assert len(found) <= MAX_BELOW, f"more than {MAX_BELOW} records below one"
                    walk(child_id, (*above, parent))

        walk(record_id, ())
        return list(found)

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
        found = tuple(r for r in registry.registers() if r.kit == self.kit)
        if not self.partial:
            return found
        records = {self.acted().name, *(c.record for c in self.creates())}
        return tuple(r for r in found if r.record.name in records)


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
    # an event of a hand-written record of the module (a type kit.yaml does not declare) has a
    # projector of its own
    declared = {r.record_type for r in s.kit.records}
    by_hand = {t.partition(".")[2] for t in s.spec.record_types if t not in declared}
    missing = sorted(
        event
        for event in set(source.events) - {e.event_type for e in s.kit.events}
        if event.partition(".")[0] not in by_hand
    )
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


def _needs_its_actor(s: _Suite, command: CommandIR, record_id: str) -> None:
    """A command of ``KitCase.actors`` is one the lead is refused: an entry not needed fails."""
    if command.name not in s.case.actors:
        return
    exc = s.refusal(lambda: s.act(command, record_id, who=LEAD))
    assert isinstance(exc, ForbiddenError), (
        f"actors names {command.name}, which {LEAD} is not forbidden: {exc or 'it ran'}"
    )


def commands_work(s: _Suite) -> None:
    known = {c.name for c in s.kit.commands}
    named = {*s.case.answers, *(n for path in s.case.paths.values() for n in path)}
    assert named <= known, f"answers or paths name no command: {sorted(named - known)}"
    keys = (
        {
            f"{c.name}.{i.name}{leg}"
            for c in s.kit.commands
            for i in c.inputs
            if i.kind == "record"
            for leg in ("", _WRONG_TYPE)
        }
        | {
            f"{r.name}.{c.name}"
            for r in s.kit.records
            for c in r.columns
            if c.source in ("ref_key", "ref_title")
        }
        | {
            f"{r.name}.{child.name}.{c.name}"
            for r in s.kit.records
            for child in r.children
            for c in child.columns
            if c.source in ("ref_key", "ref_title")
        }
    )
    keys |= {f"{c.name}{leg}" for c in s.acts() for leg in (_VERSION, _OFFERS)}
    stray = sorted(set(s.case.exempt) - keys - {r.name for r in s.kit.records})
    assert not stray, f"exempt names no record input or reference column, and no record: {stray}"
    stray = sorted(
        f"{name}: {who}"
        for name, who in s.case.actors.items()
        if name not in known or who != CLEARED
    )
    assert not stray, f"actors names no command, or a person who is not {CLEARED}: {stray}"
    s.acted()
    for command in s.creates():
        _needs_its_actor(s, command, "")
        made = s.act(command, "")
        record = s.kit.record(command.record)
        assert s.record_of(made.stream_id) == record, f"{command.name} made another record"
        if record.states:
            s.not_moved(command, made.stream_id, record.states[0])
            assert s.state(made.stream_id) == record.states[0], (
                f"{command.name} did not leave the record in {record.states[0]}"
            )
        if record.slug:
            found = s.detail(record, s.key(made.stream_id))
            assert found is not None, f"{command.name} made a record its register does not show"
    for command in s.acts():
        for state in command.states or ("",):
            record_id = s.reach(state, command.name)
            if state == (command.states or ("",))[0]:
                _needs_its_actor(s, command, record_id)
            before = s.world.version(record_id)
            try:
                result = s.act(command, record_id, version=before)
            except (ServiceError, ConcurrencyError) as exc:
                raise AssertionError(
                    f"{command.name} is refused in {state}, a state it takes: {exc}"
                ) from exc
            leg = f"{command.name}{_VERSION}"
            if _excused(s, leg):
                assert result.version == s.world.version(record_id) == before and result.events, (
                    f"exempt names {leg}: the act moves the record's version, says another one "
                    "or writes nothing"
                )
            else:
                assert result.version == s.world.version(record_id) > before, (
                    f"{command.name} in {state} did not move the record's version"
                )
            s.not_moved(command, record_id, state)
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
        shared = s.reach(state)
        for command in closed:
            own = command.name in s.case.before
            record_id = s.reach(state, command.name) if own else shared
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
        record_id = s.reach(state, command.name)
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
        record_id = s.reach(state, command.name)
        fields = s.fields(command.name)

        def run(target: str, scope: str = SCOPE) -> tuple[str, str]:
            return _answer(
                s,
                lambda: s.act(command, target, who=LEAD, scope=scope, fields=fields),  # noqa: B023
            )

        answers = {
            "missing": run(new_ulid()),
            "wrong type": run(s.wrong_type_id()),
            "other project's": run(record_id, OTHER_SCOPE),
        }
        if s.kit.record(command.record).hidden.kind != "open":  # open: everyone reads it
            hidden = s.reach(state, command.name)
            assert s.world.hide(hidden) and not s.world.readable(hidden), (
                f"a {command.record} could not be hidden: nothing classes it, so what "
                f"{command.name} answers for a hidden one is untested"
            )
            answers["hidden"] = run(hidden)
        _alike(command, "record", answers)
    for command in s.commands():
        for item in command.inputs:
            if item.kind == "record":
                _input_not_found(s, command, item)


def _given(s: _Suite, command: CommandIR, item: InputIR) -> Any:
    """The record ``answers`` names for a record input; a missing one fails."""
    assert item.name in s.case.answers.get(command.name, {}), (
        f"answers gives {command.name} no {item.name}, so what it does with a {item.label} "
        "is untested"
    )
    return s.fields(command.name)[item.name]


def _excused(s: _Suite, key: str) -> bool:
    """``exempt`` gives a reason for ``key``; a blank one is none."""
    return bool(s.case.exempt.get(key, "").strip())


def _hide_value(s: _Suite, command: CommandIR, item: InputIR, value: str) -> bool:
    """Hide the record; ``False`` only for one ``exempt`` says nothing can hide."""
    key = f"{command.name}.{item.name}"
    hidden = bool(s.hide(value))
    assert not (hidden and key in s.case.exempt), f"exempt names {key}, which can be hidden"
    assert hidden or _excused(s, key), (
        f"the {item.label} of {command.name} cannot be hidden, so what a hidden one gets is "
        f"untested; name {key} in KitCase.exempt with why"
    )
    return hidden


def _elsewhere(s: _Suite, command: CommandIR, item: InputIR) -> str | None:
    """The input's answer made in the other project; ``None`` for a company record."""
    raw = s.case.answers[command.name][item.name]
    with s.world.in_scope(OTHER_SCOPE):
        value = raw(s.world) if callable(raw) else raw
    scope = s.world.scalar("SELECT scope FROM cur_core_record WHERE id = :i", i=value)
    if scope == "company":
        return None
    assert scope == OTHER_SCOPE, (
        f"answers[{command.name!r}][{item.name!r}] does not make its record in world.scope, "
        f"so another project's {item.label} is untested"
    )
    return str(value)


def _input_not_found(s: _Suite, command: CommandIR, item: InputIR) -> None:
    value = _given(s, command, item)
    state = (command.states or ("",))[0]
    target = s.reach(state, command.name) if command.target else ""

    def give(value: str, scope: str = SCOPE) -> tuple[str, str]:
        fields = {**s.fields(command.name), item.name: value}
        return _answer(s, lambda: s.act(command, target, who=LEAD, scope=scope, fields=fields))

    answers = {"missing": give(new_ulid())}
    leg = f"{command.name}.{item.name}{_WRONG_TYPE}"
    wrong = give(s.wrong_type_id(item.record_types))
    if _excused(s, leg):
        assert wrong != answers["missing"], (
            f"exempt names {leg}: a wrong type answers as a missing id, so it is not needed"
        )
    else:
        answers["wrong type"] = wrong
    if command.target:
        other = _elsewhere(s, command, item)
        if other is not None:
            answers["other project's"] = give(other)
    else:
        answers["other project's"] = give(value, OTHER_SCOPE)
    if _hide_value(s, command, item, value):
        answers["hidden"] = give(value)
    _alike(command, item.label, answers)


def word_missing(s: _Suite) -> None:
    shared = s.reach(s.states()[0])
    for command in s.commands():
        own = command.name in s.case.before
        record_id = s.reach(s.states()[0], command.name) if own else shared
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
                record_id = s.reach(outside[0], command.name)
            except (ServiceError, ConcurrencyError):
                continue  # this path runs through a refusal: the loop below meets it
            exc = s.refusal(lambda: s.act(command, record_id))  # noqa: B023
            if exc is not None:
                state_errors.add(type(exc))
                break
    ruled = {name for name in mine if _excused(s, f"{name}{_OFFERS}")}
    withheld: set[str] = set()  # of ``ruled``: the acts the lead is not offered somewhere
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
                withheld |= (ruled & expected) - set(offered)
                assert set(offered) - ruled == expected - ruled, (
                    f"a {record.noun} that is {state} offers {sorted(offered)}, "
                    f"but takes {sorted(expected)}"
                )
            ready = [n for n in s.case.before if n in _offers(s, s.reach(state, n), who)]
            for name in dict.fromkeys([*offered, *ready]):
                fresh = s.reach(state, name)
                by = None if who == LEAD else who  # the lead's offer runs as the case says
                exc = s.refusal(lambda: s.act(mine[name], fresh, who=by))  # noqa: B023
                # without states no refusal can be told from one for the state: none passes
                refused = (ForbiddenError, *state_errors) if record.states else (Exception,)
                assert not isinstance(exc, refused), (
                    f"{name} is offered to {who} on a {record.noun} that is {state} and then "
                    f"refused{' for its state or word' if record.states else ''}: {exc}"
                )
    for name in sorted(ruled - withheld):
        raise AssertionError(f"exempt names {name}{_OFFERS}: the lead is offered it as the others")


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
    if s.partial:  # the union of the cases is checked by ``check_union``
        declared = {c.event for c in s.commands() if c.event}
        missing = sorted(declared - reached - set(s.case.unreached))
        assert not missing, f"no command in paths and answers reached {', '.join(missing)}"
        return
    missing = sorted(declared - reached - set(s.case.unreached))
    assert not missing, (
        f"no command in paths and answers reached {', '.join(missing)}; "
        "reach it or name it in KitCase.unreached with who appends it"
    )
    wrong = sorted(set(s.case.unreached) - (declared - reached))
    assert not wrong, f"unreached names an event that is reached or not declared: {wrong}"


def stored_subject(s: _Suite) -> None:
    """A record with a subject link is stored in ``cur_core_subject`` with the subject its column
    declares, and some record of the type has one."""
    records = {r.record_type: r for r in s.kit.records}
    links = [link for link in s.spec.subjects if link.record_type in records]
    if not links:
        return
    s.walk()
    mine = {c.record for c in s.commands()}
    for link in links:
        record = records[link.record_type]
        rows = s.world.rows(
            f"SELECT r.id, m.{link.column} AS declared, k.id AS kept, k.subject_id AS stored "
            f"FROM {link.table} m JOIN cur_core_record r ON r.id = m.{link.id_column} "
            "LEFT JOIN cur_core_subject k ON k.id = r.id WHERE r.type = :t",
            t=link.record_type,
        )
        if not rows:
            if s.partial and record.name not in mine:
                continue
            assert _excused(s, record.name), (
                f"make and paths give no {record.noun}, so its stored subject is untested; "
                f"name {record.name} in KitCase.exempt with why"
            )
            continue
        for row in rows:
            assert row["kept"] is not None and row["stored"] == row["declared"], (
                f"the {record.noun} {row['id']} has {row['declared']} in "
                f"{link.table}.{link.column} and {row['stored']} in cur_core_subject"
            )
        assert any(row["declared"] is not None for row in rows), (
            f"nothing fills {link.table}.{link.column}: no {record.noun} has a subject"
        )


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
            if flt.kind == "ref":
                _ref_filter_reads(s, record, flt, page)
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


def _ref_column(record: RecordIR, flt: FilterIR) -> str:
    """The column that shows the key a ``ref`` filter takes."""
    column = flt.terms[0].column
    return next(c.name for c in record.columns if (c.source, c.column) == ("ref_key", column))


def _ref_filter_reads(s: _Suite, record: RecordIR, flt: FilterIR, page: reads.KitPage) -> None:
    """A reference filter keeps what shows the key and nothing else; an unknown key, nothing."""
    shown = _ref_column(record, flt)
    for row in page.rows:
        if row[shown] is None:
            continue
        narrowed = s.page(record, filters={flt.name: row[shown]})
        assert row["id"] in {r["id"] for r in narrowed.rows}, (
            f"filter {flt.name}={row[shown]} loses a {record.noun} that has it"
        )
        assert all(r[shown] == row[shown] for r in narrowed.rows), (
            f"filter {flt.name}={row[shown]} lets other values through"
        )
    unknown = s.page(record, filters={flt.name: "no-such-key"})
    assert unknown.total == 0 and not unknown.rows, f"filter {flt.name} keeps rows for no key"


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


def _left_out(s: _Suite, record: RecordIR, hidden: str, key: str, left: int) -> None:
    """``hidden`` is in no list, total, detail, export or picker; ``left`` records stay."""
    for name in ("all", *(li.name for li in record.lists if li.name != "all")):
        page = s.page(record, name)
        assert hidden not in {r["id"] for r in page.rows}, f"list {name} shows a hidden record"
    page = s.page(record)
    assert page.total == left, f"the total counts a hidden record: {page.total}, not {left}"
    assert s.detail(record, key) is None, "the detail shows a hidden record"
    assert key not in reads.export_register(record, page, "csv"), "an export holds a hidden one"
    for command in s.commands():
        for item in command.inputs:
            if item.kind == "record" and record.record_type in item.record_types:
                assert hidden not in s.options(command, item.name), (
                    f"the {item.label} picker offers a hidden record"
                )


@contextmanager
def _withheld(record_id: str) -> Iterator[None]:
    """The viewer filter of the reads also refuses this one record, whoever asks: for a record
    the declaration gives no way to hide on its own."""
    each, among, whole = cf.not_hidden_each, cf.hidden_among, cf.hidden_sql
    assert record_id.isalnum(), "a record id is letters and digits"

    def hidden_sql(viewer: cf.Viewer | None = None, *, only: str | None = None) -> str | None:
        """The whole set (the list's) with this record in it."""
        found = whole(viewer, only=only)
        if only is not None or (viewer or cf.current_viewer()).system:
            return found
        one = f"SELECT w.id FROM cur_core_record w WHERE w.id = '{record_id}'"
        return one if found is None else f"SELECT k.id FROM ({found}) AS k UNION {one}"

    def not_hidden_each(id_expr: str, viewer: cf.Viewer | None = None) -> tuple[str, Any]:
        clause, params = each(id_expr, viewer)
        if (viewer or cf.current_viewer()).system:
            return clause, params
        return f"({clause}) AND {id_expr} <> :_kit_withheld", {
            **params,
            "_kit_withheld": record_id,
        }

    def hidden_among(conn: Any, ids: Any, viewer: cf.Viewer | None = None) -> set[str]:
        asked = list(ids)
        system = (viewer or cf.current_viewer()).system
        return among(conn, asked, viewer) | (set() if system else {record_id} & set(asked))

    cf.not_hidden_each, cf.hidden_among, cf.hidden_sql = not_hidden_each, hidden_among, hidden_sql
    try:
        yield
    finally:
        cf.not_hidden_each, cf.hidden_among, cf.hidden_sql = each, among, whole


def _parents(s: _Suite, record: RecordIR) -> Iterator[str]:
    """Records of ``record`` to look for children and references on, the fullest first."""
    if record == s.acted():
        for state in sorted(s.states(), key=lambda x: -len(s.case.paths.get(x, ()))):
            yield s.reach(state)
    else:
        yield from (str(row["id"]) for row in s.page(record).rows)


def _children_left_out(s: _Suite, record: RecordIR) -> None:
    """Each child that is a record, hidden alone, is gone from its visible parent's detail."""
    by_table = {r.table: r for r in s.kit.records}
    for child in record.children:
        of = by_table.get(child.table)
        if of is None:  # rows that are no record follow the parent
            continue
        for parent in _parents(s, record):
            rows = s.world.rows(
                f"SELECT id FROM {child.table} WHERE {child.parent_column} = :p", p=parent
            )
            if rows:
                break
        else:
            raise AssertionError(
                f"make and paths give no row of the child {child.name}, so hiding one is untested"
            )
        child_id, key = str(rows[0]["id"]), s.key(parent)
        found = s.detail(record, key)
        assert found is not None, f"no detail for {key}"
        before = len(found.children[child.name])
        real = of.hidden.kind == "own_class"
        if real:
            assert s.hide(child_id), f"a row of {child.name} could not be hidden"
        with nullcontext() if real else _withheld(child_id):
            after = s.detail(record, key)
        assert after is not None, f"hiding a row of {child.name} hid its parent {key}"
        assert len(after.children[child.name]) == before - 1, (
            f"the detail of {key} still shows a hidden row of the child {child.name}"
        )
        if real:
            _history_silent(s, parent, child_id, of)


def _leaves(value: Any) -> Iterator[str]:
    if isinstance(value, dict):
        for item in value.values():
            yield from _leaves(item)
    elif isinstance(value, list):
        for item in value:
            yield from _leaves(item)
    elif value is not None and not isinstance(value, bool):
        yield str(value)


def _held(conn: Any, table: str, ids: Sequence[str], skipped: Sequence[str] = ()) -> set[str]:
    """What the records ``ids`` say, as text: their rows of ``table`` and their envelopes."""
    if not ids:
        return set()

    def read(sql: str) -> list[dict[str, Any]]:
        statement = sql_text(sql).bindparams(bindparam("ids", expanding=True))
        return [dict(r) for r in conn.execute(statement, {"ids": list(ids)}).mappings()]

    rows = read(f"SELECT * FROM {table} WHERE id IN :ids") if table else []
    values = [v for r in rows for k, v in r.items() if k not in skipped]
    envelope = "SELECT key, title, description, status FROM cur_core_record WHERE id IN :ids"
    values += [v for r in read(envelope) for v in r.values()]
    return {str(v) for v in values if v is not None and str(v).strip()}


@cache
def _flag_columns(name: str, directory: Path, record: str) -> tuple[str, ...]:
    """The boolean columns of a record; the schema is read once."""
    workflows = directory.parent.parent / "fixtures" / "workflows"
    source = load_module(ModuleRoot(name, directory), workflows)
    return tuple(slot.column for slot in source.tables[record].slots if slot.kind == "boolean")


def _history_silent(s: _Suite, stream: str, child_id: str, of: RecordIR) -> None:
    """The history of a visible stream says nothing of a hidden record with its own class: not
    its id, nor a value of its row that neither the stream's own record nor another visible row
    holds. A custom event is the one the compiler cannot read."""
    root = _module_root(s.kit)
    flags = _flag_columns(root.name, root.directory, of.name)
    skipped = ("id", "scope", "last_seq", of.hidden.column, *flags)
    with s.reading() as (uow, viewer):
        conn = uow.conn()
        events = queries.record_history(uow, stream)
        said = json.loads(json.dumps([[e.payload, e.intent] for e in events], default=str))
        leaves = set(_leaves(said))

        def told(value: str) -> bool:
            return value in leaves or (len(value) >= 8 and any(value in x for x in leaves))

        found = {v for v in _held(conn, of.table, [child_id], skipped) if told(v)}
        if found:  # what a visible record holds as well is not the child's alone
            found -= _held(conn, "", [stream])
            for record in s.kit.records:
                rows = conn.execute(sql_text(f"SELECT id FROM {record.table}"))
                ids = {str(r[0]) for r in rows} - {child_id}
                ids -= cf.hidden_among(conn, sorted(ids), viewer)
                found -= _held(conn, record.table, sorted(ids))
    if told(child_id):
        found.add(child_id)
    assert not found, (
        f"the history of {s.key(stream)} tells of a hidden {of.noun}: {', '.join(sorted(found))}"
    )


def _rows_of(s: _Suite, record: RecordIR) -> list[str]:
    return [str(r["id"]) for r in s.world.rows(f"SELECT id FROM {record.table} ORDER BY id DESC")]


def _every_record_hides(s: _Suite) -> None:
    """A made row of every record that is not ``open``, register or not, child or not, can be
    hidden. Where a custom event on another stream writes a record with its own class, each of
    its rows is hidden and that stream's history read."""
    mine = {c.record for c in s.commands()}
    for record in s.kit.records:
        hidden = record.hidden
        if hidden.kind == "open":
            continue
        if hidden.kind == "with_record" and not hidden.root:
            empty = (
                f"SELECT t.id FROM {record.table} t LEFT JOIN cur_core_record s "
                f"ON s.id = t.{hidden.column} WHERE s.id IS NULL"
            )
            assert not s.world.rows(empty), (
                f"nothing fills {record.table}.{hidden.column}: a made {record.noun} is open "
                "to everyone"
            )
        rows = _rows_of(s, record)
        if not rows:
            if s.partial and record.name not in mine:
                continue  # ``check_union`` asks that some case makes one
            assert _excused(s, record.name), (
                f"make and paths give no {record.noun}, so hiding one is untested; "
                f"name {record.name} in KitCase.exempt with why"
            )
            continue
        assert record.name not in s.case.exempt, f"exempt names {record.name}, which is made"
        types = {e.event_type for e in s.kit.events if e.custom and record.table in e.tables}
        streams = sorted(
            {
                str(r["stream_id"])
                for r in s.world.rows("SELECT stream_id, event_type FROM events")
                if r["event_type"] in types
            }
        )
        others = record.hidden.kind == "own_class" and any(x not in rows for x in streams)
        if not others:
            rows = [next((r for r in rows if s.world.readable(r)), rows[0])]
        for row_id in rows:
            assert s.hide(row_id), f"a {record.noun} could not be hidden"
            for stream in streams if record.hidden.kind == "own_class" else ():
                if stream != row_id and s.world.readable(stream):
                    _history_silent(s, stream, row_id, record)


def _reference_columns(s: _Suite, record: RecordIR) -> None:
    """Every reference column is filled by some record, and empties when what it names is
    hidden (where nothing can hide that type, it is withheld from the viewer filter)."""
    for column in record.columns:
        if column.source not in ("ref_key", "ref_title"):
            continue
        key = f"{record.name}.{column.name}"
        for record_id in _parents(s, record):
            referenced = s.world.scalar(
                f"SELECT {column.column} FROM {record.table} WHERE id = :i", i=record_id
            )
            if referenced is not None:
                break
        else:
            assert _excused(s, key), (
                f"make and paths fill the column {column.name} of no {record.noun}; fill it, or "
                f"name {key} in KitCase.exempt with why"
            )
            continue
        assert key not in s.case.exempt, f"exempt names {key}, which is filled"
        row = next((r for r in s.page(record).rows if r["id"] == record_id), None)
        assert row is not None and row[column.name] is not None, (
            f"column {column.name} is empty though its {column.column} is filled"
        )
        asked = [
            f.name
            for f in record.filters
            if f.kind == "ref" and column.name == _ref_column(record, f)
        ]
        shown = str(row[column.name])
        for name in asked:
            assert s.page(record, filters={name: shown}).rows, f"filter {name}={shown} finds none"
        _emptied(s, record, column.name, record_id, str(referenced), shown, asked)


def _emptied(
    s: _Suite,
    record: RecordIR,
    column: str,
    record_id: str,
    referenced: str,
    shown: str,
    asked: Sequence[str],
) -> None:
    """The column empties and its filters find nothing. First the referenced record alone is
    withheld: hiding it by its real way may hide the row that names it, which proves nothing."""

    def looked() -> None:
        row = next((r for r in s.page(record).rows if r["id"] == record_id), None)
        assert row is None or row[column] is None, (
            f"column {column} names a record the reader may not read"
        )
        for name in asked:
            narrowed = s.page(record, filters={name: shown})
            assert narrowed.total == 0 and not narrowed.rows, (
                f"filter {name} finds rows by the key of a record the reader may not read"
            )

    with _withheld(referenced):
        looked()
    if s.hide(referenced):
        looked()


def _child_reference_columns(s: _Suite, record: RecordIR) -> None:
    """The same for the reference columns of each child list."""
    for child in record.children:
        for column in child.columns:
            if column.source not in ("ref_key", "ref_title"):
                continue
            key = f"{record.name}.{child.name}.{column.name}"
            for parent in _parents(s, record):
                rows = s.world.rows(
                    f"SELECT {column.column} AS ref FROM {child.table} "
                    f"WHERE {child.parent_column} = :p AND {column.column} IS NOT NULL",
                    p=parent,
                )
                if rows:
                    break
            else:
                assert _excused(s, key), (
                    f"make and paths fill the column {column.name} of no row of the child "
                    f"{child.name}; fill it, or name {key} in KitCase.exempt with why"
                )
                continue
            assert key not in s.case.exempt, f"exempt names {key}, which is filled"
            referenced = str(rows[0]["ref"])
            same = sum(str(row["ref"]) == referenced for row in rows)

            def filled() -> int:
                found = s.detail(record, s.key(parent))  # noqa: B023
                if found is None:
                    return 0
                shown = found.children[child.name]  # noqa: B023
                return sum(row[column.name] is not None for row in shown)  # noqa: B023

            before = filled()
            assert before == len(rows), (
                f"column {column.name} of the child {child.name} is empty though filled"
            )
            gone = (
                f"column {column.name} of the child {child.name} names a record the reader "
                "may not read"
            )
            with _withheld(referenced):  # alone: the real way may hide the parent too
                assert filled() <= before - same, gone
            if s.hide(referenced):
                assert filled() <= before - same, gone


def hidden_left_out(s: _Suite) -> None:
    s.walk()
    for register in s.registers():
        record = register.record
        _reference_columns(s, record)
        _child_reference_columns(s, record)
        _children_left_out(s, record)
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
        before = s.page(record)
        hidden = s.hide(visible)
        assert hidden and not s.world.readable(visible), (
            f"a {record.noun} could not be hidden: nothing classes it, so everyone reads it"
        )
        gone = {r["id"] for r in before.rows} & set(hidden)  # of this register, exactly
        _left_out(s, record, visible, key, before.total - len(gone))
        for child_id in children:
            assert not s.world.readable(child_id), "a child of a hidden record is still readable"
    _hidden_options(s)
    _every_record_hides(s)


def _hidden_options(s: _Suite) -> None:
    """A record a command may name, hidden, is offered by no picker."""
    for command in s.commands():
        for item in command.inputs:
            if item.kind != "record":
                continue
            value = _given(s, command, item)
            assert value in s.options(command, item.name), (
                f"the {item.label} picker lacks a record the answers name"
            )
            if _hide_value(s, command, item, value):
                assert value not in s.options(command, item.name), (
                    f"the {item.label} picker offers a hidden record"
                )


def _export_answer(s: _Suite, actor: str, slug: str) -> tuple[str, str, str]:
    """What the export of ``slug`` answers ``actor``: ``ran``, or the refusal's class, code and
    text."""
    with open_uow(s.world.db, readonly=True) as uow:
        conn = uow.conn()
        viewer = cf.viewer_for_actor(conn, actor)
        with cf.use_viewer(viewer):
            try:
                register_routes.export_text(
                    conn,
                    holder_for_actor(conn, actor),
                    SCOPE,
                    slug,
                    fmt="csv",
                    list_name="all",
                    filters=(),
                    viewer=viewer,
                )
            except (ApiError, ForbiddenError) as exc:
                return type(exc).__name__, getattr(exc, "error", ""), str(exc)
    return "ran", "", ""


def export_gate(s: _Suite) -> None:
    lead, nobody = f"user:{LEAD}", "agent:nobody"
    people = (lead, f"user:{WORKER}", f"user:{READER}", nobody)
    for register in s.registers():
        record, slug = register.record, register.record.slug
        if record.export != "all":
            for actor in (lead, nobody):
                answer = _export_answer(s, actor, slug)
                unknown = _export_answer(s, actor, "no-such-register")
                assert answer == unknown, (
                    f"the export of {slug} is off, but answers {actor} {answer}, "
                    f"an unknown slug {unknown}"
                )
            continue
        word = record.export_word or record.view_word
        answer = _export_answer(s, lead, slug)
        assert answer[0] == "ran", f"a person who holds {word} cannot export {slug}: {answer}"
        for actor in people[1:]:
            with open_uow(s.world.db, readonly=True) as uow:
                held = holds_word(
                    uow.conn(),
                    holder_for_actor(uow.conn(), actor),
                    scope=SCOPE,
                    module=s.kit.name,
                    word=normalise_word(word),
                )
            answer = _export_answer(s, actor, slug)
            assert held or answer[0] == ForbiddenError.__name__, (
                f"{actor} lacks {word} and is not refused the export of {slug}: {answer}"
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
                    if any(c.kind == "state" for c in record.columns):
                        assert state.replace("_", " ") in built.state, f"the page lacks {state}"
        rows = kit_ui.action_rows(register)
        bound = [row.key for row in rows.values()]
        assert all(bound) and len(set(bound)) == len(bound), "action keys run out"
        mine = {c.name for c in s.commands()}
        for command in (c for c in register.acts if c.name in mine):
            if command.name not in rows:  # as ``kit_ui``: only a json input takes the form away
                assert any(i.kind == "json" for i in command.inputs), f"{command.name} has no form"
                continue
            state = (command.states or ("",))[0]
            record_id = records[state]
            typed = _typed(s.fields(command.name))
            built_command = rows[command.name].build(typed, record_id, s.world.version(record_id))
            assert type(built_command).__name__ == command.name
        forms = {row.command: row for row in kit_ui.create_rows(register)}
        for command in (c for c in register.creates if c.name in mine):
            if command.name not in forms:  # as ``kit_ui``: only a json input takes the form away
                assert any(i.kind == "json" for i in command.inputs), f"{command.name} has no form"
                continue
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
    "stored_subject": stored_subject,
    "register_reads": register_reads,
    "hidden_left_out": hidden_left_out,
    "export_gate": export_gate,
    "screens": screens,
}
#: The one check over all the cases of a module with several.
UNION = "every_command_and_event"
#: Rules that only read the declaration's files.
_STATIC = frozenset({"review_lines", "events_declared", "generated_lines"})


@contextmanager
def _named(rule: str) -> Iterator[None]:
    try:
        yield
    except AssertionError as exc:
        raise AssertionError(f"rule {rule}: {exc}") from exc
    except Exception as exc:
        raise AssertionError(f"rule {rule}: {type(exc).__name__}: {exc}") from exc


@contextmanager
def _installed(case: KitCase, db: DbTarget, *, ledger: bool, partial: bool) -> Iterator[_Suite]:
    spec = case.spec()
    others = [m for m in load_modules() if m.name != spec.name]
    with use_modules([*others, spec]):
        suite = _Suite(case, spec, db, partial)
        if ledger:
            lines = review_lines(suite.kit)
            assert not lines, "the review lists still need:\n" + "\n".join(lines)
            create_schema(db)
            suite.world.people(cleared=bool(case.actors))
        try:
            yield suite
        finally:
            suite.world.close()


def check(case: KitCase, rule: str, db: DbTarget, *, partial: bool = False) -> None:
    """Run one rule on the empty target ``db``; every failure reads ``rule <name>: ...``.
    ``partial``: the case is one of several and covers its own acted record."""
    with _named(rule), _installed(case, db, ledger=rule not in _STATIC, partial=partial) as suite:
        RULES[rule](suite)


def check_union(cases: Sequence[KitCase], new_db: Callable[[], DbTarget]) -> None:
    """The cases together reach every command, event and register of the module."""
    with _named(UNION):
        commands: set[str] = set()
        reached: set[str] = set()
        records: set[str] = set()
        unreached: set[str] = set()
        made: set[str] = set()
        kit: KitModule | None = None
        for case in cases:
            with _installed(case, new_db(), ledger=True, partial=True) as s:
                s.walk()
                kit = s.kit
                commands |= {c.name for c in s.commands()}
                records |= {r.record.name for r in s.registers()}
                reached |= {
                    str(r["event_type"]) for r in s.world.rows("SELECT event_type FROM events")
                }
                unreached |= set(case.unreached)
                made |= {r.name for r in kit.records if _rows_of(s, r)}
                made |= {r.name for r in kit.records if _excused(s, r.name)}
        assert kit is not None, "no case"
        declared = {e.event_type for e in kit.events}
        gaps = {
            "command": {c.name for c in kit.commands} - commands,
            "event": declared - reached - unreached,
            "register of": {r.name for r in kit.records if r.slug} - records,
            "row to hide of": {r.name for r in kit.records if r.hidden.kind != "open"} - made,
        }
        lines = [f"{what} {', '.join(sorted(found))}" for what, found in gaps.items() if found]
        assert not lines, "no case reaches the " + "; the ".join(lines)
        wrong = sorted(unreached - (declared - reached))
        assert not wrong, f"unreached names an event that is reached or not declared: {wrong}"


def kit_tests(case: KitCase, *more: KitCase) -> type:
    """A class of tests for the module's test file: ``TestConformance = kit_tests(CASE)``; one
    case for each record that commands act on."""
    cases = (case, *more)
    partial = len(cases) > 1
    params = [
        pytest.param(one, rule, id=f"{n}-{rule}" if partial else rule)
        for n, one in enumerate(cases)
        for rule in RULES
    ]

    class KitConformance:
        @pytest.mark.parametrize(("one", "rule"), params)
        def test_rule(self, one: KitCase, rule: str, new_db: Callable[[], DbTarget]) -> None:
            check(one, rule, new_db(), partial=partial)

    if partial:

        def test_union(self: object, new_db: Callable[[], DbTarget]) -> None:
            check_union(cases, new_db)

        setattr(KitConformance, f"test_{UNION}", test_union)

    return KitConformance
