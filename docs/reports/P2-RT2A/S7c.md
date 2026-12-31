# P2-RT2A-S7c report: what the security review of S7b asked for

## Deviations
1. F6 is partial. Window, line shape, one traveler and repeated step are checked before the assignee is looked up. Whether a step
   can be offered is still the handler's, after the assignee (`handlers/offer.py`, outside the allowed paths): there an unknown
   name answers "no such account" and a known one "that step cannot be offered now". The summary's text check is also after.
2. F3: `quantity`, `unit` and `qty` are shorter than an id, so the schema refuses it first, repeating the caller's own value.
   Keys are refused with the fixed text too. `intent` is not checked: it is not part of the stored command.
3. F5: the helper is `proposals.accepting_proposal()`. It reads a value that `accept_proposal` takes from the `cur_proposals` row.
4. F2 and F10 are done in the tool. The handler still answers "no record with that id" for a hidden live traveler (D20); the tool
   turns that text into `MSG_NO_KEY`.
5. Size: `src` +158 / -49 lines.
## Findings
| F | Fix | Test (`tl-mcp/tests/test_route_assign_proposals.py` unless named) |
|---|---|---|
| F1 | tool stores `done_at`; summary names time and quantity; tool text | `test_a_record_left_without_a_time_keeps_the_time_it_was_proposed` |
| F2 | `agent_scope.closed_record_types` (public), used by `_subject_id_of` | `test_a_subject_of_a_type_closed_to_agents_answers_as_no_record` |
| F3 | `refuse_ids` first in all four tools, one text (`MSG_ID_VALUE`) | `test_an_id_in_a_text_answers_alike_hidden_or_never_made` |
| F4 | `RecordStep.attempt`; tool stamps it; `MSG_ATTEMPT_MOVED` | `test_an_old_proposal_does_not_record_the_next_attempt` (both ways) |
| F5 | `Step.Recorded.proposal` is `{id, proposer}` | `tl-api/tests/test_api_step_proposal.py` (accept, replay, direct, forged); `tl-cli/tests/test_cli_proposal_step_record.py` |
| F6 | see deviation 1 | `test_a_wrong_offer_answers_alike_whoever_it_is_for` |
| F7 | the two inspection commands | `tests/services/test_never_delegable.py` |
| F9 | route and assign READMEs | none |
| F10 | see deviation 4 | `test_a_subject_with_a_hidden_live_traveler_answers_as_no_record` |
| Q3 | no code | `test_an_agent_links_to_a_traveler_an_assignment_and_a_crew_and_nothing_more` |

## F5: why a client cannot make the event name a proposal it was not written by
A direct API body **can** carry `correlation_id` and `causation_id` (only reserved prefixes are refused), and they reach the event
envelope. The payload does not look at them. `accepting_proposal()` takes no argument: it returns a context variable that only
`accept_proposal` sets, around the one stored command, and resets after it. No field, header or body sets it; `RecordStep` has no
`proposal` field and refuses unknown ones. The test sends the two ids of a real pending proposal and gets `null`.
Any step fact written while a proposal's command runs names that proposal, nested commands included.

The doer reader (`handlers/common.py`, unchanged) reads `proposal.proposer`, so the agent is now a doer of the accepted attempt.
So the same agent cannot propose a second fact of it: "that person has already recorded this step".
## F4: the API
`openapi.json`: `RecordStep` gains optional `attempt` (and its description); `--compat` passes. No baseline, snapshot, event
schema or pin changed. No permission delta.
## Gate (verbatim)
```
route, assign, tests/services: part 1: exit 0, 1464 passed in 688.75s (0:11:28)
tl-mcp: part 1: exit 0, 841 passed, 1 skipped in 1139.71s (0:18:59)
tl-api, tl-cli, tl-core files, rt1 walk: part 1: exit 0, 731 passed in 902.98s (0:15:02)
gate-pg, the three new or extended files: part 1: exit 0, 60 passed in 401.47s (0:06:41)
just pins: part 1: exit 0, 254 passed in 96.77s (0:01:36)
pins: 19 entries, 104 s, exit 0
hidden-sql headroom: 13538 bytes (cap 20000, largest statement 6462)
```
`just check` green (it notes the event baseline is stale; no event schema changed here).
## Mutants (SQLite, the three proposal files)
Sentinel (the route tools file nothing) killed, 17 failed. 5/5 killed: attempt check off (1), payload built from the command's
correlation and causation ids (1), id-shape test off (1), closed subject type off (1), `done_at` not stamped (1, that test only).
The F6 and F10 tests also fail with the old assign tool and with the text not translated (2 failed).

## Claims without a test
- Hidden against never-made ids inside `intent` were not compared.
- A nested step fact inside another accepted command names that proposal (no proposable command records a step today).
- An agent's second proposal on an attempt it proposed is refused.
- F2 is tested with a substituted closed set, plus that `techreg.Item` is in the real one; no techreg item is filed.
- F10 uses a substituted `is_hidden`: the walk world has no readable subject with a hidden traveler.
