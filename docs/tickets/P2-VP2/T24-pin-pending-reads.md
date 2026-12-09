# P2-VP2-T24 — extend the T19 pin to the held-upload reader (Sec9 F5)

Status: ready (r8, supervisor)
Tier: haiku
review: lite
Labels: tests
Depends on: T19, S8, S9 merged
Branch: `p2/vp2-t24-pin-pending`
Approver: none (test only)

## Goal
`packages/tl-core/tests/test_file_read_callers.py` pins the callers of `FileService.open_file` and `presign_download`. `PendingUploads.open` (`uploads.py:312`, `return self._store.get(row.object_key)`) also reads stored bytes and is unpinned: a new reader of held uploads (a thumbnail, a send) would pass unseen. Pin it the same way.

## Interfaces (verbatim)
Today the only readers outside `uploads.py`: `packages/tl-core/src/tl_core/files/photo_attach.py` calls `held.open(row)` (copies the bytes into the record's own file; stays in the company); `packages/tl-web/src/tl_web/uploads.py` imports `PendingUploads` and calls `receive` and `find` only. Existing helpers in the test: `REPO`, `_source_files()` (all `src` files except `service.py`), `_imports(path)`, `OUTBOUND_NO_FILES`, `FILE_LAYER_MODULES`.

## Context (read these, nothing else)
- `packages/tl-core/tests/test_file_read_callers.py`
- `packages/tl-core/src/tl_core/files/uploads.py` (lines 305-315)

## Allowed paths
- `packages/tl-core/tests/test_file_read_callers.py`
- `docs/reports/P2-VP2/T24.md` (create)

## Steps
1. Add `PENDING_PINNED: dict[tuple[str, str], str]` with `("packages/tl-core/src/tl_core/files/photo_attach.py", "open"): "person"` and one test `test_only_pinned_callers_open_held_uploads`: for every source file except `uploads.py` that imports `PendingUploads` from `tl_core.files.uploads` (an `ImportFrom` whose names include it), collect every call whose function is an attribute named `open` in such a file; compare the set of `(relative path, "open")` with `PENDING_PINNED` in the same assert-with-message style as the first test (unpinned and pinned-but-gone lists).
2. Add a second test `test_the_upload_route_never_opens_held_bytes`: `packages/tl-web/src/tl_web/uploads.py` imports `PendingUploads` and has no `.open(` call and no `.get(` call on a store.
3. Extend `OUTBOUND_NO_FILES` check: no change needed (`tl_core.files` prefix already covers `uploads`); say so in the report.
4. Mutation proof for the report: temporarily add `held.open(row)` to `packages/tl-web/src/tl_web/uploads.py` in your worktree, run the test, see it fail, revert (paste the one failing line).

## Acceptance
```
just check
just gate packages/tl-core/tests/test_file_read_callers.py
```
Expected: `gate: PASS`.

## Tests to add
The two above, in the same file.

## Report requirements
Standard report, at most 30 lines; first line deviations or none; the one failing line of step 4.

## Escalation triggers
- Stop if a third reader of `PendingUploads.open` exists (report it; do not pin it).

## Blocked
## Decision
