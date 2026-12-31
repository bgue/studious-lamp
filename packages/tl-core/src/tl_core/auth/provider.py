"""The password identity provider and the role authorizer (ADR-0009 sections 5 and 11).

``PasswordIdentityProvider`` is the Phase 1 :class:`~tl_core.auth.types.IdentityProvider`. Entra ID
(OIDC) replaces it behind the same two methods; callers only ever see a ``Principal``.
``RoleAuthorizer`` is the coarse gate: account roles by action prefix. Which module command a
person may run on which project is decided after it, by ``module_roles.require_command_access``.
"""

from __future__ import annotations

from collections.abc import Callable

from tl_core.auth import sessions
from tl_core.auth._time import Clock
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.sessions import UowFactory
from tl_core.auth.types import ADMIN_ACTION_PREFIX, CONTROL_ACTION_PREFIX, Principal
from tl_core.util import utcnow

CONTROL_COMMAND_PREFIX = f"{CONTROL_ACTION_PREFIX}command."


class PasswordIdentityProvider:
    """Username and password, session tokens and agent tokens, against the local account store."""

    def __init__(self, backend: UowFactory, *, clock: Clock = utcnow) -> None:
        self._backend = backend
        self._clock = clock

    def authenticate_password(self, username: str, password: str) -> Principal:
        principal, _ = sessions.authenticate(
            self._backend, username, password, with_session=False, clock=self._clock
        )
        return principal

    def principal_for_bearer(self, token: str) -> Principal:
        return sessions.principal_for_bearer(self._backend, token, clock=self._clock)


#: What an ``agent:*`` principal may do over REST: reads, the feed commands (posting is a message,
#: not a record change, brief 21.3) and its own sign-out. Everything else is denied by default, so a
#: new route is closed to agents until someone adds it here; the propose-only rule
#: (``agent_must_propose``) is a second layer on the routes that change records.
AGENT_ACTIONS = frozenset(
    {
        # P2-RT2A S7a (ADR-0070 decision 7): the traveler and assignment lists and details, read
        # with the module view word at the lowest clearance; no command of either is an agent action
        "assign.view",
        "auth.me",
        "auth.sign_out",
        "correspondence.read",
        "document.read",
        "events.read",
        "events.stream",
        "feed.read",
        "file.read",
        "link.read",
        # P2-MOD2 S5 (owner principle 2026-12-11, D5): an agent reads where a record sits and the
        # Models reads like a person holding the same word; the route and the tools still ask the
        # module word `models.view` and the class filter. No Models command is an agent action.
        "locations.read",
        "models.view",
        "openapi.read",
        "proposal.read",
        # An agent may call these two so the service can answer ProposalDeciderError (403
        # `proposal_decider`, a documented code): only a person decides a proposal.
        "proposal.accept",
        "proposal.reject",
        "record.read",
        "reference.read",
        "route.view",
        # P2-AGENTREAD (owner decision Q9, 2026-12-11): an agent reads a certified schedule like any
        # other schedule read; the route still asks for the `schedule.view` word on the project.
        "schedule.certified.read",
        "setting.read",
        "standards.read",
        "tag.read",
        "type.read",
        "command.PostToFeed",
        "command.EditPost",
        "command.RetractPost",
        "command.ReactToPost",
        # P1-I7 WS-B: an agent reads a thread and posts to it; it never dispatches (D12)
        "thread.read",
        "command.PostThreadMessage",
        "command.EditThreadMessage",
        "command.RetractThreadMessage",
    }
)


#: Actions a project admin may reach (P2-UX2-PA1): each is open to any person at this coarse gate
#: and decided by the route (project admin of the named project, else today's refusal) before any
#: lookup. The value is the admin action it replaces: the text of a refusal is that action's, so a
#: refused caller reads what it read before. No agent list holds them: an agent never reaches one.
PROJECT_ADMIN_ACTIONS = {
    "projectadmin.grant": "admin.accounts.module_roles",
    "projectadmin.list": "admin.accounts.list",
    "projectadmin.find": "admin.accounts.list",
    "projectadmin.can": "admin.accounts.list",
}


def agent_may(action: str, allowed: frozenset[str] = AGENT_ACTIONS) -> bool:
    return action in allowed


class RoleAuthorizer:
    """``admin.*`` needs a human admin; ``control.*`` an admin or, for a listed action, any person.

    A person with any role may do the rest. An ``agent:*`` principal never runs an ``admin.*`` or
    a ``control.*`` action, whatever its roles, and may run only the actions in
    :data:`AGENT_ACTIONS` (fail closed). The propose-only rule (B15) for the commands that change
    records is applied by the API and MCP as well. The MCP server passes its own list of tool and
    resource actions as ``agent_actions`` (``tl_mcp.identity.MCP_ACTIONS`` on top of
    :data:`AGENT_ACTIONS`): there is no prefix rule, so a new tool is closed to agents until
    someone adds it to that list.

    ``controller_actions`` (ADR-0013) lists the exact ``control.*`` actions of module commands that
    need the ``controller`` word; the API builds it from its command table. An admin passes every
    ``control.*`` action. A listed action passes a person only if the person holds the
    ``controller`` word for that command's module on some project: derived from the account roles
    (``document_controller`` is superuser of documents, correspondence and schedule), or through
    an explicit module grant (``granted``, a lookup the API supplies over its ledger). A plain
    user, an account with no such word and any agent are refused here. The command's endpoint then
    asks the scoped question (``require_command_access``, ADR-0021) for the project. A
    ``control.*`` action that is not in the list, and the empty default, is an admin's: a typo or
    a name nobody added widens nothing.
    """

    def __init__(
        self,
        *,
        agent_actions: frozenset[str] = AGENT_ACTIONS,
        controller_actions: frozenset[str] = frozenset(),
        granted: Callable[[Principal, str], bool] | None = None,
    ) -> None:
        self._agent_actions = agent_actions
        self._controller_actions = controller_actions
        self._granted = granted  # (principal, module) -> an explicit grant gives `controller`

    def authorize(self, principal: Principal, action: str, resource: str) -> None:
        if not principal.roles:
            raise ForbiddenError("the account has no role")
        legacy = PROJECT_ADMIN_ACTIONS.get(action)
        if legacy is not None:
            if principal.kind != "person":
                raise ForbiddenError(f"{legacy} needs the admin role")
            return
        if action.startswith(ADMIN_ACTION_PREFIX) and (
            principal.kind == "agent" or not principal.is_admin
        ):
            raise ForbiddenError(f"{action} needs the admin role")
        if action.startswith(CONTROL_ACTION_PREFIX) and not self._may_control(principal, action):
            raise ForbiddenError(f"{action} needs the controller access word or the admin role")
        if principal.kind == "agent" and not agent_may(action, self._agent_actions):
            raise ForbiddenError(f"{action} is not open to agents")

    def _may_control(self, principal: Principal, action: str) -> bool:
        if principal.kind == "agent":
            return False
        if principal.is_admin:
            return True
        if action not in self._controller_actions:
            return False
        from tl_core.auth.module_roles import (  # avoid an import cycle
            Holder,
            command_index,
            derived_holds,
        )

        found = command_index().get(action.removeprefix(CONTROL_COMMAND_PREFIX))
        if found is None or not action.startswith(CONTROL_COMMAND_PREFIX):
            return False  # no module command of that name: an admin's
        module = found[0]
        holder = Holder(
            actor=principal.actor,
            kind=principal.kind,
            account_id=principal.account_id,
            account_roles=tuple(principal.roles),
        )
        if derived_holds(holder, module=module, word="controller"):
            return True
        return self._granted is not None and self._granted(principal, module)
