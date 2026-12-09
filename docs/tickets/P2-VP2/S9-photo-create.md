# P2-VP2 S9 (W2a-3) — photos on create forms, attach in the create unit of work, the late window, the uploader script

Status: DRAFT (r3): finalise in the round after S8 merges, against S8's report; do not dispatch before that. Same pack as S8 (`S8-upload-route.md` holds the shared contract).
kind: piece
tier: builder
review: full
Labels: web, core, security
Depends on: S8 merged (route, `PendingUploads`, `imagesig`); S6 merged (done)
Branch: `p2/vp2-s9-photo-create` (the harness gives its own worktree path)
Approver: none new (gate 6 line W2a, 2026-12-09, covers the server half of ADR-0033 decision 7a)

## Goal
A punch item or an RFI raised on the web can carry photos the person uploaded, and the create route is safe to retry and to deliver late. Four parts: (1) a `photo` field kind in `CREATE_UI` and the form partial with the uploader script (was T13); (2) the create route takes `upload_ids`, `Idempotency-Key` and `captured_at` and attaches the uploads in the same unit of work as the create command; (3) the late window and the two whole refusals `too_late` and `upload_missing`; (4) the pending rows freed. Not here: the phone outbox (SF-CREATE, Phase 3), the forms themselves for requisitions and inspections (T14 adds rows), the fragment and viewpoint path (MOD-3), snapshot uploads.

## Brief references (pasted, ADR-0033 decision 7a(a), (b), (d), (f); abridged)
(a) "The online create route takes the same key as a hidden field, so a double submit on a poor connection writes once." (b) "A command that names a removed, unknown or other account's upload is refused whole with the reason `upload_missing` and writes nothing. A queued create that is delivered with at least one upload may be up to 7 days old: `forms.late_accept_hours_with_photo`, default 168. It applies to `RaisePunchItem`, `RaiseTechnical` and `RaiseRequisition` (`PlanInspection` has the slot but is never queued). Every other queued item, a create without uploads included, keeps the 72 hours. Age is measured as ADR-0031 decision 16 measures it, from Submit to receipt. 'Too late' means: refused whole with the reason `too_late`, nothing written, the uploads it names freed at once. A key must not outlive the idempotency window: the setting is accepted only when it is at least 72 and below `idempotency.retention_days` x 24." (d) "The receipt time is the only time applied; `captured_at` and the measured skew are kept on the delivery event and shown on the record as 'Raised on site <captured>, received <received>'." Decision 3 step d: "in one unit of work (the seam of ADR-0031 decision 17) runs the target command through the command door ... and attaches the photos; any refusal rolls all of it back."

## What to build (to be firmed up in r4)
1. `FormField` kind `photo` (max 10 per record, the slot bound), the form partial and `static/photoupload.js`: one file input per photo, uploads each file to `/web/uploads/p/{project}` with the `X-CSRF-Token` header and the SHA-256 of the bytes, keeps the answered ids in hidden `upload_ids` fields, shows the refusal text per file; textContent only. Test with `node --test` in `packages/tl-web/tests/js/photoupload.test.mjs` (S2's `just test-js` runs every `packages/tl-web/tests/js/*.test.mjs`; until S2 merges, run `node --test` on the file directly).
2. `tl_web/create.py`: read `upload_ids` (at most 10), a hidden `Idempotency-Key` (minted by the server into the form, one per rendered form) and an optional `captured_at`; one unit of work: find every upload with `PendingUploads.find` (any miss is `upload_missing`, nothing written), run the create command, attach each file to slot `photo` with the file service (`register_upload` then `complete_upload` with the stored bytes streamed from `PendingUploads.open`; name `photo-<8>.<ext>`), then `release`. A second delivery with the same key writes once and answers the first result (read `tl_core.services.idempotency` and how `run_command` takes the key).
3. The window: read `forms.late_accept_hours_with_photo` where it is used; if it is not within 72 <= w < `idempotency.retention_days` x 24, use 72 (S6 decision D12). With `captured_at` and at least one upload, age = receipt - `captured_at`; over the window: `too_late`, uploads released, nothing written. With no upload the 72 hour rule is ADR-0031's and is not built here. `captured_at` and the measured skew are stored on the delivery event as ADR-0031 decision 17 says (read it; if that needs an event field that does not exist, stop).
4. The slot count must see quarantined files (S6 review F3; S8 reports whether it does): if the S8 test shows an eleventh photo passing with `scan_inline` off, change the count rule in `files/service.py` to count `quarantined` as well as `available` (one line; S6's tests in `test_file_slot_count.py` get one added case).
5. Stable refusal texts for `upload_missing` and `too_late` (one text each, no id, no count).

## Tests (list; the provided ones are written in r4)
Online create with 0, 1, 10 photos; the eleventh refused (`slot_full` or the field cap); a double submit with the same key writes one record and one set of files; `upload_missing` for an unknown id, another account's id, an expired id, a released id (each writes nothing and keeps the other uploads); `too_late` at window + 1 s, accepted at window - 1 s, uploads freed; the setting outside bounds falls back to 72; a failure in the attach step rolls the create back (no record without its photos, no photo without its record); hidden project is the 404 page; five-reader walk of the create route with photos; the uploader script test (hostile file names, a refusal shown as text).

## Context, Allowed paths, Gate, Report
Firmed up in r4 with the S8 report. Expected paths: `packages/tl-web/src/tl_web/{create.py,templates/forms/*,static/photoupload.js}`, `packages/tl-tui/src/tl_tui/create_ui.py` (field kind only), tests under `packages/tl-web/tests/` and `packages/tl-web/tests/js/`, a core helper for the window if one is needed, `packages/tl-core/src/tl_core/files/service.py` (the count rule only), `docs/reports/P2-VP2/S9.md`. Owners: `create_ui.py` and `create.py` are S9's, then T14's. Gate (shape): `just check`; once `just gate` on the new test files plus `packages/tl-web/tests/test_web_create.py packages/tl-web/tests/test_web_create_walk.py`; once `just gate-pg` on the one core test file if any; the whole `packages/tl-core/tests` is not run.

## Escalation triggers
Stop and write *Blocked* if: one unit of work cannot hold both the create command and the file attach (`run_command` and `FileService` take separate units; say what the ADR-0031 decision 17 seam offers); a `FormField` kind needs a change in the terminal's own screens; the delivery event has no place for `captured_at`.

## Blocked
(builder writes here)

## Decision
(supervisor writes here in r4)
