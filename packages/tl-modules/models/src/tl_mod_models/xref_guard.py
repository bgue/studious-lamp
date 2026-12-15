"""The write guard of the ``xref`` pset (P2-MOD2 S6; ADR-0033 decision 6 and the Sec7 ``xref`` row).

``ModuleSpec.pset_guards`` names ``check_xref`` for the set; ``_set_pset_values`` calls it after
validation and before the append, in the write's transaction, with the psets as they will be. It
refuses a value out of its bounds (the package states them as conformance only), an inconsistent
location, a document the writer cannot read (one text for a missing document and a hidden one),
and a model or scope that is stricter than the record or a model that is external for a record
that is not internal.

Reads go through ``views`` as the writer (the viewer in the context) and, for a stored drawing,
through the viewer filter on its document. The class of a record is read by asking who may read
it, the one way the confidentiality rules tell a class (a controller reads restricted, nobody
reads privileged but the named): never a raw class column.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

from sqlalchemy import text
from tl_core import confidentiality
from tl_core.confidentiality import INTERNAL, LOWEST, PRIVILEGED, RESTRICTED, RESTRICTED_ONLY
from tl_core.locators.fragment import (
    DrawingFragment,
    FragmentError,
    ModelFragment,
    parse_fragment,
    print_fragment,
)
from tl_core.services.psets import SetPsetValues
from tl_core.uow import UnitOfWork

from tl_mod_models import views
from tl_mod_models.errors import ModelsRuleError
from tl_mod_models.names import DOCUMENT, STORED
from tl_mod_models.rules import xref_allowed

KINDS: Final = ("model", "drawing")
PAGE_MIN: Final = 1
PAGE_MAX: Final = 9999
FRAGMENT_MAX: Final = 6000
LOCATION_TEXT_MAX: Final = 200

#: Fixed texts: no value of the write is echoed. A document the writer cannot read and one that
#: does not exist share the first (F2); the second tells what the writer may read already.
MSG_XREF_UNKNOWN: Final = "no model or drawing with that id"
MSG_XREF_STRICTER: Final = (
    "that model or drawing is stricter than this record, or it is external and the record is "
    "not internal"
)
MSG_XREF_KIND: Final = "the kind of a cross-reference is model or drawing"
MSG_XREF_PAGE: Final = "a page is for a drawing only, from 1 to 9999"
MSG_XREF_FRAGMENT: Final = "the fragment is not a canonical location of the document named"
MSG_XREF_LENGTH: Final = "a fragment is at most 6 000 characters and a location text at most 200"

_ENVELOPE = text(
    "SELECT scope, type FROM cur_core_record WHERE id = :id AND voided = :no"
)  # the record envelope, as ``resolve`` reads it: the one place a plain document's project is


def _cell(psets: Mapping[str, Any], pset: str) -> Mapping[str, Any]:
    node: Any = psets
    for part in pset.split("."):
        node = node.get(part) if isinstance(node, Mapping) else None
    return node if isinstance(node, Mapping) else {}


def _class_of(uow: UnitOfWork, record_id: str) -> str:
    """The class a record has, by who may read it: ``internal`` when the lowest viewer does,
    ``restricted`` when a controller does, otherwise ``privileged`` (named readers; an unknown
    class word is hidden from everyone and so is the strictest)."""
    conn = uow.conn()
    if not confidentiality.is_hidden(conn, record_id, LOWEST):
        return INTERNAL
    if not confidentiality.is_hidden(conn, record_id, RESTRICTED_ONLY):
        return RESTRICTED
    return PRIVILEGED


def _consistent(values: Mapping[str, Any], document_id: str) -> None:
    """The shape rules of one ``xref`` that has a document; each refusal has its own fixed text."""
    kind = values.get("kind")
    if kind not in KINDS:
        raise ModelsRuleError(MSG_XREF_KIND)
    page = values.get("page")
    if page is not None and (
        kind != "drawing"
        or isinstance(page, bool)
        or not isinstance(page, int)
        or not PAGE_MIN <= page <= PAGE_MAX
    ):
        raise ModelsRuleError(MSG_XREF_PAGE)
    fragment = values.get("fragment")
    location = values.get("location_text")
    if (
        fragment is not None and not (isinstance(fragment, str) and len(fragment) <= FRAGMENT_MAX)
    ) or (
        location is not None
        and not (isinstance(location, str) and len(location) <= LOCATION_TEXT_MAX)
    ):
        raise ModelsRuleError(MSG_XREF_LENGTH)
    if fragment is None:
        return
    try:
        parsed = parse_fragment(fragment)
        canonical = print_fragment(parsed)
    except (FragmentError, TypeError):
        raise ModelsRuleError(MSG_XREF_FRAGMENT) from None
    letter_ok = isinstance(parsed, ModelFragment if kind == "model" else DrawingFragment)
    revision = values.get("revision_id")
    scope = values.get("scope_id")
    if (
        canonical != fragment
        or not letter_ok
        or parsed.doc != document_id
        or (revision is not None and parsed.rev != revision)
        or (scope is not None and getattr(parsed, "scope", None) != scope)
    ):
        raise ModelsRuleError(MSG_XREF_FRAGMENT)


def _document(
    uow: UnitOfWork, project: str, kind: str, document_id: str
) -> tuple[views.ModelRow | None, str, str]:
    """``(model row or None, storage, class)`` of what the writer may read, else the one refusal.

    A model is a Models row read as the writer. A drawing may also be the id of a stored
    drawing's ``documents.Document`` (no Models row: stored, by the document's own class).
    """
    conn = uow.conn()
    viewer = confidentiality.current_viewer()
    row = views.get_model(conn, project, document_id, viewer=viewer)
    if row is not None:
        return row, row.storage, _class_of(uow, row.id)
    if kind == "drawing":
        found = conn.execute(_ENVELOPE, {"id": document_id, "no": False}).first()
        if (
            found is not None
            and found.scope == project
            and found.type == DOCUMENT
            and not confidentiality.is_hidden(conn, document_id)
        ):
            return None, STORED, _class_of(uow, document_id)
    raise ModelsRuleError(MSG_XREF_UNKNOWN)


def check_xref(uow: UnitOfWork, cmd: SetPsetValues, row: Any, merged: Mapping[str, Any]) -> None:
    """Refuse the write of ``xref`` unless the location it leaves on the record is allowed.

    ``merged`` holds the psets of the record as they will be after the write. A set that names no
    document references nothing and passes. Raises ``ModelsRuleError`` (422 ``unsupported_field``),
    always with a fixed text.
    """
    values = _cell(merged, cmd.pset)
    document_id = values.get("document_id")
    if document_id is None:
        return
    if not isinstance(document_id, str) or not document_id:
        raise ModelsRuleError(MSG_XREF_UNKNOWN)
    _consistent(values, document_id)
    kind = str(values["kind"])
    model, storage, model_class = _document(uow, cmd.scope, kind, document_id)
    scope_id = values.get("scope_id")
    scope_class: str | None = None
    if scope_id is not None:
        scope = (
            None
            if model is None or not isinstance(scope_id, str)
            else views.get_scope(
                uow.conn(), cmd.scope, scope_id, viewer=confidentiality.current_viewer()
            )
        )
        if scope is None or model is None or scope.model_id != model.id:
            raise ModelsRuleError(MSG_XREF_UNKNOWN)
        # a scope is hidden with its own document and may be stricter than its model: its title
        # is part of the location text, so it counts as much as the model does
        scope_class = _class_of(uow, scope.id)
    record_class = _class_of(uow, row.id)
    if not xref_allowed(storage, model_class, record_class) or (
        scope_class is not None and not xref_allowed(storage, scope_class, record_class)
    ):
        raise ModelsRuleError(MSG_XREF_STRICTER)
