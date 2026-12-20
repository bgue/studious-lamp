# P2-FIELD fx7: tl-schema tests after the channel module

Deviations: baseline file `tests/tools/valid_time_baseline.toml` and `FROZEN` in `test_valid_time_tag.py` were extended
(11 channel classes) on the orchestrator's ruling that this file is the valid-time allow-list, not an owner-held compat
baseline. No event-schemas.json or compat baseline, product, schema or generated file was touched. All nine are fixed.

## Cause (all nine failed on base 2b162e492 in this worktree, confirmed by plain runs)
The channel module (S2a) was committed with its generated output already in sync (`just check`: generated files up to
date), but the hard-coded expected sets in eight tests were not extended. No generator run was needed.

| Test | Cause | Fix |
|---|---|---|
| test_awp_schema `..._feed_policy_set...` | `POLICY_EVENT_TYPES` holds the 8 `Binding.*` and 3 `Channel.*` events; all 11 carry `feed_policy: none` in `schema/modules/channel/events.yaml` | the 11 added to the expected extra set |
| test_ddl `test_only_current_state_classes_get_tables` | channel emits `ch_address cursor instance meter notice proof session`, `cur_channel_binding`, `v_channel_binding`, both dialects: 18 files | list regenerated from `ddl.generate`, diff was exactly these 18 |
| test_ddl_views `..._has_a_view` | `v_channel_binding` | added |
| test_generate (3 tests) | `STATIC_KEYS` lacked the same 18 DDL keys (catalog keys come from `_catalog_keys`) | added, sorted |
| test_offline_classes (2 tests) | `channel.Binding` is a record class with `tl:offline: none` (`binding.yaml:63`, README line 8) | row added to `SPEC_RECORDS` (`none`), count 75 to 76 |

## test_valid_time_tag.py::test_every_event_class_is_tagged_or_baselined (fixed by the qr and models precedent)
The 11 channel event classes (`tl_mod_channel_events.Binding{Created,Activated,OptedIn,OptedOut,Ended,NoticesOnly,
RelayOptedIn,RelayOptedOut}Payload`, `ChannelMessage{Received,Sent}Payload`, `ChannelDeliveryUpdatedPayload`) had no tag and
no baseline row. Checked: none of the 11 has a date or datetime slot (ranges are Ulid, integer, boolean, enums, string),
so no world-time field exists to tag and the reason is true. Chose the qr precedent (P2-QR-S1, b0f02ea5b): 11 rows with
reason "a system act, transaction time is the fact" in the baseline plus the same keys in `FROZEN`
(`test_baseline_never_grows` needs both). Pure insertions, sorted.

## Commands
- each of the eight fixed tests alone/grouped: 21 passed
- `just check`: clean (generated up to date, compat additive, licences ok)
- `just gate packages/tl-schema/tests`: 834 passed, PASS (after the baseline change)
