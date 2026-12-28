"""The admin module over HTTP: accounts, roles, passwords and agent tokens (ADR-0009, ADR-0008).

Every route needs the `admin` role: the guard actions are all `admin.*`, so the `Authorizer`
answers 403 `forbidden` to a `user` and to every agent. Thin: one `tl_core.auth` call per route
inside `ctx.backend()`; the token's actor is `by`. Errors are the account rows of
`tl_api.errors` (404 `account_not_found`, 409 `username_taken`, `last_admin`, `account_state`,
422 `invalid_account`, `weak_password`). A password or a token appears only in the request that
sets it and, for a new agent token, once in the answer; no route logs or echoes either.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection
from tl_core.auth import accounts, queries
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_grants import (
    GrantModuleRole,
    ModuleRoleResult,
    RevokeModuleRole,
    grant_module_role,
    is_platform_admin_actor,
    may_grant_on,
    revoke_module_role,
)
from tl_core.auth.module_role_views import (
    PROJECT_PATTERN,
    EffectiveRoleView,
    ModuleRoleGrantView,
    effective_role_views,
    list_module_roles,
)
from tl_core.auth.password import prepare_password
from tl_core.auth.project_admin import PersonRef, find_person
from tl_core.auth.types import ROLES, AccountKind, AccountView, AgentTokenView, Role
from tl_core.confidentiality import current_viewer
from tl_core.util import utcnow

from tl_api.auth import guard
from tl_api.commands import shown_result
from tl_api.context import ApiContext, get_ctx

router = APIRouter(tags=["admin"])

Ctx = Annotated[ApiContext, Depends(get_ctx)]
Lister = Annotated[str, Depends(guard("admin.accounts.list"))]
Creator = Annotated[str, Depends(guard("admin.accounts.create"))]
RoleSetter = Annotated[str, Depends(guard("admin.accounts.roles"))]
StateSetter = Annotated[str, Depends(guard("admin.accounts.state"))]
Resetter = Annotated[str, Depends(guard("admin.accounts.password"))]
TokenLister = Annotated[str, Depends(guard("admin.tokens.list"))]
TokenIssuer = Annotated[str, Depends(guard("admin.tokens.issue"))]
TokenRevoker = Annotated[str, Depends(guard("admin.tokens.revoke"))]
# Project admins (P2-UX2-PA1): the coarse gate lets any person through; the route decides, before
# any lookup, and refuses with the text the admin action refused with.
ModuleRoleSetter = Annotated[str, Depends(guard("projectadmin.grant"))]
ModuleRoleLister = Annotated[str, Depends(guard("projectadmin.list"))]
PersonFinder = Annotated[str, Depends(guard("projectadmin.find"))]
GrantCapability = Annotated[str, Depends(guard("projectadmin.can"))]
MODULE_ROLE_SOURCE = "api"
MAX_SECRET = 1024
MAX_REASON = 500
DEFAULT_TOKEN_DAYS = 90

Reason = Annotated[str | None, Field(max_length=MAX_REASON)]


class CreateAccountBody(BaseModel):
    """Body of ``POST /admin/accounts``."""

    model_config = ConfigDict(extra="forbid")

    username: Annotated[str, Field(min_length=1, max_length=256)]
    display_name: Annotated[str, Field(min_length=1, max_length=256)]
    kind: AccountKind = "person"
    roles: list[Role] = Field(default_factory=lambda: ["user"], min_length=1, max_length=len(ROLES))
    password: Annotated[str, Field(min_length=1, max_length=MAX_SECRET)] | None = Field(
        default=None, description="Never for an `agent` account; it gets a token instead."
    )


class RolesBody(BaseModel):
    """Body of ``PUT /admin/accounts/{account_id}/roles``."""

    model_config = ConfigDict(extra="forbid")

    roles: list[Role] = Field(min_length=1, max_length=len(ROLES))
    reason: Reason = None
    expected_roles: list[Role] | None = Field(
        default=None,
        max_length=len(ROLES),
        description="The roles the caller read before computing `roles`; if the account's roles "
        "differ now, nothing is written (409 `account_state`).",
    )


class ReasonBody(BaseModel):
    """Body of the disable, enable and token revoke calls."""

    model_config = ConfigDict(extra="forbid")

    reason: Reason = None


class ResetPasswordBody(BaseModel):
    """Body of ``POST /admin/accounts/{account_id}/password`` (an admin reset)."""

    model_config = ConfigDict(extra="forbid")

    new_password: Annotated[str, Field(min_length=1, max_length=MAX_SECRET)]


class ModuleRoleBody(BaseModel):
    """Body of the module role grant and revoke calls."""

    model_config = ConfigDict(extra="forbid")

    project: Annotated[
        str, Field(pattern=PROJECT_PATTERN, description="`company` or `project:<id>`.")
    ]
    module: Annotated[
        str, Field(min_length=1, max_length=64, description="A loaded module, or `*` for all.")
    ]
    role: Annotated[str, Field(min_length=1, max_length=64)]
    reason: Annotated[str, Field(min_length=1, max_length=MAX_REASON)]


class IssueTokenBody(BaseModel):
    """Body of ``POST /admin/tokens``."""

    model_config = ConfigDict(extra="forbid")

    account_id: Annotated[str, Field(min_length=1, max_length=64)]
    label: Annotated[str, Field(min_length=1, max_length=256)]
    expires_in_days: Annotated[int, Field(ge=1, le=3650)] | None = Field(
        default=DEFAULT_TOKEN_DAYS, description="Days until the token expires; null: never."
    )


class IssuedToken(BaseModel):
    """A new agent token. `token` is shown here once and cannot be read back."""

    token: str
    view: AgentTokenView

    def __repr__(self) -> str:
        return f"IssuedToken(view={self.view!r}, token=<hidden>)"

    __str__ = __repr__


@router.get("/admin/accounts", operation_id="admin_list_accounts", response_model=list[AccountView])
def list_accounts(ctx: Ctx, actor: Lister) -> list[AccountView]:
    """Every account with its roles, status and any lock in force. No secrets."""
    with ctx.backend(True) as uow:
        return queries.list_accounts(uow.conn())


@router.get(
    "/admin/accounts/{account_id}", operation_id="admin_get_account", response_model=AccountView
)
def get_account(account_id: str, ctx: Ctx, actor: Lister) -> AccountView:
    """One account by id (404 `account_not_found`)."""
    with ctx.backend(True) as uow:
        return queries.get_account(uow.conn(), account_id)


@router.post(
    "/admin/accounts",
    operation_id="admin_create_account",
    response_model=AccountView,
    status_code=201,
)
def create_account(body: CreateAccountBody, ctx: Ctx, actor: Creator) -> AccountView:
    """Create an account. A password must meet the policy (422 `weak_password`); agents get none."""
    # The policy and the slow hash run before the write transaction opens: no hash may run
    # while a write transaction is open.
    prepared = (
        None if body.password is None else prepare_password(body.password, username=body.username)
    )
    with ctx.backend() as uow:
        return accounts.create_account(
            uow,
            username=body.username,
            display_name=body.display_name,
            kind=body.kind,
            roles=list(body.roles),
            password=prepared,
            by=actor,
        )


@router.put(
    "/admin/accounts/{account_id}/roles",
    operation_id="admin_set_roles",
    response_model=AccountView,
)
def set_roles(account_id: str, body: RolesBody, ctx: Ctx, actor: RoleSetter) -> AccountView:
    """Replace the roles. The last active admin cannot be demoted (409 `last_admin`)."""
    with ctx.backend() as uow:
        return accounts.set_roles(
            uow,
            account_id=account_id,
            roles=list(body.roles),
            by=actor,
            reason=body.reason,
            expected_roles=body.expected_roles,
        )


@router.post(
    "/admin/accounts/{account_id}/disable",
    operation_id="admin_disable_account",
    response_model=AccountView,
)
def disable_account(account_id: str, body: ReasonBody, ctx: Ctx, actor: StateSetter) -> AccountView:
    """Disable an account: its sessions and agent tokens stop working. Not the last admin."""
    with ctx.backend() as uow:
        return accounts.disable(uow, account_id=account_id, by=actor, reason=body.reason)


@router.post(
    "/admin/accounts/{account_id}/enable",
    operation_id="admin_enable_account",
    response_model=AccountView,
)
def enable_account(account_id: str, body: ReasonBody, ctx: Ctx, actor: StateSetter) -> AccountView:
    """Enable a disabled account again."""
    with ctx.backend() as uow:
        return accounts.enable(uow, account_id=account_id, by=actor, reason=body.reason)


@router.post(
    "/admin/accounts/{account_id}/password",
    operation_id="admin_reset_password",
    response_model=AccountView,
)
def reset_password(
    account_id: str, body: ResetPasswordBody, ctx: Ctx, actor: Resetter
) -> AccountView:
    """Set a new password without the old one. Ends the account's sessions and clears its lock."""
    with ctx.backend(True) as uow:
        account = queries.get_account(uow.conn(), account_id)
    # No transaction is open here: the policy and the slow hash run outside the writer lock.
    prepared = prepare_password(body.new_password, username=account.username)
    with ctx.backend() as uow:
        accounts.change_password(uow, account_id=account_id, new_password=prepared, by=actor)
        return queries.get_account(uow.conn(), account_id)


@router.get("/admin/tokens", operation_id="admin_list_tokens", response_model=list[AgentTokenView])
def list_tokens(
    ctx: Ctx,
    actor: TokenLister,
    account_id: Annotated[str | None, Query(description="Only this agent account.")] = None,
    include_revoked: Annotated[bool, Query()] = True,
) -> list[AgentTokenView]:
    """Agent token metadata. The tokens themselves cannot be read back."""
    with ctx.backend(True) as uow:
        return queries.list_agent_tokens(
            uow.conn(), account_id=account_id, include_revoked=include_revoked
        )


@router.post(
    "/admin/tokens", operation_id="admin_issue_token", response_model=IssuedToken, status_code=201
)
def issue_token(body: IssueTokenBody, ctx: Ctx, actor: TokenIssuer) -> IssuedToken:
    """Issue an agent token (default 90 days; `expires_in_days: null` for none). Shown once."""
    expires = (
        None if body.expires_in_days is None else utcnow() + timedelta(days=body.expires_in_days)
    )
    with ctx.backend() as uow:
        view, token = accounts.issue_agent_token(
            uow,
            account_id=body.account_id,
            label=body.label,
            expires_at=expires,
            by=actor,
        )
    # The commit has happened: the token leaves the server only in this answer.
    return IssuedToken(token=token, view=view)


@router.post(
    "/admin/tokens/{token_id}/revoke",
    operation_id="admin_revoke_token",
    response_model=AgentTokenView,
)
def revoke_token(token_id: str, body: ReasonBody, ctx: Ctx, actor: TokenRevoker) -> AgentTokenView:
    """Revoke an agent token at once (404 `agent_token_not_found`, 409 `account_state`)."""
    with ctx.backend() as uow:
        return accounts.revoke_agent_token(uow, token_id=token_id, by=actor, reason=body.reason)


def _require_grantor_of(conn: Connection, actor: str, project: str | None, legacy: str) -> None:
    """Before any lookup: a platform admin, or a project's admin for that project (a list with no
    project, or `company`, is the platform admin's). Else the text the admin action gave."""
    allowed = (
        is_platform_admin_actor(conn, actor)
        if project is None
        else may_grant_on(conn, actor, project)
    )
    if not allowed:
        raise ForbiddenError(f"{legacy} needs the admin role")


async def _body_grantor(request: Request, ctx: Ctx, actor: ModuleRoleSetter) -> None:
    """Refuse a non-grantor before the body is validated (403 before 422). The project comes from
    the raw body; a body that names none (or not a string) is judged as the platform admin's."""
    try:
        raw = await request.json()
    except ValueError:
        raw = None
    named = raw.get("project") if isinstance(raw, dict) else None
    project = named if isinstance(named, str) else None
    with ctx.backend(True) as uow:
        _require_grantor_of(uow.conn(), actor, project, "admin.accounts.module_roles")


def _query_project(request: Request) -> str | None:
    named = request.query_params.get("project")
    return named if named else None


def _query_grantor(request: Request, ctx: Ctx, actor: ModuleRoleLister) -> None:
    """Refuse a non-grantor before the query is validated (403 before 422)."""
    with ctx.backend(True) as uow:
        _require_grantor_of(uow.conn(), actor, _query_project(request), "admin.accounts.list")


def _query_capability(request: Request, ctx: Ctx, actor: GrantCapability) -> None:
    """`/can` answers any person for a project they name (false when they cannot grant); with no
    project named it is the platform admin's, so everyone else is refused before validation."""
    if _query_project(request) is None:
        with ctx.backend(True) as uow:
            _require_grantor_of(uow.conn(), actor, None, "admin.accounts.list")


BodyGrantor = Annotated[None, Depends(_body_grantor)]
QueryGrantor = Annotated[None, Depends(_query_grantor)]
QueryCapability = Annotated[None, Depends(_query_capability)]


@router.post(
    "/admin/accounts/{account_id}/module-roles",
    operation_id="admin_grant_module_role",
    response_model=ModuleRoleResult,
    status_code=201,
)
def grant_role(
    account_id: str, body: ModuleRoleBody, ctx: Ctx, actor: ModuleRoleSetter, _: BodyGrantor
) -> ModuleRoleResult:
    """Grant a module role. Granting one already held writes nothing: `changed: false`.

    Refusals: 404 `account_not_found`, 422 `unknown_role`, `unknown_module`, `no_company_roles`
    (a `company` grant for a module without company roles), `invalid_account` (an agent may hold
    only the roles the table allows agents).
    """
    command = GrantModuleRole(
        actor=actor, source=MODULE_ROLE_SOURCE, account_id=account_id, **body.model_dump()
    )
    with ctx.backend() as uow:
        done = grant_module_role(uow, command)
        return shown_result(uow.conn(), done, current_viewer(), own=done.stream_id)


@router.post(
    "/admin/accounts/{account_id}/module-roles/revoke",
    operation_id="admin_revoke_module_role",
    response_model=ModuleRoleResult,
)
def revoke_role(
    account_id: str, body: ModuleRoleBody, ctx: Ctx, actor: ModuleRoleSetter, _: BodyGrantor
) -> ModuleRoleResult:
    """Revoke a module role (404 `no_such_grant` when the account does not hold it)."""
    command = RevokeModuleRole(
        actor=actor, source=MODULE_ROLE_SOURCE, account_id=account_id, **body.model_dump()
    )
    with ctx.backend() as uow:
        done = revoke_module_role(uow, command)
        return shown_result(uow.conn(), done, current_viewer(), own=done.stream_id)


@router.get(
    "/admin/module-roles",
    operation_id="admin_list_module_roles",
    response_model=list[ModuleRoleGrantView],
)
def list_roles(
    ctx: Ctx,
    actor: ModuleRoleLister,
    _: QueryGrantor,
    project: Annotated[
        str | None, Query(pattern=PROJECT_PATTERN, description="`company` or `project:<id>`.")
    ] = None,
    module: Annotated[str | None, Query(max_length=64)] = None,
    account_id: Annotated[str | None, Query(max_length=64)] = None,
) -> list[ModuleRoleGrantView]:
    """The explicit module role grants, narrowed by any of project, module and account."""
    with ctx.backend(True) as uow:
        _require_grantor_of(uow.conn(), actor, project, "admin.accounts.list")
        return list_module_roles(uow.conn(), project=project, module=module, account_id=account_id)


class GrantCapabilityView(BaseModel):
    """Whether the caller may grant and revoke module roles on a project."""

    project: str
    may_grant: bool


@router.get(
    "/admin/module-roles/can",
    operation_id="admin_may_grant_module_roles",
    response_model=GrantCapabilityView,
)
def may_grant(
    ctx: Ctx,
    actor: GrantCapability,
    _: QueryCapability,
    project: Annotated[str, Query(pattern=PROJECT_PATTERN, description="`project:<id>`.")],
) -> GrantCapabilityView:
    """Whether the caller may grant on the project (a server answer, like `/settings/writable`)."""
    with ctx.backend(True) as uow:
        return GrantCapabilityView(
            project=project, may_grant=may_grant_on(uow.conn(), actor, project)
        )


@router.get(
    "/admin/people/find",
    operation_id="admin_find_person",
    response_model=PersonRef,
)
def find_a_person(
    ctx: Ctx,
    actor: PersonFinder,
    _: QueryGrantor,
    project: Annotated[str, Query(pattern=PROJECT_PATTERN, description="`project:<id>`.")],
    username: Annotated[
        str, Query(min_length=1, max_length=256, description="The exact username or email.")
    ],
) -> PersonRef:
    """One person by exact username or email address, for a grantor of the project. One fixed
    404 `account_not_found` for any name that finds no active person. No list, no search."""
    with ctx.backend(True) as uow:
        _require_grantor_of(uow.conn(), actor, project, "admin.accounts.list")
        return find_person(uow.conn(), username)


@router.get(
    "/admin/accounts/{account_id}/effective-roles",
    operation_id="admin_effective_roles",
    response_model=list[EffectiveRoleView],
)
def effective_roles_of(
    account_id: str,
    ctx: Ctx,
    actor: Lister,
    project: Annotated[
        str, Query(pattern=PROJECT_PATTERN, description="`company` or `project:<id>`.")
    ],
) -> list[EffectiveRoleView]:
    """What the account holds, per loaded module, on the project and where it comes from."""
    with ctx.backend(True) as uow:
        return effective_role_views(uow.conn(), account_id, project)
