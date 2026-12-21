"""The verbs and the answers of a fill, over the runner and the catalog (P2-SITEFORMS-S6;
ADR-0037 d2; design 5.3, 5.4).

Two handlers fit ``ReceiveEnv.form_verb`` (``FORMS``, ``FILL``, ``BACK``, ``SKIP``, ``SAVE``) and
``form_answer`` (an answer, ``Y``, ``YES``, ``NO``). Each one, in this order:

1. ``answer.standing``: an opt-out, the kill switch or a binding that cannot act get nothing run
   (an opted-out or ended binding also loses its fill row, so the answers do not outlive it);
2. ``lock.locked``: a binding locked by wrong codes gets ``form.locked`` and nothing else, for every
   verb and every answer alike;
3. the fill: idle (or damaged, or its form no longer fillable by message) is deleted and answered
   with ``form.idle``; nothing is posted and nothing runs.

The runner's values are rebuilt from ``answers_json`` on every message (the row holds no value in
``state_json``). A refused answer leaves the state unchanged, repeats the question and names only
the shape expected, never the answer. A typed code outside ``YES <code>`` is never a try: at the
review it gets the one fixed ``form.hint`` line. The fill ends at the review phase: S7's ``finish``
is called once at that transition; with none, ``form.ready`` sends the web link and the row stays
until idle, ``NO`` or ``BACK``. ``SAVE`` runs one ``SaveFormDraft`` through ``act_form_command``
(the one gated door of a person's command) and nothing else writes a record.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from tl_core.channels.formfill import lines, parse, store
from tl_core.channels.formfill.catalog import FillCatalog, FillView, OpenedForm, Refused
from tl_core.channels.formfill.prompt import prompt_of
from tl_core.channels.formplan import lock
from tl_core.channels.formplan import store as plan_store
from tl_core.channels.grammar import KEY_TOKEN, Parsed
from tl_core.channels.inbound.handlers import InboundContext, Reply
from tl_core.channels.notify.reply import reply
from tl_core.channels.notify.templates import FORM_LOCKED, FORM_REFUSED
from tl_core.channels.stopwork import answer
from tl_core.forms import runner
from tl_core.forms.runner import RunnerState
from tl_core.services.errors import RetryableTransactionError
from tl_core.uow import UnitOfWork

_CODE = re.compile(r"[A-Z][A-Z0-9_-]{0,39}")
_NUMBER = re.compile(r"[0-9]{1,6}")
#: What a bare ``Y``, ``YES`` and the like mean as an answer (``NO`` is never one).
_TYPED = {"confirm": "Y", "yes": "YES"}


@dataclass(frozen=True)
class Door:
    """What both handlers share: the forms side and the idle limit."""

    catalog: FillCatalog
    idle: int


def _say(
    uow: UnitOfWork, ctx: InboundContext, line: lines.Line, *, essential: bool = True
) -> Reply:
    if essential:
        return answer.say(uow, ctx, line)
    template_id, body = line
    return reply(
        uow,
        ctx.env.notice,
        ctx.binding,
        ctx.address,
        template_id,
        adapter=ctx.binding.adapter,
        scope=answer.SCOPE,
        body=body,
        essential=False,
        day_cap=template_id not in lines.PROMPT_IDS,  # a prompt of the person's own fill
    )


def _gate(uow: UnitOfWork, ctx: InboundContext) -> Reply | None:
    """Steps 1 and 2: the answer that stops the message, else ``None``."""
    conn = uow.conn()
    why = answer.standing(uow, ctx)
    if why is not None:
        if why in ("opted_out", "binding_state"):
            store.delete(conn, ctx.binding.id)  # the answers do not outlive the binding
        return answer.silent(FORM_LOCKED, why)
    if lock.locked(conn, ctx.binding.id, ctx.account, ctx.at):
        return answer.say(uow, ctx, lines.fixed(FORM_LOCKED))
    return None


def _void_plan(uow: UnitOfWork, ctx: InboundContext) -> bool:
    """Void the live form plan of the binding, if any (a review of a fill that moved)."""
    conn = uow.conn()
    plan = plan_store.live(conn, ctx.binding.id, ctx.at)
    if plan is None:
        return False
    plan_store.void(conn, plan)
    return True


def _end(uow: UnitOfWork, ctx: InboundContext) -> Reply:
    """The fill is gone (idle, damaged or no longer fillable): row and plan, one fixed line."""
    store.delete(uow.conn(), ctx.binding.id)
    _void_plan(uow, ctx)
    return _say(uow, ctx, lines.idle())


# --- the runner over the row ---------------------------------------------------------------------


def _by_id(fields: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {f["id"]: f for f in fields if isinstance(f.get("id"), str)}


def _skippable(state: RunnerState, fields: list[dict[str, Any]]) -> bool:
    if state.phase != "fill" or state.at is None:
        return False
    return _by_id(fields).get(state.at, {}).get("kind") in parse.SKIPPED_KINDS


def _advance(state: RunnerState, fields: list[dict[str, Any]]) -> RunnerState:
    """Move past the optional questions a message cannot answer (a photo, a signature, a lookup)."""
    while _skippable(state, fields):
        moved, problems = runner.skip(state, fields)
        if problems:
            break
        state = moved
    return state


def _state_of(fill: store.Fill, fields: list[dict[str, Any]]) -> RunnerState:
    """The runner's state again: the values from the answers, the place from ``state_json``."""
    fmt = int(fill.state.get("fmt", 2))
    base = runner.start(fields, fmt=fmt, answers=fill.answers)
    phase, at = fill.state.get("phase"), fill.state.get("at")
    if phase == "review":
        return RunnerState(fmt, base.values, base.notes, None, "review")
    placed = RunnerState(fmt, base.values, base.notes, at if isinstance(at, str) else None, "fill")
    return placed if runner.step(placed, fields) is not None else _advance(base, fields)


def _answers(state: RunnerState) -> list[dict[str, Any]]:
    return [{"q": q, "value": v, "note": state.notes.get(q)} for q, v in state.values.items()]


def _place(state: RunnerState) -> dict[str, Any]:
    return {"fmt": state.fmt, "at": state.at, "phase": state.phase}


def _review(
    uow: UnitOfWork, ctx: InboundContext, door: Door, fill: store.Fill, opened: OpenedForm
) -> Reply:
    """The questions ended (the row is in phase ``review``): S7's ``finish``, called once; with
    none, the web link and the row stays."""
    finish = door.catalog.finish
    if finish is None:
        return _say(uow, ctx, lines.ready(uow.conn(), opened.web_path))
    return finish(uow, ctx, FillView(ctx.binding, fill.fill_id, opened, fill.answers))


def _ask(
    uow: UnitOfWork,
    ctx: InboundContext,
    door: Door,
    fill: store.Fill,
    opened: OpenedForm,
    state: RunnerState,
) -> Reply:
    """The current question, or the end of the questions."""
    step = runner.step(state, opened.fields)
    if step is None:
        return _review(uow, ctx, door, fill, opened)
    askable = [
        x.id for x in runner.review(state, opened.fields).lines if x.kind not in parse.SKIPPED_KINDS
    ]
    number = askable.index(step.id) + 1 if step.id in askable else step.number
    prompt = prompt_of(step, number, len(askable) or step.total)
    return _say(uow, ctx, lines.question(prompt), essential=False)


def _moved(
    uow: UnitOfWork,
    ctx: InboundContext,
    door: Door,
    fill: store.Fill,
    opened: OpenedForm,
    state: RunnerState,
) -> Reply:
    """Write the new place and answers (touching the fill), then ask what comes next."""
    answers = _answers(state)
    if not store.save(uow.conn(), fill, _place(state), answers, ctx.at):
        return _end(uow, ctx)
    after = store.Fill(
        fill.binding_id,
        fill.fill_id,
        fill.pin,
        fill.target,
        _place(state),
        answers,
        fill.started_at,
        ctx.at,
        fill.nonce,
    )
    return _ask(uow, ctx, door, after, opened, state)


def _open(
    uow: UnitOfWork, ctx: InboundContext, door: Door
) -> tuple[store.Fill, OpenedForm] | Reply | None:
    """The live fill and its form read again as the person. ``None``: no fill and nothing to end
    (the caller answers help); a ``Reply``: the fill was idle or could not go on, and is gone."""
    conn = uow.conn()
    fill = store.live(conn, ctx.binding.id, ctx.at, door.idle)
    if fill is None:
        if store.state(conn, ctx.binding.id, ctx.at, door.idle) == "none":
            return None
        return _end(uow, ctx)
    opened = door.catalog.reload(conn, ctx.binding, fill.pin, ctx.at)
    return (fill, opened) if opened is not None else _end(uow, ctx)


# --- FORMS and FILL ------------------------------------------------------------------------------


def _list(uow: UnitOfWork, ctx: InboundContext, door: Door) -> Reply:
    shown = door.catalog.listing(uow.conn(), ctx.binding, ctx.at)[: store.MAX_LIST]
    return _say(uow, ctx, lines.listed(shown))


def _target(text: str | None) -> tuple[str, str | None] | None:
    """``<n>|<code> [<record key>]`` as the folded text: the first token (a number or a code) and
    a key-shaped second one; anything else is ``None``."""
    tokens = (text or "").split()
    if not 1 <= len(tokens) <= 2:
        return None
    first, second = tokens[0], tokens[1] if len(tokens) == 2 else None
    if _NUMBER.fullmatch(first) is None and _CODE.fullmatch(first) is None:
        return None
    if second is not None and KEY_TOKEN.fullmatch(second) is None:
        return None
    return first, second


def _fill(uow: UnitOfWork, ctx: InboundContext, parsed: Parsed, door: Door) -> Reply:
    conn = uow.conn()
    if parsed.target is None:  # a bare FILL lists, as FORMS does (S7: the form of the last notice)
        return _list(uow, ctx, door)
    held = store.state(conn, ctx.binding.id, ctx.at, door.idle)
    if held == "live":
        return _say(uow, ctx, lines.exists())
    if held == "expired":  # an idle fill is gone before the new one starts
        store.delete(conn, ctx.binding.id)
        _void_plan(uow, ctx)
    wanted = _target(parsed.target)
    if wanted is None:
        return _say(uow, ctx, lines.nofill())
    first, key = wanted
    if _NUMBER.fullmatch(first):
        listed = door.catalog.listing(conn, ctx.binding, ctx.at)[: store.MAX_LIST]
        n = int(first)
        if key is not None or not 1 <= n <= len(listed):
            return _say(uow, ctx, lines.nofill())
        code = listed[n - 1].code
    else:
        code = first.lower()
    opened = door.catalog.open_form(conn, ctx.binding, code, key, ctx.at)
    if isinstance(opened, Refused):
        if opened.kind == "link":
            return _say(uow, ctx, lines.link(conn, opened.web_path))
        return _say(uow, ctx, lines.nofill())
    return _start(uow, ctx, door, opened)


def _start(uow: UnitOfWork, ctx: InboundContext, door: Door, opened: OpenedForm) -> Reply:
    conn = uow.conn()
    fmt = opened.pin.get("fmt")
    if fmt not in (1, 2, 3):
        return _say(uow, ctx, lines.nofill())
    state = _advance(runner.start(opened.fields, fmt=fmt), opened.fields)
    made = store.create(conn, ctx.binding.id, opened.pin, opened.target, _place(state), [], ctx.at)
    if made is None:
        return _say(uow, ctx, lines.exists())
    if state.phase == "review":  # a form with nothing to ask
        return _review(uow, ctx, door, made, opened)
    return _ask(uow, ctx, door, made, opened, state)


# --- the verbs -----------------------------------------------------------------------------------


def _back(state: RunnerState, fields: list[dict[str, Any]]) -> RunnerState | None:
    """The nearest earlier question a message can answer, or ``None`` when there is none."""
    here = state
    while True:
        earlier = runner.back(here, fields)
        if earlier == here:
            return None
        here = earlier
        if not _skippable(here, fields):
            return here


def _save(
    uow: UnitOfWork, ctx: InboundContext, door: Door, fill: store.Fill, opened: OpenedForm
) -> Reply:
    conn = uow.conn()
    from tl_core.channels.formplan.confirm import act_form_command  # a cycle if read at the top

    try:
        with conn.begin_nested():
            command = door.catalog.save_draft(conn, ctx.binding, opened, fill.answers)
            if command is not None:
                act_form_command(uow, ctx, command)
    except RetryableTransactionError:
        raise
    except Exception:  # whatever the command refuses: one fixed line, never the reason
        return _say(uow, ctx, lines.fixed(FORM_REFUSED))
    if command is None:  # a form that is not general is finished on the web
        return _say(uow, ctx, lines.link(conn, opened.web_path))
    store.delete(conn, ctx.binding.id)
    _void_plan(uow, ctx)
    return _say(uow, ctx, lines.saved())


def form_verb(uow: UnitOfWork, ctx: InboundContext, parsed: Parsed, door: Door) -> Reply:
    """``FORMS``, ``FILL``, ``BACK``, ``SKIP``, ``SAVE``."""
    stopped = _gate(uow, ctx)
    if stopped is not None:
        return stopped
    if parsed.kind == "forms":
        return _list(uow, ctx, door)
    if parsed.kind == "fill":
        return _fill(uow, ctx, parsed, door)
    opened = _open(uow, ctx, door)
    if opened is None:  # no fill is open: nothing to go back in, skip or save
        return _say(uow, ctx, lines.help_line())
    if not isinstance(opened, tuple):
        return opened
    fill, form = opened
    state = _state_of(fill, form.fields)
    if parsed.kind == "save":
        return _save(uow, ctx, door, fill, form)
    if parsed.kind == "back":
        earlier = _back(state, form.fields)
        if earlier is None:
            return _say(uow, ctx, lines.first())
        _void_plan(uow, ctx)  # a review of the old answers confirms nothing
        return _moved(uow, ctx, door, fill, form, earlier)
    if state.phase == "review":  # skip at the review: nothing to skip
        return _say(uow, ctx, lines.hint())
    moved, problems = runner.skip(state, form.fields)
    if problems:
        return _say(uow, ctx, lines.required())
    return _moved(uow, ctx, door, fill, form, _advance(moved, form.fields))


# --- an answer -----------------------------------------------------------------------------------


def _discard(uow: UnitOfWork, ctx: InboundContext) -> Reply:
    gone = store.delete(uow.conn(), ctx.binding.id)
    voided = _void_plan(uow, ctx)
    return _say(uow, ctx, lines.dropped() if gone or voided else lines.help_line())


def form_answer(uow: UnitOfWork, ctx: InboundContext, parsed: Parsed, door: Door) -> Reply:
    """A typed answer (``free`` or ``key``, with ``ctx.text``), ``Y``, ``YES`` alone, or ``NO``."""
    stopped = _gate(uow, ctx)
    if stopped is not None:
        return stopped
    if parsed.kind == "decline":  # the discard word, never an answer
        return _discard(uow, ctx)
    opened = _open(uow, ctx, door)
    if opened is None:  # a form plan without a fill: a typed code outside YES <code>
        return _say(
            uow,
            ctx,
            lines.hint()
            if plan_store.live(uow.conn(), ctx.binding.id, ctx.at)
            else lines.help_line(),
        )
    if not isinstance(opened, tuple):
        return opened
    fill, form = opened
    state = _state_of(fill, form.fields)
    if state.phase == "review":  # a code typed outside YES <code>: no try, no code in the line
        return _say(uow, ctx, lines.hint())
    step = runner.step(state, form.fields)
    if step is None:
        return _ask(uow, ctx, door, fill, form, state)
    field = _by_id(form.fields)[step.id]
    typed = _TYPED.get(parsed.kind) or ctx.text or ""
    value = parse.value_of(field, typed)
    if value is not None:
        moved, problems = runner.answer(state, form.fields, value)
        if not problems:
            if not store.fits(_answers(moved)):
                _say(uow, ctx, lines.toolong())
                return _ask(uow, ctx, door, fill, form, state)
            return _moved(uow, ctx, door, fill, form, _advance(moved, form.fields))
    store.save(uow.conn(), fill, fill.state, fill.answers, ctx.at)  # the person is still here
    _say(uow, ctx, lines.bad(parse.shape_of(field)), essential=False)
    return _ask(uow, ctx, door, fill, form, state)
