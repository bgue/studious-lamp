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
