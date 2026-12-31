# P2-RT2A STATE  r=5 base=affb3a434 C=C0 ck=- gate=n/a wt=/home/user/wt/rt2a-plan5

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
S6b p mrg f 2160ccadf preview, due list, location
S7a p mrg f 3d213dd7f agent reads; G3 pending
S7b p mrg f 9b7fde805 four propose tools; G3 pending
S7c p mrg f 0b5fdb702 review fixes; re-check pass
W6a t mrg f 094af114c web preview, apply
W6c t mrg f 1c37bbdbd web due list
W6b t mrg f d91cc4e9b web location, links
W6d t mrg f fe31cff1f tl traveler four verbs
T8a p mrg f 94fbe46b3 route package 1.1.0; routes graded
T10a t disp f ee3809ca0 demo clause 8; clause 9 is T10c
T10c p todo f - demo clause 9, by a restricted tag
T10b t mrg l c29b6c04f runbook, READMEs
T8b t mrg f d762acd52 demo clause 7
S8a p mrg f 1eb6b56fb seed, RT-1 demo adopt co.acme.routes
S8b p todo f - adoption flip; built last (D26); G6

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

D21 2026-12-31 agents get four propose tools; no propose_reconfigure (Q23; S7b).
D22 2026-12-31 preview, due list, my-work get own guard actions so route.view, assign.view can open (S7a).
D23 2026-12-31 S8 = S8a adopt (additive) then S8b flip; no two-form body (ADR-0034).
D26 2026-12-31 S8b is built after P2-COMPLETIONS S8 to S11: same files, and it cannot merge before G6 (orchestrator).
D25 2026-12-31 Q23, Q24: the build takes the stated defaults until the owner answers (orchestrator).
D24 2026-12-31 demo v2 adds slump with no condition and lowers rebar weight (T8a, T8b).

## SEC
S3, S4, S9 reviewed and answered (APPROVALS 2026-12-30, 2026-12-31)
S5 F1 HI fixed (S5.md; hidden source id in Offered); core SCANNED_STREAM_TYPES entry: owner review pending
S5 F2 MD fixed (field reports count in the refused set); F3 F4 F5 LO: see S5.md
S6a F1 HI, F2 MD, F3 MD, F4 LO, F5 LO fixed@76380c2ff; CancelInspection run without proposable: final review to look
Slices 1+2 F1 F2 MD, F3 F4 F5 LO fixed@3ac1d1612, re-check pass (SLICE2-SECURITY.md); the withdrawn-offer switch is safe to turn since

S7c re-check: pass; F11 LO fixed; F12 tell the owner under G3: a forms template whose `accepts_as` names one of the four may run it for a controller
S7b review: 0 HI, F1 to F5 MD, F6 to F10 LO; fixes in S7c; new agent links to travelers, assignments, crews accepted with a test (tell the owner, G3)

## OPEN
Q13 cancel a done assignment; needs owner raised r2 (default built)
Q14 free crew screens; needs owner raised r2 (default: keep)
Q15 declined or withdrawn offer bars; needs owner raised r3 (default: bars)
Q16 start blocker on "on site"; needs owner raised r3 (default: no)
Q17 event baseline update (list in REFS); needs owner raised r3 (builders never run compat-update)
Q18 S4, S5 permission snapshot entries; needs orch raised r3 (write from pins-update delta)
Q19 complete traveler flagged; needs owner raised r4 (default: leave)
Q20 declined step on route change; needs owner raised r4 (default: keep)
Q21 earned may drop, package figure not shown; needs owner raised r4 (default: accept)
Q22 on the way before the window; needs owner raised r4 (default: yes)
Q23 agent proposes reconfigure; needs owner raised r5 (default: no)
Q24 reconfigure on an unadopted package; needs owner raised r5 (default: yes)

## NEXT
1. S6b (tell the builder: preview response carries `completes`); merge. T8a may run beside it.
2. Then in parallel: S7a, W6a, W6d (no shared file). r6 pastes S6b signatures into W6a, W6c, W6d first.
3. W6c, W6b (share step_confirm.py, walk.py, reads.py with W6a: one after another); S7b after S7a.
4. T8b, then S8a; S8b built and parked for G6. S7a, S7b, S8b share route_tools.py or module.py: serial.
5. After S7b: T10a (demo clauses 8 agents, 9 hidden) and T10b (runbook) side by side.
6. DONE: full gate, demo, security reviews (slice 2 if not run; increment), report per CLOSE.md.
No piece edits viewers, tl_core/viewer, tl-modules/models or route handlers/confirm.py (COMPLETIONS 1b).

## REFS
Specs: S4 to S10, T1 to T8b, W6a to W6d, CLOSE.md in this folder. S8-adoption-break.md lists the senders.
Gates for the owner (one APPROVALS line each, commit range): S6a schema event, word `route.traveler.reconfigure`; S6b schema event,
two GET routes closed to agents, twin walk counts; G3 S7a, S7b; G5 T8a; G6 S8b; T6 access-words page and proposed AGENTS.md row.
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
