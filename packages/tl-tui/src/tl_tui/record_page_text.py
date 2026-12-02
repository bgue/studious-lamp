"""The words of a record page, as pure functions (P2-UX1-U3a). No ``textual``.

A record page is one record on one screen: the breadcrumb, the page (identity line first, the state
line, sections), the action bar, the key bar and the status line. This module holds the text of
the bar lines and the one not-found text; ``widgets.record_page.RecordPage`` is the screen.

The action bar names only what the detail read offered. A key that is not offered is absent, never
shown greyed with a reason. An offer the screen has no form for is named after ``CLI:`` (the
person is told it exists, never left to guess); nothing the server offers is dropped silently.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Final

from tl_core.actions import ActionOffer

from tl_tui.details import DetailRow
from tl_tui.log_text import SEPARATOR, breadcrumb_text, key_label

#: The one text for a record that cannot be read: missing, hidden from the viewer, or not reachable.
#: Every record page shows exactly this (and nothing else that names the record) for a not-found.
NOT_READ: Final = "This record could not be read."
#: The keys the base owns; an action may not take one (``p`` is kept for the panel fold, U5).
RESERVED_KEYS: Final[frozenset[str]] = frozenset({"f5", "escape", "p"})
CLI_PREFIX: Final = "CLI: "
BAR_GAP: Final = "   "
KEYS_GAP: Final = "  "
RELOAD_ENTRY: Final = "F5 reload"
BACK_ENTRY: Final = "Esc back"


def crumb(project: str, noun: str, number: str | None, title: str | None, width: int) -> str:
    """``Harbour › Punch › PL-0042: Handrail loose``; without a number ``Harbour › Punch``.

    Reuses the logs' breadcrumb (the number is never cut, the title is shortened to fit)."""
    return breadcrumb_text(project, noun, number, title, width)


def crumb_head(project: str, noun: str) -> str:
    return f"{project}{SEPARATOR}{noun}"


def bound_offers(
    offers: Sequence[ActionOffer], keys: Mapping[str, str]
) -> tuple[list[tuple[str, ActionOffer]], list[ActionOffer]]:
    """Split ``offers`` (server order) into ``(key, offer)`` for the commands this screen can run
    and the offers it has no key for."""
    bound = [(keys[o.command], o) for o in offers if o.command in keys]
    unbound = [o for o in offers if o.command not in keys]
    return bound, unbound


def action_bar(offers: Sequence[ActionOffer], keys: Mapping[str, str]) -> str:
    """``c Clear   v Verify   CLI: Edit, Void``; ``""`` when nothing is offered."""
    bound, unbound = bound_offers(offers, keys)
    cells = [f"{key_label(key)} {offer.label}" for key, offer in bound]
    if unbound:
        cells.append(CLI_PREFIX + ", ".join(offer.label for offer in unbound))
    return BAR_GAP.join(cells)


def key_bar(*extra: str) -> str:
    """``F5 reload  Esc back``: the keys every record page has (``extra`` goes before them)."""
    return KEYS_GAP.join([*extra, RELOAD_ENTRY, BACK_ENTRY])


def nav_cells(nav: Mapping[str, str], offered: Iterable[str]) -> list[str]:
    """``r Readiness`` for each navigation key in ``offered``, in the screen's order."""
    taken = set(offered)
    return [f"{key_label(key)} {label}" for key, label in nav.items() if key in taken]


def check_keys(keys: Mapping[str, str], nav: Mapping[str, str] | None = None) -> None:
    """Raise ``ValueError`` when two commands or navigation keys share a key or one takes a key
    the base reserves. ``nav`` is the plain navigation keys (key to label) beside the commands."""
    seen: dict[str, str] = {}
    named = [*keys.items(), *((f"navigation {label}", key) for key, label in (nav or {}).items())]
    for name, key in named:
        if key in RESERVED_KEYS:
            raise ValueError(f"{name}: key {key!r} is reserved by the record page")
        if key in seen:
            raise ValueError(f"{name} and {seen[key]} share the key {key!r}")
        seen[key] = name


def collapse_empty(rows: Iterable[DetailRow], notes: Mapping[str, str]) -> list[DetailRow]:
    """Each section named in ``notes`` whose shown values are all ``—`` becomes one note line.

    A section of only dashes says nothing; one sentence says what is missing. Technical rows do not
    count and stay (they show only in technical mode). Sections not named in ``notes`` and
    sections with any value stay as they are, in order."""
    rows = list(rows)
    empty = {
        name
        for name in notes
        if (mine := [r for r in rows if r.section == name and not r.technical])
        and all(r.value == "—" for r in mine)
    }
    out: list[DetailRow] = []
    done: set[str] = set()
    for row in rows:
        if row.section not in empty or row.technical:
            out.append(row)
        elif row.section not in done:
            done.add(row.section)
            out.append(DetailRow("", notes[row.section], section=row.section))
    return out
