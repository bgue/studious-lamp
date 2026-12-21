"""The closed set of outbound lines (ADR-0038 d1, d6, d11, d12).

A line is filled with the record key, the record kind (a word from the closed ``KIND_WORDS``) and a
link, and nothing else: no title, place, name, amount or free text. ``render`` takes exactly those
three values (the stop-work lines of S6b take lists of record keys, ``keys`` and ``skipped``, cut at
five with ``+n more``) and refuses any other shape, so a caller cannot put record text into a line.
English only, keyed by language (D11).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Final

DEFAULT_LANGUAGE: Final = "en"
#: The kind words a line may name (a word from the schema, never a title).
KIND_WORDS: Final = frozenset({"punch item", "permit", "record", "form"})

NOTICE_BLOCKING: Final = "notice.blocking"
NOTICE_SAFETY: Final = "notice.safety"
OPTOUT_CONFIRM: Final = "optout.confirm"
HELP: Final = "help"
UNKNOWN_KEY: Final = "unknown_key"
#: The stop-work lines (S6b, README D13; wording is the G6b review). None names a title or an area.
HALT_WHICH: Final = "halt.which"
HALT_NONE: Final = "halt.none"
HALT_TOOMANY: Final = "halt.toomany"
HALT_ECHO: Final = "halt.echo"
HALT_DONE: Final = "halt.done"
HALT_PARTIAL: Final = "halt.partial"
HALT_NOTHING: Final = "halt.nothing"
HALT_REFUSED: Final = "halt.refused"
HALT_CANCELLED: Final = "halt.cancelled"
#: The line before the echo of a repeated ``HALT`` whose parties were all told already, and the
#: refusal of a binding that has asked too often (P2-FIELD fx4).
HALT_TOLD: Final = "halt.told"
HALT_LIMIT: Final = "halt.limit"

#: The outcomes of a form's keyed confirm (P2-SITEFORMS-S5; wording is the G4a review). The only
#: filling is the number of tries left; none holds a code, a key, a name or record text.
FORM_WRONG: Final = "form.wrong"
FORM_VOID: Final = "form.void"
FORM_LOCKED: Final = "form.locked"
FORM_EXPIRED: Final = "form.expired"
FORM_CHANGED: Final = "form.changed"
FORM_REFUSED: Final = "form.refused"
#: The lines of a form filled by message (P2-SITEFORMS-S6; wording is the G4b review). Fillings: the
#: numbered list (``listed``), a link, the shape a refused answer should have (``shape``) and one
#: question (``prompt``, built only by ``formfill.prompt``). None holds an answer or a name.
FORM_LIST: Final = "form.list"
FORM_EMPTY: Final = "form.empty"
FORM_NOFILL: Final = "form.nofill"
FORM_EXISTS: Final = "form.exists"
FORM_DROPPED: Final = "form.dropped"
FORM_SAVED: Final = "form.saved"
FORM_LINK: Final = "form.link"
FORM_READY: Final = "form.ready"
FORM_IDLE: Final = "form.idle"
FORM_BAD: Final = "form.bad"
FORM_FIRST: Final = "form.first"
FORM_REQUIRED: Final = "form.required"
FORM_TOOLONG: Final = "form.toolong"
FORM_HINT: Final = "form.hint"
FORM_QUESTION: Final = "form.question"
FORM_REVIEW: Final = "form.review"
FORM_REVIEW_LONG: Final = "form.review_long"
FORM_SENT: Final = "form.sent"
OPTOUT_FILL: Final = "optout.fill"
#: The one notice of a form due by message (P2-SITEFORMS-S7b): the distribution's key, no heading.
NOTICE_FORM_DUE: Final = "notice.form_due"

_OPTOUT_TEXT: Final = (
    "Throughline: no more texts or chat messages. Reply START to turn them on again. "
    "Safety notices will then reach you only in the web feed."
)
_TEXTS: Final[Mapping[str, Mapping[str, str]]] = {
    "en": {
        NOTICE_BLOCKING: "Throughline: {kind} {key} needs you.{link}",
        NOTICE_SAFETY: "Throughline SAFETY: {kind} {key}. Act now.{link}",
        # One opt-out line: it names START and says where safety notices go (ADR-0038 d6).
        OPTOUT_CONFIRM: _OPTOUT_TEXT,
        # the same line with one sentence more, sent when a form was being filled (design 5.3)
        OPTOUT_FILL: _OPTOUT_TEXT + " Your form was not sent and its answers are deleted.",
        HELP: "Throughline: reply STOP to stop messages, START to resume. Details are on the web.",
        # The one line of a key nobody may read, one that does not exist and an unknown number.
        UNKNOWN_KEY: "Throughline: no record was found for that key.",
        HALT_WHICH: "Throughline: say what to stop. Send HALT and a permit key or an area.",
        HALT_NONE: "Throughline: no permits matched. Nothing was stopped.",
        HALT_TOOMANY: "Throughline: that is too many permits to stop by text. Name a permit key.",
        HALT_ECHO: "Throughline: stop work on {keys}? Reply Y to suspend, NO to cancel.",
        HALT_DONE: "Throughline: suspended {keys}.",
        HALT_PARTIAL: "Throughline: suspended {keys}. Not suspended, no longer active: {skipped}.",
        # One text for no plan, an expired or used one, another binding's, and a press that is not
        # the echo's: it says nothing about which.
        HALT_NOTHING: "Throughline: nothing to confirm. To stop work send HALT and a permit key.",
        HALT_REFUSED: "Throughline: that could not be done. Nothing was suspended.",
        HALT_CANCELLED: "Throughline: cancelled. Nothing was suspended.",
        HALT_TOLD: "Throughline: the site was already told. Nobody is texted again.",
        HALT_LIMIT: "Throughline: too many stop-work requests this hour. Phone your supervisor.",
        FORM_WRONG: "Throughline: that code is not right. {tries} left.",
        FORM_VOID: "Throughline: too many wrong codes. The form was dropped and nothing was sent.",
        FORM_LOCKED: "Throughline: form replies are paused. Sign in on the web to go on.",
        # true of a dead review and of one a YES confirmed (its held `form.sent` left no line)
        FORM_EXPIRED: (
            "Throughline: that form is no longer waiting. Check the web before you send it again."
        ),
        FORM_CHANGED: "Throughline: that changed. A new check is coming.",
        FORM_REFUSED: "Throughline: that could not be done. Nothing was sent.",
        FORM_LIST: "Throughline: your forms\n{items}\nReply FILL and the number to start one.",
        FORM_EMPTY: "Throughline: no forms are waiting for you by text. See the web for the rest.",
        # one text for a number out of range, an unknown code and a code the person may not fill
        FORM_NOFILL: "Throughline: that form was not found. Reply FORMS for your list.",
        FORM_EXISTS: "Throughline: a form is open. Reply NO to drop it, then FILL again.",
        FORM_DROPPED: "Throughline: dropped. Nothing was sent and the answers are deleted.",
        FORM_SAVED: "Throughline: saved as a draft. Finish it on the web.",
        FORM_LINK: "Throughline: fill that form on the web.{link}",
        FORM_READY: "Throughline: that was the last question. Check and send it on the web.{link}",
        FORM_IDLE: (
            "Throughline: that form is no longer open. Nothing was sent and the answers are "
            "deleted. Reply FORMS to start again."
        ),
        FORM_BAD: "Throughline: not understood. Send {shape}.",
        FORM_FIRST: "Throughline: that is the first question.",
        FORM_REQUIRED: "Throughline: this question needs an answer.",
        FORM_TOOLONG: "Throughline: there is no room for more answers. Reply NO to drop the form.",
        FORM_HINT: (
            "Throughline: to send, reply YES and your code. BACK changes an answer, NO drops it."
        ),
        FORM_QUESTION: "Throughline: {prompt}",
        # P2-SITEFORMS-S7: the review of a finished fill (the person's own answers, to that binding
        # only), its long form (a count, no answer) and the line after the send
        FORM_REVIEW: (
            "Throughline: {answers}\nReply YES {code} to send, BACK to change, NO to drop."
        ),
        FORM_REVIEW_LONG: (
            "Throughline: {count} answers ready. Reply YES {code} to send, BACK to change, "
            "NO to drop.{link}"
        ),
        FORM_SENT: "Throughline: sent as {key}.",
        # S7b: a distribution due by message, class blocking; names the distribution key only
        NOTICE_FORM_DUE: "Throughline: {kind} {key} is due. Reply FORMS to see it.{link}",
    }
}
#: Every template id of the set, English.
TEMPLATE_IDS: Final = frozenset(_TEXTS[DEFAULT_LANGUAGE])

_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
_URL = re.compile(r"https?://[^\s{}]{1,300}")
#: How many keys a stop-work line lists before ``+n more``.
MAX_LISTED_KEYS: Final = 5
#: The most tries left a ``form.wrong`` line may name (a plan allows three wrong tries).
MAX_TRIES_SHOWN: Final = 3


#: The most one question may hold, and how many forms a list shows.
MAX_PROMPT_CHARS: Final = 480
MAX_LISTED_FORMS: Final = 5
_FORM_CODE = re.compile(r"[a-z][a-z0-9_-]{0,39}")
_DUE = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")
_NUM = r"-?[0-9]{1,15}(?:\.[0-9]{1,6})?"
#: What a refused answer should have been: a closed set of shapes, never the answer itself.
_SHAPES = tuple(
    re.compile(p)
    for p in (
        r"a number",
        rf"a number from {_NUM} to {_NUM}",
        rf"a number of at least {_NUM}",
        rf"a number of at most {_NUM}",
        r"1, 2 or 3",
        r"a number from 1 to [0-9]{1,2}",
        r"numbers from 1 to [0-9]{1,2}, as 1 3",
        r"a date as YYYY-MM-DD",
        r"a time as HH:MM",
        r"a shorter answer",
        r"an answer in words",
    )
)

#: One entry of the numbered list: the number, a form code, a record key and a due time (HH:MM).
Listed = tuple[int, str, str | None, str | None]


class TemplateError(ValueError):
    """A template id or a value that the closed set does not take."""


def render(
    template_id: str,
    *,
    key: str = "",
    kind: str = "",
    url: str = "",
    language: str = DEFAULT_LANGUAGE,
    keys: Sequence[str] = (),
    skipped: Sequence[str] = (),
    tries: int = 0,
    listed: Sequence[Listed] = (),
    shape: str = "",
    prompt: str = "",
    code: str = "",
    answers: str = "",
    count: int = 0,
) -> str:
    """The line of ``template_id``: ``key``, ``kind`` and ``url`` are its only fillings; a
    stop-work line takes lists of record keys (``keys``, ``skipped``); ``form.wrong`` takes the
    number of tries left (1 or 2); the form lines take the numbered list, a link, a shape or a
    prompt, each checked against its closed form."""
    texts = _TEXTS.get(language)
    if texts is None or template_id not in texts:
        raise TemplateError("no such template")
    line = texts[template_id]
    if "{tries}" in line:
        if not 0 < tries <= MAX_TRIES_SHOWN:
            raise TemplateError("the number of tries left is out of range")
        return line.format(tries=f"{tries} {'try' if tries == 1 else 'tries'}")
    if "{items}" in line:
        return line.format(items=_items(listed))
    if "{shape}" in line:
        if not any(p.fullmatch(shape) for p in _SHAPES):
            raise TemplateError("the shape is not one of the closed set")
        return line.format(shape=shape)
    if "{prompt}" in line:
        if not prompt or len(prompt) > MAX_PROMPT_CHARS or "\x00" in prompt:
            raise TemplateError("the prompt is empty or over its bound")
        return line.format(prompt=prompt)
    if "{code}" in line:
        return _review(line, code=code, answers=answers, count=count, url=url)
    if "{link}" in line and "{key}" not in line:
        if url and _URL.fullmatch(url) is None:
            raise TemplateError("the link is not a web address")
        return line.format(link=f" {url}" if url else "")
    if "{keys}" in line:
        return line.format(keys=_listed(keys), skipped=_listed(skipped))
    if "{key}" not in line:  # a fixed line takes no filling
        return line
    if _KEY.fullmatch(key) is None:
        raise TemplateError("the key is not a record key")
    if kind not in KIND_WORDS:
        raise TemplateError("the kind is not a known kind word")
    if url and _URL.fullmatch(url) is None:
        raise TemplateError("the link is not a web address")
    return line.format(kind=kind, key=key, link=f" {url}" if url else "")


_CODE = re.compile(r"[0-9]{4}")
#: The most a short review shows of the person's own answers (two SMS segments are far less).
MAX_REVIEW_CHARS: Final = 600
MAX_REVIEW_COUNT: Final = 99


def _review(line: str, *, code: str, answers: str, count: int, url: str) -> str:
    """``form.review`` (the person's own answers as ``1 yes 2 no``) and ``form.review_long`` (their
    number): each carries the four-digit code of the review and nothing else."""
    if _CODE.fullmatch(code) is None:
        raise TemplateError("a review code is four digits")
    if url and _URL.fullmatch(url) is None:
        raise TemplateError("the link is not a web address")
    if "{answers}" in line:
        if not answers or len(answers) > MAX_REVIEW_CHARS or any(ord(c) < 32 for c in answers):
            raise TemplateError("the answers are empty, too long or hold a control character")
        return line.format(answers=answers, code=code)
    if not 0 <= count <= MAX_REVIEW_COUNT:
        raise TemplateError("the number of answers is out of range")
    return line.format(count=count, code=code, link=f" {url}" if url else "")


def _items(listed: Sequence[Listed]) -> str:
    """The numbered list: ``n code key due``, one form a line, at most five."""
    if not 0 < len(listed) <= MAX_LISTED_FORMS:
        raise TemplateError("a list holds one to five forms")
    out: list[str] = []
    for n, code, key, due in listed:
        if not 0 < n <= MAX_LISTED_FORMS or _FORM_CODE.fullmatch(code) is None:
            raise TemplateError("a listed form needs its number and its form code")
        if key is not None and _KEY.fullmatch(key) is None:
            raise TemplateError("a listed key is not a record key")
        if due is not None and _DUE.fullmatch(due) is None:
            raise TemplateError("a listed due time is not HH:MM")
        out.append(
            " ".join(p for p in (f"{n}.", code, key, None if due is None else f"due {due}") if p)
        )
    return "\n".join(out)


def _listed(keys: Sequence[str]) -> str:
    """Record keys, comma separated, the first five and ``+n more``; ``none`` for no key."""
    if not keys:
        return "none"
    for key in keys:
        if _KEY.fullmatch(key) is None:
            raise TemplateError("a key in the list is not a record key")
    shown = ", ".join(keys[:MAX_LISTED_KEYS])
    rest = len(keys) - MAX_LISTED_KEYS
    return f"{shown} +{rest} more" if rest > 0 else shown
