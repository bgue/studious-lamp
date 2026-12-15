"""``locations_for``: where a record sits, as one reader may read it (ADR-0033, P2-MOD2 S5).

One function that the route, the clients, the web tab, the TUI and the agent tool all call. It
builds the active locator, lets ``tl_core.locators.visible.visible_page`` check the record and drop
every hit the reader may not read, and only then projects the hits that are left: each with its
fragment, label, the external notice of an external model and the server-built ``open`` link.

``open`` is read for the page that is left, from **one** batch read of the Models rows
(``views.get_models``) and never before the filter. A hit on a Models record opens in the viewer
pane when the pane exists for the person, else ``none``. A drawing hit on a stored document opens
the PDF page of the first current PDF file of the revision the fragment names, as the reader reads
it, else ``none``. The link is built from ids this function has just read; nothing the query or a
hit's text carries is put in it unescaped.

There is no total, count or id gap on any type here, and a page whose hits are all hidden is the
one empty answer of a record with no ``xref``. ``offered`` says how the server is set up
(``locator_offered``), never what exists.
"""

from __future__ import annotations

import re
from collections.abc import Generator, Iterable
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Final, Literal
from urllib.parse import quote

from sqlalchemy import text as sql
from tl_core import confidentiality
from tl_core.confidentiality import Viewer
from tl_core.files.queries import list_files
from tl_core.locators.contract import DrawingHit, Hit, Kind, ModelHit
from tl_core.locators.fragment import (
    DrawingFragment,
    FragmentError,
    ModelFragment,
    parse_fragment,
    print_fragment,
)
from tl_core.locators.registry import build_locator, locator_offered
from tl_core.locators.visible import visible_page
from tl_core.uow import UnitOfWork
from tl_core.viewer.pane import pane_visible

from tl_mod_models import views
from tl_mod_models.resolve import clean_label
from tl_mod_models.views import ModelRow
from tl_mod_models.xref_locator import FALLBACK_LABEL

PROJECT_PREFIX: Final = "project:"
_PROJECT = re.compile(r"[A-Za-z0-9_.-]{1,64}")
_RECORD_SCOPE = sql("SELECT scope FROM cur_core_record WHERE id = :id")
_REVISION_SCOPE = sql("SELECT scope FROM cur_core_record WHERE id = :id AND voided = :no")


# The answer types are frozen dataclasses without ``slots``: the MCP server builds the tool's output
# schema from them, and a slotted dataclass makes pydantic warn and the tool answer no structure.
@dataclass(frozen=True)
class OpenLink:
    """How a hit opens: ``pane`` (the viewer pane, the client builds the call), ``pdf`` (``url`` is
    the server path of the PDF page) or ``none``."""

    kind: Literal["pane", "pdf", "none"]
    url: str | None = None


NO_LINK: Final = OpenLink("none")


@dataclass(frozen=True)
class LocationHit:
    """One place a record sits. ``notice`` is the external notice of an external model, else
    ``None``."""

    kind: Kind
    fragment: str
    label: str
    confidence: float | None
    matched_on: str
    notice: str | None
    open: OpenLink


@dataclass(frozen=True)
class LocationsAnswer:
    """One page of hits. No total, no count: ``next_cursor`` says only that more exists."""

    hits: tuple[LocationHit, ...]
    next_cursor: str | None
    index_as_of: str | None
    offered: bool


@contextmanager
def _reading(viewer: Viewer) -> Generator[None]:
    """Read as ``viewer``: ``list_files`` takes the viewer from the context."""
    if viewer.system:
        with confidentiality.system_view():
            yield
    else:
        with confidentiality.use_viewer(viewer):
            yield


def is_pdf(content_type: str, filename: str) -> bool:
    """A PDF by its declared type or by its ``.pdf`` name (the web viewer's own rule)."""
    return content_type == "application/pdf" or filename.lower().endswith(".pdf")


def _project_key(scope: str | None) -> str | None:
    if scope is None or not scope.startswith(PROJECT_PREFIX):
        return None
    key = scope[len(PROJECT_PREFIX) :]
    return key if _PROJECT.fullmatch(key) else None


def _document_revision(
    uow: UnitOfWork, scope: str, document_id: str, rev: str, viewer: Viewer
) -> str | None:
    """The id of the revision of the document the fragment names (``~``: the current one the
    viewer may read), else ``None``; the document and the revision must be of this project."""
    conn = uow.conn()
    found = conn.execute(_REVISION_SCOPE, {"id": document_id, "no": False}).first()
    if found is None or found.scope != scope:
        return None
    visible, extra = confidentiality.not_hidden("d.id", viewer)
    statement = (
        "SELECT d.id FROM cur_documents_revision d JOIN cur_core_record r ON r.id = d.id "
        "WHERE d.document_id = :doc AND r.scope = :scope AND r.voided = :no AND "
        f"{visible}"
    )
    params = {"doc": document_id, "scope": scope, "no": False, **extra}
    if rev == "~":
        statement += " AND d.is_current = :yes ORDER BY d.ordinal DESC LIMIT 1"
        params["yes"] = True
    else:
        statement += " AND d.id = :rev"
        params["rev"] = rev
    row = conn.execute(sql(statement), params).first()
    return None if row is None else str(row.id)


def _pdf_link(uow: UnitOfWork, scope: str, project: str, viewer: Viewer, hit: Hit) -> OpenLink:
    """The PDF page of a stored drawing's revision, or ``none``."""
    try:
        fragment = parse_fragment(hit.fragment)
    except FragmentError:
        return NO_LINK
    if not isinstance(fragment, DrawingFragment):
        return NO_LINK
    revision = _document_revision(uow, scope, fragment.doc, fragment.rev, viewer)
    if revision is None:
        return NO_LINK
    with _reading(viewer):
        listed = list_files(uow, scope, revision, current_only=True)
    chosen = next((f for f in listed if is_pdf(f.content_type, f.filename)), None)
    if chosen is None:
        return NO_LINK
    url = (
        f"/web/p/{quote(project, safe='')}/files/{quote(chosen.file_id, safe='')}/view"
        f"?page={fragment.page or 1}"
    )
    if fragment.region is not None:
        url += "&box=" + ",".join(fragment.region)
    return OpenLink("pdf", url)


def _model_ids(hits: Iterable[Hit]) -> set[str]:
    """The Models record each hit would name: the model of a model hit, the document of a drawing
    hit (an external drawing is a Models record, a stored one is not)."""
    return {h.model_id if isinstance(h, ModelHit) else h.document_id for h in hits}


def _hit_scopes(hits: Iterable[Hit]) -> dict[str, str]:
    """The scope each model hit's fragment names, by the fragment text (no scope, no entry)."""
    named: dict[str, str] = {}
    for hit in hits:
        if isinstance(hit, ModelHit):
            try:
                parsed = parse_fragment(hit.fragment)
            except FragmentError:
                continue
            if isinstance(parsed, ModelFragment) and parsed.scope is not None:
                named[hit.fragment] = parsed.scope
    return named


def _without_scope(hit: ModelHit, row: ModelRow | None) -> tuple[str, str]:
    """``(fragment, label)`` of a model hit with the scope part left out: the fragment without its
    ``s`` and the title of the model alone (a stored label carries the title of its scope)."""
    parsed = parse_fragment(hit.fragment)
    assert isinstance(parsed, ModelFragment)
    title = clean_label(row.title) if row is not None else ""
    return print_fragment(replace(parsed, scope=None)), title or FALLBACK_LABEL


def locations_for(
    uow: UnitOfWork,
    viewer: Viewer,
    person: str | None,
    record_id: str,
    kinds: Iterable[Kind],
    limit: int,
    cursor: str | None,
) -> LocationsAnswer:
    """The places of ``record_id`` that ``viewer`` may read, up to ``limit``, each with its link.

    ``person`` is the actor text of the signed-in person or ``None`` (an agent, no one): it is used
    only to ask whether the viewer pane exists for them. Raises what ``visible_page`` raises
    (``RecordNotFoundError``, ``BadCursor``, ``LocatorUnavailable``, ``ValueError`` for a bad
    ``limit`` or ``kinds``).
    """
    conn = uow.conn()
    page = visible_page(conn, build_locator(conn), viewer, record_id, kinds, limit, cursor)
    offered = locator_offered()
    if not page.hits:
        return LocationsAnswer(hits=(), next_cursor=None, index_as_of=None, offered=offered)
    found = conn.execute(_RECORD_SCOPE, {"id": record_id}).first()
    scope = None if found is None else str(found.scope)
    project = _project_key(scope)
    rows: dict[str, ModelRow] = {}
    if scope is not None:
        rows = views.get_models(conn, scope, _model_ids(page.hits), viewer=viewer)
    # a scope may be stricter than its model, or made so after the write: its title and its id are
    # for a reader who may read the scope (one batch read, only when a hit names one)
    named = _hit_scopes(page.hits)
    readable = (
        views.get_scopes(conn, scope, named.values(), viewer=viewer)
        if named and scope is not None
        else {}
    )
    pane: bool | None = None
    shown: list[LocationHit] = []
    for hit in page.hits:
        row = rows.get(hit.model_id if isinstance(hit, ModelHit) else hit.document_id)
        fragment, label = hit.fragment, hit.label
        if (
            isinstance(hit, ModelHit)
            and hit.fragment in named
            and named[hit.fragment] not in readable
        ):
            fragment, label = _without_scope(hit, row)
        link = NO_LINK
        if row is not None:
            if pane is None:
                pane = project is not None and pane_visible(conn, project, person)
            link = OpenLink("pane") if pane else NO_LINK
        elif isinstance(hit, DrawingHit) and scope is not None and project is not None:
            link = _pdf_link(uow, scope, project, viewer, hit)
        shown.append(
            LocationHit(
                kind="model" if isinstance(hit, ModelHit) else "drawing",
                fragment=fragment,
                label=label,
                confidence=hit.confidence,
                matched_on=hit.matched_on,
                notice=None if row is None else row.notice,
                open=link,
            )
        )
    return LocationsAnswer(
        hits=tuple(shown),
        next_cursor=page.next_cursor,
        index_as_of=page.index_as_of,
        offered=offered,
    )
