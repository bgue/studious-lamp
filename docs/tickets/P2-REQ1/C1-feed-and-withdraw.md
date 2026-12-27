# P2-REQ1 C1: feed cards of records that hide through another record; withdrawing a check's constraint   kind: piece   review: full   tier: builder

Base `p2/register`, branch `p2/register-req1-c1`, worktree `/home/user/wt/register-req1-c1`. Source: security review of S3 (F4 to F7). Beside S3, S4, P2-QUAL U1a: not their files.
Gate A-REQ1-5 (owner class: ADR-0024 amendment, behaviour of `WithdrawConstraint`).

## Fault 1 (feed)
`tl_core/feed/cards.py` `subjects_of` tags a card with its stream's record only for `Record.*`, `Pset.*`, `Workflow.*`, `Link.*`, `File.*` and streams of a type with its OWN class (`confidential_stream_types`). A type that hides through another record
(`confidentiality.subject_links()`: every `ModuleSpec.subjects` row and the core rows, `core.Constraint` among them) gives an untagged card, which no class filter can hide. Proof: a shortage on a requisition of a restricted IWP shows the lowest reader
`svc:requisitions raised a constraint`.
1. `subjects_of`: an event of a stream whose type is a declared `SubjectLink.record_type` (core rows included) is about `[event.stream_id]`. One cached set, read as `confidential_stream_types` is (a module imports the projections: keep the late import). `Link.*` and `File.*` keep their own rule.
2. Check every card path: a card that folds several events of one actor (`extend`) with one hidden and one visible record: count and text must not tell of the hidden one (what do the class-carrying types do today? the same). Unread counts, digests, the stream, the web and terminal feed, the MCP feed.
3. A type whose events name no record on its own stream, if one exists: list it.
4. Existing cards are a projection: say in the report which rebuild tags the old ones (`--only ...`) and add the line to `docs/runbooks/record-subjects.md`.
5. A test that walks every declared subject type (as `tests/property/test_record_subject.py` does) and fails if a type gives an untagged card, so a new module cannot reopen this.

## Fault 2 (withdraw)
`handle_withdraw_constraint` asks only `core.constraint.edit`; clearing or waiving a constraint that a check raised asks more. A `user` refused on the clear withdraws it and starts the work.
6. A constraint whose `source` is not `manual` is withdrawn only by a holder of `core.constraint.waive` (the refusal text of the waive). A manual one stays as it is. Check every caller (awp engine, API, MCP, terminal and web offers: no offer of a withdraw that is refused; proposals).
7. ADR-0024: "Amendments (2026-12-27)" with this rule in one line. Do not touch other lines.

## Fault 3 (payload references)
8. `tl_core/intent.py` `PAYLOAD_REFS["materials.StockLot"]["StockLot.Moved"]`: add the record ids the payload carries beside `iwp_id`, `requisition_id` (cost code, MTO line, from and to location; read `StockLotMovedPayload` for the names). A case each in `tl-core/tests/test_payload_refs_phase2.py`.
   Take the shape the row already uses; if dropping a required key breaks a reader (materials views, lake silver, history rendering), stop and report that key. S3 edits another row of this dict: keep the diff small.

## Tests (both databases)
The reviewer's probe (`scratchpad/hsqls`-style, path in the dispatch) as real tests: lowest reader's feed after a short fulfil or a hand-raised constraint on a requisition of a restricted IWP holds nothing; a cleared reader sees the cards; the same for one punch item, one assignment and one inspection whose subject is restricted.
Withdraw: edit holder refused on a check constraint, allowed on a manual one; waive holder allowed; no offer where refused. Mutants: sentinel plus 4 (subject types out of `subjects_of`; core rows left out; source check removed; one payload path dropped).
## Allowed paths
`packages/tl-core/src/tl_core/{feed/cards.py,constraints/**,intent.py,modules.py (a cached helper only)}`, offers of the constraint commands where they are made, tests beside them, `docs/adr/0024-*.md` (the amendment), `docs/runbooks/record-subjects.md`, `docs/reports/P2-REQ1/C1.md`.
**Not touched:** `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of `tl-web` (owner's own work); `packages/tl-web/tests/test_web_imports.py` is never edited; no schema; no baseline, pin manifest or permission snapshot refreshed (list what is needed).
## Gates
`just check`; `just gate packages/tl-core/tests tests/confidentiality tests/services`; `just gate-pg` on the test files changed and `tests/confidentiality`; `just pins`. The whole suite runs hosted after the hand-back.
## Stop and report
The hidden-SQL pin moves; a feed statement needs more than one query for a page; a test shows that a class-carrying type leaks through a folded card today (report it, then fix it the same way).
