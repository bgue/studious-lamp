"""Checks a serving process makes before it starts (ADR-0008 decision 4, ADR-0009 section 9,
ADR-0041)."""

from __future__ import annotations

import logging
from collections.abc import Mapping

from sqlalchemy import Connection, inspect
from sqlalchemy.exc import OperationalError, ProgrammingError, SQLAlchemyError
from tl_core.auth.env import current_env, demo_allowed
from tl_core.auth.queries import demo_account_enabled
from tl_core.auth.seed import DEMO_WARNING
from tl_core.projection.subject import TABLE, records_left_out, subject_drift

from tl_api.backend import Backend
from tl_api.settings import is_loopback

log = logging.getLogger("tl_api")


class StartupRefused(Exception):
    """The server must not start in this state; the message says how to fix it."""


def check_demo_account(
    backend: Backend, *, host: str, env: Mapping[str, str] | None = None
) -> bool:
    """Refuse to start while an enabled ``demo`` account is unsafe here; warn while it is not.

    * ``TL_ENV`` is not dev, demo or test: refuse, even on loopback (a reverse proxy makes loopback
      public). The account would not authenticate anyway, but a server that carries it is a mistake
      worth stopping on.
    * the bind address is not loopback: refuse.
    * otherwise log the warning. Returns whether the account exists and is enabled.
    """
    try:
        with backend(True) as uow:
            enabled = demo_account_enabled(uow.conn())
    except (OperationalError, ProgrammingError) as exc:
        raise StartupRefused(
            "the ledger has no account tables yet: run `uv run tl init` (it is safe to repeat)"
        ) from exc
    if not enabled:
        return False
    name = current_env(env)
    if not demo_allowed(name):
        raise StartupRefused(
            f"the demo account is enabled but TL_ENV is {name or 'unset'!r}: disable it with "
            "`tl admin user disable demo` (after creating a real admin with `tl admin bootstrap`)"
        )
    if not is_loopback(host):
        raise StartupRefused(
            f"refusing to bind {host!r} while the demo account (demo/demo) is enabled: disable it "
            "with `tl admin user disable demo`, or bind 127.0.0.1"
        )
    log.warning(DEMO_WARNING)
    return True


_FULL = "`tl --db TARGET projections rebuild`"
_UPGRADE = f"run `tl --db TARGET init`, then {_FULL}, then start again"


def check_record_subjects(conn: Connection) -> None:
    """Refuse to start while ``cur_core_subject`` differs from the modules' columns (ADR-0041):
    a stale table hides records that should be readable, or shows records that should not be.

    ``conn`` is in a read transaction. Let the refusal leave the transaction block: after a failed
    statement the transaction can only be rolled back. Call it once, when a process that serves
    readers or judges what they may see starts; never per request. The refusal gives a count and no
    record id or title. Records of modules that are not installed are a warning only.
    """
    try:
        found = inspect(conn)
        if not all(found.has_table(name) for name in ("cur_core_record", TABLE)):
            raise StartupRefused(f"the ledger lacks a table this release reads: {_UPGRADE}")
        drift = subject_drift(conn)
        left_out = records_left_out(conn)
    except SQLAlchemyError as exc:
        raise StartupRefused(
            f"the stored record subjects could not be checked ({type(exc).__name__}): {_UPGRADE}"
        ) from exc
    if drift:
        # a row with a reason is one that a rebuild of this table alone cannot repair
        full = any(one.reason for one in drift)
        command = _FULL if full else "`tl --db TARGET projections rebuild --only core_subject`"
        raise StartupRefused(
            f"{len(drift)} records differ between cur_core_subject and the modules' columns: "
            f"run {command}, then start again"
        )
    if left_out:
        log.warning(
            "%d records belong to modules that are not installed: they are hidden from everyone",
            left_out,
        )
