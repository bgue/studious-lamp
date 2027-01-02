# S12: three reads and acts that answer wrong

kind: piece | review: full | size: S | base: `p2/register` | wt: `/home/user/wt/ready-s12`, branch `p2/ready-s12`

Closes four rows of `docs/build-spec/DEFERRED.md` ("before first site use" and "before agents get a first site").

## A. Week outcome of a hidden work package (`tl_mod_awp/handlers/week.py`, `handle_record_week_outcome`)
Today an id that is in the plan but hidden from the actor is written, and one not in the plan is refused: the answer tells
a hidden commitment. Rule: a hidden committed IWP, a hidden IWP outside the plan, an unknown id and a readable IWP outside
the plan all answer `WeekRuleError(MSG_NOT_IN_PLAN)`, the same words, before any other rule reads the commitment; nothing
is written. Use the viewer's filter of `tl_core.confidentiality`. Check `handle_commit_iwp_to_week` the same way (it loads
the IWP through the filter already) and say so in the report. Do not touch `handle_close_week`: its rule counts all.

## B. Proposals list (`tl_core/services/proposals.py`, `list_proposals`)
Today `LIMIT` is applied before `_readable`, so 500 older hidden proposals leave a reader an empty list. Rule: the list
holds the oldest `limit` proposals the reader may see. Read by `seq` in batches, filter each with `_readable`, stop at
`limit` readable ones or at the end. Same order, same signature, no count and no hint of what was dropped. A reader with
nothing hidden costs one statement for the rows, as today. Callers and page texts that speak of "the oldest 500 filed"
(`tl_web/pages/proposals.py`, docs) say what is true now.

## C. `tl insp show` (`tl_cli/insp_read.py`)
Find out whether an inspection's checklist, or a form bound to it, may hold a question that picks a record. If it can: the
answer prints what the reader may see (the key, or `not available`), never the stored id, as `submission_page`
(`tl_tui/form_runner_text.py`, P2-READY T5) does; reuse that function's helper, no copy. Check the terminal and web
inspection pages and `tl insp export` for the same. If it cannot: write in the report why (file and line), add one test
that pins the refusal, change nothing else.

## D. Where a lapsed permit still reads Active
List in the report every view outside `tl_mod_permits` that prints the stored state of a record that may be a permit
(module views, text-channel replies, readiness and work-pack pages, `tl wf transition`'s `from -> to` line), with file and
line, and for each: right already, or wrong. Fix a wrong one only where the fix is one call of `tl_core.shown_state.apply`
after the viewer's filter; list the others. Expected to be few; an empty list is a good result if it is proven by the grep
commands, which the report names.

## Allowed paths
The files named above, `packages/tl-modules/*/src/**/…views.py` for D only, tests beside them, `docs/build-spec/DEFERRED.md`
(the rows this closes), `docs/reports/P2-READY/S12.md`.
Not: anything under `tests/confidentiality`, `packages/tl-web/tests/{test_web_imports,walk,conftest,test_web_confidentiality_walk}.py`,
schema, generated code, `packages/tl-modules/models`, `tl_core/viewer`, the viewer pages of `tl-web`. No new setting, no
new field in an API answer, no new dependency.

## Tests (red first; A and B on both databases)
A: the four cases answer alike and write nothing; a cleared actor records as before. B: more hidden proposals than one batch
before a readable one, and the readable one is listed; limit 1; `status=None`; `agent=`; every one hidden gives `[]`;
nothing hidden gives one rows statement. C and D: as found.
Mutants: sentinel; A without the filter; B filter after one batch only.

## Gate
`packages/tl-modules/awp/tests/test_week.py`, the proposal tests of `tests/services`, `packages/tl-api/tests/test_api_proposals.py`,
`packages/tl-web/tests` files for proposals and weeks plus `test_web_imports.py`, `packages/tl-cli/tests` files for insp,
`tests/confidentiality/test_rt1_walk.py` and `test_twin_walk.py` (read only, SQLite), each its own session; then
`flock /tmp/claude-0/tl-pyright.lock just check`.
