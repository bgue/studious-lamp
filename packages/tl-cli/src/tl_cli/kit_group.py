"""The command group of every installed kit module with a register, built from its declaration.

``tl <module> list|<named list>|show|export`` and one verb per declared command. A module that has
a CLI group of its own name gets them added to a copy of that group. Building the groups
reads the declaration only; a module's handlers are imported when a verb runs.

The access word comes before any lookup: a read checks the register's view word, a write checks the
command's word at the project, then ``require_command`` runs before the handler. Both read as the
acting person, so a hidden record answers as a missing one. No record id is printed. An agent reads
only a register that says ``agent_read``, as on the API.
"""

from __future__ import annotations

import copy
import inspect
import json
import logging
import re
import sys
from collections import Counter
from collections.abc import Callable, Generator, Iterable, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import asdict
from typing import Annotated, Any

import typer
from pydantic import ValidationError
from tl_adapters.db import DbTarget, open_uow
from tl_api.routes.registers import MSG_AGENT
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor, normalise_word, require_word
from tl_core.kit import reads
from tl_core.kit.answers import AnswerError, parse_answers
from tl_core.kit.common import due_day
from tl_core.kit.offers import readable_types
from tl_core.modules import ModuleCommand, ModuleSpec, refused_hook, resolve_hook
from tl_core.uow import UnitOfWork
from tl_schema.kit.ir import CommandIR, InputIR, KitModule, RecordIR
from typer.main import get_group

from tl_cli.actors import refuse_agent
from tl_cli.derive_support import (
    DEV_ACTOR,
    SOURCE,
    Actor,
    Project,
    acting,
    cell,
    fail,
    scope_of,
    service_errors,
)
from tl_cli.session import require_command

log = logging.getLogger("tl_cli")

#: The most rows `list` prints by default.
LIST_LIMIT = 200
#: The most `--filter` options of one call, and the longest name or value of one.
MAX_FILTERS = 20
MAX_FILTER_PART = 128
#: The longest value a `show` block prints.
SHOW_WIDTH = 400
#: Option names the verbs use themselves: an input of one of these names refuses the group.
_OWN_OPTIONS = frozenset({"project", "actor", "yes", "expected_version", "help"})
_WORDS = re.compile(r"[A-Z]+(?![a-z])|[A-Z][a-z0-9]*|[a-z0-9]+")


def add_kit_groups(
    root: typer.Typer,
    specs: Iterable[ModuleSpec],
    own: Mapping[str, Sequence[typer.Typer]] | None = None,
) -> None:
    """Add the group of every kit module with a register to ``root``, named by the module.

    Call it after every other command and group is on ``root``. ``own`` holds, by module name, the
    groups ``root`` took from that module's ``cli_groups``: the kit's verbs join the one of the
    module's name. A name taken by anything else, or a verb or subgroup of a kit verb's name, is
    refused with the fixed hook message, and no kit verb of the module is added.
    """
    taken = {info.name for info in root.registered_groups if info.name}
    taken |= {
        info.name or getattr(info.callback, "__name__", "").replace("_", "-")
        for info in root.registered_commands
    }
    for spec in specs:
        if spec.kit is None or not any(r.slug for r in spec.kit.records):
            continue
        mine = (own or {}).get(spec.name, ())
        joined = next(
            (
                info
                for info in root.registered_groups
                if info.name == spec.name and any(info.typer_instance is g for g in mine)
            ),
            None,
        )
        if spec.name in taken and joined is None:
            log.warning("%s", refused_hook(spec, "cli_groups"))
            continue
        try:
            group = _group(spec, spec.kit)
            if joined is not None:
                assert joined.typer_instance is not None
                joined.typer_instance = _joined(joined.typer_instance, group)
        except Exception:  # a declaration that makes no group never stops the platform
            log.warning("%s", refused_hook(spec, "cli_groups"))
            continue
        if joined is None:
            root.add_typer(group, name=spec.name)
            taken.add(spec.name)


def _joined(theirs: typer.Typer, kit: typer.Typer) -> typer.Typer:
    """A copy of a module's group with the kit's verbs after its own; ``theirs`` is not changed."""
    if set(get_group(theirs).commands) & set(get_group(kit).commands):
        raise ValueError("two verbs of one name")
    made = copy.copy(theirs)
    made.registered_commands = [*theirs.registered_commands, *kit.registered_commands]
    return made


# --- names ----------------------------------------------------------------------------------------


def _kebab(words: Sequence[str]) -> str:
    return "-".join(word.lower() for word in words)


def _short(command: str, record: str) -> str:
    """The command name in kebab case without the record's name."""
    words, noun = _WORDS.findall(command), _WORDS.findall(record)
    if len(words) > len(noun):
        for start in range(len(words) - len(noun) + 1):
            if words[start : start + len(noun)] == noun:
                return _kebab(words[:start] + words[start + len(noun) :])
    return _kebab(words)


def _verbs(kit: KitModule, taken: set[str]) -> dict[str, CommandIR]:
    """The commands by verb: two that clash, or one that clashes with a read, keep the full name."""
    short = {c.name: _short(c.name, c.record) for c in kit.commands}
    counts = Counter(short.values())
    made: dict[str, CommandIR] = {}
    for command in kit.commands:
        verb = short[command.name]
        if counts[verb] > 1 or verb in taken:
            verb = _kebab(_WORDS.findall(command.name))
        if verb in made or verb in taken:
            raise ValueError("two verbs of one name")
        made[verb] = command
    return made


def _option(name: str) -> str:
    return "--" + name.replace("_", "-")


# --- the group ------------------------------------------------------------------------------------


def _group(spec: ModuleSpec, kit: KitModule) -> typer.Typer:
    registers = [r for r in kit.records if r.slug]
    group = typer.Typer(
        help=f"The {', '.join(r.plural for r in registers)}.",
        no_args_is_help=True,
    )
    read_names: set[str] = set()
    for record in registers:
        # one register: `list`; several: `list-<slug>`
        suffix = f"-{record.slug}" if len(registers) > 1 else ""
        for name, add in _reads(spec.name, kit, record).items():
            verb = name + suffix
            if verb in read_names:
                raise ValueError("two verbs of one name")
            read_names.add(verb)
            add(group, verb)
    for verb, command in _verbs(kit, read_names).items():
        _add_write(group, verb, spec, kit, command)
    return group


def _param(name: str, annotation: Any, default: Any = inspect.Parameter.empty) -> inspect.Parameter:
    return inspect.Parameter(
        name, inspect.Parameter.KEYWORD_ONLY, default=default, annotation=annotation
    )


def _register_verb(
    group: typer.Typer,
    verb: str,
    help_text: str,
    params: Sequence[inspect.Parameter],
    run: Callable[..., None],
) -> None:
    """Add ``run`` as a command whose arguments and options are ``params``."""

    def command(**given: Any) -> None:
        run(**given)

    every = [_param("ctx", typer.Context), *params]
    command.__signature__ = inspect.Signature(every)  # type: ignore[attr-defined]
    command.__annotations__ = {p.name: p.annotation for p in every}
    group.command(verb, help=help_text)(command)


# --- access ---------------------------------------------------------------------------------------


def _require(uow: UnitOfWork, who: str, scope: str, module: str, word: str, what: str) -> None:
    """The word of a verb at the project, before any record is looked up."""
    level = normalise_word(word)
    if level == "company":  # at a project this is the plain user word, as core reads it
        level = "user"
    try:
        require_word(
            uow.conn(),
            holder_for_actor(uow.conn(), who),
            scope=scope,
            module=module,
            word=level,
            what=what,
        )
    except ForbiddenError as exc:
        fail(f"forbidden: {exc}")


@contextmanager
def _session(
    db: DbTarget,
    who: str,
    scope: str,
    module: str,
    word: str,
    what: str,
    *,
    readonly: bool = True,
) -> Generator[tuple[UnitOfWork, cf.Viewer]]:
    """A unit of work for ``who``: the word first, then everything as the person's viewer."""
    with service_errors(), open_uow(db, readonly=readonly) as uow:
        _require(uow, who, scope, module, word, what)
        viewer = cf.viewer_for_actor(uow.conn(), who)
        with cf.use_viewer(viewer):
            yield uow, viewer


@contextmanager
def _reading(
    db: DbTarget, who: str, scope: str, module: str, record: RecordIR
) -> Generator[tuple[UnitOfWork, cf.Viewer]]:
    """``_session`` of the read verbs: the view word, then the agent opt-in, as the API asks."""
    word = record.view_word
    with _session(db, who, scope, module, word, word) as (uow, viewer):
        if not record.agent_read and holder_for_actor(uow.conn(), who).kind == "agent":
            fail(f"forbidden: {MSG_AGENT}")
        yield uow, viewer


def _find(
    uow: UnitOfWork, kit: KitModule, record: RecordIR, scope: str, key: str, viewer: cf.Viewer
) -> reads.KitDetail:
    """The record ``key`` names; missing, hidden and another project's answer alike."""
    found = reads.read_register(uow.conn(), kit, record, scope, key, viewer=viewer)
    if found is None:
        fail(reads.MSG_NOT_FOUND)
    return found


# --- reads ----------------------------------------------------------------------------------------

Filters = Annotated[
    list[str] | None,
    typer.Option("--filter", help="Narrow the list: name=value, repeatable."),
]
AsJson = Annotated[bool, typer.Option("--json", help="Print JSON.")]
Format = Annotated[str, typer.Option("--format", help="csv or jsonl.")]


def _filters(given: Sequence[str] | None) -> dict[str, str]:
    def refuse(why: str) -> typer.BadParameter:  # a fixed text: nothing the caller sent
        return typer.BadParameter(why, param_hint="'--filter'")

    if len(given or ()) > MAX_FILTERS:
        raise refuse("too many filters")
    found: dict[str, str] = {}
    for item in given or ():
        name, separator, value = item.partition("=")
        if not separator or not name:
            raise refuse("a filter is name=value")
        if max(len(name), len(value)) > MAX_FILTER_PART:
            raise refuse("a filter is too long")
        if name in found:
            raise refuse("a filter is given twice")
        found[name] = value
    return found


def _page(
    uow: UnitOfWork,
    record: RecordIR,
    scope: str,
    viewer: cf.Viewer,
    *,
    list_name: str,
    filters: Mapping[str, str],
    limit: int,
    offset: int = 0,
) -> reads.KitPage:
    try:
        return reads.list_register(
            uow.conn(),
            record,
            scope,
            today=due_day(uow.conn(), scope),
            list_name=list_name,
            filters=filters,
            limit=limit,
            offset=offset,
            viewer=viewer,
        )
    except ValueError as exc:  # fixed texts that carry no value of the caller's
        raise typer.BadParameter(str(exc)) from None


def _table(labels: Sequence[str], rows: Sequence[Sequence[str]]) -> None:
    widths = [max(len(line[i]) for line in (labels, *rows)) for i in range(len(labels))]
    for line in (labels, *rows):
        typer.echo("  ".join(v.ljust(w) for v, w in zip(line, widths, strict=True)).rstrip())


def _only(row: Mapping[str, Any], names: Sequence[str]) -> dict[str, Any]:
    return {name: row[name] for name in names}


def _reads(
    module: str, kit: KitModule, record: RecordIR
) -> dict[str, Callable[[typer.Typer, str], None]]:
    """The read verbs of one register, by name; each adds itself under the verb it is given."""
    labels = {c.name: c.label for c in record.columns}
    everything = [c.name for c in record.columns]

    def listing(list_name: str, label: str, shown: Sequence[str]) -> Callable[..., None]:
        def add(group: typer.Typer, verb: str) -> None:
            def run(
                ctx: typer.Context,
                project: str,
                actor: str,
                filter_: list[str] | None,
                all_columns: bool,
                as_json: bool,
                limit: int,
            ) -> None:
                db: DbTarget = ctx.obj
                who = acting(db, actor)
                scope = scope_of(project)
                with _reading(db, who, scope, module, record) as (uow, viewer):
                    page = _page(
                        uow,
                        record,
                        scope,
                        viewer,
                        list_name=list_name,
                        filters=_filters(filter_),
                        limit=limit,
                    )
                names = everything if all_columns or not shown else list(shown)
                if as_json:
                    rows = [_only(row, names) for row in page.rows]
                    typer.echo(json.dumps({"total": page.total, "rows": rows}))
                    return
                if not page.rows:
                    typer.echo(f"no {record.plural}")
                    return
                _table(
                    [labels[n] for n in names],
                    [[cell(row[n]) for n in names] for row in page.rows],
                )
                if page.total > len(page.rows):
                    typer.echo(f"{len(page.rows)} of {page.total}")

            _register_verb(
                group,
                verb,
                label,
                [
                    _param("project", Project),
                    _param("actor", Actor, DEV_ACTOR),
                    _param("filter_", Filters, None),
                    _param(
                        "all_columns",
                        Annotated[bool, typer.Option("--all-columns", help="Every column.")],
                        False,
                    ),
                    _param("as_json", AsJson, False),
                    _param(
                        "limit",
                        Annotated[
                            int,
                            typer.Option(
                                "--limit", min=1, max=reads.MAX_LIMIT, help="The most rows."
                            ),
                        ],
                        LIST_LIMIT,
                    ),
                ],
                run,
            )

        return add

    def add_show(group: typer.Typer, verb: str) -> None:
        def run(ctx: typer.Context, key: str, project: str, actor: str, as_json: bool) -> None:
            db: DbTarget = ctx.obj
            who = acting(db, actor)
            scope = scope_of(project)
            with _reading(db, who, scope, module, record) as (uow, viewer):
                found = _find(uow, kit, record, scope, key, viewer)
            _show(record, found, as_json)

        _register_verb(
            group,
            verb,
            f"Show one {record.noun}.",
            [
                _param("key", Annotated[str, typer.Argument(help=f"The {record.noun}'s key.")]),
                _param("project", Project),
                _param("actor", Actor, DEV_ACTOR),
                _param("as_json", AsJson, False),
            ],
            run,
        )

    def add_export(group: typer.Typer, verb: str) -> None:
        def run(
            ctx: typer.Context,
            project: str,
            actor: str,
            fmt: str,
            list_name: str,
            filter_: list[str] | None,
        ) -> None:
            db: DbTarget = ctx.obj
            who = acting(db, actor)
            scope = scope_of(project)
            rows: list[dict[str, Any]] = []
            with _reading(db, who, scope, module, record) as (uow, viewer):
                if record.export_word:
                    _require(uow, who, scope, module, record.export_word, record.export_word)
                filters = _filters(filter_)
                while True:
                    page = _page(
                        uow,
                        record,
                        scope,
                        viewer,
                        list_name=list_name,
                        filters=filters,
                        limit=reads.MAX_LIMIT,
                        offset=len(rows),
                    )
                    rows += page.rows
                    if not page.rows or len(rows) >= page.total:
                        break
            try:
                text = reads.export_register(record, reads.KitPage(rows, len(rows)), fmt)
            except ValueError as exc:
                raise typer.BadParameter(str(exc), param_hint="'--format'") from None
            typer.echo(text, nl=False)

        _register_verb(
            group,
            verb,
            f"Export the {record.plural}.",
            [
                _param("project", Project),
                _param("actor", Actor, DEV_ACTOR),
                _param(
                    "fmt", Annotated[str, typer.Option("--format", help="csv or jsonl.")], "csv"
                ),
                _param("list_name", Annotated[str, typer.Option("--list", help="A list.")], "all"),
                _param("filter_", Filters, None),
            ],
            run,
        )

    every = next((li for li in record.lists if li.name == "all"), None)
    made: dict[str, Callable[[typer.Typer, str], None]] = {
        "list": listing(
            "all", every.label if every else record.plural, every.columns if every else ()
        )
    }
    for li in record.lists:
        if li.name != "all":
            verb = li.name.replace("_", "-")
            if verb in ("list", "show", "export"):
                raise ValueError("two verbs of one name")
            made[verb] = listing(li.name, li.label, li.columns)
    made["show"] = add_show
    if record.export != "none":
        made["export"] = add_export
    return made


def _show(record: RecordIR, found: reads.KitDetail, as_json: bool) -> None:
    columns = {c.name: c for c in record.columns}
    # `detail` lists what stands below the number, the title and the state; there is no heading here
    head = [
        c.name
        for c in record.columns
        if c.kind == "state" or (c.source == "envelope" and c.column in ("key", "title"))
    ]
    names = head + [n for n in record.detail or columns if n not in head]
    if as_json:
        row = {**_only(found.row, names), "version": found.row["version"]}
        children = {
            child.name: [
                _only(item, [c.name for c in child.columns]) for item in found.children[child.name]
            ]
            for child in record.children
        }
        made: dict[str, Any] = {"row": row, "children": children}
        if found.sections:
            made["sections"] = [asdict(section) for section in found.sections]
        typer.echo(json.dumps(made))
        return
    labels = [columns[n].label for n in names] + ["Version"]
    values = [cell(found.row[n], SHOW_WIDTH) for n in names] + [str(found.row["version"])]
    width = max(len(label) for label in labels)
    for label, value in zip(labels, values, strict=True):
        typer.echo(f"{label.ljust(width)}  {value}")
    for child in record.children:
        typer.echo(f"\n{child.label}")
        items = found.children[child.name]
        if not items:
            typer.echo("  none")
            continue
        _table(
            [c.label for c in child.columns],
            [[cell(item[c.name]) for c in child.columns] for item in items],
        )
    for section in found.sections:
        typer.echo(f"\n{section.heading}")
        if section.note:
            typer.echo(f"  {section.note}")
        _table(section.columns, [[cell(value) for value in row] for row in section.rows])


# --- writes ---------------------------------------------------------------------------------------


def _interactive() -> bool:
    return sys.stdin.isatty()


def _confirm(question: str, yes: bool) -> None:
    if not question or yes:
        return
    if not _interactive():
        raise typer.BadParameter("there is no terminal to confirm on: give --yes")
    typer.confirm(question, abort=True)


def _row(spec: ModuleSpec, name: str) -> ModuleCommand:
    for row in resolve_hook(spec, "commands"):
        if isinstance(row, ModuleCommand) and row.name == name:
            return row
    fail(f"the {spec.name} module has no handler for this command")


def _input_help(field: InputIR) -> str:
    parts = [field.label + "."]
    if field.kind == "record":
        parts.append("A key.")
    elif field.kind == "choice":
        parts.append(f"One of: {', '.join(field.choices)}.")
    elif field.kind == "bool":
        parts.append("yes or no.")
    elif field.kind == "date":
        parts.append("YYYY-MM-DD.")
    elif field.kind == "datetime":
        parts.append("Date and time with its zone.")
    elif field.kind == "json":
        parts.append("JSON.")
    if field.help:
        parts.append(field.help)
    if field.required:
        parts.append("Required.")
    return " ".join(parts)


def _add_write(
    group: typer.Typer,
    verb: str,
    spec: ModuleSpec,
    kit: KitModule,
    command: CommandIR,
) -> None:
    record = kit.record(command.record)
    if _OWN_OPTIONS.intersection(i.name for i in command.inputs):
        raise ValueError("an input has the name of an option")

    def run(
        ctx: typer.Context,
        project: str,
        actor: str,
        key: str = "",
        expected_version: int | None = None,
        yes: bool = False,
        **options: str | None,
    ) -> None:
        refuse_agent(actor)  # an agent proposes and a person accepts, as on the API
        db: DbTarget = ctx.obj
        who = refuse_agent(acting(db, actor))
        scope = scope_of(project)
        row = _row(spec, command.name)
        answers = {
            field.name: value
            for field in command.inputs
            if (value := options[f"in_{field.name}"]) is not None
        }
        with _session(db, who, scope, spec.name, command.word, command.name) as (uow, viewer):
            try:
                values = parse_answers(command, answers)
            except AnswerError as exc:
                raise typer.BadParameter(str(exc)) from None
            if command.target:
                found = _find(uow, kit, record, scope, key, viewer).row
                values[command.target] = found["id"]
                values["expected_version"] = (
                    found["version"] if expected_version is None else expected_version
                )
            holder = holder_for_actor(uow.conn(), who)
            for field in command.inputs:
                if field.kind == "record" and field.name in values:
                    values[field.name] = reads.resolve_record(
                        uow.conn(),
                        field,
                        scope,
                        values[field.name],
                        types=readable_types(uow.conn(), holder, field, scope),
                        viewer=viewer,
                    )
        # asked with no unit of work open; a change meanwhile is refused by the version
        _confirm(command.confirm, yes)
        with _session(db, who, scope, spec.name, command.word, command.name, readonly=False) as (
            uow,
            viewer,
        ):
            try:
                built = row.model(actor=who, source=SOURCE, scope=scope, **values)
            except ValidationError as exc:
                error = exc.errors()[0]
                where = ".".join(str(part) for part in error["loc"])
                raise typer.BadParameter(f"{where}: {error['msg']}") from None
            require_command(uow, built)
            result = row.handler(uow, built)
        typer.echo(f"{verb} {key or result.key}  version {result.version}")

    params: list[inspect.Parameter] = []
    if command.target:
        params.append(
            _param("key", Annotated[str, typer.Argument(help=f"The {record.noun}'s key.")])
        )
    params += [_param("project", Project), _param("actor", Actor, DEV_ACTOR)]
    for field in command.inputs:
        option = typer.Option(_option(field.name), help=_input_help(field))
        params.append(_param(f"in_{field.name}", Annotated[str | None, option], None))
    if command.target:
        option = typer.Option(
            "--expected-version",
            min=1,
            help="The version the change is made on (default: the one read).",
        )
        params.append(_param("expected_version", Annotated[int | None, option], None))
    if command.confirm:
        params.append(
            _param("yes", Annotated[bool, typer.Option("--yes", help="Do not ask.")], False)
        )
    _register_verb(group, verb, command.label, params, run)
