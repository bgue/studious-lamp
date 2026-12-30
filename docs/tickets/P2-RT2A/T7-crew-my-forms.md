# T7 a crew member sees the due step forms in "my forms"

kind: ticket | tier: implementer | review: full | Branch `p2/register-rt2a-t7` off `p2/register` (S3 merged) | Worktree `/home/user/wt/rt2a-t7`
Size about 40 production lines, stop at 80. Depends: S3. No schema, command, event, word or guard change.

## Goal
`RouteFormSource.my_rows` gives the step-evidence forms of accepted work to every member of the crew today, not only to a person assignee.

## Interfaces as they are now (`packages/tl-modules/route/src/tl_mod_route/`)
```python
# form_source.py: _LINES ends "... WHERE a.assignee_id = :actor AND a.scope = :scope AND ar.status = :accepted ... AND {visible} ..."
class RouteFormSource:
    def my_rows(self, conn, viewer: confidentiality.Viewer, now: datetime, scope: str) -> list[dict[str, Any]]
# names.py
ASSIGNMENT_TABLE: Final = "cur_assign_assignment"
ASSIGNMENT_ACCEPTED_STATE: Final = "Accepted"
# assign tables: cur_assign_assignment(assignee_kind 'person'|'crew', assignee_id: account or crew id)
#                cur_assign_crew_member(crew_id, account, from_day, to_day NULL while open)
# tl_core.sitetime.site_day(conn, scope, now) -> date
```
Route imports nothing from assign: table names are constants in `names.py`.

## Do
- `names.py`: `CREW_MEMBER_TABLE: Final = "cur_assign_crew_member"`; replace `ASSIGNMENT_ACCEPTED_STATE` by
  `ASSIGNMENT_WORKING_STATES: Final = ("Accepted",)` (check `git grep` for other users; S5 adds two states).
- `form_source.py`: the assignee condition becomes `(a.assignee_id = :actor OR (a.assignee_kind = 'crew' AND EXISTS (SELECT 1 FROM
  <member table> m WHERE m.crew_id = a.assignee_id AND m.account = :actor AND m.from_day <= :day AND (m.to_day IS NULL OR m.to_day >= :day))))`;
  the state condition becomes `ar.status IN :accepted` with `bindparam("accepted", expanding=True)`; `:day` is the site day of `now`.
  Fix the module docstring. The viewer filter stays in the same statement, before `LIMIT`.
- Each member keeps their own row until **they** submit (unchanged) or the step is recorded.

## Rules on hidden records
A hidden traveler gives no row and takes no slot of the cap; a non-member gets the same empty answer as for no work. No refusal exists here.

## Tests (`packages/tl-modules/route/tests/test_form_source.py`, both databases; crew helpers: `test_crew_assignee.py` of assign)
| Rule | Fails if |
|---|---|
| foreman and member see the row; an outsider does not | kind not joined |
| a member ended yesterday, or starting tomorrow (site day), sees none; first and last day see it | span edge |
| an Offered crew assignment shows nothing | state dropped |
| one member's submission removes only their row | author filter |
| a member who cannot read a restricted traveler gets no row, and the cap counts visible rows only | filter after limit |
| a person assignee behaves as before | regression |

## Mutants (sentinel plus 5)
`to_day` edge `>`; `from_day` edge `<`; `assignee_kind` check dropped and account condition widened; member condition dropped; visible filter dropped.

## Gate
`just check`; `just gate packages/tl-modules/route/tests tests/confidentiality/test_rt1_walk.py`; `just gate-pg packages/tl-modules/route/tests/test_form_source.py`.
No list to join (no new command).

## Allowed paths
`tl_mod_route/form_source.py`, `tl_mod_route/names.py`, route `tests/test_form_source.py`, `docs/reports/P2-RT2A/T7.md`.
Stop and report Blocked if a forms module file must change.
