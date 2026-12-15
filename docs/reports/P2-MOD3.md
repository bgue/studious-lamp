# Report P2-MOD3: create a record from a model fragment, and the reverse read

Status: done at C4 (round 5, 2026-12-15). Base `aa5c5dd2f` (head of `p2/mod2`), branch `p2/mod3`, head `f621bee67` plus the T7c docs merge and this docs commit. Not merged to trunk (the tranche release does that). Written from `docs/tickets/P2-MOD3/STATE.md` and `docs/reports/P2-MOD3/`. Plan: `docs/tickets/P2-MOD3/README.md`; contract: ADR-0033 decisions 3, 6, 7, 7a, 9.

## Deviations from the plan (first)
- **Points: no cut, overrun accepted.** Plan 4.75 (tranche row 3.75 plus the moved tail 1.0), bottom-up 6.1, actual about 7. The reserve was already spent. The owner decided on 2026-12-13 (Q3, STATE D14): the full plan stays, the overrun is accepted, it is a note on the STATUS line and not a blocker. Counted from plan rows, not measured.
- Split at the section 6 check: T9b into T9b1 (client) and T9b2 (route); T7 into T7a, T7b1, T7b2, T7c (one ticket was about 1 000 lines, D26); T4e (attach-view route) came out of T4a. T9a folded into piece S4.
- The web `viewer/records` stays a POST (D17: the shipped bridge posts it with CSRF); the data read is the API GET, so the twin walk reaches the function. ADR text amended in T7c.
- Added after the plan: PINFIX (stale pins the whole-suite run found) and SEC-F1 (security review). Both are orchestrator slices; the SEC-F1 reverse and forward read fix went beyond the write guard (ruling 13).
- Demo clause 4 "reader of the model but not the IWP" is not buildable: no `awp` type is a confidential source (S3 finding). It is proved by `test_web_create_fragment.py`. T7b2's `nav` arm "ipetrov at MDL-0002" is not run: the seeded punch xref has no scope or element. Both are in DEFERRED.
- The error code of a refused snapshot attach changed from `models_rule` to `upload_missing` (status stays 422), by one row in `tl_api/errors.py` (PINFIX).
- Not in the tree: `MCPREAD` S1 (MCP calls read at the actor's own clearance) was merged on `p2/mod2` by another job (`e846357db`) and brought in at `b72689991`. T6 followed it.

## What you can now do
- Select a place in the viewer and press Create: the web opens the create form for a labour, material or general requisition, a punch item, an RFI or an inspection, with the place filled from rows the person can read (the linked IWP or CWP, the `area`). On submit one unit writes the record, its `xref`, a `models.Viewpoint` (with the snapshot) and any photos, or nothing.
- Press "Attach a model view" on a record page: `AttachView` replaces the record's `xref` and adds a Viewpoint.
- An agent files `propose_create_from_fragment`; a person accepts; the write runs as that person. An agent never holds `models.annotate`.
- Ask "which records mention this place" from the viewer's navigate message (off by default): `GET /projects/{project}/locations/records`, 50 rows a page, keyed cursor, one fixed text for no row, a hidden model and a missing one answer alike.

## What was built
| Items | Kind | Result |
|---|---|---|
| S1 | piece | `CreateFromFragment` and `AttachView` (word `models.annotate: user`), `models.annotate`, the nested-only `RaiseTechnical` row, `attach_snapshot` seam, 7 Models commands |
| S2 | piece | upload kind `snapshot`, bounded re-encode (2 MiB, 4 096 px), slot `snapshot` on the Viewpoint, start-up `configure` in API, MCP and CLI |
| S3 | piece | `prefill_for_fragment`: readable rows only |
| S4 | piece | `referrers`, `GET .../locations/records`, `ClientInterface.referrers`, keyed cursor, the cap and fixed texts |
| T4a, T4b, T4e | tickets | create forms from a fragment (three requisition rows, punch, RFI, `PlanInspection`), attach-view web route |
| T5 | ticket | `handover.js` hook (upload, arm the next "New" form, post attach-view) and the record-page button |
| T6 | ticket | MCP `propose_create_from_fragment` (agent allow line, a supervisor registry line) |
| T9b1, T9b2 | tickets | `WebReadClient.referrers`, `POST /web/p/{project}/viewer/records` |
| T7a, T7b1, T7b2, T7c | tickets | seeds, `P2-MOD3.sh`, drivers `p2_mod3_demo.py` and `p2_mod3_views.py`, docs (ADR-0033, runbook, Models README; the `AGENTS.md` row was held by T7c and written at r5) |
| PINFIX, SEC-F1 | slices | pins and the `upload_missing` row; the scope-class fix |
Totals: 4 pieces, 11 tickets, 2 slices merged; none abandoned. 87 commits, 150 files, +15004/-247 since base (to `f621bee67`).

## Demo
```
just demo P2-MOD3                                 # both backends, clauses 1 to 9
CLAUSES="1 2 3 4 7" TL_DEMO_BACKENDS=sqlite just demo P2-MOD3
```
Clauses 1, 2, 3, 4, 7 passed on sqlite at T7b1 (a live run with T7a merged in, postgres not run). Clauses 5, 6, 8, 9 passed on sqlite (217 s) and on postgres (1446 s) at T7b2. The whole script, all nine clauses, on sqlite and postgres at DONE: pass (1784 s).

## Gates
- `just check` exit 0 after every merge; piece gates passed on their named paths (sqlite 1341 for S1, 197 for S2, 119 for S4; `gate-pg` on each piece's own files).
- The first whole-suite run on `3a6c16952` found stale pins the piece gates did not name (route set, error table, command counts, held-upload callers, offline drafts) and one xdist collection mismatch; PINFIX moved them (`just gate` on the seven files: 797 passed).
- SEC-F1: `just gate` on seven paths 733 passed; `gate-pg` on five files 479 passed; twin walk 10 passed, 4 xfailed, api pin unchanged.
- Mutation: every piece sentinel plus 5 targeted mutants killed (S1 one survivor killed after a test; SEC-F1 one survivor killed after a test).
- Whole-suite `just gate` at DONE (76 parts): green except three stale pins (the web import allow-list for `tl_core.locators.contract`, and `AttachView` undecided in the proposable ratchet on two services tests); fixed in PINFIX2, rerun of `tests/services`, `test_web_imports.py` and the models spec test: 728 passed. `just gate-pg packages/tl-modules/models/tests`: 1086 passed (3065 s).

## Security
One fresh review over `aa5c5dd2f..head` with the `p2/mcpread` merges out of the range. F1 MD: a scope stricter than the record leaked its title through the `xref` label; fixed at `c04f67012` and `d24f35e09` (merge `c46661920`): the guard compares the scope class too, and both reads (reverse `referrers`, forward `locations_for`) drop the scope part for a reader who cannot read the scope; tests for five readers, mutants killed. F2 LO: no process-wide limit on concurrent snapshot re-encode children, DEFERRED. Piece reviews earlier: S2 F1 (a held snapshot id must not take the photo path) fixed in `photo_attach.py`; S2 F2 (cross-kind dedupe) deferred. Sec rows Sec1, Sec4, Sec6, Sec7, Sec11, Sec12, SecA and SecB are covered by the tests named in the piece reports.

## Pins moved
Twin walk api 1281 to 1284 in S4 (the new GET with three variant calls per reader); mcp 834 unchanged. `docs/reference/openapi.json` regenerated (S1, S4), baseline untouched. Access words 102 to 103 (S1). Models commands 5 to 7 (`test_module_spec`, tl-api proposal and command counts). Web mirror count 62 to 63 (T9b1). Error table row `upload_missing` (PINFIX).

## Approvals taken
Recorded in `docs/reports/APPROVALS.md`: gate 3 for S1 (the command and `models.annotate: user`); gate 8 for S4 and T6; gates 3 and 4 for S2; human PR approvals for S1 to S4, T4a, T4b (after a hold), T4e, T5, T6, T9b1, T9b2 and SEC-F1. The STATUS line is the orchestrator's.

## Deferred
Rows in `docs/build-spec/DEFERRED.md`, section "P2-MOD3 follow-ups": scan over the cap gives no cursor; cross-kind dedupe; re-encode concurrency (F2 LO); the Phase 3 outbox must refuse `PlanInspection` (D5); the twin walk does not walk the reverse read's rows (Q7); no demo for "model but not the IWP"; the MDL-0002 nav arm needs a seed; a later reclassified record keeps the old label text; the TUI embedded runtime does not wire `snapshot_attach.configure`; optional test tightening (T4b F1 F2, T4e F1 F2); the MOD-2 S6 not-checked row after S1.

## Learnings
`L-P2-MOD3-1` to `L-P2-MOD3-7`: stale pins outside a piece gate; worktree ids that collide; a driver that cannot run the demo; the scope-versus-record class gap; non-deterministic param ids; a restart kills detached gates; docs tickets that name unmerged files.

## Next
Orchestrator (done): T7c merged, whole-suite gate, `gate-pg`, demo both backends, STATUS line with the points note (plan 4.75, actual about 7, owner decision "no cut"). Owner questions open: Q8 (cursor inside the cap), Q9 (the attach button shows to every reader of the pane).
