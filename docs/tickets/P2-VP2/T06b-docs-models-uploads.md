# P2-VP2-T06b — docs: Models (module README, runbook), photo uploads (runbook, API reference)

Status: staged (r7). Dispatch at C3 (needs S4, S5, S8, S9, T10, T11, T14 merged; all but T11 are).
Tier: haiku
review: lite
Labels: docs
Depends on: S4, S5, S8, S9, T10, T11, T14, T19 merged
Branch: `p2/vp2-t06b-docs-models-uploads`
Approver: none

## Goal
A person can learn how to register a model, what an external model means, how to upload and attach photos on the web, and what refuses a photo. Write what shipped; do not describe MOD-2 or MOD-3 as present.

## Brief references (pasted rules for docs)
Plain English, present tense, short sentences; no model names or ids; commands in code blocks; every claim checked against the report named; a runbook has Purpose, When to use, Steps, Verify, Roll back (copy the shape of `docs/runbooks/qr-labels.md`). The external notice is exactly `external, access not enforced by the platform`. Photos: `POST /web/uploads/p/{project}` (cookie, CSRF), JPEG, PNG or WebP only by signature, a body over 16 MiB is 413 `payload_too_large` (the per-file limit is in the S8 report: copy it, do not guess), at most 10 photos per create, held bound answers 429, same bytes again answer the same upload id.

## What to write
1. `docs/runbooks/models.md` (create): register a stored model (`tl model register ...`) and an external one, add a revision and a scope, retire (controller word), read the list at `/web/p/{project}/models`; the external notice and why a class above `internal` is refused; what is not here (opening a model from a record, the byte route, seeds: MOD-2 and MOD-3). Take the command shapes from `tl model --help` output copied by hand from `packages/tl-modules/models/src/tl_mod_models/cli.py`, not run.
2. `packages/tl-modules/models/README.md`: surfaces table gets the two routes (`GET /models`, `GET /models/{id}`, operation ids `models_list`, `models_get`), the web page, and the runbook link; `docs/modules/models/README.md`: one paragraph on the web list.
3. `docs/runbooks/web-uploads.md` (create): the upload route, the form's photo field, the 10 photo cap, the late window (`72 <= forms.late_accept_hours_with_photo < idempotency.retention_days x 24`, 72 until P2-FORMS-SF), `too_late` and `upload_missing` texts (S9 report), the 24 hour removal of held bytes, the five settings rows, the punch form address `/web/p/{project}/new/RaisePunchItem`; the phone outbox is Phase 3 (SF-CREATE).
4. `docs/reference/api-compat.md`: one short section "Retries and photos": the `Idempotency-Key` header, `captured_at` and `upload_ids` on the create route, `too_late` 409, `upload_missing` 422.
5. `AGENTS.md` is NOT edited here (the DONE round adds the tranche rows).

## Context (read these, nothing else; at most 6)
`docs/reports/P2-VP2/S4.md`, `S5.md`, `S8.md`, `S9.md`, `T11.md`; `docs/runbooks/qr-labels.md` (shape only)
may explore: `packages/tl-modules/models/src/tl_mod_models/cli.py`; `schema/settings/platform.yaml` (the photo rows)

## Allowed paths
- `docs/runbooks/models.md` (create); `docs/runbooks/web-uploads.md` (create)
- `packages/tl-modules/models/README.md`; `docs/modules/models/README.md`; `docs/reference/api-compat.md`
- `docs/reports/P2-VP2/T06b.md` (create)
(five content files; the two runbooks are new and short, about 60 lines each; the three edits are under 20 lines each)

## Acceptance
```
just check
```
Expected: clean. Paste the last lines.

## Tests to add
None (docs).

## Escalation triggers
Stop and write *Blocked* if a report and the code disagree; a command shape cannot be found in `cli.py`.

## Blocked
(implementer writes here)

## Decision
r7 supervisor: five content files plus report is at the edge of the section 6 count; accepted for docs (lite review, no code, a provided source for each line).

## Answers to the first attempt's questions (orchestrator r7, from the code)
1. Per-file upload limit: 15 MiB (`MAX_FILE_BYTES` in `packages/tl-core/src/tl_core/files/uploads.py`); the 16 MiB figure is the request body cap. Over the file limit: `413 file_too_large`.
2. Late window: 168 hours for `RaisePunchItem`, `RaiseTechnical`, `RaiseRequisition` (settings row `forms.late_accept_hours_with_photo`, default 168, allowed 72 to 335); every other create keeps 72. The runbook states this; ignore the "72 until P2-FORMS-SF" wording.
3. Routes confirmed: `GET /models` (`models_list`) and `GET /models/{model_id}` (`models_get`).
4. The upload form's file part field is named `file`; the other fields are `sha256` and `kind` (`FORM_FIELDS` in `tl_web/uploads.py`). Name them in the runbook.
Do not name a model in any file you write; the report says only "The commit carries the attribution trailer the harness requires."
