# S7c what the security review of S7b asks for

kind: piece | tier: builder | review: full (re-check by the same reviewer) | Branch `p2/register-rt2a-s7b`
Size about 160 production lines, stop at 260

## Goal
A proposal tells the truth about when, which attempt and by whom, and no filing answer tells a hidden record from a never-made one.

## Findings and fixes
| F | Fix |
|---|---|
| F1 | `propose_step_record`: `done_at` left out is the time of proposing, stored in the command, so the late-entry window counts from it (ADR-0040 d14). The default summary names the time and the quantity. The tool text says so |
| F2 | `propose_traveler`: a subject of a record type closed to agents (`agent_scope._closed_record_types`, for example `techreg.Item`) answers `MSG_NO_KEY`. Give the function a public name in core; no second list |
| F3 | The four tools refuse an id-shaped value (the pattern `_carried_ids` uses) in every free-text argument, inputs values and line texts included, with one fixed text, before anything is looked up: hidden and never-made read alike. No change of `proposals.propose` |
| F4 | `RecordStep` gains optional `attempt` (int, at least 1; ADR-0040 d16). The tool stamps the attempt the agent saw; when the step is on another attempt the handler refuses with a fixed text and the proposal fails. Left out: as today |
| F5 | `Step.Recorded.proposal` is `{id, proposer}` when an accepted proposal wrote the event (ADR-0040 d12, d23; `schema/modules/route/events.yaml:133`). Read from the ledger or `cur_proposals`, never from the body: a client that sends a `correlation_id` or `causation_id` of its own gets null. A small read helper in `tl_core/services/proposals.py` is allowed. The proposer then counts as a doer in `handlers/common.py`: check that reader against the new value |
| F6 | `propose_assignment_offer`: window and lines are checked before the assignee is looked up |
| F7 | `tests/services/test_never_delegable.py`: `RecordInspectionResult` and `VerifyInspection` too |
| F9 | The READMEs of route and assign say what an agent may propose |
| F10 | `propose_traveler` on a subject with a hidden live traveler answers `MSG_NO_KEY`, not a text of its own |
| Q3 | A test holds what an agent can link: `link_records` TO a traveler, assignment, crew files; FROM one, psets and transitions are refused |

## Tests (both databases)
Each fix has a test that fails without it. F4: propose, a person records, another refuses, a third accepts the old proposal: failed, attempt 2 not done; the
same with no change in between: done. F5: accepted by API and by `tl proposal accept`: proposal filled; direct record: null; forged correlation: null; a replay
of the ledger gives the same row. F1: accepted after the window: refused. F3: for each free-text argument, hidden id and never-made id answer byte for byte alike.
Mutants: sentinel plus 5 (attempt check, forged correlation, id-shape test, closed subject type, `done_at` stamp).

## Allowed paths
`route/tools.py`, `assign/tools.py`, `route/commands.py`, `route/errors.py`, `route/handlers/step.py`, `route/handlers/common.py` (reader only),
`tl_core/services/agent_scope.py` (the public name only), `tl_core/services/proposals.py` (one read helper), the two READMEs, tests, `docs/reference/openapi.json` by
its generator, report `docs/reports/P2-RT2A/S7c.md`. Not: `handlers/confirm.py`, event schemas, baselines, permission snapshot, viewers.
