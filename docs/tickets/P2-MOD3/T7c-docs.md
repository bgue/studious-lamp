# P2-MOD3-T7c (plan id M7, part 3) — docs: ADR-0033 lines (D3, GET), `AGENTS.md` row, runbook, module README

Status: ready after T5 and T7a are merged (r4, 2026-12-14; checklist run: 4 docs files plus report, about 90 lines; wording is given below)
Tier: haiku
kind: ticket
review: lite
Labels: docs
Depends on: T5 (`handover.js`), T7a (`dev/demos/P2-MOD3.sh`) merged, so the paths below exist
Branch: `p2/mod3-t7c-docs`

## Goal
The text of ADR-0033 decisions 3 and 9 and its table row says what was built (D3 and D13 and D17 of the plan), `AGENTS.md` has a row for create from a fragment and the reverse read, the Viewer runbook has the operating steps, and the Models README lists the two new commands and the new tool. No code, no schema, no behaviour. No model names, no personal data.

## Edits (exact)
1. `docs/adr/0033-viewer-host-and-fragment-contract.md`, decision 3 (line 90-91): in "`models.CreateFromFragment` `{target_command, target_args, fragment, viewpoint?, upload_ids[]}`" replace `upload_ids[]` with `snapshot_upload_id?`. After the sentence ending "...and attaches the photos; any refusal rolls all of it back." append: " The command answers the target's own result (the stream id is the new record), so the web create route's photo hooks attach the photos in the same unit of work (decision 7a); the command has no `upload_ids` field. The snapshot is attached by `snapshot_upload_id`, in the same unit, to the Viewpoint and never to the target." Where the decision says "`attach-view` runs the same steps without a target command, on the record of the page shown", append: " It is the command `models.AttachView {record_id, fragment, viewpoint?, snapshot_upload_id?}` behind `POST /web/p/{project}/records/{record_id}/attach-view`; it replaces the record's `xref`." (Both commands use the word `models.annotate`, held by a person, never by an agent.)
2. Same file, decision 9, "Reverse read" paragraph (lines 443-444): replace "the API route `POST /projects/{project}/locations/records` and its web mirror `POST /web/p/{project}/viewer/records`" with "the API route `GET /projects/{project}/locations/records` (a GET, so the twin walk reaches it) and its web mirror `POST /web/p/{project}/viewer/records` (a POST with the CSRF token, as the shipped bridge posts it; the data is read through the API's function)". Add at the end of the paragraph, before "*Reason:": " The cursor is keyed (label `referrers-cursor-v1`; the MAC covers project, document, fragment, position and clearance) with a key derived from the web secret; an agent reads navigation as off."
3. Same file, the table row at line 546: replace "`POST /web/p/{project}/viewer/records` and `POST /projects/{project}/locations/records` (MOD-2)" with "`POST /web/p/{project}/viewer/records` and `GET /projects/{project}/locations/records` (MOD-2, MOD-3)". Add one row after the `POST /web/p/{project}/new/{command}` row: "| `POST /web/p/{project}/records/{record_id}/attach-view` (MOD-3) | fragment, viewpoint, snapshot id | The record id is the path's, never the body's. A hidden, missing or other-project record: the one 404 page. A hidden model: the one refusal; nothing written |".
4. `AGENTS.md`: after the row "Places of a record and the viewer open (P2-MOD2: ...)" add a row: "Create a record from a model fragment and the reverse read (P2-MOD3: `models.CreateFromFragment` and `AttachView`, word `models.annotate`, prefill from readable rows, the snapshot on the Viewpoint, `GET /projects/{project}/locations/records`, the web create and attach-view routes, MCP `propose_create_from_fragment`, the `handOver` hook; ADR-0033 decisions 3 and 9; runbook `docs/runbooks/viewer-locations.md`; demo `dev/demos/P2-MOD3.sh`) | `packages/tl-modules/models/src/tl_mod_models/` (`create_from_fragment.py`, `snapshot_attach.py`, `prefill.py`, `referrers.py`, `tools.py`); web `packages/tl-web/src/tl_web/create.py`, `attach_view.py`, `viewer_open.py`, `static/handover.js`; API `packages/tl-api/src/tl_api/routes/locations.py`, `preview/snapshot.py`; demo drivers `dev/demos/p2_mod3_demo.py`, `p2_mod3_views.py`". (Keep the table's pipe structure: two cells.)
5. `docs/runbooks/viewer-locations.md`: add a section `## Create from a place` before `## Troubleshooting`, five or six lines: the person selects in the viewer and presses Create, the page uploads the snapshot (kind `snapshot`, PNG or JPEG, at most 2 MiB, re-encoded by the server) and the next "New <label>" form carries the fragment, the viewpoint and the snapshot id; `Attach a model view` on a record page replaces that record's place; navigation (reverse read) is off until the person's switch is on (`GET /projects/{project}/locations/records`); the word is `models.annotate`; the same `TL_WEB_SECRET` on every worker keys the cursor. Add three rows to the Troubleshooting table: `422 snapshot_type` / `image_refused` (the picture is not a PNG or JPEG, or the server could not process it: take a new snapshot); `upload_missing` or `too_late` on a create (the photo was not uploaded by this person, or is older than the late window: add it again); `503 locator_unavailable` on the reverse read (the web is not mounted or `TL_WEB_SECRET` is unset: start the web with the secret). Add the demo to "Related": `dev/demos/P2-MOD3.sh`.
6. `packages/tl-modules/models/README.md`: the Commands row says "five" → "seven (`CreateFromFragment`, `AttachView` added by MOD-3; both `models.annotate`, a person only)"; add `models.annotate` to the Access words table (`user`; used by `CreateFromFragment`, `AttachView`; "an agent never holds it; a proposal runs as the person who accepts"); the sentence "reads through the three Models tools" → "reads through the three Models tools and files one proposal tool, `propose_create_from_fragment`".

The ADR text is wrapped at 120 columns, so a quoted sentence may span two lines: match by words, and keep the wrap of the lines you write.

## Context (read these, nothing else)
- `docs/adr/0033-viewer-host-and-fragment-contract.md` (lines 88-112, 440-458, 538-552)
- `AGENTS.md` (the row of P2-MOD2, line 100)
- `docs/runbooks/viewer-locations.md` (the whole file)
- `packages/tl-modules/models/README.md` (lines 1-45)
may explore: none

## Allowed paths
- `docs/adr/0033-viewer-host-and-fragment-contract.md`
- `AGENTS.md` (one row)
- `docs/runbooks/viewer-locations.md`
- `packages/tl-modules/models/README.md`
- `docs/reports/P2-MOD3/T7c.md` (create)

## Acceptance
```
just check
git diff --stat
```
Expected: `just check` clean; the diff touches only the five paths; every path named in the new text exists (`ls` each and paste the output). No test is required: a docs pin elsewhere that breaks is a stop (see below).

## Tests to add
None (docs). Check each quoted "old" text before replacing it; if a quoted text is not in the file as given, stop.

## Report requirements
Standard plus: the five old/new text pairs as one line each (first 80 characters); the `ls` of the named paths.

## Escalation triggers
Stop and report *Blocked* if: an old text is not found exactly once; a test pins any of these files (grep `tests/` and `packages/*/tests/` for `0033`, `viewer-locations`, the AGENTS.md row names) and would break; a named path does not exist.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
