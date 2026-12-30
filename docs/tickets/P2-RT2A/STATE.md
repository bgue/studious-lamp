# P2-RT2A STATE  r=3 base=b9d201c3f C=C0 ck=- gate=n/a wt=/home/user/wt/rt2a-plan3

## BOARD
U5 p mrg f 8398d728a web records with form and photo
S1 p mrg f f551c5657 step guards
S2 p mrg f d88340533 crew record
S3 p mrg f 68a4cfd10 crew as assignee, with P2-REGISTER wavefix
T1 t todo f - demo 1-3, implementer
T7 t todo f - crew my forms, implementer
S4 p gr f 8821065aa decline, counter; review answered, gates running
S9 p mrg f 996dd7015 7-day window with own photo
S5 p todo f - way, site, missed; after S4, T7
T2 t todo f - web crew offer, builder tier; after S4
T3 t todo f - web forms; spec after S5
T5 t todo f - demo 4-6; spec after S5
T6 t todo l - docs, DEFERRED rows
S6 p todo f - reconfigure, location; slice 3
S7 p todo f - agents; slice 4
S8 p todo f - adoption break; last

## DEC
D1 2026-12-25 U5 independent of QUAL U2a and ADR-0070; its late window was cut (now S9).
D2 2026-12-25 U5 photos attach to the traveler with no file slot, so no schema change.
D3 2026-12-30 re-plan r2 (README) wins: 4 slices plus adoption break; old unit and file tables void.
D4 2026-12-30 crew is a kit record beside the hand-written assignment.
D5 2026-12-30 guard phases record, confirm, waive; refuse asks the set rule only (Q13).
D6 2026-12-30 refused set = members of any window day plus who accepted or marked done.
D7 2026-12-30 refused set is per step, any attempt.
D8 2026-12-30 declined follows WITHDRAWN_OFFER_BARS; no second switch (Q15; S4).
D9 2026-12-30 refused_chain over reassigned_from bars old and new crew at confirm and waive (S5).
D10 2026-12-30 S9 needs a web "Done on" field: the web posts no done_at (S9).
D11 2026-12-30 T2 is builder tier: six files fails the Haiku checklist.

## SEC
none

## OPEN
Q13 cancel a done assignment; needs owner raised r2 (default built)
Q14 free crew screens; needs owner raised r2 (default: keep)
Q15 declined or withdrawn offer bars; needs owner raised r3 (default: bars)
Q16 start blocker on "on site"; needs owner raised r3 (default: no)
Q17 event baseline update (list in REFS); needs owner raised r3 (builders never run compat-update)
Q18 S4 and S5 permission snapshot entries; needs orch raised r3 (write from pins-update delta)

## NEXT
1. S3 security verdict, merge into p2/register, merge this plan there. If S3 interfaces change, re-check S4 and T7 specs.
2. Wave A: S4 and S9 (2 builders, own worktrees); T1 and T7 (one implementer workflow).
3. Merge S9, T1, T7 as they pass; S4 merges before anything on assign views.
4. Wave B: S5 (after S4 and T7) and T2 (after S4); 2 builders. They share assign views.py and routes/assign.py: merge S5 first.
5. Round 4: specs for T3, T5, T6; S6.
6. COMPLETIONS slice 1b wants route handlers/confirm.py: none of S4, S5, S9, T2, T7 may edit it.

## REFS
Specs: S4-decline-counter.md, S5-way-site-missed.md, S9-photo-window.md, T1-demo-crews.md, T2-web-crew-offer.md, T7-crew-my-forms.md.
Overlaps: S4/S5/T2 assign views.py, routes/assign.py; S4/S5/T7 route names.py; S4 then S5 assign schema, workflow, openapi.json.
No overlap: T1 (dev/demos only); S9 (route step.py, routes/route.py, web steps.py) against S4.
Workflow v2 is additive: existing states and moves unchanged, no migration.
Event baseline `packages/tl-schema/compat/event-schemas.json`, entries for the owner (additive; `just compat-update`, after S5):
- changed `Assignment.Offered` v1: `assignee_kind` enum gains `crew` (S3); new optional `reassigned_from` (S5).
- new v1 (S2, merged, not in baseline): `Crew.Formed`, `Crew.MemberAdded`, `Crew.MemberEnded`, `Crew.ForemanSet`, `Crew.Disbanded`.
- new v1: `Assignment.Declined`, `Assignment.Countered`, `Assignment.CounterAnswered` (S4).
- new v1: `Assignment.OnTheWay`, `Assignment.OnSite`, `Assignment.Missed` (S5).
T3 note: no new web page module (test_web_imports.py is never edited); add to pages/assignment_acts.py.

## TRAPS
`PendingUploads.release` deletes the object before commit (DEFERRED): release only after the command.
Stale venv after S1: `uv sync --all-packages`, else record and confirm are refused.
Never two gates at once in one worktree; `-n 2 --dist loadfile` for tl-web, tl-cli, tl-api, never tests/tools.
`FormCrew` has a field `name`: `Api.command` and `RtWorld.call` collide with it.
