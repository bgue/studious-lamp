# P2-UX1-U7b report

Deviation: one commit for all builders, not one per builder: the sweep and `lint_known.txt` must change together to stay green. Two stale U7a tests updated (`test_work_order_text` dates/hours, `test_path_screen` sparse package page): both asserted the pre-collapse rows.
Result: `lint_known.txt` is header-only (33 rows deleted); the sweep has no allowance. Record walk (hidden == missing) green.
Shared: `layout.stated` (a state line with no letters becomes `messages.NO_STATE`, "No state recorded"); identity lines wrap `layout.shown`; `layout.collapsed` applied to the self-formatted sections.
Per builder: constraint_page (every blank fact `—`, bare `-` owner/need-by `—`, Facts collapsed, identity, state); clock_page, lot_page, mto_page, tag_page, wo_page, schema package_page, evidence node_page, package_page, path_page (identity/state word); lot Traceability, mto Source, cwa Location, scaffold Status/Where/Use, schema People/Status collapsed.
Repeats: rfi Cost/Schedule impact blank is `—` not `Raiser: —` (`details/technical._impact`); tag `Class code` row dropped when the Class row shows that text; item `Delivery` repeat was a fixture word coincidence: the fake delivery word is now distinct from the id (fixtures/lint.py), no product guard.
Colour-only: evidence node and package states now carry a word (`No state recorded` when blank).
Tests: `tests/test_blank_pages.py` (3). Run (basetemp own, flock): blank_pages, layout_lint, record_walk, collapse and the touched text/screen files: all pass. Not run: full suite, snapshot/screens gate (CI shards); snapshot churn expected on blank-data pages of the builders above.
Mutation: sentinel (`stated` returns text) killed; 4 more killed (impact guard, class-code guard, delivery guard, scaffold Where collapse).
Note: `ruff` and `mypy` not run by me beyond ruff check/format (mypy absent in venv); orchestrator runs `just check`.
