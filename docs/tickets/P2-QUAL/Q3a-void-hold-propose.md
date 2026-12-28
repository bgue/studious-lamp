# P2-QUAL Q3a: void an issue, the CAR hold on `close`, `propose_issue`   kind: piece   review: full + security   tier: builder

Base `p2/register` with G2 and P2-REQ1-A1 merged (A1: unsent fields kept, first answer redacted). Branch `p2/register-q3a`, worktree `/home/user/wt/register-q3a`.
Beside: G3 (shared generated files: the later side reruns `just gen`). Before Q3b. Replaces the Q3 outline with `Q3b-issue-step-acts.md`.
Read: ADR-0050, ADR-0051 d4, d10, `ADR-AMENDMENTS.md`, ADR-0016; reports Q1, Q2, G1, G2.
**Not touched:** `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of tl-web, `test_web_imports.py`. No baseline, pin manifest or permission snapshot refreshed: list what is needed.

## Build
1. `VoidIssue` (custom in `schema/modules/quality/kit.yaml`, target `issue`, input `reason` required, label "Void"; word `quality.issue.void: controller` in `access-words.yaml`;
   mark `excluded:reserved`). Event `Issue.Voided` `{record_id, reason, voided_by}` in `events.yaml` and `kit.yaml`; no `feed_policy` (it makes a card on the issue's own stream).
   Handler (`handlers/issue.py`): load as the actor; refuse unless Open (`MSG_NOT_OPEN`); `require_version`; append the event; void the traveler by an internal function cut out of
   `handle_void_traveler` (`tl_mod_route/handlers/acts.py`), under the quality word only (d10). The route command still refuses issue travelers. No `Record.Voided`: the record stays readable.
   It leaves child issues Open and gate inspections as they are (ruling O5). Closed is final.
   `actions.issue_actions` also offers Void to `holds("controller")` on an Open issue. A new event moves the webhook scenario and catalog pins: update and list them.
2. The hold (ruling O2): `ISSUE_SUBJECT.blockers` (`traveler_subject.py`), one statement for all ids on `cur_quality_issue`: `about_id` in the ids, `issue_type` in (`car`, `ncr`),
   `issue_status = 'Open'`; answers `{id: {"close"}}`. It takes no viewer, joins neither the blocked issue's row nor `cur_links`. A Closed or Void child releases.
   Projection index: `tl:ix_about: "about_id"` on the class `Issue` (`schema/modules/quality/issue.yaml`).
3. The invariant that makes "no viewer" safe: every such child has `subject_id` = the blocked issue's `subject_id`, or the blocked issue's id when it has none (`root_of`;
   neither can change). So a child is never classed above the root. Pin it with a test over every raise shape (with a root; without; raised against a child). `RaiseIssue` is the only writer.
4. Agents: `RaiseIssue` gets `delegation: eligible`; `ProposableCommand("propose_issue", RaiseIssue, handle_raise_issue, "user")` in `module.py` `PROPOSABLE`;
   new `tl_mcp/issue_tools.py` (the pattern of `propose_punch_item` in `punch_tools.py`: action `mcp.propose_issue`, intent, about given as a key read by the agent) in `spec().tools`.
   No owner fields. Remove the `RaiseIssue` line of `tests/tools/proposable_exclusions.toml`. No tool reads, voids or acts on an issue.
5. Words shown: History labels for `Issue.Raised`, `Issue.Edited`, `Issue.Voided` (`tl_tui/record_text.py` `_EVENT_WORDS`); the `VoidIssue` doc says corrective actions stay Open.

## Answers the report must give, each with a test
| Point | Answer |
|---|---|
| Linked record classed above the root | impossible (step 3); the text stays `MSG_LINKED`: no id, key, count |
| Generic links | the hold reads `about_id`, which `EditIssue` never changes; `RetractLink`, `FlagLink`, `RepinLink` on the `raised_against` rule link are refused by `services/links.py`; an added link holds nothing. No `HeldLink`, no `CORE_OWN_COMMANDS` row |
| Generic void and state | `VoidRecord`, `UpdateRecord`, `SetPsetValues`, `TransitionWorkflow` on the issue and on its traveler are refused; `VoidTraveler` refuses it |
| Waive, confirm, assignment on a held `close` | refused (`require_sign`, `linked` in `check_step` and `WaiveStep`); `ConfirmAssignment` has no line to use |
| Verify of a gate (G1, G2) | refused only when the verify would finish a traveler with a held step. The shipped NCR and CAR routes plan no inspection. On an NCR or CAR site route `close` is last (R008), so a gate is before it and is verified while a CAR is open. A route of another kind with a gate after `close` refuses that last verify until the child closes, on purpose |
| Kind with no `close` step | not held; say it in the command doc |
| One CAR, several NCRs | one CAR names one NCR (`about_id`); several CARs may name one NCR; each holds |
| Void of the CAR | releases, with controller word and reason on record |
| QUAL-Q9, one person alone | unchanged: raise, waive and void by one holder is allowed. One test pins it, named for the question, so a later rule changes it on purpose |

## Tests (both databases; `tests/test_issue_void.py`, `test_issue_hold.py`, `tl-mcp/tests/test_issue_tools.py`)
NCR held by an Open CAR: record, confirm, waive of `close` refused; released by CAR closed (walked) and by CAR voided; two CARs, one closed: still held. Lists ask once.
Restricted root: hold, text, counts and views equal for every reader who may see the issue; for the lowest reader every read and command equals a missing id, held or not.
The blocked issue's projection row missing: the answer still names `close`.
Void: not Open refused; wrong word, agent refused; stale version; traveler Void and no step takes an act; rebuild and `--only quality_issue` equal live; gate inspections unchanged.
Proposal: submit and accept; pending while the root turns restricted: missing for the agent and the lowest reader, accept fails as missing; agent `RaiseIssue` directly: 403 `agent_must_propose`.
## Mutants (sentinel plus 5)
`issue_status` filter dropped; `ncr` dropped from the types; void without the Open check; traveler not voided; MCP about read as the system.
## Gates
`just check`; `just gate packages/tl-modules/quality/tests packages/tl-modules/route/tests packages/tl-mcp/tests tests/kit tests/confidentiality`; `just gate packages/tl-schema/tests packages/tl-core/tests dev/tests`;
`just gate-pg packages/tl-modules/quality/tests packages/tl-modules/route/tests`; `just pins`.
## Stop
A new refusal would need a viewer in `blockers`; the MCP list or role tables need more than one allow line; production lines past 450; a red gate only a refreshed snapshot or baseline would turn green.
## Owner gates (PENDING, before merge)
Word `quality.issue.void`; event `Issue.Voided`; MCP allow `propose_issue`, `RaiseIssue` eligible; permission snapshot entries `VoidIssue`, `RaiseIssue` (the orchestrator writes them by hand).
Report `docs/reports/P2-QUAL/Q3a.md`, at most 60 lines.
