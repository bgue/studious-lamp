# P2-FIELD-S6a: act_as_person, the one gated path that runs a command as a bound person

Branch `p2/field-s6a-act-as-person` (from `p2/field` at `c6a7bbe8c`). Status: complete, owner-class review pending (G6a, named reviewer).

## Deviations (first)
1. **Signature grew by four keywords.** The Goal gives `act_as_person(uow, binding_id, command, *, message_id, clock)`; the design note adds `allowed`, and `tl_core` may not import a runner, so it also takes `runner` (a `CommandRunner`). Plus `tier="A"` and `cooloff_ends=None` for the cool-off hook. No other change to the contract.
2. **No `Command` is re-validated.** The command is copied with `model_copy(update=...)`: `actor`, `source`, `correlation_id` replaced and `idempotency_key` dropped (the runner would honour a key as a replay). The caller's object is untouched; tested.
3. `tl_core.channels.__init__` does not re-export it (a test pins that), so the only door is `tl_core.channels.act`.
4. **Review round (security review, F1 to F8), owner-authorised F1:** two extra files, `packages/tl-core/src/tl_core/services/reserved.py` (`channel:` added to `PHASE2_CORRELATION_PREFIXES`, so a client may no longer set a `channel:` correlation or causation id) and `tests/contract/test_reserved_prefixes.py`. `act_as_person` bypasses `refuse_reserved` and still runs (tested both ways). No registry row, openapi, snapshot, baseline or event-schemas change.

## What was built
`packages/tl-core/src/tl_core/channels/act.py` (about 145 lines) and `packages/tl-core/tests/test_channels_act.py` (56 test cases, run on both databases).
Order of checks, all reads, all before the command: `allowed` (exact type, so a subclass is refused) -> message id shape (`ValueError`, a caller bug, not a refusal) -> binding re-read in `uow` (`cur_channel_binding`: only `active`; consent must be `opted_in`) -> account text must be `user:<name>`, the account must exist, be kind `person`, be `active` and match `actor_for` exactly -> tier B cool-off hook. Then `runner.run(uow, copy)`.
`ActAsPersonRefused(reason)` with six closed reasons and one fixed text each (`REFUSALS`): `binding_state`, `opted_out`, `account_disabled`, `account_kind`, `cooloff`, `not_allowed`. No id, address, code or name is in any text.
The command's own access check is the runner's (`TableCommandRunner.run`: module role table for module commands, account roles for core ones, `agent:` refused there too); this function adds none. Tested with the admin-only `CreateRule` as a `user`: `CommandAccessError`, ledger unchanged.

## Tests (the spec's list)
Each refusal (ended, `notices_only`, pending, unknown or junk binding id, opted out, disabled, agent or sim or unknown or inexact account text, `not_allowed`, cool-off) leaves event count and one digest over every event hash unchanged. Success: the event holds exactly `user:<name>`, `channel:<binding id>`, `channel:<message id>`, whatever the caller put on the command. Opt-out races: an opt-out earlier in the same unit is seen (uncommitted); a unit opened after the commit refuses; two threads (act, opt-out) agree on one order and the act obeys it (also on Postgres). AST: `act.py` imports no `tl_api`, `tl_web`, `tl_mcp`, `tl_cli`, `tl_tui`, `tl_adapters`, `tl_mod_*`, `tl_testkit`; a scan of `packages/**/src` finds no other file naming `act_as_person` or importing `tl_core.channels.act` (strings and attributes too). Error texts: fixed, none holds the number, code, binding id, username, password or message id.

## Mutation
sentinel (opted-out check removed) killed; 5/5 killed: `notices_only` accepted; source set to the client's; `allowed` ignored; binding read before the unit; sim and agent kind check removed. +t 1: the `agent:` prefix check survived (kind caught `agent:scout` first); row `agent:rgarcia` added, killed. Review round: tier check removed (7 tests kill it), causation kept (1), intent kept (1, via a spy runner: the runner never reads `intent`, so only the object handed to it shows it).
The binding-read-before-the-unit mutant (a second connection) is killed by `test_an_opt_out_made_earlier_in_the_same_unit_is_seen` alone: an uncommitted opt-out is visible only on the unit's own connection. The two-thread and after-commit tests do not kill it.

## Review fixes
F1 above. F2 `tier` must be exactly `"A"` or `"B"`; anything else (`"C"`, `"b"`, `""`, `None`, `1`) is refused as `cooloff`, tested with and without a hook. F3 every refusal test catches inside the `with open_uow` block, so the unit commits before the fingerprint (the refusal's no-write is then real, not a rollback). F4 `causation_id` and `intent` reset with the key; tested on the object the runner receives. F6 the AST fence flags `from tl_core.channels import act`, relative imports, `channels.act`, strings, and `importlib`, `__import__`, `getattr`, `vars` given constants naming the package, module or function; it scans `packages/**/src` and `dev/**`; 16 spellings tested, 3 near misses pass. It is a convention fence, not a sandbox. F7 `test_the_binding_read_matches_the_modules_table_columns_and_words` pins table name, columns and the two state words. The caller must pass a write unit.

## Conditions for S4 (G6a)
Dedupe by message id on the thread log in the same unit as the act, not by correlation id. Answer a refusal with one fixed text; never echo the refusal reason to the sender.

## Gates (after the review round)
`just check` green. `just gate` (the spec's four paths, plus `tests/services/test_automation_identifiers.py` and `packages/tl-api/tests/test_threads_walk.py`, which read the prefix tuples) PASS, 142 passed. `just gate-pg packages/tl-core/tests/test_channels_act.py` PASS, 90 passed. `just pins` PASS, 19 entries; no PERMISSION DELTA, openapi unchanged, hidden-SQL headroom 347 bytes unchanged.

## Open questions
4 Cool-off meaning: D6 `channel.rebind_cooloff_hours` today guards re-binding an address that ended; "a binding still inside the rebind cool-off" has no stored start. I built a hook only: `cooloff_ends(uow, binding_id) -> datetime | None`, tier B refused while `clock() < ends`, and refused outright with no hook (fail closed). Tier A ignores it. S4 or a later piece decides the real rule.
4 Consent `none` on an `active` binding is refused as `opted_out` (fail closed); S2b never produces it.
4 The binding read is raw SQL on `cur_channel_binding` from core (a module table, by name), since core cannot import `tl_mod_channel`; a column rename there breaks this read (a test would fail loudly).
4 A command that raises after writing rolls back with the caller's unit; the worker (S4) must not commit after a refusal it wants silent.
DEFERRED: tier B itself (D8: not built).

## Candidate learnings
A defence in depth can hide a missing test: the `agent:` prefix check was covered only because `kind` happened to refuse the same names; test the case where only the one check differs.
