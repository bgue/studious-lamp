"""Plain words for stored values, the technical-details toggle, and the leak finder (P1-UX-T00).

Every screen turns stored values into text through these functions, so no screen keeps its own
label table. Nothing here talks to a client; the labels come in as a ``Labels`` value.
``find_technical`` only reports technical tokens; it never edits text.
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from tl_schema.forms import FieldMeta, PsetGroupMeta

from tl_tui.text import EMPTY, format_value, unit_label

REFUSAL = "Technical details are for admins"

_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")

# The leak-finder patterns. Each is a named constant with one test; the walking test (T11) greps
# this list, so a new pattern is added here and in TECHNICAL_PATTERNS.
ULID_PATTERN = re.compile(r"(?<![0-9A-Za-z])[0-9A-HJKMNP-TV-Z]{26}(?![0-9A-Za-z])")
DIGEST_PATTERN = re.compile(r"(?<![0-9A-Za-z])[0-9a-f]{64}(?![0-9A-Za-z])")
SHORT_HASH_PATTERN = re.compile(r"#[0-9a-f]{4}…[0-9a-f]{2}(?![0-9A-Za-z])")
PACKAGE_PATTERN = re.compile(r"(?<![\w.@-])[A-Za-z][\w.-]*@\d+\.\d+\.\d+(?![\w]|\.\d)")
SERVICE_PATTERN = re.compile(r"(?<!\w)svc:\w+(?:[-.]\w+)*")
USER_PATTERN = re.compile(r"(?<!\w)user:\w+(?:[-.]\w+)*")
REQUIRED_RULE_PATTERN = re.compile(r"(?<!\w)required@\w[\w/]*")
SHA256_PATTERN = re.compile(r"(?<!\w)sha256:\w+")
CALENDAR_ID_PATTERN = re.compile(r"(?<!\w)cal:[\w.-]+|(?<!\w)calendar C-[\w-]+")
CALENDAR_VERSION_PATTERN = re.compile(r"(?<![\w@])@v\d+(?!\w)")
# The code@version form clock text writes (calendars.py: Calendar.ref), for example P123-default@1.
# The lookbehind keeps the tail of a package name (co.acme.engineering@3.2.0) from matching here.
CALENDAR_REF_PATTERN = re.compile(r"(?<![A-Za-z0-9_.@-])[A-Za-z0-9][A-Za-z0-9_-]*@\d+(\.\d+)*\b")
_PSET_PATH = re.compile(r"(?<![\w.])psets\.(\w+(?:\.\w+)?)\.(\w+)(?![\w])")
DOMAIN_KEY_PATTERN = re.compile(r"(?<![\w/])([a-z][a-z0-9_]*)/([a-z][a-z0-9_]*)(?![\w/])")

# Patterns that match on their own. DOMAIN_KEY_PATTERN needs a Labels value and is checked apart.
TECHNICAL_PATTERNS: tuple[re.Pattern[str], ...] = (
    ULID_PATTERN,
    DIGEST_PATTERN,
    SHORT_HASH_PATTERN,
    PACKAGE_PATTERN,
    SERVICE_PATTERN,
    USER_PATTERN,
    REQUIRED_RULE_PATTERN,
    SHA256_PATTERN,
    CALENDAR_ID_PATTERN,
    CALENDAR_VERSION_PATTERN,
    CALENDAR_REF_PATTERN,
)


def key_hits(text: str, keys: Sequence[str]) -> list[str]:
    """Every schema key in ``text`` as a whole dotted name (not inside a longer name).

    ``keys`` come from ``labels_load.schema_keys``; ``core.Record`` matches, ``xcore.Record`` and
    ``core.Records`` do not.
    """
    found: dict[str, None] = {}
    for key in keys:
        if re.search(rf"(?<![\w.]){re.escape(key)}(?![\w])", text):
            found[key] = None
    return list(found)


@dataclass(frozen=True)
class Labels:
    """The human labels a screen needs, loaded once by the caller. Empty means no label known."""

    type_titles: Mapping[str, str] = dataclasses.field(default_factory=dict)
    code_labels: Mapping[str, Mapping[str, str]] = dataclasses.field(default_factory=dict)
    domains: Mapping[str, str] = dataclasses.field(default_factory=dict)
    subtypes: Mapping[tuple[str, str], str] = dataclasses.field(default_factory=dict)
    services: Mapping[str, str] = dataclasses.field(default_factory=dict)
    #: Actor id (``user:mreyes``) to the person's name, from the reads the viewer already has.
    people: Mapping[str, str] = dataclasses.field(default_factory=dict)
    #: The signed-in person (id and name, from the session): always shown by their own name.
    self_id: str = ""
    self_name: str = ""

    def with_people(
        self, people: Mapping[str, str], *, self_id: str | None = None, self_name: str | None = None
    ) -> Labels:
        """These labels with ``people`` added (a later source wins) and, if given, the signed-in
        person. The one seam a people source feeds (an account list now, project members later)."""
        return dataclasses.replace(
            self,
            people={**self.people, **people},
            self_id=self.self_id if self_id is None else self_id,
            self_name=self.self_name if self_name is None else self_name,
        )


def humanize(name: str) -> str:
    """``ControlValve`` becomes ``Control valve``; ``engineering.Tag`` becomes ``Tag``."""
    base = name.rsplit(".", 1)[-1].replace("_", " ")
    words: list[str] = []
    for part in base.split():
        for piece in _CAMEL_BOUNDARY.sub(" ", part).split():
            words.append(piece if piece.isupper() and len(piece) > 1 else piece.lower())
    if not words:
        return ""
    words[0] = words[0][0].upper() + words[0][1:]
    return " ".join(words)


def type_label(labels: Labels, record_type: str) -> str:
    """The record type's title, else its humanized name."""
    title = labels.type_titles.get(record_type)
    return title if title else humanize(record_type)


def code_label(labels: Labels, list_name: str, code: str | None) -> str:
    """The code's label, else the code itself, else a dash when there is no code."""
    if not code:
        return EMPTY
    return labels.code_labels.get(list_name, {}).get(code) or code


def plain_keys(text: str, labels: Labels) -> str:
    """Free text from a service with its schema keys in words.

    A record-type key becomes the type's label (``core.Record`` -> ``Record``) and a property path
    becomes its set and property (``psets.valve_data.size_in`` -> ``Valve data: size in``). Text
    that holds no key comes back as it was; ``key_hits`` finds what is left.
    """
    if labels.type_titles:
        names = sorted(labels.type_titles, key=lambda name: (-len(name), name))
        keys = re.compile(r"(?<![\w.])(" + "|".join(re.escape(name) for name in names) + r")(?!\w)")
        text = keys.sub(lambda found: type_label(labels, found.group(1)), text)

    def path(found: re.Match[str]) -> str:
        return f"{humanize(found.group(1))}: {humanize(found.group(2)).lower()}"

    return _PSET_PATH.sub(path, text)


def domain_label(labels: Labels, domain: str | None, subtype: str | None = None) -> str:
    """The subtype's label (``Letter``), else the domain's label; the internal key never shows."""
    if not domain:
        return EMPTY
    if subtype:
        return labels.subtypes.get((domain, subtype)) or humanize(subtype)
    return labels.domains.get(domain) or humanize(domain)


#: The short name of a kind of item for a list (the long name belongs in the panel), by subtype.
SHORT_SUBTYPES: dict[str, str] = {
    "rfi": "RFI",
    "tq": "TQ",
    "deviation": "Deviation",
    "letter": "Letter",
    "memo": "Memo",
    "minutes": "Minutes",
    "notification": "Notice",
    "transmittal": "Transmittal",
    "review_return": "Return",
    "submittal": "Submittal",
    "early_warning": "Notice",
    "change_notice": "Notice",
    "claim_notice": "Notice",
    "detailed_claim": "Claim",
    "site_instruction": "Instruction",
    "quotation": "Quotation",
}
#: The commercial register lists notices of one domain, so its kind column tells them apart.
SHORT_COMMERCIAL: dict[str, str] = {
    "early_warning": "Early warning",
    "change_notice": "Change notice",
    "claim_notice": "Claim notice",
    "detailed_claim": "Detailed claim",
    "site_instruction": "Instruction",
    "quotation": "Quotation",
}
UNTRIAGED = "Untriaged"


def category_label(
    labels: Labels, domain: str | None, subtype: str | None = None, medium: str | None = None
) -> str:
    """The short category of an item for a list: ``RFI``, ``Letter``, ``Notice``, ``Transmittal``.
    An item with no domain yet reads as its medium in words (``Email``), else ``Untriaged``; a
    subtype the table does not know reads as its label."""
    if not domain:
        return humanize(medium) if medium and humanize(medium) else UNTRIAGED
    if subtype and subtype in SHORT_SUBTYPES:
        return SHORT_SUBTYPES[subtype]
    return domain_label(labels, domain, subtype)


#: What a person reads as when the viewer's source does not name them: the same word for a person
#: who is hidden and one who does not exist.
SOMEONE = "someone"
#: The signed-in person's own name when no source gave one.
YOURSELF = "you"


def actor_label(labels: Labels, actor: str, *, technical: bool = False) -> str:
    """A service by its label, a person by name, the signed-in person by their own name.

    A person the labels cannot name is ``someone``, never a username; an unknown service is
    ``a service``. Technical mode returns the id.
    """
    if technical:
        return actor
    if actor.startswith(("svc:", "agent:")):
        return labels.services.get(actor) or "a service"
    if actor.startswith("user:"):
        if actor == labels.self_id:
            return labels.self_name or labels.people.get(actor) or YOURSELF
        return labels.people.get(actor) or SOMEONE
    return actor


def _or_list(words: list[str]) -> str:
    if len(words) <= 1:
        return "".join(words)
    return ", ".join(words[:-1]) + " or " + words[-1]


def rule_phrase(field: FieldMeta) -> str:
    """The enforcement in words: ``required at Design or Installed``, ``advisory``, ``locked``."""
    text = field.enforcement or "optional"
    if field.required_in_states:
        text += " at " + _or_list(list(field.required_in_states))
    if field.readonly:
        text += " (read-only)"
    return text


def pset_label(group: PsetGroupMeta) -> str:
    """The pset group's label; never its package or version."""
    return group.label or humanize(group.name)


#: The wording of a record type's offline class in technical mode (offline-classes spec 5.6).
OFFLINE_WORDS: Final[Mapping[str, str]] = {
    "full": "Full: created and edited offline",
    "draft_only": "Draft only: drafted offline, issued online",
    "none": "None: online only",
}


def offline_words(offline: str) -> str:
    """The wording of an offline class; a class the table does not name reads as itself."""
    return OFFLINE_WORDS.get(offline, offline)


def quantity(value: Any, unit: str | None) -> str:
    """The value with its unit label, for example ``2.5 in``; a dash when there is no value."""
    text = format_value(value)
    if text == EMPTY:
        return EMPTY
    label = unit_label(unit)
    return f"{text} {label}" if label else text


class DisplayMode:
    """Whether technical details show on one app. Off by default, per viewer, not remembered."""

    technical: bool = False

    def toggle(self, *, is_admin: bool) -> str:
        """Switch the mode for an admin and return ``""``; a plain user gets the refusal line."""
        if not is_admin:
            return REFUSAL
        self.technical = not self.technical
        return ""


def mode_of(widget_or_app: object) -> DisplayMode:
    """The app's ``display_mode`` when it has one, else a plain-mode default.

    The attribute is ``display_mode``, not ``display``: Textual's App and Widget own ``display``.
    """
    mode = getattr(widget_or_app, "display_mode", None)
    if isinstance(mode, DisplayMode):
        return mode
    return DisplayMode()


def find_technical(text: str, labels: Labels | None = None) -> list[str]:
    """Every technical token in ``text``, in order. Domain keys count only when labels are given."""
    hits: list[tuple[int, str]] = []
    for pattern in TECHNICAL_PATTERNS:
        hits.extend((match.start(), match.group(0)) for match in pattern.finditer(text))
    if labels is not None:
        for match in DOMAIN_KEY_PATTERN.finditer(text):
            if match.group(1) in labels.domains:
                hits.append((match.start(), match.group(0)))
        bare = text.strip()
        if bare and bare in {actor.partition(":")[2] for actor in labels.people}:
            hits.append((text.index(bare), bare))  # a username standing alone in a cell
    # Two patterns can match the same span (foo@1.2.3 is both a package and a calendar ref).
    return [token for _, token in sorted(set(hits))]
