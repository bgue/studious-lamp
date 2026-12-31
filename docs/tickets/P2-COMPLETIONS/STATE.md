# P2-COMPLETIONS STATE  r=5 base=01367ed51 C=C4 ck=- gate=n/a wt=/home/user/wt/comp-plan
r5 (2026-12-31): plan only; no suite and no `just check` run. README "Re-plan r5" wins for slice 1b.
Slice 1 is merged (S1 to S7, T1 to T4). Pieces are `p2/register-comp-*`, merged one by one into `p2/register`.
## BOARD
S1-S7 p mrg - - slice 1 and wave fixes
T1-T4 t mrg - - slice 1
T5 t mrg f a1859437a report; ready
T6 t mrg l bdd6f1057 own check sheets runbook; ready
S10 p mrg f caa33fa76 withdraw; G8 and Q44 owner answer pending
S11 p disp f - redo and sheet hold; on the S10 branch
S8 p mrg f 15a607a9a confirm hook; G6 and Q43 owner answer pending
S9 p todo f - frozen record; after S8
T7 t todo f - demo 9-13; after S9 S10 S11
T8 t todo l - docs 1b; after S9 S10 S11
## DEC
D1-D30 slice 1, in the history of this file (commit 01367ed51); still in force.
D31 2026-12-31 hook = `TravelerSubject.attest` beside `blockers`, not an entry point group (S8; Q43)
D32 2026-12-31 code computed at the lowest viewer, as the holds: one value for every reader (S9; Q42)
D33 2026-12-31 preview is a field of the traveler detail, so web and CLI need no new read (S8)
D34 2026-12-31 withdrawal is a completions command: AddStep has no reason and refuses Complete (S10)
D35 2026-12-31 redo voids the tag traveler: ReconfigureTraveler cannot (S11 gives the three reasons)
D36 2026-12-31 workflow v2 carries `reopen` and void from Complete in one change (S10)
D37 2026-12-31 Q27: nothing to build; runbook (T6); demo clause 13 proves it
D38 2026-12-31 Q19 to Q41 answered yes by the owner (2026-12-30)
## SEC
F1 LO open A `propose_members` proposal stores tag numbers as text; settle before a tag can be restricted.
W4 wave review: 4 MD fixed (S6, S7), 4 LO answered (`W4-security-review.md`).
## OPEN
Q42 what the frozen record holds needs owner raised r5 (before S9)
Q43 no signing without the sign code needs owner raised r5 (before S8)
Q44 who withdraws needs owner raised r5 (before S10)
Q45 redo whole tag or one step needs owner raised r5 (before S11)
Q46 who redoes, not while signed needs owner raised r5 (before S11)
Q47-Q49 can wait (`OWNER-QUESTIONS.md`)
## NEXT
1. Dispatch T5 and T6 (ready, no shared file).
2. Owner answers Q42 to Q46; then S10, then S11.
3. After P2-RT2A S7c merges: re-check S8 line numbers, S8, then S9.
4. T7 (paste signatures first), T8; security review of S8 to S11; full gate; increment report.
5. Owner gates G1, G2, G3, G5 (slice 1) and G6 to G10 (1b) pending.
## REFS
README "Re-plan r5", "Re-plan r1". Specs S8-sign-seam, S9-covered-record, S10-withdraw, S11-redo-itrs; tickets
T5-report, T6-own-check-sheets, T7-demo-clauses-9-13, T8-docs-1b. `OWNER-QUESTIONS.md`.
Design `docs/build-spec/module-designs/completions.md`; ADR `docs/adr/0090-completions-on-routes.md`.
## TRAPS
`uv run` in a new worktree builds a venv first. `uv sync --all-packages` after the new package.
`just gate PATHS` is one process: set TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile" for large package sets.
