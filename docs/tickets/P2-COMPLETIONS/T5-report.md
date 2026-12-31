# P2-COMPLETIONS-T5 — `tl report completions`

Status: ready | tier: implementer | kind: ticket | review: full (access and confidentiality) | Branch: `p2/register-comp-t5`
Depends on: nothing new (reads built in slice 1)

## Goal
`tl report completions --project P200` writes one row per ITR step of every member tag of every subsystem the signed-in
person may read, and one row for a member tag with no ITR traveler.

## Columns, in order
`system,subsystem,tag,class,status,step,form,attempt,step_state`
`status` is the word of the subsystem page's Tags table; `step` is the step key; `form` the route step's evidence form
(empty when the route does not load); `step_state` the stored state. A tag with no traveler has the last four empty.
Order: subsystem key, tag number, route step order. No names of people, no record ids.

## Interfaces
```python
# tl_core.modules
Report(name, title, columns, rows)   # rows(conn, scope, viewer) -> Iterator[Mapping]; runs inside use_viewer(viewer)
# tl_core.confidentiality
not_hidden(id_expr: str, viewer) -> tuple[str, dict]     # put the clause in the statement itself
# tl_mod_completions.members
plan_itrs(conn, scope, system_id) -> list[Planned]       # Planned.member.number/.class_code, .state, .traveler
# module_spec(KIT, COMMANDS, ..., reports=("tl_mod_completions.report_rows:REPORTS",))
```
Name: `completions`, title `Completions ITRs`. First call `require_word` for `completions.view`, exactly as
`permits/report_rows.py` `_check_view` does. Subsystems: `cur_completions_system s JOIN cur_core_record r ON r.id = s.id`,
`s.kind = 'subsystem'`, this scope, not voided, filtered by `not_hidden("r.id", viewer)`; the parent's key is the
`system` column. Move the status expression of `sections.py:71` `_tags` into `sections.status_of(planned) -> str` and use it
in both places.

## Context (read these, nothing else)
- `packages/tl-modules/permits/src/tl_mod_permits/report_rows.py`
- `packages/tl-modules/completions/src/tl_mod_completions/{sections.py,members.py,module.py}`
- `packages/tl-modules/completions/tests/test_page.py`
- `tests/reports/test_demo_reports.py`
may explore: `packages/tl-modules/completions/tests/completions_world.py`, `test_holds.py` (fixture `plant`)

## Allowed paths
`completions/src/tl_mod_completions/{report_rows.py,module.py,sections.py}`, `completions/tests/test_report.py`,
`tests/reports/test_demo_reports.py` (this report's row only), `docs/reports/P2-COMPLETIONS/T5.md`, `just gen` output.

## Tests to add (`completions/tests/test_report.py`, render with `tl_core.report_out.render`)
| Test | Expects |
|---|---|
| a finished pump and a vessel | header above; 2 pump rows `status=complete`, `step_state=confirmed`; 1 vessel row, last four empty |
| a person without `completions.view` | `ForbiddenError` before the header |
| a member tag hidden from the reader (make it hidden as `test_holds.py` does) | no row, no count, no mark |
| two subsystems | ordered by subsystem key, then tag |

## Acceptance
`just check`; `just gate packages/tl-modules/completions tests/reports`; `uv run tl report` lists `completions`.

## Escalation triggers
Stop if `test_holds.py` gives no way to hide a member, or if a column needs a read with no viewer.
