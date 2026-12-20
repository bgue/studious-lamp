# P2-FIELD-S4: inbound in process: dedupe, bots, opt-out words, session, grammar routing, thread post

Status: ready to stack (r4 2026-12-19; folds the S6a conditions, the S2b notes and the S3 checkpoint facts; stacks on S3)
kind: piece
tier: builder
review: full
Labels: core, security
Depends on: S1, S2a, S2b, S6a (all merged); T09 (merged); S7 merged first (it adds `ThreadMessageKind.system`, the kind of the echo and result lines, and the `via` read path; the orchestrator merges S7 to `p2/field` before S4 is dispatched); S3: its branch head `77fe4d56e` has the templates and the send path S4 reads (`unknown_key`, `optout.confirm`, `help`, `NoticeEnv`, `Bound`, `deliver`). Stack on that branch or on `p2/field` after S3 merges (orchestrator's call; a later S3 review fix that moves `notify/send.py` is merged by the builder).
Branch: `p2/field-s4-inbound`
Worktree: `/home/user/wt/field-s4`
Approver: owner (APPROVALS id `P2-FIELD-S4`, gate G4): inbound path and thread post; the fixed `unknown_key` wording.

## Goal
`tl_core/channels/inbound/receive(env, adapter_name, request)` is the one door of text into Throughline in this slice. It parses through the adapter, drops bots and unbound or `notices_only` senders, dedupes by the replay row, handles the reserved words in core before any routing (one confirmation, then nothing), keeps a per-binding session (record in focus), hands `HALT`, `Y` and `NO` to the S6b handlers through a seam, and posts an addressed message from a bound, opted-in person into the record's thread as that person (through `act_as_person`), with `via` and `binding_id` and no address. A key the sender cannot read, a missing key and an unknown sender get the same fixed line. Nothing in `tl_api`, `tl_web`, `tl_mcp`, `tl_cli` or a module can call it (D2).

## Brief references (pasted, abridged; ADR-0035 d4, d6; ADR-0036 d4, d10, d13; ADR-0037 d1, d2, d10, d17; README D2, D8)
- Dedupe: replay id `<adapter>:<provider message id>` (`tl_core.channels.replay_id`), written in the same transaction as the delivery; a duplicate is answered as success and writes nothing. D2: an endpoint id of the adapter instance (`ch_instance`) and a prune by `channel.inbound_dedupe_hours`; `inbound/gate.py` is not edited.
- A message whose first word (trimmed, case-insensitive) is a reserved opt-out word is ONLY an opt-out: one confirmation, nothing else read. `HELP` returns one fixed line, `START` re-opts in. A bot (`sender_is_bot`) is dropped before routing. A room message from an unbound user gets no reply.
- Thread as log (d17): a message from a bound, opted-in person addressed to a record (session focus, or a key in the text) is appended to `thread:<record id>` with `via: sms|chat` and the binding id after the identity and hidden-equals-missing checks; grammar words are control and are not posted (their echo and result show as system lines); opted-out, `notices_only`, ended or unbound senders never post; free text from unknown senders is never posted. A reply older than `channel.reply_max_hours` gets one refusal line. The thread never holds an address.
- Kill switch (amended after the S4 review, owner rule "STOP wins"): while killed, opt-out words from a bound sender are applied (no send, no replay row); everything else is returned `killed`, nothing stored, relying on provider redelivery; `HALT` is not acted on while killed. G8 precondition: the future route must not acknowledge the provider while killed.

## Built facts (tree `6cb0707e1` and the S3 head; ls before use)
- Replay: `integration/inbound/gate.py` `accept_delivery` is built for HTTP deliveries with an endpoint row; you do not call it: write your own `int_replay` access through `ch_instance` and a prune, mirroring its transaction shape.
- Thread: `tl_core/threads/messages.py` `post_message(uow, *, record, actor, source, body, kind, message_id, correlation_id, causation_id, check_enabled)`; S2a added optional `via`, `binding_id` to the payload: add the two optional keyword arguments here (the only edit of `post_message`; S7 edits `MessageRow` and `load_message` in the same file). Reads of a record go through `tl_core.confidentiality` as the viewer of the bound account (`viewer_for_actor`).
- Grammar: `tl_core/channels/grammar.py` `parse_line(text, extra_reserved) -> Parsed` with kinds `opt_out`, `help`, `start`, `halt`, `confirm`, `decline`, `key`, `free`; reserved words `tl_core/channels/reserved.py`.
- S3 (head `77fe4d56e`): `tl_core.channels.service` exports `NoticeEnv(adapters, clock, sleep, zone_of, tries)`, `NoticeRequest`, `Bound`, `send_notice`; `notify/templates.py` `render`, ids `OPTOUT_CONFIRM`, `HELP`, `UNKNOWN_KEY`; `notify/send.py` `deliver(env, adapter, to, body)`, `bindings_of`, `binding`, `body_mac`, `_append`, `_write_notice`; `notify/meter.py`, `notify/caps.py`. `send_notice` needs a record and a recipient account: it cannot send a reply to a sender about no record, or to a sender with no account.
- S6a: `act_as_person(uow, binding_id, command, *, message_id, clock, runner, allowed, tier="A", cooloff_ends=None)`; `ActAsPersonRefused(reason)` with six closed reasons; `channel:` is now a reserved correlation and causation prefix.
- S2b (module, so not importable from core): `apply_opt_out(uow, binding_id, reason, by) -> OptOutResult(changed, ...)` returns `changed=False` and writes nothing on an ended or already opted-out binding; `apply_opt_in(uow, binding_id, by)`; `own_bindings`; `Acting` protocol and `Acts` in `handlers/common.py`.

## Design fixed by the supervisor
`inbound/` package: `receive.py`, `env.py` (`ReceiveEnv`), `session.py` (the `ch_session` row: record in focus, set when a notice goes to the binding, kept `channel.reply_max_hours`; the HALT plan row is S6b's), `replay.py`, `post.py`, `lines.py`, `handlers.py` (the seam). Order inside `receive`: kill switch, parse, dedupe, bot drop, binding lookup (none: one fixed reply, no lookup of anything else), reserved word, grammar, thread post. `receive` returns a small result enum for tests.

**r4 decisions (binding; each is an S6a, S2b or S3 finding):**
1. **Core imports no module (S2b, S3 report item 4).** `ReceiveEnv` carries: the adapters mapping, `clock`, the `NoticeEnv`, a `CommandRunner` (S6a), `opt_out(uow, binding_id, reason, by)` and `opt_in(uow, binding_id, by)` (the module's `apply_opt_out` and `apply_opt_in`, passed in by the caller: tests and the demo driver, later the provider worker), and `halt`, `confirm`, `decline` handlers for S6b with the signature `Handler(uow, ctx: InboundContext, parsed: Parsed) -> Reply`. A handler left `None` answers the one fixed `help` line, so S4 is complete without S6b. `by` is built here as an `Acting` value: actor `user:<name>` of the binding's account, source `channel:<binding id>`, correlation `channel:<message id>`.
2. **`START` runs outside `act_as_person` (S6a refuses an opted-out binding).** `START` calls `env.opt_in`; it is the only inbound act of an opted-out binding. A `START` from an ended binding answers one fixed line. `STOP` on an ended binding changes nothing (S2b: `changed=False`).
3. **The reply path is S4's `notify/reply.py` (new file), the one way a reply is sent** (S3's `send_notice` is record-bound). `reply(uow, env, to: Bound | None, address, template_id, *, scope, actions=()) -> Sent` sends by `deliver`, meters units with `segments` as `blocking` (a reply to a bound person counts toward `ch_meter` and the daily cap), writes `Channel.MessageSent` (ids and body MAC only), and returns the provider message ref (S6b needs it for the press). To a sender with no binding it sends only the fixed `unknown_key` line, metered under the scope `company`; a per-address reply limit is a DEFERRED row (no inbound route exists, D2, so reply amplification is not reachable in this slice). You may promote the private helpers `_append` and `_write_notice` of `notify/send.py` to public names (at most 20 lines, no logic change); any other edit of S3's files is Blocked.
4. **Dedupe on the thread log by message id, in the same unit (S6a condition).** The posted message id is derived from the replay id, so the same provider message cannot post twice even if the replay row were missing: `post.py` checks the thread for that id inside the unit before posting (test: delete the replay row, redeliver, one post). The correlation id is `channel:<message id>`, never used for dedupe.
5. **One fixed reply text per refusal, never the reason (S6a condition).** An `ActAsPersonRefused` of any reason, and any command refusal on a thread post, answer with the one `unknown_key` line (hidden equals missing). The caller passes a write unit; a refusal the worker wants silent is caught inside the unit before its commit (S6a open point: a command that raises after writing rolls back with the caller's unit).
6. **Tier is exactly `"A"`** for the thread post and for S6b's confirm; the cool-off hook is not passed (tier B does not exist in this slice).
7. **Hash keys (S2b F6):** the inbound sender match computes the address hash with each live `hash_key_id` of the binding table in turn (key 1 when absent) and matches any; a test with two key ids.
8. **`ConfirmBinding` and its eventless failure results are S2b's** (`events == []`); nothing here calls them.
Decision envelope: D? system lines for echo and result, default one `kind: system` thread message per grammar act; D? a bare reply with no focus and no key, default one `help` line.

## Context (at most 10)
`integration/inbound/gate.py` (1 to 60, 240 to 290); `threads/messages.py` (160 to 235); `tl_core/channels/{types,grammar,act}.py`; `notify/send.py` (74 to 210, 270 to 380); `notify/templates.py`; S2b `optout.py`; `docs/adr/0037` d1, d2, d17 (pasted above).

## Allowed paths
`packages/tl-core/src/tl_core/channels/inbound/**`; `packages/tl-core/src/tl_core/channels/notify/reply.py` (create) and the rename-only edit of `notify/send.py` above; `packages/tl-core/src/tl_core/threads/messages.py` (`post_message`: the two optional arguments and nothing else); tests `packages/tl-core/tests/test_channels_inbound_*.py` (top level); `docs/reports/P2-FIELD/S4.md`. Not allowed: `integration/**`, schema, any route, tool, CLI or web file, `confidentiality.py`, `tl_mod_*`.

## Pins
`tests/tools/test_no_sqlite_imports.py`; `tests/threads` (the payload gains optional fields); `dev/tests/test_gate_coverage.py`; `just pins` not triggered unless a command is added (none).

## Tests to add
Dedupe: the same provider id twice writes one post and one reply; with the replay row deleted, one post still (item 4); a prune drops rows past the setting. Reserved words: each word alone, with trailing words, lower case, punctuation, full-width, `ARRET` and chat `LEAVE`: exactly one confirmation, no command planned, no thread post, nothing after; `Y` and `NO` are not reserved; `STOP` on an ended binding changes nothing. `START` re-opts in through `env.opt_in`; an opted-out binding runs nothing else. Bots, unbound, `notices_only`, ended and opted-out senders post nothing. Posting: addressed by focus and by key; payload holds `via` and the binding id and no address (scan); grammar words not posted, system line shown; a reply past `reply_max_hours` refused; a post as the person lands with source `channel:<binding>` and correlation `channel:<message id>`. Hidden equals missing: a key the sender cannot read, a missing key, an unknown number and every `act_as_person` refusal give identical lines, lengths and counts; no post. The handler seam: a recording handler gets `halt`, `confirm` and `decline` with the context; `None` gives the `help` line. Kill switch: STOP is applied with no send, everything else returns `killed` and writes nothing. Two hash key ids (item 7). Sec-1: an AST scan of `packages/*/src` and module packages finds no import or call of `receive` or of any adapter outside `tl_core/channels` and `tl_testkit`; no route named `channels` exists in `tl_api`. Walk rows `::inbound`, `::thread` written, not run.

## Mutation cap
Sentinel (opt-out words skipped) plus at most 5: a bot is routed; dedupe key missing the adapter; a hidden key answered differently; `act_as_person` bypassed with the system actor; address copied into the thread.

## Gate
`just check`, then once `just gate packages/tl-core/tests/test_channels_inbound_*.py tests/threads tests/tools/test_no_sqlite_imports.py dev/tests/test_gate_coverage.py` and `just gate-pg packages/tl-core/tests/test_channels_inbound_*.py`.

## Report / Escalation
As S2a. Blocked if: the replay needs an edit to `inbound/gate.py` or `int_replay`; the thread post needs more than the two optional arguments; the reply path needs more than the rename-only edit of S3's files; a hop beyond 0 is needed to resolve a key; two failed gates.

## Blocked
(builder writes here)

## Decision
D2, D8 (plan); D24, D25 (r4, STATE).
