# Report — P2-RT1-T1b

Branch: `p2/rt1-t1b-web-record-step`   Commit(s): see `git log -2` (code, then this report)

## Deviations
(1) The ticket's premise that a `pour` with a quantity is refused for evidence does not hold for the default route package: `pour` with `quantity=12.5` records when no form is required. The evidence case uses `write_package(schema_dir, {"form": "pour-record", "version": 1, "min_photos": 0})` (the route tests' own helper) and a traveler made after it, so the refusal is `MSG_EVIDENCE` as the ticket intends. (2) Refusals answer with the table's status (409 for not ready, 422 for a bad quantity), not 200; the body is the status line `! <text>`. (3) The commit trailer names Claude Haiku 5.5, the model this session runs as; the ticket text said Sonnet 5.5.

## Changed files
- `packages/tl-web/src/tl_web/pages/steps.py` — the POST route (csrf.verify, guard("route.view"), WebReadClient, RecordStep built by name, run_command, HX-Refresh).
- `packages/tl-web/tests/test_web_record_step.py` — 13 cases: stamp, CSRF, refusals, 404s, quantity, evidence, assignment, walk (hidden equals missing), agent 401.
- `packages/tl-web/tests/walk.py` — one `NO_RECORD_TEXT` entry under the T1b line.
- `docs/reports/P2-RT1/T1b.md` — this report.

## Commands and output
```
$ just check
ruff check / ruff format --check: clean (134 files already formatted)
$ uv run pytest packages/tl-web/tests/test_web_record_step.py -q
13 passed in 37.49s
$ just gate packages/tl-web/tests/test_web_record_step.py packages/tl-web/tests/test_web_csrf.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_auth.py packages/tl-web/tests/test_declared_dependencies.py packages/tl-web/tests/test_web_confidentiality_walk.py
part 1: exit 0, 110 passed in 321.24s (0:05:21)
gate: PASS
```
`just check` ended with `licences ok` and exit 0 (its openapi `--compat` step included).

## Tests added
- `test_web_record_step.py::test_rob_records_formwork_and_the_ledger_names_rob` — 200, `Step recorded`, `HX-Refresh`; `recorded_by` is `user:rob` though the body carries `recorded_by`, `confirmed_by`, `actor` of dora.
- `::test_a_missing_a_wrong_and_a_foreign_token_are_refused_and_write_nothing` — 403 `csrf_refused` three ways, ledger unchanged.
- `::test_a_step_that_is_not_ready_is_refused_and_writes_nothing` — `! that step is not ready`.
- `::test_a_gate_step_is_refused_with_its_text`, `::test_an_unknown_step_or_project_is_the_404_page`.
- `::test_a_quantity_that_is_not_a_number_is_answered_without_the_value`, `::test_a_pour_with_a_quantity_is_refused_for_evidence_on_the_web`.
- `::test_an_offered_assignment_is_refused_until_it_is_accepted`, `::test_a_person_who_is_not_the_assignee_cannot_tick_someone_elses_assignment`.
- `::test_a_hidden_traveler_answers_like_a_missing_one_for_rob` (`assert_hidden_equals_missing`, no secret word or key), `::test_a_reader_of_the_restricted_line_records_on_it[dora|ada]`, `::test_an_agent_token_behind_the_cookie_is_the_existing_401`.

## Learnings (proposed)
- A `RecordStep` writes two events, not one (a fact and a transition), so ledger-length asserts are fragile; count `Step.Recorded` payloads instead.
- `just gate` with paths takes about 5.5 minutes; an outer `timeout 900` around it killed the run at 15 minutes. Run it without an outer timeout.
- The ticket's `pour` evidence premise assumes a route package with a form; the default package takes quantity without evidence.

## Open questions / Blocked
- `guard("route.view")` is used exactly as the ticket writes it, with no `changes_records=True`. The POST changes records, and the docstring of `guard` says such routes should set it. Not set here (the ticket gave the call literally); the reviewer should decide. The cookie path already answers an agent token with 401.
