# P2-UX1-UR5: Ctrl+D walk comparison

Cause: the tab bar's underline row on RecordScreen (f7, f12) slides to the active tab over about
0.3 s. A reading taken mid-slide shows the bar split differently (`╸`/`╺` positions) from one taken
after it settles. Diff of plain vs back-off walk, f7: one row, line 4, only `━╸╺` glyph positions.
No text differs; no state leaks between walks (shared world not at fault); no product bug.
Technical-text assertions are untouched; `unexpected_hits(back)` was already empty.

Why CI differs: whether a reading lands mid-slide depends on machine speed and load (the box runs
three 90 s walks under load; CI is quicker or slower in a way that settles the animation). The
f7/f12 sets of mismatches also varied between the full part and the run alone, which shows a race.

Fix: `content()` in packages/tl-tui/tests/test_plain_walk.py also drops lines made only of
`━╸╺` (TAB_UNDERLINE). Test-only; no product code, no access code.

Checks: just check ok; test file alone twice green (7 passed, 453 s and 455 s);
`bash dev/gate.sh --part tl-tui-3`: see .gate/summary.txt result in the return line.
