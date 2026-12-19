# tl-mod-channel

Purpose: bindings between a person's account and an address on a channel adapter (text, chat), the events a binding and its
messages write, the operational tables a notifier and an inbound path will use, and the settings and access words of the
field channel (ADR-0035 to ADR-0038; increment P2-FIELD, `docs/tickets/P2-FIELD/`). This piece (S2a) is the registry: no
command, no handler, no route, no tool, no CLI group. S2b adds the binding commands and reads; S3 the notifier; S4 the inbound path.

## What it declares
- Record type `channel.Binding` (numbering code `BND`, offline class `none`, no workflow: the `state` column is moved by events).
  States `pending`, `active`, `notices_only`, `ended`; consent `none`, `opted_in`, `opted_out`; a relay opt-in flag.
- Events, all `feed_policy: none` and all in `POLICY_EVENT_TYPES`: `Binding.Created`, `Activated`, `OptedIn` (consent text version),
  `OptedOut` (reason `word`, `press`, `blocked`, `web`), `Ended`, `NoticesOnly`, `RelayOptedIn`, `RelayOptedOut`, and
  `Channel.MessageReceived`, `Channel.MessageSent`, `Channel.DeliveryUpdated`. They sit on the binding's stream (stream type
  `channel.Binding`). No payload holds an address, a body, a record id or a record key (README D4); a test scans for it.
- Operational tables (`schema/modules/channel/ops.yaml`; no event, no rebuild, purged after `channel.retention_days`):
  `ch_address`, `ch_proof`, `ch_session`, `ch_notice`, `ch_meter`, `ch_instance`, `ch_cursor`.
- Settings `channel.*` (`schema/settings/platform.yaml`, values of README D6), words `channel.view` (controller),
  `channel.bind`, `channel.relay.send`, `channel.relay.optin` (user), `channel.end` (controller), and the reserved source prefix `channel:`.
- On `Thread.MessagePosted` (core): optional `via` (`sms`, `chat`) and `binding_id`.

## Files
- `tl_mod_channel.module:spec` (entry point `throughline.modules`; `CHANNEL_COMMANDS = ()`), `names.py`.
- `projectors/binding.py`: `BindingProjector` (the eight `Binding.*` events move the row; the three `Channel.*` events only move the
  envelope version). It creates the operational tables and never writes or clears them.

## Confidentiality
No `SUBJECT_LINKS` row, no `ConfidentialSource`, no scanned stream type (D4). Reads go only through this module's own views
(S2b), answered to an admin or the binding's own account (D15).

## Depends on / used by
Depends on: `tl-core`, `tl-schema`, `tl-adapters`. Used by: nothing yet.
