"""The registers of the kit modules on the web: ``/web/p/{project}/registers/{slug}`` (P2-KIT-S10).

The web twin of ``tl_tui.widgets.register_log``. One page serves every register: columns, cells,
the summary and the panel come from ``kit_ui`` (through ``present``), the rows from the register
routes through ``WebReadClient``. A new kit module adds nothing here.

* A register is shown only to a person who holds its view word. An unknown slug, a missing word and
  a hidden record answer the one 404 page.
* The list and the filters are in the address: ``?list=`` and ``?f_<filter>=``. A value the
  declaration does not know is as absent.
* The panel shows every child row.
* "New" and the export links follow the person's own roles and the role table, never the records.
  A register whose export is not ``all`` has no export link and no export route.
* Actions and create forms are run by ``tl_web.actions`` and ``tl_web.create``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import quote, urlencode

from fastapi import Request, Response
from tl_api.auth import PRINCIPAL_KEY
from tl_api.errors import ApiError
from tl_api.routes import registers as register_routes
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import load_role_table, normalise_word
from tl_core.auth.types import Principal

from tl_web import present
from tl_web.app import PROJECT_ID, render
from tl_web.log import TECHNICAL, WebLog, panel_path
from tl_web.reads import WebReadClient
from tl_web.webroute import not_found_page, web_router

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from tl_core.kit.registry import Register
    from tl_schema.kit.ir import FilterIR

router = web_router()

Row = dict[str, Any]

#: The most rows one read or export holds (``tl_core.kit.reads.MAX_LIMIT``; a test pins it).
CAP = 500
FILTER_PREFIX = "f_"
EXPORTS = (("csv", "Export CSV"), ("jsonl", "Export JSONL"))


def _sent(value: Any) -> str:
    """A row's value as the read takes it back: a bool column takes ``true`` or ``false``."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


class RegisterWebLog(WebLog[Row]):
    """The log of the register named in the path."""

    TEMPLATE = "register_log.html"

    def __init__(self, request: Request, project: str, *, technical: bool = False) -> None:
        super().__init__(request, project, technical=technical)
        self.register: Register = register_routes.register_of(request.path_params["slug"])
        record = self.register.record
        vars(self).update(
            SLUG=f"registers/{record.slug}",
            LOG_NAME=f"{record.noun.capitalize()} register",
            LABEL_TYPES=("core.Record", record.record_type),
        )
        self.slug = record.slug
        self.list_name = self._asked_list()
        self.filters = self._asked_filters()
        self._summary = ""
        self._total = 0
        self._seen: dict[str, list[str]] = {}  # the values of a choice filter with no declared ones

    # --- what the address asks ----------------------------------------------------------------

    def _lists(self) -> list[tuple[str, str]]:
        record = self.register.record
        found = [(li.name, li.label) for li in record.lists]
        if not any(name == "all" for name, _ in found):
            found.insert(0, ("all", record.plural))
        return found

    def _asked_list(self) -> str:
        asked = self.request.query_params.get("list", "all")
        return asked if asked in {name for name, _ in self._lists()} else "all"

    def _asked_filters(self) -> dict[str, str]:
        found: dict[str, str] = {}
        for flt in self.register.record.filters:
            value = self.request.query_params.get(FILTER_PREFIX + flt.name, "")
            if flt.kind == "flag":
                if value == "true":
                    found[flt.name] = value
            elif flt.kind == "ref" and "\x00" in value:  # no key holds it, and the read refuses it
                continue
            elif value and (not flt.choices or value in flt.choices):
                found[flt.name] = value
        return found

    def _query(self, **more: str) -> str:
        """The list and the filters as a query string (with ``more``), for a link."""
        pairs = dict(more)
        if self.list_name != "all":
            pairs["list"] = self.list_name
        pairs.update({FILTER_PREFIX + n: v for n, v in self.filters.items()})
        if self.technical:
            pairs["mode"] = TECHNICAL
        return f"?{urlencode(pairs)}" if pairs else ""

    # --- the log's hooks ------------------------------------------------------------------------

    def columns(self) -> Sequence[str]:
        return present.kit_ui.columns(self.register, self.list_name)

    def drop_order(self) -> Sequence[str]:
        return present.kit_ui.drop_order(self.register, self.list_name)

    def _column(self, envelope: str) -> str:
        columns = self.register.record.columns
        return next((c.name for c in columns if (c.source, c.column) == ("envelope", envelope)), "")

    def load_rows(self) -> list[Row]:
        page = self.client.list_register(
            self.project,
            self.slug,
            list_name=self.list_name,
            filters=self.filters,
            limit=CAP,
        )
        self._total = page.total
        self._note_values(page.rows)
        self._summary = present.kit_ui.summary(
            self.register,
            page.rows,
            page.total,
            today=page.as_of or "",  # the read's day; with none, nothing counts as overdue
            filters=self.filters,
        )
        if page.total > len(page.rows):
            self._summary += f" (first {len(page.rows)} shown)"
        return page.rows

    def _note_values(self, rows: Sequence[Row]) -> None:
        """The values of the unfiltered rows, for a choice filter that declares none."""
        record = self.register.record
        open_ones: list[FilterIR] = [
            f for f in record.filters if f.kind == "choice" and not f.choices
        ]
        if not open_ones:
            return
        if self.filters or self.list_name != "all":
            rows = self.client.list_register(self.project, self.slug, limit=CAP).rows
        for flt in open_ones:
            term = flt.terms[0]
            name = next(
                (
                    c.name
                    for c in record.columns
                    if (c.source, c.column) == (term.source, term.column)
                ),
                "",
            )
            self._seen[flt.name] = sorted({_sent(r[name]) for r in rows if r.get(name) is not None})

    def row_key(self, row: Row) -> str:
        return str(row["id"])

    def row_version(self, row: Row) -> int | None:
        return int(row["version"])

    def row_record(self, row: Row) -> tuple[str, str]:
        return (
            str(row.get(self._column("key")) or ""),
            str(row.get(self._column("title")) or ""),
        )

    def row_cells(self, row: Row) -> Sequence[str]:
        return present.kit_ui.cells(self.register, row, self.labels, self.list_name)

    def panel_page(self, row: Row) -> present.Page:
        detail = self.client.get_register_record(
            self.project, self.slug, self.row_record(row)[0], sections=False
        )
        return present.kit_ui.page(
            self.register, detail, self.labels, technical=self.technical, panel=False
        )

    def summary_text(self) -> str:
        return self._summary

    def _panel_url(self, number: str) -> str:
        return f"{self.page_url()}/panel/{panel_path(number)}{self._query()}"

    # --- create ---------------------------------------------------------------------------------

    def _held_creates(self) -> Sequence[present.CreateUi]:
        """The creates whose word the person's roles hold here; never read from the records."""
        rows = present.kit_ui.create_rows(self.register)
        if not rows:
            return ()
        holds = self._holder_of_words()
        held = {c.name for c in self.register.creates if holds(c.word)}
        return tuple(r for r in rows if r.command in held)

    def _holder_of_words(self) -> Callable[[str], bool]:
        """Whether the person's roles hold a word here; they hold none when they cannot be read."""
        try:
            views = self.client.my_roles(f"project:{self.project}")
        except ForbiddenError:
            return lambda _: False
        view = next((v for v in views if v.module == self.register.kit.name), None)
        if view is None:
            return lambda _: False
        words = load_role_table().words_of(frozenset(view.roles))

        def holds(declared: str) -> bool:
            word = normalise_word(declared)
            if word == "admin":
                return view.source == "admin"
            return ("user" if word == "company" else word) in words

        return holds

    def _exports(self) -> Sequence[tuple[str, str]]:
        """The export formats this page offers the person."""
        record = self.register.record
        if record.export != "all":
            return ()
        if record.export_word and not self._holder_of_words()(record.export_word):
            return ()
        return EXPORTS

    def _create_views(self) -> list[dict[str, Any]]:
        base = f"/web/p/{self.project}/new"
        return [
            {
                "command": row.command,
                "label": row.label,
                "url": f"{base}/{quote(row.command, safe='')}/form",
                "vals": {"variant": row.variant},
            }
            for row in self._held_creates()
        ]

    # --- the controls ---------------------------------------------------------------------------

    def page_context(self) -> dict[str, Any]:
        filters: list[dict[str, Any]] = []
        for flt in self.register.record.filters:
            values = flt.choices or tuple(self._seen.get(flt.name, ()))
            filters.append(
                {
                    "name": FILTER_PREFIX + flt.name,
                    "label": flt.label,
                    "kind": flt.kind,
                    "value": self.filters.get(flt.name, ""),
                    "options": [(v, v.replace("_", " ")) for v in values],
                }
            )
        capped = f" (first {CAP} rows)" if self._total > CAP else ""
        return {
            "registers": _links(self.client, self.project, self.slug),
            "lists": [
                {"name": name, "label": label, "current": name == self.list_name}
                for name, label in self._lists()
            ],
            "filters": filters,
            "exports": [
                {
                    "url": f"{self.page_url()}/export{self._query(format=fmt)}",
                    "label": text + capped,
                }
                for fmt, text in self._exports()
            ],
        }


def _links(client: WebReadClient, project: str, current: str = "") -> list[dict[str, Any]]:
    """The registers this person may view: the navigation list."""
    return [
        {
            "label": s.label.capitalize(),
            "url": f"/web/p/{project}/registers/{s.slug}",
            "current": s.slug == current,
        }
        for s in client.list_registers(project)
    ]


def _reader(request: Request) -> WebReadClient:
    principal: Principal = request.scope[PRINCIPAL_KEY]
    return WebReadClient(request.app.state.ctx, principal, path=request.url.path)


def _shown(request: Request, project: str, slug: str) -> bool:
    """True when the register exists and this person holds its view word on the project. Asked
    before anything else is read."""
    if not PROJECT_ID.fullmatch(project):
        return False
    return any(s.slug == slug for s in _reader(request).list_registers(project))


@router.get("/p/{project}/registers")
def register_index(request: Request, project: str) -> Response:
    links = _links(_reader(request), project) if PROJECT_ID.fullmatch(project) else []
    if not links:
        return not_found_page(request)
    return render(request, "registers.html", project=project, registers=links)


@router.get("/p/{project}/registers/{slug}")
def register_log(
    request: Request, project: str, slug: str, q: str = "", sel: str = "", mode: str = ""
) -> Response:
    if not _shown(request, project, slug):
        return not_found_page(request)
    return RegisterWebLog.page(request, project, q=q, sel=sel, mode=mode)


@router.get("/p/{project}/registers/{slug}/panel/{number:path}")
def register_panel(
    request: Request, project: str, slug: str, number: str, mode: str = ""
) -> Response:
    if not _shown(request, project, slug):
        return not_found_page(request)
    log, notice = RegisterWebLog.for_request(request, project, mode)
    return log.panel_response(number, notice)


@router.get("/p/{project}/registers/{slug}/export")
def register_export(request: Request, project: str, slug: str, format: str = "csv") -> Response:  # noqa: A002
    """What the page shows (its list and filters) as a file: at most ``CAP`` rows."""
    try:  # both before anything about the person
        exported = register_routes.register_of(slug).record.export == "all"
    except ApiError:  # no such register
        exported = False
    if not exported:
        return not_found_page(request)
    if not _shown(request, project, slug) or format not in register_routes.EXPORT_TYPES:
        return not_found_page(request)
    log = RegisterWebLog(request, project)
    try:
        body = log.client.export_register(
            project, slug, fmt=format, list_name=log.list_name, filters=log.filters
        )
    except ForbiddenError:  # the export word
        return not_found_page(request)
    media_type, extension = register_routes.EXPORT_TYPES[format]
    return Response(
        body,
        media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename={slug}-{project}.{extension}"},
    )


@router.get("/p/{project}/registers/{slug}/options/{command}/{field}")
def register_field_options(
    request: Request, project: str, slug: str, command: str, field: str
) -> Response:
    """The options of a ``record`` field as ``<option>`` elements, narrowed by ``find_<field>``."""
    if not _shown(request, project, slug) or register_routes.command_slug(command) != slug:
        return not_found_page(request)
    query = request.query_params.get(f"find_{field}", "").strip()
    try:
        found = _reader(request).register_options(project, command, field, query=query)
    except ForbiddenError:
        return not_found_page(request)
    return render(
        request,
        "register_options.html",
        options=[(o.id, f"{o.key} · {o.title}") for o in found],
    )
