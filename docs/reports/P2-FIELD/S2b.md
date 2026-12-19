# P2-FIELD-S2b: binding commands: proof, consent, opt-out, self-service only

Branch `p2/field-s2b-binding-commands` (from `p2/field` at `0d88a7115`). Status: complete; the F3 core fix and the review fixes F1-F11 are in (commits after `1f8863a69`).

## Deviations (first)
1. **F3, fixed in core (owner-authorised).** A binding showed in `list_records` and as a feed card. New `tl_core/unlisted.py` (`UNLISTED_RECORD_TYPES`, `not_unlisted()`); `list_records`, the query compiler (`run_query`, search) and `search_linkable` (`link_queries.py`, a fourth read path beyond the named files) leave `channel.Binding` out; `feed/cards.py` treats its `Record.*` events as plumbing. `list_feed` needed no edit. Test `test_not_listed.py`: red (2 failed) before, green after. Hidden-SQL statement, `SUBJECT_LINKS`, `confidentiality.py`, `POLICY_EVENT_TYPES` untouched; headroom 347 unchanged.
2. **Size.** Hand-written diff about 2,900 lines before the fixes; the owner accepted it, no split.
3. **Files outside Allowed paths, all named by Pins or forced by a gate:** `docs/reference/openapi.json` (regenerated; `just check` demands it), `dev/permissions.snapshot.json` (`just pins-update`), `tests/services/test_module_role_seams.py` and `packages/tl-api/tests/test_module_hooks_api.py` (pin tests, six rows), `packages/tl-api/tests/test_commands.py` (count term; the second count term is in `test_api_proposals.py`), `tests/confidentiality/test_field_walk.py` (walk row `::report`: collected, NOT run). `pins-update` also rewrote `packages/tl-schema/compat/event-schemas.json`; reverted. No baseline, no `compat-update`.
4. `test_settings_definitions.py::test_the_platform_file_defines_the_keys_of_decision_d2` failed on the base (S2a added 22 `channel.*` keys without listing them); I listed them. S2a's `test_module_spec.py` changed from "no command" to "six commands".

## Decisions (D?)
- `StartBinding.adapter_instance` is the adapter's name (`fake-sms`); the instance Ulid is kept in `ch_instance`.
- A second `StartBinding` for the same address is a resend (new code, caps apply); for another address while a code is live it is refused; a dead proof gives way (old pending binding ends, reason `replaced`, no cool-off).
- `OptOut` takes `reason` fixed to `web` for a person; `OptOut` and `OptIn` take an optional `binding_id` (none: every live own binding). `apply_opt_out(uow, binding_id, reason, by)` takes the unit of work, not `conn` (it writes an event), and is the function S4 calls.
- Keyed hashes: one server key per key id in `int_secret` (kind `action`, owner id the key id as 26 digits; the schema has no channel owner kind), with a labelled sub-key per purpose (address, code, body MAC), so the three never alias.
- Proof sends are `Channel.MessageSent` events (template `binding.proof`); the hourly cap counts them per binding, account and `address_hash` from `effective_at`, so it works on the injected clock.
- `ConfirmBinding` returns a result with no events for every failure (wrong, expired, voided, none): a raise would roll back the attempt count. The page treats `events == []` as `MSG_BAD_CODE`.
- Errors are existing mapped classes with fixed texts (`ForbiddenError`, `InvalidAccountError`, `InvalidStateError`, `RecordNotFoundError`): a new `ServiceError` needs a `tl_api/errors.py` row. A colleague's binding answers as unknown unless `channel.end` is held. `all_bindings` is admin only (D15).
- Phone countries: `channel.countries` plus small tables in `handlers/phones.py` (Canadian area codes; Caribbean and territories refused); the tables need upkeep.

## What was built
Six commands under `channel.bind`, none proposable, each `excluded:reserved` with an exclusions row; handlers, `optout.py`, `views.py` (`own_bindings`, `all_bindings`, masked tail 2), `purge_due`, 107 new tests (parity-run on both databases).

## Pins and PERMISSION DELTA (`just pins-update`, this piece)
commands +6 (`StartBinding`, `ConfirmBinding`, `OptOut`, `OptIn`, `EndBinding`, `SetNoticesOnly`; module channel, word `channel.bind` = user, `excluded:reserved`); exclusions +6; access words +0 (S2a's five); events +0; modules +0. Against `origin/main` the tool also lists the older RT-1 and MOD rows. Moved: agent-command count (+6, two tests), exclusions, snapshot, openapi, `test_module_hooks_api`, `test_module_role_seams`. Hidden-SQL headroom 347 bytes, unchanged.

## Mutation
sentinel killed (`codes_match` true for anything); 5/5 killed: attempts not counted; hourly cap by binding only; agent and sim accepted at bind; address hash without label separation; transition guards off. F10, both run and killed: opt-out not persisted (`test_an_opt_out_writes_one_event...`); the address in `Binding.Created` (`test_no_event_holds_the_address...`). No test added for mutation.

## Review fixes (F1-F11)
- F1 `StartBinding` and `ConfirmBinding` refuse any `idempotency_key` with one fixed text (`NO_KEY`); +t.
- F2 `docs/runbooks/channel-hash-key.md` (+ README line): back the `int_secret` channel keys up with the ledger; a restore without them means every binding re-proves and opt-out matching is lost until it does. First-use key issue is race-safe with no new row: it runs in a write unit and both adapters serialise writers (SQLite lock, Postgres advisory lock); +t one key row. `_server_key` now refuses (`InvalidStateError`, fixed text, nothing issued) to make key N when a binding already carries `hash_key_id` N and the secret row is gone; a clean ledger still issues; +t both ways. Runbook Verify says so. Owner question stays for G2b.
- F3 `ConfirmBinding` writes no `OptedIn` over a prior `opted_out`; `Activated` or `NoticesOnly` alone; +t (two).
- F4 no lock row needed: the same writer serialisation covers one address; +t sequential path and a two-thread confirm (one `active`, one `notices_only`; a smoke test, not proof: the proof is the ledger's writer lock). Owner question for G2b: add a unique index on active `address_hash`?
- F5 the cap query filters `LIKE` template before `LIMIT 200` (exact test kept in Python); +t with 230 unrelated sends (red before).
- F6 note for S4 and the rotation spec: `hash_key_id` is on each binding and `Hasher` takes a key id, but nothing re-hashes yet; a rotation must re-prove or re-hash every row, and S4's inbound match must try each live key id.
- F7 accepted as reviewed; no change.
- F8 deleted the tautology; `ConfirmBinding` failures now return one result shape (`stream_id ""`, no key, version 0); +t. S4 owns the unknown-number check on the inbound path.
- F9 `apply_opt_out` on an ended binding returns `changed=False`, writes nothing; the `OptOut` command still refuses a named ended binding; +t.
- Re-check: the REST door returns a handler's result unchanged and `idempotency.record` is a no-op without a key (none is allowed here); no audit hook reads the result; an eventless confirm result (`stream_id ""`, version 0) is a valid `CommandResult`; no gap, +t.
- F10 above. F11 note: `purge_due` is S3's to schedule; this piece only provides it.

## Gates (final tree)
`just check` green; `just gate` (core tests, channel, `tests/query`, `tests/services`) PASS 4,645; `just gate-pg` (channel, `test_hidden_sql_size`) PASS 326; `just pins` PASS, 19 entries, PERMISSION DELTA unchanged by the fixes. Confidentiality not run (no `confidentiality.py`, `SUBJECT_LINKS`, hidden SQL or `POLICY_EVENT_TYPES` change; the compiler clause is separate from the hidden-record statement). No baseline, no `compat-update`.

## Open questions
4 G2b: `Binding.Created` (account, keyed `address_hash`) is served by `record_history`, `/events`, SSE and webhooks to any company reader; README D4 and D15 overclaimed (D15 reworded): accept, or add a `ConfidentialSource`? 4 unique index on active `address_hash` (G2b). 4 key custody and owner kind (G2b). 4 the web-feed notice of a binding change is S3's; the old address is told.
DEFERRED: `channel_*` error codes in `tl_api/errors.py`. DEFERRED: a dedicated secret owner kind for the key (schema).

## Candidate learnings
A refusal that must persist a counter cannot raise: the unit of work rolls back. Count a window from `effective_at` when the clock is injected.
DEFERRED: `get_record`, `get_record_by_id` and `link_trace` still return a BND row (UI only; the list, search and feed are fixed).
