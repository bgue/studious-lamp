# P2-VP2-T19 — photo audit: nothing sends a `photo` file out, and the slot stays where it was declared

Status: ready (r5). S6 is merged.
Tier: haiku
review: full
Labels: tests, security
Depends on: S6 merged
Branch: `p2/vp2-t19-photo-audit`
Approver: none (tests and a report only; no source file changes)

## Goal
Two things the plan owes (ADR-0033 decision 7: "any path that sends a file outside the company sends a re-encoded copy without metadata, and until such a path can do that it leaves `photo` files out"; security row S9; S6 finding F1). (1) A pin that no code path outside the signed-in file routes reads a stored file's bytes unless it is on a reviewed list, so a new outbound path cannot start sending photos unnoticed. (2) The two missing S6 tests: `photo` is refused on a general correspondence item and on a commercial item. No source file changes: a path the audit finds that sends files out is *Blocked*, not fixed here.

## Brief references (pasted, abridged)
- The only two methods that hand out stored bytes are `FileService.open_file(uow, scope, file_id, *, actor) -> OpenedFile` and `FileService.presign_download(...)` (`tl_core/files/service.py` lines 337 to 357); every route, CLI command and job that reads a file calls one of them.
- Supervisor grep, r5, of callers of `open_file` outside tests: `tl_tui/embedded.py:670`, `tl_mod_schedule/store.py:42,53`, `tl_mod_legacy/store.py:85`, `tl_mod_documents/derivation/store.py:110,132`, `tl_cli/file.py:144`, `tl_api/routes/files.py:218,297`. No caller of `presign_download` outside its definition and the route. No code named transmittal or guest link exists; email is inbound only (`eml.py`); the webhook executor (`tl_core/integration/executors/webhook.py`) signs and sends a JSON body built from the action request and reads no file; the only picture code of the API is the PDF page-1 renderer (`tl_api/preview/`), so no thumbnail of a photo exists yet.
- S6 finding F1: `photo` must be refused through the generic attach on a general correspondence item and on a commercial item (`UnknownSlotError`, `tl_core/services/errors.py:146`: the record type declares no such slot). The technical item takes it (`test_person_photo.py`).

## Build
1. `packages/tl-core/tests/test_file_read_callers.py` (create, about 90 lines). Walk `packages/*/src/**/*.py` and `packages/tl-modules/*/src/**/*.py` with `ast`; collect every call whose function is an attribute named `open_file` or `presign_download`, as `(path relative to the repository root, attribute name)`, excluding `service.py` itself. Assert the set equals `PINNED`, a dict from that pair to a one-word class: `"person"` (a signed-in person's own download or CLI act), `"job"` (an in-company job reading the company's own file: schedule, legacy load, document derivation). Start from the grep above and make the test pass with the real set; a row you cannot class as `person` or `job` is *Blocked*. A second test: the webhook executor, `tl_mod_qr/routes.py`, `tl_cli/awp_export.py` and `tl_cli/schema_export.py` do not import `tl_core.files` or `tl_adapters.objectstore` (an AST import scan, four named paths). The failure text of the first test says: "a new reader of stored files: classify it person or job; a path that sends a file outside the company needs the metadata-free copy first (ADR-0033 decision 7)".
2. `packages/tl-modules/correspondence/tests/test_photo_slot_scope.py` (create, about 50 lines): copy the `register` helper and imports of `test_person_photo.py`; one test per case: a `photo` upload registered on a general correspondence item and on a commercial item (`world.raise_commercial`; for the general item use the world's helper that makes one, found in `tl_mod_correspondence/testing.py`) raises `UnknownSlotError`, with nothing registered afterwards; a control that the technical item still takes `photo`.
3. The report carries the audit table: each outbound path (webhook executor, the QR, awp, permits and schema exports, `tl lake`, document renditions, the file download routes) with `reads files? yes/no`, `could a photo reach it? yes/no`, one line why; and the sentence whether any thumbnail or re-encode code for images exists (the supervisor's grep says none).

## Context (read these, nothing else)
- `packages/tl-core/src/tl_core/files/service.py` (lines 335 to 360); `packages/tl-modules/correspondence/tests/test_person_photo.py`; `packages/tl-modules/correspondence/tests/conftest.py` (the `world` fixture); `tl_mod_correspondence/testing.py` (`CorrWorld`, search `def raise_`)
may explore: `packages/*/src` by grep for the two method names and for `objectstore` only

## Allowed paths
- `packages/tl-core/tests/test_file_read_callers.py` (create)
- `packages/tl-modules/correspondence/tests/test_photo_slot_scope.py` (create)
- `docs/reports/P2-VP2/T19.md` (create)
Not allowed: any source file, any schema file, any existing test.

## Acceptance
```
just check
just gate packages/tl-core/tests/test_file_read_callers.py packages/tl-modules/correspondence/tests/test_photo_slot_scope.py packages/tl-modules/correspondence/tests/test_person_photo.py
```
Expected: clean; the new tests pass; `gate: PASS`. Run each once; paste the last lines.

## Tests to add
As Build 1 and 2. Mutation (2 lines in the report, no sentinel): add a fake `service.open_file(...)` call to a scratch copy of one outbound module and show the pin fails; remove `photo` from the technical slot declaration is NOT done here (S6's tests cover it).

## Report requirements
Standard report, at most 50 lines; the audit table; first line: deviations, or "none". If any outbound path could send a photo, say so in the first line and stop with *Blocked*.

## Escalation triggers
Stop and report *Blocked* if: a caller of `open_file` is neither person nor job; an outbound module reads files; `photo` is accepted on a general or commercial item; any source change would be needed.

## Blocked
(implementer writes here)

## Decision
r5 supervisor: an audit is a pinned set, not a hunt: the two methods are the only door to stored bytes, so a test over their callers is deterministic and a new reader fails it. 0.15 from the reserve (README); review full because it is the Sec9 row.
