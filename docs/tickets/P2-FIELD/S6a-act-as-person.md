# P2-FIELD-S6a: `act_as_person`: the one gated path that runs a command as a bound person

Status: ready to stack (r1b; stacks on S2b; dispatched in W3 beside S3; S4 stacks on it)
kind: piece
tier: builder
review: full
Labels: core, security (new authentication path)
Depends on: S1, S2a, S2b.
Branch: `p2/field-s6a-act-as-person`
Worktree: `/home/user/wt/field-s6a`
Approver: owner, a named human reviewer (APPROVALS id `P2-FIELD-S6A`, gate G6a); its proofs are re-run in the W4 security review.

## Goal
One function, `act_as_person(uow, binding_id, command, *, message_id, clock)`, in `tl_core/channels/act.py`, runs a command as `user:<name>` of the binding's account with source `channel:<binding id>` and correlation `channel:<message id>`, with no web session. It is reachable only from the channel worker (S4, S6b) and refuses, with closed fixed errors and no side effect: an ended, `notices_only`, `pending` or opted-out binding; a disabled account; any `agent:` or `sim` account; a binding still inside the rebind cool-off for any act marked tier B (none exist in this slice, so the check is tested with a fake tier); a command not in the caller's closed list. It writes nothing of its own.

## Brief references (pasted, abridged; ADR-0036 d9; ADR-0037 d4; README D8, Sec-8)
- A confirmed text runs a command as `user:<name>` with no web session, source `channel:<binding id>`. This is a new authentication path: one function, reachable only from the channel worker after the confirm checks, refusing an ended, `notices_only` or opted-out binding, a disabled account and any `agent:` account. Built as a piece with a security review and a named human approver.
- `channel:` is a reserved source prefix (S2a): no client may set it.

## Built facts (tree `5bfa60ed5`; ls before use)
- `tl_core/integration/actor_access.py`: `viewer_of`, `held_access`, the rule that a person holds what their active account's roles give and the actor must be exactly `user:<username>`; `CommandRunner` in `tl_api.commands.command_runner()` is built by the API, and `tl_core` never imports `tl_api` (ADR-0017 section 7): `act_as_person` takes a `CommandRunner` argument, never imports one. A precedent of running as a person from a non-web path: accepting a proposal (`tl_core/services/proposals.py` `accept_proposal`, ADR-0018 d9), read its access check before writing yours.
- Account kinds and status: `tl_core/auth/accounts.py`. `services/reserved.py` `refuse_reserved` refuses client sources; the server sets `channel:` itself.

## Design fixed by the supervisor
Signature as in Goal; returns the command result; raises `ActAsPersonRefused(reason)` with a closed reason enum (`binding_state`, `opted_out`, `account_disabled`, `account_kind`, `cooloff`, `not_allowed`). The caller passes `allowed: frozenset[type[Command]]`; anything else is `not_allowed`. The function re-reads the binding and the account in the same unit of work as the command (no stale state), and the command's own access check still runs under the person's roles (a person who lacks the word is refused by the command, not by this function). No password, token or address in any error text. Decision envelope: D? cool-off mechanics only as a tested hook, default tier `A` never waits.

## Context (at most 10)
`integration/actor_access.py`; `services/proposals.py` (accept path); `services/commands.py` (`Command`); `tl_core/services/reserved.py`; `tl_mod_channel` S2b `optout.py` and views; `docs/adr/0036` d9 (pasted).

## Allowed paths
`packages/tl-core/src/tl_core/channels/act.py`; tests `packages/tl-core/tests/test_channels_act.py`; `docs/reports/P2-FIELD/S6a.md`. Not allowed: `tl_api`, any route or tool, `auth/`, schema, any command.

## Pins
`tests/contract/test_reserved_prefixes.py`; `tests/tools/test_no_sqlite_imports.py`; `dev/tests/test_gate_coverage.py`. No registry row moves.

## Tests to add
Each closed refusal leaves the ledger unchanged (length and hash); the command runs as exactly `user:<name>` with the two ids; a person without the command's word is refused by the command; two units racing an opt-out: the one that reads the opted-out binding refuses; no import of `tl_api`, `tl_web`, `tl_mcp`, `tl_cli` (AST); only `tl_core.channels` modules and tests import `act_as_person` (AST scan of `packages/*/src`: Sec-1 and Sec-8); error texts hold no address or token.

## Mutation cap
Sentinel (the opted-out check removed) plus at most 5: `agent:` accepted; `notices_only` accepted; source set to the client's; binding read before the unit; `allowed` ignored.

## Gate
`just check`, then once `just gate packages/tl-core/tests/test_channels_act.py tests/contract/test_reserved_prefixes.py tests/tools/test_no_sqlite_imports.py dev/tests/test_gate_coverage.py` and `just gate-pg packages/tl-core/tests/test_channels_act.py`.

## Report / Escalation
As S2a. Blocked if: the function would need a session, a token or `tl_api`; any refusal needs a side effect; a command can run that the caller did not list; two failed gates. Any widening beyond the closed refusals is Blocked (AGENTS.md rule 8).

## Blocked
(builder writes here)

## Decision
D8 (plan). Named reviewer chosen by the owner at G6a.
