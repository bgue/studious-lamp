# P2-RT2A STATE  r=2 base=b9d201c3f C=C0 ck=0 gate=n/a wt=/home/user/wt/rt2a-plan

## BOARD
U5 p mrg f 8398d728a web records with form and photo
S1 p mrg f f551c5657 step guards
S2 p disp f d88340533 crew record; hosted run going
S3 p todo f - after S1, S2
T1 t todo f - demo 1-3, written after S3
T2 t todo f - web crew offer, after S3
S4 p todo f - decline, counter; after S3
S5 p todo f - on way, site, missed
T3 t todo f - web decline, counter forms
T4 t todo f - web way, site, missed forms
T5 t todo f - demo 4-6
T6 t todo l - docs, DEFERRED rows
S6 p todo f - reconfigure, location; slice 3
S7 p todo f - agents; slice 4
S9 p todo f - 7-day window; after S1
S8 p todo f - adoption break; last

## DEC
D1 2026-12-25 U5 is independent of QUAL U2a and ADR-0070; its late window was cut (now S9).
D2 2026-12-25 U5 photos attach to the traveler with no file slot, so no schema change.
D3 2026-12-30 re-plan r2 (README) wins: 4 slices plus the adoption break; old units and file-order tables void.
D4 2026-12-30 crew is a kit record beside the hand-written assignment (quality pattern); crew CLI, routes, screens free.
D5 2026-12-30 guard phases record, confirm, waive; refuse asks the set rule only, never the open line (Q13).
D6 2026-12-30 refused set = members of any window day plus who accepted or marked done (stricter than ADR-0070 d2).
D7 2026-12-30 refused set is per step, any attempt (lines store no attempt); same as RT-1.

## SEC
none

## OPEN
Q13 cancel a done assignment; needs owner raised r2 (default built in S1)
Q14 free crew screens against default 11; needs owner raised r2 (default: keep)

## NEXT
1. Plan checked 2026-12-30, 17 findings taken. Integration branch is `p2/register`; merge the plan there, then cut the piece branches.
2. Dispatch S1 and S2 (builder, review full), each in its own worktree.
3. Merge S1, S2; dispatch S3.
4. After S3: supervisor round writes T1, T2, S4, S5.

## REFS
`README.md` "Re-plan r2", `S1-step-guards.md`, `S2-crew-record.md`, `S3-crew-assignee.md`, `OWNER-QUESTIONS.md` "New",
`docs/adr/0070*`.

## TRAPS
`PendingUploads.release` deletes the object before commit (DEFERRED): release only after the command.
After S1 merges, run `uv sync --all-packages` in every worktree: without the new entry point record and confirm are refused.
Never two gates at once in one worktree; `-n 2 --dist loadfile` for tl-web, tl-cli, tl-api, never for tests/tools.
COMPLETIONS slice 1b will edit `route/handlers/confirm.py` too: one open branch on that file at a time.
