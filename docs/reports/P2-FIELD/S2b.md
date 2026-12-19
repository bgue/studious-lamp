# P2-FIELD-S2b: binding commands: proof, consent, opt-out, self-service only

Branch `p2/field-s2b-binding-commands` (from `p2/field` at `0d88a7115`). Status: **blocked** (F3 below), code complete and verified.

## Deviations (first)
1. **Blocked, F3.** A binding made by `StartBinding` shows in two generic surfaces, and the exclusion is in `tl_core` (not allowed): (a) `tl_core.services.queries.list_records(scope="company")` (the generic record list) returns `BND-0001`, title "Channel binding"; (b) `tl_core.services.feed_queries.list_feed(scope="company")` returns the card "<actor> created a record" about it (the `Record.Created` envelope; labels name `BND-0001`). Probed, not guessed. Search not probed (same table). Proposed fix, owner call (core): list and search leave out type `channel.Binding`; the feed projector treats `Record.Created` of stream type `channel.Binding` as plumbing, as `FORMS_SUBMISSION_STREAM` does in `feed/cards.py`. The F3 test is not in the tree (it would fail and may not be skipped); its text for the fix piece: create a binding, then assert `list_records`, `list_feed` and the search compiler return no `channel.Binding` row or card.
2. **Size.** Hand-written diff about 2,900 lines (src 1,431, tests 1,471; `openapi.json` and `just gen`-style output not counted), over the 2,000 stop line. I noticed late and finished verification so the decision is on a verified tree. Split if wanted: S2b-1 start, confirm, proof, hashing, phones, purge, texts, `common.py`, two commands, tests `proof`, `who_may_bind`, `privacy` (about 1,900); S2b-2 `consent.py`, `optout.py`, `views.py`, four commands, tests `consent_and_end`, `views`, walk row (about 1,000).
3. **Files outside Allowed paths, all named by Pins or forced by a gate:** `docs/reference/openapi.json` (regenerated; `just check` demands it), `dev/permissions.snapshot.json` (`just pins-update`), `tests/services/test_module_role_seams.py` and `packages/tl-api/tests/test_module_hooks_api.py` (pin tests, six rows), `packages/tl-api/tests/test_commands.py` (count term; the second count term is in `test_api_proposals.py`), `tests/confidentiality/test_field_walk.py` (walk row `::report`: collected, NOT run). `pins-update` also rewrote `packages/tl-schema/compat/event-schemas.json`; reverted. No baseline, no `compat-update`.
4. S2a's `test_module_spec.py` changed from "no command" to "six commands".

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
sentinel killed (`codes_match` true for anything); 5/5 killed: attempts not counted; hourly cap by binding only; agent and sim accepted at bind; address hash without label separation; transition guards off. No test added. Not mutated: opt-out persistence, address in an event (tests exist).

## Gates
`just check` green (last run after all edits); `just gate` (channel tests, `test_module_hooks`, `test_no_sqlite_imports`) PASS 217; `just gate-pg` channel tests PASS 300 (first run failed on a Postgres GROUP BY in my own test; fixed); `just pins` PASS, 19 entries, 243 passed (first run: 4 pin tests, fixed above). Confidentiality not run: the diff touches no `confidentiality.py`, `SUBJECT_LINKS`, hidden SQL or `POLICY_EVENT_TYPES`.

## Open questions
4 F3 exclusion in core (above). 4 `channel_*` error codes in `tl_api/errors.py`? 4 a dedicated secret owner kind for the key (schema). 4 the web-feed notice of a binding change is not here (S3 owns the feed card); the old address is told. 4 split or accept the size.

## Candidate learnings
A refusal that must persist a counter cannot raise: the unit of work rolls back. Count a window from `effective_at` when the clock is injected.

## Blocked
F3 (deviation 1). Nothing else.
