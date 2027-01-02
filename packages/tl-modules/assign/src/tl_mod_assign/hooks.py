"""The rules and the projection of the crew (hooks of ``kit.yaml``; ADR-0070 decision 1).

A span runs from ``from_day`` to ``to_day``, its last day, empty while open. "Today" is the site's
calendar day at the server's clock. No command accepts an earlier day and no projection changes a
row for a day before the one it is given, so who was in a crew on a past day never changes. A span
that would cover no day has no row.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any, Final

from sqlalchemy import Connection, text
from tl_core import sitetime
from tl_core.auth.names import actor_for
from tl_core.auth.queries import find_account
from tl_core.kit.hooks import CommandHooks, Ctx, KitHooks, Step
from tl_core.ledger import Event
from tl_core.typed_ids import refuse_id_in

from tl_mod_assign.crew_errors import (
    MSG_ALREADY_IN,
    MSG_FOREMAN_FIRST,
    MSG_FOREMAN_NOT_MEMBER,
    MSG_NAME_TAKEN,
    MSG_NO_ACCOUNT,
    MSG_NOT_IN,
    MSG_PAST,
    MSG_SIZE,
)
from tl_mod_assign.names import (
    CREW,
    CREW_ACTIVE,
    CREW_DISBANDED,
    CREW_DISBANDED_EVENT,
    CREW_FOREMAN_SET,
    CREW_FOREMAN_TABLE,
    CREW_MEMBER_ADDED,
    CREW_MEMBER_ENDED,
    CREW_MEMBER_TABLE,
    CREW_TABLE,
)

MAX_MEMBERS: Final = 50

# a crew names no subject and is at the lowest class, so no viewer filter narrows this
_LIVE_NAMES_SQL = text(
    f"SELECT r.title FROM {CREW_TABLE} t JOIN cur_core_record r ON r.id = t.id "
    "WHERE r.scope = :scope AND r.type = :type AND r.voided = :no "
    "AND COALESCE(r.status, :active) <> :disbanded"
)
#: Members on ``:day`` or any later one.
_FROM_DAY_SQL = text(
    f"SELECT DISTINCT account FROM {CREW_MEMBER_TABLE} "
    "WHERE crew_id = :crew AND (to_day IS NULL OR to_day >= :day)"
)
_COVERS_SQL = text(
    f"SELECT 1 FROM {CREW_MEMBER_TABLE} WHERE crew_id = :crew AND account = :account "
    "AND from_day <= :day AND (to_day IS NULL OR to_day >= :day)"
)
_OPEN_SQL = text(
    f"SELECT 1 FROM {CREW_MEMBER_TABLE} WHERE crew_id = :crew AND account = :account "
    "AND from_day <= :day AND to_day IS NULL"
)
_FOREMAN_AFTER_SQL = text(
    f"SELECT 1 FROM {CREW_FOREMAN_TABLE} WHERE crew_id = :crew AND account = :account "
    "AND (to_day IS NULL OR to_day > :day) LIMIT 1"
)


def _today(ctx: Ctx[Any]) -> str:
    return sitetime.site_day(ctx.conn, ctx.cmd.scope, ctx.now).isoformat()


def _day(ctx: Ctx[Any], given: str | None) -> str:
    """``given``, or today when it is empty; never a day before today or not of the calendar."""
    today = _today(ctx)
    if given is None:
        return today
    try:
        day = date.fromisoformat(given).isoformat()
    except ValueError:
        raise ctx.errors.rule(MSG_PAST) from None
    if day < today:
        raise ctx.errors.rule(MSG_PAST)
    return day


def _person(ctx: Ctx[Any], actor: str) -> str:
    """``actor`` when it is an active person account written ``user:<name>``."""
    name = actor.removeprefix("user:") if actor.startswith("user:") else ""
    account = find_account(ctx.conn, username=name) if name else None
    if (
        account is None
        or account.status != "active"
        or account.kind != "person"
        or actor_for(account.kind, account.username) != actor
    ):
        raise ctx.errors.rule(MSG_NO_ACCOUNT)
    return actor


def _has(ctx: Ctx[Any], sql: Any, account: str, day: str) -> bool:
    asked = {"crew": ctx.on.id, "account": account, "day": day}
    return ctx.conn.execute(sql, asked).first() is not None


def _same(name: str) -> str:
    """What two names are compared by: the case and the spacing of a name do not count."""
    return " ".join(name.split()).casefold()


def _form(ctx: Ctx[Any]) -> Step:
    cmd = ctx.cmd
    refuse_id_in("name", cmd.name)  # copied into an assignment's title
    asked = {"scope": cmd.scope, "type": CREW, "no": False}
    asked |= {"active": CREW_ACTIVE, "disbanded": CREW_DISBANDED}
    live = ctx.conn.execute(_LIVE_NAMES_SQL, asked).scalars()
    if _same(cmd.name) in {_same(str(title or "")) for title in live}:
        raise ctx.errors.rule(MSG_NAME_TAKEN)
    day = _day(ctx, cmd.from_day)
    listed = (part.strip() for part in re.split(r"[,\n]", cmd.members))
    members = list(dict.fromkeys(part for part in listed if part))
    if not 1 <= len(members) <= MAX_MEMBERS:
        raise ctx.errors.rule(MSG_SIZE)
    for member in members:
        _person(ctx, member)
    foreman = _person(ctx, cmd.foreman.strip())
    if foreman not in members:
        raise ctx.errors.rule(MSG_FOREMAN_NOT_MEMBER)
    added = tuple((CREW_MEMBER_ADDED, {"account_id": m, "from_day": day}) for m in members)
    leads = (CREW_FOREMAN_SET, {"account_id": foreman, "from_day": day})
    return Step(values={"from_day": day}, more_events=(*added, leads))


def _add(ctx: Ctx[Any]) -> Step:
    day = _day(ctx, ctx.cmd.from_day)
    member = _person(ctx, ctx.cmd.member)
    asked = {"crew": ctx.on.id, "day": day}
    there = set(ctx.conn.execute(_FROM_DAY_SQL, asked).scalars())
    if member in there:
        raise ctx.errors.rule(MSG_ALREADY_IN)
    if len(there) >= MAX_MEMBERS:
        raise ctx.errors.rule(MSG_SIZE)
    return Step(values={"account_id": member, "from_day": day})


def _end(ctx: Ctx[Any]) -> Step:
    # no account check: a person whose account was since closed can still be taken out
    day = _day(ctx, ctx.cmd.to_day)
    member = ctx.cmd.member
    if not _has(ctx, _COVERS_SQL, member, day):
        raise ctx.errors.rule(MSG_NOT_IN)
    if _has(ctx, _FOREMAN_AFTER_SQL, member, day):
        raise ctx.errors.rule(MSG_FOREMAN_FIRST)
    return Step(values={"account_id": member, "to_day": day})


def _foreman(ctx: Ctx[Any]) -> Step:
    day = _day(ctx, ctx.cmd.from_day)
    member = _person(ctx, ctx.cmd.member)
    if not _has(ctx, _OPEN_SQL, member, day):
        raise ctx.errors.rule(MSG_FOREMAN_NOT_MEMBER)
    return Step(values={"account_id": member, "from_day": day})


def _disband(ctx: Ctx[Any]) -> Step:
    # assignments are never looked at: a refusal would tell of hidden ones
    return Step(values={"to_day": _today(ctx)})


# --- projection -----------------------------------------------------------------------------------

_SEQ_SQL = text(f"UPDATE {CREW_TABLE} SET last_seq = :seq WHERE id = :crew")


def _insert(conn: Connection, table: str, event: Event) -> None:
    conn.execute(
        text(f"INSERT INTO {table} (crew_id, account, from_day) VALUES (:crew, :account, :day)"),
        {
            "crew": event.stream_id,
            "account": event.payload["account_id"],
            "day": event.payload["from_day"],
        },
    )


def _member_added(conn: Connection, event: Event) -> None:
    _insert(conn, CREW_MEMBER_TABLE, event)
    conn.execute(_SEQ_SQL, {"seq": event.seq, "crew": event.stream_id})


def _member_ended(conn: Connection, event: Event) -> None:
    conn.execute(
        text(
            f"UPDATE {CREW_MEMBER_TABLE} SET to_day = :day WHERE crew_id = :crew "
            "AND account = :account AND from_day <= :day AND (to_day IS NULL OR to_day >= :day)"
        ),
        {
            "crew": event.stream_id,
            "account": event.payload["account_id"],
            "day": event.payload["to_day"],
        },
    )
    conn.execute(_SEQ_SQL, {"seq": event.seq, "crew": event.stream_id})


def _foreman_set(conn: Connection, event: Event) -> None:
    """Drop the spans that start on or after the day, end the earlier one the day before."""
    day = str(event.payload["from_day"])
    before = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
    asked = {"crew": event.stream_id, "day": day, "before": before}
    conn.execute(
        text(f"DELETE FROM {CREW_FOREMAN_TABLE} WHERE crew_id = :crew AND from_day >= :day"), asked
    )
    conn.execute(
        text(
            f"UPDATE {CREW_FOREMAN_TABLE} SET to_day = :before WHERE crew_id = :crew "
            "AND (to_day IS NULL OR to_day >= :day)"
        ),
        asked,
    )
    _insert(conn, CREW_FOREMAN_TABLE, event)
    conn.execute(_SEQ_SQL, {"seq": event.seq, "crew": event.stream_id})


def _disbanded(conn: Connection, event: Event) -> None:
    asked = {"crew": event.stream_id, "day": event.payload["to_day"]}
    for table in (CREW_MEMBER_TABLE, CREW_FOREMAN_TABLE):
        conn.execute(text(f"DELETE FROM {table} WHERE crew_id = :crew AND from_day > :day"), asked)
        conn.execute(
            text(
                f"UPDATE {table} SET to_day = :day WHERE crew_id = :crew "
                "AND (to_day IS NULL OR to_day > :day)"
            ),
            asked,
        )
    conn.execute(_SEQ_SQL, {"seq": event.seq, "crew": event.stream_id})


HOOKS = KitHooks(
    commands={
        "FormCrew": CommandHooks(prepare=_form),
        "AddCrewMember": CommandHooks(prepare=_add),
        "EndCrewMember": CommandHooks(prepare=_end),
        "SetForeman": CommandHooks(prepare=_foreman),
        "DisbandCrew": CommandHooks(prepare=_disband),
    },
    events={
        CREW_MEMBER_ADDED: _member_added,
        CREW_MEMBER_ENDED: _member_ended,
        CREW_FOREMAN_SET: _foreman_set,
        CREW_DISBANDED_EVENT: _disbanded,
    },
)
