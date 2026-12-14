# Report — P2-MOD3-T7a

Branch: `p2/mod3-t7a-demo-seeds-script`   Commit(s): see the final commit on the branch

## Deviations
- Report path: written to `docs/reports/P2-MOD3/T7a.md` (the ticket's Allowed path), not `M3T7A.md` as the launch text said.
- Commit subject uses the launch text's `P2-MOD3-M3T7A:` prefix; trailer names Claude Haiku 5.5 (my own model), not the Sonnet line in the launch text.
- The ticket says the linked scope needs the awp section. It does not: IWPs are created by the `constraints` section (`CreateIwp` in `constraints.py`, which needs released CWPs from awp). `SCOPE_LINKED` therefore needs `constraints`, which is already in the script's section list.
- Test run: the ticket's "existing module-scoped run" had no awp, so `WITH` now is `core,engineering,documents,awp,constraints,models`. A fourth run `minimal` (`core,engineering,documents,models`) carries the no-awp pin. The `without` run is unchanged.
- `AddScope` requires `storage` (`_Located`, no default); the script and seed pass `storage="stored"` and `document_id=<public document>`. The ticket's interface listing omitted both.
- Triage grant: `--module '*' --role user` (accounts-and-access runbook, step 17 form). No module-specific grant for quality or requisitions exists in P2-MOD2.sh, P2-VP1.sh or the runbook, so the `'*'` form is used.

## Changed files
- `dev/seed/demo_project/models.py` — two scopes on the public model (`SCOPE_LINKED` linked to the first `awp.IWP` by key when present, `SCOPE_PLAIN` unlinked), constants, docstring.
- `tests/tools/test_demo_project_models.py` — `WITH` includes awp and constraints, `minimal` run, three scope tests, constants pinned.
- `dev/demos/P2-MOD3.sh` — new, mode 755; header, helpers, `run_backend`, people, one server with `TL_WEB=on TL_LOCATOR=xref`, nine clause calls to the driver modes.
- `tests/tools/test_demo_p2_mod3_script.py` — new; four text pins on the script.
- `docs/reports/P2-MOD3/T7a.md` — this report.

## Generator sections (script)
`core, engineering, documents, awp, schedule, constraints, release, materials, quality, requisitions, models` (the ticket's list, unchanged). Each is there because a later one reads it: awp (CWPs), schedule and constraints (IWPs), release (Ready IWPs), materials and quality and requisitions (the record types the drivers act on), models (the public model and the punch items). `correspondence`, `permits`, `scaffold`, `weekly`, `progress`, `forms` are not in the list. Not run here (acceptance forbids the full generator); elapsed seconds of the `models` section: not measured.

## Grant lines (script)
```
as mokafor tl admin roles grant ipetrov  --project P200 --module models --role user --reason demo
as mokafor tl admin roles grant lhartmann --project P200 --module models --role user --reason demo
as mokafor tl admin roles grant triage   --project P200 --module '*'    --role user --reason "the demo agent may file proposals"
```

## Commands and output
```
$ just check
uv run python dev/tools/check_licences.py
licences ok                                  (exit 0)
$ bash -n dev/demos/P2-MOD3.sh
syntax ok
$ just gate tests/tools/test_demo_project_models.py tests/tools/test_demo_project.py tests/tools/test_demo_p2_mod3_script.py
part 1: exit 0, 20 passed in 306.33s (0:05:06)
gate: PASS
```
The first `just check` failed on two E501 lines in the new script test (docstring); fixed, then rerun to exit 0.

## Tests added
- `tests/tools/test_demo_project_models.py::test_two_scopes_on_the_public_model_and_the_linked_one_names_the_first_iwp` — two scopes on the public model; linked one's `link_id` is the first `awp.IWP` by key.
- `tests/tools/test_demo_project_models.py::test_the_hidden_model_has_no_scope`
- `tests/tools/test_demo_project_models.py::test_without_awp_only_the_plain_scope_exists_and_it_has_no_link`
- `tests/tools/test_demo_project_models.py::test_the_constants_are_pinned_by_value` (extended with the two scope titles)
- `tests/tools/test_demo_p2_mod3_script.py` — executable; `set -euo pipefail` first after the header; nine driver calls named; `CLAUSES` default all nine.

## Learnings (proposed)
- Launch and ticket texts can cite the wrong section for an IWP link; check which section creates the record type (here `constraints`) before writing `needs`/ordering.
- `AddScope` is `_Located`, so `storage` is mandatory even on a scope of a stored model.
- `just check` reports docstring length (E501) in new test files; keep module docstrings under 100 columns.

## Open questions / Blocked
- Clause 2 (RFI) and the triage grant on requisitions and quality rely on the `'*'` grant and the default `user` role; T7b1 must confirm that these are enough, or the grant lines need a module-specific form.
- The `models` section elapsed seconds and the full generator run are not measured here; the demo has not been run (`just demo P2-MOD3` is for the driver tickets).
- Report path: confirm whether `docs/reports/P2-MOD3/M3T7A.md` is also wanted.
