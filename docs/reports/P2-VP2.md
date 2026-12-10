# Report P2-VP2: the viewer pane, Models (lite) and photo upload

Status: done (C4, round 11, 2026-12-10). Base `570ad3aa` (trunk), branch `p2/vp2`, head `fc0e26c2` (pushed; not merged to trunk, that waits for the tranche release). Written from `docs/tickets/P2-VP2/STATE.md` and `docs/reports/P2-VP2/`. Plan: `docs/tickets/P2-VP2/README.md`; contract: `docs/adr/0033-viewer-host-and-fragment-contract.md`; release note for the owner: `docs/reports/P2-VP2/RELEASE-NOTE.md`.

## What you can now do
- Open a collapsed rail in the web shell for a model and image pane. Nothing loads until you press it; it is off until an admin sets a viewer origin and allows it, and anyone can turn it off for themselves on "My preferences" (Narrower and Wider items, remembered width).
- Hand the owner's viewer a contract kit: fragment grammar, twelve bridge message types, sample packets, a fake host page and a constraints sheet. Navigation by model is built and off by default.
- List models and scopes (`tl model`, `tl scope`, a Models page under `/web`). An external model always shows "external, access not enforced by the platform"; a hidden model answers as one that never existed.
- Attach photos to a new punch item or a new RFI on the web create forms. Uploads go through one checked route (JPEG, PNG, WebP by signature, size and rate bounds, held then attached). Held photos leave after 24 hours when `tl file sweep-held` runs.
- A create delivered late with a photo is accepted inside `forms.late_accept_hours_with_photo` (default 168 hours, bounds 72 to 335), refused whole as `too_late` past it, as `upload_missing` when its photo is gone, and written once on a repeated key. A create without a photo keeps 72 hours.

## What was built
| Items | Kind | Result |
|---|---|---|
| S1 | piece, full | fragment parser (`tlf:1` grammar frozen, strict numbers) |
| S2, S3 | pieces, full | viewer host (origin rules, pinned suffix list, CSP, JS bridge) and per-person preferences, navigation, two keys and one gate; mutants 5/5 |
| S4, S5 | pieces, full | Models module, rules, notice and views (hidden equals missing), CLI |
| S6, S8, S9 | pieces, full | photo slot and settings rows; upload route; photo create path (window, replay, attach) |
| T01a to T01d | tickets | kit schema and samples (12 types), kit pages, fake host page |
| T06a, T06b, T18a, T18b | tickets | docs; demo clauses 1 to 8 and the late-delivery driver |
| T07, T07b, T07c, T08, T10, T10b, T11 | tickets | preferences page and rail menu, off-tests, Models routes, read mirrors, Models page |
| T14, T14b | tickets, full | punch and RFI create forms with photos (T14b added word `correspondence.view: read`) |
| T19 to T24 | tickets | outbound-access pin, sweep command, CLI notice, reader pins |
| T25 to T32 | tickets | gate-triage fixes (pins, error rows, walks, moved test world, two TUI snapshots) |
Totals: 8 pieces and 32 tickets merged, 1 abandoned (T14c, inspection form, Q17). 374 files changed since base.

## What was proven
- `just check` exit 0 after every merge.
- Whole suite on the head's tree in two runs. Run 1 at `ac17b39c`: all module parts and tl-api, cli, mcp, schema, core, lake, adapters, extract green except 22 tests, fixed by T25 to T31b and T32. Run 2 (tl-web, tl-tui, tl-testkit, tl-xer, tl-sim, `dev/tests`, the previously red files): 5100 passed, 3 tl-tui failed; 2 fixed by T32, 1 load flake that passes alone 4/4 and again after the merge.
- `just gate-pg` on models, forms, API models and web uploads and models pages: 805 passed.
- Demo `just demo P2-VP2` OK on sqlite and postgres, 8 clauses.
- Reviews: every piece had a full review; S5 and S8 no HI or MD. Security: Sec3 (S2) F1 MD fixed@43516e6f; Sec8 (S3) F1 to F3 LO fixed in T07; wave review `f083d275..e87d17e5` 9 findings: F1 MD (T22), F2 MD (T23), F5 LO (T24) fixed; F3, F4 and S9-L1 went to one hardening row. Mutation: S3 5/5 killed.

## Gate triage (done-gate round)
The 22 red tests were no leak and no regression: 4 pins moved by merged changes, 1 error-table row, 1 walk path value, 1 test warm-up, 1 test-world location rule. None was red on trunk except through this increment's change.
Lesson: a new module, route, error, access word or setting row needs its pin and snapshot updated by the change that moves it, in the same ticket, and the ticket's gate names those directories (L-P2-VP2-1).

## Deviations from the plan
- `captured_at` is used for the late window and not stored (no event field); "Raised on site" moves to SF-CREATE (D27, D37).
- Origin rules and the suffix list live in `tl_core/viewer/`, not `tl-web` (D28, D36; ADR-0033 decision 5 amended).
- Bridge v1 grew to 12 types, with shapes beyond the ADR text in `provided/bridge-messages.schema.json` (D19, D25).
- `RaiseTechnical` (RFI) is in the photo-window set, so the RFI form gets 168 hours, not 72 (D58).
- Split by the section 6 check: T07, T06, T18, T10, T14, T01b, T31 (D20, D32, D39, D42, D50, D61).
- Provided tests and supervisor prose went past the 50-line own-code cap at the orchestrator's request (D23, D34).

## Held, left for later
- The inspection photo form (T14c) is dropped; it needs its own route.
- Off-tests (c) and (d), a class writer for Models records (`check_model_class`, `xref_allowed` must be called by it), a restricted Models record in the generic confidentiality walk (Q19), snapshot re-encode and seeds: MOD-2 or MOD-3.
- Open low findings in `docs/build-spec/DEFERRED.md`: upload hardening (F3, F4, S9-L1, S8 F2 F3), S2 F2 F3, T14 O1 and F1 F2. Texts of S8 F2 F3, T14 F1 F2 and three S6 findings are with the orchestrator (Q18).
- A real viewer run is the owner's sign-off; the release proof is the fake viewer.

## Owner to look at
D52 (navigation offered on a page with no project), D53 (Narrower and Wider menu items), the D25 message shapes, and the fake host's "Navigation on" tick box in a browser against the viewer.

## Learnings
Appended `L-P2-VP2-1` to `L-P2-VP2-5` to `docs/memory/LEARNINGS.md` (pins with the change that moves them, lock and history tests, dependency and import-allowlist traps, CSP header and first-call statements, load-flake triage).

## Docs not yet done
Package README and `AGENTS.md` table rows (Models, web uploads and pane, `tl file sweep-held`) and the README status line are not written in this round; the orchestrator or the next docs ticket takes them.

## Next
Next tranche wave per `docs/build-spec/tranche-2026-12-08.md`: MOD-2 (class writer, restricted-model demo), then merge `p2/vp2` to trunk at the tranche release and add the STATUS.md line.
