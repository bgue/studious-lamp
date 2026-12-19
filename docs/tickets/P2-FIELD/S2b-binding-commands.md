# P2-FIELD-S2b: binding commands: proof, consent, opt-out; self-service only

Status: ready to stack (r1b; r3 2026-12-19 folds the S2a review notes F3, F5, F9; stacks on S2a; the orchestrator dispatches it after S2a merges)
kind: piece
tier: builder
review: full
Labels: core (access path), security
Depends on: S1, S2a. Runs beside T5, T8, T9 (disjoint files).
Branch: `p2/field-s2b-binding-commands`
Worktree: `/home/user/wt/field-s2b`
Approver: owner (APPROVALS id `P2-FIELD-S2B`, gate G2b): permission model (who may bind), address hashing, proof caps.

## Goal
A signed-in person binds their own address: `StartBinding` sends a one-time code through the adapter, `ConfirmBinding` takes it back and activates; `OptOut`, `OptIn` (`START`) and `EndBinding` change consent; a crew phone is bound `notices_only` by its own account holder. The web page (T7) and CLI call these commands; nothing else binds. Opt-out is a core function used later by S4.

## Brief references (pasted, abridged; ADR-0036 d1 to d7, d11, d14, d15; README D12)
- Proof: 6 digits, 10 minutes, 3 attempts, one live code per account, 3 sends per hour per address and a per-account cap; compared in constant time; only then `active`. The address is stored in `ch_address`, events carry the keyed hash. One address binds to at most one account for writes; a further account may bind only as `notices_only`. A rebind needs fresh proof and starts `channel.rebind_cooloff_hours`; a binding idle for `channel.binding_idle_days` drops to `notices_only`; every change is told to the old address (if opted in) and the web feed.
- **D12 (orchestrator default, owner review pending):** the actor binds only their own account; an admin may NOT bind for another person and may end a binding; an account of kind `agent` or `sim` is refused at bind; countries other than `channel.countries` are refused for phones.
- Opt-out (ADR-0036 d4): `Binding.OptedOut`, one confirmation line, then nothing; only `START` or a signed-in re-opt-in reverses. Hidden equals missing: an unknown number gets one fixed reply and no lookup.

## Built facts (tree `5bfa60ed5`; ls before use)
- Command rows and handlers follow `packages/tl-modules/route/src/tl_mod_route/{commands.py,module.py,handlers/}` (a `RouteCommand` row: model, handler, fine word, meta `delegation`). `tests/tools/proposable_exclusions.toml` lists commands that are never proposed; every new command needs a row (README F7). Agent-command count: `packages/tl-api/tests/test_api_proposals.py::test_an_agent_token_cannot_run_any_record_changing_command` (a literal sum, one term per module).
- Secrets: a server key in the secret store (`tl_core/integration/secrets.py` pattern; ADR-0036 d3); passwords and tokens never in an event or error text (AGENTS.md). Adapter send: `tl_core.channels.ChannelAdapter.send` (S1); the fakes load with the dev flag.
- Account kinds `person`, `agent`, `sim` (`tl_core/auth/accounts.py`).

## Design fixed by the supervisor
Commands (words from S2a): `StartBinding(address_kind, address, adapter_instance)` (`channel.bind`), `ConfirmBinding(code)` (`channel.bind`), `OptOut(reason)`, `OptIn`, `EndBinding(binding_id)` (the binding's own account ends it under `channel.bind`, so a worker ends their own binding on the web; ending another person's needs `channel.end`, the controller word), `SetNoticesOnly` (own, for a crew phone). Handlers use an injected adapter lookup and an injected clock and RNG for the code. Views: `own_bindings(conn, account)` and `all_bindings(conn)` (admin) behind `channel.view`; the address is never returned, only its kind and a masked tail. A pure `OptOutResult` function `apply_opt_out(conn, binding_id, reason)` (no command wrapper) is what S4 calls. Refusals are fixed texts; none names a number.
**S2a review notes (r3, binding; S2a merged them as events and tables, this piece enforces them):**
- F5 proof sends: at most `3` sends per hour per **`address_hash`** (the keyed hash, so a second account or a second binding cannot get round it), as well as per binding id and per account (`ch_proof.sends_hour`); the hash of an address is computed once per call and never logged.
- F5 uniqueness and order: at most one **active** binding per `address_hash` (a second activation of the same hash refuses, or the later account may only be `notices_only`, as above); the commands guard the transitions: no `Binding.Activated` after `Binding.Ended`, no `OptedIn` or `OptedOut` on an ended binding, no second `Created` for a live binding; a refused transition writes no event and gives the fixed refusal text.
- F9 words: `EndBinding` on the actor's own binding needs `channel.bind` (the owner of the binding); on another account's it needs `channel.end` (controller). A test: a worker without `channel.end` ends their own binding and is refused on a colleague's; an admin ends either.
- `hash_key_id` (optional, absent means 1) rides on every event that carries `address_hash`; handlers write the id of the key they hashed with; a test that an event with no `hash_key_id` reads as key 1.
- F3 read surfaces: `channel.Binding` is a record only for the stream; the generic surfaces never show one. This piece adds none (its views are the module's own, behind `channel.view`); a test that `own_bindings` and `all_bindings` are the only readers, and that a `channel.Binding` created by `StartBinding` appears in no generic record list, search result or feed card (exclude by type there if one does; the stream gets `Record.Created`). The walk row `::report` is written, not run.
Decision envelope: D? masked tail length, default 2; D? whether a second `StartBinding` while one is live replaces it, default refuse.

## Context (at most 10)
S2a report and `names.py`; route `commands.py`, `module.py`, `handlers/create.py`; `schema/modules/channel/*.yaml`; `tl_core/auth/accounts.py`; `tl_core/integration/secrets.py`; `tests/tools/proposable_exclusions.toml` (head); `docs/adr/0036` d1 to d7 (pasted).

## Allowed paths
`packages/tl-modules/channel/src/tl_mod_channel/{commands,module,views,optout}.py`, `handlers/`; its tests; `tests/tools/proposable_exclusions.toml` (rows); the agent-command count test (one term); `docs/reports/P2-FIELD/S2b.md`. Not allowed: `schema/**`, `tl_core/**`, routes, web, CLI (T7, T11), any word not declared in S2a.

## Pins
`just pins` (command added); `packages/tl-api/tests/test_commands.py -k "StartBinding or ConfirmBinding or OptOut or OptIn or EndBinding or SetNoticesOnly"`; `tests/services/test_module_hooks.py`; `proposable_exclusions` test; `tests/tools/test_no_sqlite_imports.py`.

## Tests to add
Proof: right code activates; 3 wrong codes void; expiry; resend cap; one live code; the code is compared constant-time (a timing-safe compare is called). Refusals: `agent:` and `sim` accounts, an admin binding for another, a non-CA/US phone, a second account on a bound address (only `notices_only`), a rebind without proof. Events hold the hash, never the address (scan); `ch_address` holds it; purge removes it. Opt-out writes the event once, `START` reverses, an opted-out binding stays opted out across restart; `apply_opt_out` idempotent. Hidden equals missing: an unknown number's reply equals a bad-code reply in text and length. Walk row `::report` written (not run). r3 additions: the proof-send cap holds across two accounts and two bindings of one address (by `address_hash`); a second active binding of one hash refuses; no Activated after Ended; a worker ends their own binding with `channel.bind` only and is refused on another's without `channel.end`; `hash_key_id` absent reads as 1; no generic record list, search or feed card shows a `channel.Binding` (F3).

## Mutation cap
Sentinel (the code compare returns true for any 6 digits) plus at most 5: attempts not counted; an admin may bind for another; the hourly send cap keyed by binding id only; opt-out not persisted; the address in the event.

## Gate
`just check`, then once `just gate packages/tl-modules/channel/tests tests/services/test_module_hooks.py tests/tools/test_no_sqlite_imports.py` and `just gate-pg packages/tl-modules/channel/tests`; `just pins`.

## Report / Escalation
As S2a. Blocked if: a generic list, search or feed card shows a `channel.Binding` and the exclusion lies outside Allowed paths (name the surface); a second source of who may bind appears; the proof needs a SMS-specific field; an access path beyond the six commands; two failed gates.

## Blocked
(builder writes here)

## Decision
D12 (plan, orchestrator default, owner review pending).
