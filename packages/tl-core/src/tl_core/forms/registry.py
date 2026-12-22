"""The form-source registry (ADR-0031; the pattern of ``tl_core.qr.registry``).

Sources are plugins found through the entry-point group ``throughline.form_sources``. A plugin that
fails to load, returns something that is not a source, or shares a record type with another raises
:class:`FormSourceLoadError`: never a silent gap. The message keeps the exception type only.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from importlib.metadata import EntryPoint, entry_points

from sqlalchemy import Connection

from tl_core.forms.types import FORM_SOURCE_ENTRY_POINT, MAX_SOURCES, FormSource

log = logging.getLogger(__name__)

#: The question kinds a step's own command cannot take: it neither looks a record up nor claims a
#: file.
UNCHECKED_STEP_KINDS = ("signature", "photo", "record")


class FormSourceLoadError(Exception):
    """An installed form source could not be loaded, or two claim one record type."""


def load_form_sources(
    entry_points_: Iterable[EntryPoint] | None = None,
) -> dict[str, FormSource]:
    """The sources by record type, sorted by record type.

    ``entry_points_`` lets a test inject plugins; the default reads the group
    ``throughline.form_sources``.
    """
    points = entry_points(group=FORM_SOURCE_ENTRY_POINT) if entry_points_ is None else entry_points_
    found: dict[str, FormSource] = {}
    ordered = sorted(points, key=lambda e: e.name)
    if len(ordered) > MAX_SOURCES:
        raise FormSourceLoadError(f"more than {MAX_SOURCES} form sources are installed")
    for entry in ordered:
        try:
            produced = entry.load()()
        except Exception as exc:
            log.warning("form source %r cannot be loaded: %s", entry.name, exc, exc_info=True)
            raise FormSourceLoadError(
                f"form source {entry.name!r} cannot be loaded: {type(exc).__name__}"
            ) from exc
        if not isinstance(produced, FormSource):
            raise FormSourceLoadError(
                f"form source {entry.name!r}: its entry point must return a FormSource"
            )
        record_type = produced.record_type
        if record_type in found:
            raise FormSourceLoadError(f"form source for {record_type!r} is declared twice")
        found[record_type] = produced
    return dict(sorted(found.items()))


def step_claims(conn: Connection, scope: str, form_code: str) -> bool:
    """Whether a record's own step in ``scope`` names ``form_code``: the form is then filled through
    that record and is not a general form. Asked of each source that has the optional method
    ``claims_form(conn, scope, form_code)``: a source without it claims nothing. An error it raises
    is not caught, so a source that fails stops every general form."""
    return any(
        asked(conn, scope, form_code)
        for source in load_form_sources().values()
        if (asked := getattr(source, "claims_form", None)) is not None
    )
