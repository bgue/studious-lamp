"""Who a distribution is for (ADR-0080 decision 2): the entries, their grammar and their meaning.

An audience is a list of at most ``MAX_AUDIENCE`` entries, each ``role:<module role>``,
``word:<access word>`` or ``account:<username>``. It is stored as typed and resolved at read time
(``resolve_audience``): the people it names are never copied into an event or a row, so a person who
is given a role tomorrow is asked for the form tomorrow, and one who leaves is not.

``role:<r>`` is the holders of module role ``r`` on ``forms`` in the distribution's project, by
explicit grant or by derivation from their account roles (``module_roles.effective_roles``);
``word:<w>`` the holders of access word ``w`` through the same role table; ``account:<u>`` that one
active person. An agent is never in an audience.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Sequence
from typing import Final

from sqlalchemy import Connection
from tl_core.auth.access_words import AccessWordError
from tl_core.auth.module_roles import (
    PLATFORM_WORDS,
    Holder,
    effective_roles,
    load_role_table,
    normalise_word,
)
from tl_core.auth.names import username_key
from tl_core.auth.queries import actor_of, find_account, list_accounts
from tl_core.auth.types import AccountView

from tl_mod_forms import MODULE

MAX_AUDIENCE: Final = 20
#: The most entries a command body may carry before the handler counts them (a bound on work).
MAX_AUDIENCE_BODY: Final = 100
_ENTRY: Final = re.compile(r"^(role|word|account):([A-Za-z0-9_.-]{1,64})$")


def parse_entry(entry: str) -> tuple[str, str] | None:
    """``(kind, value)`` of an entry in the grammar, else ``None``."""
    found = _ENTRY.fullmatch(entry)
    return None if found is None else (found.group(1), found.group(2))


def entry_known(conn: Connection, kind: str, value: str) -> bool:
    """Whether the role, word or account an entry names exists. An unknown and an inactive account
    are the same answer, and so are an agent account and no account."""
    if kind == "role":
        return value in load_role_table().roles
    if kind == "word":
        if value in PLATFORM_WORDS:
            return False
        try:
            normalise_word(value)
        except AccessWordError:
            return False
        return True
    found = find_account(conn, username=value)
    return found is not None and found.status == "active" and found.kind == "person"


def _holds(entry: tuple[str, str], roles: frozenset[str], words: frozenset[str]) -> bool:
    kind, value = entry
    if kind == "role":
        return value in roles
    try:
        return normalise_word(value) in words
    except AccessWordError:
        return False


def resolve_audience(
    conn: Connection,
    entries: Iterable[str],
    scope: str = "company",
    *,
    only: Collection[str] | None = None,
    accounts: Sequence[AccountView] | None = None,
) -> set[str]:
    """The usernames the entries name in ``scope`` (a project scope), active people only.

    ``only`` narrows the candidates to those usernames (my forms asks about one person, not all).
    ``accounts`` is the account list when the caller already read it (one read per request, not one
    per distribution); ``None`` reads it here. An entry outside the grammar names no one."""
    parsed = [p for p in (parse_entry(e) for e in entries) if p is not None]
    if not parsed:
        return set()
    wanted = None if only is None else set(only)
    named = {username_key(v) for k, v in parsed if k == "account"}
    found: set[str] = set()
    for view in list_accounts(conn) if accounts is None else accounts:
        if view.status != "active" or view.kind != "person":
            continue
        if wanted is not None and view.username not in wanted:
            continue
        if view.username in found:
            continue
        if view.username in named:
            found.add(view.username)
            continue
        roles_in = [p for p in parsed if p[0] != "account"]
        if not roles_in:
            continue
        holder = Holder(
            actor=actor_of(view),
            kind=view.kind,
            account_id=view.account_id,
            account_roles=tuple(view.roles),
        )
        held = effective_roles(conn, holder, scope=scope, module=MODULE)
        if any(_holds(p, held.roles, held.words) for p in roles_in):
            found.add(view.username)
    return found
