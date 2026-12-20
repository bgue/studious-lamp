# tl-mod-channel (`tl_mod_channel`)

Purpose: bindings between a person's account and an address on a channel adapter (text, chat), the events a binding and its
messages write, the operational tables of the notifier and the inbound path, and the commands, reads, CLI group and web page of
the field channel (ADR-0035 to ADR-0038; increment P2-FIELD, `docs/tickets/P2-FIELD/`). Depth: `docs/modules/channel/README.md`.

## What it declares
- Record type `channel.Binding` (numbering code `BND`, offline class `none`, no workflow: the `state` column is moved by events).
  States `pending`, `active`, `notices_only`, `ended`; consent `none`, `opted_in`, `opted_out`; a relay opt-in flag.
- Events, all `feed_policy: none`: `Binding.Created`, `Binding.Activated`, `Binding.OptedIn`, `Binding.OptedOut` (reason `word`,
  `press`, `blocked`, `web`), `Binding.Ended`, `Binding.NoticesOnly`, `Binding.RelayOptedIn`, `Binding.RelayOptedOut`, and
  `Channel.MessageReceived`, `Channel.MessageSent`, `Channel.DeliveryUpdated`. No payload holds an address, a body, a record id or
  a record key.
- Operational tables (`schema/modules/channel/ops.yaml`; no event, no rebuild, purged after `channel.retention_days`):
  `ch_address`, `ch_proof`, `ch_session`, `ch_notice`, `ch_meter`, `ch_instance`, `ch_cursor`. Hash key: `docs/runbooks/channel-hash-key.md`.
- Settings `channel.*` (`schema/settings/platform.yaml`, 21 keys); words `channel.view` (controller), `channel.bind`,
  `channel.relay.send`, `channel.relay.optin` (user), `channel.end` (controller); reserved source prefix `channel:`.

## Public interface
| Symbol | Kind | Purpose |
|---|---|---|
| `tl_mod_channel.module:spec` | function | Module spec (entry point `throughline.modules` / `channel`) |
| `tl_mod_channel.module:CHANNEL_COMMANDS` | tuple | The nine command rows: model, handler, access word, `delegation: excluded:reserved` |
| `tl_mod_channel.views.own_bindings(conn, account)` | function | The caller's own bindings; the address is never returned, only a masked tail |
| `tl_mod_channel.views.all_bindings(conn, actor)` | function | All bindings, admin only |
| `tl_mod_channel.optout.apply_opt_out`, `apply_opt_in` | functions | Consent changes; core imports no module, so the caller passes them in through `ReceiveEnv.opt_out` and `.opt_in` |
| `tl_mod_channel.cli:channel_app` | Typer group | CLI group `channel` |
| `tl_mod_channel.cli_relay` | Typer group | `tl channel relay send`, `optin`, `optout` |
| `tl_mod_channel.report` | functions | Counts by kind, units and money against the caps (behind `tl channel status`) |

## Commands
Nine commands, all self-service: the actor is the person, and no command takes an account. None is proposable, and each carries
`delegation: excluded:reserved` (an agent has no way in). `StartBinding` and `ConfirmBinding` take no idempotency key.

| Command | Access word |
|---|---|
| `StartBinding` | `channel.bind` |
| `ConfirmBinding` | `channel.bind` |
| `OptOut` | `channel.bind` |
| `OptIn` | `channel.bind` |
| `EndBinding` | `channel.bind` (ending another account's binding also needs `channel.end`) |
| `SetNoticesOnly` | `channel.bind` |
| `RelayThreadMessage` | `channel.relay.send` (a command that sends is the last write of its unit) |
| `OptInRelay` | `channel.relay.optin` |
| `OptOutRelay` | `channel.relay.optin` |

Handlers live in `handlers/`. Commands run inbound only through `tl_core.channels.act.act_as_person`; no caller imports a handler.

## Reads, CLI and web
- CLI group `channel` (`tl_mod_channel.cli:channel_app`):
  - `tl channel bindings`: own bindings; `--all` for an admin.
  - `tl channel status`: counts by kind, units and money against the caps; admin only; stands for `tl report channel`.
  - `tl channel relay send KEY MESSAGE_ID --project P`, `tl channel relay optin`, `tl channel relay optout`. `--actor` works on a
    ledger file only (ADR-0009).
- Web: `/web/me/channels` "My text and chat" (`tl-web`), with the relay switch and the thread "Send as text" button.

## Files
- `names.py`: record type, words and state names.
- `projectors/binding.py`: `BindingProjector`. The eight `Binding.*` events move the row; the three `Channel.*` events only move the
  envelope version. It creates the operational tables and never writes or clears them.
- `handlers/`: `start`, `confirm`, `consent`, `relay`, `proof`, `hashing`, `phones`, `purge`, `texts`, `common`. The refusal texts
  are fixed in `handlers/texts.py`.
- `optout.py`, `views.py`, `report.py`, `cli.py`, `cli_relay.py`.

## Known gaps
- The relay column is not cleared by an opt-out: event order governs, so `tl channel bindings` can read "relay on" after STOP and
  START.
- `get_record`, `get_record_by_id` and `link_trace` still return a Binding row (UI only).
- `Binding.Created` (account, keyed hash) is served by `record_history`, `/events`, SSE and webhooks to any company reader (owner
  question Q8).
- `purge_due` and the `ch_notice` and `ch_meter` purge are not wired into any worker.

## Confidentiality
No `SUBJECT_LINKS` row, no `ConfidentialSource`, no scanned stream type. Reads go only through this module's own views, answered to
an admin or the binding's own account (`channel.view`).

## Depends on / used by
- Depends on: `tl-core`, `tl-schema`, `tl-adapters`.
- Used by: `tl-web` (the page), `tl-cli`, the field demo, the tests of `tl-core`.

## Rules specific to this package
See `AGENTS.md` in this directory.

## Status
Introduced in P2-FIELD S2a. Last interface change: P2-FIELD T15a (documentation only).
