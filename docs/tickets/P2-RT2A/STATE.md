# P2-RT2A STATE  r=1 base=f20af28c5 C=C0 ck=0 gate=n/a wt=/home/user/wt/rt2a-u5

## BOARD
U5 p mrg f 8398d728a web records with form and photo
U1a p blk f - waits G0 (ADR-0070)
U1b p blk f - waits G0, U5
U2 p blk f - after U1a, U1b
U4 p blk f - after U1 stubs
U3a p blk f - after U3b, register callers
U3b p blk f - after U1b, U2, register U3a
T0-T8 t todo - - written after their interfaces merge

## DEC
D1 2026-12-25 U5 is independent of QUAL U2a and ADR-0070; late window (ADR-0070 d8) cut from it (U5-web-evidence.md).
D2 2026-12-25 U5 photos attach to the traveler with no file slot, so no schema change; G4 (WINDOWED) not needed by U5.

## SEC
none

## OPEN
Q1 answered 2026-12-30: ADR-0070 and all 12 defaults accepted; G0 is met. Default 12 (quality groundwork on a shared line) is met by `p2/register`, which holds it; `main` waits for the tranche release
Q2 late window (168 h with a photo): small piece after G0 needs orch raised U5

## NEXT
1. Dispatch U5 (builder, review full).
2. Re-plan on today's base (kit, quality, register, completions), then U1a.
3. When U5 and register T11 share a base: register demo clause 5a records from the web.

## REFS
`README.md` (units, waves; its "ADR-0051 proposed" line is stale: accepted), `docs/adr/0070*`, `OWNER-QUESTIONS.md`.

## TRAPS
`PendingUploads.release` deletes the object before commit (DEFERRED): release only after the command.
