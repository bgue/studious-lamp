# P2-MOD3 S2 (plan id M2) — the viewer snapshot: upload kind `snapshot`, bounded re-encode, slot, attach in S1's unit

Status: ready (r2 2026-12-13; dispatch after S1 is merged: it fills S1's seam `snapshot_attach.attach_snapshot`)
kind: piece
tier: builder
review: full
Labels: core (upload store), schema (one fixture), security
Depends on: S1 merged (`snapshot_upload_id` on both commands, `tl_mod_models/snapshot_attach.py` with its refusing body)
Branch: `p2/mod3-s2-snapshot`
Approver: the repository owner, by the `95` line before MERGE: a new file-slot fixture `schema/fixtures/files/models-viewpoint.yaml` (slot `snapshot`) and a core interface change (`tl_core/files/uploads.py` takes upload kind `snapshot`). One APPROVALS line each (ADR-0033 gates 3 and 4). Human PR approval.

## Goal
A snapshot picture sent by the viewer is accepted by the existing web upload route as kind `snapshot`, re-encoded by the server in the bounded worker (metadata dropped), held like a photo until a command claims it, and attached to the saved `models.Viewpoint` (never to the target record) inside the unit of work of `CreateFromFragment` or `AttachView`. It is hidden with its model.

## Brief references (pasted, abridged; ADR-0033 decisions 3, 7, 7a and Sec rows S4, S7)
"A viewer snapshot is always re-encoded by the server in the bounded worker (at most 2 MiB in, 16 megapixels, 4 096 px a side, metadata dropped) before it is stored." "The upload id stays server-issued ... the same account may attach it, and only through decision 3 or the record's own attach action; an upload not attached within 24 hours is removed." "A command that names a removed, unknown or other account's upload is refused whole with the reason `upload_missing` and writes nothing." "The unattached upload row holds `content_sha256`, `received_at` and `kind` (`photo` or `snapshot`)." "A viewpoint takes the class of its model document, so the snapshot (a file of the Viewpoint) is hidden with its model." S7: "snapshot never on the target record."

## Built facts (tree `aa5c5dd2f`; read, do not re-derive)
- `tl_core/files/uploads.py`: `PendingUploads.receive(..., kind=KIND_PHOTO)` refuses any other kind with `UploadRefused("kind_not_supported")` (the line is the hook: "a snapshot needs the re-encode of MOD-3"); `REFUSALS` holds the fixed texts; `MAX_FILE_BYTES` is 15 MiB; the pending row already has a `kind` column.
- `tl_web/uploads.py`: `POST /web/uploads/p/{project}` reads form fields `file`, `sha256`, `kind` (`FORM_FIELDS`) and passes `kind` to `receive`; `kind_not_supported` has a status row.
- The bounded worker with Pillow is `tl_api/preview/_worker.py` (Pillow is in `tl-api`'s dependencies). Step zero: find how the preview worker is called with a time and memory bound, and reuse it for a new function `reencode_snapshot(data: bytes) -> bytes` (PNG or JPEG out, at most 4 096 px a side, 16 megapixels, no metadata); a decompression bomb, a bad image or a timeout is `UploadRefused` with a fixed text. No new dependency: if `tl_web` cannot reach the worker without one, write *Blocked*.
- `tl_core/files/photo_attach.py` (`photo_hooks`, `free_uploads`, `UploadMissing`) attaches a held upload to `result.stream_id` in the `photo` slot; the slot fixtures are `schema/fixtures/files/*.yaml` (`quality-punch-item.yaml` is the model of the file; there is none for `models.Viewpoint`).

## Design fixed by the supervisor (change only by *Blocked*)
- Upload: kind `snapshot` is accepted by `receive`; the size bound before the re-encode is 2 MiB (a larger body is `too_large`), the signature check allows PNG and JPEG only, the re-encode runs BEFORE the store, and what is stored and hashed is the re-encoded copy. The client's `sha256` field is compared with the bytes the client sent, then the re-encoded copy gets its own hash (state in the report how the repeat-upload dedupe, ADR-0033 7a (a), still answers the same id for the same raw bytes). A snapshot counts against the same held bounds and the rate row as a photo. No change to the body-limit row (16 MiB covers it).
- Slot: `schema/fixtures/files/models-viewpoint.yaml`, class `Viewpoint`, one slot `snapshot`, cardinality `one`, `accepted_types` `image/png` and `image/jpeg`, `max_size` 2097152, `max_count` 1, `processing: [thumbnail]`, `retention_class: project`. Do not add a `photo` slot there and no snapshot slot to the four targets.
- Attach: `attach_snapshot(uow, ctx, viewpoint_id, upload_id)` (S1's seam; replace the body only; the signature and the handler stay): find the held upload as the same account, same project, kind `snapshot` (`find`), else the one refusal `upload_missing` (same text as a photo's, whole unit rolled back); attach it to the Viewpoint in slot `snapshot` through the existing file service, then release the held row. A snapshot id given with an `AttachView` replaces nothing on the old Viewpoint (a new Viewpoint is saved per call).
- Class: the file takes the class of the Viewpoint, which is its model's. A reader of the target and not of the model reads no snapshot and cannot tell it exists; the target record's file list never holds it.

## Context (at most 10)
`tl_core/files/{uploads.py,photo_attach.py,slots.py}`; `tl_web/uploads.py`; `tl_api/preview/_worker.py` and its caller; `tl_mod_models/snapshot_attach.py` (S1) and `create_from_fragment.py`; `schema/fixtures/files/quality-punch-item.yaml`; ADR-0033 lines 316 to 350 and 386 to 395.

## Allowed paths
`packages/tl-core/src/tl_core/files/uploads.py`; `packages/tl-web/src/tl_web/uploads.py`; `packages/tl-api/src/tl_api/preview/` (the one new function and its worker entry); `packages/tl-modules/models/src/tl_mod_models/snapshot_attach.py`; `schema/fixtures/files/models-viewpoint.yaml` (create); tests: `packages/tl-core/tests/test_pending_uploads.py` (the `kind_not_supported` pin for `snapshot` moves; a photo path stays), `packages/tl-web/tests/test_web_uploads.py`, `packages/tl-modules/models/tests/test_snapshot_attach.py` (create), `packages/tl-api/tests/test_snapshot_reencode.py` (create); pins that move because a slot fixture is added (rule 12: the file-slot catalogue tests, `packages/tl-core/tests/test_file_slots.py`, `test_photo_slots.py` if they count fixtures; list them); `docs/reports/P2-MOD3/S2.md` (create). Not allowed: `confidentiality.py`, ledger, hash or event code, `pyproject.toml`, `uv.lock`, other fixtures.

## Pins (F10)
Expected: the `snapshot` case of the kind test in `test_pending_uploads.py` and `test_web_uploads.py` (refused before, accepted now; a third kind stays refused); the slot catalogue count. Expected NOT to move, asserted in the report: twin walk `_FULL` (api, mcp), `docs/reference/openapi.json` and the baseline (the upload route is not in the OpenAPI file; check with `python -m tl_api.openapi --check`).

## Tests to add
- Re-encode: a 3 000 px PNG with EXIF-like text chunks comes out at most 4 096 px, without metadata, still PNG or JPEG; 17 megapixels, a decompression bomb, a truncated image, 2 MiB plus one byte, WebP and GIF are refused with fixed texts naming no byte; the worker timeout is a refusal, not a hang (patch the bound).
- Upload route: kind `snapshot` returns an id and a held row of kind `snapshot`; the same account and bytes again answers the same id; another account cannot `find` it; a photo still works; the rate row and held bounds count it.
- Attach in the unit: `CreateFromFragment` and `AttachView` with `snapshot_upload_id` write record, `xref`, Viewpoint and snapshot together; `upload_missing` (unknown, removed, other account's, kind `photo`) refuses the whole unit (ledger length unchanged, held row still there); a held snapshot is released once; a second use of the same id is `upload_missing`.
- Class (Sec7): five readers (user, controller, agent, admin, system) against a restricted model: the snapshot reads as the Viewpoint reads; the target's file list has none; a hidden model and a missing one answer a snapshot read equally.
- Fixture: it composes; slot limits (one, 2 MiB, two types) are pinned by a test.

## Mutation cap
Sentinel (attach the snapshot to the target record: the target-file-list test fails) plus at most 5, 3 lines: (1) store the raw bytes (re-encode skipped); (2) size bound after the re-encode; (3) `find` ignores the account; (4) kind not compared on attach (a photo id attaches as snapshot); (5) held row not released.

## Gate
`just check`, then once: `just gate packages/tl-core/tests/test_pending_uploads.py packages/tl-web/tests/test_web_uploads.py packages/tl-modules/models/tests/test_snapshot_attach.py packages/tl-modules/models/tests/test_create_from_fragment.py packages/tl-api/tests/test_snapshot_reencode.py packages/tl-core/tests/test_file_slots.py` (six paths), and `just gate-pg packages/tl-modules/models/tests/test_snapshot_attach.py packages/tl-core/tests/test_pending_uploads.py`. Run what is named, once.

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-MOD3/S2.md`; first line deviations or none. Name the built signatures (`reencode_snapshot`, `attach_snapshot`), the bounds and refusal texts, how the repeat dedupe works with a re-encoded copy, the pins moved, three mutation lines, gate lines, candidate learnings.

## Escalation triggers
Stop and write *Blocked* if: a dependency is needed; the worker cannot bound time and memory; a ledger, hash or event change is needed; a `confidentiality.py` change is needed to give the file the Viewpoint's class; the attach cannot run inside S1's unit of work; two failed gates.

## Blocked
(builder writes here)

## Decision
D11 (r2): the seam and the command field are S1's. Dispatched after S1 merges; it does not touch S1's handler.
