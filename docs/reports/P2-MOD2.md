# Report P2-MOD2: the model thread (xref, locators, viewer open, locations panel)

Status: done (C4, round 9, 2026-12-13). Base `b0fc90239` (head of `p2/vp2`), branch `p2/mod2`, head `f459cafb5` plus this docs commit; trunk `main` `570ad3aa8`. Not merged to trunk (the tranche release does that). Written from `docs/tickets/P2-MOD2/STATE.md` and `docs/reports/P2-MOD2/`. Plan: `docs/tickets/P2-MOD2/README.md`; contract: ADR-0033, ADR-0023.

## Deviations from the plan (first)
- The tail moved to MOD-3 at r2: reverse read, create from a fragment, Sec12 (D9). Not built here.
- S7 was promoted from ticket T01 to a piece (access word, hidden-or-missing order; D23). T02, T06 and T13 split into a/b; T11 into four tickets T11a to T11d (seeds, script, driver places, driver tui) by the section 6 check.
- T09 (open-in-browser key and launcher) folded into T08; the TUI prints the address from `api.public_base_url` only (D36). T10 cut back to seeding through the handler, no `xref` hit in the walk (D32).
- Added after the plan: T14 (pdf page and box), T15 (over-size file refused before a token), S8 and T16 (security review F1 and F3), and two orchestrator slices FXGUARD (fixtures after the S6 write guard) and PINFIX (three pins S4 left stale).
- Plain http: `packet._url` stays https only; the demo sets an https `api.public_base_url` and rewrites it for curl (D22).
- Demo seeds: documents `P200-300-GA-0901` and `0902`, titles `MDL-0001` and `MDL-0002` (`MDL` is not a document type code; D38, T11a). The script (479 lines) and the tui driver (414) passed the 400-line trigger, accepted.
- Demo clause 9 corrected to ADR-0016 section 3: every MCP caller reads at the lowest clearance, so a controller does not see the restricted model over MCP. Clause 10 checks agent `open.kind` none.
- `docs/` citations of ADR-0029 for module references (`new-module.md`, `AGENTS.md`) are the wrong number and were left alone (D28, D33).

## What you can now do
- Write an `xref` (where a record sits) on six record types; a value that points at a stricter, hidden or missing model or document is refused with one text, on every write path.
- Read `GET /records/{id}/locations` and the MCP tools `get_locations`, `list_models`, `get_model`: the record, then the access word `models.view`, then only visible hits; hidden equals missing, no count, no cursor on an empty page. An agent reads what a person with the same word reads.
- Open a stored model from a hit: `POST /web/p/{project}/viewer/open` answers a packet with short-lived signed URLs; `GET /viewer-bytes/{token}` serves the bytes (range, CORS, one 404).
- See the places on a record page (Locations tab, "View in model", PDF page and box) and in the TUI (Details section, external notice, open address). With the pane off the text stays and the button goes.
- Restricted models are provable: a restricted Models record is in the generic confidentiality walks.

## What was built
| Items | Kind | Result |
|---|---|---|
| S1 | piece | `tl.spatial@1.0.0`: pset `xref`, six promoted columns |
| S2, S3 | pieces | locator contract, registry, fake, `visible_page`; resolver, packet, signed token |
| S4, S5, S6 | pieces | viewer open and bytes route; `xref` locator, `locations_for`, agent allow lines and tools; `ModuleSpec.pset_guards` and the `xref` guard |
| S7, S8 | pieces | the locations route; the guard on every write path |
| T02a, T02b, T06a, T06b, T08, T10, T14, T15 | tickets | embedded and web clients; Locations tab and off-tests; TUI section; walk seed; pdf place; size refusal |
| T11a to T11d, T13a, T13b, T16 | tickets | demo seeds, script, two drivers; docs; ADR row |
Totals: 8 pieces, 16 tickets and 2 slices merged, 1 abandoned (T09, folded). 95 commits, 238 files, +21946/-2458 since base.

## Demo
```
just demo P2-MOD2                                       # both backends, clauses 1 to 10
TL_DEMO_BACKENDS=sqlite just demo P2-MOD2               # 304 s at T11 integration
CLAUSES="1 3" TL_DEMO_BACKENDS=sqlite just demo P2-MOD2 # the clauses S8 touches
```
All ten clauses pass on sqlite and on postgres (postgres about 900 s; its generator alone 562 s). Script `dev/demos/P2-MOD2.sh`, drivers `dev/demos/p2_mod2_demo.py`, `p2_mod2_tui.py`.

## Gates
- `just check` exit 0 after every merge.
- Whole-suite `just gate` on the pre-S8 tree: every part passed except three stale pins (route set, file-read callers, viewer rows), moved by PINFIX (`just gate` on the five files: 190 passed).
- S8: `just gate` on six paths 204 passed; `just gate-pg` on its two test files 235 passed.
- Final rerun after S8 (tl-core tests, `test_module_hooks_api`, models tests, `tests/services`, `tests/confidentiality`, plus `gate-pg` on S8's tests): started by the orchestrator at DONE; its result lines go into the STATUS line, not into this file.
- Mutation: S4fx 3/3; S8 sentinel and 5/5 killed. Every piece had a full review; ticket reviews by risk.

## Security
One review over `b0fc90239..head` minus the `p2/agentread` merges. No HI. F1 MD (`xref` guard only on `SetPsetValues`) fixed in S8, test `test_xref_every_path.py`. F2 LO (locator cursor unkeyed) deferred: the cursor must be keyed before a cursor-emitting locator ships. F3 LO (a record reclassified later keeps its `xref`): ADR-0033 section 7 row (T16) and a DEFERRED row. No further finding on the rows mapped in the plan (Sec1, Sec2, Sec7, Sec8 c and d, Sec10, agent reads). Gates 7 and 8 and the human PR approvals S2, S3, S5, S6, S7, S8 are the owner's, by the `95` lines.

## Points
Plan 5.5 (MOD-2 3.75, PANEL 1.75). Plan-time sum 7.35, 7.9 at r5 against a 7.1 target (Q10 accepted, D27, D33). After that: T11 split about +0.2, S8 0.3, T16 0.05; cut: T09 into T08 (0.1). Over-plan items: S7 over T01 (+0.3), T14 0.15, T15 0.1, S8, T16, T11 split. The sum is about 8.4, inside the Phase 2 tranche reserve (Q6) but over the 7.1 target; counted from the plan rows, not re-measured.

## Learnings
`L-P2-MOD2-1` to `L-P2-MOD2-13` appended: pins move with the piece that adds routes, settings or file readers; guards cover every write path; docs-only gate paths; document type codes and the 0901+ range; portable demo SQL; the 7-hour whole-suite gate; `without_xref_guard`; web import allowlist and mutation to `true`; no-role accounts; fake client keys; Models key None; MCP at lowest; background `just check`.

## Docs
Models module page `docs/modules/models/README.md`, `AGENTS.md` places row (demo path), plan README, 12 DEFERRED rows (section "P2-MOD2 follow-ups"). Runbook and reference came with T13b. Audit gap: five `tl_mod_models` modules undocumented (DEFERRED).

## Next
Merge `p2/mod2` at the tranche release. MOD-3 (`docs/tickets/P2-MOD3/README.md`) may start. Owner questions: MCP at lowest versus "same word, same read"; the over-target points.
