# P2-MOD3-T4e (plan id M4a, the split of F7) — the web route for `attach-view`

Status: ready (r3, 2026-12-14; checklist run: new module, 5 files, about 260 lines; independent of T4a)
Tier: haiku
review: full
Labels: web, security
Depends on: S1 (`AttachView`) merged; in the tree
Branch: `p2/mod3-t4e-attach-view-route`

## Goal
`POST /web/p/{project}/records/{record_id}/attach-view` runs `AttachView` on the record of the page shown: its `xref` is replaced by the place the fragment names, and a `models.Viewpoint` is saved. The record id comes from the path (the server-rendered page), never from the posted body. The button on the record page is T5.

## Brief references (pasted)
> ADR-0033 decision 3: "`attach-view` runs the same steps without a target command, on the record of the page shown; the record id comes from the server-rendered page, never from the message." Sec1: a hidden record, a missing record and a hidden or missing model answer alike. Gate 8: this route is a new allow, `95` at the merge (orchestrator).

## Interfaces (verbatim from the tree)
```python
# tl_mod_models/create_from_fragment.py (S1); word models.annotate (user)
class AttachView(Command):
    record_id: str; fragment: str
    viewpoint: ViewpointInput | None = None     # {title?, body: ViewpointBody, guid?}
    snapshot_upload_id: str | None = None       # needs a viewpoint
# tl_web/webroute.py
def web_router(); def status_fragment(request, text, status=200, *, error=True); def not_found_page(request)
# tl_web/actions.py (the pattern to copy): _gate (404 page for a hidden or unknown record),
#   _run (stamp, run_command, status_fragment "<label>: done" with HX-Refresh), do_command (csrf.verify, run_in_threadpool)
# tl_web/create.py: UPLOAD_ID, DATE_SHAPE (module constants), the idempotency key rule (header wins over field)
```
A refusal of the command (resolve, record, viewpoint) is `run_command`'s and shown by `WebRoute` as `! <text>`.

## Context (read these, nothing else)
- `packages/tl-web/src/tl_web/actions.py` (the whole file; copy its shape)
- `packages/tl-web/src/tl_web/routers.py` (PAGE_MODULES)
- `packages/tl-web/tests/test_web_imports.py` (lines 20-60 and 150-165: the pinned module list)
- `packages/tl-web/tests/walk.py` (the `NO_RECORD_TEXT` table, the create-routes entry as the pattern)
- `packages/tl-web/tests/test_viewer_open.py` (lines 78-175: a stored model, a fragment, a session)
may explore: none

## Allowed paths
- `packages/tl-web/src/tl_web/attach_view.py` (create)
- `packages/tl-web/src/tl_web/routers.py` (one line: `"tl_web.attach_view"` after `"tl_web.create"`)
- `packages/tl-web/tests/test_web_imports.py` (the same line in its pinned list)
- `packages/tl-web/tests/walk.py` (one `NO_RECORD_TEXT` entry for the new route, worded like the create routes' entry)
- `packages/tl-web/tests/test_web_attach_view.py` (create)
- `docs/reports/P2-MOD3/T4e.md` (create)

## Steps
1. `attach_view.py`: `router = web_router()`; `@router.post("/p/{project}/records/{record_id}/attach-view", dependencies=[Depends(csrf.verify)])`, async, reads the form (`fragment`, `viewpoint`, `snapshot_upload_id`, optional `idempotency_key`; every other name ignored) and runs the sync part in `run_in_threadpool`.
2. Sync part: project id must match `PROJECT_ID`, else the 404 page; the record must be one this reader can read in this project: reuse the check `actions._gate` makes for a record (read it; a hidden, unknown or other-project record is the one 404 page, byte for byte). A missing `fragment` is `! the place is required` (422). A viewpoint that is not JSON for `ViewpointInput`, or a bad snapshot id (`UPLOAD_ID`), is `! the view could not be read` / `! add the snapshot again` (422).
3. Build `AttachView(record_id=<path>, fragment, viewpoint, snapshot_upload_id)`, stamp it (`present.stamp`, as `actions._run`), add the idempotency key, `run_command(ctx, command_spec("AttachView"), stamped, principal=..., path=request.url.path)`. Success: `status_fragment(request, "View attached", error=False)` with `HX-Refresh: true`.
4. Register the module in `routers.py`, in the pinned list of `test_web_imports.py`, and add the `walk.py` entry.

## Acceptance
```
just check
just gate packages/tl-web/tests/test_web_attach_view.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_confidentiality_walk.py packages/tl-web/tests/test_web_create_walk.py
```
Expected: all pass. Save the summary: `mkdir -p .gate` then `| tee .gate/summary.txt`.

## Tests to add (`test_web_attach_view.py`)
- A readable record gets its `xref` replaced (columns equal the new place) and one Viewpoint; a second record's `xref` is untouched; the record id posted in the body is ignored.
- Five readers (`boss`, `ctl`, `bob`, `amy`, `bot` as in `test_web_create_walk.py`): a hidden record, a missing record and a record of another project answer with equal status, headers (but `Date`, `Set-Cookie`) and body; `bot` is the existing 401; no marker string of the hidden record in any answer.
- A hidden model and a missing model answer with the same status line and write nothing (ledger length unchanged).
- A repeated `idempotency_key` writes once. A CSRF-less post is the existing 403, nothing counted or written.
- A GET of the path is the 404 catch-all (no GET route exists).

## Report requirements
Standard (`docs/templates/haiku-report.md`), 60 lines, plus: the gate summary line; which function of `actions.py` the record check reuses.

## Escalation triggers
Stop and report *Blocked* if: `actions._gate` cannot be reused or copied without touching `actions.py`; `AttachView` refuses a valid post for a reason not in the interfaces above; a test outside the named gate breaks.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
