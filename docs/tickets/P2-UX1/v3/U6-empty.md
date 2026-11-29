# P2-UX1-U6 · Three empty-state texts
kind: ticket · review: lite · branch `p2/ux1-u6-empty` · worktree `/home/user/wt/ux/u6` · base `p2/ux1`
Process: `docs/build-spec/process-v3.md` rules 3 and 8. Wording through `packages/tl-tui/src/tl_tui/messages.py`.

## Goal
An empty log or tab says what happened and what to do next, in words. Demo clause 6.

## Build
The three states (Q2): (a) a log with no records: `No <things> yet. Press n to add one.` (only when the viewer can create; else `No <things> yet.`); (b) a filter that matches nothing: `Nothing matches "<text>". Esc clears the filter.`;
(c) a record tab with no files or links: `No files.` / `No links.` (one line, per `tui-layout`). Provide a function `empty_text(kind, noun, can_create, filter_text=None)` in `messages.py` with a table test and use it in `LogScreen` and the two tab widgets (find the current empty strings with `rg -n "No .* (found|yet)|empty" packages/tl-tui/src`).
Hidden looks like missing: the text for a log where every record is hidden is exactly the text for an empty log (test: same string).

## Rules
Only `messages.py`, `log_screen.py` (empty branch only; U2 and U5 own the rest, merge after them if conflicting), the two tab widgets and their tests. No other wording changes. Pins that break because an empty text changed are updated and listed.

Hidden-empty is also pinned for the filter case (all hidden records and a filter text: the same string as no records).

## Gate
`just check`; `just gate packages/tl-tui/tests`. Report `docs/reports/P2-UX1/U6.md` at most 10 lines. Subject `P2-UX1-U6:`.
