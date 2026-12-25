# U5: the web records a step with its form evidence and a photo   kind: piece   review: full

Base: `p2/qual` @`f20af28c5` (orchestrator may name another integration branch). Branch `p2/rt2a-u5-web-evidence`, worktree `/home/user/wt/rt2a-u5`. Tier: upload claim and visibility (01-tiers section 3).

## Needs, checked
- **QUAL U2a: not needed.** d7 is in the handler and the web shows its refusal. This piece edits no route handler, so it shares no file with U2a.
- **ADR-0070: not needed, after one cut.** The 168 h late window (ADR-0070 d8, `photo_window.WINDOWED`) is **cut**: proposed, not accepted. The window stays 72 h; `handlers/step.py`, `photo_window.py` and the settings are not touched; the web form posts no `done_at`.
- Out: the offer page's open-lines filter (T2c, needs U2), offline, `?subject=` form filling, model or drawing viewers. `test_web_imports.py` is never edited; no new route or page module.

## What exists
`RecordStep` already takes `evidence{submission_id, file_ids, lot_ids}` (`route/commands.py`) and checks it (`handlers/step.py:142,173`). The web omits it (`pages/steps.py:54`). `StepRow` (`route/views.py:68`) does not name the step's form. Photos reach a command only through create hooks (`tl_core/files/photo_attach.py:73`), which attach after the command; a step needs the file ids before it.

## Build
1. `route/views.py`: `StepRow.evidence: StepFormNeed | None = None` (last field; `form`, `version`, `min_photos`), filled in `_steps_of_one` from the route; `None` when the route does not load. Regenerate `docs/reference/openapi.json` (additive; do not edit the baseline).
2. `forms/views.py:302` `submission_list` and `forms/routes.py:179` `list_form_submissions`: optional `form_code` (max 60) filter on the template's `form_code`, applied in the same statement as the viewer filter, before LIMIT and count. Unfiltered calls are unchanged.
3. `photo_attach.evidence_hooks(files, store, *, actor, source, project, record_id, upload_ids, viewer, attached)`: `before` finds each upload (kind photo, this account, this project; else `UploadMissing`), registers and completes it on `record_id` with **slot None** (no `schema/**` change) by module, then calls `attached(command, file_ids)` (ids without repeats); `after` releases the held rows. Release never happens in `before` (it deletes the object before commit). A file that comes back rejected by the scan is `UploadMissing`.
4. `pages/travelers.py` and `traveler.html`: for a step with a record form and `evidence`, add a `<select name="submission">` and, when `min_photos > 0`, `photo_field.html` (unique `f.name` per step, `upload_url` `/web/uploads/p/{project}`). Add a hidden `idempotency_key` per render (as `create.py`). One list read per distinct `(form, version)`.
   Options: rows of `client.list_form_submissions(project, form_code=...)` with that `template_version`, `submitted_on` set, state not Voided or Discarded; rows whose subject is this traveler or its subject come first; at most 50. Value: the submission **key**. Label: key and submitted date. No record id, no actor, no count, no "more" hint. A reader whom the forms read refuses gets the empty picker, same bytes.
5. `pages/steps.py`: read `submission`, repeated `upload_ids`, `idempotency_key` (header wins). Resolve the key through the same option list; a key not in it answers `! the evidence is missing or does not fit the step` (422, `MSG_EVIDENCE`) and runs nothing. Build `evidence` only when a submission or a photo is posted (`lot_ids` empty). With uploads pass the hooks to `run_command`; `UploadMissing` answers as `create.py` `_refused` (422, header `X-Refusal-Reason: upload_missing`). More than 10 ids or a bad id: the fixed text `add the photos again` (422). No file store: 503 with the create page's text. A step without `evidence` posts and behaves as today.

## Refusals (all existing texts)
`the evidence is missing or does not fit the step` (no submission, too few photos, wrong form or version, unreadable to the lowest reader of the traveler, privileged traveler); `One of the photos is no longer available. Add it again.`; the command's own step and word refusals. A refused record leaves no file row, and the held upload stays usable.

## Tests (`packages/tl-web/tests/test_web_record_evidence.py`; `packages/tl-modules/forms/tests/` for the filter; setup as `test_web_record_step.py`)
1. `pour` of `concrete-pour` with a submission and one photo: recorded; the event names the submission and the file; the file is on the traveler; the held row is gone.
2. No submission, no photo, wrong-form key, unknown key: the text, nothing written, the upload still held.
3. Upload of another account, or released: `upload_missing`, nothing written.
4. A retried POST with the same key writes once and answers the first result.
5. Picker hidden equals missing: with a restricted submission, the page of a reader who may not read it equals byte for byte (CSRF and keys masked) the page of a world without it; the holder sees it. POSTing its key answers as an unknown key.
6. A reader without `forms.view`: no options; a step without evidence still records. The page holds no record id.
7. `form_code` filter: hidden rows leave the total.

## Mutants (sentinel plus 5)
Sentinel: `evidence` never built. 1 the picker's list read skips the viewer filter. 2 release moved into `before`. 3 Voided not filtered. 4 unknown key sent on as no submission. 5 `attached` not called (min_photos fails).

## Gates
`just check`; `TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile" just gate packages/tl-web/tests`; `just gate packages/tl-modules/{route,forms}/tests packages/tl-api/tests/test_openapi_baseline.py`; `just gate-pg` of the forms test.

## Allowed paths
`route/src/tl_mod_route/views.py`; `forms/src/tl_mod_forms/{views,routes}.py`; `tl_core/files/photo_attach.py`; `tl_web/{pages/travelers.py,pages/steps.py,templates/traveler.html}`; `docs/reference/openapi.json`; the new tests; `docs/build-spec/DEFERRED.md` (web capture row: online half closed, late window open); `docs/runbooks/web-client.md` (one paragraph); `docs/reports/P2-RT2A/U5.md`.
About 220 hand-written production lines.

## After merge (orchestrator)
The register demo (branch `p2/register-t11-demo`, clause 5a) asserts that the web refuses. When both are on one base, that clause records from the web instead and its "known limit" line goes.

## Stop (report Blocked)
The file service refuses a slotless file on a traveler; the hook cannot put ids on the command before the handler; a `schema/**` or `walk.py` pin change seems needed; a `tl_web` import rule would break.

## Fix round 1 (review of 20dfb0244: no leak, no bypass; changes requested)
- **F1 MD** After `upload_missing` the dead upload id stays in the form, so "Add it again" is refused until a reload. On `UploadMissing` answer also with a fresh,
  empty photo field for that step, swapped out of band (an id on its wrapper in `traveler.html`); the chosen submission stays. Test: refused, a new photo
  added, recorded, on the same page state.
- **F2 MD** `docs/runbooks/web-client.md`: the page is `/web/forms/my?project=<project>`.
- **F3 LO** The picker's order: newest first by `(submitted_on, id)`, then the stable "about this traveler or its subject first" sort, then the cut at 50.
- **F4 LO** Same key and one more photo answers "Step recorded" and the photo is not filed. Put the sorted upload ids into what the key's body hash covers, for this
  page only, so that it answers 409 as a changed submission does. If that needs more than `pages/steps.py`: leave it, one DEFERRED row.
- **F5 LO** Not here: a DEFERRED row (`uploads.py` release deletes the object before commit; a failure after it leaves a held row with no object, up to 24 h; also
  in the create hooks; core ticket, delete after commit).
- **F6 LO** The empty picker says which form is wanted: a constant label with the form and version, and a link to my forms. The same bytes for every reader.
- **Real browser**, once, not a committed test: Playwright and Chromium are on the box (`require('playwright')` works from any directory; no install). Drive the page on
  the test server with a demo account: pick a submission, upload a photo, record; then a refused photo and "add it again". Scripts and screenshots go in your own
  temp directory; paths and what was seen go in the report.
