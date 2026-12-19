# P2-FIELD-S4: inbound in process: dedupe, bots, opt-out words, session, grammar routing, thread post

Status: ready to stack (r1b; stacks on S6a; dispatched in W3b beside S3; T9 merged first)
kind: piece
tier: builder
review: full
Labels: core, security
Depends on: S1, S2a, S2b, S6a; T9 (grammar parse) merged or stacked; S3 for the `unknown_key` and opt-out templates (S3 may merge after: the templates are two constants S4 reads through `notify.templates`; if S3 is not in the tree S4 stacks on its branch).
Branch: `p2/field-s4-inbound`
Worktree: `/home/user/wt/field-s4`
Approver: owner (APPROVALS id `P2-FIELD-S4`, gate G4): inbound path and thread post; the fixed `unknown_key` wording.

## Goal
`tl_core/channels/inbound/receive(adapter_name, request, clock)` is the one door of text into Throughline in this slice. It parses through the adapter, drops bots and unbound or `notices_only` senders, dedupes by the replay row, handles the reserved words in core before any routing (one confirmation, then nothing), keeps a per-binding session (record in focus), routes `HALT`, `Y`, `NO` and `HELP` to their handlers (S6b owns HALT and Y), and posts an addressed message from a bound, opted-in person into the record's thread as that person (through `act_as_person`), with `via` and `binding_id` and no address. A key the sender cannot read, a missing key and an unknown sender get the same fixed line. Nothing in `tl_api`, `tl_web`, `tl_mcp`, `tl_cli` or a module can call it (D2).

## Brief references (pasted, abridged; ADR-0035 d4, d6; ADR-0036 d4, d10, d13; ADR-0037 d1, d2, d10, d17; README D2, D8)
- Dedupe: replay id `<adapter>:<provider message id>`, written in the same transaction as the delivery; a duplicate is answered as success and writes nothing. README D2: an endpoint id of the adapter instance (`ch_instance`) and a prune by `channel.inbound_dedupe_hours`; `inbound/gate.py` is not edited.
- A message whose first word (trimmed, case-insensitive) is a reserved opt-out word is ONLY an opt-out: core calls `apply_opt_out` (S2b), sends exactly one confirmation, reads nothing else. HELP returns one fixed line, START re-opts in. A bot (`sender_is_bot`) is dropped before routing. A room message from an unbound user gets no reply in the room.
- Thread as log (d17): a message from a bound, opted-in person addressed to a record (session focus, or a key in the text) is appended to `thread:<record id>` with `via: sms|chat` and the binding id after the identity and hidden-equals-missing checks; grammar words are control, not discussion, and are not posted (their echo and result show as system lines); opted-out, `notices_only`, ended or unbound senders never post; free text from unknown senders is never posted. Late replies: a reply older than `channel.reply_max_hours` gets one refusal line. The thread never holds an address.
- Kill switch: while on, inbound is stored but not acted on.

## Built facts (tree `5bfa60ed5`; ls before use)
- Replay: `packages/tl-core/src/tl_core/integration/inbound/gate.py` `accept_delivery` writes `int_replay` keyed by endpoint id and message id, `REPLAY_KEEP_S`, `ReplayError`; it is built for HTTP deliveries with an endpoint row; you do not call it: write your own replay table access through `ch_instance` and a prune (S2a tables), mirroring its transaction shape.
- Thread: `tl_core/threads/messages.py` `post_message(uow, *, record, actor, source, body, kind, message_id, correlation_id, causation_id, check_enabled)` appends `Thread.MessagePosted`; S2a added optional `via`, `binding_id` to the payload: add the two optional keyword arguments here (the only edit of that file). Reads of a record go through `tl_core.confidentiality` as the viewer of the bound account (`viewer_for_actor`).
- Grammar parse is T9 (`tl_core/channels/grammar.py`: pure `parse_line(text, extra_reserved) -> Parsed`, verbs `HALT`, `Y`, `NO`, `HELP`, `START` and record keys); `check_grammar_verbs` (S1) runs at import and in a test.

## Design fixed by the supervisor
`inbound/` package: `receive.py`, `session.py` (the `ch_session` row: record in focus, set when a notice goes to the binding, kept `channel.reply_max_hours`; the plan row for HALT is S6b's), `replay.py`, `post.py`, `lines.py` (fixed lines come from `notify.templates`). Order inside `receive`: kill switch, parse, dedupe, bot drop, binding lookup (none: one fixed reply, no lookup of anything else), reserved word, grammar, thread post. Every reply goes out through S3's `send_notice` so caps and meters apply (replies to a bound person are class `blocking` text with the template set). `receive` returns a small result enum for tests. Decision envelope: D? system lines for echo and result, default one `kind: system` thread message per grammar act; D? a bare reply with no focus and no key, default one HELP-style line.

## Context (at most 10)
`integration/inbound/gate.py` (1 to 60, 240 to 290); `threads/messages.py` (55 to 125, 162 to 235); S1 `types.py`; S2a `names.py` and `ops.yaml`; S2b `optout.py`; S6a `act.py`; T9 file; `docs/adr/0037` d1, d2, d17 (pasted).

## Allowed paths
`packages/tl-core/src/tl_core/channels/inbound/**`; `packages/tl-core/src/tl_core/threads/messages.py` (the two optional arguments and nothing else); tests `packages/tl-core/tests/test_channels_inbound_*.py` (top level); `docs/reports/P2-FIELD/S4.md`. Not allowed: `integration/**`, schema, any route, tool, CLI or web file, `confidentiality.py`.

## Pins
`tests/tools/test_no_sqlite_imports.py`; `tests/threads` (the payload gains optional fields); `dev/tests/test_gate_coverage.py`; `just pins` not triggered unless a command is added (none).

## Tests to add
Dedupe: the same provider id twice writes one post and one reply; a prune drops rows past the setting. Reserved words: each word alone, with trailing words, lower case, punctuation, full-width, `ARRET` and chat `LEAVE`: exactly one confirmation, no command planned, no thread post, nothing after; `Y` and `NO` are not reserved. Bots, unbound, `notices_only`, ended and opted-out senders post nothing. Posting: addressed by focus and by key; payload holds `via` and the binding id and no address (scan); grammar words not posted, system line shown; a reply past `reply_max_hours` refused. Hidden equals missing: a key the sender cannot read, a missing key and an unknown number give identical lines and counts; no post. Kill switch stores and acts on nothing. Sec-1: an AST scan of `packages/*/src` and module packages finds no import or call of `receive` or of any adapter outside `tl_core/channels` and `tl_testkit`; no route named `channels` exists in `tl_api`. Walk rows `::inbound`, `::thread` written, not run.

## Mutation cap
Sentinel (opt-out words skipped) plus at most 5: a bot is routed; dedupe key missing the adapter; a hidden key answered differently; `act_as_person` bypassed with the system actor; address copied into the thread.

## Gate
`just check`, then once `just gate packages/tl-core/tests/test_channels_inbound_*.py tests/threads tests/tools/test_no_sqlite_imports.py dev/tests/test_gate_coverage.py` and `just gate-pg packages/tl-core/tests/test_channels_inbound_*.py`.

## Report / Escalation
As S2a. Blocked if: the replay needs an edit to `inbound/gate.py` or `int_replay`; the thread post needs more than the two optional arguments; a hop beyond 0 is needed to resolve a key; two failed gates.

## Blocked
(builder writes here)

## Decision
D2, D8 (plan).
