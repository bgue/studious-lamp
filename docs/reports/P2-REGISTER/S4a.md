# P2-REGISTER S4a: travelers on register items (status: blocked on `CreateTravelers`; the rest is built)

## Deviations first
1. **`CreateTravelers` (spec 3) is not built.** `require_command_access` cannot ask for the route word (Blocked 1).
   So: no `tl-mod-route` dependency, `uv.lock` unchanged, no `KitCase`, no exclusion row, no agent-command count, no
   permissions snapshot change, no cap or act-of-100 measure. Must-holds 4 (the bulk act), 5 and 6 (cap, word) are
   open; "both doors" of 3 is one door.
2. Pack 1.1.0: the visual hold's party is `contractor`. Design 3.5 says `contractor-qc`, which the route format
   refuses (`client`, `contractor`, `engineer`, `owner`, `supplier`).
3. A project on 1.0.0 adopts 1.1.0 only with the impact digest (a constraining change: a route and required values).

## Built (06d2462ba)
- `traveler_subject.py`: `ITEM_SUBJECT`, declared in `spec()`. Refuses a non-Active item, a gone pack, a missing or
  empty required value. `iwps` follows item, scope item, IWP with retracted links out.
- `ItemTypeDef.required_values`, lint T009, `ItemTypeRule.required_values`.
- `co.acme.techreg.piping@1.1.0.yaml`: 1.0.0 (not edited) plus route `cs-butt-weld` and the four required values.
  Publish accepts `when: samples.rt`, so the `nde` step stays; no item gets it until sampling gives the value.
- Tests: `techreg/tests/test_travelers.py`, `tl-schema/tests/test_required_values.py`.

## Blocked (two questions for the builder of `CreateTravelers`)
1. **The word.** `command_index()` gives `(declaring module, table word)`, so a techreg command with
   `word: route.traveler.create` is checked as `(techreg, user)`. Run on SQLite with that word injected: a person with
   techreg `user` and route `viewer` is **accepted**; a route `superuser` with techreg `viewer` is refused.
   `handle_create_traveler` called directly checks no route word, so as specified a person without
   `route.traveler.create` would make travelers.
   - A (recommended): keep the declaration and have the handler also call `require_command_access` on the
     `CreateTraveler` it is about to run. The actor then needs both checks. No `tl_core` or route change.
   - B: `tl_core` lets a command name another module's word.
2. **The conformance rule** (read in `tl_testkit/kit/conformance.py` `commands_work`, not run). A command with a
   `target` must move the target's version; `CreateTravelers` appends nothing to `under`.
   - A (recommended): no `target`; `under` is a record input with `in: [Active]`. Same fields, refusals and hidden
     answers; the kit offers it as a form of the register, not an action on the item's page.
   - B: a new event on `under` (schema). C: an exemption in `tl_testkit` (outside the allowed paths).

## Owner-class and merge
- `required_values` adds to the package format (schema-package gate, additive). No baseline, pin or snapshot moved.
- Merge after S3: this branch lets `CreateTraveler` follow an item; S3 hides the chains a traveler opens.

## Gates (on 06d2462ba)
- `just check`: rc 0 (no allowed red needed).
- `just gate` techreg, tl-schema, route, `test_rt1_walk.py`: `part 1: exit 0, 1801 passed`, `gate: PASS`.
- `just gate-pg test_travelers.py`: `37 passed`, `gate: PASS`.
- `just pins`: `248 passed`, 19 entries, exit 0; hidden-sql headroom 1403 (warning below 2500; U0a recorded 1403).
- `just gate tests/kit`: `318 passed`, `gate: PASS`.

## Mutants (sentinel and 5 on the new tests; 5/5 killed, tests failed in brackets)
Sentinel: entry not declared (13). Active refusal removed (2). Required-value check removed (4). `samples.`
dropped from `reserved` (2). Retracted item link kept (1). T009 removed (7).
The spec's level-filter and cap mutants have no code yet.
