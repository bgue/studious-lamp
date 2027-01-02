"""Proposals: the review queue behind the propose-only MCP tools (brief 11.3, 18.12; FANOUT D4).

An agent never changes a record. A tool call validates the command and records a proposal
(``Proposal.Created``, its own stream ``core.Proposal``); a person accepts or rejects it. Accepting
runs the stored command, in the transaction that appends ``Proposal.Accepted``, as the accepting
person: ``actor`` is the person, ``source`` is ``mcp:<agent>`` and ``causation_id`` is the
``Proposal.Created`` event, so the ledger answers "who did this, on whose suggestion".

Functions, by the unit of work they need:

* ``propose(uow, ...)``, ``accept_proposal(uow, ...)``, ``reject_proposal(uow, ...)`` and
  ``fail_proposal(uow, ...)`` write inside the caller's unit of work and raise the command's own
  refusal unchanged, so the caller's block rolls back.
* ``submit(factory, ...)`` is ``propose`` as the tools use it: the command is first run to the end
  in a unit of work that is rolled back (``precheck``), so a proposal that could never be applied is
  refused at once with the error the handler gives; then it is recorded in a fresh one.
* ``accept_or_fail(factory, ...)`` is ``accept_proposal`` with the failure rule: when the command is
  refused (a stale ``expected_version``, a failed guard) its writes are rolled back and
  ``Proposal.Failed`` is appended in a fresh unit of work. Every caller that accepts for a person
  (CLI, API) uses this one.
* ``get_proposal`` and ``list_proposals`` read ``cur_proposals`` with a connection.

``factory(readonly=...)`` is the call shape every server-side caller already has
(``SqliteUowFactory``, ``PostgresUowFactory``, ``tl_tui.embedded.UowFactory``): it returns a
context manager that yields an entered unit of work.

Not a permission model (human gate, ADR-0005): the only rule here is the meaning of "accept". An
``agent:<id>`` never accepts, rejects or fails a proposal, and an agent cannot claim workflow roles
(a ``TransitionWorkflow`` has no roles field: the accepting person's roles are an argument of
``accept_proposal``, derived by the entry point from the authenticated account,
``tl_core.workflow.roles.workflow_roles``).
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Generator, Iterable, Sequence
from contextlib import AbstractContextManager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol, cast

from pydantic import ValidationError
from sqlalchemy import Connection, text

from tl_core import confidentiality
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import Holder, require_command_access
from tl_core.integration.contract import CommandRunner, InvokeAction, PlannedCommand
from tl_core.intent import Intent, check_intent, intent_scope, redact_intent
from tl_core.ledger import ConcurrencyError, NewEvent
from tl_core.modules import module_proposables
from tl_core.projection.proposals import PROPOSAL_STREAM_TYPE
from tl_core.proposals.types import (
    AGENT_DAILY_PROPOSALS,
    PROPOSABLE_TOOLS,
    PROPOSAL_ACCEPTED,
    PROPOSAL_CREATED,
    PROPOSAL_FAILED,
    PROPOSAL_REJECTED,
    ProposalStatus,
    ProposalView,
    SettingProposalInfo,
)
from tl_core.services import agent_scope, agent_stop, idempotency
from tl_core.services.commands import (
    Command,
    CommandResult,
    CreateRecord,
    UpdateRecord,
)
from tl_core.services.errors import (
    BudgetExceededError,
    GuardFailedError,
    InvalidProposalError,
    ProposalAccessError,
    ProposalDeciderError,
    ProposalNotFoundError,
    ProposalNotPendingError,
    RecordNotFoundError,
    RetryableTransactionError,
    RiskNotAcceptedError,
    ServiceError,
)
from tl_core.services.feed import PostToFeed, handle_post
from tl_core.services.links import AddLink, SuggestLink, handle_add_link, handle_suggest_link
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_core.services.records import handle_create_record, handle_update_record
from tl_core.services.reserved import refuse_reserved
from tl_core.services.settings import ChangeSetting, handle_change_setting
from tl_core.services.workflow import TransitionWorkflow, handle_transition_workflow
from tl_core.settings.layers import parse_layer
from tl_core.settings.permission import require_layer_writer
from tl_core.settings.registry import get_definition
from tl_core.settings.resolver import value_of
from tl_core.settings.views import get_view
from tl_core.text import (
    FORBIDDEN_TEXT,
    MSG_RECORD_ID,
    UNSEEN,
    agent_refused_character,
    has_forbidden_text,
    record_ids_in,
)
from tl_core.text import MESSAGE as FORBIDDEN_MESSAGE
from tl_core.threads.dispatch import (
    DispatchFromThread,
    check_dispatch_proposal,
    handle_dispatch_from_thread,
)
from tl_core.threads.errors import DispatchForbiddenError, DispatchRefusedError
from tl_core.typed_ids import TypedIdError, walk_typed_ids
from tl_core.uow import UnitOfWork
from tl_core.util import new_ulid, utcnow


class Factory(Protocol):
    """``factory(readonly=...)`` yields an entered unit of work. ``readonly`` may be passed by
    position or by keyword (``SqliteUowFactory``, ``PostgresUowFactory``, ``tl_api.Backend``)."""

    def __call__(self, readonly: bool = False) -> AbstractContextManager[UnitOfWork]: ...


Handler = Callable[[UnitOfWork, Any], CommandResult]


def _dispatch_needs_a_runner(uow: UnitOfWork, cmd: Any) -> CommandResult:
    """The table entry of ``DispatchFromThread``: it runs only through :func:`accept_proposal`."""
    raise ProposalAccessError("a dispatch is accepted with the accepting person's access")


BUDGET_ENV = "TL_AGENT_DAILY_PROPOSALS"
BUDGET_SETTING = "ai.agents.daily_proposals"
MAX_SUMMARY = 300
MAX_REASON = 1000
DEFAULT_SOURCE = "review"  # the Source of the decision events when the caller names none
ROLE_GUARD_KIND = "roles"

_PROPOSER = re.compile(r"(?:agent|user):[A-Za-z0-9][A-Za-z0-9_.@-]*")
#: A rule in ``propose`` mode proposes as ``svc:rule-<slug>`` (P1-I7, ADR-0017); nothing else with
#: the ``svc:`` prefix proposes. Accepting still needs the access of the command (ADR-0014).
_RULE_PROPOSER = re.compile(r"svc:rule-([a-z0-9][a-z0-9_.-]{0,80})")
#: The ``tool`` a rule's proposals carry: it is not an MCP tool and no agent can name it.
RULE_PROPOSAL_TOOL = "rule"
#: The ``tool`` of a proposal that holds an action needing approval (P1-I7): not an MCP tool either.
ACTION_PROPOSAL_TOOL = "action"
_PERSON = re.compile(r"user:[A-Za-z0-9][A-Za-z0-9_.@-]*")

#: command type name -> (model, handler) of the core commands. The keys are the values of
#: ``PROPOSABLE_TOOLS``. Use :func:`command_table` to include the modules' proposable commands.
COMMANDS: dict[str, tuple[type[Command], Handler]] = {
    "CreateRecord": (CreateRecord, handle_create_record),
    "SetPsetValues": (SetPsetValues, handle_set_pset_values),
    "AddLink": (AddLink, handle_add_link),
    "TransitionWorkflow": (TransitionWorkflow, handle_transition_workflow),
    "ChangeSetting": (ChangeSetting, handle_change_setting),
    # P1-I7 WS-B: ``accept_proposal`` runs it with the accepting person's ``holds`` and a runner.
    "DispatchFromThread": (DispatchFromThread, _dispatch_needs_a_runner),
    # P1-I7 WS-A: the commands a rule in ``propose`` mode may carry. No agent tool maps to them
    # (``PROPOSABLE_TOOLS`` is unchanged), so only ``propose_for_rule`` can create such a proposal.
    "UpdateRecord": (UpdateRecord, handle_update_record),
    "SuggestLink": (SuggestLink, handle_suggest_link),
    "PostToFeed": (PostToFeed, handle_post),
    "InvokeAction": (InvokeAction, lambda uow, cmd: _invoke_action(uow, cmd)),
}
#: What a rule may propose: the automation commands whose handler is in this table.
RULE_PROPOSABLE = frozenset(
    {
        "CreateRecord",
        "UpdateRecord",
        "SetPsetValues",
        "AddLink",
        "SuggestLink",
        "TransitionWorkflow",
        "PostToFeed",
        "InvokeAction",
    }
)

#: Who must accept a proposal of each core command: any signed-in person (ADR-0014).
CORE_ACCESS = dict.fromkeys(COMMANDS, "user")


def _module_command_for_rules(command_type: str) -> bool:
    """A command a module made proposable that automation may also produce (``AUTOMATION_COMMANDS``,
    for example ``EscalateTechnical``): a rule may propose it, a person with its access accepts."""
    from tl_core.integration.contract import AUTOMATION_COMMANDS

    return command_type in AUTOMATION_COMMANDS and command_type in command_table()


def proposable_tools() -> dict[str, str]:
    """Tool name -> command type: the core tools and the proposable commands of the modules."""
    return {
        **PROPOSABLE_TOOLS,
        **{
            tool: item.model.__name__
            for tool, item in module_proposables().items()
            if item.agent_tool
        },
    }


def command_table() -> dict[str, tuple[type[Command], Handler]]:
    """Command type name -> (model, handler), the core commands and the modules' proposable ones."""
    table = dict(COMMANDS)
    for item in module_proposables().values():
        table[item.model.__name__] = (item.model, item.handler)
    return table


def access_of(command_type: str) -> str | None:
    """What the accepting person must hold for a command type; ``None`` when nothing declares it.

    A command type with no declared access cannot be accepted (fail closed).
    """
    if command_type in CORE_ACCESS:
        return CORE_ACCESS[command_type]
    for item in module_proposables().values():
        if item.model.__name__ == command_type:
            return item.access
    return None


_COLUMNS = (
    "SELECT proposal_id, scope, tool, agent, command_type, command_json, summary, status, "
    "decided_by, reason, result_stream_id, seq, created_event_id, version FROM cur_proposals"
)
_BY_ID_SQL = text(_COLUMNS + " WHERE proposal_id = :proposal_id")
_BUDGET_SQL = text("SELECT COUNT(*) FROM cur_proposals WHERE agent = :agent AND created_day = :day")


#: The least rows ``list_proposals`` reads at a time once it has met a hidden proposal.
_LIST_BATCH = 500


class _DryRun(Exception):
    """Raised at the end of ``precheck`` so its unit of work rolls back."""


def _invoke_action(uow: UnitOfWork, cmd: InvokeAction) -> CommandResult:
    """The table's handler for ``InvokeAction``: without ``holds``, so only an action open to any
    signed-in person. ``accept_proposal`` calls the real handler with the accepting person's
    access. (Imported here: the actions service imports this module.)"""
    from tl_core.integration.actions.service import handle_invoke_action

    return handle_invoke_action(uow, cmd)


# --- naming ------------------------------------------------------------------------------------


#: What stands between the program's line and the agent's own text in a proposal's summary.
AGENT_MARK = " \u00b7 agent says: "
#: The middle dot of the mark and the signs that look like it: a value in a line has none.
_DOTS = re.compile("[\u00b7\u0387\u2022\u2027\u2219\u22c5\u30fb\uff65]")
_ELLIPSIS = "..."
#: The double quotes that look like the one a line quotes with: a value in a line has none.
_QUOTES = re.compile(
    "[\u02ba\u02dd\u02ee\u05f4\u201c-\u201f\u2033\u2036\u275d\u275e\u2e42\u3003\u301d-\u301f\uff02]"
)


@dataclass(frozen=True)
class Free:
    """A free text inside a program line: the part that may be cut. A key is a plain ``str``."""

    text: str


#: A key, code, date or number as a line writes it bare: no space, comma or quote to pass as more.
_NAME = re.compile(r"[\w.:/@#+-]+")


def quoted(value: object) -> str | Free:
    """A value of a proposal's line: a text is quoted, so that it cannot pass as the line's next
    part, and may be cut (so may a list or object that holds one); a number or a yes or no is
    never cut."""
    said = json.dumps(value, ensure_ascii=False)
    return Free(said) if isinstance(value, (str, list, dict)) and '"' in said else said


def named(value: str) -> str:
    """A key, code, date or name: bare when it has the shape of one, else quoted. Never cut: a line
    that does not fit with it whole is refused."""
    return value if _NAME.fullmatch(value) else json.dumps(value, ensure_ascii=False)


def details(
    *pairs: tuple[str, object], say: Callable[[Any], str | Free] = quoted
) -> list[str | Free]:
    """``, <label> <value>`` for each pair whose value is not None."""
    found: list[str | Free] = []
    for label, value in pairs:
        if value is not None:
            found += [f", {label} ", say(value)]
    return found


def _plain(value: str) -> str:
    # a direction mark or control character in a value is shown by its code, not obeyed
    shown = re.sub(r"\s+", " ", value)
    for pattern in (FORBIDDEN_TEXT, UNSEEN):  # a person's title may hold a joiner (emoji)
        shown = pattern.sub(lambda m: f"\\u{ord(m[0]):04x}", shown)
    return _QUOTES.sub("'", _DOTS.sub(".", shown))


def program_summary(line: Sequence[str | Free], said: str | None) -> str:
    """The summary of a proposal: the program's ``line`` first, always whole, then the agent's
    ``said`` after :data:`AGENT_MARK`, cut at the end to ``MAX_SUMMARY``.

    No part of the line can hold the mark, so what the agent writes always stands after it. A line
    that is too long is shortened in its :class:`Free` parts, never elsewhere; one that is still too
    long is refused (``InvalidProposalError``), so that no proposal is filed with part of a key.
    """
    parts = [_plain(p.text if isinstance(p, Free) else p) for p in line]
    free = [i for i, p in enumerate(line) if isinstance(p, Free)]
    while (excess := sum(map(len, parts)) - MAX_SUMMARY) > 0:
        longest = max(free, key=lambda i: len(parts[i]), default=None)
        if longest is None or len(parts[longest]) <= len(_ELLIPSIS):
            raise InvalidProposalError(
                f"what this proposes does not fit in {MAX_SUMMARY} characters; propose less at once"
            )
        keep = max(len(parts[longest]) - excess - len(_ELLIPSIS), 0)
        parts[longest] = parts[longest][:keep] + _ELLIPSIS
    program = "".join(parts)
    agent = " ".join((said or "").split())
    room = MAX_SUMMARY - len(program) - len(AGENT_MARK)
    if not agent or room <= 0:
        return program
    return program + AGENT_MARK + agent[:room].rstrip()


def source_for(agent: str) -> str:
    """``mcp:<id>`` for ``agent:<id>``: the ``source`` of everything done on the agent's behalf.

    Characters outside the ``source`` alphabet (``@``) become ``_``.
    """
    rule = _RULE_PROPOSER.fullmatch(agent)
    if rule is not None:
        return "rule:" + rule.group(1)  # a reserved source: the server sets it (FANOUT D2)
    if _PROPOSER.fullmatch(agent) is None:
        raise InvalidProposalError(f"{agent!r} is not 'agent:<id>' or 'user:<id>'")
    return "mcp:" + re.sub(r"[^A-Za-z0-9_.-]", "_", agent.partition(":")[2])


def daily_budget(conn: Connection | None = None) -> int:
    """Proposals one agent may create per UTC day.

    ``TL_AGENT_DAILY_PROPOSALS`` wins when it is set to a non-negative whole number (an operator
    or test override; anything else in it is ignored). Otherwise the company-wide setting
    ``ai.agents.daily_proposals`` read on ``conn``, else the platform default (500). 0 refuses
    every proposal.
    """
    raw = os.environ.get(BUDGET_ENV, "").strip()
    if raw.isascii() and raw.isdigit():
        return int(raw)
    if conn is not None:
        return int(value_of(conn, BUDGET_SETTING))
    return AGENT_DAILY_PROPOSALS


def _require_person(by: str, what: str) -> None:
    if _PERSON.fullmatch(by) is None:
        raise ProposalDeciderError(f"only a person (user:<id>) can {what} a proposal, not {by!r}")


def _day(moment: datetime) -> str:
    return moment.astimezone(UTC).date().isoformat()


# --- reads -------------------------------------------------------------------------------------


def _as_object(value: Any) -> dict[str, Any]:
    loaded = json.loads(value) if isinstance(value, (str, bytes, bytearray)) else value
    return dict(loaded) if isinstance(loaded, dict) else {}  # pyright: ignore[reportUnknownArgumentType]


def _setting_info(conn: Connection, command: dict[str, Any]) -> SettingProposalInfo:
    """The definition-backed facts about a ``ChangeSetting`` command (see SettingProposalInfo)."""
    key, layer = str(command.get("key", "")), str(command.get("layer", ""))
    reset = bool(command.get("reset", False))
    info = SettingProposalInfo(
        key=key,
        layer=layer,
        owner=layer.partition(":")[2] if layer.startswith("user:") else None,
        proposed_value=None if reset else command.get("value"),
        reset=reset,
    )
    try:
        defn = get_definition(key)
        ref = parse_layer(layer)
        view = get_view(
            conn,
            key,
            project=ref.ident if ref.kind == "project" else None,
            user=ref.ident if ref.kind == "user" else None,
        )
    except ServiceError:
        return info  # the key or layer is gone: risk and effect stay `unknown`
    return info.model_copy(
        update={
            "current_value": view.effective.value,
            "risk": defn.risk,
            "effect": defn.effect,
            "description": defn.description,
        }
    )


_CREATED_INTENT_SQL = text("SELECT intent FROM events WHERE event_id = :id")


def _stored_intent(conn: Connection, created_event_id: str) -> Intent | None:
    """The intent in the ``Proposal.Created`` event's column, as stored (ids, no redaction)."""
    stored = conn.execute(_CREATED_INTENT_SQL, {"id": created_event_id}).scalar_one_or_none()
    return Intent.model_validate_json(stored) if stored else None


def _created_intent(conn: Connection, created_event_id: str) -> Intent | None:
    """The stored intent as the current viewer may read it ("not available" for an unreadable
    reference)."""
    return redact_intent(
        conn, _stored_intent(conn, created_event_id), confidentiality.current_viewer()
    )


def _view(row: Any, conn: Connection | None = None) -> ProposalView:
    command = _as_object(row.command_json)
    setting = (
        _setting_info(conn, command)
        if conn is not None and row.command_type == "ChangeSetting"
        else None
    )
    return ProposalView(
        intent=_created_intent(conn, row.created_event_id) if conn is not None else None,
        setting=setting,
        proposal_id=row.proposal_id,
        scope=row.scope,
        tool=row.tool,
        agent=row.agent,
        command_type=row.command_type,
        command=_as_object(row.command_json),
        summary=row.summary,
        status=row.status,
        decided_by=row.decided_by,
        reason=row.reason,
        result_stream_id=row.result_stream_id,
        seq=row.seq,
    )


def _completed(conn: Connection, row: Any, view: ProposalView) -> ProposalView:
    """``view``, which passed the filter, with its intent and, of a setting, what it changes."""
    full = _view(row, conn)
    return view.model_copy(update={"intent": full.intent, "setting": full.setting})


def _carried_ids(value: Any, found: set[str]) -> None:
    """The ids a proposed command names anywhere, a locator's too, with no bound on their number:
    the reading the events of a proposal are judged by (``payload_record_ids``)."""
    found |= confidentiality.payload_record_ids(value)


def _readable(conn: Connection, views: list[ProposalView]) -> list[ProposalView]:
    """The proposals that carry no id of a record the viewer may not read, and no form template
    whose answer class the viewer may not read (ADR-0016)."""
    carried: dict[str, set[str]] = {}
    for view in views:
        ids: set[str] = set()
        _carried_ids(view.command, ids)
        carried[view.proposal_id] = ids
    every: set[str] = set()
    for ids in carried.values():
        every |= ids
    results = {v.result_stream_id for v in views if v.result_stream_id}
    hidden = confidentiality.hidden_among(conn, sorted(every | results))
    # a proposed submission holds answers: it is as hidden as its template's answer class says
    classed = confidentiality.hidden_answer_templates(conn, sorted(every))
    shown = [v for v in views if not (carried[v.proposal_id] & (hidden | classed))]
    # What an accepted command made may be a record the viewer cannot read (a restricted notice
    # made from an RFI): the proposal stays visible, the id of the new record does not.
    return [
        v.model_copy(update={"result_stream_id": None}) if v.result_stream_id in hidden else v
        for v in shown
    ]


def get_proposal(conn: Connection, proposal_id: str, *, scope: str | None = None) -> ProposalView:
    """One proposal. Raises ``ProposalNotFoundError`` for an unknown id, or one of another scope
    when ``scope`` is given, or one that carries a record the viewer may not read (ADR-0016)."""
    row = conn.execute(_BY_ID_SQL, {"proposal_id": proposal_id}).first()
    if row is None or (scope is not None and row.scope != scope):
        raise ProposalNotFoundError(f"no proposal {proposal_id!r}")
    shown = _readable(conn, [_view(row, conn)])
    if not shown:
        raise ProposalNotFoundError(f"no proposal {proposal_id!r}")
    return shown[0]


def list_proposals(
    conn: Connection,
    scope: str,
    *,
    status: ProposalStatus | None = "pending",
    agent: str | None = None,
    limit: int = 200,
) -> list[ProposalView]:
    """Proposals of ``scope``, oldest first (the review order). ``status`` None lists every
    status; ``agent`` narrows to one proposer. The oldest ``limit`` (default 200) that the
    viewer may read: the rows are read by ``seq`` in batches and cut after the filter."""
    clauses = ["scope = :scope", "seq > :after"]
    params: dict[str, Any] = {"scope": scope}
    if status is not None:
        clauses.append("status = :status")
        params["status"] = status
    if agent is not None:
        clauses.append("agent = :agent")
        params["agent"] = agent
    sql = text(f"{_COLUMNS} WHERE {' AND '.join(clauses)} ORDER BY seq ASC LIMIT :batch")
    shown: list[ProposalView] = []
    # the first batch is what was asked for: with nothing hidden it is the only one
    after, batch = 0, limit
    while len(shown) < limit:
        rows = conn.execute(sql, {**params, "after": after, "batch": batch}).all()
        # what a view asks the ledger for is read for the rows given, never for a hidden one
        readable = _readable(conn, [_view(row) for row in rows])[: limit - len(shown)]
        by_id = {row.proposal_id: row for row in rows}
        shown += [_completed(conn, by_id[v.proposal_id], v) for v in readable]
        if len(rows) < batch:
            break
        after, batch = rows[-1].seq, max(limit, _LIST_BATCH)
    return shown


def proposals_today(conn: Connection, agent: str, *, now: datetime | None = None) -> int:
    """How many proposals ``agent`` has created on the UTC day of ``now`` (default: today)."""
    day = _day(now if now is not None else utcnow())
    return int(conn.execute(_BUDGET_SQL, {"agent": agent, "day": day}).scalar_one())


# --- propose -----------------------------------------------------------------------------------


#: An agent's one-line fields take no line break and no direction mark, at any depth below them.
_ONE_LINE_TEXT = frozenset({"title", "note", "reason"})
#: Envelope fields the server sets: none of them is the proposer's text.
_ENVELOPE = frozenset({"actor", "source", "correlation_id", "causation_id", "idempotency_key"})


def _strings(value: Any) -> Iterable[tuple[str, str, bool]]:
    """``(field, text, one_line)`` of every string of a proposed command, dictionary keys
    included, at any depth."""
    todo: list[tuple[Any, str, bool]] = [(value, "command", False)]
    while todo:
        item, name, one_line = todo.pop()
        if isinstance(item, str):
            yield name, item, one_line
        elif isinstance(item, dict):
            for key, inner in reversed(cast("dict[str, Any]", item).items()):
                todo.append((inner, str(key), one_line or key in _ONE_LINE_TEXT))
                todo.append((str(key), name, True))
        elif isinstance(item, list):
            todo.extend((inner, name, one_line) for inner in reversed(cast("list[Any]", item)))


def _reference_paths(conn: Connection, command: Command) -> frozenset[str]:
    """The dotted paths the command's module says are references for this one command."""
    for item in module_proposables().values():
        if item.model is type(command) and item.reference_paths is not None:
            return item.reference_paths(conn, command)
    return frozenset()


def _check_ids(
    command: Command,
    summary: str,
    references: frozenset[str] = frozenset(),
    server_ids: frozenset[str] = frozenset(),
) -> None:
    """No record id in a proposed command but as a whole reference value, and none in the summary
    but one of those (``tl_core.typed_ids``). Nothing is looked up first, so a hidden id and a
    never-made one answer alike."""
    body = command.model_dump(mode="json", exclude=set(_ENVELOPE))
    try:
        carried = walk_typed_ids(
            type(command).__name__, body, references=references, server_ids=server_ids
        )
    except TypedIdError as exc:
        raise InvalidProposalError(str(exc)) from None
    # a summary's program line names a record without a key by the id the command carries
    if set(record_ids_in(summary)) - carried - server_ids:
        raise InvalidProposalError(f"summary: {MSG_RECORD_ID}")


def _check_characters(agent: str, command: Command, summary: str) -> None:
    """No hidden character in anything an agent writes."""
    if not agent.startswith("agent:"):
        return
    body = command.model_dump(mode="json", exclude=set(_ENVELOPE))
    for name, value, one_line in (*_strings(body), ("summary", summary, True)):
        char = agent_refused_character(value, multi_line=not one_line)
        if char is not None:
            raise InvalidProposalError(
                f"{name}: an agent's text must not hold the character U+{ord(char):04X}"
            )


def _check_proposal(
    tool: str,
    agent: str,
    command: Command,
    summary: str,
    references: frozenset[str] = frozenset(),
) -> str:
    tools = proposable_tools()
    command_type = tools.get(tool)
    if command_type is None:
        raise InvalidProposalError(
            f"{tool!r} does not propose changes; the tools that do are {', '.join(sorted(tools))}"
        )
    if type(command).__name__ != command_type:
        raise InvalidProposalError(
            f"{tool} carries a {command_type}, not a {type(command).__name__}"
        )
    source_for(agent)  # checks the shape
    refuse_reserved(command)
    clean = summary.strip()
    if not clean or len(clean) > MAX_SUMMARY:
        raise InvalidProposalError(f"summary must be 1 to {MAX_SUMMARY} characters")
    if has_forbidden_text(clean):  # a person reads this line and decides by it
        raise InvalidProposalError(f"summary: {FORBIDDEN_MESSAGE}")
    _check_ids(command, clean, references)
    _check_characters(agent, command, clean)
    if isinstance(command, ChangeSetting) and command.accept_risk:
        raise InvalidProposalError(
            "an agent cannot accept a risk; the person who accepts the proposal decides"
        )
    return clean


def _stored_command(command: Command, *, without: str | None = None) -> dict[str, Any]:
    """The command as a proposal keeps it: a field that was neither set nor has a value is left
    out, so that accepting it builds a command that changes the same fields (a null that was set is
    kept and clears). A default with a value stays, for the reviewer to read. An older proposal
    holds every field and reads as it did."""
    sent = command.model_fields_set
    return {
        name: value
        for name, value in command.model_dump(mode="json").items()
        if name != without and (value is not None or name in sent)
    }


def propose(
    uow: UnitOfWork,
    *,
    tool: str,
    agent: str,
    command: Command,
    summary: str,
    now: datetime | None = None,
    budget: int | None = None,
) -> ProposalView:
    """Record ``Proposal.Created`` for ``command`` (nothing else is written).

    Checks, with ``InvalidProposalError``: ``tool`` is in ``PROPOSABLE_TOOLS`` and matches the
    command's type, ``agent`` looks like ``agent:<id>``, the summary has 1 to ``MAX_SUMMARY``
    characters, and a workflow transition claims no roles. Then the budget: the agent may create
    ``budget`` (default ``daily_budget()``) proposals per UTC day of ``now`` (default: today), else
    ``BudgetExceededError``. The count and the append happen in one write transaction, and
    both adapters serialise writers on the ledger (SQLite's write lock, Postgres's advisory lock),
    so simultaneous proposals cannot overshoot it.

    The stored command has ``actor`` = the agent, ``source`` = ``mcp:<id>``, the proposal as its
    correlation and no cause. This function does not run the command; use :func:`submit` to get the
    handler's own refusals at proposal time.
    """
    references = _reference_paths(uow.conn(), command)
    clean = _check_proposal(tool, agent, command, summary, references)
    # one key, one proposal (P2-X1): a retry answers with the first one, counts nothing
    replay = idempotency.check(
        uow.conn(),
        agent,
        command.idempotency_key,
        "propose",
        {"tool": tool, "summary": clean, "command": command.model_dump(mode="json")},
    )
    if replay is not None:
        from tl_core.integration.actor_access import viewer_of as replay_viewer

        stream_id = replay.result_ids[0]
        if confidentiality.hidden_among(uow.conn(), [stream_id], replay_viewer(uow.conn(), agent)):
            raise RecordNotFoundError(f"no record {stream_id!r}")
        return get_proposal(uow.conn(), stream_id)
    source = source_for(agent)
    agent_scope.check_filing(uow.conn(), agent, command)  # P2-X2: after replay, before budget
    agent_stop.require_not_stopped(uow.conn(), agent)
    agent_scope.check_queue_cap(uow.conn(), agent, command)
    limit = budget if budget is not None else daily_budget(uow.conn())
    if proposals_today(uow.conn(), agent, now=now) >= limit:
        raise BudgetExceededError(
            f"{agent} has used its {limit} proposals for today (UTC); try again tomorrow"
        )
    proposal_id = new_ulid()
    from tl_core.integration.actor_access import viewer_of

    # the agent's own reading of its references (ADR-0025 d4); ids are stored, in the event column
    checked = check_intent(command, uow.conn(), viewer_of(uow.conn(), agent))
    stored = checked.model_copy(
        update={
            "actor": agent,
            "source": source,
            "correlation_id": proposal_id,
            "causation_id": None,
            "idempotency_key": None,
        }
    )
    uow.append(
        stream_id=proposal_id,
        stream_type=PROPOSAL_STREAM_TYPE,
        scope=command.scope,
        expected_version=0,
        events=[
            NewEvent(
                event_type=PROPOSAL_CREATED,
                effective_at=now,
                intent=stored.intent,
                payload={
                    "proposal_id": proposal_id,
                    "tool": tool,
                    "agent": agent,
                    "command_type": type(command).__name__,
                    "command": _stored_command(stored, without="intent"),
                    "summary": clean,
                },
            )
        ],
        actor=agent,
        source=source,
        correlation_id=proposal_id,
    )
    idempotency.record(uow.conn(), agent, command.idempotency_key, [proposal_id])
    return get_proposal(uow.conn(), proposal_id)


def propose_for_rule(
    uow: UnitOfWork,
    *,
    proposer: str,
    command: Command,
    summary: str,
    trigger_event_id: str,
    correlation_id: str,
    now: datetime | None = None,
    budget: int | None = None,
) -> ProposalView:
    """Record ``Proposal.Created`` for one command of a rule in ``propose`` mode (D3, D7).

    ``proposer`` is ``svc:rule-<slug>``, the rule's service actor; ``trigger_event_id`` is the
    event that matched (the proposal's cause, kept in its correlation with ``correlation_id``, the
    triggering event's). The command must be one a rule may propose (``RULE_PROPOSABLE``) and must
    not name a server-set identifier. The proposer has the same daily budget as an agent: a rule
    cannot flood the review queue. Accepting is a person's, with the access of the command
    (``accept_proposal``); the stored command runs as that person with the source ``rule:<slug>``.
    """
    if _RULE_PROPOSER.fullmatch(proposer) is None:
        raise InvalidProposalError(f"{proposer!r} is not 'svc:rule-<slug>'")
    command_type = type(command).__name__
    if command_type not in RULE_PROPOSABLE and not _module_command_for_rules(command_type):
        raise InvalidProposalError(f"a rule cannot propose a {command_type}")
    refuse_reserved(command)
    clean = summary.strip()
    if not clean or len(clean) > MAX_SUMMARY:
        raise InvalidProposalError(f"summary must be 1 to {MAX_SUMMARY} characters")
    # a rule's text may name the event it answers (``${event_id}``): an id that is no record's
    answered = frozenset({trigger_event_id} if trigger_event_id else ())
    _check_ids(command, clean, _reference_paths(uow.conn(), command), answered)
    if isinstance(command, AddLink) and command.link_source != "rule":
        raise InvalidProposalError("a link a rule proposes has the link source 'rule'")
    source = source_for(proposer)
    limit = budget if budget is not None else daily_budget(uow.conn())
    if proposals_today(uow.conn(), proposer, now=now) >= limit:
        raise BudgetExceededError(
            f"{proposer} has used its {limit} proposals for today (UTC); try again tomorrow"
        )
    proposal_id = new_ulid()
    stored = command.model_copy(
        update={
            "actor": proposer,
            "source": source,
            "correlation_id": correlation_id,
            "causation_id": trigger_event_id,
            "idempotency_key": None,
        }
    )
    uow.append(
        stream_id=proposal_id,
        stream_type=PROPOSAL_STREAM_TYPE,
        scope=command.scope,
        expected_version=0,
        events=[
            NewEvent(
                event_type=PROPOSAL_CREATED,
                effective_at=now,
                payload={
                    "proposal_id": proposal_id,
                    "tool": RULE_PROPOSAL_TOOL,
                    "agent": proposer,
                    "command_type": command_type,
                    "command": _stored_command(stored),
                    "summary": clean,
                },
            )
        ],
        actor=proposer,
        source=source,
        correlation_id=correlation_id,
        causation_id=trigger_event_id,
    )
    return get_proposal(uow.conn(), proposal_id)


def propose_action(
    uow: UnitOfWork,
    *,
    proposer: str,
    command: InvokeAction,
    summary: str,
    now: datetime | None = None,
    budget: int | None = None,
) -> ProposalView:
    """Record an action that needs a second person's approval (brief §18.7 ``requires_approval``).

    ``proposer`` is the person who asked (``user:<id>``) or the rule that did. The stored command
    keeps the source it came with; accepting it runs ``InvokeAction`` again as the accepting
    person, who must hold the action's access and must not be the proposer
    (:func:`accept_proposal`). Same daily budget as an agent.
    """
    if _PERSON.fullmatch(proposer) is None and _RULE_PROPOSER.fullmatch(proposer) is None:
        raise InvalidProposalError(f"{proposer!r} is not 'user:<id>' or 'svc:rule-<slug>'")
    refuse_reserved(command)
    clean = summary.strip()
    if not clean or len(clean) > MAX_SUMMARY:
        raise InvalidProposalError(f"summary must be 1 to {MAX_SUMMARY} characters")
    _check_ids(command, clean)
    limit = budget if budget is not None else daily_budget(uow.conn())
    if proposals_today(uow.conn(), proposer, now=now) >= limit:
        raise BudgetExceededError(
            f"{proposer} has used its {limit} proposals for today (UTC); try again tomorrow"
        )
    proposal_id = new_ulid()
    stored = command.model_copy(
        update={
            "actor": proposer,
            "correlation_id": proposal_id,
            "causation_id": None,
            "idempotency_key": None,
        }
    )
    uow.append(
        stream_id=proposal_id,
        stream_type=PROPOSAL_STREAM_TYPE,
        scope=command.scope,
        expected_version=0,
        events=[
            NewEvent(
                event_type=PROPOSAL_CREATED,
                effective_at=now,
                payload={
                    "proposal_id": proposal_id,
                    "tool": ACTION_PROPOSAL_TOOL,
                    "agent": proposer,
                    "command_type": "InvokeAction",
                    "command": stored.model_dump(mode="json"),
                    "summary": clean,
                },
            )
        ],
        actor=proposer,
        source=command.source,
        correlation_id=proposal_id,
    )
    return get_proposal(uow.conn(), proposal_id)


def _only_role_guards_failed(exc: GuardFailedError) -> bool:
    failed = [r for r in exc.results if not r.passed]
    return bool(failed) and all(r.kind == ROLE_GUARD_KIND for r in failed)


def precheck(
    factory: Factory, *, tool: str, command: Command, runner: CommandRunner | None = None
) -> None:
    """Run ``command`` through its handler in a unit of work that is rolled back.

    Raises what the handler raises (``RecordNotFoundError``, ``PsetValidationError``,
    ``ConcurrencyError``, ``GuardFailedError`` ...), so an agent learns at proposal time that a
    change could not be applied now. Nothing is kept: the unit of work ends in an exception, so no
    event is published and a number the allocator took goes back. A transition that is refused only
    by a role guard passes, because the agent has no roles; the accepting person supplies theirs.

    A ``DispatchFromThread`` is not run: it is planned as the agent (``check_dispatch_proposal``),
    which needs ``runner``.
    """
    command_type = proposable_tools().get(tool)
    if command_type is None or type(command).__name__ != command_type:
        raise InvalidProposalError(f"{tool!r} does not carry a {type(command).__name__}")
    if isinstance(command, DispatchFromThread):
        if runner is None:
            raise InvalidProposalError("a dispatch is checked where commands can run")
        check_dispatch_proposal(factory, command, runner=runner)
        return
    handler = command_table()[command_type][1]
    try:
        with factory(readonly=False) as uow:
            try:
                if isinstance(command, ChangeSetting):  # the accepter is checked, not the agent
                    handle_change_setting(uow, command, check_writer=False)
                else:
                    handler(uow, command)
            except GuardFailedError as exc:
                if not _only_role_guards_failed(exc):
                    raise
            except RiskNotAcceptedError:
                pass  # a dangerous setting: the person who accepts supplies "I accept the risk"
            raise _DryRun
    except _DryRun:
        return


def submit(
    factory: Factory,
    *,
    tool: str,
    agent: str,
    command: Command,
    summary: str,
    now: datetime | None = None,
    budget: int | None = None,
    runner: CommandRunner | None = None,
) -> ProposalView:
    """:func:`precheck` the command, then :func:`propose` it in a fresh unit of work.

    The cheap checks (tool, summary, roles, budget) run first, so an over-budget agent costs no
    dry run. Raises what either step raises.
    """
    with factory(readonly=True) as uow:
        references = _reference_paths(uow.conn(), command)
    clean = _check_proposal(tool, agent, command, summary, references)
    if command.idempotency_key is not None:
        # a filed key answers first (P2-X1): no budget use, no dry run, no event
        with factory(readonly=True) as uow:
            replay = idempotency.lookup(
                uow.conn(),
                agent,
                command.idempotency_key,
                "propose",
                {"tool": tool, "summary": clean, "command": command.model_dump(mode="json")},
            )
            if replay is not None:
                from tl_core.integration.actor_access import viewer_of as replay_viewer

                stream_id = replay.result_ids[0]
                viewer = replay_viewer(uow.conn(), agent)
                if confidentiality.hidden_among(uow.conn(), [stream_id], viewer):
                    raise RecordNotFoundError(f"no record {stream_id!r}")
                return get_proposal(uow.conn(), stream_id)
    with factory(readonly=True) as uow:
        agent_scope.check_filing(uow.conn(), agent, command)  # P2-X2: after replay, before budget
        agent_stop.require_not_stopped(uow.conn(), agent)
        agent_scope.check_queue_cap(uow.conn(), agent, command)
        limit = budget if budget is not None else daily_budget(uow.conn())
        if proposals_today(uow.conn(), agent, now=now) >= limit:
            raise BudgetExceededError(
                f"{agent} has used its {limit} proposals for today (UTC); try again tomorrow"
            )
    precheck(factory, tool=tool, command=command.model_copy(update={"actor": agent}), runner=runner)
    with factory(readonly=False) as uow:
        return propose(
            uow, tool=tool, agent=agent, command=command, summary=summary, now=now, budget=budget
        )


# --- decide ------------------------------------------------------------------------------------


def _pending(uow: UnitOfWork, proposal_id: str) -> Any:
    row = uow.conn().execute(_BY_ID_SQL, {"proposal_id": proposal_id}).first()
    if row is None:
        raise ProposalNotFoundError(f"no proposal {proposal_id!r}")
    if not _readable(uow.conn(), [_view(row, uow.conn())]):
        # a proposal that carries a record the decider may not read does not exist for them
        raise ProposalNotFoundError(f"no proposal {proposal_id!r}")
    if row.status != "pending":
        raise ProposalNotPendingError(f"proposal {proposal_id} is already {row.status}")
    return row


def _decide(
    uow: UnitOfWork,
    row: Any,
    *,
    event_type: str,
    payload: dict[str, Any],
    by: str,
    source: str,
) -> None:
    uow.append(
        stream_id=row.proposal_id,
        stream_type=PROPOSAL_STREAM_TYPE,
        scope=row.scope,
        expected_version=row.version,
        events=[
            NewEvent(event_type=event_type, payload={"proposal_id": row.proposal_id, **payload})
        ],
        actor=by,
        source=source,
        correlation_id=row.proposal_id,
        causation_id=row.created_event_id,
    )


#: (proposal id, proposer) while :func:`accept_proposal` runs the stored command; else None.
_ACCEPTING: ContextVar[tuple[str, str] | None] = ContextVar("tl_accepting_proposal", default=None)


@contextmanager
def _accepting(proposal_id: str, proposer: str) -> Generator[None]:
    token = _ACCEPTING.set((proposal_id, proposer))
    try:
        yield
    finally:
        _ACCEPTING.reset(token)


def accepting_proposal() -> dict[str, str] | None:
    """``{id, proposer}`` of the proposal whose accept is running this command, else None.

    For an event that says an accepted proposal wrote it. Only :func:`accept_proposal` sets it,
    from the ``cur_proposals`` row it decides; no field of a command does, so a client that sends
    a proposal's correlation and causation ids gets None.
    """
    found = _ACCEPTING.get()
    return None if found is None else {"id": found[0], "proposer": found[1]}


def _require_access(command_type: str, holds: Callable[[str], bool] | None) -> None:
    """Refuse to run a command whose accepting person lacks the access it needs (fail closed).

    ``holds(level)`` says whether the accepting person has ``controller`` or ``admin``; without it
    only ``user`` commands run. A command type nobody declared access for never runs.
    """
    needed = access_of(command_type)
    if needed is None:
        raise ProposalAccessError(
            f"{command_type} has no declared access, so it cannot be accepted"
        )
    if needed != "user" and (holds is None or not holds(needed)):
        raise ProposalAccessError(
            f"accepting a {command_type} proposal needs the {needed} role"
            + (" (admin or document controller)" if needed == "controller" else "")
        )


def _require_module_access(uow: UnitOfWork, command: Command, holder: Holder) -> None:
    """The accepter's module roles on the stored command's scope (a no-op for a core command)."""
    try:
        require_command_access(uow.conn(), command, holder=holder)
    except ForbiddenError as exc:
        raise ProposalAccessError(str(exc)) from exc


#: Why an agent's stored command is not run; it names no record, module or scope.
CLOSED_RECORD_TEXT = "an agent cannot propose this change"


def _require_no_closed_record(
    conn: Connection, agent: str, commands: Iterable[tuple[str, object]]
) -> None:
    """Refuse an agent's stored command, or plan, that names a record closed to agents (SX1 F3)."""
    if agent.startswith("agent:") and any(
        agent_scope.names_a_closed_record(conn, agent, command_type, payload)
        for command_type, payload in commands
    ):
        raise InvalidProposalError(CLOSED_RECORD_TEXT)


def accept_proposal(
    uow: UnitOfWork,
    *,
    proposal_id: str,
    by: str,
    roles: Sequence[str] = (),
    accept_risk: bool = False,
    source: str = DEFAULT_SOURCE,
    holds: Callable[[str], bool] | None = None,
    runner: CommandRunner | None = None,
    holder: Holder | None = None,
) -> ProposalView:
    """Run the stored command as ``by`` and append ``Proposal.Accepted``, in ``uow``.

    ``by`` must be a person (``ProposalDeciderError``); the proposal must be pending
    (``ProposalNotPendingError``). The command runs with ``actor`` = ``by``, ``source`` =
    ``mcp:<agent>``, ``causation_id`` = the ``Proposal.Created`` event and ``correlation_id`` = the
    proposal id. ``roles`` are the workflow roles ``by`` holds, used by a transition: the caller
    derives them from the authenticated account (``tl_core.workflow.roles.workflow_roles``), never
    from what the person typed, and a stored command carries none. ``accept_risk`` is the person's
    "I accept the risk" for a setting change on a ``dangerous`` key (the stored command never
    carries it). If the command is refused its error propagates and the caller's block rolls back;
    callers use :func:`accept_or_fail`, which then records ``Proposal.Failed``. ``source`` labels
    the decision event (``cli``, ``api``).

    ``holds(level)`` tells whether ``by`` holds the ``controller`` or ``admin`` access a command may
    need (ADR-0014): the command runs as ``by`` and gets no more rights through a proposal than
    ``by`` has. Without it only commands that any signed-in person may run are accepted;
    ``ProposalAccessError`` otherwise, with the proposal still pending.

    A ``DispatchFromThread`` proposal needs ``runner`` (the typed command table, ADR-0018): its
    access depends on its content, so the handler plans the stored command line again as ``by``,
    with ``by``'s ``holds``, and runs it only if every planned command is permitted to ``by`` and
    the plan is the one the agent proposed (the stored token). Otherwise the proposal fails.

    With a ``holder`` (the API passes the signed-in principal's), a module command is also decided
    by the module role table for ``by``: ``by`` needs the command's access word for that module on
    the stored command's own scope (``require_command_access``, ADR-0021), or the proposal stays
    pending with ``ProposalAccessError``. An entry point that passes none keeps the account-role
    check above only.
    """
    _require_person(by, "accept")
    row = _pending(uow, proposal_id)
    if row.tool != ACTION_PROPOSAL_TOOL:
        agent_stop.require_not_stopped(uow.conn(), row.agent)  # P2-X2
    _require_access(row.command_type, holds)
    if row.tool == ACTION_PROPOSAL_TOOL and row.agent == by:
        raise ProposalDeciderError("an action that needs approval is approved by another person")
    model, handler = command_table()[row.command_type]
    data = _as_object(row.command_json)
    data.update(
        actor=by,
        correlation_id=proposal_id,
        causation_id=row.created_event_id,
    )
    if row.tool != ACTION_PROPOSAL_TOOL:
        data["source"] = source_for(row.agent)
    if row.tool == RULE_PROPOSAL_TOOL:
        # A rule never names a record version (it could not know one): the command changes the
        # record as it is when a person accepts it, as it would have when the rule ran.
        from tl_core.integration.automation import stream_version_now, wants_current_version

        if wants_current_version(model):
            data["expected_version"] = stream_version_now(uow.conn(), str(data["stream_id"]))
    data.pop("actor_roles", None)  # a stored command never carries roles; none is honoured
    if model is ChangeSetting:
        data["accept_risk"] = accept_risk
    command = model.model_validate(data)
    if holder is not None:
        _require_module_access(uow, command, holder)
    if isinstance(command, ChangeSetting):  # D5: the accepter must be allowed to write that layer
        try:
            require_layer_writer(uow.conn(), by, command.layer)
        except ForbiddenError as exc:  # the proposal stays pending for someone who may
            raise ProposalAccessError(str(exc)) from exc
    stored = (row.command_type, command.model_dump(mode="json"))
    if not isinstance(command, DispatchFromThread):  # a dispatch is judged with its plan, below
        _require_no_closed_record(uow.conn(), row.agent, [stored])
    stored_intent = _stored_intent(uow.conn(), row.created_event_id)  # the Created event's column
    # the intent goes on the command's events only, not on the decision
    with intent_scope(stored_intent), _accepting(proposal_id, str(row.agent)):
        if isinstance(command, TransitionWorkflow):
            result = handle_transition_workflow(uow, command, roles=roles)
        elif isinstance(command, DispatchFromThread):
            if runner is None or holds is None:
                raise ProposalAccessError(
                    "a dispatch proposal is accepted where commands can run, with the accepting "
                    "person's access"
                )
            from tl_core.integration.errors import ActionAccessError, CommandAccessError

            if not holds("user"):  # a person with no account decides nothing; the proposal waits
                raise ProposalAccessError("accepting a dispatch needs an active account")

            def judge(planned: list[PlannedCommand]) -> None:
                plan = [(item.command_type, item.command) for item in planned]
                _require_no_closed_record(uow.conn(), row.agent, [stored, *plan])

            try:
                result = handle_dispatch_from_thread(
                    uow, command, holds=holds, runner=runner, judge=judge
                )
            except (CommandAccessError, ActionAccessError, DispatchForbiddenError) as exc:
                # the accepting person lacks the access or the role: the proposal stays pending for
                # someone who has it, and a person who may not decide cannot fail it (N1)
                raise ProposalAccessError(str(exc)) from exc
            except DispatchRefusedError as exc:
                if exc.problems and all(p.get("code") == "not_permitted" for p in exc.problems):
                    raise ProposalAccessError(str(exc)) from exc
                raise
        elif isinstance(command, InvokeAction):
            from tl_core.integration.actions.service import handle_invoke_action
            from tl_core.integration.errors import ActionAccessError

            try:
                result = handle_invoke_action(
                    uow, command, holds=holds, proposal_id=proposal_id, invoked_by=row.agent
                )
            except (
                ActionAccessError
            ) as exc:  # the proposal stays pending; it is not a failure of it
                raise ProposalAccessError(str(exc)) from exc
        elif row.tool == RULE_PROPOSAL_TOOL and isinstance(command, AddLink):
            # A rule's link has the link source ``rule``, which a person cannot claim. The server
            # applies it here, and only for a proposal a rule made (``propose_for_rule`` checked
            # it).
            link_handler = cast(Any, handler)
            result = link_handler(uow, command, system_source="rule")
        else:
            result = handler(uow, command)
    _decide(
        uow,
        row,
        event_type=PROPOSAL_ACCEPTED,
        payload={"by": by, "result_stream_id": result.stream_id, "result_version": result.version},
        by=by,
        source=source,
    )
    return get_proposal(uow.conn(), proposal_id)


def reject_proposal(
    uow: UnitOfWork, *, proposal_id: str, by: str, reason: str, source: str = DEFAULT_SOURCE
) -> ProposalView:
    """Append ``Proposal.Rejected``. The command never runs. ``reason`` has 1 to ``MAX_REASON``
    characters."""
    _require_person(by, "reject")
    clean = reason.strip()
    if not clean or len(clean) > MAX_REASON:
        raise InvalidProposalError(f"reason must be 1 to {MAX_REASON} characters")
    row = _pending(uow, proposal_id)
    _decide(
        uow,
        row,
        event_type=PROPOSAL_REJECTED,
        payload={"by": by, "reason": clean},
        by=by,
        source=source,
    )
    return get_proposal(uow.conn(), proposal_id)


def fail_proposal(
    uow: UnitOfWork, *, proposal_id: str, by: str, error: str, source: str = DEFAULT_SOURCE
) -> ProposalView:
    """Append ``Proposal.Failed`` for a pending proposal whose command was refused on accept."""
    _require_person(by, "accept")
    row = _pending(uow, proposal_id)
    _decide(
        uow,
        row,
        event_type=PROPOSAL_FAILED,
        payload={"by": by, "error": error[:MAX_REASON]},
        by=by,
        source=source,
    )
    return get_proposal(uow.conn(), proposal_id)


def accept_or_fail(
    factory: Factory,
    *,
    proposal_id: str,
    by: str,
    roles: Sequence[str] = (),
    accept_risk: bool = False,
    source: str = DEFAULT_SOURCE,
    holds: Callable[[str], bool] | None = None,
    runner: CommandRunner | None = None,
    holder: Holder | None = None,
) -> ProposalView:
    """Accept; if the command is refused, roll it back and record ``Proposal.Failed``.

    Returns the proposal as ``accepted`` or as ``failed`` (the view's ``reason`` is the error).
    Raises, without recording anything, for an unknown or already decided proposal, a decider that
    is not a person, a change to a ``dangerous`` setting without ``accept_risk``
    (``RiskNotAcceptedError``: the proposal stays pending, so the person can accept again after
    reading what it changes), an accept of a stopped agent's proposal (``AgentStoppedError``: it
    stays pending, held until ``Agent.Resumed``), and a transient database failure
    (``RetryableTransactionError``: running it again may work). A second person accepting at the
    same moment gets ``ProposalNotPendingError``.
    """
    try:
        with factory(readonly=False) as uow:
            return accept_proposal(
                uow,
                proposal_id=proposal_id,
                by=by,
                roles=roles,
                accept_risk=accept_risk,
                source=source,
                holds=holds,
                runner=runner,
                holder=holder,
            )
    except (
        ProposalNotFoundError,
        ProposalNotPendingError,
        ProposalDeciderError,
        ProposalAccessError,
    ):
        raise
    except RiskNotAcceptedError:
        raise  # the person has not confirmed the risk yet: the proposal stays pending
    except agent_stop.AgentStoppedError:
        raise  # the agent is stopped: the proposal stays pending, so it reads as held (P2-X2-S3b)
    except RetryableTransactionError:
        raise
    except (ServiceError, ConcurrencyError, ValidationError) as exc:
        error = f"{type(exc).__name__}: {exc}"
        failure = exc
    with factory(readonly=False) as uow:
        # decided meanwhile (a race on the proposal stream): not ours
        row = _pending(uow, proposal_id)
        if row.command_type not in CORE_ACCESS:
            # A module's refusal text may name a record the proposal's readers cannot read (the
            # number of a restricted notice): the stored reason is the error class and a fixed
            # sentence (ADR-0016, ADR-0019); the controller reads the item to see why.
            error = f"{type(failure).__name__}: the module refused the command"
        return fail_proposal(uow, proposal_id=proposal_id, by=by, error=error, source=source)
