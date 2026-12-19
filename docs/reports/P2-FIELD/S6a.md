# P2-FIELD-S6a: act_as_person, the one gated path that runs a command as a bound person

Branch `p2/field-s6a-act-as-person` (from `p2/field` at `c6a7bbe8c`). Status: complete, owner-class review pending (G6a, named reviewer).

## Deviations (first)
1. **Signature grew by four keywords.** The Goal gives `act_as_person(uow, binding_id, command, *, message_id, clock)`; the design note adds `allowed`, and `tl_core` may not import a runner, so it also takes `runner` (a `CommandRunner`). Plus `tier="A"` and `cooloff_ends=None` for the cool-off hook. No other change to the contract.
2. **No `Command` is re-validated.** The command is copied with `model_copy(update=...)`: `actor`, `source`, `correlation_id` replaced and `idempotency_key` dropped (the runner would honour a key as a replay). The caller's object is untouched; tested.
3. `tl_core.channels.__init__` does not re-export it (a test pins that), so the only door is `tl_core.channels.act`.
4. Nothing outside Allowed paths changed. No pins moved: no registry row, no openapi, no snapshot, no baseline, no event-schemas rewrite. `just check` prints its usual "baseline stale" additive note; not touched.

## What was built
`packages/tl-core/src/tl_core/channels/act.py` (about 135 lines) and `packages/tl-core/tests/test_channels_act.py` (28 tests, run on both databases).
Order of checks, all reads, all before the command: `allowed` (exact type, so a subclass is refused) -> message id shape (`ValueError`, a caller bug, not a refusal) -> binding re-read in `uow` (`cur_channel_binding`: only `active`; consent must be `opted_in`) -> account text must be `user:<name>`, the account must exist, be kind `person`, be `active` and match `actor_for` exactly -> tier B cool-off hook. Then `runner.run(uow, copy)`.
`ActAsPersonRefused(reason)` with six closed reasons and one fixed text each (`REFUSALS`): `binding_state`, `opted_out`, `account_disabled`, `account_kind`, `cooloff`, `not_allowed`. No id, address, code or name is in any text.
The command's own access check is the runner's (`TableCommandRunner.run`: module role table for module commands, account roles for core ones, `agent:` refused there too); this function adds none. Tested with the admin-only `CreateRule` as a `user`: `CommandAccessError`, ledger unchanged.

## Tests (the spec's list)
Each refusal (ended, `notices_only`, pending, unknown or junk binding id, opted out, disabled, agent or sim or unknown or inexact account text, `not_allowed`, cool-off) leaves event count and one digest over every event hash unchanged. Success: the event holds exactly `user:<name>`, `channel:<binding id>`, `channel:<message id>`, whatever the caller put on the command. Opt-out races: an opt-out earlier in the same unit is seen (uncommitted); a unit opened after the commit refuses; two threads (act, opt-out) agree on one order and the act obeys it (also on Postgres). AST: `act.py` imports no `tl_api`, `tl_web`, `tl_mcp`, `tl_cli`, `tl_tui`, `tl_adapters`, `tl_mod_*`, `tl_testkit`; a scan of `packages/**/src` finds no other file naming `act_as_person` or importing `tl_core.channels.act` (strings and attributes too). Error texts: fixed, none holds the number, code, binding id, username, password or message id.

## Mutation
sentinel (opted-out check removed) killed; 5/5 killed: `notices_only` accepted; source set to the client's; `allowed` ignored; binding read before the unit (a second connection, killed by the same-unit test); sim and agent kind check removed. +t 1: the `agent:` prefix check survived (`kind` caught `agent:scout` first), so a row `agent:rgarcia` (person's name under the agent prefix) was added; then killed.

## Gates
`just check` green. `just gate` (the spec's four paths) PASS, 81 passed. `just gate-pg packages/tl-core/tests/test_channels_act.py` PASS, 53 passed. Summary in `.gate/summary.txt` (not committed).

## Open questions
4 Cool-off meaning: D6 `channel.rebind_cooloff_hours` today guards re-binding an address that ended; "a binding still inside the rebind cool-off" has no stored start. I built a hook only: `cooloff_ends(uow, binding_id) -> datetime | None`, tier B refused while `clock() < ends`, and refused outright with no hook (fail closed). Tier A ignores it. S4 or a later piece decides the real rule.
4 Consent `none` on an `active` binding is refused as `opted_out` (fail closed); S2b never produces it.
4 `channel:` is reserved as a source prefix only; the correlation id `channel:<message id>` is not in `RESERVED_CORRELATION_PREFIXES`, so a client may set that correlation text on its own events. Not widened here (outside Allowed paths); the W4 security review may want it.
4 The binding read is raw SQL on `cur_channel_binding` from core (a module table, by name), since core cannot import `tl_mod_channel`; a column rename there breaks this read (a test would fail loudly).
4 A command that raises after writing rolls back with the caller's unit; the worker (S4) must not commit after a refusal it wants silent.
DEFERRED: tier B itself (D8: not built).

## Candidate learnings
A defence in depth can hide a missing test: the `agent:` prefix check was covered only because `kind` happened to refuse the same names; test the case where only the one check differs.
