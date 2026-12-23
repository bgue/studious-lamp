"""The two agent reads of the declared registers: every kit module's, with no file per module.

A register an agent may read says so (``agent_read``). One that does not answers exactly as a
register that does not exist. The order is: the register, then its view word for the actor, then
the read, as the viewer ``guarded`` sets (the lowest clearance for an agent), so a hidden record
answers as a missing one. No reply carries a record id, and no tool proposes or changes anything.
"""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from pydantic import Field
from sqlalchemy import Connection
from tl_core import confidentiality
from tl_core.auth.module_roles import holder_for_actor, normalise_word, require_word
from tl_core.kit import reads, registry
from tl_core.kit.common import due_day
from tl_core.services.errors import RecordNotFoundError
from tl_schema.kit.ir import ColumnIR

from tl_mcp.context import McpContext
from tl_mcp.errors import MAX_PART, guarded, resource_name
from tl_mcp.schedule_read_tools import READ_ONLY

#: One text for a register that does not exist and one that agents may not read.
MSG_REGISTER = "unknown register"
DEFAULT_LIMIT = 50
#: The most filters of one call; a name or a value of one is at most ``MAX_PART`` long.
MAX_FILTERS = 20
MSG_FILTERS = f"at most {MAX_FILTERS} filters, each name and value at most {MAX_PART} characters"

Project = Annotated[
    str,
    Field(min_length=1, max_length=MAX_PART, description="The project id, for example `P123`."),
]
Register = Annotated[
    str, Field(min_length=1, max_length=MAX_PART, description="The register's name.")
]
Key = Annotated[str, Field(min_length=1, max_length=MAX_PART, description="The record's key.")]
#: The schema says the bounds; ``_check_filters`` holds them, with a text that repeats nothing (a
#: limit the SDK checks itself answers with what the caller sent).
FilterValue = Annotated[str, Field(json_schema_extra={"maxLength": MAX_PART})]


def _open_register(conn: Connection, actor: str, register: str, scope: str) -> registry.Register:
    """The register ``actor`` may read at ``scope``: it exists and allows agents, then the word."""
    found = registry.find_register(register)
    if found is None or not found.record.agent_read:
        raise RecordNotFoundError(MSG_REGISTER)
    word = normalise_word(found.record.view_word)
    require_word(
        conn,
        holder_for_actor(conn, actor),
        scope=scope,
        module=found.kit.name,
        word="user" if word == "company" else word,
        what=found.record.view_word,
    )
    return found


def _check_filters(filters: dict[str, str]) -> None:
    """A fixed text for filters over the bounds: nothing the caller sent is repeated."""
    parts = (part for pair in filters.items() for part in pair)
    if len(filters) > MAX_FILTERS or any(len(part) > MAX_PART for part in parts):
        raise ValueError(MSG_FILTERS)


def _only(row: dict[str, Any], columns: tuple[ColumnIR, ...]) -> dict[str, Any]:
    return {c.name: row[c.name] for c in columns}


def list_register_impl(
    ctx: McpContext,
    *,
    project: str,
    register: str,
    list_name: str,
    filters: dict[str, str] | None,
    limit: int,
) -> dict[str, Any]:
    _check_filters(filters or {})
    scope = f"project:{project}"
    with ctx.factory(True) as uow:
        found = _open_register(uow.conn(), ctx.actor, register, scope)
        page = reads.list_register(
            uow.conn(),
            found.record,
            scope,
            today=due_day(uow.conn(), scope),
            list_name=list_name,
            filters=filters,
            limit=limit,
            viewer=confidentiality.current_viewer(),
        )
    columns = found.record.columns
    return {"total": page.total, "rows": [_only(row, columns) for row in page.rows]}


def get_register_record_impl(
    ctx: McpContext, *, project: str, register: str, key: str
) -> dict[str, Any]:
    scope = f"project:{project}"
    with ctx.factory(True) as uow:
        found = _open_register(uow.conn(), ctx.actor, register, scope)
        detail = reads.read_register(
            uow.conn(),
            found.kit,
            found.record,
            scope,
            key,
            viewer=confidentiality.current_viewer(),
        )
    if detail is None:
        raise RecordNotFoundError(reads.MSG_NOT_FOUND)
    record = found.record
    return {
        "row": {**_only(detail.row, record.columns), "version": detail.row["version"]},
        "children": {
            child.name: [_only(item, child.columns) for item in detail.children[child.name]]
            for child in record.children
        },
    }


def register_kit_tools(server: MCPServer, ctx: McpContext) -> None:
    @server.tool(annotations=READ_ONLY)
    def list_register(
        project: Project,
        register: Register,
        list: Annotated[  # noqa: A002 - the name agents see
            str, Field(max_length=MAX_PART, description="A named list; `all` is the register.")
        ] = "all",
        filters: Annotated[
            dict[str, FilterValue] | None,
            Field(
                description="Filter name to value; a flag filter takes `true`, a reference "
                "filter the key of a record.",
                json_schema_extra={"maxProperties": MAX_FILTERS},
            ),
        ] = None,
        limit: Annotated[int, Field(ge=1, le=reads.MAX_LIMIT)] = DEFAULT_LIMIT,
    ) -> dict[str, Any]:
        """The rows of a project's register, with the total of the matches.

        Confidentiality is enforced (ADR-0016): a record the caller may not read is not there.
        """
        with guarded(ctx, "list_register", resource_name("register", project, register)):
            return list_register_impl(
                ctx,
                project=project,
                register=register,
                list_name=list,
                filters=filters,
                limit=limit,
            )

    @server.tool(annotations=READ_ONLY)
    def get_register_record(project: Project, register: Register, key: Key) -> dict[str, Any]:
        """One record of a project's register by its key, with the rows shown under it.

        Confidentiality is enforced (ADR-0016): a hidden record answers as a missing one.
        """
        with guarded(ctx, "get_register_record", resource_name("register", project, register, key)):
            return get_register_record_impl(ctx, project=project, register=register, key=key)
