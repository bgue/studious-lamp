# tl-mod-channel (`tl_mod_channel`)

Purpose: bindings between a person's account and an address on a channel adapter (text, chat), the events a binding and its
messages write, the operational tables of the notifier and the inbound path, and the commands, reads, CLI group and web page of
the field channel (ADR-0035 to ADR-0038, ADR-0080; increments P2-FIELD and P2-SITEFORMS). Depth: `docs/modules/channel/README.md`.

## What it declares
- Record type `channel.Binding` (numbering code `BND`, offline class `none`, no workflow: the `state` column is moved by events).
  States `pending`, `active`, `notices_only`, `ended`; consent `none`, `opted_in`, `opted_out`; a relay opt-in flag.
- Events, all `feed_policy: none`: `Binding.Created`, `Binding.Activated`, `Binding.OptedIn`, `Binding.OptedOut` (reason `word`,
  `press`, `blocked`, `web`), `Binding.Ended`, `Binding.NoticesOnly`, `Binding.RelayOptedIn`, `Binding.RelayOptedOut`, and
  `Channel.MessageReceived`, `Channel.MessageSent`, `Channel.DeliveryUpdated`. No payload holds an address, a body, a record id or
  a record key.
- Operational tables (`schema/modules/channel/ops.yaml`; no event, no rebuild, purged after `channel.retention_days`):
  `ch_address`, `ch_proof`, `ch_session`, `ch_notice`, `ch_meter`, `ch_instance`, `ch_cursor`, and for forms `ch_form_fill`
  (the answers of one open fill per binding), `ch_form_try` (wrong codes per day) and `ch_form_link` (hash of a one-use review
  link). Hash key: `docs/runbooks/channel-hash-key.md`.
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

## Message verbs for forms (P2-SITEFORMS)
The routing and the fill are in `tl_core/channels/` (`grammar.py`, `inbound/receive.py`, `formfill/`, `formplan/`); the forms
side is `tl_mod_forms.message_catalog`. The handlers are passed into `ReceiveEnv` with `formfill.bind` and `bind_confirm`.
**Only tests and demos do that: no server process receives messages yet.** `forms.message.enabled` is off by default; off,
every form word gets the help line.

| Message | Does |
|---|---|
| `FORMS` | numbered list of the person's forms that allow message (five at most) |
| `FILL <number or code> [<record key>]` | opens a form, a permit request (`FILL ptw-hot-work-request`) or a stage (`FILL ptw-sign-on <permit key>`); a form a message cannot fill answers a web link |
| any text while a form is open | the answer to the question; never posted to a thread. Three wrong answers in a row drop the form |
| `BACK`, `SKIP`, `SAVE` | previous question, skip an optional one, save a general form as a draft |
| `NO` | drop the form and delete its answers |
| `YES <code>`, or the Send button in chat | send the reviewed form; the command runs as the person. A bare `Y` sends nothing |

A review holds the answers when they fit `forms.message.review_segments`, else a count and, for a general form with
`api.public_base_url` set, a one-use link (10 minutes). Three wrong codes drop the review; ten in a UTC day lock the
binding's form replies until the next day or a web sign-in. A fill idle for `forms.message.idle_minutes` is deleted.

**While a stop-work waits** (`HALT`, then `Y` or `NO` within ten minutes) an allow list applies (`receive.PASS_BY_STOP`):
`Y` or a bare `YES` confirms it, `NO` cancels it, `HALT`, `HELP`, `START` and the opt-out words work. Every other message and
every form button gets the stop question again, and nothing else happens; an open fill is untouched. An opt-out word voids
the stop-work and says so before the opt-out line, and deletes any fill.

## Configuration
Settings are read from `schema/settings/platform.yaml` (the `channel.*` keys, 21 in all). Defaults shown are the platform file's.

| Setting or env var | Default | Notes |
|---|---|---|
| `channel.kill_switch` | `false` | Stops every text and chat message, in and out. Set at platform, company or project layer. Read before every batch |
| `channel.countries` | `CA`, `US` | Country list |
| `channel.retention_days`, `reply_max_hours`, `inbound_dedupe_hours`, `binding_idle_days`, `rebind_cooloff_hours` | `30`, `24`, `72`, `90`, `24` | Retention, reply window, inbound dedupe, binding idle time, rebind cool-off; units follow each key name (days or hours) |
| `channel.notices.per_person_per_day`, `notices.safety_per_person_per_day`, `notices.record_window_minutes` | `6`, `20`, `60` | Notice caps per person per day (all, safety) and the per-record window |
| `channel.quiet_hours` | sms and chat direct, `19:00` to `06:00` | Per channel kind |
| `channel.spend.monthly_cap_usd`, `spend.alert_percent`, `spend.price_per_unit` | `100`, `80`, `{fake-sms: 0, fake-chat: 0}` | Monthly spend cap in USD, alert threshold in percent, price per unit by adapter |
| `channel.volume.monthly_cap_units` | `2000` | Monthly volume cap in units |
| `channel.relay.enabled`, `relay.max_segments` | `false`, `2` | Relay switch and the maximum segments per relayed message |
| `channel.proof.code_digits`, `proof.ttl_minutes`, `proof.max_attempts`, `proof.sends_per_hour` | `6`, `10`, `3`, `3` | Proof code length, its lifetime in minutes, attempts, and sends per hour |
| `TL_CHANNEL_FAKES` | unset | Dev flag for the fake adapters in `tl_core.channels.registry`; never set in production |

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
- The link of a `notice.form_due` notice points at a record page that does not exist for it (S7c, DEFERRED).
- A fill held by the spend cap or the kill switch gets no line saying so (`form.capped` is not built).

## Confidentiality
No subject link (`ModuleSpec.subjects`), no `ConfidentialSource`, no scanned stream type. Reads go only through this module's own views, answered to
an admin or the binding's own account (`channel.view`).

## Depends on / used by
- Depends on: `tl-core`, `tl-schema`, `tl-adapters`.
- Used by: `tl-web` (the page), `tl-cli`, the field demo, the tests of `tl-core`.

## Rules specific to this package
See `AGENTS.md` in this directory.

## Status
Introduced in P2-FIELD S2a. Last interface change: P2-SITEFORMS S7b (three form tables, the message verbs).
