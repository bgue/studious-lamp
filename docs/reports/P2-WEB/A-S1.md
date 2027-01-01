# A-S1: the today page

## Deviations
- The spec's "stacked" branching does not apply: every piece it builds on is merged; the branch is cut from `p2/register`.
- `just gate` was not run whole. `just check` and the touched test files ran instead (hosted runners do the rest).
- Counts read `Label: N items`. A cut list reads `500+ items`. A cut inspection list adds `+` to the rows it counted, which
  are fewer than 500 if the day filter dropped any.
- Added beyond the ticket, as asked: 44 px for the registers pages' links (`.tl-log #registers a` in `tl.css`; the
  registers index list takes `tl-links`). `.tl-today` and `.tl-home` links already had 44 px; a test now pins all four.

## Done
- `pages/today.py`, `today.html`, `today_link.html`; `/web/` goes to `today`; the link on the eight templates.
- Pins changed: `test_web_auth.py` (redirect), `test_web_phone_layout.py` (new test).

## Results
- `just check`: ok.
- `pytest`, two processes: 413 passed and 726 passed.
- `TL_DEMO_BACKENDS=sqlite just demo P2-WEB-A`: clauses 2, 3, 4, 6, 7 pass. Clause 1 fails, as expected without the
  sign-in piece: "signed out, the notice link bounces to '/web/sign-in', expected the sign-in page with next=...".
- `just demo P2-WEB1` (7 clauses) and `just demo P2-VP1` (4 clauses), sqlite: pass.
- 390 px (demo data, inspector): ten entries in one column, each link 44 px high, no sideways scroll.

## Mutants (`test_web_today.py`)
- Sentinel (page answers 404): killed, 15 failed.
- 5/5 killed: cap `>` to `>=`; held-slug check off; `ForbiddenError` not caught; permits `everything=True`;
  inspections `mine=False`.

## Open questions
- None.
