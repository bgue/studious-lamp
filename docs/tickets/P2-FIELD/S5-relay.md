# P2-FIELD-S5: relay option B: "send as text", the relay opt-in, the nine tests

Status: ready after S3, S7 and T11 merge (r4 2026-12-19)
kind: piece
tier: builder
review: full
Labels: core (send path), security (content leaves the access checks), spend
Depends on: S1, S2a, S2b merged; S3 merged (send path, caps, meters, kill switch, templates); S7 merged (`via` on the message row: the marker of D16); T11 merged (it creates the `tl channel` CLI group this piece adds `relay` to). Not on S4 or S6: it runs beside S4 and S6b.
Branch: `p2/field-s5-relay`
Worktree: `/home/user/wt/field-s5`
Approver: owner (APPROVALS id `P2-FIELD-S5`, gate G5): relay path and its spend (ADR-0038 B); the defaults below, shown as orchestrator default, owner review pending.

## Goal
A person chooses "send as text" on one of their own thread messages: each current reader of the record who opted in to relay gets at most two segments of the text plus a link, by their own kind; nobody else gets anything. The relay opt-in is its own command and event. Off by default per project. Every relay is metered, capped, counted and stopped by the kill switch and the hard stop; the event holds ids and a `relay` flag, never the body.

## Brief references (pasted, abridged; ADR-0038 "Message relay" B and the nine tests; ADR-0037 d17; README D16)
- Off by default (`channel.relay.enabled`, project). A **person** (never an agent) chooses each relay and is the sender of record. Each recipient must be a **current reader** at send time and have **opted in to relay** (a separate opt-in; STOP still wins). Only records at `internal` class or below relay; restricted, privileged and hidden-from-recipient records never relay. Text: the body cut to one or two segments plus a link to the thread; no attachments, phone numbers, addresses or chat user ids added. A text cannot be recalled; a retraction hides the thread message only. Never the safety class. `Channel.MessageSent` carries `relay: true` with ids only.
- The nine required tests (run on both fakes, `fake-sms` and `fake-chat`): 1 hidden, restricted or privileged record, or a recipient who cannot read it: nothing. 2 access lost between choice and send: nothing (the check is made at send time). 3 an opted-out recipient, or one without the relay opt-in: nothing. 4 at most two segments plus the link, a longer body cut, never split. 5 a message authored by an agent, or marked as pasted (carries `via`, or its kind is not `message`): refused; an agent has no tool that relays (no MCP tool, `proposable_exclusions` row). 6 the text carries no attachment, phone number, address or chat user id of the system's making. 7 a retracted message cannot be chosen; a relay already sent stays recorded as sent. 8 each relay metered, counted against spend and volume caps, hard stop applies (the safety exemption does not). 9 the event holds ids only; off in a project that has not enabled it.
- D16: command `RelayThreadMessage` (word `channel.relay.send`, level user), CLI `tl channel relay`, a web button (T07b); the relay opt-in has its own commands (word `channel.relay.optin`) and the events `Binding.RelayOptedIn`/`RelayOptedOut` (declared in S2a; the `relay_opt_in` column exists in `cur_channel_binding`).

## Built facts (tree `6cb0707e1` plus the S3 branch; ls before use)
- Module `tl_mod_channel`: `commands.py` (six commands, `_Strict`, `_NoKey`), `module.py` (`ChannelCommand` rows, `delegation: excluded:reserved`), `handlers/common.py` (`services()` holds adapters and clock; `Acting`, `append`), `optout.py` (the pattern for a consent function), `views.py` (`BindingView.relay_opt_in`). Words in `names.py`: `RELAY_SEND`, `RELAY_OPTIN`.
- S3 (core): `service.py` and `notify/`: `NoticeEnv`, `Bound`, `bindings_of`, `deliver`, `body_mac`, `caps.Limits`, `meter`, `feed.post`, `classes.REASON_TEXT`; `tl_core/channels/limits.py` `segments`, `allows`, `cap_state`, `in_quiet`. The send path was built for fixed templates: a body is not a template.
- Threads: `threads/messages.py` `load_message` and `MessageRow` (S7 adds `via`); `Thread.MessageRetracted`; the record's class through `tl_core.confidentiality`. Reading as the recipient: `viewer_of` and `is_hidden` as `notify/send.py` does.

## Design fixed by the supervisor
Core: `tl_core/channels/relay/` (`plan.py` recipients and checks, `text.py` the cut text, `send.py`), using S3's helpers; one new public function in `notify/` is allowed only if a helper is private (promote by renaming, at most 20 lines; any other edit of S3's files is Blocked). Module: `handlers/relay.py`, three commands `RelayThreadMessage(record_id, message_id)`, `OptInRelay(binding_id=None)`, `OptOutRelay(binding_id=None)` (own bindings only, as `OptOut`), each `excluded:reserved`, not proposable, rows in `proposable_exclusions.toml`; `cli_relay.py` adds `tl channel relay` to T11's group. **Defaults (orchestrator default, owner review pending):**
1. Only the author relays their own message, and only a message whose author is a `user:` account (an `agent:` or `sim` author, a `system` kind, a message with `via`, a retracted one: one fixed refusal). Relaying a colleague's message is a DEFERRED row.
2. Recipients: every account that can read the record now, has an `active` (not `notices_only`) binding with `relay_opt_in` and consent `opted_in`, is not the sender, and whose record class is at most `internal`. One route per recipient (preferred kind, as a blocking notice). A recipient judged alone; none shows in another's result.
3. The text is `<record key>: <body cut>… <link>`, the whole line at most `channel.relay.max_segments` segments by `segments(text, kind)`; the cut is at a character boundary, with `…` when cut. The key and the link are the only system additions.
4. Quiet hours: a relay is not held; inside quiet hours nothing is sent to that recipient and the sender's feed line says so. It counts toward the per-person day cap and the record window like a blocking notice; the safety cap and exemptions never apply. The volume and spend hard stops stop it (counted, feed fallback).
5. Class label on `Channel.MessageSent`: `fyi` with `relay: true` and template id `relay.text`; if the S2a enum refuses it, Blocked (no schema change here).
6. The result to the sender is a count by route and reason, never a name or number of a recipient who got nothing for access reasons (hidden recipients leave no trace in the sender's count, README confidentiality table).
Decision envelope: D? the link form, default the thread URL of the record (`api.public_base_url` as S3 does); D? chat edit of a relayed text, default not built.

## Context (at most 10)
`tl_mod_channel` `commands.py`, `module.py`, `handlers/common.py`, `optout.py`; `tl_core/channels/notify/send.py` (74 to 200, 270 to 450); `tl_core/channels/limits.py`; `threads/messages.py` (110 to 150); `docs/adr/0038` "Message relay" (pasted above); `tests/tools/proposable_exclusions.toml` (head).

## Allowed paths
`packages/tl-core/src/tl_core/channels/relay/**`; `packages/tl-modules/channel/src/tl_mod_channel/{commands,module}.py`, `handlers/relay.py`, `cli_relay.py` (create) and the one line in T11's `cli.py` that adds it; tests `packages/tl-core/tests/test_channels_relay_*.py` (top level) and `packages/tl-modules/channel/tests/test_relay_*.py`; `tests/tools/proposable_exclusions.toml` (rows); the agent-command count terms (`test_api_proposals.py`, `test_commands.py` as S2b did); `tests/confidentiality/test_field_walk.py` (row `::relay`, written, not run); `docs/reports/P2-FIELD/S5.md`. Not allowed: `schema/**`, `confidentiality.py`, routes, web (T07b), MCP tools, any word not declared in S2a.

## Pins (L-P2-RT1-2)
Agent-command count (+3, two tests), `proposable_exclusions.toml` rows, `test_commands.py -k "RelayThreadMessage or OptInRelay or OptOutRelay"`, `tests/services/test_module_hooks.py`, `just pins-update` by a person for the permissions snapshot and openapi (as S2b; revert any `event-schemas.json` rewrite), `tests/tools/test_no_sqlite_imports.py`.

## Tests to add
The nine tests above, each parametrized over both fakes; plus: a non-author, a `via`-marked message, a `system` kind and a retracted message are refused with the one fixed text; relay off (default) refuses and writes nothing; an `agent:` actor cannot run any of the three (command-level refusal); `STOP` between choice and send leaves the recipient with nothing; the recipient list is by `address_hash`-free ids (no address in any event, scan); the cut text for a body of exactly the limit, one over, and a body of multibyte letters (segment size 70); a duplicate command (same message id twice) relays once (idempotency by message id and recipient); kill switch stops it; meters add units; the sender's count equals for a record with one hidden reader and one without (README table). Walk row `::relay` written, not run.

## Mutation cap
Sentinel (the recipient read check removed) plus at most 5: an opted-out recipient sent; the cut allows three segments; an agent author accepted; the access check made at choice time instead of send time; the hard stop skipped for relay.

## Gate
`just check`, then once `just gate packages/tl-core/tests/test_channels_relay_*.py packages/tl-modules/channel/tests tests/services/test_module_hooks.py tests/tools/test_no_sqlite_imports.py dev/tests/test_gate_coverage.py` and `just gate-pg packages/tl-core/tests/test_channels_relay_*.py`; `just pins`.

## Report / Escalation
As S2a. Blocked if: the send path needs more than the rename-only edit; the event class enum refuses `fyi` with a relay flag; the relay needs a table, setting or word S2a did not declare; a recipient can be named by a count; two failed gates.

## Blocked
(builder writes here)

## Decision
D16, D17 (plan); D28 (r4 defaults, STATE).
