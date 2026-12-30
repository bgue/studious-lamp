# T2 the web offer form takes a crew, and leaves out steps already on open work

kind: ticket | tier: builder (six files) | review: full | Branch `p2/register-rt2a-t2` off `p2/register` (S3, S4 merged) | Worktree `/home/user/wt/rt2a-t2`
Size about 100 production lines, stop at 160. Depends: S3; after S4 (same files). No schema, command, event or word.

## Goal
`/web/p/{project}/travelers/{key}/offer` offers work to a person or an Active crew; steps on an open assignment are not listed.

## Interfaces as they are now
```python
# tl_web/pages/assignment_acts.py
def offer_page(request, project, key, _actor) -> Response      # people = client.project_people(project); steps: state "ready", no inspection
def _offer(request, project, key, form) -> Response            # builds OfferAssignment with "assignee_id": form.get("assignee", "")
# tl_web/reads.py  WebReadClient
def list_register(self, project, slug, *, list_name="all", filters=None, limit=200, offset=0) -> KitPage  # crews: slug "crews"; rows: id, key, title, trade, state
def assignment_acts(self, project, rows) -> dict[str, str]     # calls assign_routes.acts_of(ctx, ...): copy this shape
# tl_api/routes/assign.py
def acts_of(ctx: ApiContext, project: str, rows, actor: str)   # "Not a route"
# tl_mod_assign/views.py: OPEN_STATES; LINE_TABLE, ASSIGNMENT_TABLE imported from names
# OfferAssignment: assignee_kind "person" | "crew"; assignee_id is the account or the crew's record id
```

## Do
- `views.py`: `open_step_keys(conn, scope: str, traveler_id: str) -> frozenset[str]`: step keys of this traveler on a line of an assignment in
  `OPEN_STATES` of this project, voided excluded. No viewer: the caller has read the traveler, and such an assignment is hidden only with it.
- `routes/assign.py`: `open_step_keys(ctx, project, traveler_id)` (not a route); `reads.py`: `open_step_keys(project, traveler_id)`.
- `offer_page`: leave out open keys; pass `crews = [{"key": r["key"], "name": r["title"]} for r in client.list_register(project, "crews", limit=500).rows if r["state"] == "Active"]`.
- `offer.html`: the select gets `<optgroup label="People">` (as now) and `<optgroup label="Crews">` with `value="crew:{{ c.key }}"`, text `key name`.
  No record id of a crew in any page.
- `_offer`: a value starting `crew:` sends `assignee_kind="crew"` and the id of the Active crew with that key, or the key itself when none
  matches (the command then says `no such account`, as for any unknown).

## Refusal texts
All from the command, unchanged: `no such account`, `that step is already on an open assignment`, the window text. A hidden traveler is the one 404 page.

## Tests (`packages/tl-web/tests/test_web_assignment_acts.py`, both databases)
| Rule | Fails if |
|---|---|
| the form lists the Active crew by key and name, not a disbanded one, and no crew record id | id or dead crew shown |
| posting `crew:<key>` makes a crew assignment | kind not sent |
| an unknown key, a disbanded key and a crew with an uncleared member answer the same text and write nothing | leak |
| a step on an Offered assignment is not listed; after cancel it is again | filter wrong |
| posting it anyway is still refused | page trusted |
| hidden traveler: 404 as a made-up key; agent refused | guard |

## Mutants (sentinel plus 5)
Disbanded crew listed; `assignee_kind` not sent; open filter dropped; filter counts Cancelled; record id used as option value.

## Gate
`just check`; `TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile" just gate packages/tl-web/tests/test_web_assignment*.py packages/tl-web/tests/test_web_imports.py`;
`just gate packages/tl-modules/assign/tests`; `just gate-pg packages/tl-web/tests/test_web_assignment_acts.py`; `just demo P2-RT1`.
No list to join (no command, no API route; `openapi.json` must not change).

## Allowed paths
`tl_mod_assign/views.py`, `tl_api/routes/assign.py`, `tl_web/{reads.py,pages/assignment_acts.py,templates/offer.html}`, the test file,
`docs/reports/P2-RT2A/T2.md`. No new page module: `test_web_imports.py` is never edited. Viewers untouched.
