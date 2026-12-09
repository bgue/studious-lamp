# P2-VP2 S6 (PHOTO-1a) — the `photo` file slot on six record types

Status: ready
kind: piece
tier: builder
review: full
Labels: schema, core
Depends on: nothing (base 482abb68 on `p2/vp2`); first in stream C
Branch: `p2/vp2-s6-photo-slot` (the harness gives its own worktree path)
Approver: owner. APPROVALS line "Tranche 2026-12-08 PHOTO-1a" (2026-12-08, "approve") and ADR-0033 decision 7 (accepted in full 2026-12-09). No new `95`.

## Goal
A person can attach photos to a punch item, an inspection, a labour, material or general requisition and an RFI
(technical item) in a slot that bounds the type and the size: JPEG, PNG and WebP, at most 15 MiB each, at most 10 per
record, optional. Today these types take any content type up to `max_unslotted` because they have no slot. Two parts:
the declarations, and the one new slot attribute `max_count` (the declaration language has no count bound, and the
approved text says "10 per record"). Nothing else: no upload route, no web code, no EXIF code (S8 and S9 own those).

## Brief references (pasted, ADR-0033 decision 7, abridged)
"A file slot `photo` on the four targets: JPEG, PNG and WebP by signature, at most 15 MiB each and 10 per record, optional
everywhere. A person's photo is stored as uploaded, EXIF and GPS included; thumbnails are derived without metadata."
The four targets are the requisitions, punch items, RFIs (the technical item) and inspections. This spec covers the three
requisition types a web form raises (labour, material, general); the scaffold request is not a create target and gets no
slot here (STATE D7). The signature check at upload is S8's; here the slot lists media types only.

## Interfaces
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

## The declarations
New fixtures in `schema/fixtures/files/` (header and `tl:module` as in `correspondence-technical-item.yaml`): `quality-punch-item.yaml`
(class `PunchItem`, module `quality`), `quality-inspection.yaml` (`Inspection`), `requisitions-labor-requisition.yaml`
(`LaborRequisition`), `requisitions-material-requisition.yaml` (`MaterialRequisition`), `requisitions-general-requisition.yaml`
(`GeneralRequisition`; module `requisitions`). Edit `correspondence-technical-item.yaml`: add `photo` after the four slots, which stay
first and unchanged. Each `photo` slot: `label: Photo`, `cardinality: many`, `accepted_types: [image/jpeg, image/png, image/webp]`,
`max_size: 15728640`, `max_count: 10`, `capture_hint: camera`, `processing: [thumbnail]`, `retention_class: project`, no
`required_in_states`, no `confidentiality` key (the slot follows its record). Check that no workflow or guard names a slot list
for these types that the new slot would upset (grep `file_slots`, `missing_required_files`); say so in the report.

## Context (read these, nothing else)
- `docs/tickets/P2-VP2/provided/test_photo_slots.py`
- `packages/tl-core/src/tl_core/files/slots.py`, `packages/tl-core/src/tl_core/files/service.py` (lines 380 to 420 and how a slot's files are listed)
- `packages/tl-core/tests/test_file_slots.py` (style; one pin may list every key of every slot: update it for `max_count`)
- `schema/fixtures/files/correspondence-technical-item.yaml`, `schema/core/annotations.yaml` (the `tl:file_slots` entry)
- `packages/tl-api/src/tl_api/errors.py` (the `file_too_large` line only)
may explore: `packages/tl-core/tests/` for the test of `_check_declared`, to add the count case beside it

## Allowed paths
- `schema/fixtures/files/{quality-punch-item,quality-inspection,requisitions-labor-requisition,requisitions-material-requisition,requisitions-general-requisition}.yaml` (create); `schema/fixtures/files/correspondence-technical-item.yaml` (edit)
- `schema/core/annotations.yaml` (the `tl:file_slots` description only)
- `packages/tl-core/src/tl_core/files/slots.py`, `files/service.py` (the count rule only), `packages/tl-core/src/tl_core/services/errors.py` (one class)
- `packages/tl-api/src/tl_api/errors.py` (one mapping line); `docs/reference/openapi.json` and `openapi.baseline.json` only if the compat gate names `slot_full` (additive; say so)
- `packages/tl-core/tests/test_photo_slots.py` (create; byte-identical to the provided copy), `packages/tl-core/tests/test_file_slot_count.py` (create), the one pin in `test_file_slots.py` if it lists slot keys
- `docs/reports/P2-VP2/S6.md` (create)
Not allowed: any module package, upload or web code, a generated file by hand (run `just gen` if the check says drift and commit its output), `pyproject.toml`, `uv.lock`, events or ledger code, any other schema file.
A consequential pin outside these paths (rule 12) is updated and listed in the report.

## Tests to add
- Provided: `test_photo_slots.py` (101). Fails until the fixtures and `max_count` exist.
- `test_file_slot_count.py`: the tenth photo attaches and the eleventh is refused with `slot_full` and writes nothing (through the service, on a punch item and on a technical item); a removed file frees a place; two records count separately; a slot with no `max_count` is unchanged; a file in another slot of the same record does not count; a photo of `image/gif`, `image/svg+xml`, `image/heic` and 15 MiB + 1 is refused with the existing errors; an `application/pdf` still attaches to `attachment` of the technical item (its four slots unchanged); `max_count: 0` in a declaration fails to parse with the source named.

## Mutation cap
Sentinel (delete the count rule: the eleventh must attach and the new test must fail) plus at most 5 targeted mutants, 3 lines in the report: (1) off by one on the bound (`>` for `>=`); (2) count files of every record; (3) count removed files; (4) accept `image/*`; (5) drop `max_size` from one fixture.

## Gate
`just check` (run `just gen` first only if drift is reported), then once each: `just gate packages/tl-core/tests packages/tl-api/tests/test_error_table.py` and `just gate-pg packages/tl-core/tests/test_file_slot_count.py` (the service is dialect neutral; parity once). Nothing else.

## Report
Builder return at most 15 lines, report at most 60 lines at `docs/reports/P2-VP2/S6.md`; first line deviations or none. Say how a slot's current files are counted, the error mapping line, whether the OpenAPI baseline moved, the guard grep result, mutation result. Commit `P2-VP2-S6: ...` with the session trailers; no model names in committed text.

## Escalation triggers
Stop and write *Blocked* if: counting a slot's files needs a new column, projection or event; the error needs more than one mapping line or a change to the OpenAPI baseline beyond an additive code; a type's class name in its module differs from the five above; any existing slot or workflow guard would change behaviour; the work needs a change outside Allowed paths.

## Blocked
(builder writes here)

## Decision
(supervisor or orchestrator writes here)
