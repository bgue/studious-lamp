# P2-FIELD-S2a: module `channel`: schema, settings, events, access words, tables, registry rows

Status: ready to stack (r1b 2026-12-19; facts read at `5bfa60ed5`; stacks on the S1 commit; dispatched in W2)
kind: piece
tier: builder
review: full
Labels: schema, core (additive thread fields, reserved prefix), parity
Depends on: S1 (names only: the address and channel kind words). Runs beside T2 to T4 (no shared file).
Branch: `p2/field-s2a-channel-schema`
Worktree: `/home/user/wt/field-s2a`
Approver: owner (APPROVALS id `P2-FIELD-S2A`, gate G2a): schema merge, settings and their values, access words, new package and lock lines, additive `Thread.MessagePosted` fields.

## Goal
A module `channel` (`tl-mod-channel`, import `tl_mod_channel`) is installed with an empty command list: the record type `channel.Binding`, its lifecycle and relay events, the three `Channel.*` events, the operational tables, the settings of README D6, five access words, the feed policy rows, the `channel:` source prefix, and two additive optional fields on `Thread.MessagePosted`. Every registry row of the increment is declared here (D5), so later pieces move only the command count. No command, no handler, no route.

## Brief references (pasted, abridged; ADR-0035 d8, d10; ADR-0036 d1, d3; ADR-0037 d1, d12, d13, d16; ADR-0038 d4, d5; README D4, D5, D6, D15)
- `channel.Binding`: states `pending`, `active`, `notices_only`, `ended`; names the account, the adapter instance, the address kind (`phone_e164`, `chat_user_id`), a keyed hash of the address, the consent state and the relay opt-in. Events carry the binding id and HMAC-SHA256 of `<kind>:<instance>:<address>` under a server key in the secret store; the address sits in the purgeable `ch_address`.
- Ledger never holds bodies: `Channel.MessageReceived`, `Channel.MessageSent` (template id, class, channel kind, `relay` flag), `Channel.DeliveryUpdated` carry ids, direction, binding id, adapter, body MAC and status. **README D4: no payload holds a record id or key; `ch_notice` holds them.**
- `channel.kill_switch` (platform, company, project) read per batch; settings as D6; every change a `Setting.Changed` event; `channel.view` is admin or own account only (D15).
- Thread: `Thread.MessagePosted` gains optional `via` (`sms` or `chat`) and `binding_id`; the thread never holds an address.

## Built facts (tree `5bfa60ed5`; read, do not re-derive)
- Pattern module: `packages/tl-modules/route/` (`pyproject.toml` entry point `throughline.modules`, `module.py` with a `spec`, `names.py`, `projectors/`, README and AGENTS), schema `schema/modules/route/{module,traveler,events}.yaml`, empty-spec precedent in RT-1 S2. Operational-table precedent: `schema/modules/forms/intake_body.yaml` (`tl:current_state`, no projector, not rebuilt). Setting precedent: `schema/settings/platform.yaml` `integration.kill_switch` (type, default, scopes, lockable, risk, since).
- Access words: `schema/settings/access-words.yaml` maps each word to `read`, `user` or `controller` only. Thread payload: `schema/core/threads.yaml` `ThreadMessagePostedPayload` (message_id, record_id, author, body, mentions, record_refs, kind, record_creator).
- Reserved prefixes: `packages/tl-core/src/tl_core/services/reserved.py` `PHASE2_SOURCE_PREFIXES = ("job:",)`; test `tests/contract/test_reserved_prefixes.py` (`SOURCES`). Feed: `packages/tl-core/src/tl_core/feed/cards.py` `POLICY_EVENT_TYPES` (L-P2-RT1-3: a `feed_policy: none` event needs a row). Scanned streams: `confidentiality.py` `SCANNED_STREAM_TYPES` has no `channel.*`; do not add one (D4).
- Account kinds: `person`, `agent`, `sim` (`tl_core/auth/accounts.py`). `tests/pins/manifest.json` pins `settings_keys` and `workspace_members`; `just pins-update` derives them (a person runs it).

## Design fixed by the supervisor (change only by *Blocked*)
- Record type `channel.Binding`, numbering `BND`, offline class `none`, workflow none beyond the state field; confidentiality: no `ConfidentialSource` row, no `SUBJECT_LINKS` row (D4, D15); reads only through the module's own views (S2b).
- Events (all `feed_policy: none`, rows in `POLICY_EVENT_TYPES`): `Binding.Created`, `Binding.Activated`, `Binding.OptedIn` (consent text version), `Binding.OptedOut` (reason `word`, `press`, `blocked`, `web`), `Binding.Ended`, `Binding.NoticesOnly`, `Binding.RelayOptedIn`, `Binding.RelayOptedOut`, `Channel.MessageReceived`, `Channel.MessageSent`, `Channel.DeliveryUpdated`. A test scans every payload model for a record-id field and every sample payload for a ULID (Sec-14).
- Tables (`ops.yaml`, operational, purge by `channel.retention_days`): `ch_address(binding_id, adapter_instance, address_kind, address, purge_after)`, `ch_proof(binding_id, code_hash, attempts, sends_hour, expires_at)`, `ch_session(binding_id, record_id, plan_json, nonce, attempts, used, expires_at)`, `ch_notice(notice_id, binding_id, record_id, record_key, template_id, class, kind, state, units, created_at)`, `ch_meter(project, month, kind, units, usd_micro)`, `ch_instance(adapter, instance_id)`, `ch_cursor(name, seq)` (the notifier's position, as the rules worker's cursor).
- Settings: the D6 list in `platform.yaml`, with `channel.kill_switch` (bool false, lockable, platform, company, project). Words: `channel.view: controller`, `channel.bind: user`, `channel.end: controller`, `channel.relay.send: user`, `channel.relay.optin: user`.
- `Thread.MessagePosted` `via` (enum `sms`, `chat`) and `binding_id` (Ulid), both optional; `just gen`; `channel:` added to `PHASE2_SOURCE_PREFIXES` and to the test.
- Package: `packages/tl-modules/channel/` with the module spec (`CHANNEL_COMMANDS = ()`), `names.py`, a projector for the Binding lifecycle events, README and AGENTS, `pyproject.toml` as `tl-mod-route`'s; root `pyproject.toml` sources and the lines every module has (`grep -rn "tl-mod-route" pyproject.toml packages/*/pyproject.toml uv.lock` and mirror them), `uv.lock` for this package only; `docs/reports/P2-TOOLS/durations-baseline.txt` row `mod-channel` (S8 precedent).
- Decision envelope: D? `Binding.OptedOut` reason words, default the four above; D? numbering prefix, default `BND`.

## Context (at most 10)
`packages/tl-modules/route/src/tl_mod_route/{module.py,names.py}` and its `pyproject.toml`; `schema/modules/route/module.yaml`; `schema/modules/forms/intake_body.yaml`; `schema/settings/platform.yaml` (lines 270 to 290); `schema/core/threads.yaml` (88 to 120); `packages/tl-core/src/tl_core/services/reserved.py`; `packages/tl-core/src/tl_core/feed/cards.py` (55 to 100); `docs/reports/P2-RT1/S2.md`, `S8.md`, `S9.md` (the pins a module moves).

## Allowed paths
`packages/tl-modules/channel/**`; `schema/modules/channel/**`; `schema/settings/platform.yaml`, `schema/settings/access-words.yaml`; `schema/core/threads.yaml` and `just gen` outputs; `packages/tl-core/src/tl_core/services/reserved.py`, `packages/tl-core/src/tl_core/feed/cards.py` (rows only); root `pyproject.toml` and `uv.lock` (this package only); the pin files named below; `docs/reports/P2-FIELD/S2a.md`. Not allowed: any handler or command, `confidentiality.py`, `SUBJECT_LINKS`, `tl_api`, `tl_web`, any other module.

## Pins (L-P2-RT1-2; `ls` each path first)
Run `just pins` (all of `dev/pins.list`) once, and name: `packages/tl-core/tests/test_hidden_sql_size.py` (report the headroom, expected unchanged at 347), `tests/contract/test_reserved_prefixes.py`, `packages/tl-tui/tests/test_module_roles_log.py`, `packages/tl-core/tests/auth/test_access_words.py`, `dev/tests/test_ci_shards.py`, `tests/contract/test_webhook_catalog_contract.py` and `tests/parity/test_webhooks_parity.py` (add `MODULE_STREAMS` rows), `tests/pins/test_manifest.py`, `tests/services/test_modules.py`, `test_module_hooks.py`, `test_modules_offline.py`, `test_module_conformance.py`. The walk: the feed walk that covers `POLICY_EVENT_TYPES` rows, once (`grep -rln POLICY_EVENT_TYPES tests packages/*/tests`). The event-schema compat check passes additive fields; a demanded baseline refresh is Blocked (tranche release, as RT-1 S7). Say in the report what `just pins-update` must print as the PERMISSION DELTA (a person runs it).

## Tests to add
`packages/tl-modules/channel/tests/`: schema and DDL on both dialects; every event type loads with its sample; the Binding projector replays Created, Activated, OptedIn, OptedOut, Ended to the right state; the payload scans of Sec-14; settings have the D6 defaults and scopes; the new thread fields are optional and a payload without them still validates; the five words exist at the stated level; sqlite and Postgres give the same table shapes.

## Mutation cap
Sentinel (an event payload gains `record_id`: the scan test fails) plus at most 5: (1) `channel.kill_switch` default true; (2) a `feed_policy: none` event missing from `POLICY_EVENT_TYPES`; (3) `via` made required; (4) the projector ignores `OptedOut`; (5) `channel:` dropped from the reserved prefixes.

## Gate
`just check`, then once `just gate packages/tl-modules/channel/tests packages/tl-core/tests/test_hidden_sql_size.py tests/contract tests/services packages/tl-tui/tests/test_module_roles_log.py packages/tl-core/tests/auth dev/tests/test_ci_shards.py tests/pins` and `just gate-pg packages/tl-modules/channel/tests tests/parity/test_webhooks_parity.py`; `just pins`. Create `.gate/`. If `tests/services` is slow, name the five files above instead (L-P2-I1-2).

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-FIELD/S2a.md`; deviations first; the pins moved, the headroom, the three mutation lines, gate lines. Commits `P2-FIELD-S2a: <summary>` plus the harness trailer; no model names. Do not merge; do not push.

## Escalation triggers
Blocked if: a `SUBJECT_LINKS` row or a scanned stream type seems needed; the compat check demands a baseline refresh; a command is needed; the package needs a dependency beyond the module pattern; the pieces exceed about 1,500 lines (split S2a1 schema and settings, S2a2 tables and rows); two failed gates.

## Blocked
(builder writes here)

## Decision
D4, D5, D6, D15 (plan). Owner reviews the setting values at G2a.
