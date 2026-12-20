"""The Thread tab of the record screen: ``?tab=thread`` on the record page (P2-WEB1-T04).

Read-only: the header line and the messages of the record's thread (``tl_web.present.thread_text``,
the terminal's own text), an ``Older messages`` link when there are more. No composer, no form, no
action. ``?before=<seq>`` asks for the page before that sequence number; anything but an int of at
least 0 means the newest page. A read the service does not offer, or one ``body_for`` maps, shows
its reason in place of the messages; any other exception propagates.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from tl_api.errors import body_for

from tl_web import present
from tl_web.app import request_person
from tl_web.pages.record import RecordCtx, Tab, tab

if TYPE_CHECKING:
    from tl_core.threads.contract import ThreadMessageView
    from tl_core.threads.queries import ThreadPage

_COUNT = re.compile(r"[0-9]{1,4}")
#: The text of the relay setting, read only when the viewer has a message that may be relayed.
RELAY_SETTING = "channel.relay.enabled"


def before_seq(ctx: RecordCtx) -> int | None:
    """``?before=`` as an int of at least 0, or ``None`` (the newest page)."""
    raw = ctx.request.query_params.get("before")
    if raw is None:
        return None
    try:
        value = int(raw)
    except ValueError:
        return None
    return value if value >= 0 else None


def _unavailable(reason: str) -> dict[str, Any]:
    return {
        "head": "",
        "lines": "",
        "empty": f"Thread unavailable: {reason}",
        "older": "",
        "relay_forms": [],
        "relay_status": "",
    }


def _count(ctx: RecordCtx, name: str) -> int | None:
    """``?sent=`` or ``?notsent=`` as an int when it is 1 to 4 digits, else ``None``."""
    raw = ctx.request.query_params.get(name, "")
    return int(raw) if _COUNT.fullmatch(raw) else None


def _eligible(ctx: RecordCtx, page: ThreadPage) -> list[ThreadMessageView]:
    """The viewer's own messages written in the web, the TUI or the API that may be relayed: kind
    ``message``, not retracted, not one that came in by text or chat."""
    person = request_person(ctx.request)
    if not page.enabled or person is None:
        return []
    return [
        message
        for message, kind in zip(page.messages, page.kinds, strict=True)
        if kind == "message"
        and message.author == person
        and message.via is None
        and not message.retracted
    ]


def _relay(ctx: RecordCtx, page: ThreadPage) -> tuple[list[dict[str, str]], str]:
    """The send-as-text forms and the status line. Nothing is read when the viewer has no message
    that may be relayed; the forms appear only while the project's relay setting is on."""
    mine = _eligible(ctx, page)
    if not mine:
        return [], ""
    setting = ctx.client.get_setting(RELAY_SETTING, project=ctx.project)
    if setting.effective.value is not True:
        return [], ""
    record_id = ctx.record["id"]
    forms = [
        {
            "action": f"/web/p/{ctx.project}/records/{record_id}/thread/{message.message_id}/relay",
            "when": present.thread_text.clock(message.posted_at),
            "excerpt": message.body[:40],
        }
        for message in mine
    ]
    sent, notsent = _count(ctx, "sent"), _count(ctx, "notsent")
    status = ""
    if sent is not None and notsent is not None:
        status = f"Sent as text to {sent} readers. {notsent} not sent."
    return forms, status


def _thread(ctx: RecordCtx) -> dict[str, Any]:
    try:
        page = ctx.client.thread_page(ctx.record["id"], limit=50, before_seq=before_seq(ctx))
    except NotImplementedError:
        return _unavailable("the thread services are not installed yet")
    except Exception as exc:
        mapped = body_for(exc)
        if mapped is None:
            raise
        return _unavailable(mapped[1].message)
    lines = present.thread_text.message_lines(page, ctx.labels, technical=ctx.technical)
    if not page.enabled:
        empty = "Threads are not switched on for this type."
    elif not lines:
        empty = "No messages yet."
    else:
        empty = ""
    older = ""
    if page.next_before is not None:
        suffix = "&mode=technical" if ctx.mode_query else ""
        older = f"?tab=thread&before={page.next_before}{suffix}"
    forms, status = _relay(ctx, page)
    return {
        "head": present.thread_text.header_text(page, ctx.labels, technical=ctx.technical),
        "lines": "\n".join(lines),
        "empty": empty,
        "older": older,
        "relay_forms": forms,
        "relay_status": status,
    }


tab(Tab("thread", "Thread", "thread.html", _thread))
