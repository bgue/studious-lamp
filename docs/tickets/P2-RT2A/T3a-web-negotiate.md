# T3a web forms: decline, counter, answer a counter

kind: ticket | tier: implementer | review: full | Branch `p2/register-rt2a-t3a` off `p2/register` (S10 merged) | Worktree `/home/user/wt/rt2a-t3a`
Size about 100 production lines, at most 400 with tests. Five files. No new page module (`test_web_imports.py` is never edited).

## Goal
On My work and on the assignment page the assignee can decline or counter, and the offerer or a controller can answer a counter.

## Context (read these only)
`tl_web/pages/assignment_acts.py`, `pages/assignments.py`, `templates/assignment_acts.html`, `tests/walk.py` (the accept and done rows),
`tests/test_web_assignment_acts.py` (fixtures `world`, `web`; `assignment_path`, `count`).

## Interfaces (verbatim)
```python
# assignment_acts.py
def _act(request, project, key, command: str, label: str) -> Response   # reads the assignment (hidden = 404), runs the command
@router.post("/p/{project}/assignments/{key}/accept", dependencies=[Depends(csrf.verify)])
async def accept(request: Request, project: str, key: str, _actor: Reader) -> Response:
    return await run_in_threadpool(_act, request, project, key, "AcceptAssignment", ACCEPTED)
# assignments.py, after S10
def _acts(detail, project, acts: tuple[str, ...]) -> list[dict[str, Any]]   # names: "accept" "decline" "counter" "answer" ...
# commands (tl_mod_assign.commands)
DeclineAssignment {assignment_id, reason: 1..300}
CounterAssignment {assignment_id, window_start, window_end, shift: str|None 1..64, reason: 1..300}
AnswerCounter     {assignment_id, accept: bool, window_start: str|None, window_end: str|None}
# AssignmentDetail: counter_start, counter_end, counter_shift, counter_reason; row.shift
```

## Do
- `_act` takes `**fields` and adds them to the model. A `ValidationError` answers `status_fragment(request, BAD_FORM, 422)` with
  `BAD_FORM = "fill in every marked field"`; no value is echoed. Read the form as `offer` does (`await request.form()`).
- `POST .../{key}/decline` (field `reason`): status `Declined`.
- `POST .../{key}/counter` (fields `window_start`, `window_end`, `shift`, `reason`; empty `shift` is `None`): status `Counter sent`.
- `POST .../{key}/answer` (fields `accept` = `yes` or `no`, `window_start`, `window_end`): status `Counter accepted` or
  `Counter rejected`. **All three must be there**: a missing or other `accept`, or a missing or empty date, answers
  `LOOK_AGAIN = "look at the page again, then answer"` (422) and runs nothing. The command would otherwise answer whatever stands.
- `_acts` returns, per name: `{"kind": "decline"|"counter"|"answer", "action": url}`; `answer` also carries `start`, `end`,
  `shift` (= `counter_shift or row.shift or "unchanged"`), `reason` from the detail.
- Template, one block per kind, each with the CSRF hidden input, `hx-post`, `hx-target="#log-status"` as the accept form:
  decline: `<input name="reason" required maxlength="300">`, button `Decline`.
  counter: two `type="date"` inputs `window_start`, `window_end` (required), `shift` text, `reason` (required), button `Counter`.
  answer: text `Proposed: <start> to <end>, shift <shift>. <reason>`, hidden `window_start` and `window_end` of that text,
  two submit buttons `name="accept"`: `value="yes"` `Accept the change`, `value="no"` `Keep the offer`.
  With `hx-post`, check that the pressed button's value is sent; if not, use two forms with a hidden `accept`.
- `walk.py`: one `NO_RECORD_TEXT` row for each new POST, under the accept and done rows, in their words.

## Refusal texts (from the command, unchanged)
`only the person the work was offered to may do that`, `only the crew's foreman may accept it`,
`only the person who offered the work or a controller may do that`, `someone the work was offered to may not decide that`,
`the assignment is not in a state that takes that` (also a changed proposal), `the window ends before it starts`, `no such account`.

## Tests (`test_web_assignment_acts.py`)
| Rule | Fails if |
|---|---|
| the assignee declines with a reason; without one nothing is written | reason dropped |
| counter stores days, shift, reason; bad date text answers `BAD_FORM` | field not sent |
| the answer form shows the proposed days and shift and carries the days hidden | wrong values |
| answer yes accepts the new window; answer no restores Offered | `accept` not read |
| answer with stale days is refused and writes nothing; with no days is `LOOK_AGAIN` and writes nothing | days not sent |
| a third user, the assignee on answer, the agent, no CSRF: refused; hidden equals missing on all three | guard |
| My work shows Decline and Counter for Offered to the assignee only | act shown to others |

## Mutants
None (no core logic).

## Gate
`just check`; `TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile" just gate packages/tl-web/tests/test_web_assignment*.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_confidentiality_walk.py`;
`just gate-pg packages/tl-web/tests/test_web_assignment_acts.py`; `just demo P2-RT2A`. No list to join beyond `walk.py`.

## Allowed paths
`tl_web/pages/assignment_acts.py`, `pages/assignments.py`, `templates/assignment_acts.html`, `tl-web/tests/walk.py`,
`tl-web/tests/test_web_assignment_acts.py`, `docs/reports/P2-RT2A/T3a.md`.

## Stop
A command answers other than listed, or a route needs a read `WebReadClient` does not have: report Blocked.
