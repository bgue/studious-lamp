"""`tl file sweep-held`: remove held uploads past 24 hours, with their bytes (P2-VP2-T22).

The command function is registered by `file.py`. It sweeps every account's expired rows in one
unit of work and prints the count. Nothing in the server runs this sweep; see the runbook
`docs/runbooks/web-uploads.md` section 5.
"""

from __future__ import annotations

import typer
from tl_adapters.db import DbTarget, open_uow
from tl_adapters.objectstore import make_object_store
from tl_core.files.uploads import PendingUploads


def sweep_held(ctx: typer.Context) -> None:
    """Remove held uploads older than 24 hours with their bytes. Run it hourly."""
    db: DbTarget = ctx.obj
    try:
        store = make_object_store()
    except ValueError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(code=1) from None
    with open_uow(db) as uow:
        swept = PendingUploads(store).sweep(uow)
    typer.echo(f"swept {swept}")
