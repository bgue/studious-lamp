"""The `tl` command: the typer root app, `init`, `serve`, `tui` and the `projections` group (29.4).

Each subcommand parses options, makes one call into tl_core or tl_adapters, and prints. No rules
live here.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from importlib.metadata import version as package_version
from pathlib import Path
from typing import Annotated, Any, cast

import typer
from sqlalchemy import Connection
from sqlalchemy.exc import DBAPIError
from tl_adapters.backend import (
    BackendUnavailableError,
    connection_failure,
    ledger_exists,
)
from tl_adapters.before_write import before_write
from tl_adapters.db import (
    DbTarget,
    as_target,
    create_schema,
    display_target,
    is_postgres,
    open_uow,
    rebuild_projections,
)
from tl_core import confidentiality
from tl_core.auth.env import current_env, demo_allowed
from tl_core.auth.seed import DEMO_WARNING, seed_demo
from tl_core.extypes.provider import attach
from tl_core.modules import ModuleHookError, ModuleSpec, load_modules, refused_hook, resolve_hook
from tl_core.settings.effects import mark_applied
from typer.core import TyperGroup

from tl_cli import (
    action,
    actor_hook,
    admin,
    admin_roles,
    admin_token,
    admin_user,
    agent_stop,
    archive,
    backup,
    config,
    constraint,
    corr,
    corr_clock,
    corr_registry,
    corr_report,
    delivery,
    dev,
    doc,
    doc_import,
    doc_link,
    doc_rendition,
    doc_report,
    doc_rev,
    endpoint,
    enrich,
    enricher,
    events,
    evidence,
    extypes,
    extypes_quarantine,
    feed,
    file,
    integration,
    lake,
    ledger,
    link,
    login,
    new,
    preload,
    proposal,
    pset,
    record,
    report,
    restore,
    rule,
    schema,
    serve,
    sim_agent,
    standards,
    standards_class,
    tag,
    tag_import,
    tag_report,
    thread,
    thread_dispatch,
    tui,
    webhook,
    wf,
)
from tl_cli.kit_group import add_kit_groups
from tl_cli.lazy_group import LazyGroup, lazy_group
from tl_cli.session import open_backend, session_viewer


class TlGroup(TyperGroup):
    """The root group: a Postgres server that cannot be reached is one `error:` line, not a trace.

    A command opens its unit of work when it runs, so the connection error surfaces inside the
    command. ``connection_failure`` recognises the driver errors that mean "cannot connect" (a
    refused connection, a wrong password, a database that does not exist); anything else is raised
    unchanged.
    """

    def invoke(self, ctx: Any) -> Any:
        try:
            return super().invoke(ctx)
        except (BackendUnavailableError, DBAPIError) as exc:
            failure = connection_failure(ctx.obj, exc) if ctx.obj is not None else None
            if failure is None:
                raise
            typer.echo(f"error: {failure}", err=True)
            raise typer.Exit(code=1) from None

    def resolve_command(self, ctx: Any, args: list[str]) -> Any:
        """Swap a named stand-in for its real group before the root callback walks the tree."""
        name, command, rest = super().resolve_command(ctx, args)
        if isinstance(command, LazyGroup):
            command = self.commands[str(name)] = command.loaded()
        return name, command, rest


log = logging.getLogger("tl_cli")


def _group_name(ref: str) -> str:
    """The top-level name of a module CLI group from its ``tl_cli.<mod>:<attr>`` ref.

    ``:app`` names the group by its module (``tl_cli.corr:app`` is ``corr``); ``:<x>_app`` names it
    ``<x>`` (``tl_cli.req:wo_app`` is ``wo``). Any other attribute is refused, naming the module.
    """
    module_path, _, attr = ref.partition(":")
    if attr == "app":
        return module_path.rpartition(".")[2]
    if attr.endswith("_app") and len(attr) > len("_app"):
        return attr[: -len("_app")]
    raise ValueError(f"module CLI group ref names no group attribute: {module_path}")


def _add_module_groups(
    root: typer.Typer, specs: Iterable[ModuleSpec]
) -> dict[str, list[typer.Typer]]:
    """Add every module's ``cli_groups`` to ``root``. A module whose hook fails is skipped.

    Call it after every core command and group is on ``root``: a module group named like one is
    refused with the fixed hook message (the module is skipped, the platform is not), so a module
    never replaces a core command (SR-X4 F1). Returns the groups added, by module name.
    """
    taken = {info.name for info in root.registered_groups if info.name}
    taken |= {
        info.name or getattr(info.callback, "__name__", "").replace("_", "-")
        for info in root.registered_commands
    }
    added: dict[str, list[typer.Typer]] = {}
    for spec in specs:
        try:
            groups = resolve_hook(spec, "cli_groups")
        except ModuleHookError as exc:
            log.warning("%s", exc)
            continue
        names = [_group_name(ref) for ref in spec.cli_groups]
        if len(set(names)) != len(names) or taken.intersection(names):
            log.warning("%s", refused_hook(spec, "cli_groups"))
            continue
        for name, group in zip(names, groups, strict=True):
            root.add_typer(cast(typer.Typer, group), name=name)
            added.setdefault(spec.name, []).append(cast(typer.Typer, group))
        taken.update(names)
    return added


def _add_groups(root: typer.Typer, specs: Iterable[ModuleSpec]) -> None:
    """The modules' own groups, then the kit's, whose verbs may join a module's own one."""
    specs = tuple(specs)
    add_kit_groups(root, specs, _add_module_groups(root, specs))


app = typer.Typer(
    cls=TlGroup,
    name="tl",
    help="Throughline command line: the dev ledger, records, events, and projections.",
    no_args_is_help=True,
)
app.add_typer(record.app, name="record")
app.add_typer(events.app, name="events")
app.add_typer(schema.app, name="schema")
app.add_typer(pset.app, name="pset")
app.add_typer(wf.app, name="wf")
app.add_typer(file.app, name="file")
app.add_typer(link.app, name="link")
app.add_typer(feed.app, name="feed")
app.add_typer(thread.app, name="thread")  # P1-I7 WS-B
thread.app.command("preview")(thread_dispatch.preview)
thread.app.command("dispatch")(thread_dispatch.dispatch)
thread.app.command("reminders")(thread_dispatch.reminders)
app.add_typer(proposal.app, name="proposal")
app.add_typer(standards.app, name="standards")
standards.app.add_typer(standards_class.app, name="class")
app.add_typer(constraint.app, name="constraint")
app.command("evidence")(evidence.evidence_cmd)
corr.app.add_typer(corr_clock.app, name="clock")
corr.app.add_typer(corr_registry.thread_app, name="thread")
corr.app.add_typer(corr_registry.party_app, name="party")
corr.app.add_typer(corr_registry.clause_app, name="clause")
corr.app.add_typer(corr_registry.class_app, name="class")
corr.app.add_typer(corr_registry.clearance_app, name="clearance")
corr.app.add_typer(corr_registry.mail_app, name="mail")
corr.app.add_typer(corr_report.app, name="report")
doc.app.add_typer(doc_rev.app, name="rev")
doc.app.add_typer(doc_rendition.app, name="rendition")
doc.app.add_typer(doc_report.app, name="report")
doc.app.command("link")(doc_link.link)
doc.app.command("stale")(doc_link.stale)
doc.app.command("diff")(doc_link.diff)
doc.app.command("repin")(doc_link.repin)
doc.app.command("import")(doc_import.import_documents)
tag.app.add_typer(tag_report.app, name="report")
tag.app.command("import")(tag_import.import_tags)
app.add_typer(config.app, name="config")
app.add_typer(extypes.app, name="types")
extypes.app.add_typer(extypes_quarantine.app, name="quarantine")
app.add_typer(lake.app, name="lake")
app.add_typer(dev.app, name="dev")
app.add_typer(new.app, name="new")
app.add_typer(webhook.app, name="webhook")
app.add_typer(rule.app, name="rule")
app.add_typer(endpoint.app, name="endpoint")
app.add_typer(delivery.app, name="delivery")
app.add_typer(enrich.app, name="enrich")
app.add_typer(enricher.app, name="enricher")
app.add_typer(action.app, name="action")
app.add_typer(integration.app, name="integration")


def _sim_app() -> typer.Typer:
    # imported here for start time: tl_sim loads the API and MCP clients
    from tl_sim import cli as sim_cli

    sim_cli.AGENT_TOKEN_SOURCE = sim_agent.provider  # the simulated assistant's MCP token
    return sim_cli.app


app.add_typer(lazy_group("Run a simulated project team against the API.", _sim_app), name="sim")
app.add_typer(admin.app, name="admin")
app.add_typer(agent_stop.app, name="agent")
admin.app.add_typer(admin_user.app, name="user")
admin.app.add_typer(admin_token.app, name="token")
admin.app.add_typer(admin_roles.app, name="roles")
app.command("serve")(serve.serve)
app.command("tui")(tui.tui)
app.add_typer(backup.app, name="backup")
app.add_typer(archive.app, name="archive")
app.add_typer(ledger.app, name="ledger")
app.command("restore")(restore.restore)
app.command("report")(report.report)
app.command("login")(login.login)
app.command("logout")(login.logout)
app.command("whoami")(login.whoami)

projections = typer.Typer(help="Maintain projections from the ledger.", no_args_is_help=True)
app.add_typer(projections, name="projections")


def _version_callback(value: bool) -> None:
    """``tl --version``: print ``throughline <version>`` from the installed tl-cli metadata."""
    if value:
        typer.echo(f"throughline {package_version('tl-cli')}")
        raise typer.Exit()


@app.callback()
def root(
    ctx: typer.Context,
    version_flag: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_version_callback,
            is_eager=True,
            help="Print the release version and exit.",
        ),
    ] = False,
    db: Annotated[
        str,
        typer.Option(
            "--db",
            envvar="TL_DB",
            show_default=True,
            help="SQLite ledger file or postgresql:// URL. Prefer TL_DB for a URL: it carries "
            "the password and a command line is visible in the process list.",
        ),
    ] = "./dev/data/tl.db",
) -> None:
    """Throughline dev ledger commands."""
    try:
        target = as_target(db)
    except ValueError as exc:  # the message never repeats the value: it can hold a password
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(code=2) from None
    ctx.obj = target
    # registered extension types join the effective schema of every command (brief 31)
    # prime (read the settings keys of the registered types) only for a ledger that exists: opening
    # a missing SQLite file would create it, and `tl archive`/`tl backup` report a missing ledger.
    # A Postgres server that cannot be reached is left to the command that needs it.
    attach(lambda readonly=False: open_uow(target, readonly=readonly), prime=_has_ledger(target))
    # the default --actor of every command is the signed-in user (ADR-0009 section 4); a database
    # server is never a file the caller owns, so there only a session lets a command act
    actor_hook.install(ctx.command, target, local=not is_postgres(target))
    before_write(preload.validators)  # slow imports before a command takes the write lock
    # every read of this invocation sees what the signed-in person may read (ADR-0016)
    token = confidentiality.set_viewer(session_viewer(target))
    ctx.call_on_close(lambda: confidentiality.reset_viewer(token))


def _has_ledger(target: DbTarget) -> bool:
    try:
        return ledger_exists(target)
    except (BackendUnavailableError, ValueError):
        return False


@app.command("init")
def init(
    ctx: typer.Context,
    dev_setup: Annotated[
        bool,
        typer.Option(
            "--dev", help="Also create the demo account (demo / demo, admin). Dev and demo only."
        ),
    ] = False,
) -> None:
    """Create the ledger file and its schema. Running it again is harmless."""
    db: DbTarget = ctx.obj
    env = current_env()
    if dev_setup and not demo_allowed(env):
        typer.echo(
            f"error: --dev needs TL_ENV=dev, demo or test (TL_ENV is {env or 'unset'!r})", err=True
        )
        raise typer.Exit(code=1)
    if is_postgres(db):
        try:
            ledger_exists(db)  # a wrong host, password or database name fails here, named
        except (BackendUnavailableError, ValueError) as exc:
            typer.echo(f"error: {exc}", err=True)
            raise typer.Exit(code=1) from exc
    else:
        Path(db).parent.mkdir(parents=True, exist_ok=True)
    create_schema(db)
    typer.echo(f"initialised {display_target(db)}")
    if dev_setup:
        seed_demo(open_backend(db), env=env)
        typer.echo(DEMO_WARNING, err=True)


@projections.command("rebuild")
def rebuild(
    ctx: typer.Context,
    only: Annotated[
        list[str] | None,
        typer.Option("--only", help="Projector name to rebuild; repeat for several. Default: all."),
    ] = None,
) -> None:
    """Reset projectors and replay the whole ledger into them, then check the stored subjects."""
    db: DbTarget = ctx.obj

    def carried_out(conn: Connection, last_seq: int) -> None:
        # A full replay carries out the `rebuild` and `reindex` effects of settings (P0-I8 D6),
        # up to the last event it replayed; the mark commits or rolls back with the rebuild.
        mark_applied(conn, ["rebuild", "reindex"], applied_by="rebuild", head=last_seq)

    replayed = rebuild_projections(
        db, types=only or None, after_replay=None if only else carried_out
    )
    typer.echo(f"replayed {replayed} events")
    ledger.check_subjects(db)


_add_groups(app, load_modules())  # last, so core names are taken (P2-X4, SR-X4 F1)
