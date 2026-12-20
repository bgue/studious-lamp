# Runbook — the channel kill switch

Purpose: stop every text and chat message, in and out, of the channel module at once. Module: [channel](../modules/channel/README.md). Related: [field-channel-prelive.md](field-channel-prelive.md).

## When to use
- Trigger: a message storm, a wrong notice sent, a provider problem, or a rehearsal before a live provider (G8).

## Before you start
- Access needed: the platform, company or project settings for the scope to stop.
- Safe to run during business hours: yes.

## Steps
1. Set `channel.kill_switch` to on. It is a boolean with default off; scopes are platform, company and project. Set it at the platform or company layer to stop all projects, or at a project layer to stop one. Settings are set as in [settings.md](settings.md).
   Expected: the notifier reads the switch before every batch, so a running notifier obeys at once.
2. While on, know what happens:
   - Opt-out words (`STOP` and its words) and the `stop` press are still applied and get no reply.
   - Everything else, `HALT` included, is returned `killed`, and nothing is stored.
   - No notice is sent. A killed notice is not replayed when the switch goes off.
   - The feed still carries the notices a stop kept from sending.
   - The route must not acknowledge the provider for `killed` (G8).

## Verify
- Send `STOP` from a bound number: it is applied and gets no reply.
- Send `HALT` from a bound number: it is returned `killed`; no record is written.

## Roll back
- Set `channel.kill_switch` back to off.
- Check by sending a harmless word from a bound number: it is read and answered as before.

## Related
- Setting: `channel.kill_switch` in `schema/settings/platform.yaml`.
- [field-channel-prelive.md](field-channel-prelive.md), [channel-hash-key.md](channel-hash-key.md), module doc [channel](../modules/channel/README.md).
