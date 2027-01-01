# P2-WEB-B STATE  r=1 base=b78c5ab05 C=C0 ck=- gate=n/a wt=/home/user/wt/web-plan-b

## BOARD
B-T00 t mrg f - stubs, walk; B-G1 yes
B-T01 p mrg f - read mirrors; B-G1 yes
B-S1 p mrg f 2917d07ce demo; green on both databases
B-T02 t mrg f - proposals; W1 on t00
B-T03 t mrg f - weeks; W1 on t00
B-T04 t mrg f - commercial; W1 on t00
B-T05 t mrg f - submissions; W1, spec ready
B-T06 t mrg f 865014097 tags; W1, spec ready
B-T07 t abn - - folded into B-T08
B-T08 t mrg f ecaafbd39 look-ahead; W2, spec ready
B-S2 p mrg f 4498d59c5 week acts; W2, spec ready
B-T09 t mrg f 167ec4b94 today links; W3
B-T10 p mrg f e2d63122e phone and record page polish
WB-fix p mrg f 4feaa59ed review of the range: F1 F2 F3 and two of the second read fixed

## DEC
D1 2027-01-01 12 units; intake, evidence trail, certified, checklists, toolcrib dropped; README table
D2 2027-01-01 read pages offer no action in list or panel; acts stay on the record page; README
D3 2027-01-01 proposals and form decisions held (B-S3) until B1/B2; README
D4 2027-01-01 week acts need their own POST route; its walk row is in B-G1; README
D5 2027-01-01 plan check: all 15 accepted; README Plan check, rules for B-S2
D6 2027-01-01 submissions: no Open link, record answers shown via lookups; B-T05
D7 2027-01-01 tags say they carry no class; B-T06

## SEC

## OPEN
(B-G1 approved by the owner 2027-01-01; B1 to B4 go on with the defaults)

## NEXT
1. Dispatch B-S1 if not done; W1: B-T02 to B-T06 off p2/register.
2. W2: B-T08, B-S2 (after B-T03 mrg). W3: B-T09.
3. DONE: docs, full gate, demo both backends, one review of the range.

## REFS
Specs docs/tickets/P2-WEB/B/*.md. No provided tests or stubs committed (B-T00 makes the stubs).

## TRAPS
The whole tl-web suite takes 34 min: units run the files they name.
A new worktree needs `uv sync` first; a stale venv lacks the kit registers.
Demo seed today is 2026-11-06.
