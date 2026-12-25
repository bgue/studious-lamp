# P2-REGISTER S4a: travelers on register items (status: review fixes F1 to F3 in; `CreateTravelers` is S4c, D40)

## Deviations first
1. `CreateTravelers` is not here. The stop was on the word: a techreg command with `word: route.traveler.create` is
   checked as `(techreg, user)`, so a person with route `viewer` was accepted. D40 splits it off as S4c. So no
   `tl-mod-route` dependency, `uv.lock` unchanged, no `KitCase`, no exclusion row, no snapshot change.
2. Pack 1.1.0: the visual hold's party is `contractor`. Design 3.5 says `contractor-qc`, which the route format
   refuses (`client`, `contractor`, `engineer`, `owner`, `supplier`).
3. A project on 1.0.0 adopts 1.1.0 only with the impact digest (a constraining change: a route and required values).

## Built
- `traveler_subject.py`: `ITEM_SUBJECT`, declared in `spec()`. `values` refuses a non-Active item, a gone pack, a
  type in force that names no route, a missing or blank required value. `iwps`: item, scope item, IWP.
- `ItemTypeDef.required_values`, lint T009, `ItemTypeRule.required_values` and `.route`.
- `co.acme.techreg.piping@1.1.0.yaml`: 1.0.0 (not edited) plus route `cs-butt-weld` and four required values.
- F1: `CreateTraveler` on a subject a module declares takes only the `route_package` version in force for the
  project (`require_in_force`, on the provider's `effective(scope).packages`). The built-in scope item is as before,
  and `route_of` is not touched: a running traveler keeps its version.
- F2: a text of spaces is a missing value. F3: a 1.0.0 weld is refused by name after 1.1.0, then takes `pwht`.

## Open
- `route_package` and `route_id` need not be the item type's own: another package in force with a route for
  `techreg.Item`, or another route of the same pack, is accepted. `values(conn, id)` sees neither; closing it needs a
  new `TravelerSubject` field.

## Limits
`nde` stays out until sampling exists: its weight leaves the denominator, so a weld can show 100 % with no
radiography; travelers made now keep that until RT-2a.

## Owner-class
`required_values` adds to the package format (schema-package gate, additive). No baseline, pin or snapshot moved.
`just check` notes the event baseline as stale but additive; `just compat-update` was not run.

## Gates (after merging `p2/register`, `just gen` drift 0; on the F1 to F3 code commit)
- `just check`: rc 0.
- `just gate` techreg, route, `test_rt1_walk.py`, `test_traveler_class.py`: `727 passed`, `gate: PASS`.
- `just gate-pg test_travelers.py`, route tests: `479 passed`, `gate: PASS`.
- `just pins`: `248 passed`, exit 0; hidden-sql headroom 1217 (warning below 2500; 1403 before the merge; this piece adds no
  hidden source).
- `just gate tests/kit`: `318 passed`, `gate: PASS`.
- Before the merge, tl-schema was in the SQLite gate (1801 passed); its code has not changed since.

## Mutants (5/5 killed with sentinel on the first round; then the two review guards)
Sentinel: entry not declared (13 failed). Active refusal (2), required-value check (4), `samples.` in `reserved` (2),
retracted item link (1), T009 (7). Review round: (a) no-route refusal removed (2), (b) in-force check removed (3).
