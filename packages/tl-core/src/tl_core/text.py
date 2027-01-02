"""One check for the text a person or a file gives a record: no control or direction characters.

A name, a code, a reason or a note is shown on screens, printed in tables and put in file names.
A control character breaks the table (a newline, U+2028), crashes a database (NUL) or spoofs a
screen (a text-direction mark makes ``abc`` look like ``cba``). ``clean_text`` refuses them all;
it does not strip them, because a value that changes on its way in is a value nobody typed.

Refused: C0 (``U+0000`` to ``U+001F``, tab and newline included: the fields are one line), DEL
and C1
(``U+007F`` to ``U+009F``), the Arabic letter mark, the left-to-right and right-to-left marks, the
line and paragraph separators, the embedding and override controls, the isolates and the byte-order
mark. The message never repeats the value.

Two more checks, for free text that others read (P2-READY S3):

* ``refuse_record_ids``: free text must not hold a record id. An event that names a record is
  hidden from whoever may not read that record, so a typed id would tell whether it is one.
* ``agent_refused_character``: what an agent writes also holds no invisible (zero-width, tag)
  or control character. Not for a person's text: names and emoji use them.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from typing import Final, cast

FORBIDDEN_TEXT: Final = re.compile(
    r"[\x00-\x1f\x7f-\x9f\u061c\u200e\u200f\u2028\u2029\u202a-\u202e\u2066-\u2069\ufeff]"
)
MESSAGE: Final = "text must not hold control, line-break or text-direction characters"


#: An id-shaped token (the pattern that hides an event, ``tl_core.confidentiality``) with at least
#: one letter, so that a barcode of 26 digits passes.
_RECORD_ID: Final = re.compile(
    r"(?<![0-9A-Za-z])(?=[0-9]*[A-HJKMNP-TV-Z])[0-9A-HJKMNP-TV-Z]{26}(?![0-9A-Za-z])"
)
MSG_RECORD_ID: Final = "use the record's key, not its address or id"

#: Characters that show nothing: zero-width ones, invisible operators, fillers, the tag characters
#: and the variation selectors but U+FE0E and U+FE0F.
UNSEEN: Final = re.compile(
    r"[\u00ad\u034f\u115f\u1160\u180e\u200b-\u200d\u2060-\u2065\u206a-\u206f\u2800\u3164"
    r"\ufe00-\ufe0d\uffa0\ufff9-\ufffb\U000e0000-\U000e007f\U000e0100-\U000e01ef]"
)
#: The two selectors an emoji takes: one may follow a visible character.
_EMOJI_SELECTOR: Final = re.compile(r"[\ufe0e\ufe0f]")

#: The direction marks of ``FORBIDDEN_TEXT``. A proposal's multi-line text keeps them: its line
#: shows each by its code.
_DIRECTION: Final = re.compile(r"[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")


def record_ids_in(value: str) -> list[str]:
    return _RECORD_ID.findall(value)


def holds_record_id(value: object) -> bool:
    """Whether a text of ``value`` (a cell, or a list or mapping of them) holds a record id. Each
    text is read as it is: in JSON an escape before an id (``\\n``, ``\\u2013``) ends in a letter
    or digit and would hide it."""
    if isinstance(value, str):
        return _RECORD_ID.search(value) is not None
    if isinstance(value, Mapping):
        items = cast("Mapping[object, object]", value).items()
        return any(holds_record_id(part) for item in items for part in item)
    if isinstance(value, (list, tuple)):
        return any(holds_record_id(part) for part in cast("Sequence[object]", value))
    return False


def refuse_record_ids(value: str) -> str:
    """``value`` unchanged, or ``ValueError`` with a fixed message when it holds a record id."""
    if _RECORD_ID.search(value) is not None:
        raise ValueError(MSG_RECORD_ID)
    return value


def agent_refused_character(value: str, *, multi_line: bool) -> str | None:
    """The first character of ``value`` an agent may not write: a control or unseen one, and in a
    one-line field a line break or a direction mark. A multi-line field takes a newline, a tab and
    the direction marks."""
    for found in FORBIDDEN_TEXT.finditer(value):
        if not (multi_line and (found[0] in "\n\t" or _DIRECTION.match(found[0]))):
            return found[0]
    unseen = UNSEEN.search(value)
    if unseen is not None:
        return unseen[0]
    for found in _EMOJI_SELECTOR.finditer(value):
        before = value[found.start() - 1 : found.start()]
        # a letter, number, punctuation mark or symbol shows; nothing, a space or a mark does not
        if not before or unicodedata.category(before)[0] not in "LNPS":
            return found[0]
    return None


def has_forbidden_text(value: str) -> bool:
    return FORBIDDEN_TEXT.search(value) is not None


def clean_text(value: str) -> str:
    """``value`` unchanged, or ``ValueError`` (a pydantic validator turns it into a 422)."""
    if FORBIDDEN_TEXT.search(value) is not None:
        raise ValueError(MESSAGE)
    return value


def clean_optional_text(value: str | None) -> str | None:
    return None if value is None else clean_text(value)
