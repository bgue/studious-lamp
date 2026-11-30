# P2-UX1-U7a · Shared collapse of all-dash sections and a missing-value helper
kind: piece · review: full · branch `p2/ux1-u7a-collapse` · worktree `/home/user/wt/ux/u7a` · base `p2/ux1` (T6 merged)
Process: `docs/build-spec/process-v3.md` section 2. Read `.claude/skills/tui-layout/SKILL.md` ("empty values"). Owner question U7a (default yes): the skill says fixed sections keep their shape; this changes that.

## Goal
Of the 48 `lint_known.txt` entries (19 builders: 21 all-empty-section, 13 empty-value, 8 identity-first, 4 repeated-value, 2 colour-only-state), one shared change clears most of the 34 rows of the first two rules.

## Build
1. One rule in `details.rows_page` (`details/__init__.py:129`), or in `layout.render`: a section whose values are all dashes renders as ONE note line (`No history yet`, wording from `messages.py`; the section title names the noun).
2. One missing-value helper (single place that returns the dash or the word) used by `rows_page`; builders that format a missing value by hand switch to it only where that deletes a lint row.
3. Remove every `lint_known.txt` entry the change clears; list the remaining ones by builder for U7b.
4. Tests: a section of dashes collapses; a mixed section keeps its rows; the lint sweep stays green; walk row: a hidden record's page equals a missing record's after the collapse (whole page).

## Notes
Layout lint is `tl_tui.layout.lint` (T6); fixtures `packages/tl-tui/tests/fixtures/lint.py`. Expect snapshot churn: list changed snapshots (rule 12). The collapse must not depend on whether the record is hidden: it is a function of the rendered values only.

## Rules
No new read, no change to what data a page holds. Skill text `.claude/skills/tui-layout/SKILL.md` gets one line (docs only).

## Gate
`just check`; `just gate packages/tl-tui/tests`. Report `docs/reports/P2-UX1/U7a.md` at most 12 lines. Subject `P2-UX1-U7a:`.
