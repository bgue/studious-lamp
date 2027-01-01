# T4: demo P2-READY, runbooks, DEFERRED rows

kind: piece | tier: builder (a demo of six clauses is past the ticket size) | review: full
Branch `p2/ready-t4` | Worktree `/home/user/wt/ready-t4` | after `S1` to `S6`, `T1` to `T3` are merged

## Read
`docs/tickets/P2-READY/README.md` (Demo, Sec, Decisions), `docs/reports/P2-READY/*.md` (what each unit really built),
`dev/demos/P2-REGISTER.sh` (shape: backends, `CLAUSES`, `PASS clause N:` lines) and `p2_register_demo.py`,
`throughline-docs` skill. `docs/adr/0103-*.md` (do not edit).

## Demo `dev/demos/P2-READY.sh`, driver `dev/demos/p2_ready_demo.py`
SQLite and Postgres (`TL_DEMO_BACKENDS`), over HTTP, MCP and CLI; each clause prints its `PASS` line only after the check.
1. A permit past its time reads Lapsed on the API record, MCP record, search, `tl record show`, `tl wf show`.
2. Two visible acts and one hidden in a burst: the lower reader sees one card counting 2; a hidden-only burst shows
   no card. A card of an `Enrichment` or `Action` event on a restricted record is absent for that reader.
3. A plain step recorded with "Done on" yesterday is dated yesterday.
4. `%00` in a project answers 422; a void reason holding a record id is refused with the fixed text, the same for a
   hidden id and a never-made one.
5. The check page links to the sheet and photos; a reader without access gets no link.
6. A route change shows its travelers in the impact report; a failed calibration with no usable route is recorded.
Where a merged unit differs from its spec, the clause tests what was built and the report says so.

## Runbooks (a few lines each, only what a person must now know or do)
`api-and-mcp-dev.md` (status says Lapsed; filters use the stored state), `rebuild-projections.md` (the feed rebuild of
S2, if S2 did not write it), `route-and-assign.md` (Done on; check-page links; ids refused in free text),
`schema-package-change.md` (travelers in the impact report), `inspections.md` (failed calibration is always recorded;
the forms screens send no instruments), `technical-register.md` (the set-class refusal, if S6 part B was built).

## `docs/build-spec/DEFERRED.md`
Delete the rows this increment closed, each checked against the merged code: `permits.kinds` classify, set-class,
null character, free-text ids, "Done on", lapsed permit, feed cards, calibration route that cannot be started.
Keep the pickers row. Add: a hidden event still moves or splits a visible card (closing it needs a time column on
`cur_feed_tags`); module views that print another record's stored status, and text-channel replies; agents' two gaps
(ADR-0103 row 5); `submission_page` of the terminal ignores `lookups`, so a record answer may print a stored id
(check, then fix or record). Rows a unit report asks for.

## Allowed paths
`dev/demos/{P2-READY.sh,p2_ready_demo*.py,p2_ready_world.py}`, the named runbooks, `docs/build-spec/DEFERRED.md`,
`docs/reports/P2-READY/T4.md`. No product source: a clause that fails is returned as a finding, not fixed or dropped.

## Gate
`just check`; `just demo P2-READY` on both backends, once. A `tests/tools` pin on demo scripts that fails is reported.
