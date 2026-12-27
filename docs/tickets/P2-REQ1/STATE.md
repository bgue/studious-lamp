# P2-REQ1 STATE  r=1 base=53552ab95 C=C0 ck=- gate=n/a wt=/home/user/wt/req1-plan

## BOARD
S1  p mrg f 6e9535025 materials reads, dependency
S2  p mrg f 1ad5b598f event, start guard, demo stub
T01 t mrg f c985f92db quantity and unit; after S1
S3  p todo f - fulfil and shortage; spec next round
S4  p todo f - readiness check; spec next round
S5  p todo f - hidden pins (was U4p)
T02 t todo f - reads: view, API, TUI, web, MCP (was U4t)
T03 t todo f - tl req fulfil, ACTION_UI row (was T1)
T04 t todo l - docs, runbook, DEFERRED, ten clauses (was T3)

## DEC
D1 2026-12-27 Base p2/register; unit branches p2/register-req1-<unit>. README "Re-plan r1".
D2 2026-12-27 Q1-Q12 are answered "use defaults" (APPROVALS 2026-12-19); ADR acceptance rides S2's commit.
D3 2026-12-27 Requisition.Fulfilled grows additively: shortage_qty stays, optional, never written; short_lines, feed_policy optional.
D4 2026-12-27 Material line: qty > 0, <= 3 decimals, <= 1e9; unit matches the item's ignoring case and is stored as the item's.
D5 2026-12-27 Materials surface also has item_facts and po_cover; Coverage carries po_lines; pick_fifo takes uom.
D6 2026-12-27 Pick skips lots of another unit and hidden or voided lots, locations and MTO lines.
D7 2026-12-27 Own-package reservations first across all lots, then free stock (design 2.2, clause 3).
D8 2026-12-27 Fulfil always appends Requisition.Fulfilled, also when nothing was issued (replay is stale).
D9 2026-12-27 No shortage clear at start or completion (the guard makes it dead code); clear on full fulfil and cancel.

## SEC
none

## OPEN
none

## NEXT
1. Dispatch S1 and S2 (two builders, no shared file). T01 after S1 is merged.
2. Owner batch at C1: A-REQ1-1 (S2), A-REQ1-2 (S1), A-REQ1-3 (T01).
3. Next round, after S1 and S2: specs S3 and S4 from README "For wave 2" and design 2, 4, 5 with D3-D9.
4. S3 spec also: two-thread test on both databases, delegation_marks and proposable_exclusions rows, agent count pin,
   requisitions command base `meta`, the company-scope cost code refusal, restricted-IWP shortage test.
   Also: at most 200 movements in one batch (MAX_MOVEMENTS; a pick list can be longer), a consumable needs a cost code,
   and `views.stock(subtree)` through a hidden parent (DEFERRED).
5. Merge of S2 beside P2-QUAL U1a: `just gen`, never hand-merge generated files; uv.lock keeps both edits (S1).

## REFS
`README.md` (units, demo, Re-plan r1), `S1-materials-reads.md`, `S2-schema-workflow-stub.md`, `T01-line-rules.md`,
`provided/test_line_rules.py`, `docs/build-spec/module-designs/req-1-stock-fulfilment.md`, ADR-0060.

## TRAPS
The worktree /home/user/wt/req1-plan has no .venv; `just check` was not run on the plan commit (docs only).
Envelope-only items in tests have no cur_materials_project_item row: T01 leaves such a line as sent.
