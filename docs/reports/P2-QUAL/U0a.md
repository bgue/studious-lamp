# P2-QUAL U0a report: traveler subjects declared by modules; `applies_to.subtype`

Deviations first: none from the spec. Code commits 63bc3f6cc, then 572f1a734 (review findings F1-F3).

## Built
- `tl_core/modules.py`: `TravelerSubject`, `ModuleSpec.traveler_subjects`, `resolve_traveler_subjects()`.
- `tl_mod_route/subjects.py`: built-in `awp.ScopeItem` entry and `subjects()`; `handlers/create.py` uses it.
  The route keeps the `is_hidden` filter over the IWP candidates.
- `tl_schema/packages.py`: `RouteAppliesTo.subtype`; `commodity` and `subtype` together are refused.
- `tl_core/routes/model.py`: `route_hash` leaves out a null `subtype`. `MSG_SUBTYPE` added.

## Checked first
`techreg.Item` has no row in `SUBJECT_LINKS` or `ALSO_SUBJECT_LINKS` (it is in `SCANNED_STREAM_TYPES` only,
which is another rule). The spec's test names and paths exist.

## Moved tests
`tests/kit/test_s3_spec.py::test_the_spec_is_the_modules_field_by_field`: recorded value in
`tests/kit/data/scaffold_script.json` gains `"traveler_subjects":[]`, nothing else.
New tests: `tl-core/tests/test_traveler_subjects.py`, `route/tests/test_traveler_subjects.py`, additions to
`tl-core/tests/test_routes.py` and `tl-schema/tests/test_route_format.py`.
Pins unchanged: the shipped route hash test, `co.acme.routes@1.0.0.yaml`, traveler fixtures.

## Review findings (572f1a734)
- F1: an input may not name anything in the subject's values, `subtype_field` or `quantity_field`, besides
  `reserved`. Scope-item behaviour and texts unchanged; no shipped route or test sends such an input.
- F2: the route keeps only `awp.IWP` candidates, then filters by visibility. The hidden-candidate tests now use
  hidden IWPs (a class table on the test's `awp` spec), so the visibility filter is still proven.
- F3: `ALSO_SUBJECT_LINKS` types are refused too.
- Added tests: other project, traveler and gate inspection hidden with a restricted subject, owned input names.

## Gates
`just check`: green (no baseline moved). `hidden_sql_headroom`: 1403 bytes (cap 20000), unchanged.
SQLite (`just gate`):
- route, assign, tl-schema, schemareg, RT-1 walk: 1612 passed
- tl-core: 4756 passed, 10 skipped, 1 failed (known red)
- tests/kit: 318 passed
Postgres (`just gate-pg`, one task per part):
- route, assign, RT-1 walk: 621 passed
- tl-schema, schemareg: 1430 passed
- tl-core: 6225 passed, 14 skipped, 1 failed (known red)
- tests/kit: 470 passed
- `just pins`: 248 passed
After F1-F3 (on 572f1a734): `just check` rc 0, headroom 1403; `just pins` 248 passed; SQLite route plus the two
tl-core test files 254 passed; Postgres route 410 passed. The tl-core, schema, schemareg, assign and kit figures
above are from 63bc3f6cc and were not rerun (no `ModuleSpec` field changed).
Known red on the base: `test_hidden_sql_alias_clash.py::test_the_alias_saving_keeps_headroom[user:treyes]`.

## Mutants (sentinel and 5; 5/5 killed, rerun on the final code)
| Mutant | Result |
|---|---|
| sentinel: `subjects()` drops the scope item | killed (32 failed) |
| `route_hash` keeps the null subtype | killed (2) |
| subtype check removed | killed (3) |
| `SUBJECT_LINKS` refusal removed | killed (2) |
| hidden IWP filter removed | killed (2) |
| IWP type filter removed (added for F2) | killed (1) |

## Notes for the next consumer (register S3/S4)
- Declare `ModuleSpec.traveler_subjects=("tl_mod_techreg.<x>:<NAME>",)`; the ref must be in the module's own package.
- A route with a `when` reads the flat names `values` returns; list in `reserved` every name an input must not set.
- With no readable IWP candidate, `PlanInspection` records the traveler as `for_iwp_id` (as for a scope item
  that is in no package).
- A broken or refused entry raises `ModuleHookError` on every `CreateTraveler`, scope items included (fail closed).

## Open
Owner approval before merge: route package format (`subtype`) and module interface (spec header).
