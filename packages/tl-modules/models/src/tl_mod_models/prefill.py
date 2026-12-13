"""What a create form may be filled with from a fragment (ADR-0033 decision 3; P2-MOD3 S3).

``prefill_for_fragment`` answers a location text from the titles of the model and the scope and
the record the scope stands for (an IWP, a CWP or a CWA), each only if the reader can read the
source row. A value that would come from a row the reader cannot read is empty, with no note, and
every refusal (unparseable, hidden, missing, retired, another project) is the one value ``EMPTY``.
The function raises nothing for a refusal and no text carries input.

A scope that is hidden, missing, retired or of another model drops out alone: the answer is the
model title, the same for all four, so the reader learns nothing about the scope. The scope is
retried by resolving the fragment again without it, so every other rule (project, retired model,
revision, stored drawing) stays the one ``resolve`` states. Nothing here builds a locator.

The mapping of the answer onto the fields of each form is the form's own (T4a to T4d).
"""

from __future__ import annotations

import unicodedata
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Final

from tl_core import confidentiality
from tl_core.confidentiality import Viewer
from tl_core.locators.fragment import FragmentError, ModelFragment, parse_fragment, print_fragment
from tl_core.services.queries import get_record_by_id
from tl_core.uow import UnitOfWork

from tl_mod_models.resolve import MODEL, Resolved, resolve_fragment

#: At most this many characters of location text; cut at a character boundary, no ellipsis.
LOCATION_TEXT_MAX: Final = 200
_SEPARATOR: Final = " / "
#: The record types a scope may stand for. A form takes the ones it offers (a requisition: IWP or
#: CWP); a CWA answer is returned with its type and the form drops it.
LINK_TYPES: Final = frozenset({"awp.IWP", "awp.CWP", "awp.CWA"})


@dataclass(frozen=True)
class Prefill:
    """What the reader may be shown in a create form; every field empty when nothing is allowed."""

    location_text: str
    link_record_id: str | None
    link_type: str | None
    link_label: str | None


EMPTY: Final = Prefill("", None, None, None)


def _line(value: str) -> str:
    """One plain line: control and format characters (bidi included) dropped, every run of
    white space, a line break among them, one space."""
    kept = "".join(c for c in value if c.isspace() or unicodedata.category(c)[0] != "C")
    return " ".join(kept.split())


@contextmanager
def _reading(viewer: Viewer) -> Generator[None]:
    """Read as ``viewer``: ``get_record_by_id`` takes the viewer from the context."""
    if viewer.system:
        with confidentiality.system_view():
            yield
    else:
        with confidentiality.use_viewer(viewer):
            yield


def _resolve(uow: UnitOfWork, project: str, text: str, viewer: Viewer) -> Resolved | None:
    """The place the fragment names; when a scope is what stops it, the place without the scope."""
    got = resolve_fragment(uow, project, text, viewer=viewer)
    if got is not None:
        return got
    try:
        fragment = parse_fragment(text)
    except (FragmentError, TypeError):
        return None
    if not isinstance(fragment, ModelFragment) or fragment.scope is None:
        return None
    return resolve_fragment(
        uow, project, print_fragment(replace(fragment, scope=None)), viewer=viewer
    )


def _link(
    uow: UnitOfWork, project: str, viewer: Viewer, link_id: str
) -> tuple[str, str, str] | None:
    """``(id, type, label)`` of the record a scope stands for when the reader reads it, it is of a
    type a scope may stand for and it is in the project; else ``None`` (hidden, missing alike)."""
    with _reading(viewer):
        record = get_record_by_id(uow, link_id)
    if (
        record is None
        or record["scope"] != project
        or record["voided"]
        or record["type"] not in LINK_TYPES
    ):
        return None
    return str(record["id"]), str(record["type"]), _line(str(record["key"]))


def prefill_for_fragment(
    uow: UnitOfWork, viewer: Viewer, project: str, fragment_text: str
) -> Prefill:
    """The prefill of a create form for a fragment, as ``viewer`` may read its sources.

    ``EMPTY`` for every refusal. A drawing fragment (an external model; a stored drawing is
    refused by ``resolve``) gives its title and no link.
    """
    got = _resolve(uow, project, fragment_text, viewer)
    if got is None:
        return EMPTY
    parts = [_line(got.model.title)]
    if got.scope is not None:
        parts.append(_line(got.scope.title))
    location = _SEPARATOR.join(p for p in parts if p)[:LOCATION_TEXT_MAX]
    link_id = None if got.kind != MODEL or got.scope is None else got.scope.link_id
    found = None if link_id is None else _link(uow, project, viewer, link_id)
    if found is None:
        return Prefill(location, None, None, None)
    return Prefill(location, found[0], found[1], found[2])
