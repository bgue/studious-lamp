# A-T05: phone layout of the logs

Status: ready
Tier: haiku
Labels: tui, tests
Depends on: A-S1
Branch: `p2/register-web-t05` (worktree `/home/user/wt/web-t05`) | review: lite

## Goal
Under 600 px a log reads as cards, one per row, with 44 px buttons. Desktop looks and HTML are unchanged except `data-label`.

## Interfaces (verbatim from repo at the branch point)
`templates/log.html` row: `{% for c in r.cells %}<td class="{{ c.cls }}">...` ; `columns` is the list with `.name` in the same order.
`static/tl.css` already has `@media (max-width: 899px)` rules; add one `@media (max-width: 599px)` block, every selector under `.tl-log`.

## Steps
1. Add `data-label="{{ columns[loop.index0].name }}"` to the `<td>`. No new `id`, no inline style.
2. CSS: hide `thead`; `tr` a bordered card; each `td` a line with `td::before { content: attr(data-label) }`; `.tl-drop` stays
   hidden; buttons and `.tl-btn` at least 44 px high; panel full width; `.tl-keys` hidden (already under 899 px).

## Context (read these, nothing else)
- `templates/log.html`, `static/tl.css`, `tests/test_web_log_standard.py`

## Allowed paths
- `templates/log.html`, `static/tl.css`, `tests/test_web_phone_layout.py` (create), `docs/reports/P2-WEB/A-T05.md`

## Acceptance
```
just check
just gate packages/tl-web/tests
just demo P2-WEB1
just demo P2-VP1
```
## Tests to add
Every `<td>` of the log pages in `tests` world has a `data-label` equal to its column head; `viewer.html` and `models.html` sources
hold no `tl-log`; the new CSS block holds no selector without `.tl-log`.

## Demo
Clause 7 (layout). The look itself is the owner's screenshot check, not the gate.

## Escalation triggers
- A viewer page writes the class `tl-log`: stop.
