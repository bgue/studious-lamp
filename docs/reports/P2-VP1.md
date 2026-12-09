# Report P2-VP1: web create forms

Status: done (C4, 2026-12-08). Base `b4b9b4d5`, branch `p2/vp1`, head `cadb3e0f` (pushed; not merged to trunk, that waits for the tranche release). Written from `docs/tickets/P2-VP1/STATE.md` and `docs/reports/P2-VP1/`. Plan: `docs/build-spec/tranche-2026-12-08.md`; design: `docs/adr/0033-viewer-host-and-fragment-contract.md` decision 8.

## What you can now do in the web
- Open the requisition log and the work-order log under `/web/p/<project>/`. Each lists what you are allowed to see and can be narrowed by kind or state.
- On the requisition log, press "Raise a labour requisition", "Raise a material requisition" or "Raise a general requisition", fill the form and submit. The form shows problems as plain lines, writes nothing until it is valid, and the new requisition appears in the log.
- Labour takes the usual headcount, priority, need-by and "for" fields. Material takes exactly one line (item id, quantity, unit). General takes a type chosen from three codes (crane lift, hot work support, other).
- A person who cannot see a project, or a requisition hidden from them, gets the same "not found" page as for something that never existed.

## What was built
| Item | Kind | Result |
|---|---|---|
| S1 | piece, full review | the `CREATE_UI` table (a form is one row built from a command model), the two create routes, the two logs, four read mirrors; mutation sentinel plus 5, all killed |
| T01a, T01b, T01c | tickets, full review | the labour, material and general forms (one row and one build function each) |
| T02, T03 | tickets, lite review | `tl-api`, `tl-tui` and `tl-web` now declare `tl-mod-requisitions` as a dependency |
| T04 | ticket, lite review | demo and doc fixes from the review and the security review |
| PHOTO-1a | piece | held, not built (below) |

## What was proven
- `just check` clean on `b4b9b4d5`; the whole `just gate` passed there. After it only the demo line, one test docstring and a report changed (T04).
- Postgres: `just gate-pg` on the `tl-web` tests plus `test_create_ui`: 805 passed.
- Demo `dev/demos/P2-VP1.sh`, clauses 1 to 4, passed on SQLite and Postgres, re-run on `cadb3e0f`: the web logs equal `tl req ls` and `tl wo ls`; the hidden requisition is absent for one reader and present for another; a post without the token, with a bad form or to an unknown project writes nothing; a person raises a labour requisition and sees it in the log.
- Security review (stronger tier) of the create forms: pass, no high or medium finding. One low finding (the unknown-project demo check never reached the project check) was fixed in T04. Two other low findings from reviews (a stale test docstring, a placeholder commit line in a report) were fixed in T04 too.

## Held, and why
- PHOTO-1a (the `photo` slot in the schema) stays blocked until you record an APPROVALS line and ADR-0033 decision 7 is accepted. Nothing was staged.
- ADR-0033 other than decision 8 is still `proposed`. Q1 (the revision for external model files) needs your read before acceptance.
- Requisition and work-order logs have no row actions (approve, cancel) in the web yet; that is REQ-3.
- Two items sit in `docs/build-spec/DEFERRED.md`: the picker for the material item (today a plain text id), and the undeclared `tl_mod_*` imports in `tl-tui` and `tl-web` (pinned as known debt in the T03 tests).

## Deviations
- A person with the view word but not the raise word still gets the form page; the submit shows the API's refusal and writes nothing (accepted, D8).
- The hidden-project rule answers 404 before the command's own access word (Q2: stands as built; the ADR wording follows in its revision).
- Material form: the item is a plain text id, no record pick (D6). General form: three fixed codes until a code-list read exists (D7).
- The shared file `create_ui.py` carried per-ticket marker comments and per-form function names (`build_labour`, `build_material`, `build_general`), so the three forms merged without conflict.
- Demo clause 4 counts `Requisition.Raised` events, not all events: one raise with a "for" link writes four.
- Demo clause 2 models a restricted work package with a launcher, since no module classes one on a real ledger.
- The ticket headers named worktree paths that differed from the paths the harness gave; harmless.
- Commit trailers: the T01a, T01b, T03 and T04 commits carry the implementing tier's trailer rather than the supervisor's, and the T01c merge commit has no trailer; no commit body or doc names a model.

## Learnings
Five entries `L-P2-VP1-1` to `L-P2-VP1-5` added to `docs/memory/LEARNINGS.md`. The bare `uv sync` trap from the T02 report is already recorded there, so it was not repeated.

## Next
Tranche wave 2 per `docs/build-spec/tranche-2026-12-08.md`. Merge `p2/vp1` to trunk at the tranche release, then add the STATUS.md line.
