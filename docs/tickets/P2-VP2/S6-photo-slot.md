# P2-VP2 S6 (PHOTO-1a + W2a-1) — the `photo` slot, the upload settings rows, the pending-upload row

Status: ready (r2: the old S7 is folded in, plan check F4 and F7)
kind: piece
tier: builder
review: full
Labels: schema, core, settings
Depends on: nothing (base 482abb68 on `p2/vp2`; main 611f9fbf merged); first in stream C
Branch: `p2/vp2-s6-photo-slot` (the harness gives its own worktree path)
Approver: owner. APPROVALS lines "Tranche 2026-12-08 PHOTO-1a" (2026-12-08), "W2a" (2026-12-09) and ADR-0033 decisions 7 and 7a (accepted in full 2026-12-09). No new `95`.

## Goal
Three parts, one builder, no web and no route code:
1. **The slot.** A person can attach photos to a punch item, an inspection, a labour, material or general requisition and an
   RFI (technical item) in a slot that bounds type and size: JPEG, PNG and WebP, at most 15 MiB each, at most 10 per record,
   optional. Today these types take any content type up to `max_unslotted`. Needs the one new slot attribute `max_count`.
2. **The settings rows** of ADR-0033 decision 7a(f) and the retention default change (rows only; the code that reads them is S8
   and S9).
3. **The pending-upload row** (decision 7a(f)): the one table S8 writes and S9 reads, with `content_sha256`, `received_at` and
   `kind` (`photo` or `snapshot`) from the start, so no later piece changes the schema. No writer, no reader, no route here.
Nothing else: no upload route, no web code, no EXIF code, no signature check.

## Brief references (pasted, ADR-0033, abridged)
Decision 7: "A file slot `photo` on the four targets: JPEG, PNG and WebP by signature, at most 15 MiB each and 10 per record,
optional everywhere. A person's photo is stored as uploaded, EXIF and GPS included; thumbnails are derived without metadata."
The four targets are requisitions, punch items, RFIs (the technical item) and inspections. This spec covers the three requisition
types a web form raises (labour, material, general); the scaffold request is not a create target (STATE D7). The signature
check is S8's; here the slot lists media types only.
Decision 7a(f): "The unattached upload row holds `content_sha256`, `received_at` and `kind` (`photo` or `snapshot`). Company
settings, platform admin: `web.upload.rate_per_10min` (120), `web.upload.held_max_count` (100), `web.upload.held_max_bytes`
(500 MiB), `forms.late_accept_hours_with_photo` (168; `forms.late_accept_hours` itself arrives with P2-FORMS-SF, unchanged at 72),
and `idempotency.retention_days`, whose default rises from 7 to 14 (it stays above the photo window of 168 hours)." 7a(b): the
photo window is accepted only when `72 <= window < retention_days * 24`.

## Part 1: the slot (interfaces)
Existing (verbatim, `tl_core/files/slots.py`): `FileSlot` is a frozen pydantic model with `extra="forbid"`, fields `name`,
`label`, `cardinality` (`one|many`), `accepted_types`, `max_size`, `required_in_states`, `capture_hint`, `metadata_pset`,
`processing`, `retention_class`, `confidentiality`; `parse_file_slots` reads a class's `tl:file_slots` annotation;
`default_file_slots()` reads `schema/fixtures/files/*.yaml`; the record type is `<tl:module>.<Class>`. Enforcement of
size and type is `FilesService._check_declared` (`tl_core/files/service.py` around line 395).
New: `max_count: int | None = Field(default=None, ge=1)` on `FileSlot` (None means no count bound), read by `parse_file_slots`,
described in `schema/core/annotations.yaml` under `tl:file_slots` (one clause), and enforced in `_check_declared`: attaching a
file to a slot that already holds `max_count` current files of that record is refused. "Current" means the files the
record's slot lists today (not removed or superseded ones; read how the service lists a slot and use that). The refusal is a
new error class beside `FileTooLargeError` with the text `slot 'photo' holds at most 10 files`, mapped in `tl_api/errors.py`
as `slot_full`, status 409 (read how `file_too_large` is mapped and follow it; if a new error class needs more than one
mapping line there, stop).

New fixtures in `schema/fixtures/files/` (header and `tl:module` as in `correspondence-technical-item.yaml`): `quality-punch-item.yaml`
(class `PunchItem`, module `quality`), `quality-inspection.yaml` (`Inspection`), `requisitions-labor-requisition.yaml`
(`LaborRequisition`), `requisitions-material-requisition.yaml` (`MaterialRequisition`), `requisitions-general-requisition.yaml`
(`GeneralRequisition`; module `requisitions`). Edit `correspondence-technical-item.yaml`: add `photo` after the four slots, which stay
first and unchanged. Each `photo` slot: `label: Photo`, `cardinality: many`, `accepted_types: [image/jpeg, image/png, image/webp]`,
`max_size: 15728640`, `max_count: 10`, `capture_hint: camera`, `processing: [thumbnail]`, `retention_class: project`, no
`required_in_states`, no `confidentiality` key (the slot follows its record). Check that no workflow or guard names a slot list
for these types that the new slot would upset (grep `file_slots`, `missing_required_files`); say so in the report.

## Part 2: the settings rows (`schema/settings/platform.yaml`, appended at the end; S2 and S3 add their rows after yours)
Each row follows the shape of its neighbours (`type: int`, `description`, `docs`, `scopes: [platform, company]`, `lockable: true`,
`since`, `validation`). Platform admin sets them (company scope, as the other company settings of the file are set; read how
`permission.py` gates a company key and follow it; do not add a new rule).
| Key | Default | Bounds | Effect text (docs) |
|---|---|---|---|
| `web.upload.rate_per_10min` | 120 | 1 to 1 000 | Uploads one person may start in 10 minutes; over it answers 429 with `Retry-After` |
| `web.upload.held_max_count` | 100 | 1 to 10 000 | Uploads one account may hold unattached; over it answers 429 |
| `web.upload.held_max_bytes` | 524288000 (500 MiB) | 1 MiB to 10 GiB | Bytes one account may hold unattached; over it answers 429 |
| `forms.late_accept_hours_with_photo` | 168 | 72 to 335 | How old (Submit to receipt) a queued create that carries an upload may be. Rule: at least 72 (the constant until P2-FORMS-SF adds `forms.late_accept_hours`) and below `idempotency.retention_days` x 24 |
| `idempotency.retention_days` | change 7 to 14 | unchanged (1 to 90) | text updated: "default 14" |
Update the text of `schema/core/idempotency.yaml` that says "default 7" to "default 14" (and its description line in `platform.yaml`:
drop "Proposed default" only if the sibling rows with a firm default do the same; else leave it). Max 335 keeps the window below
the default retention of 14 days (336 hours). There is NO cross-key check mechanism in `tl_core/settings/checks.py` (it checks list
items only): do not build one. The relation `window < retention_days x 24` is enforced where the window is READ, by S9, which
falls back to 72 hours when it fails. Put that sentence in the `docs` text of the window row.

## Part 3: the pending-upload row (`schema/core/uploads.yaml`, new; imported from `schema/core/core.yaml`)
An operational table, not an event table, modelled exactly on `schema/core/idempotency.yaml` (read it first: how it declares
`tl:table` for one DDL on both dialects, and how its generated `idempotency_key.sql` appears). Class `PendingUpload`, one row per
upload that a person's browser has sent and no record has yet claimed:
`id` (upload id: a record-style id issued by the server), `project_id`, `account_id`, `content_sha256` (64 lower-case hex),
`size_bytes`, `media_type`, `object_key` (the object-store key; no URL, no path), `kind` (enum `UploadKind`: `photo`, `snapshot`),
`received_at` (instant). Indexes: unique on (`account_id`, `project_id`, `content_sha256`) (the repeat-bytes answer of decision
7a(a)); on (`account_id`) (the held bound); on (`received_at`) (the 24 hour sweep). A row is deleted when its upload is attached or
swept, so it carries no status. Run `just gen`; commit the generated DDL and models it changes. No code reads or writes the row in
this piece.

## Context (read these, nothing else)
- `docs/tickets/P2-VP2/provided/test_photo_slots.py`, `docs/tickets/P2-VP2/provided/test_upload_settings.py`
- `packages/tl-core/src/tl_core/files/slots.py`, `packages/tl-core/src/tl_core/files/service.py` (lines 380 to 420 and how a slot's files are listed)
- `packages/tl-core/tests/test_file_slots.py` (style; one pin may list every key of every slot: update it for `max_count`)
- `schema/fixtures/files/correspondence-technical-item.yaml`, `schema/core/annotations.yaml` (the `tl:file_slots` entry)
- `packages/tl-api/src/tl_api/errors.py` (the `file_too_large` line only)
- `schema/core/idempotency.yaml`, `schema/core/core.yaml` (the imports), `schema/settings/platform.yaml` (two neighbouring rows and the `idempotency.retention_days` row)
may explore: `packages/tl-core/tests/` for the test of `_check_declared`; `packages/tl-core/src/tl_core/settings/permission.py` (who may set a company key)

## Allowed paths
- `schema/fixtures/files/{quality-punch-item,quality-inspection,requisitions-labor-requisition,requisitions-material-requisition,requisitions-general-requisition}.yaml` (create); `schema/fixtures/files/correspondence-technical-item.yaml` (edit)
- `schema/core/annotations.yaml` (the `tl:file_slots` description only); `schema/core/uploads.yaml` (create); `schema/core/core.yaml` (one import); `schema/core/idempotency.yaml` (the "default 7" text only)
- `schema/settings/platform.yaml` (the five rows above only)
- generated output of `just gen` for the above (DDL for both dialects, models, JSON schema), committed
- `packages/tl-core/src/tl_core/files/slots.py`, `files/service.py` (the count rule only), `packages/tl-core/src/tl_core/services/errors.py` (one class)
- `packages/tl-api/src/tl_api/errors.py` (one mapping line). Do NOT regenerate or edit `docs/reference/openapi.json` or `openapi.baseline.json`: the orchestrator regenerates openapi at each merge (plan check F6). Say in the report whether `slot_full` should move it.
- tests: `packages/tl-core/tests/test_photo_slots.py` and `packages/tl-core/tests/test_upload_settings.py` (create; each byte-identical to its provided copy), `packages/tl-core/tests/test_file_slot_count.py` (create), `packages/tl-core/tests/test_pending_upload_row.py` (create), the one pin in `test_file_slots.py` if it lists slot keys
- `docs/reports/P2-VP2/S6.md` (create)
Not allowed: any module package, upload or web code, `tl_api/auth.py`, `routers.py`, a generated file by hand, `pyproject.toml`, `uv.lock`, events or ledger code, any other schema or settings row.
A consequential pin outside these paths (rule 12) is updated and listed in the report (a settings snapshot or a settings count test is the likely one).

## Tests to add
- Provided: `test_photo_slots.py` and `test_upload_settings.py` (101 each). They fail until the fixtures, `max_count` and the rows exist.
- `test_file_slot_count.py`: the tenth photo attaches and the eleventh is refused with `slot_full` and writes nothing (through the service, on a punch item and on a technical item); a removed file frees a place; two records count separately; a slot with no `max_count` is unchanged; a file in another slot of the same record does not count; a photo of `image/gif`, `image/svg+xml`, `image/heic` and 15 MiB + 1 is refused with the existing errors; an `application/pdf` still attaches to `attachment` of the technical item (its four slots unchanged); `max_count: 0` in a declaration fails to parse with the source named.
- `test_pending_upload_row.py`: the generated DDL of both dialects has the nine columns and the three indexes; the unique index refuses a second row for the same (account, project, hash) and allows the same hash for another account or project; `kind` accepts `photo` and `snapshot` and refuses another word; the table is created by the normal bootstrap on sqlite (run through the project's existing test fixture for a fresh database, read one that exists).

## Mutation cap
Sentinel (delete the count rule: the eleventh must attach and the new test must fail) plus at most 5 targeted mutants, 3 lines in the report: (1) off by one on the bound (`>` for `>=`); (2) count files of every record; (3) count removed files; (4) accept `image/*`; (5) drop the unique index on the pending-upload row.

## Gate
`just check` (run `just gen` first only if drift is reported), then once each: `just gate packages/tl-core/tests packages/tl-api/tests/test_error_table.py` and `just gate-pg packages/tl-core/tests/test_file_slot_count.py packages/tl-core/tests/test_pending_upload_row.py` (parity once). Nothing else.

## Report
Builder return at most 15 lines, report at most 60 lines at `docs/reports/P2-VP2/S6.md`; first line deviations or none. Say how a slot's current files are counted, the error mapping line, whether `slot_full` should move the OpenAPI files, the guard grep result, the pins updated, mutation result. Commit `P2-VP2-S6: ...` with the session trailers; no model names in committed text.

## Escalation triggers
Stop and write *Blocked* if: counting a slot's files needs a new column, projection or event; the error needs more than one mapping line; a type's class name in its module differs from the five above; any existing slot or workflow guard would change behaviour; the settings loader cannot hold one of the five rows as written (name the reason); the operational-table pattern of `idempotency.yaml` cannot express the unique index or the enum; the work needs a change outside Allowed paths.

## Blocked
(builder writes here)

## Decision
Orchestrator, on the three Blocked points of the first run:
1. Bootstrap: approved. A registered `PendingUploadTables` class and one `registry.register(...)` line in `tl_core/projection/defaults.py` make the table by the normal bootstrap; the bootstrap test stays as written.
2. Technical item guard: approved. `photo` joins `PERSON_SLOTS` in `tl_mod_correspondence/guards.py`; one test through the generic attach (not `by_module`) shows a person attaches a photo to a technical item and is still refused a slot outside the tuple.
3. Line length: the provided `test_upload_settings.py` is ours to reformat: the three E501 lines are wrapped in both copies (the ticket's and the one under `packages/tl-core/tests`), which stay byte-identical; behaviour unchanged.
Also: `docs/runbooks/api-retries.md` "default 7" becomes 14. Rule 12: every path outside Allowed paths is listed in the report.
