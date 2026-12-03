"""Sign-in, sign-out, who am I, and changing your own password (ADR-0009, brief 11.1).

Thin: one `tl_core.auth` call per route. `POST /auth/sign-in` is the only route that needs no
token (`tl_api.auth.OPEN_PATHS`); every failure is a mapped error (401 `invalid_credentials`, 423
`account_locked`, 403 `account_disabled`, 422 `weak_password`) and no route catches anything. No
body, header, log line or error text may hold a password or a token except the one token that
`sign_in` returns to its caller.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from tl_core.auth import sessions
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_role_views import PROJECT_PATTERN, EffectiveRoleView, effective_role_views
from tl_core.auth.module_roles import holder_for_principal
from tl_core.auth.author_names import MAX_IDS, author_names
from tl_core.auth.project_people import PersonView, project_people
from tl_core.auth.types import Principal

from tl_api.auth import bearer_token, current_principal, guard
from tl_api.context import ApiContext, get_ctx

router = APIRouter(tags=["auth"])

Ctx = Annotated[ApiContext, Depends(get_ctx)]
Me = Annotated[Principal, Depends(current_principal)]
MAX_SECRET = 1024


class SignInBody(BaseModel):
    """Body of ``POST /auth/sign-in``."""

    model_config = ConfigDict(extra="forbid")

    username: Annotated[str, Field(min_length=1, max_length=256)]
    password: Annotated[str, Field(min_length=1, max_length=MAX_SECRET)]


class SignInOut(BaseModel):
    """The session token (shown once), how long it lives, and who it belongs to."""

    token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Seconds until the session ends.")
    principal: Principal

    def __repr__(self) -> str:
        return f"SignInOut(principal={self.principal.actor!r}, token=<hidden>)"

    __str__ = __repr__


class PasswordBody(BaseModel):
    """Body of ``POST /auth/password``."""

    model_config = ConfigDict(extra="forbid")

    current_password: Annotated[str, Field(min_length=1, max_length=MAX_SECRET)]
    new_password: Annotated[str, Field(min_length=1, max_length=MAX_SECRET)]


@router.post("/auth/sign-in", operation_id="sign_in", response_model=SignInOut)
def sign_in(body: SignInBody, ctx: Ctx) -> SignInOut:
    """Sign in with a username and password; answers a session token for `Authorization: Bearer`.

    The same 401 `invalid_credentials` answers an unknown user and a wrong password. After repeated
    failures the name is locked: 423 `account_locked` with `locked_until`, even for the right
    password. A disabled account answers 403 `account_disabled` only to the right password.
    """
    principal, token = sessions.sign_in(ctx.backend, username=body.username, password=body.password)
    return SignInOut(
        token=token,
        expires_in=int(sessions.SESSION_TTL.total_seconds()),
        principal=principal,
    )


@router.post("/auth/sign-out", operation_id="sign_out", status_code=204)
def sign_out(
    request: Request,
    ctx: Ctx,
    actor: Annotated[str, Depends(guard("auth.sign_out"))],
) -> Response:
    """End the session of the token in `Authorization`. Other tokens (agent, dev) are unaffected."""
    token = bearer_token(request.scope["headers"])
    if token is not None:
        sessions.sign_out(ctx.backend, token=token)
    return Response(status_code=204)


@router.get("/auth/me", operation_id="whoami", response_model=Principal)
def whoami(
    me: Me,
    actor: Annotated[str, Depends(guard("auth.me"))],
) -> Principal:
    """Who the token belongs to: actor, account id, kind, roles and how it authenticated."""
    return me


@router.post("/auth/password", operation_id="change_own_password", status_code=204)
def change_own_password(
    body: PasswordBody,
    me: Me,
    ctx: Ctx,
    actor: Annotated[str, Depends(guard("auth.password"))],
) -> Response:
    """Change your own password. Every session of the account ends, this one included.

    A wrong current password is 401 `invalid_credentials` and counts towards the lockout. Agents
    and dev tokens have no password: 403 `forbidden`.
    """
    if me.kind == "agent" or me.via == "dev_token":
        raise ForbiddenError("this token has no password to change")
    sessions.change_own_password(
        ctx.backend,
        account_id=me.account_id,
        current_password=body.current_password,
        new_password=body.new_password,
    )
    return Response(status_code=204)


@router.get(
    "/auth/me/roles", operation_id="my_module_roles", response_model=list[EffectiveRoleView]
)
def my_roles(
    me: Me,
    ctx: Ctx,
    actor: Annotated[str, Depends(guard("auth.me"))],
    project: Annotated[
        str, Query(pattern=PROJECT_PATTERN, description="`company` or `project:<id>`.")
    ],
) -> list[EffectiveRoleView]:
    """Your own roles per loaded module on the project and where each comes from.

    The account is the token's, never a parameter: nobody reads another person's roles here.
    """
    with ctx.backend(True) as uow:
        return effective_role_views(
            uow.conn(), me.account_id, project, holder=holder_for_principal(me)
        )


PROJECT_ID = r"^[A-Za-z0-9_.-]{1,64}$"


@router.get(
    "/projects/{project}/people",
    operation_id="project_people",
    response_model=list[PersonView],
)
def people_of_project(
    project: Annotated[str, Path(pattern=PROJECT_ID, description="The project id, or `company`.")],
    me: Me,
    ctx: Ctx,
    actor: Annotated[str, Depends(guard("people.read"))],
) -> list[PersonView]:
    """The names of the people on a project: actor id and display name, nothing else.

    A caller who is not on the project (and is no admin) gets the answer a project that does not
    exist gets: the caller alone. Closed to agents (`people.read` is in no agent list).
    """
    with ctx.backend(True) as uow:
        return project_people(uow.conn(), actor=me.actor, project=project)


class AuthorNamesBody(BaseModel):
    """Body of ``POST /people/authors``: record ids and nothing else (never actor ids)."""

    model_config = ConfigDict(extra="forbid")

    record_ids: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=64)]], Field(max_length=MAX_IDS)
    ]


@router.post(
    "/people/authors",
    operation_id="author_names",
    response_model=list[PersonView],
)
def names_of_authors(
    body: AuthorNamesBody,
    me: Me,
    ctx: Ctx,
    actor: Annotated[str, Depends(guard("people.read"))],
) -> list[PersonView]:
    """The names of the authors of the records the caller may read: an unkeyed set of actor id
    and display name, nothing else.

    A record the caller may not read adds nothing, so a hidden id answers byte for byte as an id
    that names no record. Nothing under ``ui.people_source = admin``. Closed to agents
    (`people.read` is in no agent list). At most 200 ids; more is a 422 whatever the ids are.
    """
    with ctx.backend(True) as uow:
        return author_names(uow.conn(), actor=me.actor, record_ids=body.record_ids)
