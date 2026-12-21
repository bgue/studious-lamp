# Report — P2-SITEFORMS-T0d

Branch: `p2/siteforms-t0d`
Deviations: clause 2 of `p2_forms_demo.py` also changed (numbers compared per form-code series); the ticket named only clause 1.

## Changed files
- `dev/demos/p2_forms_demo.py` — `FORM_CODE = "site-induction"` in `fixture_body()`; clause 2 per-series numbers; docstring text.
- `tests/tools/test_demo_p2_forms_driver.py` — new, 2 tests.

## Commands and output
```
$ just check (final tree): ruff, format, pyright 0 errors; only red: Permit.Requested v1 non-additive (owner-held)
$ just gate ... : part 1: exit 0, 378 passed; gate: PASS
$ TL_DEMO_BACKENDS=sqlite just demo P2-FORMS
  run 1: FAIL P200-FRM-0002 has the latest number (clause 2)
  run 2: [sqlite] clauses 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11 passed / P2-FORMS demo OK on: sqlite
$ CLAUSES="5" TL_DEMO_BACKENDS=sqlite just demo P2-SITEFORMS
  PASS clause 5: permit stage forms through the API ... hidden equals absent
  P2-SITEFORMS demo: all clauses passed on sqlite (5; 164 s)
```
Cause of run 1: keys are one series per form code (`P200-TBT-`, `-PUC-`, `-JHA-`, `-FRM-`); the driver pooled them.
Item 3 held at runtime: restricted permit and absent id both `404, 404` with the same bytes; `signons` lists `user:pnair`.

## Tests added
- `test_demo_p2_forms_driver.py::test_the_fixture_form_code_is_not_a_seeded_code` — PASS
- `test_demo_p2_forms_driver.py::test_the_script_names_the_privileged_key_mode_once` — PASS

## Learnings (proposed)
Form-key numbers are per form code: "latest number" only means something within one prefix.

## Open questions / Blocked
- Trailer: brief asked for Sonnet 5.5; harness attribution is Haiku 5.5. I used the harness trailer. Supervisor to confirm.
- Owner-held `tl_schema.compat --check` red is untouched.
