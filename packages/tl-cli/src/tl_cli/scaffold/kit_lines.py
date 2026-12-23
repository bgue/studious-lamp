"""The lines a kit module adds to the lists a person reviews (ADR-0046, "What does not change").

``tl new module --kit`` prints them and ``tl_testkit.kit.conformance.review_lines`` asks for them,
so both speak through these functions. A line reads ``<file>: <the line to add>``.
"""

from __future__ import annotations

from collections.abc import Collection

ACCESS_WORDS = "schema/settings/access-words.yaml"
EXCLUSIONS = "tests/tools/proposable_exclusions.toml"
NUMBERING = "schema/fixtures/numbering/patterns.yaml"
SUBJECT_LINKS = "packages/tl-core/src/tl_core/confidentiality.py"
FEED_CARDS = "packages/tl-core/src/tl_core/feed/cards.py"
#: Last part of a fine word that reads like a controller's decision.
_CONTROLLER = frozenset({"approve", "cancel", "close", "reject", "verify", "void"})


def table_word_for(word: str) -> str:
    """The table word suggested for ``word``; the person who adds the line decides."""
    last = word.rsplit(".", 1)[-1]
    if last == "view":
        return "read"
    return "controller" if last in _CONTROLLER else "user"


def word_line(word: str) -> str:
    return f"{ACCESS_WORDS}:   {word}: {table_word_for(word)}"


def exclusion_line(command: str) -> str:
    return f'{EXCLUSIONS}: {command} = "person acts directly"'


def type_code(name: str, taken: Collection[str]) -> str:
    """The first three letters of ``name``, made longer until no pattern has them."""
    letters = "".join(c for c in name.upper() if "A" <= c <= "Z")
    for size in range(3, len(letters) + 1):
        if letters[:size] not in taken:
            return letters[:size]
    code = letters + "X"
    while code in taken:
        code += "X"
    return code


def numbering_line(record_type: str, code: str) -> str:
    """One pattern in YAML flow form. It goes above the last row of the file."""
    return (
        f'{NUMBERING}:   - {{id: {record_type}, record_type: {record_type}, scope: "project:*", '
        f'template: "{{project}}-{{type}}-{{seq:4}}", type_code: {code}, gap_free: true}}'
    )


def subject_line(record_type: str, table: str, column: str) -> str:
    return f'{SUBJECT_LINKS}:     ("{record_type}", "{table}", "id", "{column}"),'


def feed_line(event_type: str) -> str:
    """A member of ``POLICY_EVENT_TYPES``."""
    return f'{FEED_CARDS}:         "{event_type}",'
