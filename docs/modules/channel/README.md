# Module spec: channel (text, chat and relay)

Status: as built for P2-FIELD on the merged tree. Written by: P2-FIELD-T15b, from the merged tree and the ADRs listed below.
Package README: `packages/tl-modules/channel/README.md`. Module notes: `packages/tl-modules/channel/AGENTS.md`.
Runbooks: [field-channel-prelive.md](../../runbooks/field-channel-prelive.md) (`docs/runbooks/field-channel-prelive.md`), [channel-kill-switch.md](../../runbooks/channel-kill-switch.md) (`docs/runbooks/channel-kill-switch.md`), [channel-hash-key.md](../../runbooks/channel-hash-key.md) (`docs/runbooks/channel-hash-key.md`).
Decisions: [ADR-0035](../../adr/0035-channel-contract-and-adapter-registry.md) (`docs/adr/0035`, contract and adapters), ADR-0036 (identity binding and consent), ADR-0037 (conversation, confirm, media, retention and cost), ADR-0038 (`docs/adr/0038`, outbound notices), ADR-0039 (provider and region, proposed).

## Purpose
The channel module lets a person receive and answer work texts (SMS) and chat messages, and lets the platform send fixed-template notices to them. It holds:

Forms filled by text or chat (`FORMS`, `FILL`, `YES <code>`) are described in the
[channel package README](../../../packages/tl-modules/channel/README.md).
self-service bindings of a person to an address (a phone number or a chat user); a short inbound grammar; `HALT` for tier A; and an option-B relay, where a person
sends one thread message as a text or chat message to people who opted in. No real provider is connected. The build uses fakes only (`fake-sms`, `fake-chat`).

## Record types
| Type | Table | Purpose | Code |
|---|---|---|---|
| `channel.Binding` | `cur_channel_binding` | One person's binding to one address: state (pending, active, notices_only, ended), consent, relay switch | `BND` |

The address is never in the ledger or its events. The binding keeps a keyed hash of it and a masked tail (see [channel-hash-key.md](../../runbooks/channel-hash-key.md)); `ch_address` holds it in clear until the purge.

Operational tables (not ledger events; a rebuild never clears them): `ch_address`, `ch_proof`, `ch_session`, `ch_notice`, `ch_meter`, `ch_instance`, `ch_cursor`.
`ch_address` holds the address in clear until the purge (`purge_after`, `packages/tl-modules/channel/src/tl_mod_channel/handlers/purge.py`); `ch_notice` holds the record id and key a notice is about. The purge is not wired into a worker yet (see Not built yet).

## Events
| Event type | Meaning |
|---|---|
| `Binding.Created` | A binding was started; the address is pending proof |
| `Binding.Activated` | The address was proved (code sent and typed back); the binding is active |
| `Binding.OptedIn` | Consent to notices is recorded for the binding |
| `Binding.OptedOut` | Consent is withdrawn; the reason is `word`, `press`, `blocked` or `web` |
| `Binding.NoticesOnly` | The person chose notices only, no replies |
| `Binding.Ended` | The binding ended (by the person, an admin, or idle purge) |
| `Binding.RelayOptedIn` | The person turned relay texts on |
| `Binding.RelayOptedOut` | The person turned relay texts off |
| `Channel.MessageReceived` | An inbound message was read (on the binding's stream; body not in the event) |
| `Channel.MessageSent` | An outbound message was sent (on the binding's stream; body not in the event) |
| `Channel.DeliveryUpdated` | A provider delivery status arrived for a sent message |

The eight `Binding.*` and three `Channel.*` events carry no address, body, record id or key.

## Commands
Nine commands. Each is the actor's own action: none is proposable, and each carries `delegation: excluded:reserved` (no agent acts for a person on their own address; no delegation policy may name them). No generic command is allowed on a binding.

| Command | Word | Notes |
|---|---|---|
| `StartBinding` | `channel.bind` | Starts a binding; sends a proof code |
| `ConfirmBinding` | `channel.bind` | Checks the code the person typed back |
| `OptOut` | `channel.bind` | Withdraws notice consent |
| `OptIn` | `channel.bind` | Gives notice consent again |
| `EndBinding` | `channel.bind` | Ends a binding; ending another account's binding also needs `channel.end` |
| `SetNoticesOnly` | `channel.bind` | Notices only, no replies |
| `RelayThreadMessage` | `channel.relay.send` | Sends one thread message as text or chat to people who opted in |
| `OptInRelay` | `channel.relay.optin` | Turns relay texts on for the binding |
| `OptOutRelay` | `channel.relay.optin` | Turns relay texts off for the binding |

Reads need `channel.view`.

## Visibility
A person sees only their own bindings. An admin sees masked rows (the masked tail, the state and the consent, never the address). A hidden record, an unknown key and a missing key all get the same fixed text: "no record was found for that key". The viewer defaults to the lowest clearance (`tl_core.confidentiality`, ADR-0016).

## Surfaces
- CLI `tl channel bindings`, `tl channel status`, and `tl channel relay send|optin|optout` (`packages/tl-modules/channel/src/tl_mod_channel/cli.py`, `cli_relay.py`).
- Web: `/web/me/channels` ("My text and chat", `packages/tl-web/src/tl_web/pages/channels.py`): start, confirm, opt out and opt in, notices only, end.
- Thread: the "Send as text" button on a thread message and the relay switch are planned in P2-FIELD-T07b and are not built on this branch.
- Feed: the notice lines a stop kept from sending are read by `tl_core.channels.notify.feed` and shown on the record.
- Inbound: `receive` (`packages/tl-core/src/tl_core/channels/inbound/receive.py`) reads one inbound request. No provider route calls it yet (G8).

## Settings
Settings in `schema/settings/platform.yaml`. Values are the plan's defaults; the owner reviews them at gate G2a. Each key's scopes (platform, company, project) are in the YAML.

| Key | Default | Meaning |
|---|---|---|
| `channel.kill_switch` | `false` | Stops every text and chat message, in and out (see [channel-kill-switch.md](../../runbooks/channel-kill-switch.md)) |
| `channel.countries` | `[CA, US]` | The countries whose phone numbers may be bound |
| `channel.retention_days` | `30` | Days an address, a proof, a session and a notice row are kept after they are done with |
| `channel.reply_max_hours` | `24` | Hours after a person's last message the platform may answer them with a reply |
| `channel.inbound_dedupe_hours` | `72` | Hours a provider's message id is remembered to drop a redelivery |
| `channel.binding_idle_days` | `90` | Days a binding may be unused before it ends |
| `channel.rebind_cooloff_hours` | `24` | Hours after a binding ends before the same address may be bound again |
| `channel.notices.per_person_per_day` | `6` | Notices one person may be sent in a day on one channel kind, all classes counted |
| `channel.notices.safety_per_person_per_day` | `20` | Safety notices one person may be sent in a day on one channel kind |
| `channel.notices.record_window_minutes` | `60` | Minutes a second notice about the same record to the same person is held back |
| `channel.quiet_hours` | sms and chat_direct, 19:00 to 06:00 | Hours when `blocking` notices are held, per channel kind, in the project's local time |
| `channel.spend.monthly_cap_usd` | `100` | Most US dollars that sends may cost one project in a month |
| `channel.spend.alert_percent` | `80` | Percent of the monthly spend cap at which project admins are alerted |
| `channel.spend.price_per_unit` | fake-sms 0, fake-chat 0 | US dollars per unit, by adapter name; a missing adapter costs nothing |
| `channel.volume.monthly_cap_units` | `2000` | Most units (segments or messages) one project may send in a month |
| `channel.relay.enabled` | `false` | Whether a person may send a thread message as a text or chat message to people who opted in |
| `channel.relay.max_segments` | `2` | Most text segments a relayed message may take |
| `channel.proof.code_digits` | `6` | Digits in the code that proves an address |
| `channel.proof.ttl_minutes` | `10` | Minutes a proof code works |
| `channel.proof.max_attempts` | `3` | Wrong tries a proof code allows before it is voided |
| `channel.proof.sends_per_hour` | `3` | Proof codes that may be sent to one address in an hour |

## Not built yet
Rows of the deferred list: [DEFERRED.md](../../build-spec/DEFERRED.md).
- The provider route, the signature verifier and the listener (G8).
- `purge_due` is written, but the notice and meter purge is not wired into a worker.
- The relay column does not follow STOP and START; event order governs.
- The per-address reply limit.
- Send after commit.
- Tier B.
- A stop button on notices.
- A role-addressed admin alert.
- Relaying a colleague's message.
- The CLI thread text.

## Related
- ADRs 0035 to 0039 (listed in the header).
- Runbooks: [field-channel-prelive.md](../../runbooks/field-channel-prelive.md), [channel-kill-switch.md](../../runbooks/channel-kill-switch.md), [channel-hash-key.md](../../runbooks/channel-hash-key.md).
- Settings: [settings.md](../../runbooks/settings.md).
- Package notes: `packages/tl-modules/channel/README.md`, `packages/tl-modules/channel/AGENTS.md`.
