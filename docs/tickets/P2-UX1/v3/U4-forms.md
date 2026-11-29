# P2-UX1-U4 · Form runner: draft save, Esc asks, date shortcuts
kind: piece · review: full · branch `p2/ux1-u4-forms` · worktree `/home/user/wt/ux/u4` · base `p2/ux1`
Process: `docs/build-spec/process-v3.md` section 2. Files: the runner screen and `form_runner_text.py`, `widgets/form_fields.py`, `forms.py`, `keymap.py`. Draft commands exist already (F2): `SaveFormDraft`, `DiscardFormDraft`.

## Goal
A person filling a form in the terminal never loses work by accident. Demo clause 4.

## Build
1. `Ctrl+S` saves a server-side draft through the existing client method (and edit forms keep their own save); the status shows `Draft saved <time local>` through U2's helper if merged, else a plain status line (check the base).
2. `Esc` with unsaved changes asks `Save draft, discard, or keep editing?` (`s`, `d`, `k`); no changes: leaves at once. Pure decision logic (`leave_choice(dirty)`) Textual-free with tests. The prompt never discards on a second `Esc`.
3. Date fields accept shortcuts (Q5): `t` today, `y` tomorrow, `+N` days, `mon`..`sun` next such weekday, shown back as `YYYY-MM-DD (Mon)` before commit. Parsing is a pure function in `form_runner_text.py` with a table test; "today" comes from an injected clock.
4. Tests: pilot tests for Ctrl+S then resume shows the answers; Esc prompt branches; date shortcuts for two weekdays across a month end.

## Rules
No change to the forms commands, rules (`tl_core/forms`) or schema. Keys added in `keymap.py` for forms only. Confidentiality: a draft is visible only to its author; do not add any read.

## Gate
`just check`; `just gate-changed`. Report `docs/reports/P2-UX1/U4.md` at most 15 lines. Subject `P2-UX1-U4:`.
