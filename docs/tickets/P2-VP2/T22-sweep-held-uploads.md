# P2-VP2-T22 — `tl file sweep-held`: remove held uploads past 24 hours (Sec11 F1)

Status: ready (r8, supervisor)
Tier: haiku
review: full
Labels: cli, docs
Depends on: S8 merged (`PendingUploads.sweep`), T06b merged (the runbook)
Branch: `p2/vp2-t22-sweep-held`
Approver: none (no schema, no new core interface; it calls one existing method)

## Goal
Nothing calls `PendingUploads.sweep` today. A person who uploads a GPS photo and never uploads again keeps the row and the bytes at `staging/p-<id>` for ever, which breaks the 24 hour removal (Sec11, ADR-0033 decision 7) and makes `docs/runbooks/web-uploads.md` wrong ("without any action"). Add the operator command `tl file sweep-held`, which sweeps every account's expired rows in one unit of work and prints the count, and correct the runbook to say it must be run (hourly, from cron or by hand). The repo has no scheduler for this kind of sweep (same stance as `tl thread reminders`, `docs/runbooks/record-threads.md`).

## Brief references (pasted)
> ADR-0033 decision 7: "An upload that no record has claimed is held ... after 24 hours its bytes are removed."
> Runbook web-uploads.md section 5: "After 24 hours its bytes are removed." Roll back: "Held bytes leave after 24 hours without any action; there is nothing to restore." (both false until this ticket)

## Interfaces (verbatim from repo)
```python
# packages/tl-core/src/tl_core/files/uploads.py
class PendingUploads:
    def __init__(self, store: ObjectStore, *, clock: Callable[[], datetime] = utcnow) -> None: ...
    def sweep(self, uow: UnitOfWork, *, older_than: timedelta = HELD_FOR) -> int:
        """Delete every row that is ``older_than`` (default 24 hours) and its object."""
```
Pattern to copy: `packages/tl-cli/src/tl_cli/file_reconcile.py` (a plain function, registered in `file.py` with `app.command("reconcile")(file_reconcile.reconcile)`; `ctx.obj` is the `DbTarget`; `make_object_store()` raising `ValueError` prints `error: <text>`, exit 1).

## Context (read these, nothing else)
- `packages/tl-cli/src/tl_cli/file_reconcile.py`; `packages/tl-cli/src/tl_cli/file.py` (lines 1-45 only)
- `packages/tl-cli/tests/test_cli_file_reconcile.py` (the `env` fixture: `TL_DB`, `TL_OBJECT_ROOT`, `TL_ENV=dev`, `init`)
- `packages/tl-core/tests/test_pending_uploads.py` (lines 30-60: `jpeg(n)`, `JPEG_HEAD`; `Env.receive` shows how a row is made with a `clock`)
- `docs/runbooks/web-uploads.md` (lines 55-90)

## Allowed paths
- `packages/tl-cli/src/tl_cli/file_sweep.py` (create)
- `packages/tl-cli/src/tl_cli/file.py` (one import and one `app.command("sweep-held")(...)` line)
- `packages/tl-cli/tests/test_cli_file_sweep.py` (create)
- `docs/runbooks/web-uploads.md`
- `docs/reports/P2-VP2/T22.md` (create)

## Steps
1. `file_sweep.sweep_held(ctx)`: open the store as `reconcile` does, `with open_uow(db) as uow:` call `PendingUploads(store).sweep(uow)`, print `swept <n>` (one line, always, also `swept 0`), exit 0. No options, no actor (it acts on a ledger the caller already opens, as `reconcile` does). Docstring: "Remove held uploads older than 24 hours with their bytes. Run it hourly."
2. Register it in `file.py` and make the group help line mention it.
3. Runbook: section 5 line "After 24 hours its bytes are removed." becomes "After 24 hours the hold ends. The row and its bytes are removed when `tl file sweep-held` runs (a person's own next upload also removes up to 50 of their own expired rows)." Add under section 5 or Steps a short "Sweep" step: command `uv run tl file sweep-held`, "Run it every hour from cron or a timer; the server has no scheduler for it. It prints `swept <n>`." Roll back line "Held bytes leave after 24 hours without any action" becomes "Held bytes leave when the sweep runs after the 24 hours; run `tl file sweep-held` by hand to clear them now." Change nothing else.

## Acceptance
```
just check
just gate packages/tl-cli/tests/test_cli_file_sweep.py
```
Expected: `gate: PASS`. Paste the summary tail in the report.

## Tests to add
`packages/tl-cli/tests/test_cli_file_sweep.py` (env as in the reconcile test; rows made with `PendingUploads(FsObjectStore(root, secret=b"unused"), clock=lambda: <48 h ago>).receive(uow, actor="user:a", project="P1", source=io.BytesIO(jpeg))`):
- two accounts each hold an expired upload and one fresh one: `sweep-held` prints `swept 2`, exit 0; the two expired rows and their `staging/p-<id>` files are gone, the two fresh ones stay (rows by SQL on `pending_upload`, files on disk);
- a second run prints `swept 0`;
- with `TL_OBJECT_ROOT` unset and `TL_ENV` unset the command exits 1 with an `error:` line and deletes nothing (same trigger as the reconcile test's store error; copy it).

## Report requirements
Standard report, at most 40 lines; first line deviations or none; the runbook diff stat.

## Escalation triggers
- Stop and report *Blocked* if `sweep` cannot run in a unit opened by `open_uow(db)` (then a job kind is needed: a piece, not this ticket), or a core file must change.

## Blocked
## Decision
