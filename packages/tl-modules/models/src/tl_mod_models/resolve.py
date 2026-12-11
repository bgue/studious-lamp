"""Resolve a ``tlf:1`` fragment as one reader (ADR-0033, decisions 1, 2 and 4).

``resolve_fragment`` answers what the fragment names or ``None``, the one refusal: an unparseable
text, an unknown or hidden model, a model of another project, a retired model or scope, a scope of
another model, a revision that does not exist or belongs to another model, a stored drawing (D3:
stored drawings open through the PDF page, never the frame) all look the same, and no exception
carries any of the input. The caller shows ``REFUSAL_TEXT``.

Reads go through ``views`` (every read filters by the viewer) and, for the files of a stored
revision, ``tl_core.files.queries.list_files`` read as the same viewer. Element ids are opaque:
they pass through as the canonical text and nothing maps them to a record.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass

from sqlalchemy import text as sql
from tl_core import confidentiality
from tl_core.confidentiality import Viewer
from tl_core.files.queries import list_files
from tl_core.locators.fragment import REFUSAL_TEXT as REFUSAL_TEXT
from tl_core.locators.fragment import (
    DrawingFragment,
    FragmentError,
    ModelFragment,
    parse_fragment,
    print_fragment,
)
from tl_core.uow import UnitOfWork

from tl_mod_models import views
from tl_mod_models.names import EXTERNAL, MAX_TITLE, RETIRED, STORED
from tl_mod_models.views import ModelRow, ScopeRow

MODEL = "model"
DRAWING = "drawing"
_FALLBACK_LABEL = "Model"

_ENVELOPE_SCOPE = sql("SELECT scope FROM cur_core_record WHERE id = :id AND voided = :no")


@dataclass(frozen=True)
class StoredFile:
    """One current file of a stored revision: the id and the size, nothing else."""

    file_id: str
    size: int


@dataclass(frozen=True)
class Resolved:
    """What a fragment names, for a reader who may read it."""

    kind: str  # "model" or "drawing"
    model: ModelRow
    revision_id: str
    scope: ScopeRow | None
    fragment: str  # canonical
    label: str  # plain text, at most 120 characters
    stored_files: tuple[StoredFile, ...]  # empty for an external model
    locators: tuple[str, ...]  # the external addresses to hand over; empty for a stored model


def _dropped(char: str) -> bool:
    category = unicodedata.category(char)
    return category[0] == "C" or category in ("Zl", "Zp")


def clean_label(value: str) -> str:
    """Plain text: control, format and separator characters removed, at most 120 characters."""
    kept = "".join(c for c in value if not _dropped(c))
    return kept.strip()[:MAX_TITLE].strip()


def _label(model: ModelRow, scope: ScopeRow | None) -> str:
    parts = [model.title] if scope is None else [model.title, scope.title]
    return clean_label(", ".join(parts)) or _FALLBACK_LABEL


@contextmanager
def _reading(viewer: Viewer) -> Generator[None]:
    """Read as ``viewer``: ``list_files`` takes the viewer from the context."""
    if viewer.system:
        with confidentiality.system_view():
            yield
    else:
        with confidentiality.use_viewer(viewer):
            yield


def _document_revision(
    uow: UnitOfWork, project: str, document_id: str, rev: str, viewer: Viewer
) -> str | None:
    """The id of the revision of the model's document the fragment names (``~``: the current one
    the viewer may read), else ``None``."""
    conn = uow.conn()
    found = conn.execute(_ENVELOPE_SCOPE, {"id": document_id, "no": False}).first()
    if found is None or found.scope != project:
        return None
    visible, extra = confidentiality.not_hidden("d.id", viewer)
    statement = (
        "SELECT d.id FROM cur_documents_revision d JOIN cur_core_record r ON r.id = d.id "
        "WHERE d.document_id = :doc AND r.scope = :scope AND r.voided = :no AND "
        f"{visible}"
    )
    params = {"doc": document_id, "scope": project, "no": False, **extra}
    if rev == "~":
        statement += " AND d.is_current = :yes ORDER BY d.ordinal DESC LIMIT 1"
        params["yes"] = True
    else:
        statement += " AND d.id = :rev"
        params["rev"] = rev
    row = conn.execute(sql(statement), params).first()
    return None if row is None else str(row.id)


def resolve_fragment(
    uow: UnitOfWork, project: str, text: str, *, viewer: Viewer
) -> Resolved | None:
    """The place a fragment names, as ``viewer`` reads it, or ``None`` for every refusal."""
    try:
        fragment = parse_fragment(text)
    except (FragmentError, TypeError):
        return None
    conn = uow.conn()
    model = views.get_model(conn, project, fragment.doc, viewer=viewer)
    if model is None or model.lifecycle == RETIRED:
        return None
    if isinstance(fragment, DrawingFragment) and model.storage == STORED:
        return None
    scope: ScopeRow | None = None
    if isinstance(fragment, ModelFragment) and fragment.scope is not None:
        scope = views.get_scope(conn, project, fragment.scope, viewer=viewer)
        if scope is None or scope.model_id != model.id or scope.lifecycle == RETIRED:
            return None
    files: tuple[StoredFile, ...] = ()
    locators: tuple[str, ...] = ()
    if model.storage == EXTERNAL:
        revisions = views.revisions_of(conn, project, model.id, viewer=viewer)
        named = [r for r in revisions if fragment.rev in ("~", r.id)]
        if not named:
            return None
        revision = max(named, key=lambda r: r.seq)
        revision_id = revision.id
        locators = (revision.locator,)
    else:
        if model.document_id is None:
            return None
        found = _document_revision(uow, project, model.document_id, fragment.rev, viewer)
        if found is None:
            return None
        revision_id = found
        with _reading(viewer):
            listed = list_files(uow, project, revision_id, current_only=True)
        files = tuple(StoredFile(f.file_id, f.size) for f in listed)
    return Resolved(
        kind=DRAWING if isinstance(fragment, DrawingFragment) else MODEL,
        model=model,
        revision_id=revision_id,
        scope=scope,
        fragment=print_fragment(fragment),
        label=_label(model, scope),
        stored_files=files,
        locators=locators,
    )
