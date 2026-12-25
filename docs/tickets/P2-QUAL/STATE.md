# P2-QUAL STATE  r=1 base=10fc4acf0 C=C0 ck=1 gate=n/a wt=/home/user/wt/qual

## BOARD
U0a p mrg f 4bab63531 route subjects, `applies_to.subtype`; register S3 S4 S7 free
U0b p todo f - `U0b-route-acts.md`, after U0a
t1 t mrg f 268bd34db record_id only
U1a p todo f - after U0b; re-measure headroom
U1b p todo f - after U1a; kit
U2a p todo f - after U0b
U2b p todo f - after U1b, U2a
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

## SEC
none

## OPEN
Q1 punch fold removes quality.PunchItem, which tl_mod_models xref_locator and tests name: wait for the
   viewer work, or permit that change? needs owner raised U3d
Q2 confirm D4 (waived earns no credit) and D5 needs owner raised U0b
Q3 can the hand-written quality module carry a kit.yaml? needs builder raised U1a
Q4 headroom 1,403 (about 1,223 after register S3) against a ~1 KB Issue row: HSQL-S2 earlier? needs orch raised U1a

## NEXT
1. PV1 (`p2/tools-pv1`) merge, then PV2 (`docs/tickets/P2-TOOLS/v3/PV2-module-payload-fixes.md`).
2. On U0a merge: tell register S3/S4; dispatch U0b when no register route ticket is open.
3. Write U1a spec (check Q3 first, measure headroom).
4. Owner packet before any U0 merge: route format, module field, events, route.traveler.void, Q1, Q2.

## REFS
`README.md` (Re-plan r1), `docs/adr/0051*`, `docs/build-spec/module-designs/quality-issue-engine.md`,
`docs/tickets/P2-REGISTER/STATE.md` (D11, D16).

## TRAPS
`just check` is GREEN on the base 10fc4acf0 (run 2026-12-24 by the orchestrator): any red is new.
test_the_alias_saving_keeps_headroom red on the base (register Q15).
A register gate runs in /home/user/wt/register: do not touch it.
