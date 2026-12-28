# P2-QUAL Q3b: act on an issue's steps from the issue, with offers on every screen

## Deviations
- **Past the 500 production line stop.** About 750 lines added (`handlers/issue_steps.py` 550, of them 449 code; route
  refactor 124; `kit.yaml` 50; other 25). Seen only once it was written; nothing was cut to fit and nothing split.
  Orchestrator: accept, or split at the sign (`_shown`, `_sign_offer`, `handle_sign_issue_step`).
- Route handlers are edited, no rule changed: checks cut out so that offers call them (`require_live`, `views_now`,
  `check_recordable`, `check_not_recorded`, `check_waive`, `check_add`, `check_cause_audience`, `check_completion`).
  `Fact` also carries `done_at`, `submission_id`, `file_ids`.
- Reopen also adds a step the issue was raised without (the route's `AddStep`), so a new minor NCR offers it
  (client concurrence). If Reopen should mean a finished step only, that is one added condition.
- Waive takes any unfinished step (ready or not), so an empty `step` is mostly "name the step".
- The handlers refuse an `agent:` actor themselves. Photos are taken only when scanned (`available`), not superseded.
- "There is evidence you may not read" is said by the command's refusal; the offer is absent. With two steps to
  sign, the unreadable one is left out and the other offered.
- By hand: the command sum in `test_api_proposals.py` (+5), the verb classes in `test_start_subject_check.py`, the
  command count in `test_module_spec.py`. `openapi.json` regenerated (additions only).

## Built (steps 1 to 5; step 6 was 963a58749)
- `RecordIssueStep`, `SignIssueStep`, `RefuseIssueStep`, `ReopenIssueStep`, `WaiveIssueStep` in `kit.yaml`, handlers in
  `handlers/issue_steps.py`. Route word checked there; issue hidden or foreign answers as missing.
- Evidence chosen by the server since the last confirm, refusal or added step, readable by the actor and by the
  evidence audience.
- `issue_actions` is `ViewerAware`: each command offered only when the route checks find a step. Sign `shows` each
  fact (recorder, time, quantity, form key, status and answers, photo and lot counts) and `carries` the traveler
  version read before them (and `step` when one step can be signed). Over 20 lines: not offered, refused.
- Conformance: `version` leg for all five, `offers` leg for Sign and Refuse, `before` for Sign, Refuse, Reopen.

## Tests
`quality/tests/test_issue_step_acts.py` (shipped `co.acme.quality-routes@1.0.0`); stale sign on web
(`test_web_issue_page.py`), terminal (`test_issue_sign.py`), API (`test_api_issue_sign.py`), CLI
(`test_cli_issue_sign.py`).

## Mutants (on `test_issue_step_acts.py`)
Sentinel (no step offered) killed, 11 fail. 6/6 killed: route word check dropped (2), evidence watermark dropped (2),
subject filter dropped (1), offers skip the doer check (16), empty step takes the first of two (2), traveler version
not compared (1). No survivor.

## Gates
At `1044c8957`: `gate` quality, route, assign, confidentiality: 1651 passed, 1 failed; `gate tests/kit`: PASS, 356
passed; `gate` on 73 screen files of web, TUI, API, CLI and `test_insp_s2_rules.py`: PASS, 1517 passed;
`gate-pg` quality: 757 passed, 2 failed. The failures are one test on both databases (a plain user is now offered
Record step); expectation updated in `bb7633abb`, its file rerun on both: PASS, 16 passed. `just check` 0 at
`bb7633abb`. `just pins`: 251 passed, 1 failed, `test_the_permissions_snapshot_is_current`; the live snapshot
differs in the five entries below and nothing else (not refreshed). Headroom 13538. The quality, route, assign
and confidentiality tests were not rerun whole after `bb7633abb`.

## Open
- A form returned and sent again, or voided, after the page was drawn moves no traveler version: the sign is not
  refused as stale. Spec step 4 names the traveler version only. A fix would compare the forms too.

## Permission snapshot (for the orchestrator)
`commands.RecordIssueStep`, `SignIssueStep`, `RefuseIssueStep`, `ReopenIssueStep`, `WaiveIssueStep`, each
`{"delegation": "excluded:reserved", "module": "quality", "word": "quality.issue.edit"}`.
