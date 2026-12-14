# Report — P2-MOD3-M3T4B (ticket T4b, plan id M4b-d)

Branch: `p2/mod3-t4b-punch-rfi-inspection`   Commit(s): see the commit on this branch (final sha in the return)

## Deviations
Status is BLOCKED on one test (see Open questions). Also: the harness named the report `docs/reports/P2-MOD3/M3T4B.md`; the ticket's Allowed paths name `docs/reports/P2-MOD3/T4b.md`. I followed the ticket (the write boundary) and wrote `T4b.md`.
Test-local only: the inspection tests grant `sue` the awp superuser role (`grant_module_role`) so the awp seed can run; `create.py` and all other files are untouched.

## Changed files
- `packages/tl-tui/src/tl_tui/create_ui.py` — `build_inspection`, the `("PlanInspection", "")` row, `prefill` on the punch row (`area`: `location_text`); import of `PlanInspection`.
- `packages/tl-tui/tests/test_create_ui.py` — the row in `EXPECTED_ROWS` and `VALID_ANSWERS`; `test_only_the_punch_inspection_and_requisition_rows_carry_a_prefill`.
- `packages/tl-web/tests/test_web_create_fragment_rows.py` (new) — punch and RFI fragment tests.
- `packages/tl-web/tests/test_web_create_inspection.py` (new) — inspection form and submit tests.
- `docs/reports/P2-MOD3/T4b.md` (new) — this report.

## Commands and output
```
$ just check
3363 files already formatted / All checks passed! / 0 errors, 0 warnings / licences ok / EXIT 0
$ just gate <the 7 listed files> | tee .gate/summary.txt
part 1: exit 1, 1 failed, 110 passed in 156.34s (0:02:36)
FAILED packages/tl-web/tests/test_web_create_fragment_rows.py::test_a_reader_of_the_model_not_of_the_scope_link_gets_the_model_title_alone
error: recipe `gate` failed on line 62 with exit code 1
```
Gate summary lines are in `.gate/summary.txt` (untracked, gitignored).
Form prefill of the punch `area` (the field the prefill filled): `Plant Hall / Level 2` for a readable link; `Plant Hall` alone is expected by the ticket for an unreadable link, but the form shows `Plant Hall / Level 2`.

## Tests added
- `test_web_create_fragment_rows.py` — punch form prefill (model and scope titles); punch with one photo writes record, xref, Viewpoint, photo in one unit; `upload_missing` (422) and `too_late` (409) refuse the whole punch create with `X-Refusal-Reason`; RFI form has no prefill; RFI fragment submit writes xref and Viewpoint; hidden and missing model answer alike on punch and RFI, form and submit.
- `test_web_create_inspection.py` — offers IWPs and CWPs readable, prefilled IWP selected; CWA link leaves the field empty; hidden IWP not offered, submit naming it refused and nothing written; fragment submit plans the inspection (`P123-INS-...`) with xref and Viewpoint; `PlanInspection` not in the Models `offline_drafts`; five readers (uma, bob, rob, vera, sue) see byte-equal pages for hidden vs missing model; bot gets 401.

## Learnings (proposed)
- The awp seed (`tl_testkit.awp.awp_world.World.seed`) writes as `sue` for the awp module; a requisitions world's `sue` has only the requisitions superuser grant, so the seed fails with `DefineWbsNode needs the controller access word` unless the awp grant is made first.
- A CWA's key is `awp.cwa@<code>` (not `A1`); a CWP key is `P123-CWP-PIP-0001`. A raw `reqs.record("awp.CWP", ...)` is not offered by `list_cwps`; use the awp seed.
- The punch `area` prefill uses `location_text` with the separator ` / `, while the xref's `location_text` written on submit is `Plant Hall, Level 2` (comma). Two renderings of one place name.

## Open questions / Blocked
BLOCKED: `test_a_reader_of_the_model_not_of_the_scope_link_gets_the_model_title_alone` fails. Ticket: "a reader of the model but not of the scope gets the model title alone". Observed: a reader (`uma`) of the model whose scope links a restricted IWP (`hidden`, which `uma` cannot read) gets the prefill `Plant Hall / Level 2`, so the scope title leaks.
Question for the supervisor: is "not of the scope" meant as (a) the scope's link record unreadable (the case tested; the current prefill leaks the scope title, which looks like a confidentiality gap in T4a's `location_text` path, `create.py` not in this ticket's Allowed paths), or (b) the scope record itself restricted (a different fixture)? I did not change `create.py` or guess. The test is left failing, not xfailed.
