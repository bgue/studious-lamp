# P2-UX1-U7a report

Rule: `layout.collapsed`, called by `layout.group_items` (so `rows_page`, `group_rows` and every builder on them): a section whose items are all Props with value `—` becomes heading + one note line `No <heading> yet.` (wording via `messages.empty_text`). A function of the rendered values only.
Helper: `layout.shown` unchanged; new `layout.missing` (shown + a bare `-`) used by `rows_page._item` for non-technical rows and by `group_rows`. A real `-` survives in technical rows.
Skill: one Empty-values bullet reworded (`.claude/skills/tui-layout/SKILL.md`).

## lint_known
48 -> 33 rows; 15 deleted (the stale-entry check named them): awp.cwp_page Scope; commercial_page Assessment, Cost and schedule, Key facts; clock_page Calendar, Clock key; item_page Dates, People, Medium; package_page Dates, Source; tag_page Technical details, Conformance; wo_page Dates and hours, Kind.
Remaining for U7b by builder: constraint_page (7 empty-value, identity-first, repeated), clock_page identity-first, item_page repeated, cwa_page Location, evidence node_page colour, lot_page Traceability+identity, mto_page Source+identity, package_page colour, path_page identity, rfi_page repeated, scaffold detail_page (Status, Use, Where), schema package_page (People, Status, identity), tag_page identity+repeated, wo_page identity. These builders format their own lines (not via group_*), so the rule does not reach them.

## Tests
`tests/test_collapse.py` (6): collapse, blank/dash values, mixed keeps rows, group_rows, panel==record, helper. Hidden==missing whole page: existing `test_record_walk.py` rows pass unchanged (collapse ignores hiddenness).
Run: test_collapse, test_layout_lint, test_record_walk: 95 passed. Not run: screens/snapshot gate (orchestrator); snapshot churn expected where a page had an all-dash section: list from that gate.
Mutation: any->all in `collapsed` killed by the mixed-section test (1 mutant).
