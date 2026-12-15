# P2-RT1 STATE  r=1 base=bc022cf37 C=C0 ck=1 gate=n/a wt=/home/user/wt/p2-rt1
Round 1 wrote the plan README, five piece specs and five staged tickets; W1 (S1, S2) is dispatched. Docs only: no code, no schema, no suite run.
## BOARD   (r1: git log verified at bc022cf37; nothing merged yet)
S1 p disp f - route format, package fixture, concrete-pour v1; W1 slot A
S2 p disp f - schema route and assign, workflows, ten words; W1 slot B
S3 p stg f - handlers, readiness, doer set; W2 after S1 S2 merged
S4 p stg f - read layer, subject rows, walks, harness; W3 after S3
S5 p stg f - awp source interface, traveler source; W3 after S3
T1 t stg f - web traveler page; after S3 S4 (R5 may add a client ticket)
T2 t stg f - web my work today, offer, accept, done, confirm; after T1
T3 t stg f - QR cards for traveler and assignment; after S4
T4 t stg l - tl traveler, tl assign reads; after S4
T5 t stg f - seed, demo script, driver; after all; expect split in 3
## DEC
D1 2026-12-15 publish refuses unbuilt route keys and dials other than controlled (plan check F12; ADR d6, d8); S1 spec
D2 2026-12-15 credit weights sum to 100 when any step names credit; a step with no credit earns nothing; S1 spec
D3 2026-12-15 read layer (`views` of route and assign) moves into S4 (security filter; web, QR, CLI all read through it); each surface ticket adds its walk row with S4's harness; README, S4 spec
D4 2026-12-15 offline class: route.Traveler draft_only, assign.Assignment none (ADR d9, d16); S2 spec
D5 2026-12-15 the assignment lines are a projection table, so views and the hidden filter can join; S2 spec
D6 2026-12-15 step `ready` is computed on read, never stored; the stored enum keeps all eight words (ADR d10, d11); S2, S3 specs
D7 2026-12-15 ConfirmRefused fails the attempt and opens the next; an inspection step's state is derived from its inspection; S2, S3 specs
D8 2026-12-15 traveler moves to Complete in the unit of the last confirm; Closed and Void have no command in RT-1; S3 spec
D9 2026-12-15 RT-1 assignment step lines name one traveler (`traveler_id` column), so the confidentiality subject is one column and hop 2 reaches the scope item; S2, S3, S4 specs
D10 2026-12-15 progress denominator = included steps that carry credit; a `when`-excluded step does not lower the percent; S5 spec
D11 2026-12-15 a scope item claimed by a traveler refuses manual credit (one credit path per item); S5 spec
D12 2026-12-15 no PLANCHK in r1: plan check F1 to F20 answered in the spec; 5 pieces and 5 tickets (about 10); owner defaults RQ1 to RQ6 apply (ADR-0040 accepted 2026-12-15)
D13 2026-12-15 conflict rule W1: S1 and S2 touch generated files and pinned lists only in common; if they conflict at merge S2 merges first, S1 regenerates (phrase 131)
D14 2026-12-15 `when` leaf names are dotted lower-case names, not checked against the subject schema in RT-1; S1 may add two public functions to `tl_core/forms/rules.py`, nothing else
## SEC   (none yet; review at DONE over bc022cf37..<head>, first-parent, rows Sec-2, 3, 4, 6; Sec-1, Sec-5 out)
## OPEN
Q1 web reads need a read-client method plus a GET route (R5): one Haiku ticket before T1, or not; decided at the W3 check needs orch raised T1
Q2 does S3 split readiness out (S3b) if the builder returns Blocked on inspection states; decided at the S3 return needs builder raised S3
Q3 nested `PlanInspection` through `run_nested_command` with the actor's plan word: S3 step zero; Blocked means a quality nested-only row, an orchestrator and owner gate needs orch raised S3
## NEXT
1. Orchestrator: dispatch S1 and S2 (two RT slots, builder agents, worktrees rt1-s1 and rt1-s2 from p2/rt1 at the r1 st@ commit).
2. On return of S1 and S2: orchestrator merges P items (S2 first if they conflict), runs the 95 line items below with the owner; r2 supervisor seeded from this file.
3. r2: paste the as-built S1 and S2 names into S3 (Built facts), remove its staged line, dispatch S3 alone in slot A (slot B free).
4. r3 (after S3 merge): dispatch S4 and S5; paste the S3 signatures into both; W3 web batch T1, T2 when S4 merges and a slot is free; section 6 check on T1 to T4 then.
5. r4: T3, T4 workflow; T5 (split) after everything; security review request at C3.
6. DONE round: report <= 80 lines, learnings, README and AGENTS.md row (module `route`, `assign`), demo `dev/demos/P2-RT1.sh`.
## REFS
Plan `docs/tickets/P2-RT1/README.md`; specs `S1-route-format.md` to `S5-credit-source.md`; staged tickets `T1-web-traveler.md` to `T5-demo-seed.md` (all in `docs/tickets/P2-RT1/`).
Contract: `docs/adr/0040-route-step-traveler-assignment.md`, `docs/build-spec/specs/route-assignment.md` sections 1 to 6. Models: `docs/tickets/P2-PUNCH/S1-schema-and-module.md` (new record type), `docs/tickets/P2-MOD3/S2-snapshot.md` (piece anatomy).
Learnings to fetch by id: L-P1-I1-8, L-P1-I7A-15, L-P1-I7A-17, L-P1-I6-6, L-P1-SEC1-1, L-P1-UX-1, L-P2-I1-1, L-P2-I1-2.
Held tests, stubs: none in r1 (the W1 pieces write their own tests; provided tests for the tickets are committed in the round that dispatches each).
## TRAPS
Gate per package with named paths (L-P2-I1-2: a seven-package `just gate` is OOM-killed beside pyright); Postgres parity only on touched directories; no `just gen` by the supervisor (S1 and S2 run it); pinned-list failures from new fixtures and words are expected, rule 12.
`just check` in this worktree exits 1 on 5795 pyright import errors (workspace packages not synced here; the commit is docs only): run `uv sync --all-packages` or the session hook in each builder worktree before its gate.
Human gates on the 95 line at the S1 and S2 merge: see relay.
