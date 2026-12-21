# P2-SITEFORMS-S8: my forms leg (b): the route module reports the step-evidence forms due from a person

Status: ready, dispatch now when a heavy slot frees (r5 2026-12-21; Tmyc merged `d880c0491`, S9 merged `c6cce8f09` so the row's `subject` link opens; Q6 default A applied by the orchestrator; G3b owner review). The Tmyc review notes in DEFERRED (`links.message` true for an intake template, the cap, a failing source) touch `tl_mod_forms`, which this piece may not: they are not S8's. `my_forms` already skips a source whose `my_rows` raises (its type is logged); a raise from this source skips only its rows
kind: piece
tier: builder
review: full (a read over assignments and travelers under the viewer's class filter)
Labels: forms seam, confidentiality-adjacent read (Sec-9), entry point
Depends on: `p2/siteforms` head with Tmyc and S9 merged (the union in `my_forms`; the page that takes `?subject=`)
Branch: `p2/siteforms-s8`
Worktree: `/home/user/wt/sf-s8`
Approver: the repository owner, by the `95` line before MERGE (G3b, APPROVALS id P2-SITEFORMS-U3B): a new form source (`throughline.form_sources` entry), the rule of which rows a person is shown, and that forms gains no dependency edit.

## Goal
A person with an Accepted assignment that carries a step whose route step needs evidence (`StepDef.evidence = {form, version, min_photos}`) sees that step's form in `GET /forms/my` as a row of kind `step`, until they have submitted that form for that traveler or the step is recorded. After this piece `my_forms` leg (b) works with no change to the forms package: the route package registers a form source for `route.Traveler` whose only live method is the optional `my_rows` (D16, STATE Q6 option A). Nothing in `tl_mod_forms` or in its `pyproject.toml` changes; route already reads assign and forms tables by raw SQL (`names.py`: `ASSIGNMENT_TABLE`, `ASSIGNMENT_LINE_TABLE`, `SUBMISSION_TABLE`, `TEMPLATE_TABLE`).

## Brief references (design 4.1, 4.3, 7; ADR-0080 d2; pasted abridged)
1. Step evidence is a general form matched by `form_code` and the pinned `version`; a person fills it with the traveler as the subject, then records the step with `evidence.submission_id` (`handlers/step.py` `_checked_evidence`, `_check_ids`). A submission to a traveler is two hops from the item (the depth check allows two).
2. `my_forms` leg (b): "the viewer's open assignments' step evidence forms (the existing assign and route views under the viewer; two hops)". Filtered before any limit and count; a hidden traveler is absent, not marked.
3. The source row contract (S3, `PermitFormSource.my_rows`): `my_rows(conn, viewer, now, scope) -> list[dict]` with `record_id`, `key`, `stage`, `form_code`, `kind`; Tmyc maps each to a `MyFormRow` of kind `step`, and uses the row's optional `web` (a string starting `/web/`) as the link.

## Built facts (tree `0ade05bcd`; read, do not re-derive)
- `tl_mod_route/names.py` lines 60 to 110: the tables and the states `ASSIGNMENT_OPEN_STATES = (Offered, Accepted, Done)`, `ASSIGNMENT_ACCEPTED_STATE`. `handlers/step.py` lines 80 to 140: `_ASSIGNED_SQL` (an accepted assignment line `kind = 'step'` for `(traveler, step_key)` and `assignee_id = actor`), `live_traveler`, `views_for`; `readiness.py`: `views_of`, `StepView`, `TravelerRow`. `route_source.py`: `route_of`, `specs_for`, `step_def` (a step's `evidence`).
- The protocol: `tl_core/forms/types.py` `FormSource` has `record_type`, `view_word` and `binding(conn, record_id, viewer, now)` (`None` for "no form": this source answers `None` always, so `GET /forms/for/<traveler key>` stays the one 404). Registry: `tl_core/forms/registry.py` raises when two sources share a record type: `route.Traveler` is free today. A permit source (`tl_mod_permits/form_source.py` `my_rows`, lines 388 to 450) is the model: view word first, viewer filter before the cap, rows sorted, cap constant.
- Entry points: `packages/tl-modules/route/pyproject.toml` has `throughline.modules` and `throughline.scan_cards`; add `[project.entry-points."throughline.form_sources"]` `route_traveler = "tl_mod_route.form_source:source"` (quality and permits do the same). A changed entry point needs `uv sync` before any test sees it: say so in the report.
- Web fill of a general form: `/web/forms/t/<template id>?project=<P>`; its `subject` query (the traveler key) is S9. Use `/web/forms/t/<id>?project=<P>&subject=<traveler key>` as the row's `web`; the id is the newest Published version of `form_code` equal to the step's pinned `version`.

## Design fixed by the supervisor (change only by *Blocked*)
- `tl_mod_route/form_source.py` (create): `class RouteFormSource` with `record_type = "route.Traveler"`, `view_word = "route.view"`, `binding` returning `None`, and `my_rows`; `def source() -> RouteFormSource`. No import of `tl_mod_forms`, `tl_mod_assign` or `tl_mod_permits`.
- `my_rows(conn, viewer, now, scope)`: empty for a viewer who is not a person (`user:` prefix), for a scope that is not a project, and when the viewer does not hold `route.view` on it (copy `permits`' word check, not its code). One statement (plain SQL, bound parameters, both dialects) selects the viewer's Accepted assignment step lines whose traveler is in the scope, OPEN or IN_PROGRESS, `voided = false`, and whose traveler passes `confidentiality.not_hidden("<traveler alias>.id", viewer)` before `ORDER BY traveler key, step_key LIMIT :cap` (cap constant `MY_ROWS_LIMIT = 100`). Then in Python: keep a line whose step def has `evidence` and whose step is not yet recorded (use `views_of` for the status, once per traveler) and for which the viewer has no submission of `evidence.form` at the pinned version whose subject is the traveler and whose state is not Voided or Discarded (one query per distinct form code, filtered by the viewer's own authorship). A route that cannot be loaded (retired package) skips that traveler.
- Row: `{"record_id": traveler id, "key": traveler key, "stage": step key, "form_code": evidence.form, "kind": "step", "web": "/web/forms/t/<id>?project=<P>&subject=<key>"}`; no title, no step text, no record text beyond the key the viewer can already read.
- No new access word, command, event, table or route. `AGENT_MAY_NOT` and the twin-walk do not move (no route added).

## Context (at most 10)
`packages/tl-modules/route/src/tl_mod_route/{names.py,route_source.py,readiness.py,scan_card.py}`; `.../handlers/step.py` (lines 60 to 200); `packages/tl-modules/route/pyproject.toml`; `packages/tl-modules/permits/src/tl_mod_permits/form_source.py` (lines 360 to 460); `packages/tl-core/src/tl_core/forms/{types.py (FormSource),registry.py}`; `packages/tl-modules/route/tests/conftest.py` (the world); `docs/reports/P2-SITEFORMS/{S3,S4}.md` (the `my_rows` and Blocked parts).

## Allowed paths
`packages/tl-modules/route/src/tl_mod_route/form_source.py` (create); `packages/tl-modules/route/pyproject.toml` (the one entry point); `packages/tl-modules/route/tests/test_form_source.py` (create); `packages/tl-modules/route/README.md` and `AGENTS.md` (one line each naming the source); `tests/confidentiality/test_forms_sources_walk.py` (only if its source list needs the new type: run it first, edit last); `dev/demos/p2_siteforms_c03_distribute.py` (a `leg_steps` only if the seed holds an Accepted assignment with an evidence step for a roster person; else none and say so); `docs/reports/P2-SITEFORMS/S8.md`. Not allowed: anything under `tl_mod_forms`, `tl_mod_assign`, `schema/**`, the access-word table.

## Tests to add (`test_form_source.py`, route world; two travelers, two assignees)
The assignee sees the step row with the pinned form, the key and the `web` path; another person sees none; an Offered (not Accepted) or Cancelled assignment shows none; a traveler the viewer cannot read (a restricted item) shows none and is not counted, with the same result as a traveler that does not exist; a step without `evidence` shows none; a recorded step shows none; after the viewer submits the form for that traveler the row goes, a submission by someone else does not remove it; two sources of one record type refused by the registry; the entry point is found by `load_form_sources()` (`record_type == "route.Traveler"`); `binding` is `None` for a real traveler key and `GET /forms/for/<traveler key>` is the same 404 as for a missing key (bytes equal); the cap applies after the viewer filter (101 readable lines and 5 hidden: 100 rows, the hidden never occupy a slot); an agent viewer gets `[]`.

## Mutation cap
Sentinel (the viewer filter removed: the hidden-traveler test fails) plus at most 4, in 3 lines: (1) the Accepted state check dropped; (2) the cap applied before the filter; (3) the submitted-by-viewer check reads any author; (4) `binding` returns a real binding.

## Gate
`just check`, then once: `just gate packages/tl-modules/route/tests packages/tl-modules/forms/tests/test_my_forms_sources.py packages/tl-modules/assign/tests tests/confidentiality/test_forms_sources_walk.py tests/services/test_modules_offline.py packages/tl-core/tests/test_hidden_sql_size.py` and `just gate-pg packages/tl-modules/route/tests/test_form_source.py`; then `just pins` once; name what moved (expected: nothing). Hidden-SQL headroom must not drop (this piece adds no statement to the hidden SQL; print the spare).

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-SITEFORMS/S8.md`; deviations first; the rule of which rows are shown, in one line each; three mutation lines; gate lines; whether a demo leg was possible. Commits `P2-SITEFORMS-S8: <summary>`, trailers as the harness requires; no model names in files. Do not merge; do not push.

## Escalation triggers
Stop and write *Blocked* if: the registry refuses the source in the forms tests or the walk (a rig that lists sources); a step's evidence form cannot be matched to a Published template id without a forms import; the viewer filter needs a hidden-SQL edit; the diff passes about 600 lines.

## Blocked
(builder writes here)

## Decision
(supervisor writes here)
