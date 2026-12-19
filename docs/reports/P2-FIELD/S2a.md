# P2-FIELD-S2a: module `channel`: schema, settings, events, words, tables, registry rows

Branch `p2/field-s2a-channel-schema` (from `p2/field` at `f9e3216ea`). Status: done, gates green, over the size cap (below).

## Deviations (first)
1. **Size.** The hand-written diff is about 2,300 lines (about 7,600 more are `just gen` output), over the ~1,500 stop line of the spec. I noticed it after the work was done and green, so I did not split. About 1,000 lines are YAML (events 373, ops 320, settings 287); about 700 are tests. The cut for S2a1 and S2a2 is clean by path if the supervisor wants it (STATE Q3): schema, settings and words | tables, rows, projector.
2. **Pin files outside the spec's allowed list but named in its Pins section**: `tests/services/test_modules.py`, `test_modules_offline.py` (module count 19, `channel` in the list), `packages/tl-core/tests/auth/test_access_words.py` (118 words, `CHANNEL` dict), `tests/contract/test_reserved_prefixes.py`, `packages/tl-testkit/src/tl_testkit/webhooks/scenario.py` (`MODULE_STREAMS` row; the pins tool refuses to write it), the tui module-roles snapshot (written by `just pins-update`), `tests/pins/manifest.json` (written by `just gen`: settings 68 to 89, members 30 to 31).
3. **Not done, outside allowed paths** (S2b or the supervisor): the numbering pattern row `BND` in `schema/fixtures/numbering/patterns.yaml` (the spec fixes the code; S2b cannot allocate a key without it); the `tl-mod-channel` dependency lines in `packages/{tl-api,tl-cli,tl-mcp,tl-tui}/pyproject.toml` that every other module has (the spec said mirror the grep, the allowed paths say root and `uv.lock` only; I added the root `[tool.uv.sources]` line and the `uv.lock` block, for this package only; entry-point discovery works under `uv sync --all-packages`).
4. `just pins-update` also rewrote the event-schema compat baseline `packages/tl-schema/compat/event-schemas.json` (additive). I reverted it. `python -m tl_schema.compat --check` passes ("additive over the baseline, stale"); no baseline refresh was asked for.

## Decisions (D?)
- D? Channel kinds `sms`, `chat_direct`; `Channel.*` events sit on the binding's stream (stream type `channel.Binding`); the projector moves only the envelope version and `last_seq` for them, so the record version follows the stream.
- D? `channel.quiet_hours` and `channel.spend.price_per_unit` are `json` settings (kind to `{start,end}`; adapter name to price; the fakes cost 0). The four proof numbers of D6 (6 digits, 10 minutes, 3 attempts, 3 sends per hour) are settings `channel.proof.*`, platform scope only. 21 settings in all.
- D? Binding events name `binding_id` (the stream id), never `record_id`; `Channel.MessageSent` has `notice_class` (not `class`); the table column is `class` as the spec says.
- Words: `channel.view` controller, `bind` user, `end` controller, `relay.send` user, `relay.optin` user. Prefix `channel:` added to `PHASE2_SOURCE_PREFIXES`. No `SUBJECT_LINKS` row, no `ConfidentialSource`, no scanned stream type, no `confidentiality.py` edit.

## What was built
`schema/modules/channel/{module,binding,ops,events}.yaml`; `packages/tl-modules/channel/` (spec with `CHANNEL_COMMANDS = ()`, `names.py`, `BindingProjector` that also creates the seven `ch_*` tables and never clears them, README, AGENTS, 86 tests); two optional `Thread.MessagePosted` fields `via` (`sms`, `chat`) and `binding_id`; the eleven feed policy rows; root `pyproject.toml` source and `uv.lock`; durations row `mod-channel 10.00` (an estimate, no measured run yet).

## Pins moved
`just pins` (all 19 entries): agent-command count unchanged (no command); `test_ci_shards` (durations row); `test_module_roles_log` (snapshot); access words (118); `MODULE_STREAMS` (contract and parity); manifest; `test_modules*`; `test_reserved_prefixes`; hidden SQL **headroom 347 bytes, unchanged** (cap 20000, largest 19653).
PERMISSION DELTA `just pins-update` prints for this piece (a person runs it; against `origin/main` it also lists the older RT-1 and MOD rows): `access words +5` (channel.bind user, channel.end controller, channel.relay.optin user, channel.relay.send user, channel.view controller); `commands +0`; `exclusions +0`; `events +11` (Binding.* x8, Channel.* x3, all v1); `modules +channel`.

## Mutation
sentinel killed (`record_id` added to `Binding.Activated`: the field scan fails); 5/5 killed: (1) kill switch default true, (2) `Channel.DeliveryUpdated` missing from `POLICY_EVENT_TYPES`, (3) `via` required, (4) projector ignores `OptedOut`, (5) `channel:` dropped. No test added. One slip: my first M1 sed flipped three older defaults; found by the first gate (9 feed-settings failures), restored, M1 re-run properly, gate re-run green.

## Gates
- `just check`: green.
- `just gate` (channel tests, hidden-sql, tests/contract, tests/services, module roles log, tl-core auth, ci shards, tests/pins): `.gate/summary.txt` PASS, 1175 passed.
- `just gate-pg` (channel tests, webhooks parity): PASS, 127 passed (the first run caught the SQLAlchemy inspector failing on Postgres collations; the table test now reads `information_schema`).
- Confidentiality, once on sqlite (the diff touches `POLICY_EVENT_TYPES`; `tests/confidentiality` and `test_feed_cards.py`): PASS, 585 passed, 4 xfailed.
- `just pins`: PASS, 19 entries, 241 passed, headroom 347 (WARN under 2500, as before).

## Open questions
Q1 accept the 2,300-line piece or split (STATE Q3). Q2 add the `BND` numbering row (one block in `patterns.yaml`) to S2b's allowed paths. Q3 mirror the `tl-mod-channel` dependency line in the four packages' pyprojects (a `uv.lock` edit in each) or leave modules to `--all-packages`. Q4 owner review at G2a of the 21 setting values, especially the json shapes.

## Candidate learnings
A `sed` range with `n;n;n` is not a one-line mutant; use a script that finds the key. `ruff format` plus a `# fmt: skip` on a long list breaks E501.

## Blocked
none.
