# P2-QUAL STATE  r=7 base=f20af28c5 C=C0 ck=0 gate=n/a wt=/home/user/wt/qual

## BOARD
U0a p mrg f 4bab63531 route subjects, `applies_to.subtype`
U0b p mrg f 1c33734d8 route acts; security re-check pass
t1 t mrg f 268bd34db record_id only
U1a p blk f 8d2f6404a measuring part merged; Issue row waits HSQL-S2
U2a p disp f - spec ready: d5 to d7, open paths
U2c p disp f - depth rule for all writers (leak)
U1b p todo f - after U1a; kit
U2b p todo f - after U1b, U2a; now owns d3, d4
U3a p todo f - stage; blocked to merge by Q1
U3c p todo f - stage
U3d p todo f - models part waits, Q1
U4 p todo f - after U1b
U6-T6 p todo f - after stage

## DEC
D1 2026-12-24 p2/qual cut from p2/register @10fc4acf0; README "Re-plan r1".
D2 2026-12-24 U0 split: U0a (d1, d2) then U0b (d8).
D3 2026-12-24 Subjects are a ModuleSpec field; types with a SUBJECT_LINKS row refused until d5-d7.
D4 2026-12-24 Waived step: no credit, stays in denominator; inspection steps not waivable or added.
D5 2026-12-24 VoidTraveler leaves gate inspections and assignments as they are.
D6 2026-12-24 route_hash drops a null subtype (keeps RT-1 hashes).
D7 2026-12-25 U2a cuts d3 (no route signs yet) and d4 (no registrar before issues) to U2b.
D8 2026-12-25 U2a extends d6 to intake code, permit, isolation; refuses a traveler over a two-deep subject.
D9 2026-12-25 U1a lifts the modules.py SUBJECT_LINKS refusal for quality.Issue only, with its row.

## SEC
none

## OPEN
Q1 punch fold removes quality.PunchItem, which tl_mod_models xref_locator and tests name: wait for the
   viewer work, or permit that change? needs owner raised U3d
Q2 confirm D4 (waived earns no credit) and D5 needs owner raised U0b
Q4 HSQL-S2 (register Q26): spare 806 bytes, the Issue row costs about 977 needs owner raised U1a

## NEXT
1. Dispatch U2a (`U2a-route-rules.md`); it can run beside RT-2a U5 (no shared file).
2. U1a after HSQL-S2; its spec takes D9 and ADR-0051 d10, and needs U2a merged first.
3. Owner packet before any U0 merge to trunk: route format, module field, events, route.traveler.void, Q1, Q2.

## REFS
`README.md` (Re-plan r1), `docs/adr/0051*`, `docs/reports/P2-QUAL/U1a.md`,
`docs/build-spec/module-designs/quality-issue-engine.md`, `docs/tickets/P2-REGISTER/STATE.md` (D11, D16).

## TRAPS
A register gate may run in /home/user/wt/register: do not touch it.
`just check` not run on f20af28c5 by this round.
