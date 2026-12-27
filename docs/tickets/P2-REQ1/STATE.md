# P2-REQ1 STATE  r=2 base=523f63ca5 C=C0 ck=- gate=n/a wt=/home/user/wt/req1-plan2

## BOARD
S1  p mrg f 6e9535025 materials reads, dependency
S2  p mrg f 523f63ca5 event, start guard, demo stub
T01 t mrg f c985f92db quantity and unit
S3  p disp f 826d0071c review: tests only; fulfil and shortage; spec written
S4  p disp f - readiness check, seed; beside S3
T06 t mrg f done stock() hidden places; test provided
C1  p disp f - feed cards, withdraw, payload refs (S3 review F4-F6)
S5  p todo f - hidden pins, clause 8
T02 t todo f - reads: view, API, TUI, web, MCP
T03 t todo f - tl req fulfil, ACTION_UI row
T04 t todo l - docs, runbook, DEFERRED, clause 7, all ten

## DEC
D1 2026-12-27 Base p2/register; unit branches p2/register-req1-<unit>. README "Re-plan r1".
D2 2026-12-27 Q1-Q12 "use defaults" (APPROVALS 2026-12-19); ADR accepted in S2's commit.
D3 2026-12-27 Requisition.Fulfilled grows additively: shortage_qty stays, never written.
D4 2026-12-27 Material line: qty > 0, <= 3 decimals, <= 1e9; unit is the item's.
D5 2026-12-27 Materials surface also has item_facts and po_cover; pick_fifo takes uom.
D6 2026-12-27 Pick skips other units and hidden or voided lots, locations, MTO lines.
D7 2026-12-27 Own-package reservations first across all lots, then free stock.
D8 2026-12-27 Fulfil always appends Requisition.Fulfilled, also with nothing issued.
D9 2026-12-27 No shortage clear at start or completion; clear on full fulfil and cancel.
D10 2026-12-27 Fulfil reads materials as the lowest viewer: nothing stored is hidden from a reader. README r2.
D11 2026-12-27 PAYLOAD_REFS drops a pick classed later, quantities stay; residual accepted. S3 step 5.
D12 2026-12-27 S3 one piece; MAX_ISSUES 200 in requisitions, asserted equal to materials.
D13 2026-12-27 Seeded material requisitions never serve an IWP; no named set. S4.
D14 2026-12-27 coverage takes work_package_id; covered means available >= short quantity. S4.
D15 2026-12-27 The readiness check also watches materials.StockLot. S4.
D16 2026-12-27 Demo clause 7 moves to T04 (S4 runs beside S3).

## SEC
F1 MD open Fulfilled payload ids unredacted (S2 review); S3 steps 2e, 5.
F2 LO open restricted-IWP start must answer as unknown id; S3 test.

## OPEN
none

## NEXT
1. Dispatch S3, S4, T06 (no shared file). At most two heavy test runs at once.
2. Owner batch: A-REQ1-1 (S2), -2 (S1), -3 (T01, then S3 with D10), -4 (S4 with D14).
3. Merge order: T06, S3, S4. Beside P2-QUAL U1a and Q1: `just gen`, append toml rows.
4. S4 after S3: merge `p2/register` into S4 first; its hand-set `lines_json` test stays.
5. Next round: specs S5, T02, T03; T04 last.
6. Baselines not refreshed: event-schemas compat (S2, `just compat-update` is the orchestrator's).

## REFS
`S3-fulfil.md`, `S4-readiness.md`, `T06-stock-hidden.md`, `provided/{test_line_rules,test_stock_hidden}.py`,
design `docs/build-spec/module-designs/req-1-stock-fulfilment.md`, ADR-0060 (with amendments).
S2 reviewer's proof (session scratch, may vanish): `scratchpad/req1s2-review/test_leak.py`.

## TRAPS
The plan worktree has no .venv; `just check` not run on plan commits (docs and a provided test only).
Envelope-only items in tests have no project item row: T01 leaves such a line, S3 refuses its fulfil.
