# T3b web forms: on the way, on site, missed

kind: ticket | tier: implementer | review: full | Branch `p2/register-rt2a-t3b` off `p2/register` (T3a merged) | Worktree `/home/user/wt/rt2a-t3b`
Size about 60 production lines, at most 250 with tests. Five files, the same as T3a.

## Goal
The crew reports on the way and on site from the web; the offerer or a controller marks work Missed with a reason.

## Context (read these only)
The files of T3a after its merge.

## Interfaces
```python
MarkOnTheWay {assignment_id}      MarkOnSite {assignment_id}      MarkMissed {assignment_id, reason: 1..300}
# S10: acts "on_the_way", "on_site", "missed" (missed only after the window's last day, decided by acts_of)
# T3a: _act(request, project, key, command, label, **fields); BAD_FORM
```

## Do
- `POST /p/{project}/assignments/{key}/on-the-way`: status `On the way`.
- `POST .../{key}/on-site`: status `On site`.
- `POST .../{key}/missed` (field `reason`): status `Marked missed`.
- `_acts`: `{"form": True, "action": ..., "label": "On the way"}` and `"On site"` as the accept form; `missed` as
  `{"kind": "missed", "action": ...}` with `<input name="reason" required maxlength="300">` and button `Mark missed`.
- Order on the card: On the way, On site, Mark done, Mark missed.
- `walk.py`: one row for each new POST.
- The page never compares dates itself.

## Refusal texts (from the command, unchanged)
`only the person the work was offered to may do that`, `only the person who offered the work or a controller may do that`,
`someone the work was offered to may not decide that`, `the window has not ended yet`,
`the assignment is not in a state that takes that`; an open start constraint answers the workflow's text with
`no_open_blocking_constraints` and constraint keys.

## Tests (`test_web_assignment_acts.py`; past windows are offered through `world`, the clock is not patched)
| Rule | Fails if |
|---|---|
| assignee marks on the way, then on site; the buttons follow the state | wrong command |
| an open start constraint refuses on the way and writes nothing | text swallowed |
| Mark missed shown to the offerer only after the last day, never to the assignee | act rule bypassed |
| missed with a reason ends it; without one nothing is written | reason dropped |
| posting missed early answers `the window has not ended yet` | page trusted |
| third user, agent, no CSRF refused; hidden equals missing on all three | guard |

## Mutants
None.

## Gate
As T3a. No list to join beyond `walk.py`.

## Allowed paths
`tl_web/pages/assignment_acts.py`, `pages/assignments.py`, `templates/assignment_acts.html`, `tl-web/tests/walk.py`,
`tl-web/tests/test_web_assignment_acts.py`, `docs/reports/P2-RT2A/T3b.md`.
