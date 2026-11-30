# P2-UX1-U3b · Inspection, IWP and requisition on the record page
kind: piece · review: full + security (short) · branch `p2/ux1-u3b-record` · worktree `/home/user/wt/ux/u3b` · base `p2/ux1` (U3a, H1 merged)
Process: `docs/build-spec/process-v3.md` section 2. Read `.claude/skills/tui-layout/SKILL.md`, `widgets/record_page.py` (U3a), `inspection_log.py`, `iwp_register.py`, `requisition_register.py` with their `*_text.py`. Demo clause 3 (all five).

## Goal
The three remaining records move onto the base so all five behave alike.

## Build
1. Change `record_page.py` only as a screen needs (list it in the report). One screen at a time, commit and push after each green step; each keeps its keys.
2. Inspection takes its actions from the H1 hook (`states_for`, `inspection_log.py:265`, is retired as a source). IWP and requisition offer NAVIGATION keys (`iwp_register.py:230-231`, `requisition_register.py:183`), not commands: use the base's support for plain keys beside offered actions; their commands come from `allowed_actions`.
3. Add three rows to the U3a five-reader walk (hidden equals missing, one not-found text, key bar equal).
4. Tests: pilot per screen; lint sweep green; the `lint_known` rows for these screens (inspection only, per T6) removed.

## Rules
As U3a: no change to commands, `allowed_actions`, client signatures; pins listed; wording through `messages.py`.

## Gate
`just check`; `just gate-changed`; demo clause 3. Report `docs/reports/P2-UX1/U3b.md` at most 15 lines. Subject `P2-UX1-U3b:`.
