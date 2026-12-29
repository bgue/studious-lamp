"""The `tl ledger` group: check the ledger itself (brief 24.5, "tampering suspicion").

`tl ledger verify` recomputes every event hash from the stored fields and checks each scope's
hash chain, with no archive, and then that the stored subject of each record (ADR-0041) is the one
its module keeps. To compare with an archive too, use `tl archive verify --db TARGET
--deep`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from sqlalchemy import inspect
from sqlalchemy.exc import SQLAlchemyError
from tl_adapters.db import DbTarget, display_target, is_postgres, make_engine, make_ledger, read_tx
from tl_core.archive import verify_ledger
from tl_core.projection.subject import records_left_out, subject_drift, version_drift

app = typer.Typer(help="Check the ledger itself.", no_args_is_help=True)

_SHOWN = 20


def check_subjects(target: DbTarget) -> None:
    """Print how many stored subjects differ from the modules' columns, with at most ``_SHOWN``
    record ids and types, and the same for records whose envelope version is not the ledger's;
    exit 1 when there is any. An operator's check: no viewer filter, so
    ids and types only."""
    engine = make_engine(target)
    try:
        with read_tx(engine) as conn:
            records, subjects = (
                inspect(conn).has_table(name) for name in ("cur_core_record", "cur_core_subject")
            )
            if not records and not subjects:  # a ledger of events only: nothing to compare
                typer.echo("subject check: skipped (no projections)", err=True)
                return
            if not records:
                typer.echo(
                    "error: cur_core_subject is there but cur_core_record is missing: run "
                    "`tl init`, then `tl projections rebuild`",
                    err=True,
                )
                raise typer.Exit(code=1)
            drift = subject_drift(conn)
            left_out = records_left_out(conn)
            behind = version_drift(conn)
    except SQLAlchemyError as exc:
        typer.echo(
            f"error: the subject check could not run ({type(exc).__name__}): after an upgrade run "
            "`tl init`, then `tl projections rebuild`",
            err=True,
        )
        raise typer.Exit(code=1) from exc
    finally:
        engine.dispose()
    # On stderr: a command's own lines on stdout stay what scripts read.
    typer.echo(f"subject check: {len(drift)} records differ", err=True)
    if left_out:
        typer.echo(f"subject check: {left_out} records of absent modules left out", err=True)
    for one in drift[:_SHOWN]:
        line = f"subject drift: {one.record_id} {one.record_type or '(no record)'}"
        typer.echo(f"{line}: {one.reason}" if one.reason else line, err=True)
    if behind:
        typer.echo(
            f"version check: {len(behind)} records differ from the ledger: run "
            "`tl projections rebuild` (every projector)",
            err=True,
        )
    for gone in behind[:_SHOWN]:
        line = f"version drift: {gone.record_id} {gone.record_type}"
        typer.echo(f"{line}: {gone.stored}, ledger {gone.ledger}", err=True)
    if drift or behind:
        raise typer.Exit(code=1)


@app.command("verify")
def verify(
    ctx: typer.Context,
    db: Annotated[
        str | None,
        typer.Option("--db", help="SQLite file or postgresql:// URL. Default: the root --db."),
    ] = None,
) -> None:
    """Recompute every event hash and check each scope chain, then the stored subjects."""
    target: DbTarget = db if db is not None else ctx.obj
    if not is_postgres(target) and not Path(target).is_file():
        typer.echo(f"error: no ledger at {target}", err=True)
        raise typer.Exit(code=1)
    engine = make_engine(target)
    try:
        with read_tx(engine) as conn:
            issues = verify_ledger(conn)
        head: int = make_ledger(engine).head_seq()
    finally:
        engine.dispose()
    if issues:
        for issue in issues:
            seq = "-" if issue.seq is None else issue.seq
            typer.echo(f"divergence: {issue.kind} seq={seq}: {issue.detail}")
        raise typer.Exit(code=1)
    typer.echo(f"verified ledger {display_target(target)}: {head} events, hash chains intact")
    check_subjects(target)
