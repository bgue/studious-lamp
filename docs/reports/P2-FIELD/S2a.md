# P2-FIELD-S2a: module `channel`: schema, settings, events, words, tables, registry rows

Branch `p2/field-s2a-channel-schema` (from `p2/field` at `f9e3216ea`). Status: done, gates green, over the size cap (below).

## Deviations (first)
1. **Size, accepted.** The hand-written diff is about 2,300 lines (about 7,600 more are `just gen` output), over the ~1,500 stop line. The orchestrator ruled it accepted, no split (Q1). About 1,000 lines are YAML (events, ops, settings) and about 700 are tests.
2. **Pin files outside the spec's allowed list but named in its Pins section**: `tests/services/test_modules.py`, `test_modules_offline.py` (module count 19, `channel` in the list), `packages/tl-core/tests/auth/test_access_words.py` (118 words, `CHANNEL` dict), `tests/contract/test_reserved_prefixes.py`, `packages/tl-testkit/src/tl_testkit/webhooks/scenario.py` (`MODULE_STREAMS` row; the pins tool refuses to write it), the tui module-roles snapshot (written by `just pins-update`), `tests/pins/manifest.json` (written by `just gen`: settings 68 to 89, members 30 to 31).
3. **Added after the orchestrator's rulings (Q2, Q3), outside the spec's allowed list**: the numbering block `channel.Binding` in `schema/fixtures/numbering/patterns.yaml` (scope `company`, template `{type}-{seq:4}`, code `BND`, gap-free, as `forms.Template`: a binding belongs to a person, so the key is `BND-0001`, not per project); `"tl-mod-channel"` after `"tl-mod-route"` in the pyprojects of tl-api, tl-cli, tl-mcp and tl-tui (4 pyprojects, 8 lines in `uv.lock`, no other dependency). A test checks the pattern. `just pins-update --delta-only` after it and after F4: 0 pin files changed, no baseline refresh, delta unchanged for this piece (words +5, events +11, module +channel, commands +0).
4. `just pins-update` (first run) also rewrote the event-schema compat baseline `packages/tl-schema/compat/event-schemas.json` (additive). I reverted it. `python -m tl_schema.compat --check` passes ("additive over the baseline, stale"); no baseline refresh was asked for.

## Decisions (D?)
- D? Channel kinds `sms`, `chat_direct`; `Channel.*` events sit on the binding's stream (stream type `channel.Binding`); the projector moves only the envelope version and `last_seq` for them, so the record version follows the stream.
- D? `channel.quiet_hours` and `channel.spend.price_per_unit` are `json` settings (kind to `{start,end}`; adapter name to price; the fakes cost 0). The four proof numbers of D6 (6 digits, 10 minutes, 3 attempts, 3 sends per hour) are settings `channel.proof.*`, platform scope only. 21 settings in all.
- D? Binding events name `binding_id` (the stream id), never `record_id`; `Channel.MessageSent` has `notice_class` (not `class`); the table column is `class` as the spec says.
- F4 (review, owner defaults in force): `Binding.Created`, the only event holding `address_hash`, gains optional `hash_key_id` (integer 1 to 999; absent or null means key 1); the binding table has `hash_key_id` (default 1) and the projector stores it. Rotating the HMAC key is therefore expressible: a rebind under a new key writes a new id, and old bindings stay readable under key 1. Additive; the event-schema compat check passes.
- F6 (review): `account` stays in `Binding.Created` (ADR-0036 d1 names the account); the owner confirms at G2a.
- F1 (review): `test_settings_words.py` now holds a key-to-(scopes, lockable) table for all 21 settings next to the D6 defaults table, and asserts it.
- Words: `channel.view` controller, `bind` user, `end` controller, `relay.send` user, `relay.optin` user. Prefix `channel:` added to `PHASE2_SOURCE_PREFIXES`. No `SUBJECT_LINKS` row, no `ConfidentialSource`, no scanned stream type, no `confidentiality.py` edit.

## What was built
`schema/modules/channel/{module,binding,ops,events}.yaml`; `packages/tl-modules/channel/` (spec with `CHANNEL_COMMANDS = ()`, `names.py`, `BindingProjector` that also creates the seven `ch_*` tables and never clears them, README, AGENTS, 86 tests); two optional `Thread.MessagePosted` fields `via` (`sms`, `chat`) and `binding_id`; the eleven feed policy rows; root `pyproject.toml` source and `uv.lock`; durations row `mod-channel 10.00` (an estimate, no measured run yet).

## Pins moved
`just pins` (all 19 entries): agent-command count unchanged (no command); `test_ci_shards` (durations row); `test_module_roles_log` (snapshot); access words (118); `MODULE_STREAMS` (contract and parity); manifest; `test_modules*`; `test_reserved_prefixes`; hidden SQL **headroom 347 bytes, unchanged** (cap 20000, largest 19653).
PERMISSION DELTA `just pins-update` prints for this piece (a person runs it; against `origin/main` it also lists the older RT-1 and MOD rows): `access words +5` (channel.bind user, channel.end controller, channel.relay.optin user, channel.relay.send user, channel.view controller); `commands +0`; `exclusions +0`; `events +11` (Binding.* x8, Channel.* x3, all v1); `modules +channel`.

## Mutation
sentinel killed (`record_id` added to `Binding.Activated`: the field scan fails); 5/5 killed: (1) kill switch default true, (2) `Channel.DeliveryUpdated` missing from `POLICY_EVENT_TYPES`, (3) `via` required, (4) projector ignores `OptedOut`, (5) `channel:` dropped. No test added. One slip: my first M1 sed flipped three older defaults; found by the first gate (9 feed-settings failures), restored, M1 re-run properly, gate re-run green.

## Gates
- `just check`: green (re-run after the F1 and F4 edits).
- `just gate` (channel tests, hidden-sql, tests/contract, tests/services, module roles log, tl-core auth, ci shards, tests/pins): `.gate/summary.txt` PASS, 1214 passed (re-run after the F1 and F4 edits, with `test_numbering_config.py`).
- `just gate-pg` (channel tests, webhooks parity): PASS, 127 passed; channel tests re-run on both adapters after the F1 and F4 edits, 116 passed (the first run caught the SQLAlchemy inspector failing on Postgres collations; the table test now reads `information_schema`).
- Confidentiality, once on sqlite (the diff touches `POLICY_EVENT_TYPES`; `tests/confidentiality` and `test_feed_cards.py`): PASS, 585 passed, 4 xfailed (re-run after the F1 and F4 edits).
- `just pins`: PASS, 19 entries, 241 passed, headroom 347 (WARN under 2500, as before).

## Open questions
Q4 (owner at G2a): the 21 setting values, especially the two json shapes (kept by the orchestrator's ruling). Q1 to Q3 are answered above.

## Candidate learnings
A `sed` range with `n;n;n` is not a one-line mutant; use a script that finds the key. `ruff format` plus a `# fmt: skip` on a long list breaks E501.

## Blocked
none.
