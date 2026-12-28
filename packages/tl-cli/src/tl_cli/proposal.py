"""The `tl proposal` group: the review queue of agent proposals (P0-I6-T20; brief 11.3, 18.12).

Each subcommand parses options, makes one call into `tl_core.services.proposals`, and prints. The
rules (who may decide, what accepting runs, what a failure records) live in the service. A proposal
is named by the id that `ls` prints. Agents propose through MCP; only a person decides here.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from typing import Annotated, Any, NoReturn, cast

import typer
from pydantic import ValidationError
from tl_adapters.db import DbTarget, is_postgres, open_uow
from tl_adapters.objectstore import make_object_store, object_secret
from tl_core.auth.module_roles import holder_for_actor
from tl_core.files.service import FileService
from tl_core.ledger import ConcurrencyError
from tl_core.proposals.types import ProposalStatus, ProposalView
from tl_core.services import proposals
from tl_core.services.errors import ServiceError
from tl_core.settings.values import format_value
from tl_core.threads.holds import account_holds
from tl_core.uow import UnitOfWork
from tl_mod_documents.derivation import store

from tl_cli import session
from tl_cli.subject_gate import require_current_subjects

app = typer.Typer(
    help="Review what agents proposed: list, show, accept, reject.", no_args_is_help=True
)

_DEFAULT_ACTOR = "user:dev"
_Actor = Annotated[str, typer.Option("--actor", help="The person deciding (user:<id>).")]
_STATUSES = ("pending", "accepted", "rejected", "failed")
#: Command fields `show` leaves out: they restate who proposed it, which `show` prints already.
_HIDDEN_FIELDS = frozenset({"actor", "source", "correlation_id", "causation_id", "idempotency_key"})


def _fail(message: str) -> NoReturn:
    typer.echo(f"error: {message}", err=True)
    raise typer.Exit(code=1)


@contextmanager
def _service_errors() -> Iterator[None]:
    """Turn a service, concurrency or input-validation failure into `error:` on stderr, exit 1."""
    try:
        yield
    except (ServiceError, ConcurrencyError) as exc:
        _fail(str(exc))
    except ValidationError as exc:
        _fail("; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()))


def _factory(db: DbTarget) -> proposals.Factory:
    """``factory(readonly)`` for the service functions that open their own units of work."""

    def open_one(readonly: bool = False) -> AbstractContextManager[UnitOfWork]:
        return open_uow(db, readonly=readonly)

    return open_one


def _scope(project: str | None, company: bool) -> str:
    if company == (project is not None):
        _fail("give exactly one of --project and --company")
    return "company" if company else f"project:{project}"


def queue_line(view: ProposalView) -> str:
    """``<id>  pending  agent:triage  create_record  Create the weld NCR`` (two-space columns).

    The columns are ``view.proposal_id``, ``view.status``, ``view.agent``, ``view.tool`` and
    ``view.summary``, joined by two spaces.
    """
    columns = [view.proposal_id, view.status, view.agent, view.tool, view.summary]
    if view.setting is not None and view.setting.risk != "normal":
        columns.append(f"[{view.setting.risk}]")  # a person must see the risk before accepting
    return "  ".join(columns)


def show_lines(view: ProposalView) -> list[str]:
    """The lines `show` prints for ``view``, in this order:

    ``proposal <id>``, ``scope <scope>``, ``status <status>``, ``agent <agent>``,
    ``tool <tool>``, ``summary <summary>``, ``command <command_type>``; then one line
    ``  <name> <json>`` for each field of ``view.command`` in sorted name order, leaving out the
    names in ``_HIDDEN_FIELDS`` (the json is ``json.dumps(value, sort_keys=True,
    ensure_ascii=False)``, so a string keeps its quotes), and ``  <name>  (empty)`` for a field
    stored as ``None``: accepting sends it, so the field ends up empty;
    then, only when set, ``decided by <view.decided_by>``, ``reason <view.reason>`` and
    ``result <view.result_stream_id>``. For a setting change (``view.setting``) the lines
    ``setting <key> at <layer>``, ``owner <user>`` (a ``user:`` layer only), ``current <value>``,
    ``proposed <value>`` (``(reset)`` for a reset), ``risk <risk>`` and ``effect <effect>`` come
    after the ``command`` line and its fields; they are read from the setting's definition.
    """
    lines = [
        f"proposal {view.proposal_id}",
        f"scope {view.scope}",
        f"status {view.status}",
        f"agent {view.agent}",
        f"tool {view.tool}",
        f"summary {view.summary}",
        f"command {view.command_type}",
    ]
    for name in sorted(view.command):
        value = view.command[name]
        if name in _HIDDEN_FIELDS:
            continue
        if value is None:
            lines.append(f"  {name}  (empty)")
            continue
        lines.append(f"  {name} {json.dumps(value, sort_keys=True, ensure_ascii=False)}")
    if view.setting is not None:
        info = view.setting
        lines.append(f"setting {info.key} at {info.layer}")
        if info.owner is not None:
            lines.append(f"owner {info.owner}")
        proposed = "(reset)" if info.reset else format_value(info.proposed_value)
        lines += [
            f"current {format_value(info.current_value)}",
            f"proposed {proposed}",
            f"risk {info.risk}",
            f"effect {info.effect}",
        ]
    if view.decided_by is not None:
        lines.append(f"decided by {view.decided_by}")
    if view.reason is not None:
        lines.append(f"reason {view.reason}")
    if view.result_stream_id is not None:
        lines.append(f"result {view.result_stream_id}")
    return lines


@app.command("ls")
def ls(
    ctx: typer.Context,
    project: Annotated[str | None, typer.Option("--project", help="Project ID.")] = None,
    company: Annotated[bool, typer.Option("--company", help="The company scope.")] = False,
    status: Annotated[
        str, typer.Option("--status", help="pending, accepted, rejected, failed or all.")
    ] = "pending",
    agent: Annotated[str | None, typer.Option("--agent", help="Only this proposer.")] = None,
    n: Annotated[int, typer.Option("-n", min=1, help="How many (oldest first).")] = 50,
) -> None:
    """List proposals, oldest first. Nothing is printed for an empty queue.

    ``scope = _scope(project, company)`` first. A ``status`` that is not ``all`` and not in
    ``_STATUSES``: ``_fail`` with ``--status must be pending, accepted, rejected, failed or all,
    not 'x'``. In a read-only unit of work (``open_uow(db, readonly=True)`` inside
    ``_service_errors``) call ``proposals.list_proposals(uow.conn(), scope, status=..., agent=agent,
    limit=n)`` (``status=None`` for ``all``). Print ``queue_line(view)`` for each.
    """
    db: DbTarget = ctx.obj
    scope = _scope(project, company)
    if status != "all" and status not in _STATUSES:
        _fail(f"--status must be pending, accepted, rejected, failed or all, not {status!r}")
    chosen = None if status == "all" else cast(ProposalStatus, status)
    with _service_errors(), open_uow(db, readonly=True) as uow:
        views = proposals.list_proposals(uow.conn(), scope, status=chosen, agent=agent, limit=n)
    for view in views:
        typer.echo(queue_line(view))


@app.command("show")
def show(
    ctx: typer.Context,
    proposal_id: Annotated[str, typer.Argument(help="Proposal id from `tl proposal ls`.")],
) -> None:
    """Print one proposal and the command it would run.

    Read-only unit of work, ``proposals.get_proposal(uow.conn(), proposal_id)`` inside
    ``_service_errors``; print each of ``show_lines(view)``.
    """
    db: DbTarget = ctx.obj
    with _service_errors(), open_uow(db, readonly=True) as uow:
        view = proposals.get_proposal(uow.conn(), proposal_id)
    for line in show_lines(view):
        typer.echo(line)


@app.command("accept")
def accept(
    ctx: typer.Context,
    proposal_id: Annotated[str, typer.Argument(help="Proposal id from `tl proposal ls`.")],
    role: Annotated[
        list[str] | None,
        typer.Option(
            "--role",
            help="Dev setup on a ledger file only: accept with this workflow role (repeatable). "
            "Elsewhere your roles come from your session.",
        ),
    ] = None,
    accept_risk: Annotated[
        bool,
        typer.Option("--accept-risk", help="I accept the risk (a change to a dangerous setting)."),
    ] = False,
    actor: _Actor = _DEFAULT_ACTOR,
) -> None:
    """Run the proposal's command as you. Prints `accepted <id>` and `result <stream id>`.

    ``proposals.accept_or_fail(_factory(db), proposal_id=..., by=actor, roles=<the session's
    workflow roles>, source="cli")`` inside ``_service_errors`` (it opens its own units of work; do
    not open one).
    When the returned view has ``status == "failed"`` nothing of the command was kept: print
    ``failed <id>`` to stdout, then ``_fail(view.reason or "the command was refused")``
    (``error: ...`` on stderr, exit code 1). Otherwise print ``accepted <id>`` and then
    ``result <view.result_stream_id>``.
    """
    db: DbTarget = ctx.obj
    require_current_subjects(db)  # an accepted action is queued and sent as judged here
    principal = session.current_principal(db)

    def session_holds(level: str) -> bool:
        # the command runs as `actor`, so the session must be that person's (L-P1-I2b-6)
        if principal is None or principal.actor != actor:
            return False
        return {"admin": principal.is_admin, "controller": principal.is_controller}.get(
            level, level == "user"
        )

    roles = session.workflow_roles_of(db, role or (), actor=actor, local=not is_postgres(db))
    _configure_derivation_files()
    with _service_errors():
        holds: Callable[[Any], bool] = session_holds
        with open_uow(db, readonly=True) as uow:
            stored = proposals.get_proposal(uow.conn(), proposal_id)
            holder = holder_for_actor(uow.conn(), actor)  # the accepter's module roles (RM-S2)
            if stored.command_type == "DispatchFromThread":
                # the runner reads what the person holds from their account: so does this
                holds = account_holds(uow.conn(), actor)
        # imported here for start time: it brings tl_api.commands, a model for every command
        from tl_api.thread_runner import thread_runner

        view = proposals.accept_or_fail(
            _factory(db),
            proposal_id=proposal_id,
            by=actor,
            roles=roles,
            accept_risk=accept_risk,
            source="cli",
            holds=holds,
            runner=thread_runner(),  # a dispatch proposal re-plans and runs its commands
            holder=holder,
        )
    if view.status == "failed":
        typer.echo(f"failed {view.proposal_id}")
        _fail(view.reason or "the command was refused")
    typer.echo(f"accepted {view.proposal_id}")
    typer.echo(f"result {view.result_stream_id}")


def _configure_derivation_files() -> None:
    """Accepting a publication proposal runs the publication here, which reads the stored rows.

    So this process must say which file service the derivation module reads them with, as
    ``tl derive`` does. With no object store configured nothing is set, and a proposal that needs
    one fails with the module's own message (P1-I3 demo, clause 6).
    """
    try:
        store.configure(FileService(make_object_store(), secret=object_secret()))
    except ValueError:
        pass


@app.command("reject")
def reject(
    ctx: typer.Context,
    proposal_id: Annotated[str, typer.Argument(help="Proposal id from `tl proposal ls`.")],
    reason: Annotated[str, typer.Option("--reason", help="Why; the agent and the ledger keep it.")],
    actor: _Actor = _DEFAULT_ACTOR,
) -> None:
    """Reject a pending proposal. The command never runs. Prints `rejected <id>`.

    Write unit of work (``open_uow(db)``) inside ``_service_errors``,
    ``proposals.reject_proposal(uow, proposal_id=..., by=actor, reason=reason, source="cli")``.
    Print ``rejected <id>``.
    """
    db: DbTarget = ctx.obj
    with _service_errors(), open_uow(db) as uow:
        proposals.reject_proposal(
            uow, proposal_id=proposal_id, by=actor, reason=reason, source="cli"
        )
    typer.echo(f"rejected {proposal_id}")
