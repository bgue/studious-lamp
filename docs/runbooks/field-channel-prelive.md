# Runbook — Field channel: before a live provider

Purpose: the checklist (G8) to finish before any real number receives a text. Module: [channel](../modules/channel/README.md). Decisions: ADR-0035 to ADR-0039.

Nothing here is run by the build. The confidentiality walk rows are written, not run: `tests/confidentiality/test_field_walk.py` has the rows. Run them on both databases at G8. Until then, say "not run" where a row has not been run.

## When to use
- Trigger: a request to connect a real provider, a real number or a real chat platform to the channel module.

## Before you start
- Access needed: the repository, the owner (for the legal and key questions), the settings access for the project.
- Safe to run during business hours: yes (reading and running tests only; no real send).

## Steps
1. Postgres suite. Run the gate on the touched directories on Postgres, then the whole parity suite on a quiet slot, then the field walk on Postgres. Use explicit paths; never a bare gate.
   ```
   just gate-pg <touched paths>
   just test-parity
   just gate-pg tests/confidentiality/test_field_walk.py
   ```
   Expected: each run passes; record "not run" for any that did not run.
2. Provider and region. Pick the provider and the region under `docs/adr/0039-sms-provider-and-chat-platform-criteria.md`. Record the region and the data location. The owner answers legal questions L1 to L7 of that ADR (consent, carrier registration, Quebec, hours, residency, lead time, relay consent).
   ```
   docs/adr/0039-sms-provider-and-chat-platform-criteria.md
   ```
   Expected: the provider, the region and the answers L1 to L7 are written by the owner in the decision record; none is assumed.
3. Hash key custody. Follow `docs/runbooks/channel-hash-key.md`. The owner answers question Q8: who holds the hash key, how it rotates, and how it is backed up. The key is never in the repo, never printed and never pasted.
   ```
   docs/runbooks/channel-hash-key.md
   ```
   Expected: the custody answer is recorded; a restore check shows the key row is present.
4. G8 route preconditions. The provider route, the signature verifier and the listener are merged and security reviewed. The route must not acknowledge the provider for a message that `receive` returned as `killed`, so the provider retries after the switch is off. The route must not run on the web. The per-address reply limit row and the send after commit row are closed, or accepted by the owner.
   ```
   packages/tl-core/src/tl_core/channels/inbound/receive.py
   ```
   Expected: the route code returns no acknowledgement for `killed`; the owner accepts or closes the two rows.
5. Rehearse the kill switch. Turn the switch on and off in a test project and check the behaviour the runbook describes. The verifier checks that STOP is still applied while killed.
   ```
   docs/runbooks/channel-kill-switch.md
   ```
   Expected: STOP is applied while killed; other inbound messages return `killed`; the switch goes back to off.
6. Caps. Set the caps for the project: `channel.notices.per_person_per_day`, `channel.spend.monthly_cap_usd` and `channel.volume.monthly_cap_units`. Check that the alert at `channel.spend.alert_percent` reaches the project admins. Settings are set as described in the settings runbook.
   ```
   docs/runbooks/settings.md
   ```
   Expected: the three caps and the alert percent show the agreed values; the alert reaches an admin in a test.
7. Dry run. Run a dry run with the fake adapters only (`fake-sms`, `fake-chat`). Then send to one owner number.
   Expected: the dry run completes with no real send; the one owner number receives one notice, and the owner confirms it.

## Forms by message (P2-SITEFORMS): extra rows before `forms.message.enabled` is turned on

The switch is off by default. None of these is done; each is a row to finish or to have the owner accept.

| Row | Look at | Expected |
|---|---|---|
| The inbound route passes the form handlers (`formfill.bind`, `bind_confirm`) into `ReceiveEnv` | `packages/tl-core/src/tl_core/channels/formfill/bind.py` | today only tests and demos do |
| Something calls `due_notice.run_due` | `packages/tl-modules/forms/src/tl_mod_forms/due_notice.py` | no scheduler exists |
| The due notice link opens a page | `packages/tl-core/src/tl_core/channels/notify/send.py` | today it points at a record page that does not exist (S7c) |
| Forms message walk rows run on both databases: `just gate tests/confidentiality/test_forms_message_walk.py` and `just gate-pg` on it | `tests/confidentiality/test_forms_message_walk.py` | pass, or "not run" |
| Prompt, review, link and notice wording, the essential line set, message spend | `packages/tl-core/src/tl_core/channels/notify/templates.py`, `formfill/lines.py` | owner gate G4b |
| `channel.reply_max_hours` is not set under 24 | `docs/build-spec/DEFERRED.md` | or the column of that row is added first |
| One message after an opt-out word, with the carrier | `docs/build-spec/DEFERRED.md` | owner and provider rule on the two-line answer and on `END`, `CANCEL` as form answers |
| Which shipped forms list `message` (today only `ptw-hot-work-request` of the permit pack; `FILL` opens the stage forms although they list `web`) | `schema/fixtures/packages/co.throughline.permits@1.0.0.yaml` | owner decides |
| A project time zone for shifts and form days (S12) | `docs/tickets/P2-SITEFORMS/S12-site-time-zone.md` | done before a site uses permits or daily forms |

## Verify
- Each step has one command or one file to look at, listed above.
- The walk rows and the gate results are recorded with "not run" where they have not run.

## Roll back
- Set `channel.kill_switch` on at the platform or company layer (all projects), or at a project layer (one project). Then follow [channel-kill-switch.md](channel-kill-switch.md).

## Related
- ADRs 0035 to 0039 (`docs/adr/`), in particular [ADR-0039](../adr/0039-sms-provider-and-chat-platform-criteria.md).
- Runbooks: [channel-hash-key.md](channel-hash-key.md), [channel-kill-switch.md](channel-kill-switch.md), [settings.md](settings.md).
- Module doc: [channel](../modules/channel/README.md).
