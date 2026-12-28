# P2-QUAL Q3b: act on an issue's steps from the issue, with offers on every screen   kind: piece   review: full + security   tier: builder

Base `p2/register` with Q3a merged. Branch `p2/register-q3b`, worktree `/home/user/wt/register-q3b`. Beside: G3 (generated files only). Never beside Q3a.
Contract: PLANCHECK-r2 F5, F6; ADR-0051 d3, d7; `ADR-AMENDMENTS.md` (commands that call the route engine; precedent P2-REGISTER D40).
**Not touched:** `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of tl-web, `test_web_imports.py`. No baseline, pin manifest or permission snapshot refreshed.

## Build
1. Five custom commands in `kit.yaml` without `event`, target `issue`, word `quality.issue.edit`, `excluded:reserved`. Optional input `step` (a step key).
   | Command (label) | Calls | Route word checked in the handler | Other inputs |
   |---|---|---|---|
   | `RecordIssueStep` (Record step) | `handle_record_step` | `route.step.record` | `quantity` |
   | `SignIssueStep` (Sign step) | `handle_confirm_step` | `route.step.confirm` | none |
   | `RefuseIssueStep` (Refuse step) | `handle_refuse_step` | `route.step.confirm` | `reason` |
   | `ReopenIssueStep` (Reopen step) | `handle_add_step` | `route.step.confirm` | `step` required; cause = the issue |
   | `WaiveIssueStep` (Waive step) | `handle_waive_step` | `route.step.waive` | `reason` |
   The doer, sign, hold and dial rules stay in the route handlers; none is copied. New `handlers/issue_steps.py`. The answer carries the issue's id and key and the route events.
2. Which step, when `step` is empty: the only step the command can take now; none or two or more is a fixed refusal (the second says to name the step). Server reads traveler and attempt.
3. Evidence is chosen by the server; no picker and no id on a screen. "Since" = the newest `Step.Confirmed`, `Step.ConfirmRefused` or `Step.Added` of this traveler (else its creation).
   Submission: the newest sent one (not draft, returned or void) of the step's form and version, subject this issue, since then. Photos (when the step asks `min_photos`): image files attached to
   the issue since then, newest first, at most the evidence limit. Both are then checked by `handle_record_step` as the evidence audience. Missing: refuse naming the form code or the photo count.
   The web traveler page stays the way to pick a particular form or photo.
4. `SignIssueStep` signs what the person saw, never more (STATE D16). The page and the terminal panel show, beside the step to sign, who recorded it, when, and its evidence (form key and result, photo count), and the
   form carries the traveler version they were read at (`traveler_version`, filled by the screen, not typed). A newer version refuses as stale. Without it (command line, API): refuse, and say what is to be signed and the version to pass.
   Then every fact of the attempt at that version counts as seen. When the facts disagree it refuses and names the traveler; the person signs through the route command having read them.
   If the kit cannot fill such an input from the screen, stop and report before building another way.
5. Offers (`actions.issue_actions`, now `ViewerAware`): on an Open issue offer each command only when step 2 finds at least one step it would take for this actor, by calling the same checks
   (`views_for`, `check_step`, the waive rules, the two words). So Sign is withheld from the doer and assignee, Record, Sign and Waive are not offered on a held `close`
   (Refuse stays), and an offered command is never refused for state or word (evidence may still be missing). `VoidIssue` and `EditIssue` as after Q3a. Closed and Void offer nothing.
6. Screens: forms come from the declaration (terminal and web); add no hand page. An issue's page and panel show its status once: today the web shows `Status —` (the record has no
   workflow status) beside `Status Open`. Fix for `quality.Issue` in `tl_tui/details/` and, for the header state line, `tl_web/pages/record.py`; other types unchanged.
   The web traveler page offers no assignment link on an issue traveler (its post is refused).

## Tests (both databases; `tests/test_issue_step_acts.py`, web and TUI tests beside their pages)
Walk an NCR and a CAR of the shipped package `co.acme.quality-routes@1.0.0` to Closed through these commands only, two people; refuse then re-record; reopen; waive `correct`.
Each word alone refused (both directions); doer may not sign or waive; an agent refused; a hidden or foreign issue answers as missing on all five.
Evidence: a form about another issue, another version, a draft, an older one, and a restricted one are never taken; no refusal tells them apart from none. Same for photos.
Sign: a fact recorded after the page was drawn is not signed (stale), on the web, the terminal, the command line and the API; no version given: refused with what is to be signed.
Offers: for five people at each stage, every offered command runs and every withheld one is refused or has no step. A traveler with disagreeing facts: no `SignIssueStep`.
Screens: the issue page in plain and technical mode shows one status and no `Status —`; a scaffold page is unchanged.
## Mutants (sentinel plus 6)
Route word check dropped; evidence watermark dropped; subject filter of the submission dropped; offers skip the doer check; `step` default takes the first of two; the traveler version is not compared.
## Gates
`just check`; `just gate packages/tl-modules/quality/tests tests/kit tests/confidentiality`; `just gate packages/tl-web/tests packages/tl-tui/tests packages/tl-api/tests packages/tl-cli/tests`;
`just gate-pg packages/tl-modules/quality/tests`; `just pins`.
## Stop
The kit cannot declare a custom command with these inputs; a route handler needs a changed rule; a TUI snapshot or baseline must change (report the lines); production lines past 500.
Report `docs/reports/P2-QUAL/Q3b.md`, at most 60 lines. Permission snapshot: five entries, written by the orchestrator.

## After K6 (2026-12-28)
Step 6 is built (963a58749). Step 4: the hook gives `SignIssueStep` its `shows` (who recorded, when, form key and result, photo count) and `carries` (`step`, `traveler_version`), read as the viewer. Evidence the viewer may not read is
said to exist and not named, and then `SignIssueStep` is not offered: nobody signs what they could not see. The input `traveler_version` is declared like any other. Conformance: the two legs and `before` of K6 for the five commands.
Do not offer the act that would complete a traveler held by an open CAR or NCR (Q3a round 2, `MSG_LINKED`).
A shown line that is over 300 characters or not one plain line makes the whole read of the offers fail (K6). So the hook shortens and cleans every text it takes from a record, a form or a file name; one test with a long form result and
one with a line break and U+202E: the offer is there and reads as one line.

## Round 2 (security review of K6 and Q3b at a89e3f68d; this section wins)
The reviewer's probes are the start of the tests: `scratchpad/q3brev/test_p1.py` to `test_p5.py` (copy what fits, assert the fix).
1. **F1, a form that changed.** A fact whose form got `Submission.Submitted`, `Submission.Returned` or `Submission.Voided` (a stream sequence above the fact's event) is not signable: no Sign offer for that step, and
   `SignIssueStep` refuses with one fixed text: "the form changed since it was recorded; refuse the step and have it recorded again". Refuse stays. Tests: returned, returned and sent again, voided; drawn before and drawn after.
2. **F2, all of it or nothing.** No shown text is cut: a long one goes on over further lines of at most 300 characters (break at a space where there is one). Over 20 lines: `MSG_TOO_MUCH`, as now. `multi` and `time` answers are shown as values.
   `photo`, `signature` and `record` answers say what is there (number of files, "signed", the record's key when the viewer reads it, else the step counts as unreadable). A question without an answer: "not answered".
   Test: a 1000 character answer whose last words are shown; a failing answer after a long one keeps "(fails)"; one of each kind.
3. **F3, an act never guesses its step (D19).** For all five commands an empty `step` is refused, also when one step fits: the text lists the steps the act can take now as `name (key)`, or says none can. `_pick` goes.
   Every offer lists its steps in `shows` as `name (key)` and carries `step` when there is one; with two or more the form asks for it. The Sign lines name the key too. Reopen's line says "add" for a step the issue was raised without, else "reopen".
   Tests: the same Record form sent twice records one step (a CAR's `actions`, an NCR's `verify`), web and API; Refuse drawn for `disposition` never refuses `correct`.
4. **F4, conformance.** For a record type without states any refusal of an offered command fails the `offers` rule. Mutant: Record, Waive and Void always refuse. **F5:** under the version exemption `result.version == before`.
5. **F7.** The shown form line names the form's author ("by <display name>"). Who may sign does not change (Q15, owner).
6. A repository test that a returned form is not taken as evidence.
7. Not built, the orchestrator logs them: F6 (a replay answers `version: 0`), and `ConfirmStep` itself signing a fact whose form changed.
If `issue_steps.py` passes 600 lines, move what a signer is shown to `handlers/issue_shown.py`; no other split.
Mutants: sentinel plus one per item 1 to 4. Gates: `just check`; quality + route; tests/kit; the issue tests of web, TUI, API, CLI; `gate-pg` quality. The whole suite runs on GitHub.

## Round 3 (re-check at c94b995a8; this section wins, and is the last round)
1. **Stale page.** `RecordIssueStep`, `RefuseIssueStep` and `WaiveIssueStep` get the optional input `traveler_version` of `SignIssueStep`; given and not the current one: `MSG_STALE`. Their offers carry it. Not given: as now (command line, API). Reopen stays.
   Tests: `disposition` recorded, refused and recorded again between the page and the POST: the old Refuse and the old Waive write nothing; the old Record form of a step without evidence (`close`), sent again after a refusal, writes nothing (web).
2. **F8, one line is one line.** The text of `MSG_READ_FIRST` joins the lines with a newline. In a form line every text answer and every note stands in double quotes, a typed `"` becomes `'`. Tests: an answer with ` | photos: 5 | ...` stays one line;
   an answer `ok; Next question: yes` stays inside its quotes; the command line and the API answer show the lines apart.
3. **F9.** Over 20 lines `_named_lines` lists the keys only, joined with "; ". Test: 40 steps with names of 300 characters: every offer of the issue is still read.
4. **F10.** A text that is empty after `plain` says "not answered".
5. **Two steps to sign that do not fit together.** When all lines pass 20, Sign is offered for the first step, in the route's order, whose lines and one more line ("other steps wait for a signature too") fit; it carries that step. Test on two steps.
Mutants: sentinel plus one each for 1, 2 and 5. Gates as in round 2, whole, at the last code change.
