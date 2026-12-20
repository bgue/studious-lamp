# Runbook — the channel hash key

Purpose: keep the server key that makes the channel module's address, code and body hashes, and know what a lost one costs. Brief: ADR-0036 d3.

## When to use
- Trigger: a backup or restore of a ledger that has channel bindings; a restore that is missing the secret store; a question of why every binding asks for proof again.

## Before you start
- Access needed: the database or the ledger backup.
- Safe to run during business hours: yes (reading and copying only).

## Steps
1. Treat the channel keys as part of the ledger. They are the `int_secret` rows of kind `action` whose owner id is the key id as 26 digits (key 1 is `00000000000000000000000001`). Back them up in the same snapshot, archive or pgBackRest set as the ledger; restore them with it. Never print, log or paste the key.
2. Check after a restore: a binding opted in before the restore can still be matched to its address hash. Start an address that was bound; it is refused as already bound to your account.

## Verify
- The restored database has the key row (`int_secret`, kind `action`). Key 1 is issued fresh on first use only on a clean ledger, one with no binding hashed under it. When a binding already carries `hash_key_id` 1 and the key row is missing, the module refuses (`bindings cannot be used until the channel key is restored`) and issues nothing: restore the secret rows rather than start a new key, which would hash every address differently.

## Roll back
- Restore the secret rows from the backup that holds them. A lost key makes every inbound STOP unknown (the hash cannot be matched; the server logs a warning that bindings exist but no live hash key is found): restore the key. Without them, after a restore every binding must prove its address again, and an opt-out is no longer matched to an inbound STOP of that address until it has proved again (the old hash cannot be recomputed). Until then treat every restored binding as silent.

## Related
- ADR-0036 (the hash key, d3), `packages/tl-modules/channel/AGENTS.md`, `ledger-archive-and-verify.md`, `restore-from-archive.md`.
- `docs/runbooks/field-channel-prelive.md` (the pre-live checklist, step 3).
