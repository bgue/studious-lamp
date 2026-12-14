# Report — P2-MOD3-M3T4A (ticket T4a, plan id M4a)

Branch: `p2/mod3-t4a-fragment-create`   Commit(s): see the commit on the branch (this report is in it)

## Deviations
- Report path: the harness named `docs/reports/P2-MOD3/M3T4A.md`; the ticket's Allowed paths name `docs/reports/P2-MOD3/T4a.md`. Same directory, written under the harness name.
- `prefill_for_fragment` is called with the scope string `project:<id>`, not the bare project id the ticket's signature reads as. `resolve_fragment` and `viewer_open` take the scope string, and `_link` compares against `record["scope"]`, so the bare id would never match a link.
- The route does not import `ENVELOPE` from `tl_tui` and does not import `Command` from `tl_core.services`: `test_web_imports.py` allows `tl_tui` only in `present.py` and `tl_core` only from its allowlist. The placeholder envelope is literal (`actor ""`, `source "tui"`, `scope "company"`), and `Command` is imported under `TYPE_CHECKING`, which that test exempts.

## Changed files
- `packages/tl-tui/src/tl_tui/create_ui.py` — `CreateUi.prefill` (kw-only, default `{}`); `{"for_record_id": "link_record_id"}` on the three requisition rows.
- `packages/tl-web/src/tl_web/actions.py` — `field_views(fields, options=None, values=None)` adds `"value"`.
- `packages/tl-web/src/tl_web/templates/action_form.html` — `value=` on text, number, date and textarea only when non-empty; `selected` on the matching record option; hidden fields from `hidden`.
- `packages/tl-web/src/tl_web/create.py` (+106 −7) — `_prefilled`, `_form` (fragment path), `_fragment_command`, `_run` (fragment path; the no-fragment path is unchanged).
- `packages/tl-web/tests/test_web_create_fragment.py` (new, 337 lines) — 14 tests.

Consequential pins moved: none. `test_web_create.py` (`CreateUi(**row.__dict__)`) and `test_create_ui.py` pass unchanged.

## Commands and output
```
$ just check
uv run pyright            -> 0 errors, 0 warnings, 0 informations
generated files are up to date (1133 files)
event schemas are additive over the baseline
licences ok                 (exit 0)
$ just gate <the 8 files of the ticket>
part 1: exit 0, 177 passed in 159.29s (0:02:39)
gate: PASS
gate summary saved to .gate/summary.txt (gitignored)
$ pytest test_web_imports.py test_web_create_fragment.py -q
22 passed in 75.42s
$ pytest outside the gate: test_web_create_general, _material, _photos_walk, test_web_imports,
  tl-tui test_action_form, test_action_ui_pure, tests/confidentiality/test_forms_tui_walk.py
67 passed in 52.71s
```

## Tests added
- `test_web_create_fragment.py::test_form_with_fragment_prefills_the_readable_iwp` — hidden `fragment`, IWP selected.
- `::test_form_without_fragment_is_the_bare_form` — no hidden fields, no selection; a posted viewpoint is ignored.
- `::test_reader_of_the_model_not_of_the_iwp_sees_no_iwp` — no selection, no IWP key or title in the body.
- `::test_reader_of_neither_gets_the_page_of_a_missing_model` — status, content type and body equal to a missing model's page (per-render CSRF and key normalised).
- `::test_submit_writes_record_xref_and_viewpoint_in_one_unit[labor|material|general]` — record, `xref`, one `models.Viewpoint`.
- `::test_a_repeated_key_writes_once`.
- `::test_refusals_of_the_place_write_nothing_and_say_one_thing` — hidden, missing, garbage: same status and text, ledger unchanged.
- `::test_a_bad_viewpoint_or_snapshot_is_422_and_writes_nothing`.
- `::test_a_snapshot_without_s2_writes_nothing`.
- `::test_posted_actor_requester_psets_and_scope_are_ignored`.
- `::test_a_viewpoint_without_a_fragment_is_ignored`.
- `::test_the_agent_is_401_and_a_csrf_less_submit_is_403`.

## Learnings (proposed)
- A confidential source that has a table and no row for a record treats the record as hidden (fail closed). A test that makes models needs a class row for each one.
- The resolver's location label joins with `", "` (`Plant Hall, Level 2`), not the `" / "` that `prefill.py` documents.
- A material submit needs a real `materials.ProjectItem` id; the ticket does not say so.
- `cf.confidential_sources` is not exported, so a test that chains it needs a pyright suppression.

## Open questions / Blocked
- Escalation count: the diff is 5 code and test files plus this report, which matches the ticket's Allowed paths. Read as "more than 5", the trigger does not fire. Say if the count should include the report.
- None blocking.
