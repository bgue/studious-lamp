# P2-SITEFORMS-WHOLEFIX: the reds the whole-suite gate found on p2/siteforms

Deviations: (1) a sixth red the brief did not list, `packages/tl-core/tests/test_channels_formfill_answers.py::test_no_text_makes_the_parse_raise_and_a_value_is_what_the_runner_accepts`, was fixed in source (red 6 below). (2) A small production file was added for red 5 (`tl_mod_forms/review_link.py`). No baseline refreshed, `test_web_imports.py` untouched, no dependency. The owner-held `test_compat.py::test_committed_baseline_matches_generated_schemas` is left red (so `just check` stops at `tl_schema.compat --check`; ruff and pyright pass).

## One commit per red
1. `test_api_document_controller`: `DistributeForm` and `WithdrawDistribution` are on `forms.distribute`, a `controller` word in `schema/settings/access-words.yaml`; the set is "every command whose access is controller", so the pin takes them into `forms` (test only).
2. `test_file_read_callers`: `forms/signature_claim.py` opens the submitter's own held PNG (`PendingUploads.find` by actor and project; others' ids answer `None`), sniffs it, copies it into a file of the submission, releases it. Same shape as `snapshot_attach`; pinned `person` with the reason (ADR-0033 d7). No code change.
3. `test_webhook_omit`: eleven tagged slots, not six. The five new are `Distribution.Issued` `audience` and `heading` and the `answers` of `Permit.Requested`, `SignedOn`, `HandedBack`. The lint loop already proved each is an event payload slot (it failed only on the count). The count is now a sorted list of the eleven names, and the catalog test names the new events.
4. `test_empty_screens::test_domain_chips_and_things_follow_the_mode`: passes alone (2 of 2) and with six CPU burners (12 of 12), so no screen or roster change. The gate trace is a `LogScreen._load` worker finishing after the test's last line, when `#log-empty` is gone. The test now `settle`s after `action_mode`. Not reproduced, so the fix is by cause in the trace, not by a failing-then-passing run. Note (not fixed, out of scope): a real Esc during a reload could hit the same `NoMatches` in the worker.
5. `test_web_imports`: `pages/forms.py` imported `tl_core.channels.formfill.link`. It now calls `tl_mod_forms.review_link.redeem_answers`, a pass-through to `link.redeem` (same `conn`, token, account, `now`, `expect`; hash only and the one conditional update stay in core, the page still commits the unit). `test_web_forms_link.py` (one use, other account, other form, expired, dropped) passes unchanged.
6. `parse._one` used `text.isdigit()` then `int(text)`: a reply of `²` (or a circled digit) to a choice question raised `ValueError`. Now `isdecimal()`; decimal digits of other scripts still pick the choice. Two new tests. The hypothesis example database held the case, which is why it showed in the whole-suite run.

## Mutation
Red 5: sentinel (`redeem_answers` returns `None`): killed. Targeted: drop `expect`: killed (1 failed); redeem as another account: killed. 3 of 3, +0 tests (the link tests already cover it). Red 6: `isdigit` back: killed (4 failed); lower bound `2 <=`: killed.

## Gates
- `just gate packages/tl-core/tests packages/tl-web/tests` (cap 7000): 1 failed (red 6), 5813 passed, 10 skipped, 76m. Red 6 then fixed; its file passes (63), the `formfill`/`channels` tests of core pass.
- `just gate packages/tl-api/tests`: PASS, 2464 passed (39m).
- `just gate packages/tl-tui/tests`: PASS, 2727 passed (28m), incl. red 4.
- Other trees (tl-cli, tests/tools, tl-testkit): grep of the rosters touched here found no further pins; the BASEFIX gates cover them.

## Candidate learning
A pinned count (`== 6`) hides which slot is new; pin names. A property test's example database can hold a failure for months: run the whole suite at each checkpoint (L-P2-SITEFORMS-1).
