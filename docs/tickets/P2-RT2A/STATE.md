# P2-RT2A STATE  r=4 base=c1ad3a0a9 C=C0 ck=- gate=n/a wt=/home/user/wt/rt2a-plan4

## BOARD
U5 p mrg f 8398d728a web records with form and photo
S1 p mrg f f551c5657 step guards
S2 p mrg f d88340533 crew record
S3 p mrg f 68a4cfd10 crew as assignee, with P2-REGISTER wavefix
T1 t mrg f 86c5f0e75 demo 1-3
T7 t mrg f 56ab2ffaf crew my forms
S4 p mrg f 6731e5ad1 decline, counter; workflow v2
S9 p mrg f 996dd7015 7-day window with own photo
S5 p mrg f fed23692e way, site, missed
T2 p mrg f 722a861a8 web crew offer
S10 p mrg f ecdec7603 acts by reader, offer again
T3a t mrg f f77525099 web decline, counter, answer
T3b t mrg f 847cc5a79 web on the way, on site, missed
T5 t mrg f 08b817717 demo clauses 4-6
T6 t mrg l 5f530ae4 runbook, module pages, DEFERRED
T9 t mrg f 0b9b0d2f9 web cancel form; second read in the slice review
S6a p mrg f a50b30bc3 reconfigure command and composed route
S6b p disp f - preview, due list, location
T8 t todo f - route v2 fixture, demo 7; spec after S6b
W6 t todo f - web and CLI reconfigure, location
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
D12 2026-12-30 an accepted counter adds its window to the offered one; work days count too (S4 review).
D13 2026-12-30 who accepting would bar does not answer a counter (S4 review).
D14 2026-12-31 old T3 split: S10 piece (act rules, offer again) then tickets T3a, T3b of five files.
D15 2026-12-31 routes go into pages/assignment_acts.py; test_web_imports.py is never edited.
D16 2026-12-31 reconfigure keeps old step definitions by a `from` on the steps line; no DDL (S6a).
D17 2026-12-31 a step that was ever on an assignment is never removed (stricter than ADR-0070; Q20).
D18 2026-12-31 S6 split: S6a command, S6b reads and location; web and CLI later (W6).
D19 2026-12-31 target package = the version in force of the pinned name, else the pinned one (S6a).
D20 2026-12-31 Q19 to Q22: the build takes the stated defaults until the owner answers (orchestrator).

## SEC
S3, S4, S9 reviewed and answered (APPROVALS 2026-12-30, 2026-12-31)

## OPEN
Q13 cancel a done assignment; needs owner raised r2 (default built)
Q14 free crew screens; needs owner raised r2 (default: keep)
Q15 declined or withdrawn offer bars; needs owner raised r3 (default: bars)
Q16 start blocker on "on site"; needs owner raised r3 (default: no)
Q17 event baseline update (list in REFS); needs owner raised r3 (builders never run compat-update)
Q18 S4, S5 permission snapshot entries; needs orch raised r3 (write from pins-update delta)
Q19 A finished (Complete) traveler whose item is revised stays flagged and cannot be reconfigured. Default: leave it so for now and decide later how to reopen one.
Q20 May a route change remove a step that was offered to someone who declined? Default: no, so the people barred from signing it stay barred.
Q21 A route change can lower earned percent, and the preview shows the traveler's figure only, not the package's. Default: accept both.
Q22 May a crew report on the way or on site before the first day of its window? Default: yes, as built.
Q19-Q22 need owner, raised r4.

## NEXT
1. S5: report commit, security review, merge; then T2.
2. Then in parallel: S10 and S6a (disjoint files; openapi.json only from S6a).
3. Then T3a, T3b, T5, T6, one after another (same files); S6b beside them.
4. Then T8 and W6 specs, S7, S8 (S8 must cover ReconfigureTraveler's package choice).
5. Security review at the end of slice 2 (base of S1 to merge of T6).
6. COMPLETIONS slice 1b wants route handlers/confirm.py: no piece here edits it.

## REFS
Specs: S4, S5, S6a, S6b, S9, S10, T1, T2, T3a, T3b, T5, T6, T7 in this folder.
Gates for the owner (one APPROVALS line each, commit range): S6a schema event, word `route.traveler.reconfigure`; S6b schema event,
two GET routes closed to agents, twin walk counts; T6 access-words page and proposed AGENTS.md row.
Workflow v2 is additive: existing states and moves unchanged, no migration.
Event baseline `packages/tl-schema/compat/event-schemas.json`, entries for the owner (additive; `just compat-update`):
- changed `Assignment.Offered` v1: `assignee_kind` gains `crew` (S3); optional `reassigned_from` (S5).
- new v1 (S2): `Crew.Formed`, `MemberAdded`, `MemberEnded`, `ForemanSet`, `Disbanded`.
- new v1: `Assignment.Declined`, `Countered`, `CounterAnswered` (S4); `OnTheWay`, `OnSite`, `Missed` (S5).
- new v1 to come: `Traveler.Reconfigured` (S6a), `Traveler.LocationSet` (S6b).

## TRAPS
`PendingUploads.release` deletes the object before commit (DEFERRED): release only after the command.
Stale venv after S1: `uv sync --all-packages`, else record and confirm are refused.
Never two gates at once in one worktree; `-n 2 --dist loadfile` for tl-web, tl-cli, tl-api, never tests/tools.
`FormCrew` has a field `name`: `Api.command` and `RtWorld.call` collide with it.
The demo's `grant()` gives role superuser: those accounts are controllers, so they test the barred-set rule, not the word.
