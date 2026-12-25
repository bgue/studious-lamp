"""The register reads and the kit's write door over HTTP (P2-KIT-S5).

The same dataclasses the embedded client returns (``tl_core.kit.reads``), decoded with a
``TypeAdapter``. A missing or hidden record is ``RecordNotFoundError``; an unknown list, filter,
choice or export format is ``ValueError`` with the read's fixed text.
"""

from __future__ import annotations

from collections.abc import Generator, Mapping
from contextlib import contextmanager
from typing import Any

from pydantic import TypeAdapter
from tl_core.auth.errors import ForbiddenError
from tl_core.kit import reads
from tl_core.services.commands import Command, CommandResult
from tl_core.services.errors import RecordNotFoundError

from tl_api.client.base import ApiClientBase, quote
from tl_api.errors import ApiError
from tl_api.routes import registers as register_routes

_PAGE: TypeAdapter[reads.KitPage] = TypeAdapter(reads.KitPage)
_DETAIL: TypeAdapter[reads.KitDetail] = TypeAdapter(reads.KitDetail)
_OPTIONS: TypeAdapter[list[reads.RecordOption]] = TypeAdapter(list[reads.RecordOption])
#: Not segments of a path: a server would read them as steps, so they name nothing.
_NO_SEGMENT = ("", ".", "..")


@contextmanager
def _as_value_error() -> Generator[None]:
    try:
        yield
    except ApiError as exc:
        if exc.error != "invalid_argument":
            raise
        raise ValueError(exc.message) from None


def _filters(filters: Mapping[str, str] | None) -> list[str]:
    given = filters or {}
    if any(":" in name for name in given):  # the server would split it elsewhere
        raise ValueError(reads.MSG_FILTER)
    return [f"{name}:{value}" for name, value in given.items()]


class RegistersApi(ApiClientBase):
    def _register_path(self, project: str, slug: str) -> str:
        if slug in _NO_SEGMENT:
            raise register_routes.no_register()
        return f"/projects/{quote(project)}/registers/{quote(slug)}"

    def list_register(
        self,
        project: str,
        slug: str,
        *,
        list_name: str = "all",
        filters: Mapping[str, str] | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> reads.KitPage:
        """One page of a register (``GET .../registers/{slug}``)."""
        params = {
            "list": list_name,
            "filter": _filters(filters),
            "limit": limit,
            "offset": offset,
        }
        with _as_value_error():
            data: Any = self._get_json(self._register_path(project, slug), params)
        return _PAGE.validate_python(data)

    def get_register_record(
        self, project: str, slug: str, key: str, *, sections: bool = True
    ) -> reads.KitDetail:
        """One record with its child rows; ``RecordNotFoundError`` when missing or hidden."""
        path = self._register_path(project, slug)
        if key in _NO_SEGMENT:
            raise RecordNotFoundError(reads.MSG_NOT_FOUND)
        params = None if sections else {"sections": "false"}
        data: Any = self._get_json(f"{path}/records/{quote(key)}", params)
        return _DETAIL.validate_python(data)

    def export_register(
        self,
        project: str,
        slug: str,
        *,
        fmt: str,
        list_name: str = "all",
        filters: Mapping[str, str] | None = None,
    ) -> str:
        """The visible rows that match as csv or jsonl text."""
        params = {"format": fmt, "list": list_name, "filter": _filters(filters)}
        with _as_value_error():
            path = f"{self._register_path(project, slug)}/export"
            return self._send("GET", path, params=params).text

    def register_options(
        self, project: str, command: str, field: str, *, query: str = ""
    ) -> list[reads.RecordOption]:
        """The records a command's input may name (``GET .../options/{command}/{field}``)."""
        slug = register_routes.command_slug(command)
        if field in _NO_SEGMENT:
            raise register_routes.no_input()
        path = self._register_path(project, slug)
        data: Any = self._get_json(f"{path}/options/{quote(command)}/{quote(field)}", {"q": query})
        return _OPTIONS.validate_python(data)

    def kit_command(self, name: str, cmd: Command) -> CommandResult:
        """Run a command of a kit module (``POST /commands/<name>``, the token's actor)."""
        spec = next((c for c in register_routes.kit_commands() if c.name == name), None)
        if spec is None or type(cmd) is not spec.model:
            raise ForbiddenError(f"{name} is not a kit command")
        return self._command(name, cmd)
