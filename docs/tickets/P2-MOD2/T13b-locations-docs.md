# P2-MOD2-T13b — docs for the locations route: runbook, reference, Models README and AGENTS rows

Status: ready (r5; S7 merged; T13a merged)
Tier: haiku
kind: ticket
review: lite
Labels: docs
Depends on: S2, S3, S4, S5, S6, S7 (merged)
Branch: `p2/mod2-t13b-locations-docs`
Approver: none (words only; nothing here changes behaviour)

## Goal
A person who runs the system finds how a record's places are answered and opened: which locator is on (`TL_LOCATOR`), what the route returns and refuses, which settings bound the signed address, and what to check when a place does not open. Four new or edited docs; no code.

## Facts to write from (pasted; do not open the reports)
- **Route** `GET /records/{record_id}/locations`, query `kinds` (`model`, `drawing`; none means both), `limit` 1 to 50 (default 20), `cursor` (at most 4096 characters). Answer: `hits[]` (`kind`, `fragment` a `tlf:1` text, `label`, `confidence` or null, `matched_on`, `notice` or null, `open {kind: pane|pdf|none, url or null}`), `next_cursor` or null, `index_as_of` or null, `offered` (false when no locator is on). No total, no count, no "has more". Order of checks: the record as the reader reads it; then the access word `models.view` on the record's project; then the places. A hidden record answers like a missing one (404 `record_not_found`, text `no record '<id>'`); no word: 403 `forbidden`; a bad cursor: 400 `bad_cursor`; a locator that cannot answer: 503 `locator_unavailable` with `Retry-After` seconds (30 when it is set up wrongly).
- **Hidden is absent.** Hits the reader may not read are left out before the limit; a page with no visible hit has no cursor, equal to a record with none. Known limit: a reader whose visible hits lie behind more than 10 raw pages (50 hits each) of hidden ones gets an empty page and no cursor. Time is not claimed equal: it grows with the hidden hits up to that bound.
- **Locators.** `TL_LOCATOR`: unset or empty means `none` (no places, `offered` false); `fake` (demo data in code: drawing hits for the demo keys `200-V-1027` and `300-T-101`; model hits need Models records keyed `P200-300-MDL-0001` and `MDL-0001`); `xref` (reads the `xref` property set of the record, promoted columns, from the `tl.spatial@1.0.0` package in `schema/fixtures/`). An unknown name or one that cannot be built: 503. An entry point of group `throughline.locators` names a factory `(conn) -> Locator` (`tl_core.locators.contract`), built per request.
- **xref write guard.** A write of `xref` is refused when the model or drawing does not exist or the writer cannot read it, when it is stricter than the record, or when the columns disagree with the fragment. Reads still answer from what is stored: a stale value shows as a hit with `open.kind` `none` or not at all.
- **Open.** `open.kind` `pane`: the client asks `POST /web/p/{project}/viewer/open` with the fragment; the answer is an open packet (signed sources, `ttl_seconds`, capabilities) or the one refusal (same bytes for hidden, missing, unknown, malformed, pane off, no word). `pdf`: `url` is the server path of the PDF page of a stored drawing (`?page=` and `&box=` are read by the page viewer). `none`: nothing to open. Stored files are served only by `GET /viewer-bytes/{token}` (token signed with a key derived from the web secret; GET, HEAD, one byte range; one 404 for every bad, expired, wrong-file or reclassified token). Limits: 60 opens per session and 240 per address in 10 minutes, refused calls counted too.
- **Settings and variables.** `api.public_base_url` (https; the packet's addresses are built from it; on plain http a stored model is refused: set an https value, or for a local demo rewrite it for curl), `viewer.bytes_ttl_seconds` (default 300, 60 to 900, read at use), `viewer.bytes_max_size` (default 2147483648, 1 to 8589934592; a larger file is left out of the packet), `viewer.origin`, `viewer.pane.allowed`, `viewer.pane.enabled` (the pane; see `docs/runbooks/web-client.md`). `TL_WEB_SECRET` must be set outside dev; in dev each process makes its own, so with several workers a token from one worker fails on another.
- **Who.** An agent may call the route (action `locations.read`, word `models.view`) and the tools `get_locations`, `list_models`, `get_model`; it reads exactly what a person with the word reads; it has no web session so it cannot open a viewer.
- **Models README** (`packages/tl-modules/models/README.md`, now 30 lines, keep under 150): add to the Surfaces table: HTTP `GET /records/{record_id}/locations` (operation id `get_record_locations`, `tl_api.routes.locations`), web `POST /web/p/{project}/viewer/open` (`tl_web.viewer_open`), `GET /viewer-bytes/{token}`, the locator (`tl_mod_models.xref_locator`, `locations.locations_for`), the `xref` guard (`tl_mod_models.xref_guard`), the resolver and packet (`resolve.py`, `packet.py`); and a link to the runbook and the reference.
- **AGENTS.md rows** (root, table "Where things go", one new row after the Certified schedules row): `Places of a record and the viewer open (P2-MOD2: locators, GET /records/{id}/locations, viewer/open, the signed bytes route, the xref guard; ADR-0023, ADR-0033; runbook docs/runbooks/viewer-locations.md; reference docs/reference/locators.md)` with the paths `packages/tl-core/src/tl_core/locators/`, `packages/tl-modules/models/src/tl_mod_models/` (`xref_locator.py`, `locations.py`, `xref_guard.py`, `resolve.py`, `packet.py`), API `packages/tl-api/src/tl_api/routes/locations.py`, `routes/viewer_bytes.py`; web `packages/tl-web/src/tl_web/viewer_open.py`; token `packages/tl-core/src/tl_core/viewer/bytes_token.py`. Then change the Module hooks row to say `ModuleSpec` hooks `commands`, `read_routers`, `tools`, `cli_groups` and `pset_guards`.

## Build
1. `docs/runbooks/viewer-locations.md` (new, from `docs/templates/runbook.md`, no placeholders; sections When to use, Before you start, Steps (choose the locator; set the public address; read a record's places with curl; tune the address lifetime and size; the secret), Verify, Roll back, Troubleshooting table symptom to cause, Related). Link, do not copy, `web-client.md` and `models.md`.
2. `docs/reference/locators.md` (new; style of `docs/reference/qr.md`): route, parameters, body, errors table, order of checks, cursor and limit rules, the locator contract, the three locators, the settings table. Purpose in the first sentence.
3. `docs/runbooks/README.md`: one index line for the runbook. `packages/tl-modules/models/README.md` and root `AGENTS.md` as above (edit only the rows named).

## Context (read these, nothing else)
- `docs/templates/runbook.md`, `docs/reference/qr.md` (lines 1 to 40), `docs/runbooks/README.md` (lines 1 to 20), `docs/runbooks/models.md` (lines 1 to 25), `packages/tl-modules/models/README.md`, `AGENTS.md` (lines 85 to 100)
may explore: none

## Allowed paths
- `docs/runbooks/viewer-locations.md` (create), `docs/reference/locators.md` (create), `docs/runbooks/README.md`
- `packages/tl-modules/models/README.md`, `AGENTS.md`
- `docs/reports/P2-MOD2/T13b.md` (create)
Not allowed: any code, any ADR, `docs/reference/openapi.json`, generated docs, the module page `docs/modules/models/README.md`.

## Acceptance
```
just check
uv run python dev/tools/audit_docs.py --package models --strict
```
Expected: `just check` clean. The audit checks every backticked path, dotted name and `TL_*` in the models README (it must still pass, and the README stays under 150 lines); if `--package models` is not a name it knows, run it without `--package` and report only findings in the models README. Run each once; paste the last lines. Every path, command and name you write is one you saw in this ticket or checked in the tree; a thing you could not check is left out and named in the report.

## Tests to add
None. Report: deviations first, line counts of the four files, and for each fact above where it went.

## Escalation triggers
Stop and report *Blocked* if: a fact above contradicts a file you read (name both); the models README would pass 150 lines; the audit flags a name you must keep.

## Blocked
(implementer writes here)

## Decision
r5 supervisor: the plan row also listed a README status line; the root README has none (D29), dropped. The ADR-0023 header and the `pset_guards` lines were T13a's. The `docs/modules/models/README.md` page is left for the DONE round (module page text moves with the demo).
