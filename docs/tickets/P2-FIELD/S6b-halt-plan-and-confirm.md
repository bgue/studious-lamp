# P2-FIELD-S6b: `HALT` plan, the safety fan-out call, `Y` or one press confirms (tiers A, B and C)

Status: ready after S4 merges (r4 2026-12-19; stacks on S4 and S3; may start on the S4 branch head once S4 has its handler seam)
kind: piece
tier: builder
review: full
Labels: core, security (a stop-work by text; Sec-6, Sec-16)
Depends on: S1, S2a, S2b, S6a merged; S3 merged (`fanout.safety`, `parties`, templates); S4 merged or its head (the handler seam of `ReceiveEnv`, `InboundContext`, `Reply`, `notify/reply.py`, the `ch_session` helpers). T09 merged (`parse_line` kinds `halt`, `confirm`, `decline`).
Branch: `p2/field-s6b-halt`
Worktree: `/home/user/wt/field-s6b`
Approver: owner (APPROVALS id `P2-FIELD-S6B`, gate G6b): notified parties and HALT area (D13), the confirm session, the echo wording.

## Goal
`HALT <permit key or area>` from a bound, opted-in person plans a `SuspendPermit` for the named permits the sender may read, tells the other parties on their own routes before anything is confirmed, and echoes the plan to the sender. One `Y` (SMS) or one "Suspend" press (chat) suspends them as the sender; nothing else confirms them. Tier A is this act only; tier B (a sign-off) and tier C (money, access, schema, settings) never cross the channel in this slice and nothing here can reach them.

## Brief references (pasted, abridged; ADR-0037 d2, d9 and its plan note; ADR-0038 d9; README D8, D13, Sec-6, Sec-16)
- `HALT <permit key or area>` plans `SuspendPermit` for the named permits as the person; the echo lists the keys; a bare `Y`, or one press of the "Suspend" button in chat, confirms with no code. The parties are told on receipt, before the `Y`. Only acts that suspend qualify; resume never does. A person who has opted out cannot start this act (their inbound runs nothing but `START`) and gets the single opt-out line at most.
- D13: notified parties are the `issued_by` of each named permit and every project holder of `permits.suspend`, less the sender. `HALT <area>` matches the permit `area` text exactly after NFKC, case-fold and collapsed spaces; no match: the echo says no permits and nothing else happens. `HALT` alone: one fixed question.
- The bare `Y` has no nonce, so it confirms only the one pending stop-work plan of the same binding, once, within 10 minutes, and never any other plan kind. An opt-out between echo and `Y`, an expired or consumed session, a redelivered `Y` and a `Y` from another binding change nothing (Sec-16). A press counts only from the bound user id on the recorded echo message, once.
- Hidden equals missing: a permit the sender cannot read is omitted like a missing key and adds no recipient.

## Built facts (tree `6cb0707e1`, the S3 head `77fe4d56e`; ls before use)
- S3: `notify/fanout.py` `safety(uow, env, permit_ids, actor) -> FanoutResult(routes, alerts)` writes the safety notices, the one feed line and the admin alerts in the caller's unit; `parties`, `suspend_holders`; templates `NOTICE_SAFETY`, `render(template_id, key=, kind=, url=)` takes one key (a list is added here). One notice goes per permit per party (S3 report, accepted at r4).
- S4 (spec): `ReceiveEnv.halt|confirm|decline` handlers of the signature `(uow, ctx: InboundContext, parsed: Parsed) -> Reply`; `notify/reply.py` `reply(...)` returns the provider message ref; `ch_session(binding_id, record_id, plan_json, nonce, attempts, used, expires_at)` rows via `inbound/session.py`.
- S6a: `act_as_person(uow, binding_id, command, *, message_id, clock, runner, allowed, tier="A", cooloff_ends=None)`; a refusal raises `ActAsPersonRefused`; tier exactly `"A"` or `"B"`; `channel:` is reserved as correlation and causation prefix; the caller passes a write unit.
- Permits module: command `SuspendPermit(permit, reason, expected_version=None)` (`tl_mod_permits/commands.py`), table `cur_permits_permit` (`area`, `issued_by`, state), the word `permits.suspend`. Read as the sender: `viewer_of`, `is_hidden` (as `notify/send.py`).

## Design fixed by the supervisor
Package `tl_core/channels/stopwork/`: `plan.py` (`resolve_target(conn, viewer, text) -> list[PermitRef]`: a key matches the record key; anything else is an area, matched across every project the sender may read, only permits the viewer can read and only states `Active` or `Lapsed`, the states `SuspendPermit` accepts), `halt.py` (`handle_halt`), `confirm.py` (`handle_confirm`, `handle_decline`, the press), `lines.py` (echo and result texts). **Defaults (orchestrator default, owner review pending):**
1. **Order at receipt:** resolve; if none, one fixed line (`halt.none`) and nothing else; else store the plan row (`plan_json` `{"kind": "halt", "permits": [id...], "echo_ref": ...}`, expires in 10 minutes by the injected clock, a replaced earlier plan marked used), call `fanout.safety` (the parties first, in the same unit), then send the echo to the sender with `reply(...)`, with the two chat buttons `Suspend` and `Cancel` where the adapter has actions, and record the echo's provider message ref in `plan_json`.
2. **A second `HALT` by one binding replaces its plan and does not tell the parties again** for the same permit set (a changed set tells only the new permits' parties); a test.
3. **Confirm:** `Y` (kind `confirm`) or a press of `Suspend` whose message ref equals the recorded echo ref and whose sender is the bound user id, with a live, unused plan of kind `halt` for that binding: mark used and run one `SuspendPermit` per permit through `act_as_person` (tier `"A"`, `allowed={SuspendPermit}`, message id from the provider message id, reason fixed text `Stop work by text`) in the same unit as the used mark. A permit no longer suspendable is skipped and named in the result line; if the runner raises, the unit rolls back, the plan stays unused and the sender gets the one fixed refusal line (no reason). `NO` or `Cancel` marks the plan used and answers one line.
4. Nothing but a `halt` plan is ever confirmable: a session row of any other kind (a test inserts one) answers the `halt.nothing` line and runs nothing.
5. Templates (rows only, in `notify/templates.py`, with `render` taking a list of keys cut at five and ` +n more`): `halt.which`, `halt.none`, `halt.echo` (keys and "Reply Y to suspend, NO to cancel."), `halt.done`, `halt.nothing` (no plan, expired, consumed, other binding: one text), `halt.refused`. No record title or area text in any line (the area text is the sender's own typing and is not echoed); wording is the G6b review.
6. Opted-out, ended, `notices_only`, unbound and bot senders never reach these handlers (S4); the handlers still refuse an opted-out binding themselves (belt and braces, tested by calling them directly).
Decision envelope: D? the plan lifetime, default 10 minutes (ADR); D? `Cancel` as a button, default yes.

## Context (at most 10)
`notify/fanout.py`, `notify/templates.py`, `notify/send.py` (74 to 140); S4 `inbound/{env,handlers,session}.py` and `notify/reply.py`; `tl_core/channels/act.py` (60 to 145); `tl_mod_permits/commands.py` (90 to 140); `docs/adr/0037` d9 and its plan note (pasted above); `tl_core/channels/grammar.py`.

## Allowed paths
`packages/tl-core/src/tl_core/channels/stopwork/**` (create); `packages/tl-core/src/tl_core/channels/notify/templates.py` (rows and the key-list filler only); tests `packages/tl-core/tests/test_channels_stopwork_*.py` (top level); `tests/confidentiality/test_field_walk.py` (row `::halt`, written, not run); `docs/reports/P2-FIELD/S6b.md`. Not allowed: `inbound/**` except by an S4 seam change (Blocked, name it), any command or registry row, schema, `confidentiality.py`, `tl_mod_*`.

## Pins
`tests/contract/test_reserved_prefixes.py`; `tests/tools/test_no_sqlite_imports.py`; `dev/tests/test_gate_coverage.py`; no registry row moves (`SuspendPermit` is listed), `just pins` not triggered.

## Tests to add
Plan: a key and an area both resolve; area matching is exact after folding (a prefix, a nickname, a full-width spelling that folds equal); a hidden permit is omitted like a missing key and adds no recipient (five readers, counts equal to a missing key); no match: `halt.none` and no row, no fan-out; `HALT` alone: `halt.which`. Parties: `lchen` and `mokafor` get the safety notice before the sender's echo (order of the outbox); the sender is never a recipient; an opted-out `mokafor` is feed-only and the admin alert fires (reads S3's fan-out). Confirm: one `Y` suspends all, as `user:rgarcia`, source `channel:<binding>`, correlation `channel:<message id>`; a second `Y`, a `Y` after 10 minutes of injected clock, a `Y` after an opt-out between echo and `Y`, a redelivered `Y` (replay and also with the replay row absent), a `Y` from another binding of the same person, a press on another message ref, a press from another user id, a session of another kind: each writes no `Permit.Suspended`, and the answer is the one `halt.nothing` or opt-out text. A raising runner rolls the unit back and leaves the plan unused. `NO` and `Cancel`. A second `HALT` replaces the plan, parties told once. Both fakes (sms `Y`, chat press). Walk row `::halt` written, not run.

## Mutation cap
Sentinel (bare `Y` confirms with no live plan) plus at most 5: the plan is not marked used; the binding is not compared; the expiry is ignored; an opt-out between echo and `Y` is not seen; a hidden permit is included.

## Gate
`just check`, then once `just gate packages/tl-core/tests/test_channels_stopwork_*.py tests/contract/test_reserved_prefixes.py tests/tools/test_no_sqlite_imports.py dev/tests/test_gate_coverage.py` and `just gate-pg packages/tl-core/tests/test_channels_stopwork_*.py`.

## Report / Escalation
As S2a. Blocked if: the S4 seam does not carry what a handler needs (name the missing field); a template needs a record title or area text; `SuspendPermit` needs a word the sender does not hold and the command refuses (the person's own access decides; report); a second confirm kind seems needed; two failed gates.

## Blocked
(builder writes here)

## Decision
D8, D13, D17 (plan); D29 (r4 defaults, STATE).
