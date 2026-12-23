"""The lines a fill sends: rows of the closed set in ``notify/templates.py`` (P2-SITEFORMS-S6). This
module only picks the row and fills it; the link is ``api.public_base_url`` plus the form's web
path, or nothing when no base URL is set. None holds an answer, a title or a name."""

from __future__ import annotations

from typing import Final
from urllib.parse import urlsplit

from sqlalchemy import Connection

from tl_core.channels.formfill.catalog import ListedForm
from tl_core.channels.notify.send import KEY_PUBLIC_BASE_URL
from tl_core.channels.notify.templates import (
    FORM_BAD,
    FORM_DROPPED,
    FORM_EMPTY,
    FORM_EXISTS,
    FORM_FIRST,
    FORM_HINT,
    FORM_IDLE,
    FORM_LINK,
    FORM_LIST,
    FORM_LOCKED,
    FORM_NOFILL,
    FORM_QUESTION,
    FORM_READY,
    FORM_REQUIRED,
    FORM_REVIEW,
    FORM_REVIEW_LONG,
    FORM_SAVED,
    FORM_SENT,
    FORM_TOOLONG,
    HELP,
    OPTOUT_FILL,
    render,
)
from tl_core.settings.resolver import value_of

Line = tuple[str, str]
#: The lines that are essential (they skip the day cap and the budget stop): the end of a fill, the
#: lock, the opt-out line and the link; each one closes or refuses something the person did.
ESSENTIAL_IDS: Final = frozenset(
    {FORM_DROPPED, FORM_IDLE, FORM_LOCKED, OPTOUT_FILL, FORM_LINK, FORM_SAVED}
)
#: The prompts: the budget stop applies, the day cap does not (they are replies in a fill the person
#: started; the fill's own bad-answer limit and its expiry end the loop). ``form.ready`` is one: it
#: is sent once per move into the review, and a long fill must not end without its link. So are the
#: review (its code is the one way to send) and the line after the send (S7): a fill the person
#: finished is never ended by the cap of the day, only by the budget, the kill switch and a stop.
PROMPT_IDS: Final = frozenset(
    {FORM_QUESTION, FORM_BAD, FORM_READY, FORM_REVIEW, FORM_REVIEW_LONG, FORM_SENT}
)
#: Every other line (the list, the refusals, the hints) meets the day cap and the budget stop.


def fixed(template_id: str) -> Line:
    return template_id, render(template_id)


def help_line() -> Line:
    return fixed(HELP)


def listed(forms: list[ListedForm]) -> Line:
    if not forms:
        return fixed(FORM_EMPTY)
    items = [(i, f.code, f.key, f.due) for i, f in enumerate(forms, start=1)]
    return FORM_LIST, render(FORM_LIST, listed=items)


def nofill() -> Line:
    return fixed(FORM_NOFILL)


def exists() -> Line:
    return fixed(FORM_EXISTS)


def dropped() -> Line:
    return fixed(FORM_DROPPED)


def saved() -> Line:
    return fixed(FORM_SAVED)


def idle() -> Line:
    return fixed(FORM_IDLE)


def first() -> Line:
    return fixed(FORM_FIRST)


def required() -> Line:
    return fixed(FORM_REQUIRED)


def toolong() -> Line:
    return fixed(FORM_TOOLONG)


def hint() -> Line:
    return fixed(FORM_HINT)


def bad(shape: str) -> Line:
    return FORM_BAD, render(FORM_BAD, shape=shape)


def question(prompt: str) -> Line:
    return FORM_QUESTION, render(FORM_QUESTION, prompt=prompt)


def _url(conn: Connection, web_path: str | None) -> str:
    base = value_of(conn, KEY_PUBLIC_BASE_URL)
    if not isinstance(base, str) or not base or not web_path or not web_path.startswith("/web/"):
        return ""
    parts = urlsplit(base)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return ""
    return f"{base.rstrip('/')}{web_path}"


#: The one page a review link may open: the signed-in fill page of a general form (S7b).
REVIEW_LINK_PATH: Final = "/web/forms/t/"


def review_link_ok(conn: Connection, web_path: str | None) -> bool:
    """Whether a review link can be sent for a form that opens at ``web_path``."""
    return bool(
        web_path
        and web_path.startswith(REVIEW_LINK_PATH)
        and "?" in web_path
        and _url(conn, web_path)
    )


def review_link_url(conn: Connection, web_path: str | None, token: str) -> str:
    """The address of the fill page with the one-use ``fill`` token, or ``""`` when the form is not
    one the page can show (a permit form) or ``api.public_base_url`` is not set."""
    return f"{_url(conn, web_path)}&fill={token}" if review_link_ok(conn, web_path) else ""


def link(conn: Connection, web_path: str | None) -> Line:
    return FORM_LINK, render(FORM_LINK, url=_url(conn, web_path))


def ready(conn: Connection, web_path: str | None) -> Line:
    return FORM_READY, render(FORM_READY, url=_url(conn, web_path))


def review(code: str, answers: str) -> Line:
    return FORM_REVIEW, render(FORM_REVIEW, code=code, answers=answers)


def review_long(code: str, count: int, link_url: str = "") -> Line:
    return FORM_REVIEW_LONG, render(FORM_REVIEW_LONG, code=code, count=count, url=link_url)


def sent(key: str) -> Line:
    return FORM_SENT, render(FORM_SENT, key=key, kind="record")
