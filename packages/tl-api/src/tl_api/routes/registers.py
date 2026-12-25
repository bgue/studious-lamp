"""The register routes (P2-KIT-S5): five fixed reads that serve every register of a kit module.

Thin: the registry looks the register up and ``tl_core.kit.reads`` reads it. Every route runs, in
this order: ``guard`` (authentication and the agent rules), the slug, the access word the register
or the command names, the agent opt-in (``agent_read``), then the read, through the request's
viewer. A hidden record answers as one that does not exist. No route writes.

The functions above the routes are that order, once: the embedded client calls the same ones, so
the two clients cannot answer differently. Nothing here names a module.
"""

from __future__ import annotations

import re
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy import Connection
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import (
    Holder,
    holder_for_principal,
    holds_word,
    normalise_word,
    require_word,
)
from tl_core.auth.types import Principal
from tl_core.confidentiality import Viewer, current_viewer
from tl_core.kit import reads
from tl_core.kit.common import due_day
from tl_core.kit.offers import readable_types
from tl_core.kit.registry import Register, find_command, find_register, registers
from tl_core.modules import ModuleCommand, load_modules, resolve_hook
from tl_core.services.errors import RecordNotFoundError
from tl_schema.kit.ir import CommandIR

from tl_api.auth import current_principal, guard
from tl_api.context import ApiContext, get_ctx
from tl_api.errors import ApiError

router = APIRouter(tags=["registers"])

Ctx = Annotated[ApiContext, Depends(get_ctx)]

#: One text each; neither repeats what the caller sent.
MSG_NO_REGISTER = "no such register"
MSG_NO_INPUT = "no such input"
MSG_AGENT = "this register is not open to agents"
MSG_TWICE = "a filter is given twice"
#: A title is at most 200 characters, so a longer picker query names nothing.
MAX_QUERY = 200
_MAX_OFFSET = 2**31
#: The export's media type and file extension, by ``format``.
EXPORT_TYPES = {"csv": ("text/csv", "csv"), "jsonl": ("application/x-ndjson", "jsonl")}


class RegisterColumn(BaseModel):
    name: str
    label: str
    kind: str


class RegisterList(BaseModel):
    name: str
    label: str
    columns: list[str]


class RegisterFilter(BaseModel):
    name: str
    label: str
    kind: Literal["choice", "flag", "ref"]
    choices: list[str]


class RegisterSummary(BaseModel):
    slug: str
    label: str
    lists: list[RegisterList]
    filters: list[RegisterFilter]
    columns: list[RegisterColumn]


# --- the reads and their gates, shared with the embedded client -----------------------------------


def no_register() -> ApiError:
    return ApiError(404, "register_not_found", MSG_NO_REGISTER)


def no_input() -> ApiError:
    return ApiError(404, "not_found", MSG_NO_INPUT)


def register_of(slug: str) -> Register:
    found = find_register(slug)
    if found is None:
        raise no_register()
    return found


def _agent_refused(holder: Holder, register: Register) -> bool:
    return holder.kind == "agent" and not register.record.agent_read


def _require_agent(holder: Holder, register: Register) -> None:
    """An agent reads only a register that says so, whatever words it holds."""
    if _agent_refused(holder, register):
        raise ForbiddenError(MSG_AGENT)


def _require_reader(conn: Connection, holder: Holder, register: Register, scope: str) -> None:
    word = register.record.view_word
    require_word(
        conn,
        holder,
        scope=scope,
        module=register.kit.name,
        word=normalise_word(word),
        what=word,
    )
    _require_agent(holder, register)


def _require_export_word(conn: Connection, holder: Holder, register: Register, scope: str) -> None:
    word = register.record.export_word
    if word:
        require_word(
            conn,
            holder,
            scope=scope,
            module=register.kit.name,
            word=normalise_word(word),
            what=word,
        )


def _summary(register: Register) -> RegisterSummary:
    record = register.record
    columns = [RegisterColumn(name=c.name, label=c.label, kind=c.kind) for c in record.columns]
    lists = [
        RegisterList(name=li.name, label=li.label, columns=list(li.columns)) for li in record.lists
    ]
    if not any(li.name == "all" for li in lists):  # the read takes "all" whether declared or not
        every = [c.name for c in record.columns]
        lists.insert(0, RegisterList(name="all", label=record.plural, columns=every))
    return RegisterSummary(
        slug=record.slug,
        label=record.plural,
        lists=lists,
        filters=[
            RegisterFilter(name=f.name, label=f.label, kind=f.kind, choices=list(f.choices))
            for f in record.filters
        ],
        columns=columns,
    )


def summaries(conn: Connection, holder: Holder, scope: str) -> list[RegisterSummary]:
    """The registers whose view word ``holder`` holds at ``scope`` (an agent: the open ones)."""
    return [
        _summary(register)
        for register in registers()
        if holds_word(
            conn,
            holder,
            scope=scope,
            module=register.kit.name,
            word=normalise_word(register.record.view_word),
        )
        and not _agent_refused(holder, register)
    ]


def _page(
    conn: Connection,
    register: Register,
    scope: str,
    *,
    list_name: str,
    filters: Sequence[tuple[str, str]],
    limit: int,
    offset: int,
    viewer: Viewer,
) -> reads.KitPage:
    given = dict(filters)
    if len(given) != len(filters):
        raise ValueError(MSG_TWICE)
    day = due_day(conn, scope)
    page = reads.list_register(
        conn,
        register.record,
        scope,
        today=day,
        list_name=list_name,
        filters=given,
        limit=limit,
        offset=min(offset, _MAX_OFFSET),
        viewer=viewer,
    )
    return replace(page, as_of=day)


def list_rows(
    conn: Connection,
    holder: Holder,
    scope: str,
    slug: str,
    *,
    list_name: str,
    filters: Sequence[tuple[str, str]],
    limit: int,
    offset: int,
    viewer: Viewer,
) -> reads.KitPage:
    register = register_of(slug)
    _require_reader(conn, holder, register, scope)
    return _page(
        conn,
        register,
        scope,
        list_name=list_name,
        filters=filters,
        limit=limit,
        offset=offset,
        viewer=viewer,
    )


def export_text(
    conn: Connection,
    holder: Holder,
    scope: str,
    slug: str,
    *,
    fmt: str,
    list_name: str,
    filters: Sequence[tuple[str, str]],
    viewer: Viewer,
) -> str:
    """The first ``reads.MAX_LIMIT`` visible rows that match, as csv or jsonl. A register whose
    export is not ``all`` answers as an unknown one, to every caller, before any word is asked."""
    register = register_of(slug)
    if register.record.export != "all":
        raise no_register()
    _require_reader(conn, holder, register, scope)
    _require_export_word(conn, holder, register, scope)
    page = _page(
        conn,
        register,
        scope,
        list_name=list_name,
        filters=filters,
        limit=reads.MAX_LIMIT,
        offset=0,
        viewer=viewer,
    )
    return reads.export_register(register.record, page, fmt)


def record_detail(
    conn: Connection,
    holder: Holder,
    scope: str,
    slug: str,
    key: str,
    *,
    viewer: Viewer,
    sections: bool = True,
) -> reads.KitDetail:
    register = register_of(slug)
    _require_reader(conn, holder, register, scope)
    found = reads.read_register(
        conn, register.kit, register.record, scope, key, viewer=viewer, sections=sections
    )
    if found is None:
        raise RecordNotFoundError(reads.MSG_NOT_FOUND)
    return found


def command_slug(command: str) -> str:
    """The slug of the register ``command`` belongs to; 404 when there is none."""
    found = find_command(command)
    if found is None or found[0] is None:
        raise no_input()
    return found[0].record.slug


def _command_of(register: Register, name: str) -> CommandIR:
    for command in (*register.creates, *register.acts):
        if command.name == name:
            return command
    raise no_input()


def record_choices(
    conn: Connection,
    holder: Holder,
    scope: str,
    slug: str,
    command: str,
    field: str,
    *,
    query: str,
    viewer: Viewer,
) -> list[reads.RecordOption]:
    """The picker of a command's record input. It needs the command's word, not the view word,
    and offers only types whose module the caller may read."""
    register = register_of(slug)
    declared = _command_of(register, command)
    word = normalise_word(declared.word)
    if word == "company":  # as ``require_command_access`` reads it
        word = "admin" if scope == "company" else "user"
    require_word(conn, holder, scope=scope, module=register.kit.name, word=word, what=declared.name)
    _require_agent(holder, register)
    wanted = next((i for i in declared.inputs if i.name == field and i.kind == "record"), None)
    if wanted is None:
        raise no_input()
    if len(query) > MAX_QUERY:
        return []
    types = readable_types(conn, holder, wanted, scope)
    return reads.record_options(conn, wanted, scope, types=types, query=query, viewer=viewer)


def kit_commands() -> tuple[ModuleCommand, ...]:
    """The command rows of the installed kit modules: what ``kit_command`` may run."""
    found: list[ModuleCommand] = []
    for spec in load_modules():
        if spec.kit is not None:
            declared = {c.name for c in spec.kit.commands}
            rows = resolve_hook(spec, "commands")
            found += [r for r in rows if isinstance(r, ModuleCommand) and r.name in declared]
    return tuple(found)


# --- the routes -----------------------------------------------------------------------------------


def _holder(
    actor: Annotated[str, Depends(guard("document.read"))],
    principal: Annotated[Principal, Depends(current_principal)],
) -> Holder:
    return holder_for_principal(principal)


Caller = Annotated[Holder, Depends(_holder)]
ListName = Annotated[str, Query(alias="list", description="The list: `all` or a declared one.")]
Filters = Annotated[
    list[str] | None, Query(alias="filter", description="`name:value`, repeated; a flag is `true`.")
]


@contextmanager
def _refused_as_422() -> Generator[None]:
    """A read's ``ValueError`` has a fixed text: 422 ``invalid_argument``."""
    try:
        yield
    except ValueError as exc:
        raise ApiError(422, "invalid_argument", str(exc)) from None


def _pairs(filters: list[str] | None) -> list[tuple[str, str]]:
    return [(name, value) for name, _, value in (f.partition(":") for f in filters or ())]


@router.get("/projects/{project}/registers", operation_id="list_registers")
def list_registers(ctx: Ctx, holder: Caller, project: str) -> list[RegisterSummary]:
    """The registers whose view word the caller holds on the project."""
    with ctx.backend(True) as uow:
        return summaries(uow.conn(), holder, f"project:{project}")


@router.get("/projects/{project}/registers/{slug}", operation_id="list_register")
def list_register(
    ctx: Ctx,
    holder: Caller,
    project: str,
    slug: str,
    list_name: ListName = "all",
    filters: Filters = None,
    limit: Annotated[int, Query(description="At most this many rows (1 to 500).")] = 200,
    offset: Annotated[int, Query(description="Rows to skip.")] = 0,
) -> reads.KitPage:
    """One page of a register. ``total`` counts the visible matches; hidden records are left out."""
    with _refused_as_422(), ctx.backend(True) as uow:
        return list_rows(
            uow.conn(),
            holder,
            f"project:{project}",
            slug,
            list_name=list_name,
            filters=_pairs(filters),
            limit=limit,
            offset=offset,
            viewer=current_viewer(),
        )


@router.get(
    "/projects/{project}/registers/{slug}/export",
    operation_id="export_register",
    responses={200: {"content": {"text/csv": {}, "application/x-ndjson": {}}}},
)
def export_register(
    ctx: Ctx,
    holder: Caller,
    project: str,
    slug: str,
    format_: Annotated[str, Query(alias="format", description="csv (default) or jsonl.")] = "csv",
    list_name: ListName = "all",
    filters: Filters = None,
) -> Response:
    """The visible rows that match, as an attachment (at most 500)."""
    with _refused_as_422(), ctx.backend(True) as uow:
        body = export_text(
            uow.conn(),
            holder,
            f"project:{project}",
            slug,
            fmt=format_,
            list_name=list_name,
            filters=_pairs(filters),
            viewer=current_viewer(),
        )
    media_type, extension = EXPORT_TYPES[format_]
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", project)
    return Response(
        body,
        media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename={slug}-{safe}.{extension}"},
    )


# ``:path``: a key is one value, even with a slash in it
@router.get(
    "/projects/{project}/registers/{slug}/records/{key:path}", operation_id="get_register_record"
)
def get_register_record(
    ctx: Ctx, holder: Caller, project: str, slug: str, key: str, sections: bool = True
) -> reads.KitDetail:
    """One record with its child rows. `sections=false` leaves out the computed tables.
    404 `record_not_found` when it is missing or hidden."""
    with ctx.backend(True) as uow:
        return record_detail(
            uow.conn(),
            holder,
            f"project:{project}",
            slug,
            key,
            viewer=current_viewer(),
            sections=sections,
        )


@router.get(
    "/projects/{project}/registers/{slug}/options/{command}/{field}",
    operation_id="list_register_options",
)
def list_register_options(
    ctx: Ctx,
    holder: Caller,
    project: str,
    slug: str,
    command: str,
    field: str,
    q: Annotated[str, Query(description="Start of the key or part of the title.")] = "",
) -> list[reads.RecordOption]:
    """The records a command's input may name, for a picker."""
    with ctx.backend(True) as uow:
        return record_choices(
            uow.conn(),
            holder,
            f"project:{project}",
            slug,
            command,
            field,
            query=q,
            viewer=current_viewer(),
        )
