# Report — P2-SITEFORMS-Tmyc (branch `p2/siteforms-tmyc`, commit `cb6c76b75`)
## Deviations
- Trailer is `Co-Authored-By: Claude Haiku 5.5` (harness attribution), not the Sonnet 5.5 line in the launch message.
- `just check` stops at the owner-held `tl_schema.compat --check`; the lines after it ran directly and exit 0.
- Web links are dead until S9 merges.
## Changed files
- `packages/tl-modules/forms/src/tl_mod_forms/my_forms.py`: `_source_rows`, `_message_by_code`, union order.
- `packages/tl-modules/forms/tests/test_my_forms_sources.py` (created, 11 tests, stub sources).
## Commands and output
```
$ just check                pyright 0; ends at tl_schema.compat --check (owner-held)
$ openapi --check/--compat, check_licences.py   exit=0 / exit=0 / licences ok
$ just gate <forms tests, stage_bindings, openapi_baseline>   431 passed in 182.55s  gate: PASS
$ just gate-pg test_my_forms_sources.py                       22 passed in 23.69s    gate: PASS
```
OpenAPI baseline test passed unedited: the schema did not move.
## Learnings (proposed)
- Permit rows carry `kind` `permit_stage`; `my_forms` maps every source row to `step`.
## Open questions
- Intake templates count for `links.message` (ticket said bound only). Confirm.
- A `FormSourceLoadError` fails the whole page. Confirm.
