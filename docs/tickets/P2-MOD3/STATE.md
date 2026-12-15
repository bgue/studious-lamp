# P2-MOD3 STATE  r=5 base=aa5c5dd2f C=C3 ck=0 gate=n/a wt=/home/user/wt/p2-mod3
C4 pending: the orchestrator runs `just check`, the whole-suite `just gate`, `just gate-pg` on the touched directories and `just demo P2-MOD3` on both backends, merges T7c, then writes the STATUS line.
## BOARD   (r5: git log verified at f621bee67; every item merged except T7c, passed on its branch; report docs/reports/P2-MOD3.md)
S1 p mrg f 66e5083c7 CreateFromFragment, AttachView, seam
S2 p mrg f a154dfed0 snapshot re-encode, slot, attach_snapshot body
S3 p mrg f 1dbddf27e prefill_for_fragment
S4 p mrg f 55c499c48 referrers, GET route, client impls
T4a t mrg f c621da52c fragment create form and submit, requisition rows
T4e t mrg f f817907c3 attach-view web route
T6 t mrg f ea6e040d1 MCP propose_create_from_fragment
T9b1 t mrg f 2249f2c6a WebReadClient.referrers
T4b t mrg f 90f0fbd96 punch, RFI, inspection rows; owner approved (D24)
T9b2 t mrg f 5399593cf viewer/records POST list
T5 t mrg f 8c820a9ad handOver hook, attach button
T7a t mrg f 162ab5edc seeds (2 scopes) + P2-MOD3.sh
T7b1 t mrg f 380166b24 driver p2_mod3_demo.py (clauses 1,2,3,4,7)
T7b2 t mrg f f621bee67 driver p2_mod3_views.py (clauses 5,6,8,9)
PINFIX t mrg - 6f3043d6f pins S1, S2, S4 left stale; upload_missing row; seeded param ids
SECF1 t mrg f c46661920 scope stricter than the record (guard, both reads)
T7c t pass l 0419725ba docs on branch p2/mod3-t7c-docs (report M3T7C.md); orch merges
## DEC (D1 to D20 in one line each; full text in the plan README and the reports)
D1-D13 2026-12-13 ids S1..S4; wave A S1 S4 S3 then S2; D3 CreateFromFragment answers the target's CommandResult; D4 word `models.annotate: user`; D5 closed target list, PlanInspection online-only; D6 reverse read person-only; D7 keyed cursor `referrers-cursor-v1`; D11 `snapshot_upload_id?` and the seam in S1; D12 nested-only RaiseTechnical row; D13 reverse read is a GET, key from `tl_web.app.mount`
D14 2026-12-13 Q3 owner: NO CUT, full plan kept. Plan 4.75, bottom-up 6.1, actual about 7; overrun accepted; say so in the STATUS line, not as a blocker
D15-D20 2026-12-13/14 attach-view route in T4a then T4e; T4b-d one ticket; MCP reads stay at the lowest clearance (T6 after MCPREAD S1); D17 viewer/records stays POST; D18 T6 registry lines are supervisor lines; D19 T9b split; D20 prefill design
D21-D23 2026-12-14 T5: one pending hand-over, fixed texts (`Shown on the page.`, `Attached.`, `That did not work.`), the button shown to every reader of the pane
D24 2026-12-14 owner approved T4b; the demo uses punch, RFI, inspection unguarded
D25 2026-12-14 requisition rows have no photo field; clause 4 "model but not IWP" not demoable (DEFERRED)
D26 2026-12-14 T7 split into T7a, T7b1, T7b2, T7c at the section 6 check
D27 2026-12-15 r5 the AGENTS.md row (held by T7c) is written in the r5 docs commit, since T7b1 and T7b2 merged
## SEC
F1 MD fixed@c46661920 scope stricter than the record leaked its title through xref text; the guard compares the scope class; reverse and forward reads drop the scope part for a reader who cannot read it
F2 LO open DEFERRED no process-wide limit on concurrent snapshot re-encode children (semaphore of 2 to 4)
Piece reviews: S2 F1 fixed in photo_attach.py (a held snapshot id is upload_missing on the photo path); S2 F2 cross-kind dedupe DEFERRED.
Carried from MOD-2: F2 LO keyed cursor (S4 closed it for the reverse read); F3 LO re-run the guard on a record class change (not MOD-3; a DEFERRED row now also covers the label text)
## OPEN
Q7 twin walk navigation off: the reverse read's rows are not walked there. DEFERRED. needs orch raised r3
Q8 scan over the 2 000 cap gives no cursor. DEFERRED. needs owner raised r2
Q9 "Attach a model view" shows to every reader of the pane (D23); gating on `models.annotate` needs a route or context change. needs owner raised r4
Q10 T7b2 nav arm for ipetrov at MDL-0002 needs a seed with a scope or element. DEFERRED. needs orch raised r5
## NEXT
1. orch: merge `p2/mod3-t7c-docs` (docs only); then `just check`, whole-suite `just gate`, `just gate-pg` on the touched directories, `just demo P2-MOD3` on both backends.
2. orch: fill the `pending: orchestrator` lines in docs/reports/P2-MOD3.md (Demo and Gates); a failure goes to a new round, not a supervisor edit.
3. orch: STATUS line with the points note (plan 4.75, actual about 7, owner decision "no cut: overrun accepted"); APPROVALS lines for T7a, T7b1, T7b2, T7c if not yet written.
4. orch: put Q8 and Q9 to the owner; merge `p2/mod3` at the tranche release.
## REFS
Plan docs/tickets/P2-MOD3/README.md (Plan check F1-F14, answers). Report docs/reports/P2-MOD3.md; item reports docs/reports/P2-MOD3/*.md. DEFERRED section "P2-MOD3 follow-ups"; LEARNINGS L-P2-MOD3-1 to 7. Contract ADR-0033 d3, d6, d7, d7a, d9. Demo `dev/demos/P2-MOD3.sh`, drivers `p2_mod3_demo.py`, `p2_mod3_views.py`.
## TRAPS
uv sync --frozen --all-packages once per worktree. just check over 120 s: background. mkdir -p .gate before just gate | tee. A directory-wide gate of tl-api or tl-cli runs past 30 minutes. Twin walk part about 13 minutes: detached. The postgres half of the demo took about 1 450 s for four clauses. A container restart kills a detached gate: rerun the same command (L-P2-MOD3-6). Worktree ids must not collide with another job's (L-P2-MOD3-2). p2/mod2 worktree belongs to another supervisor: never edit there. The T7c report is named M3T7C.md on its branch (the ticket path says T7c.md).
