"""Run one command as the person a binding belongs to, with no web session (ADR-0036 d9, Sec-8).

``act_as_person`` is the single authentication path that is not a sign-in. A confirmed text from a
bound number runs a command as ``user:<name>`` with the source ``channel:<binding id>`` and the
correlation id ``channel:<message id>``. It is reachable only from the channel worker (a test
walks the source tree for any other caller) and it is closed:

* the caller lists the command types it may run (``allowed``); any other type is refused;
* the binding is read again in ``uow``, the unit the command runs in, so a STOP that committed a
  moment ago or one made earlier in the same unit is seen: only an ``active`` binding whose consent
  is ``opted_in`` acts (ended, ``notices_only``, ``pending`` and opted-out ones are refused);
* the account is read again in ``uow``: an active account of kind ``person`` whose actor text is
  exactly the binding's (never an ``agent:`` account, a ``sim`` or a disabled one);
* a command marked tier B waits out the rebind cool-off. No tier B act exists yet; the check is a
  hook the caller supplies, and with none a tier B act is refused (fail closed). Tier A, the
  default, never waits.

It writes nothing of its own: every refusal happens before the command runs, and the command's own
events are the only writes. The command's own access check still runs, for the person's own roles:
``runner.run`` decides by the module role table and the account's roles, so a person who lacks the
command's word is refused by the command, never by this function. ``tl_core`` never imports a
``CommandRunner``; the worker passes the one its entry point built. No refusal text holds an
address, a code, a token or an id.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Final, Literal

from sqlalchemy import text

from tl_core.auth.names import actor_for, is_id
from tl_core.auth.queries import find_account
from tl_core.integration.contract import CommandRunner
from tl_core.services.commands import Command, CommandResult
from tl_core.uow import UnitOfWork

#: What a text may finish for a form (ADR-0080 d9, design 5.6): the closed list, by command name.
#: Sign-offs and every controller act stay off the channel (tiers B and C). Adding to the list is
#: an owner decision. Core imports no module, so the caller resolves the names with its runner
#: (:func:`message_fill_allowed`).
MESSAGE_FILL_COMMANDS: Final[tuple[str, ...]] = (
    "SubmitForm",
    "SaveFormDraft",
    "RequestPermit",
    "SignOnPermit",
    "HandBackPermit",
)

ActReason = Literal[
    "binding_state", "opted_out", "account_disabled", "account_kind", "cooloff", "not_allowed"
]
#: The closed set of refusals, and the one fixed text of each.
REFUSALS: Final[dict[ActReason, str]] = {
    "binding_state": "this binding cannot act",
    "opted_out": "this binding is opted out",
    "account_disabled": "the account of this binding cannot act",
    "account_kind": "only a person's account can act by text",
    "cooloff": "this binding is still in its cool-off",
    "not_allowed": "this command cannot be run by text",
}
Tier = Literal["A", "B"]
#: When the cool-off of a binding ends (``None``: it is not cooling). Read in the act's own unit.
CooloffEnds = Callable[[UnitOfWork, str], datetime | None]

_ACTIVE: Final = "active"
_OPTED_IN: Final = "opted_in"
_MAX_MESSAGE_ID: Final = 128
_BINDING = "SELECT account, state, consent FROM cur_channel_binding WHERE id = :id"


class ActAsPersonRefused(Exception):
    """A closed refusal: ``reason`` is one of :data:`REFUSALS`; the text is fixed; nothing ran."""

    def __init__(self, reason: ActReason) -> None:
        self.reason: ActReason = reason
        super().__init__(REFUSALS[reason])


def _message_id_ok(message_id: str) -> bool:
    return (
        0 < len(message_id) <= _MAX_MESSAGE_ID
        and message_id.isascii()
        and message_id.isprintable()
        and " " not in message_id
    )


def act_as_person(
    uow: UnitOfWork,
    binding_id: str,
    command: Command,
    *,
    message_id: str,
    clock: Callable[[], datetime],
    runner: CommandRunner,
    allowed: frozenset[type[Command]],
    tier: Tier = "A",
    cooloff_ends: CooloffEnds | None = None,
) -> CommandResult:
    """Run ``command`` as the person of binding ``binding_id``; raise :class:`ActAsPersonRefused`.

    ``uow`` is a write unit (the command writes in it). The command's ``actor``, ``source`` and
    ``correlation_id`` are replaced, and its causation id, intent and idempotency key dropped:
    whatever the caller put there is never run. ``tier`` is exactly ``"A"`` or ``"B"``; any other
    value is refused as ``cooloff``. ``clock`` is read only for the tier B
    cool-off. Anything the command itself raises (its access check, a stale state) propagates; the
    caller's unit of work rolls back.
    """
    if tier not in ("A", "B"):  # a tier nobody defined waits like the strictest one: refused
        raise ActAsPersonRefused("cooloff")
    if type(command) not in allowed:  # exact type: a subclass of an allowed command is not allowed
        raise ActAsPersonRefused("not_allowed")
    if not _message_id_ok(message_id):
        raise ValueError("message_id must be 1 to 128 printable ASCII characters, no space")
    if not is_id(binding_id):
        raise ActAsPersonRefused("binding_state")
    conn = uow.conn()
    found = conn.execute(text(_BINDING), {"id": binding_id}).first()
    if found is None or str(found.state) != _ACTIVE:
        raise ActAsPersonRefused("binding_state")
    if str(found.consent) != _OPTED_IN:
        raise ActAsPersonRefused("opted_out")
    actor = str(found.account)
    prefix, _, name = actor.partition(":")
    if prefix != "user" or not name:  # an ``agent:`` actor text is never a person
        raise ActAsPersonRefused("account_kind")
    try:
        account = find_account(conn, username=name)
    except Exception:  # an unusable name is no account
        account = None
    if account is None:
        raise ActAsPersonRefused("account_disabled")
    if account.kind != "person":  # an agent or a sim account, whatever its name says
        raise ActAsPersonRefused("account_kind")
    if account.status != "active" or actor != actor_for(account.kind, account.username):
        raise ActAsPersonRefused("account_disabled")
    if tier == "B":
        ends = None if cooloff_ends is None else cooloff_ends(uow, binding_id)
        if cooloff_ends is None or (ends is not None and clock() < ends):
            raise ActAsPersonRefused("cooloff")
    run_as = command.model_copy(
        update={
            "actor": actor,
            "source": f"channel:{binding_id}",
            "correlation_id": f"channel:{message_id}",
            "causation_id": None,  # the caller's own chain is not the person's
            "idempotency_key": None,
            "intent": None,
        }
    )
    return runner.run(uow, run_as)


def message_fill_allowed(runner: CommandRunner) -> frozenset[type[Command]]:
    """The command models of :data:`MESSAGE_FILL_COMMANDS` that ``runner`` knows: the ``allowed``
    set of a form's confirm. A name the runner does not know is left out (it can never run)."""
    models = (runner.model_of(name) for name in MESSAGE_FILL_COMMANDS)
    return frozenset(m for m in models if m is not None)


__all__ = [
    "MESSAGE_FILL_COMMANDS",
    "REFUSALS",
    "ActAsPersonRefused",
    "act_as_person",
    "message_fill_allowed",
]
