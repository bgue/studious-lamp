# P2-VP2-T06a — docs: the pane, the bridge, personal preferences, the Models page (web side)

Status: staged (r7). Dispatch at C3, after T07, T07b, T07c and T11 are merged (the docs describe what shipped).
Tier: haiku
review: lite
Labels: docs
Depends on: S2, S3, T07, T07b, T07c, T11 merged
Branch: `p2/vp2-t06a-docs-web-pane`
Approver: none

## Goal
A person can find, in the web runbook, the package README and the settings runbook, how the viewer pane is turned on, what each switch does, what the bridge and navigation are, and where the Models list is. The T06 of the plan is split in two by the section 6 check (`T06b` is the Models and uploads half).

## Brief references (pasted rules for docs; the throughline-docs skill is not read by you)
Plain English, present tense, short sentences; no model names or ids; commands in code blocks; each claim true of the code at this commit (read the reports named below, do not guess); no marketing words. A runbook keeps its existing headings. Link, do not copy: the contract is `docs/adr/0033-viewer-host-and-fragment-contract.md`, the kit is `docs/reference/viewer-contract/`.

## What to write
1. `docs/runbooks/web-client.md`: a new section `## The model pane` after `## Scan labels`: (a) the order to switch it on: set `viewer.origin` (company, restart, a separate registrable domain), `viewer.pane.allowed` (company), `viewer.pane.enabled` (per project) with the `tl settings` command shapes in `docs/runbooks/settings.md`; (b) what a person sees: a 40 px rail on the right, nothing loaded until pressed, "Show the model"; (c) the two personal switches on `/web/me/preferences` and "Turn off for me" in the rail menu; a company lock shows the switch fixed; (d) what off means (no rail, no frame, `/pane` empty; the CSP still names the viewer origin); (e) navigation: off by default, the project flag `viewer.navigation.enabled`, the person's own switch; (f) the browser keeps two keys (`tl.viewer.open`, `tl.viewer.width`), cleared at sign-out; (g) the fake host page `dev/viewer-kit/fake-host.html` for the viewer's builder, and `just test-js`. Troubleshooting rows: pane missing (the four conditions, in the order the code checks them), frame blank (origin and entry path), a viewer message ignored (the bridge drops anything not in the twelve types).
2. `packages/tl-web/README.md`: in `## Layout` the rows `pane.py`, `preferences.py`, `static/viewerbridge.js`, `static/viewerprefs.js`; in `## Pages` the lines `models` (`/web/p/{project}/models`, `?status=`, `?storage=`), `/web/p/{project}/pane`, `/web/me/preferences`.
3. `docs/runbooks/settings.md` (or the settings reference table it points to; find where `ui.tui.*` rows are listed, grep): rows for `ui.web.viewer_pane` and `ui.web.viewer_navigation` (scopes platform, company, project, user; default true and false; lockable; effect live; who may set) and the five `viewer.*` rows.

## Context (read these, nothing else; at most 6)
`docs/reports/P2-VP2/S2.md`; `docs/reports/P2-VP2/S3.md`; `docs/reports/P2-VP2/T07.md`, `T07b.md`, `T07c.md`; `docs/reports/P2-VP2/T11.md`; the three target files.
may explore: `schema/settings/platform.yaml` (the rows, to copy descriptions)

## Allowed paths
- `docs/runbooks/web-client.md`; `packages/tl-web/README.md`; `docs/runbooks/settings.md` (or the one reference file step 3 finds)
- `docs/reports/P2-VP2/T06a.md` (create)

## Acceptance
```
just check
just gate packages/tl-web/tests/test_web_imports.py
```
Expected: clean, `gate: PASS` (a docs check, if `just check` has one for links, passes). Paste the last lines.

## Tests to add
None (docs); the reviewer checks each claim against the named reports.

## Escalation triggers
Stop and write *Blocked* if a report and the code disagree (say which line), or a setting key is not in `platform.yaml`.

## Blocked
(implementer writes here)

## Decision
r7 supervisor: split of the plan's T06 (about 8 files) into T06a web and T06b models and uploads. The ADR decision 5 amendment (D36) and the DONE-list carries are the DONE round's, not these tickets'.
