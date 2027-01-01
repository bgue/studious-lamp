# P2-WEB-B STATE  r=0 base=b78c5ab05 C=C0 ck=- gate=n/a wt=/home/user/wt/web-plan-b

## BOARD
B-T00 t todo f - stubs, walk; held B-G1
B-T01 p todo f - read mirrors; W0, held B-G1
B-S1 p todo f - demo red; W0
B-T02 t todo f - proposals; W1 on t00
B-T03 t todo f - weeks; W1 on t00
B-T04 t todo f - commercial; W1 on t00
B-T05 t todo f - submissions; W1, spec unwritten
B-T06 t todo f - tags; W1, spec unwritten
B-T07 t abn - - folded into B-T08
B-T08 t todo f - look-ahead; W2, spec unwritten
B-S2 p todo f - week acts; W2, spec unwritten
B-T09 t todo f - today entries; W3, spec unwritten

## DEC
D1 2027-01-01 12 units; intake, evidence trail, certified, checklists, toolcrib dropped; README table
D2 2027-01-01 read pages offer no action in list or panel; acts stay on the record page; README
D3 2027-01-01 proposals and form decisions held (B-S3) until B1/B2; README
D4 2027-01-01 week acts need their own POST route; its walk row is in B-G1; README
D5 2027-01-01 plan check: all 15 accepted; README Plan check, rules for B-S2

## SEC

## OPEN
Q1 gate B-G1 (README block) needs owner raised r0
Q2 B1..B4 defaults stand unless owner answers needs owner raised r0

## NEXT
1. Dispatch B-T01, B-S1, B-T00 (T00 built, not merged). Ask B-G1 once.
2. W1: B-T02, B-T03, B-T04 on t00 with T01 merged in.
3. Then write specs T05, T06, T07.

## REFS
Specs docs/tickets/P2-WEB/B/*.md. No provided tests or stubs committed (B-T00 makes the stubs).

## TRAPS
The whole tl-web suite takes 34 min: units run the files they name.
A new worktree needs `uv sync` first; a stale venv lacks the kit registers.
Demo seed today is 2026-11-06.
