# P2-MCPREAD STATE  r=1 base=aa5c5dd2f C=C1 ck=0 gate=n/a wt=/home/user/wt/p2-mod2
## BOARD
S1 p stg f - spec written, ready to dispatch (branch p2/mcpread-s1-mcp-person-viewer)
## CHECKLIST r1 (01-tiers section 6)
S1: 1 about 10 files (errors.py, identity, confidentiality, 4 tests, demo) at the limit; 2 interfaces in tree (viewer_for_actor, use_viewer); 3 five-reader test named; 4 about 25 src lines, tests larger; 5 FAILS (confidentiality path) so builder; 6 no schema, no dependency; 7 yes. Result: builder piece, no implementer ticket
## DEC
D1 2026-12-13 owner "yes": person reads MCP at own clearance, agent lowest (README, S1)
D2 2026-12-13 r1 viewer_for_actor(conn, actor), not viewer_for(principal): MCP holds an actor and a factory, no principal; same account rule, proven equal by S1 test 3; embedded TUI calls it
D3 2026-12-13 r1 any Exception while building the viewer reads LOWEST with one WARNING (actor, class name, no message); never wider, never system
D4 2026-12-13 r1 "revoked or disabled person gets nothing" = reads at LOWEST (an agent's level) and the hook refuses first; stdio server stays agent-only (identity.py untouched), no person wire path added
D5 2026-12-13 r1 one piece, no tickets: demo flip, docs and wording pass ride in S1 (rule 12 size by coherence)
D6 2026-12-13 r1 builder does not run the twin walk or the whole suite; orchestrator runs `just gate tests/confidentiality/test_twin_walk.py` on the branch before merge
## SEC
No review yet. Rows Sec1 to Sec5 in README; one review at DONE over the S1 diff only.
## OPEN
Q1 does "gets nothing" mean refuse every call of a disabled person (a hook change, not the viewer)? needs owner, non-blocking: S1 reads it as LOWEST, raised S1 D4; reversible in a later piece
Q2 twin walk mcp pin 834 expected unchanged; a moved count or a mcp-channel diff for ctl, boss, amy is Blocked, not a mask needs orch raised S1
## NEXT
1. orch: dispatch S1 (builder, branch from p2/mod2 head = this commit); gate paths in the spec; builder runs one demo clause.
2. orch: after S1 passes, run the twin walk on the S1 branch (sqlite), then full review, then `95` (human PR approval) before merge.
3. next supervisor round only on gr, blk or review changes; else DONE round: report, L-P2-MOD2-12 superseded, DEFERRED row already closed by S1.
4. orch: STATUS line after merge; demo both backends (`just demo P2-MOD2`) at DONE.
## REFS
Spec docs/tickets/P2-MCPREAD/S1-mcp-person-viewer.md; plan README.md; facts docs/reports/P2-MOD2/T11d.md; ADR docs/adr/0016-confidentiality-enforcement.md sections 2 3; code packages/tl-mcp/src/tl_mcp/errors.py (guarded), packages/tl-core/src/tl_core/confidentiality.py (viewer_for 73, viewer_for_actor 939); demo dev/demos/p2_mod2_tui.py restricted (b)
## TRAPS
just check and a named just gate run past 120 s: background once (L-P2-MOD2-13). Twin walk 13 to 16 min, orchestrator only. Postgres variants: gate-pg on the new test and the MCP walk.
