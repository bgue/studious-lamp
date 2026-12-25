"""In-memory registers for `FakeClient` (P2-KIT-S5).

It serves one register, ``scaffolds``, from the scaffolds `FakeScaffoldSupport` holds (those
`seed_scaffolds` seeds), so the screen tests keep their data. Columns, lists and filters are read
from the module's own ``KIT``, and the export is the real ``reads.export_register``. The picker
answers what a test loaded (`load_register_options`); `kit_command` records the command.
"""

from __future__ import annotations

import operator
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from tl_api.routes import registers as register_routes
from tl_core.auth.errors import ForbiddenError
from tl_core.kit import reads
from tl_core.services.commands import Command, CommandResult
from tl_core.services.errors import RecordNotFoundError
from tl_mod_scaffold._kit import KIT
from tl_schema.kit.ir import RecordIR, Term

from tl_testkit.tui.fakes_scaffold import FakeScaffoldSupport

_RECORD: RecordIR = KIT.record("Scaffold")
#: Columns the old view names differently.
_FIELDS = {"subject": "subject", "location": "location"}
_OPS = {
    "eq": operator.eq,
    "ne": operator.ne,
    "lt": operator.lt,
    "lte": operator.le,
    "gt": operator.gt,
    "gte": operator.ge,
}


def _column(term: Term, source: str = "") -> str:
    wanted = (source or term.source, term.column)
    return next(c.name for c in _RECORD.columns if (c.source, c.column) == wanted)


def _holds(row: Mapping[str, Any], term: Term, given: str | None = None) -> bool:
    value = row[_column(term)]
    if term.op in ("null", "not_null"):
        return (value is None) == (term.op == "null")
    if value is None:
        return False
    if term.today:
        return _OPS[term.op](value, date.today().isoformat())
    if term.op == "in":
        return value in term.values
    return _OPS[term.op](value, term.values[0] if given is None else given)


class FakeRegisterSupport(FakeScaffoldSupport):
    """Mixin for `FakeClient`: call `_init_registers()` from its `__init__`."""

    def _init_registers(self) -> None:
        self.kit_commands: list[Command] = []
        self._options: dict[tuple[str, str], list[reads.RecordOption]] = {}

    def load_register_options(
        self, command: str, field: str, options: Sequence[reads.RecordOption]
    ) -> None:
        self._options[command, field] = list(options)

    def _register_rows(self, project: str, slug: str) -> list[dict[str, Any]]:
        if slug != _RECORD.slug:
            raise register_routes.no_register()
        rows: list[dict[str, Any]] = []
        for item in sorted(self._scaffold_of(project), key=lambda d: (d.row.key, d.row.id)):
            extra = {
                "for_key": item.for_key,
                "inspection_count": item.inspection_count,
                "modify_reason": item.modify_reason,
                "dismantle_reason": item.dismantle_reason,
            }
            row: dict[str, Any] = {"id": item.row.id, "version": item.version}
            for c in _RECORD.columns:
                name = _FIELDS.get(c.name, c.name)
                row[c.name] = extra[name] if name in extra else getattr(item.row, name)
            rows.append(row)
        return rows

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
        rows = self._register_rows(project, slug)
        listing = next((li for li in _RECORD.lists if li.name == list_name), None)
        if listing is None:
            raise ValueError(reads.MSG_LIST)
        rows = [r for r in rows if all(_holds(r, t) for t in listing.where)]
        for name, direction in reversed(listing.order):
            rows.sort(key=lambda r: (r[name] is None, r[name]), reverse=direction == "desc")
        # the installed declaration's, as the read's: a test may give the register more
        known = {f.name: f for f in register_routes.register_of(slug).record.filters}
        for name, value in (filters or {}).items():
            wanted = known.get(name)
            if wanted is None:
                raise ValueError(reads.MSG_FILTER)
            if wanted.kind == "ref":
                if "\x00" in value or value.encode("utf-8", "ignore").decode() != value:
                    raise ValueError(reads.MSG_CHOICE)  # as the read: no column holds it
                column = _column(wanted.terms[0], "ref_key")
                rows = [r for r in rows if r[column] == value]
            elif wanted.kind == "flag":
                if value not in ("true", "false"):
                    raise ValueError(reads.MSG_FLAG)
                if value == "true":
                    rows = [r for r in rows if all(_holds(r, t) for t in wanted.terms)]
            else:
                if value not in wanted.choices:
                    raise ValueError(reads.MSG_CHOICE)
                rows = [r for r in rows if _holds(r, wanted.terms[0], value)]
        start = max(offset, 0)
        cap = max(1, min(limit, reads.MAX_LIMIT))
        return reads.KitPage(
            rows=rows[start : start + cap], total=len(rows), as_of=date.today().isoformat()
        )

    def get_register_record(
        self, project: str, slug: str, key: str, *, sections: bool = True
    ) -> reads.KitDetail:
        row = next((r for r in self._register_rows(project, slug) if r["key"] == key), None)
        if row is None:
            raise RecordNotFoundError(reads.MSG_NOT_FOUND)
        item = next(d for d in self._scaffold_of(project) if d.row.key == key)
        names = [c.name for c in _RECORD.children[0].columns]
        children = [
            {"id": i.key, "version": 1, **{n: getattr(i, n) for n in names}}
            for i in item.inspections
        ]
        return reads.KitDetail(row=row, children={"inspections": children})

    def export_register(
        self,
        project: str,
        slug: str,
        *,
        fmt: str,
        list_name: str = "all",
        filters: Mapping[str, str] | None = None,
    ) -> str:
        page = self.list_register(
            project, slug, list_name=list_name, filters=filters, limit=reads.MAX_LIMIT
        )
        return reads.export_register(_RECORD, page, fmt)

    def register_options(
        self, project: str, command: str, field: str, *, query: str = ""
    ) -> list[reads.RecordOption]:
        wanted = query.lower()
        return [
            o
            for o in self._options.get((command, field), [])
            if o.key.lower().startswith(wanted) or wanted in o.title.lower()
        ]

    def kit_command(self, name: str, cmd: Command) -> CommandResult:
        spec = next((c for c in register_routes.kit_commands() if c.name == name), None)
        if spec is None or type(cmd) is not spec.model:
            raise ForbiddenError(f"{name} is not a kit command")
        self.kit_commands.append(cmd)
        return CommandResult(stream_id="SCF-1", key=None, version=1, events=[])
