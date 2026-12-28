# P2-REQ1 R2: a waived hold lets the work package go Ready, for exactly the facts waived   kind: piece   review: full + security   tier: builder

Base: branch `p2/register-req1-r1`. Branch `p2/register-req1-r2`, worktree `/home/user/wt/register-req1-r2`. Owner gate A-REQ1-8 (review PENDING, before trunk).
Read: R-P2-11 (`docs/build-spec/phase2-risks.md`), W3-5 (`docs/build-spec/roadmap-2026-11-07.md`), `docs/tickets/P2-I5/S4b-waive-hold.md`, ADR-0024 decision 6, ADR-0016; report R1 (Blocked).
**Not touched:** model and drawing viewers (`packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of tl-web), `test_web_imports.py`. No baseline, pin manifest or permission snapshot refreshed.

## The fault
A person with `core.constraint.waive` clears a check-raised hold with a reason; the same facts do not raise it again. But `engine.record` computes `ready` from the checks' own answers, so the check stays `blocked` and the package never goes Ready. A waiver before issue does nothing (every check).
Second, today harmless: the facts hash is name, state and detail text. Details carry counts only, so a waiver given for one short requisition matches another with the same counts. Once a waiver opens Ready, that is a hole.

## Build (`tl_mod_awp/readiness/engine.py`; core only if a rule below cannot be met without it: then stop and report)
1. **What is waived.** `facts_hash` of a raise covers: check name, state, detail, `count_ok`, `count_total`, and the sorted ids of the records behind the answer. `resolve_via` is capped at `MAX_RESOLVE_VIA`:
   when an answer may have been cut, a waiver of it must not cover a record that was not listed. Choose the way (a list at the cap is never counted as waived is acceptable) and report it.
   Old waivers have the old hash: they are asked once more. That is the safe direction; pin it with a test.
2. **What it opens.** `sync_constraints` also returns the names answered `suppressed` in this run. `ready` is true when every result is passing, or is `blocked` and its name is in that set. Nothing else counts:
   not `unknown`, not `pending`, not `exists`, not a blocked check skipped by `MAX_CONSTRAINT_CALLS` (there are now more checks than calls: say what happens to the last one), not a withdrawn hold, not a hold cleared by a module.
   `constraints_cleared` is never waived this way. The guard on the Ready move stays as it is.
3. **What is shown.** The stored state stays `blocked`; its detail gains `; waived` (after the hash is taken; keep within `MAX_DETAIL_CHARS` as `_drop_missing` does). No event field, no schema change, no name or reason of the waiver in it.
   Every surface that prints `ready yes` beside a passing count (CLI, TUI, web, API, reports, KPI tiles) must read sensibly: list each, change only what misleads.
4. **It ends when the facts change.** Ready with a waived check whose facts change goes back to Constraint check with a new hold, through the existing path.
5. Check and answer in the report, each in one line with a test where it is code: sign-off and issue (do they look at the checks again?); `SplitIwp` (`handlers/scope.py`, `PASSING`): a waived check still needs the waive word;
   does a waiver travel to the new package of a split (it must not); an Issued package; a waiver of phase `start` or of a hold rule; a rebuild from events gives the same `ready`.

## The table the report must carry
For every registered check: which facts can get worse while name, state, detail, counts and ids stay the same (a quantity edited from 4 to 400, a newer revision, a later date, a second permit)? One row each: check, the change, covered by the hash or not.
Not covered and it matters: add the fact to that check's own detail (counts and quantities only, never text of a record; bump its version) if that is a line or two; otherwise report it. A quantity short is such a fact.

## Tests (both databases; `packages/tl-modules/awp/tests/readiness/test_waived_ready.py` and beside the checks)
Waive then Ready, for a requisition finished short (turn R1's `test_a_waived_hold_is_not_raised_again_for_the_same_facts` to the new answer) and for one other real check. A plain user cannot get there by any command.
Waive of requisition A, A gone, B with the same counts: a new hold, not Ready. Two short, one waived answer, a third added: new hold. Quantity grown: new hold. Two checks blocked, one waived: not Ready.
`unknown` beside a waived check: not Ready. Withdraw instead of clear: say what the same facts do now, and pin it. Old-hash waiver: raised once more. Facts change after Ready: back to Constraint check.
A restricted record behind the answer: the low reader sees no more than before (detail, history, constraint list, `; waived`).
## Mutants (sentinel plus 5)
Any `blocked` counts; `exists` counts as waived; ids left out of the hash; the cap ignored; `unknown` counts.
## Gates
`just check` (under `flock /tmp/claude-0/tl-pyright.lock`); `just gate packages/tl-modules/awp/tests`; `just gate packages/tl-modules/requisitions/tests packages/tl-modules/materials/tests packages/tl-tui/tests packages/tl-cli/tests tests/tools`;
`just gate-pg packages/tl-modules/awp/tests packages/tl-modules/requisitions/tests`; `just demo P2-I4`; `bash dev/demos/P2-REQ1.sh`. A seeded package that changes state: list it.
Docs: `docs/runbooks/iwp-readiness.md` belongs to T04 (merged after you): write the two sentences it needs in the report. ADR-0024: one amendment line, "owner review PENDING".
## Stop
The rule needs a change of `tl_core.constraints`; an event schema or snapshot would have to change; production lines past 200.
Report `docs/reports/P2-REQ1/R2.md`, at most 60 lines.

# Round 2 (orchestrator, 2026-12-28): the waiver reaches issue, and covers every fact the check judged
Round 1 (`docs/reports/P2-REQ1/R2.md`) stands. It answers its Open 1 to 3 as follows. The stop on `tl_core` is lifted for the two additions named here and for nothing else.
1. **A fingerprint from the check.** `CheckResult` (`tl_core/readiness/types.py`) gains `facts: str | None = None`, 64 hex characters, `exclude=True, repr=False`: never in an event, a view, an API body, a log or a tool answer (test each).
   Beside it a helper that hashes canonical parts (sorted, typed, unambiguous joins). The engine's waiver hash is check name, state, detail, counts and `facts`; the listed ids are no longer needed in it.
   A `blocked` answer without `facts` raises its hold as today and is **never** counted as waived. This replaces the cap rule: `Evaluation.cut` and the `cut` argument go, because `facts` covers every record, listed or not.
   `facts` must survive `_within_contract` and `_drop_missing`; a dropped id does not remove the fact.
2. **What each check puts in it** (the eight that can block: requisitions, materials, documents, rfis, scaffold, permits, inspections, labour): everything the `blocked` verdict rests on, for **all** records behind it, not the listed ones:
   ids, state, tag or class, item, quantity short per line, pinned and current revision, dates it compares, the planned window when the verdict uses it. Not in it: today's date (a waiver would end every night), and what could cure the hold but does not
   (a PO line too late, stock that is not enough), unless the detail already says it. Read nothing the check does not read today, as the viewer it reads as today. Every "NO" row of round 1's table becomes covered, with one test per check of the row that matters most.
   Keep the detail texts of round 1: they tell the person what they waive. The contract test (`check_readiness_contract`) asserts: a `blocked` answer carries `facts`; the same world twice gives the same `facts`.
3. **One rule, two callers.** A read in `tl_core.constraints` (`is_suppressed(conn, subject_id, check_name, facts_hash) -> bool`) on the same statement the raise uses, so they cannot differ. One engine function names the waived checks of an evaluation;
   `signoff._require_ready` uses it on the fresh evaluation: every result passing, or `blocked` and waived now. `unknown` as today (its setting stays apart: a waiver never covers `unknown`). A fact that changed since the last evaluation refuses, fixed text as today.
   Other callers that ask "is it passing": the split keeps its rule. Look for more (`PASSING`, `.state ==`) and list them.
4. **Signers see it.** Where a person signs or issues (terminal, web, command line) the readiness shown beside it says `waived`. List the surfaces; add only what is missing. No name, no reason.
5. **The bound.** `MAX_CONSTRAINT_CALLS` 16, and a test that fails when the registered checks reach it.
6. Runbook `docs/runbooks/iwp-readiness.md` is yours now (T04 is merged): what a waiver opens, what ends it, that holds waived before this release are asked once more; correct what round 1's report proposed. ADR-0024 line and one line in the ADR that owns `CheckResult`: "owner review PENDING".
Tests more: waive, Ready, two signers, Issue, on both databases, for the requisition finished short and for a stale document pin; a second newer revision after the waiver: hold again, sign-off refused before the job has run; labour window moved: the same; a waived answer with more than 50 records counts, and one record swapped outside the listed 50 ends it;
a check without `facts` cannot be waived; a low reader's history, constraint page and API body carry no `facts`; after issue, facts change: hold rule as today.
Mutants (sentinel plus 6): sign-off counts any `blocked`; `facts` left out of the hash; a missing `facts` counts; listed ids only; `is_suppressed` ignores the check name; `facts` dumped in the event.
Gates: `just check`; `just gate packages/tl-modules/awp/tests`; `just gate` requisitions, materials, documents, correspondence, scaffold, permits, quality tests; then `packages/tl-core/tests packages/tl-tui/tests packages/tl-cli/tests packages/tl-api/tests`; then `tests/contract tests/confidentiality tests/tools`;
`just gate-pg packages/tl-modules/awp/tests packages/tl-modules/requisitions/tests`; demos P2-I4, P2-REQ1 (all ten), P2-I5. Start long runs one after another in the background, each a command of its own (2 h limit).
Stop: a check cannot name a fact without reading more than it reads today; an event schema, snapshot or baseline would move; production lines past 250 more.
Report: rewrite `docs/reports/P2-REQ1/R2.md` for both rounds, at most 70 lines.


# Round 3 (security review 2026-12-28 of rounds 1 and 2: 4 HI, 3 MD, 4 LO; no way in without the waive word was found)
1. **F1 HI, permits.** A waived `blocked` hid permits that alone answer `pending`. `facts` covers `required` and every counted permit that is not good (id, kind, state, both dates), not only the blocking ones; the blocked detail also says `; N awaiting approval`.
   Test: a rejected permit waived, a second one Requested before the waiver is covered by it and named in the detail; one requested, or swapped for another kind, after the waiver: new hold.
2. **F2 HI, inspections.** The same: `late` is worked out before the blocked return, is in `facts` (id, status, scheduled day) and in the detail as a count. Same tests.
   Then look at the other six for the same shape, a `blocked` return placed before a weaker state is worked out. Rule: a `blocked` answer covers **everything** that keeps the check from `ok`, and its detail counts it.
3. **F3 and F4 HI, one view.** The job reads as the system (`jobs/runner.py`), sign-off, the split and `evaluate_now` as the lowest viewer; `documents_current` follows the viewer. `system_view` stays for jobs and operator tools: it is **not** used in a command.
   `documents_current` gives `facts=None` when any pin is not resolved for the reader, so a waiver never covers a drawing the check could not read. A package with a restricted drawing therefore still stops at sign-off, as it did before this piece: say so in the runbook, correct the comment in `signoff.py`, add a DEFERRED row (owner question REQ1 Q6).
   Test through the real worker and then sign-off: every one of the eight checks gives the same `facts` to both when nothing behind it is restricted; a restricted stale pin: Ready by the job, sign-off refused, no second hold raised by a command.
4. **F5 MD, two signers, one state of affairs.** A sign-off counts only when it was given after the package last made the move `ready` (Constraint check to Ready; a release from a hold by hand does not count as that). Order by stream version, not by clock. Turn the test that pinned the opposite.
   The first signer may sign again (no "repeat" refusal for a sign-off that no longer counts); screens and `iwp show` do not count or show a lapsed one as valid. No event or schema change; if the projection needs a new column, stop and report.
5. **F6 MD, scaffold.** Each tuple gains the verdict `overdue` (next due before the day judged) and the detail counts `; N overdue`. Look for the same in the others: a verdict that flips with the day belongs in `facts`, the day itself does not.
6. **F9 LO.** `tl awp iwp hash` and `sign-off` print the names of waived checks beside the hash, and the web page where a person signs or issues does too (list the surfaces again).
7. **Recorded, not built** (ADR-0024 and DEFERRED, owner review PENDING): F7 an improvement ends a waiver too, and an issued package then goes On hold; F8 an open hold keeps the facts it was raised with, so clearing it after they moved waives the older ones and it is asked again. Both need the waived facts in a form that can be compared: one follow-up piece.
   F10: the new counts in the detail are shown as the older counts are; one line under ADR-0016's list of residuals. The lake's `checks_blocked` does not mark waived ones: DEFERRED.
8. The one failure of the tl-tui, tl-cli, tl-api gate: name it, its cause, and a run that is green.
Mutants (sentinel plus 5): permits facts without the pending ones; `late` left out; an unresolved pin gives facts; a sign-off from before the last `ready` counts; `overdue` left out.
Gates: `just check`; `just gate packages/tl-modules/awp/tests`; `just gate` documents, permits, quality, scaffold tests; `just gate-pg packages/tl-modules/awp/tests packages/tl-modules/permits/tests packages/tl-modules/scaffold/tests`; the tl-cli, tl-tui, tl-web test files that name readiness or sign-off; demos P2-I2, P2-I5. The orchestrator runs the whole suite on GitHub.
Report: one table of facts per check as it stands now; at most 75 lines.
