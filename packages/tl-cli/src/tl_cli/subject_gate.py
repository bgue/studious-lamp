"""``require_current_subjects``: a command that sends what a reader may see, or stores it for a
worker to send, does not run while the stored record subjects are stale (ADR-0041).

The check itself is ``tl_api.startup.check_record_subjects``; this is how a ``tl`` command asks
for it on its own ledger.
"""

from __future__ import annotations

from pathlib import Path

import typer
from tl_adapters.db import DbTarget, is_postgres, open_uow


def require_current_subjects(db: DbTarget) -> None:
    """``error: ...`` and exit 1 when the check refuses. A missing ledger file is left to the
    command, which says so (opening it here would create it)."""
    if not is_postgres(db) and not Path(db).exists():
        return
    # imported here for start time
    from tl_api.startup import StartupRefused, check_record_subjects

    try:
        with open_uow(db, readonly=True) as uow:
            check_record_subjects(uow.conn())
    except StartupRefused as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(code=1) from None
