# P2-FIELD STATE  r=4 base=5bfa60ed5 head=6cb0707e1 C=C1 ck=0 gate=n/a wt=/home/user/wt/p2-field
r1 plan; r1b plan check answered; r2 S1 verified, six tickets; r3 T05 T08 T09, S2a notes folded; r4 board verified against git log (13 items merged), S2b, S6a and S3-checkpoint reports folded into specs, S5 S6b S7 specs and tickets T06 T07a T07b T10 T11 T12 T13 T14 written (checklist run), two `tl-web` package lines added. Docs only; no code of mine.
## BOARD
S1 p mrg f 6ffa72b0f types, registry, reserved
T01 t mrg l fefbd95da demo script, red stub driver
T02a t mrg l cb26497e4 harness base
T02b t mrg f 1c603693a conformance, both fakes pass
T03 t mrg l 397c6444f fake SMS
T04a t mrg l 92d380a3c fake chat
T04b t mrg l 75f223ec1 12 fixtures, dialects
T05 t mrg f 722fb0f1c resolver
T08 t mrg l 1b94e6571 limits helpers
T09 t mrg f fda76bbe2 grammar parse
S2a p mrg f c6586439d module channel, schema, rows (G2a)
S2b p mrg f 378b28f6d six binding commands, Binding unlisted (G2b)
S6a p mrg f dbed7ffc1 act_as_person (G6a named reviewer)
S3 p blk f 77fe4d56e checkpoint over size cap, not gated; continuation, D23
S7 p todo f - thread via column, kind system; no deps
S4 p todo f - inbound; after S7 merged, on S3 head or merge
S5 p todo f - relay B; needs S3, S7, T11 merged
S6b p todo f - HALT plan, Y or press; needs S3, S4
T06 t todo l - seed section channel; ready
T07a t todo f - web bind page; ready
T11 t todo f - tl channel bindings, status; ready
T10 t todo f - thread via badge; needs S7
T07b t todo f - relay toggle, send-as-text button; draft, needs S5 S7 T07a
T12 t todo l - driver world, clauses 1-3; draft, needs S3 S4 T06 T07a
T13 t todo l - clauses 4-6; draft, needs T12 S4 S5 S6b S7 T10
T14 t todo l - clauses 7-10; draft, needs T12 S3 S4
T15 t todo l - docs; written at its round (all merged)
## DEC
D1-D22 as in the plan README and r1 to r3 (unchanged; D22 list: S2a review notes, all folded and built).
D23 2026-12-19 S3 stopped at ~2,590 lines, gates and mutants not run: no split, one piece, one review; continuation runs gates and mutants only; its four open questions answered (zone default, admin alert is a feed line every reader sees, one safety notice per permit per party, no reason column); owner size review pending at G3. Recorded in S3 spec "r4 continuation".
D24 reply path: S3's `send_notice` is record-bound, so S4 adds `notify/reply.py` (replies to bound people metered as blocking; to an unknown sender only the fixed `unknown_key` line, metered under scope company; per-address reply limit is a DEFERRED row, no route exists, D2); S4 may promote `_append` and `_write_notice` to public (rename only); S6b and S5 send through it.
D25 core imports no module: `ReceiveEnv` carries the module's `apply_opt_out` and `apply_opt_in`, a runner, the adapters, the clock, and the S6b handlers behind a seam (None answers `help`). `START` runs outside `act_as_person` (S6a refuses an opted-out binding). Thread dedupe is by message id in the same unit; every refusal answers the one `unknown_key` line, never the reason; tier is exactly "A"; the inbound hash match tries each live key id. S6a conditions and S2b notes (`changed=False` on an ended binding, `events == []` confirm failures) are in S4.
D26 new piece S7 (core, schema additive): `via` and `binding_id` columns on `cur_thread_message`, `MessageRow.via`, `ThreadMessageView.via` (no binding id in a view), and `ThreadMessageKind.system` for echo and result lines. Found when T10 failed checklist items 2, 5, 6 and S4's "system line" had no kind. Nine pieces now (waiver below).
D27 T7 split by checklist item 2: T07a (bind page, now) and T07b (relay toggle and "send as text" button, after S5). T11 creates the `tl channel` group (S5 adds `relay`, so T11 merges first) and `tl channel status` stands for `tl report channel` (the report hook has no actor to check `channel.view`).
D28 S5 defaults (orchestrator default, owner review pending): only the author relays own `user:` message; recipients active, relay opted in, readers, class at most internal; whole text with link at most 2 segments; no hold in quiet hours (not sent, feed line); counts toward the day cap; label `fyi` with `relay: true`.
D29 S6b defaults (orchestrator default, owner review pending): HALT area matched across the projects the sender may read, `Active` or `Lapsed` permits only; one fan-out per plan, a second HALT replaces the plan without telling again; confirm runs one `SuspendPermit` per permit in one unit, all or nothing; wording rows added to the template set (G6b reads them).
D30 demo drivers run in one process with both fakes, the app on a TestClient and an injected clock (the fake outbox is process-local, Q5 answered): world `dev/demos/p2_field_world.py` (T12), clauses a T12, b T13, c T14; T06 roster as T01. The README clause 1 "own signed-in page" is the T07a page driven through that client.
D31 owner questions Q1 stand at their defaults ("Use defaults"); written as decided with "owner review pending" where owner-class: D12, D13, D2, D3, D6, D17, D23, D28, D29.
Waived: event-schema baseline refresh (tranche release); S6a separate 450k review folded into W4; 9 pieces not 7 (S2 split, S7); plan check not repeated: 8 new tickets (T06 T07a T07b T10 T11 T12 T13 T14), not over 10.
Package lines (r4, supervisor): `tl-mod-channel` added to `packages/tl-web/pyproject.toml` and `uv.lock` (3 lines; `uv lock --check` passes) so T07a imports it declared; run `uv sync` before T07a.
D32 2026-12-19 S3 merged (review round 1 and re-check pass). Requirement for S6b: call `fanout.safety` last in its transaction or in its own unit after the act commits (a rollback after its send repeats it; safety sends sleep inside the caller's transaction). Deferred LO: send.py release `feed_only` write lacks `AND state='held'`; meter.py docstring still says `project:<id>`; ch_notice and ch_meter purge; purge_due wired by S4 or a worker-registration piece.
D33 2026-12-19 S4 merged (security review: 3 MD fixed, F4 F5 F6 owner items; re-check pass). S6b must: clean any HALT target text before database use (lone surrogate, F12); call fanout.safety last or after commit; label buttons with ACTION_stop/confirm/decline. Open LO: a parametrised test that clean_body keeps accents, emoji, CJK, newlines (F11); fence misses `import tl_core.channels as c; c.inbound` (F13, convention fence). S5 in review. G8 preconditions (route): not acknowledge the provider while killed; per-address reply limit and send-after-commit closed or accepted.
D34 2026-12-20 S5 S6b T07a T10 T06 T11 S7 merged. S6b security review (1 HI: missing permits.suspend check, 2 MD: accent fold wider than D13, 5-key echo with cap 50; fixed or owner questions) re-check pass. Open LO: InboundContext.text should be `compare=False` (handlers.py:73); may_suspend does holder_for_actor per row (F5 cost). Remaining: T07b (web relay controls), T12 T13 T14 (demo driver, re-check against merged code), T15 docs; DONE: whole suite once, final security review over 5bfa60ed5..head, DEFERRED rows, pre-live checklist.
## SEC
none yet; Sec-1 to Sec-16 in README; reviews: W4 (3 4 5 8 10 11 12 16), DONE (rest) over 5bfa60ed5..head. S6a F1-F8 fixed in its merge.
## OPEN
Q1 owner at G0: bind, parties, D2, D3, split, values: defaults hold, review pending; README
Q2 plan re-check of answers: orchestrator's call; README
Q8 G2b owner: key custody and owner kind of the hash key (int_secret kind action), a unique index on active `address_hash`, `Binding.Created` (account, keyed hash) served by record_history, /events, SSE, webhooks to any company reader: accept or add a ConfidentialSource; needs owner; S2b
Q9 G3 owner: admin alert is a feed line every project reader sees; S3 size ~2,600 lines; project zone default America/Toronto; one safety notice per permit per party; needs owner; S3
Q10 S6a cool-off has no stored start: tier B hook refused without it (fail closed); tier B not built, DEFERRED row; needs owner at DONE; S6a
Q11 `get_record`, `get_record_by_id`, `link_trace` still return a Binding row (UI only); DEFERRED row; S2b
Q12 SMS accent counting: core `segments` is the meter, the fake counts on its own; S3 pins the core count; no action; T08 (was Q7)
Q13 T12 to T14 interface names come from specs: re-run their checklist when S3, S4, S5, S6b merge; needs supervisor next round
## NEXT
1. Orchestrator: dispatch S7, T06, T07a, T11 now (disjoint files; T07a needs `uv sync` first); S3 continuation on its branch (gates, mutants).
2. After S7 merged and S3 green: S4 (stack on S3 head, or after S3 merges); T10 after S7.
3. After S3 and S4 merged: S6b; S5 after S3, S7, T11 merged (beside S4 or S6b); C2 whole suite once S2b S3 S4 S6a S7 merged.
4. r5: re-run checklist on T07b, T12, T13, T14 against merged code; write T15 once S5 S6b merged; W4 security review brief.
5. At DONE only: DEFERRED rows for D2, D8, D9, D10, D11, D13, D24 reply limit, Q10, Q11, tier B, CLI thread text, project zone setting, role-addressed alert, relay of a colleague's message; deferred confidentiality runs; pre-live checklist.
## REFS
Plan `README.md`; specs `S1`, `S2a`, `S2b`, `S3` (r4 continuation), `S4` (r4), `S5`, `S6a`, `S6b`, `S7`; tickets `T01` to `T14` (`T07a`, `T07b`); reports `docs/reports/P2-FIELD/{S1,S2a,S2b,S6a,T01..T09}.md`; S3 checkpoint report on branch `p2/field-s3-notifier` (`/home/user/wt/field-s3`, `docs/reports/P2-FIELD/S3.md`); provided test `provided/test_channels_grammar.py.txt`; S3 head seams: `tl_core/channels/service.py`, `notify/{templates,fanout,send}.py` (`notify/reply.py` is S4's); ADR notes at the end of 0035 to 0038.
## TRAPS
Entry points come from installed metadata: `uv sync` after editing a pyproject (T07a and T02b run it first). New test dirs nested in tl-core tests fall outside a gate part: top-level `test_channels_*.py` only. A new command moves the agent-command count and needs a proposable_exclusions row (S5: +3).
`feed_policy: none` events need a POLICY_EVENT_TYPES row. `mkdir -p .gate` before tee. Whole suite at C2 finishes before W4 gates (2 heavy runs).
`tl_core.auth` is heavy to import (T05 AST test). `first_word` splits at a hyphen (`STOP-work` opts out). Core cannot import a module: the module's functions are passed in (D25). `pins-update` rewrites `event-schemas.json`: revert it, no baseline (S2b, S7).
A refusal that must persist a counter cannot raise (the unit rolls back); a command that raises after writing rolls back the caller's unit (S6a): catch inside the unit before commit.
Fake outbox is process-local (D30). The S3 branch worktree is `/home/user/wt/field-s3`; its report says walk rows are not written, its commit `69cd6a1dc` says they are: the continuation reconciles.
## METRICS
wall-to-demo-green n/a; owner-wait n/a; AUTO 0 OWNER 0; blocks per run 1 (S3 size cap); gate attempts n/a; hidden-SQL headroom 347 bytes; piece sizes S2b about 2,900, S3 about 2,600 lines
