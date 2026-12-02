# P2-TOOLS-T6 · Layout lint for TUI text
kind: piece · review: full · branch `p2/tools-t6-lint` · worktree `/home/user/wt/tp/t6` · base `p2/tools`
Process: `docs/build-spec/process-v3.md` section 2. Read `.claude/skills/tui-layout/SKILL.md` and `packages/tl-tui/README.md` "Log screens".

## Goal
`tl_tui.layout.lint(page, *, mode="plain"|"technical") -> list[Finding]` (pure text, no Textual) finds the layout defects people reported by eye. A sweep test runs it over every page builder with fake fixtures, so U1-U6 of P2-UX1 are held by it.

## Rules checked (a `Finding` is `rule, section, line`)
1. identity line first (`number · title` from `layout.identity_line`), then state line; 2. no `None`, `null`, bare `-` or blank value after a label; 3. the same value under two labels in one page; 4. an
all-`—` section (shows no information; must be dropped or say why); 5. a label longer than 24 characters; 6. a state word shown only by colour (a state style with no text badge in plain output);
7. in plain mode: a technical token reported by the existing `tl_tui.display.find_technical(text, labels)` (T6 calls it, no second pattern list; U1 extends it for bare usernames), or a time with `UTC`/`Z` and no local form; both allowed in technical mode.

## Build
1. `layout.lint` over the existing `Page`, `Section`, `Prop`, `TableRow` types (render once to text lines and also inspect the structure).
2. Sweep: `packages/tl-tui/tests/test_layout_lint.py` discovers every `*_page()` and `panel_text` builder in `packages/tl-tui/src/tl_tui/*_text.py` (see `rg '^def (\w+_page|panel_text)'`) and calls it with fixtures from `packages/tl-tui/tests/fixtures/lint.py` (one fake per row type: full, minimal, empty values, hidden-empty). A builder with no fixture fails the sweep with its name (so new screens must add one).
3. Known defects found now go in `packages/tl-tui/tests/lint_known.txt` (`builder rule reason owner`), each entry assigned to a P2-UX1 unit that fixes it (U1 usernames, U3a/U3b record pages, U6 empty states); the report lists every entry that no unit owns (rules 3-6 included) so U7 can be scoped; the sweep fails on any finding not in the file and on any listed entry that no longer occurs (so the file only shrinks).
4. Unit tests for each rule with a good and a bad page.

## Rules
Edits `packages/tl-tui/src/tl_tui/layout.py` (add only) and `packages/tl-tui/tests/`. No screen or builder text changes (that is P2-UX1).

Demo clause 6 is appended to `dev/demos/P2-TOOLS.sh` (T1 owns the file).

## Gate
`just check`; `just gate packages/tl-tui/tests`. Report `docs/reports/P2-TOOLS/T6.md` at most 15 lines: findings count per rule from the sweep. Subject `P2-TOOLS-T6:`.
