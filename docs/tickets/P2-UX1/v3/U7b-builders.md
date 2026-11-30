# P2-UX1-U7b · Per-builder layout fixes
kind: piece · review: full · branch `p2/ux1-u7b-builders` · worktree `/home/user/wt/ux/u7b` · base `p2/ux1` (U7a merged)
Process: `docs/build-spec/process-v3.md` section 2. Read `.claude/skills/tui-layout/SKILL.md`. The list is what remains in `packages/tl-tui/tests/lint_known.txt` after U7a, minus what U1a, U3a, U3b, U4 and U6 removed.

## Goal
`lint_known.txt` is empty (demo clause 7): every remaining row is fixed in its builder, one commit per builder.

## Build
1. identity/state line on blank data (8 rows): the identity line never reads as empty; a missing value gets the helper's word.
2. repeated values (4 rows): show the value once.
3. colour-only states (2 rows: the evidence node and the package): add the state word beside the colour.
4. Each fix deletes its `lint_known.txt` rows; the file ends empty and the sweep has no allowance.
5. Walk row: a hidden record's page equals a missing one for every builder touched that renders a record.

## Notes
Group by builder file; keep each diff small. Snapshot churn listed (rule 12). If U1a/U3/U4/U6 have not cleared a row they own, report it, do not take it.

## Rules
No new read; no change to data. Wording through `messages.py`.

## Gate
`just check`; `just gate packages/tl-tui/tests`. Report `docs/reports/P2-UX1/U7b.md` at most 12 lines. Subject `P2-UX1-U7b:`.
