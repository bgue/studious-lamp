# A-T05: phone layout

Status: ready | Tier: haiku | review: lite | Labels: tui, tests | Depends on: nothing
Branch `p2/register-web-t05` (worktree `/home/user/wt/web-t05`) | no owner gate

## Goal
Under 600 px a log reads as cards with 44 px buttons and its panel comes first. Desktop looks and HTML are unchanged except
`data-label`.

## Interfaces (verbatim)
`templates/log.html` row: `{% for c in r.cells %}<td class="{{ c.cls }}">...`; `columns` has `.name` in the same order.
Regions: `.tl-log` > `.tl-body` (flex column: `.tl-table`, `.tl-panel`), `.tl-actions`, `.tl-keys`. `static/tl.css` has
`@media (max-width: 899px)` rules; add one `@media (max-width: 599px)` block. The viewer pane is `aside.tl-viewer`, a fixed
40 px rail on the right.

## Steps
1. Add `data-label="{{ columns[loop.index0].name }}"` to the `<td>`. No new `id`, no inline style.
2. CSS, every selector holding `.tl-log`, `.tl-today`, `.tl-home`, `.tl-links` or `.tl-record` (some appear later): hide `thead`;
   `tr` a bordered card; each `td` a line with `td::before { content: attr(data-label) }`; `.tl-drop` stays hidden;
   `.tl-log .tl-panel { order: -1 }` (a tapped row's panel is above the list); `.tl-log .tl-actions` is `position: sticky; top: 0`
   with a background; buttons and `.tl-btn` at least 44 px high; links in `.tl-today`, `.tl-home`, `.tl-links` at least 44 px;
   `.tl-record` wraps long text; `body:has(.tl-viewer) .tl-log { margin-right: 40px; }`.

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
Every `<td>` of the log pages has a `data-label` equal to its column head; `viewer.html` and `models.html` sources hold no
`tl-log`; each selector of the new CSS block holds one of the five classes.

## Demo
Clause 7 (layout). The look itself is the owner's screenshot check, not the gate.

## Escalation triggers
- A viewer page writes one of the five classes: stop.
