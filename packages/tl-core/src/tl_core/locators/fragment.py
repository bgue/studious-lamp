"""The ``tlf:1`` fragment: parse and print (ADR-0033, decision 1).

One pure function pair. The printed form is canonical and is the only form stored or
compared; every accepted input already is its own canonical form, so
``print_fragment(parse_fragment(x)) == x``.

The grammar and this module are frozen when they merge: a change is ``tlf:2`` and an owner
decision. The syntax check reads the string alone. Element ids are opaque: format-checked,
never looked up.

Check order (so the reason of a double fault is stable): length, character set, ``%``, then
the head left to right (prefix, kind, doc, rev), then the structure of every parameter left to
right (malformed, unknown key, key of the other kind, repeated key, key order, ``r`` without
``p``), then the values left to right. Inside a value: count, then the spelling of every
number, then ranges and order.

Numbers are kept as canonical strings (no float). Compare them with ``Decimal``. A camera is
kept as the mode (``"p"`` or ``"o"``) followed by its ten numbers.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

REFUSAL_TEXT = "That location is not available."

REASONS: frozenset[str] = frozenset(
    {
        "empty",
        "too_long",
        "bad_char",
        "percent",
        "bad_prefix",
        "bad_kind",
        "bad_doc",
        "bad_rev",
        "malformed",
        "unknown_key",
        "repeated_key",
        "key_order",
        "kind_mismatch",
        "r_without_p",
        "too_many_ids",
        "repeated_id",
        "bad_id",
        "bad_number",
        "bad_box",
        "bad_camera",
        "bad_page",
        "bad_region",
    }
)

MAX_LENGTH = 6000
MAX_ELEMENTS = 200
_PREFIX = "tlf:1/"

# Each pattern is matched with fullmatch on a length-capped string and has no nested quantifier.
_RECORD_ID = re.compile(r"[0-9A-HJKMNP-TV-Z]{26}")
_GID = re.compile(r"[0-3][0-9A-Za-z_$]{21}")
_PAGE = re.compile(r"[1-9][0-9]{0,3}")
_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]{0,6})(?:\.[0-9]{0,3}[1-9])?")

_MODEL_KEYS = ("s", "e", "b", "c")
_DRAWING_KEYS = ("p", "r")
_ALL_KEYS = frozenset(_MODEL_KEYS + _DRAWING_KEYS)


class FragmentError(ValueError):
    """A fragment is refused. ``str(err)`` is the one text; ``err.reason`` is in ``REASONS``."""

    reason: str

    def __init__(self, reason: str) -> None:
        if reason not in REASONS:
            raise ValueError("unknown fragment reason")
        super().__init__(REFUSAL_TEXT)
        self.reason = reason

    def __reduce__(self) -> tuple[type[FragmentError], tuple[str]]:
        return (FragmentError, (self.reason,))


@dataclass(frozen=True)
class ModelFragment:
    doc: str
    rev: str
    scope: str | None
    elements: tuple[str, ...]
    box: tuple[str, ...] | None
    camera: tuple[str, ...] | None


@dataclass(frozen=True)
class DrawingFragment:
    doc: str
    rev: str
    page: int | None
    region: tuple[str, ...] | None


Fragment = ModelFragment | DrawingFragment


def _number(s: str) -> Decimal:
    """The one spelling of a number; anything else is ``bad_number``."""
    if _NUMBER.fullmatch(s) is None or (s.startswith("-0") and "." not in s):
        raise FragmentError("bad_number")
    return Decimal(s)


def _numbers(values: list[str]) -> list[Decimal]:
    return [_number(v) for v in values]


def _check_text(text: str) -> None:
    if not text:
        raise FragmentError("empty")
    if len(text) > MAX_LENGTH:
        raise FragmentError("too_long")
    if any(not 0x20 <= ord(c) <= 0x7E for c in text):
        raise FragmentError("bad_char")
    if "%" in text:
        raise FragmentError("percent")


def _split_params(raw: str, kind: str) -> list[tuple[str, str]]:
    """Structure of the parameters: pairs in order, each key once, in the order of its kind."""
    order = _MODEL_KEYS if kind == "m" else _DRAWING_KEYS
    pairs: list[tuple[str, str]] = []
    for param in raw.split("&"):
        key, sep, value = param.partition("=")
        if not sep or not value:
            raise FragmentError("malformed")
        pairs.append((key, value))
    keys = [k for k, _ in pairs]
    last = -1
    seen: set[str] = set()
    for key in keys:
        if key not in _ALL_KEYS:
            raise FragmentError("unknown_key")
        if key not in order:
            raise FragmentError("kind_mismatch")
        if key in seen:
            raise FragmentError("repeated_key")
        if key == "r" and "p" not in keys:
            raise FragmentError("r_without_p")
        if order.index(key) < last:
            raise FragmentError("key_order")
        last = order.index(key)
        seen.add(key)
    return pairs


def _elements(value: str) -> tuple[str, ...]:
    ids = value.split(".")
    if len(ids) > MAX_ELEMENTS:
        raise FragmentError("too_many_ids")
    seen: set[str] = set()
    for gid in ids:
        if _GID.fullmatch(gid) is None:
            raise FragmentError("bad_id")
        if gid in seen:
            raise FragmentError("repeated_id")
        seen.add(gid)
    return tuple(ids)


def _box(value: str) -> tuple[str, ...]:
    parts = value.split(",")
    if len(parts) != 6:
        raise FragmentError("bad_box")
    n = _numbers(parts)
    if not all(n[i] < n[i + 3] for i in range(3)):
        raise FragmentError("bad_box")
    return tuple(parts)


def _camera(value: str) -> tuple[str, ...]:
    parts = value.split(",")
    mode = parts[0]
    if mode not in ("p", "o") or len(parts) != 11:
        raise FragmentError("bad_camera")
    n = _numbers(parts[1:])
    last = n[9]
    if mode == "p" and not Decimal(1) <= last <= Decimal(179):
        raise FragmentError("bad_camera")
    if mode == "o" and not last > 0:
        raise FragmentError("bad_camera")
    return tuple(parts)


def _page(value: str) -> int:
    if _PAGE.fullmatch(value) is None:
        raise FragmentError("bad_page")
    return int(value)


def _region(value: str) -> tuple[str, ...]:
    parts = value.split(",")
    if len(parts) != 4:
        raise FragmentError("bad_region")
    x0, y0, x1, y1 = _numbers(parts)
    if not all(Decimal(0) <= v <= Decimal(1) for v in (x0, y0, x1, y1)) or not (
        x0 < x1 and y0 < y1
    ):
        raise FragmentError("bad_region")
    return tuple(parts)


def parse_fragment(text: str) -> Fragment:
    """Parse a ``tlf:1`` fragment. Raises ``FragmentError`` and nothing else, for any string."""
    _check_text(text)
    if not text.startswith(_PREFIX):
        raise FragmentError("bad_prefix")
    kind, slash, rest = text[len(_PREFIX) :].partition("/")
    if not slash or kind not in ("m", "d"):
        raise FragmentError("bad_kind")
    head, question, raw = rest.partition("?")
    doc, at, rev = head.partition("@")
    if _RECORD_ID.fullmatch(doc) is None:
        raise FragmentError("bad_doc")
    if not at or (rev != "~" and _RECORD_ID.fullmatch(rev) is None):
        raise FragmentError("bad_rev")
    pairs = _split_params(raw, kind) if question else []
    values = dict(pairs)
    if kind == "m":
        return ModelFragment(
            doc=doc,
            rev=rev,
            scope=_scope(values["s"]) if "s" in values else None,
            elements=_elements(values["e"]) if "e" in values else (),
            box=_box(values["b"]) if "b" in values else None,
            camera=_camera(values["c"]) if "c" in values else None,
        )
    return DrawingFragment(
        doc=doc,
        rev=rev,
        page=_page(values["p"]) if "p" in values else None,
        region=_region(values["r"]) if "r" in values else None,
    )


def _scope(value: str) -> str:
    if _RECORD_ID.fullmatch(value) is None:
        raise FragmentError("bad_id")
    return value


def print_fragment(fragment: Fragment) -> str:
    """The canonical text of a fragment; one that would not parse back raises ``FragmentError``."""
    if isinstance(fragment, ModelFragment):
        out = f"{_PREFIX}m/{fragment.doc}@{fragment.rev}"
        params: list[str] = []
        if fragment.scope is not None:
            params.append(f"s={fragment.scope}")
        if fragment.elements:
            params.append("e=" + ".".join(fragment.elements))
        if fragment.box is not None:
            params.append("b=" + ",".join(fragment.box))
        if fragment.camera is not None:
            params.append("c=" + ",".join(fragment.camera))
    else:
        out = f"{_PREFIX}d/{fragment.doc}@{fragment.rev}"
        params = []
        if fragment.page is not None:
            params.append(f"p={fragment.page}")
        if fragment.region is not None:
            params.append("r=" + ",".join(fragment.region))
    if params:
        out += "?" + "&".join(params)
    parse_fragment(out)
    return out
