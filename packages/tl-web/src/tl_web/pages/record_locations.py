"""The Locations tab of the record page: ``?tab=locations`` (P2-MOD2-T06a).

Registers itself at import and edits nothing else (``tl_web.pages.record``). The read goes through
``ctx.client.locations`` (the mirror of ``GET /records/{id}/locations``), so the tab shows nothing
the JSON route would not. The text is the tab's own: no fragment, cursor or index date is shown
(the technical reader has the JSON route); each row keeps its fragment for the button of T06b.
"""

from __future__ import annotations

from typing import Any

from tl_api.errors import body_for
from tl_core.auth.errors import ForbiddenError

from tl_web.pages.record import RecordCtx, Tab, tab

NOT_SET_UP = "Locations are not set up for this project."
NONE_HERE = "This record is not placed in any model or drawing."
MORE = "More places exist than are shown."
NOT_TO_YOU = "Locations are not available to you."
UNAVAILABLE = "Locations are not available now; try again."
#: The drawing hits open the stored PDF page only through a server path of the web client.
PDF_PREFIX = "/web/p/"


def _pdf_url(open_kind: str, url: str | None) -> str | None:
    if open_kind == "pdf" and url is not None and url.startswith(PDF_PREFIX):
        return url
    return None


def _text(line: str) -> dict[str, Any]:
    return {"rows": [], "empty": line, "more": False}


def build(ctx: RecordCtx) -> dict[str, Any]:
    """The rows of the readable hits, or the one line that says why there are none."""
    try:
        body = ctx.client.locations(ctx.record["id"])
    except ForbiddenError:
        return _text(NOT_TO_YOU)
    except Exception as exc:
        if body_for(exc) is None:
            raise
        return _text(UNAVAILABLE)
    if not body.offered:
        return _text(NOT_SET_UP)
    rows = [
        {
            "kind": hit.kind,
            "name": hit.label,
            "matched": hit.matched_on,
            "confidence": hit.confidence,
            "notice": hit.notice,
            "pdf_url": _pdf_url(hit.open.kind, hit.open.url),
            "fragment": hit.fragment,
            "can_open": hit.open.kind == "pane",
        }
        for hit in body.hits
    ]
    empty = "" if rows else NONE_HERE
    return {"rows": rows, "empty": empty, "more": body.next_cursor is not None}


tab(Tab("locations", "Locations", "locations.html", build))
