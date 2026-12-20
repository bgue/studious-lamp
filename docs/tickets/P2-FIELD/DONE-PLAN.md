# P2-FIELD DONE plan (r5 draft, 2026-12-20)

Read when the board shows every ticket merged (C3). The orchestrator runs steps 1 to 3; the supervisor round that follows writes step 4 and 5. Nothing here is done yet.

## 1. Whole suite, once
1. `just check` (exit 0).
2. `mkdir -p .gate && just gate | tee .gate/summary.txt` (the whole suite, 4 parts, `gate: PASS`).
3. `just gate-pg <touched dirs> | tee .gate/pg-summary.txt`. Touched dirs: `packages/tl-core/tests`, `packages/tl-modules/channel/tests`, `packages/tl-web/tests`, `packages/tl-testkit` tests, `tests/confidentiality` (rows are written, not run: see step 5 "deferred runs"), `tests/tools`. The whole parity suite is phase-exit work, not part of this DONE.
4. A red part goes to a builder piece or a Haiku ticket by cause; the supervisor never fixes it. Environment failures (`ge`) are re-run once.
5. Heavy slots: the suite and the security review overlap; at most 2 heavy test runs at once.

## 2. Demo, clause by clause
`dev/demos/P2-FIELD.sh` on both backends (ledger file and Postgres); the orchestrator reads only the clause lines and the last exit.

| Clause | Driver | Needs |
|---|---|---|
| 1 bind | T12 | T12a, T06, T07a |
| 2 notice | T12 | same |
| 3 STOP | T12 | same |
| 4 HALT | T13 | T12, T07b, S6b |
| 5 thread as log | T13 | S4, S7, T10 |
| 6 relay | T13 | S5, T07b |
| 7 hidden record | T14 | T12 |
| 8 quiet hours, windows, caps | T14 | T12, S3 |
| 9 spend, volume, kill switch | T14 | T12, S3, S4, T07b for the relay line |
| 10 failures | T14 | T12 |
Clause 1 is the first that must be green; a red clause is a ticket against its driver or a piece against the code it exposed (one per cause). `just check` also runs the driver unit tests.

## 3. One final security review
One fresh review per the skill (rule 4): range `5bfa60ed5..<head>`, rows Sec-1 to Sec-16 of `README.md` (W4 already covered 3 4 5 8 10 11 12 16 on S3 to S6b; DONE covers the rest and the final tree), at most 450k tokens, findings as `F<n> <HI|MD|LO> file:line`. Fixes are builder pieces or Haiku tickets; the re-check re-runs the reviewer's proofs on the fix commits only. Run it while step 1 runs.
Read especially: the Sec-1 fence (`packages/tl-core/tests/test_channels_inbound_fence.py`, F13 convention fence), `act_as_person`, `receive`, the stop-work handlers (`permits.suspend` check), `fanout.safety` (rollback repeats a send), relay recipient set, the T12a testkit door (it is the only allowed caller outside core).

## 4. DEFERRED rows to write (`docs/build-spec/DEFERRED.md`, one row each, owner-visible)
D2 per-address reply limit (no route); D8 to D11 (as in the plan README); D13 parties as built (see Q15: whole roster holds `permits.suspend` through the derived `user` role); T05 LO notes; `pins_update` stale snapshot; `assert _HOPS`; assign `tl_testkit` imports; S2b F3 `get_record` rows (Q11); `purge_due` wiring and the `ch_notice` and `ch_meter` purge; the relay column projector (`relay_opt_in` stays on after STOP and START; event order governs); S3 helper dedupe; open LO rows of S3, S4 and S6b (`InboundContext.text` `compare=False`; `may_suspend` per-row cost; F11 accents-and-emoji test; F13 convention fence; send.py release `feed_only` write lacks `AND state='held'`; meter.py docstring still says `project:<id>`); post-commit send hook (send after commit); G8 route preconditions; tier B (Q10); CLI thread text; project zone setting; role-addressed admin alert; relay of a colleague's message; relay JSON API drops the counts; confidentiality walk runs on both databases (`tests/confidentiality/test_field_walk.py`: written, not run).

## 5. Owner packet (plain English, one message; defaults stand until answered)
- G0 acceptance: ADR-0035 to ADR-0038 status lines (they ride the acceptance commit, not T15), the line `integration p2/field` in `dev/integration-branches.txt`.
- Defaults that stand and need a read: D12 (no command takes another person's account), D13 (parties, see Q15), D2 (no reply limit before a route), D3, D6, D17, D23 (S3 size), D28 (relay rules), D29 (HALT rules).
- Questions: Q8 hash-key custody and whether `Binding.Created` stays visible to every company reader; Q9 admin alert shown to every project reader, project zone default, one safety notice per permit per party; Q10 tier B cool-off; S4 F4 F5 F6; S5 relay column, inline send; S6b wording, the cap of 50 permits per HALT and the `permits.view` plus `permits.suspend` need; Q14 whether `dev/**` may ever call `receive` (default: no, the testkit door T12a is used); Q15 who is told of a HALT (default as built: every active person with any grant who holds `permits.suspend`, less the sender).
- Not asked now (G8, later): provider and region (ADR-0039), legal L1 to L7, the route, verifier and listener, running the confidentiality rows. They are the pre-live runbook `docs/runbooks/field-channel-prelive.md` (T15b).
