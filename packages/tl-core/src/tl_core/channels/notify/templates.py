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
KIND_WORDS: Final = frozenset({"punch item", "permit", "record"})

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

_TEXTS: Final[Mapping[str, Mapping[str, str]]] = {
    "en": {
        NOTICE_BLOCKING: "Throughline: {kind} {key} needs you.{link}",
        NOTICE_SAFETY: "Throughline SAFETY: {kind} {key}. Act now.{link}",
        # One opt-out line: it names START and says where safety notices go (ADR-0038 d6).
        OPTOUT_CONFIRM: (
            "Throughline: no more texts or chat messages. Reply START to turn them on again. "
            "Safety notices will then reach you only in the web feed."
        ),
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
        FORM_EXPIRED: "Throughline: that form is no longer waiting. Nothing was sent.",
        FORM_CHANGED: "Throughline: that changed. A new check is coming.",
        FORM_REFUSED: "Throughline: that could not be done. Nothing was sent.",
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
) -> str:
    """The line of ``template_id``: ``key``, ``kind`` and ``url`` are its only fillings; a
    stop-work line takes lists of record keys (``keys``, ``skipped``); ``form.wrong`` takes the
    number of tries left (1 or 2)."""
    texts = _TEXTS.get(language)
    if texts is None or template_id not in texts:
        raise TemplateError("no such template")
    line = texts[template_id]
    if "{tries}" in line:
        if not 0 < tries <= MAX_TRIES_SHOWN:
            raise TemplateError("the number of tries left is out of range")
        return line.format(tries=f"{tries} {'try' if tries == 1 else 'tries'}")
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
