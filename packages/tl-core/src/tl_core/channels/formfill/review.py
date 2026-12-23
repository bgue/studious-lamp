"""The review of a finished fill and the run of its confirm (P2-SITEFORMS-S7; ADR-0037 d5, d8, d9;
ADR-0038 d1; design 5.5 to 5.7).

``finish`` is called once when the questions end. It asks the forms side for the one command the
fill sends (``FillCatalog.build``), digests the template pin and that command, saves the form plan
(``formplan.store.save``: a new nonce, so an older review confirms nothing), derives the four-digit
code and the press id of the buttons from the server key (``formplan.code``) and sends ONE review
line: the person's own answers in short form when they fit ``forms.message.review_segments``,
else their number. The line goes to the binding that filled the form and to no other; it is a
prompt (``lines.PROMPT_IDS``), so the day cap does not drop it but the budget and the kill switch
hold it, and a held review rolls the fill back to its last question.

``confirm_run`` is the ``FormRun`` of ``formplan.handle_yes`` and ``handle_press``, inside their
claim savepoint. It rebuilds the command as the person, answers ``changed`` when it can no longer
be built and sends a new review when its digest differs from the plan's, runs it through
``act_form_command`` (the one gated door, source ``channel:<binding id>``) under the person's own
viewer, posts one system line into the thread and deletes the fill in the same unit. A refusal
raises and the claim rolls back. Nothing here writes an answer to an event, a log or an error:
the system line names the form code, its version, the account and the way in.
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import timedelta
from typing import Any, Final

from sqlalchemy import Connection

from tl_core import confidentiality
from tl_core.channels.formfill import driver, limits, lines, link, parse, store
from tl_core.channels.formfill.catalog import Built, FillView
from tl_core.channels.formplan import code as plan_code
from tl_core.channels.formplan import store as plan_store
from tl_core.channels.formplan.confirm import FormOutcome, act_form_command
from tl_core.channels.inbound import post
from tl_core.channels.inbound.handlers import (
    ACTION_FORM_BACK,
    ACTION_FORM_DROP,
    ACTION_FORM_SEND,
    InboundContext,
    Reply,
)
from tl_core.channels.limits import segments
from tl_core.channels.notify.classes import KIND_OF_ADDRESS
from tl_core.channels.notify.reply import Sent
from tl_core.channels.notify.templates import (
    FORM_CHANGED,
    FORM_REFUSED,
    FORM_REVIEW,
    MAX_REVIEW_CHARS,
)
from tl_core.channels.types import ChannelAction
from tl_core.forms import runner
from tl_core.services.errors import RetryableTransactionError
from tl_core.uow import UnitOfWork

log = logging.getLogger(__name__)
LABEL_SEND: Final = "Send"
LABEL_BACK: Final = "Back"
LABEL_DROP: Final = "Drop"
#: What of a command is NOT what is sent: the envelope the one gated door replaces.
_ENVELOPE: Final = {
    "actor",
    "source",
    "correlation_id",
    "causation_id",
    "idempotency_key",
    "intent",
}
_SHOWN_CHARS: Final = 40
#: ``Sent.reason`` of a review that was not made because a stop-work waits for its answer.
STOP_WAITS: Final = "stopwork"


def digest_of(pin: dict[str, Any], built: Built) -> str:
    """The sha-256 of the template pin, the command's name and its arguments (binding, answers).
    Change anything that would be sent and the digest, and so the code, changes."""
    body = {
        "pin": pin,
        "command": type(built.command).__name__,
        "arguments": built.command.model_dump(mode="json", exclude=_ENVELOPE),
    }
    text = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str)
    return hashlib.sha256(text.encode()).hexdigest()


def _shown(value: Any) -> str:
    items: list[Any] = list(value) if isinstance(value, list) else [value]  # pyright: ignore[reportUnknownArgumentType]
    text = "+".join(" ".join(str(i).split()) for i in items)
    return text if len(text) <= _SHOWN_CHARS else text[: _SHOWN_CHARS - 3] + "..."


def short_answers(fill: store.Fill, view: FillView) -> tuple[str, int]:
    """The person's own answers as ``1 yes 2 no 3 Bay 3`` (the numbers of the questions they were
    asked) and how many there are. Only the questions a message can answer."""
    state = driver.state_of(fill, view.opened.fields)
    asked = [
        x
        for x in runner.review(state, view.opened.fields).lines
        if x.kind not in parse.SKIPPED_KINDS
    ]
    parts = [f"{n} {_shown(x.value)}" for n, x in enumerate(asked, start=1) if x.value is not None]
    return " ".join(parts), len(parts)


def _buttons(ctx: InboundContext, press: str) -> tuple[ChannelAction, ...]:
    adapter = ctx.env.adapters.get(ctx.binding.adapter)
    if adapter is None or "buttons" not in adapter.capabilities.actions:
        return ()
    return (
        ChannelAction(id=f"{ACTION_FORM_SEND}:{press}", label=LABEL_SEND),
        ChannelAction(id=f"{ACTION_FORM_BACK}:{press}", label=LABEL_BACK),
        ChannelAction(id=f"{ACTION_FORM_DROP}:{press}", label=LABEL_DROP),
    )


def _gone(uow: UnitOfWork, ctx: InboundContext, template: str) -> Reply:
    """The fill cannot be sent as it stands: it and its plan go, the sender gets one fixed line."""
    driver.forget(uow, ctx)
    return driver.say_fixed(uow, ctx, template)


def _link_url(
    conn: Connection, ctx: InboundContext, fill: store.Fill, view: FillView, digest: str
) -> str:
    """The one-use link of this review, or ``""`` (no link is made when none can be sent: no
    ``api.public_base_url``, or a form the fill page does not show)."""
    if not lines.review_link_ok(conn, view.opened.web_path):
        return ""
    made = link.issue(conn, ctx.binding, fill, digest, ctx.at)
    return lines.review_link_url(conn, view.opened.web_path, made.token)


def review(
    uow: UnitOfWork, ctx: InboundContext, fill: store.Fill, view: FillView, built: Built
) -> Reply:
    """Save the plan of ``built`` and send its review line (the one way a code is made)."""
    conn = uow.conn()
    digest = digest_of(view.opened.pin, built)
    life = timedelta(minutes=limits.idle_minutes(conn))
    plan = plan_store.save(conn, ctx.binding.id, fill.fill_id, digest, ctx.at, life)
    if plan is None:  # a stop-work waits: no review, the fill stays where it was
        return Sent(FORM_REVIEW, False, reason=STOP_WAITS)
    link.void(conn, ctx.binding.id)  # a new review: the link of the old one reads nothing
    server = plan_code.server_key(conn, ctx.binding, ctx.at)
    if server is None:
        return _gone(uow, ctx, FORM_REFUSED)
    args = (server, ctx.binding.id, fill.fill_id, digest, plan.nonce)
    typed, press = plan_code.typed_code(*args), plan_code.press_id(*args)
    shown, count = short_answers(fill, view)
    kind = KIND_OF_ADDRESS[ctx.binding.address_kind]
    line = None
    if shown and len(shown) <= MAX_REVIEW_CHARS:
        short = lines.review(typed, shown)
        if segments(short[1], kind) <= limits.review_segments(conn):
            line = short
    if line is None:  # too long to show: the count, and the one-use link when the page can show it
        line = lines.review_long(typed, count, _link_url(conn, ctx, fill, view, digest))
    sent = driver.say(uow, ctx, line, _buttons(ctx, press))
    if sent.sent and sent.ref is not None:
        plan_store.set_echo_ref(conn, plan, sent.ref)
    return sent


def finish(
    uow: UnitOfWork, ctx: InboundContext, door: driver.Door, fill: store.Fill, view: FillView
) -> Reply:
    """The questions ended: the review line, or one fixed line when the fill cannot be sent."""
    built = door.catalog.build(
        uow.conn(), ctx.binding, view.opened.pin, fill.target, fill.answers, ctx.at
    )
    if built is None:
        return _gone(uow, ctx, FORM_REFUSED)
    return review(uow, ctx, fill, view, built)


def _via(ctx: InboundContext) -> str:
    return post.VIA_OF_ADDRESS[ctx.binding.address_kind]


def _thread_line(ctx: InboundContext, built: Built, key: str | None) -> str:
    version = "" if built.version is None else f" v{built.version}"
    tail = "" if key is None else f" as {key}"
    return f"Form {built.code}{version} sent by {ctx.account} via {_via(ctx)}{tail}"


def confirm_run(
    door: driver.Door, uow: UnitOfWork, ctx: InboundContext, plan: plan_store.FormPlan
) -> FormOutcome:
    """The ``FormRun`` of the confirm. Raises (the claim rolls back) when the fill is gone or the
    command is refused; ``changed`` when the target moved; ``sent`` after the command ran."""
    conn = uow.conn()
    fill = store.live(conn, ctx.binding.id, ctx.at, door.idle)
    if fill is None or fill.fill_id != plan.fill or fill.state.get("phase") != "review":
        return FormOutcome("refused")
    opened = door.catalog.reload(conn, ctx.binding, fill.pin, ctx.at)
    built = (
        None
        if opened is None
        else door.catalog.build(conn, ctx.binding, fill.pin, fill.target, fill.answers, ctx.at)
    )
    if opened is None or built is None:  # the target moved away: nothing can be sent
        driver.forget(uow, ctx)
        return FormOutcome("changed", driver.say_fixed(uow, ctx, FORM_CHANGED))
    if digest_of(opened.pin, built) != plan.digest:  # it changed since the review: review again
        driver.say_fixed(uow, ctx, FORM_CHANGED)
        again = review(
            uow, ctx, fill, FillView(ctx.binding, fill.fill_id, opened, fill.answers), built
        )
        if driver.held(again):  # no new code reached the person: keep the old review as it was
            return FormOutcome("refused")
        return FormOutcome("changed", again, rereview=True)
    with confidentiality.use_viewer(confidentiality.viewer_for_actor(conn, ctx.account)):
        done = act_form_command(uow, ctx, built.command)
    where = built.record_id or done.stream_id
    try:
        with conn.begin_nested():
            post.post_system(uow, ctx, where, _thread_line(ctx, built, done.key))
    except RetryableTransactionError:
        raise
    except Exception as exc:  # the thread is off or the record is hidden: the send stands
        log.warning("a form thread line was not posted: %s", type(exc).__name__)  # never the text
    store.delete(conn, ctx.binding.id)
    reply = driver.say(uow, ctx, lines.sent(done.key or done.stream_id))
    return FormOutcome("sent", reply, key=done.key)
