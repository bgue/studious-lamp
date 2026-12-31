# S10 which act each reader may use, offer again, and the new history lines on the web

kind: piece | tier: builder | review: full | Branch `p2/register-rt2a-s10` off `p2/register` (S5, T2 merged) | Worktree `/home/user/wt/rt2a-s10`
Size about 130 production lines, stop at 200. No schema, command, event, word or new route. Haiku checklist fails (access logic, 6+ files).

## Goal
`views.acts_of` answers every act the reader may use now; a Declined, Missed or Cancelled assignment offers "Offer again", which
sends `reassigned_from`; the assignment page shows the fields S4 and S5 added.

## Interfaces as they are now
```python
# tl_mod_assign/views.py
def acts_of(conn, scope: str, rows: Sequence[AssignmentRow], actor: str) -> dict[str, str]   # "accept" | "done"
# tl_api/routes/assign.py
def acts_of(ctx, project: str, rows: list[AssignmentRow], actor: str) -> dict[str, str]
# tl_web/reads.py   def assignment_acts(self, project, rows) -> dict[str, str]
# tl_web/pages/assignments.py
def _acts(detail, project: str, mine: str | None) -> list[dict[str, Any]]   # {"form": bool, "action": url, "label": str}
# tl_web/pages/assignment_acts.py (after T2)
def offer_page(request, project, key, _actor) -> Response
def _offer(request, project, key, form: FormData) -> Response
# handlers/life.py: CONTROLLER_WORD = "controller"; _require_may_accept, _require_may_report, _require_offerer_or_controller
# crew_set: today(conn, scope), spans_of(conn, crew_id).foreman_on(day)/.members_on(day), refused_set(conn, assignment_id)
# tl_core.auth.access_words.table_word("assign.offer"); tl_core.auth.module_roles.holds_word, holder_for_actor
# AssignmentDetail fields: decline_reason, counter_start, counter_end, counter_shift, counter_reason,
#   reassigned_from_key (None when hidden), missed_reason, on_the_way_at, on_site_at
```

## acts_of returns `dict[str, tuple[str, ...]]` (tuple in the order listed; a key with no act is left out)
| State | Act | Who |
|---|---|---|
| Offered | `accept`, `decline`, `counter` | the person, or the crew's foreman today |
| Countered | `decline` | the same |
| Countered | `answer` | the decider (below) |
| Accepted | `on_the_way`, `on_site`, `done` | the person, or a member of the crew today |
| On the way | `on_site`, `done` | the same |
| On site | `done` | the same |
| Accepted, On the way, On site, and `today > window_end` | `missed` (after the above) | the decider |
| Declined, Missed, Cancelled, with `row.traveler_key` | `offer_again` | holds `assign.offer` |
| Done, Confirmed | none | the Confirm link stays as the page builds it now |

Decider: `offered_by == actor` or the controller word, and `actor not in crew_set.refused_set(conn, row.id)`. `offered_by` is read from
`ASSIGNMENT_TABLE` in one statement for all rows. The command is stricter for a crew answer (days of the proposal); it decides.
Folding a crew or reading the ledger happens only for a row whose state needs it.

## Web
- `assignments._acts(detail, project, acts)`: `accept` and `done` render as now. `offer_again` is a link "Offer again" to
  `/web/p/{project}/travelers/{row.traveler_key}/offer?from={row.key}`. Other names are ignored (T3a, T3b add their forms).
- `offer_page`: query `from`. When set: `client.get_assignment(project, from)` (hidden or missing is the 404 page), the template shows
  `Replaces <key>` and `<input type="hidden" name="replaces" value="<key>">`. No record id in the page.
- `_offer`: field `replaces` set: `reassigned_from = client.get_assignment(project, replaces).row.id`; else not sent.
- `assignment_page` history, each only when set: `Declined reason`, `Proposed days` (`A to B`), `Proposed shift`, `Counter reason`,
  `On the way`, `On site` (both through `_when`), `Missed reason`, `Replaces` (the key). Texts are stored text, autoescaped.

## Refusal texts
All from the command: a source in another state gives `the assignment is not in a state that takes that`; hidden or made-up is the 404.

## Tests (assign `tests/test_acts.py`; web `test_web_assignment_acts.py`; both databases)
Update the two assertions on the old return type (`test_travel_missed.py`, `test_crew_assignee.py`).
| Rule | Fails if |
|---|---|
| each state row above, person and crew, for assignee, member, foreman, offerer, controller, third user | a row differs |
| a crew member holding controller sees no `answer` and no `missed` | barred set ignored |
| `missed` absent on `window_end`, present the day after | edge |
| `offer_again` absent without `assign.offer` and for work-only lines | word or traveler check gone |
| "Offer again" posts a new offer whose event names the old one; the old crew cannot confirm it | `replaces` dropped |
| `?from=` hidden assignment: 404 bytes equal to a made-up key, on GET and POST; agent refused | existence told |
| history shows each new line only when set; `Replaces` absent for a reader who cannot read the source | leak |

## Mutants (sentinel plus 5)
Refused set not asked for decider; `>=` for `today > window_end`; foreman rule for report acts; `offer_again` without the word;
`reassigned_from` not sent.

## Gate
`just check`; `just gate packages/tl-modules/assign/tests`;
`TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile" just gate packages/tl-web/tests/test_web_assignment*.py packages/tl-web/tests/test_web_imports.py`;
`just gate-pg` on `test_acts.py` and `test_web_assignment_acts.py`; `just demo P2-RT2A`. No list to join; `openapi.json` must not change.

## Allowed paths
`tl_mod_assign/views.py`, `tl_api/routes/assign.py`, `tl_web/{reads.py,pages/assignments.py,pages/assignment_acts.py,templates/offer.html}`,
the test files, `docs/reports/P2-RT2A/S10.md`. Not: `test_web_imports.py`, viewers, commands, handlers.
