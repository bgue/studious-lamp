# B-T10: rough spots of the phone and record pages

Status: ready | kind: piece | agent: builder | review: full | Labels: tui, tests | Depends on: B-S2, B-T09 merged
Branch `p2/register-web-b-t10` off `p2/register` | Worktree `/home/user/wt/web-b-t10` (`uv sync` first)

Found on 2027-01-01 in screenshots of the demo project P200 at 390 px and 1360 px.

## Do
1. `static/tl.css`, block `max-width: 599px`: the card grid `96px 1fr` lets a long cell run past the card, and the page
   is 401 px wide on a 390 px screen (permits, inspections). Use `96px minmax(0, 1fr)`; find and fix what else is wider.
2. "Record result" (`pages/inspections.py` `panel_links`) is the last line of a panel that scrolls. Show the panel's links
   next to Open in the action bar, for every log that has them; the link and who gets it do not change.
3. The record page shows an empty bordered box under its buttons until a form is asked for: no box while it is empty.
4. `today`: "Live permits: 12 items" counts lapsed and suspended permits. Say so with the page's own words, for example
   `Live permits: 12 items (1 active)`; both numbers come from one read the page makes today.

## Not here
The selected record above the list on a phone (a layout choice, ADR-0103 when taken); `moved a record` in the feed (the
state names need the transition's payload per card); choice codes such as `this_shift` in forms (the template's labels).
The viewers, `viewer.css`, `base.html`, `walk.py`, `conftest.py`, `test_web_imports.py`: not touched.

## Tests
One Chromium test at 390 px over permits, inspections, feed, weeks: `scrollWidth == innerWidth` with a long title, and
no cell wider than its card. "Record result" is in `#log-actions` for the inspector and in no answer to a reader without
the act. The empty box is not visible. The count of active permits equals the permit page's.

## Gate
`just check`; the touched files of `packages/tl-web/tests` and `test_web_confidentiality_walk.py`.
