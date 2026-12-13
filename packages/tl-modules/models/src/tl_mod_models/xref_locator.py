"""The built-in ``xref`` locator (ADR-0033 decision 9): a record that carries an ``xref`` answers
where it sits, from its own promoted columns and nothing else.

``TL_LOCATOR=xref`` finds ``build_xref_locator`` through the entry point group
``throughline.locators``. The locator reads one row of ``cur_core_record`` (the ``pset__xref__*``
columns, the scope and the two text fields in ``psets_json``) and builds at most one hit:

* ``kind: model``: a ``ModelHit``. ``xref.document_id`` is the Models record (D17); the hit's
  ``document_id`` is that model's class subject (the document of a stored model, the record itself
  for an external one), read from the Models row with the system viewer, or the xref value when no
  row exists, so ``visible_page`` drops it as unknown;
* ``kind: drawing``: a ``DrawingHit`` on ``xref.document_id`` (a stored drawing's document, or an
  external drawing's Models record).

The stored ``fragment`` is used when it prints canonical and agrees with the columns (kind, record,
revision, scope for a model, page for a drawing); the columns are the index, so when they disagree
the fragment is built from the columns. A record without a kind, an id this connection does not
hold, a column of the wrong type or too long, or a place that cannot be written as a ``tlf:1``
fragment gives an empty page and never an error text. The locator never decides confidentiality:
``visible_page`` does, and this module reads nothing else.
"""

from __future__ import annotations

import json
from typing import Any, Final

from sqlalchemy import Connection, text
from tl_core.confidentiality import Viewer
from tl_core.locators.contract import (
    DrawingHit,
    Hit,
    LocatorPage,
    LocatorQuery,
    ModelHit,
)
from tl_core.locators.fragment import (
    DrawingFragment,
    FragmentError,
    ModelFragment,
    parse_fragment,
    print_fragment,
)
from tl_core.projection.promoted import table_columns

from tl_mod_models import views
from tl_mod_models.names import EXTERNAL
from tl_mod_models.resolve import clean_label

MATCHED_ON: Final = "xref"
FALLBACK_LABEL: Final = "Location"
#: The widest id-like column value read; a longer one is wrong-typed for an id.
MAX_ID: Final = 128
MAX_PAGE: Final = 9999
_SYSTEM: Final = Viewer(actor="system", level=1, account="", system=True)
_COLUMNS: Final = ("kind", "document_id", "revision_id", "scope_id", "viewpoint_id", "page")
_PREFIX: Final = "pset__xref__"
_EMPTY: Final = LocatorPage(hits=(), index_as_of=None, next_cursor=None)
#: The six record types the ``xref`` pset applies to (``applies_to`` of the set in
#: ``tl.spatial``; a test compares the two). The columns are filled by the projector for any
#: record that holds the pset, so the locator answers for these types only: a record of another
#: type gives the answer of a record with no ``xref``.
XREF_TYPES: Final = frozenset(
    {
        "requisitions.LaborRequisition",
        "requisitions.MaterialRequisition",
        "requisitions.GeneralRequisition",
        "quality.PunchItem",
        "correspondence.TechnicalItem",
        "quality.Inspection",
    }
)


def _id(value: object) -> str | None:
    """An id-like column value: text of 1 to ``MAX_ID`` characters, else ``None``."""
    if isinstance(value, str) and 0 < len(value) <= MAX_ID:
        return value
    return None


def _built(kind: str, doc: str, rev: str | None, scope: str | None, page: int | None) -> str | None:
    """The canonical fragment of the place the columns name, or ``None`` when they cannot make one
    (an id that is not a record id, a page out of range)."""
    head = f"tlf:1/{'m' if kind == 'model' else 'd'}/{doc}@{rev or '~'}"
    if kind == "model":
        text_ = head + (f"?s={scope}" if scope else "")
    else:
        text_ = head + (f"?p={page}" if page is not None else "")
    try:
        return print_fragment(parse_fragment(text_))
    except FragmentError:
        return None


def _stored_agrees(
    stored: str, kind: str, doc: str, rev: str | None, scope: str | None, page: int | None
) -> str | None:
    """The stored fragment in canonical form when it names the place the columns name."""
    try:
        parsed = parse_fragment(stored)
        canonical = print_fragment(parsed)
    except (FragmentError, TypeError):
        return None
    if canonical != stored or parsed.doc != doc or parsed.rev != (rev or "~"):
        return None
    if kind == "model":
        same = isinstance(parsed, ModelFragment) and parsed.scope == scope
    else:
        same = isinstance(parsed, DrawingFragment) and parsed.page == page
    return canonical if same else None


def _texts(raw: object) -> tuple[str | None, str]:
    """The stored ``fragment`` and the label from ``psets_json`` (never an error)."""
    try:
        loaded: Any = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
    except ValueError:
        return None, FALLBACK_LABEL
    xref = loaded.get("xref") if isinstance(loaded, dict) else None
    if not isinstance(xref, dict):
        return None, FALLBACK_LABEL
    fragment: Any = xref.get("fragment")
    label: Any = xref.get("location_text")
    return (
        fragment if isinstance(fragment, str) else None,
        (clean_label(label) if isinstance(label, str) else "") or FALLBACK_LABEL,
    )


class XrefLocator:
    """Reads the ``xref`` columns of the one record asked about."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def _row(self, record_id: str) -> dict[str, Any] | None:
        present = set(table_columns(self._conn, "cur_core_record"))
        if f"{_PREFIX}kind" not in present:
            return None  # no record has ever carried an xref here: the columns do not exist yet
        wanted = [f"{_PREFIX}{name}" for name in _COLUMNS if f"{_PREFIX}{name}" in present]
        names = ", ".join(["scope", "type", "psets_json", *wanted])
        found = (
            self._conn.execute(
                text(f"SELECT {names} FROM cur_core_record WHERE id = :id"),  # noqa: S608
                {"id": record_id},
            )
            .mappings()
            .first()
        )
        if found is None or found["type"] not in XREF_TYPES:
            return None
        return dict(found)

    def _hit(self, query: LocatorQuery, row: dict[str, Any]) -> Hit | None:
        kind = row.get(f"{_PREFIX}kind")
        if kind not in ("model", "drawing") or kind not in query.kinds:
            return None
        doc = _id(row.get(f"{_PREFIX}document_id"))
        rev = row.get(f"{_PREFIX}revision_id")
        scope_id = row.get(f"{_PREFIX}scope_id")
        page = row.get(f"{_PREFIX}page")
        if doc is None or (rev is not None and _id(rev) is None):
            return None
        if scope_id is not None and _id(scope_id) is None:
            return None
        if page is not None and (
            isinstance(page, bool) or not isinstance(page, int) or not 1 <= page <= MAX_PAGE
        ):
            return None
        stored, label = _texts(row.get("psets_json"))
        fragment = None
        if stored is not None:
            fragment = _stored_agrees(stored, kind, doc, rev, scope_id, page)
        if fragment is None:
            fragment = _built(kind, doc, rev, scope_id, page)
        if fragment is None:
            return None
        if kind == "drawing":
            return DrawingHit(
                document_id=doc,
                fragment=fragment,
                label=label[:120],
                confidence=None,
                matched_on=MATCHED_ON,
            )
        return ModelHit(
            document_id=self._subject(str(row["scope"]), doc),
            model_id=doc,
            fragment=fragment,
            label=label[:120],
            confidence=None,
            matched_on=MATCHED_ON,
        )

    def _subject(self, scope: str, model_id: str) -> str:
        """The class subject of the model: its document when stored, itself when external, and the
        value as given when no Models row holds it (``visible_page`` then drops the hit)."""
        row = views.get_models(self._conn, scope, [model_id], viewer=_SYSTEM).get(model_id)
        if row is None:
            return model_id
        if row.storage == EXTERNAL or row.document_id is None:
            return row.id
        return row.document_id

    def locate(
        self, query: LocatorQuery, viewer: Viewer, *, limit: int, cursor: str | None
    ) -> LocatorPage:
        """At most one hit; no cursor, no stamp. Never raises for a bad value."""
        try:
            row = self._row(query.record_id)
            hit = None if row is None else self._hit(query, row)
        except (ValueError, TypeError, KeyError):
            return _EMPTY
        return (
            _EMPTY if hit is None else LocatorPage(hits=(hit,), index_as_of=None, next_cursor=None)
        )


def build_xref_locator(conn: Connection) -> XrefLocator:
    """The factory the entry point ``throughline.locators`` / ``xref`` names."""
    return XrefLocator(conn)
