# P2-UX1-U4 · Form runner: draft save, Esc asks, date shortcuts
kind: piece · review: full · branch `p2/ux1-u4-forms` · worktree `/home/user/wt/ux/u4` · base `p2/ux1`
Process: `docs/build-spec/process-v3.md` section 2. Files: the runner screen, `form_runner_text.py`, `widgets/form_fields.py`, `forms.py`, `keymap.py`. Commands exist (`SaveFormDraft`, `DiscardFormDraft`). Demo clause 4.

## Goal
A person filling a form never loses work by accident. U4 also owns the two `form_runner_text` lint rows and intake (3 of the 48 unowned entries).

## Build
1. `Ctrl+S` saves a server draft; status `Draft saved <time>` through U2's helper. After the FIRST save set `self.draft` to the returned row, else Send creates a second submission (`forms_log.py:443-446`) and the next save fails on `expected_version`.
2. `Esc`: dirty (including typed-not-entered text) asks `Save draft, discard, or keep editing?` (`s`, `d`, `k`); clean leaves at once (today `Esc` dismisses at once, `forms_log.py:454`). `leave_choice(dirty)` is pure. A second `Esc` never discards.
3. Date shortcuts, typed text parsed on Enter (the runner asks one question per screen with one input, `forms_log.py:287-312`, so no key collisions): `t` today, `y` YESTERDAY (owner D4), `+N` days, `mon`..`sun` the next such weekday; `mon` typed on a Monday means next week. Live echo in the status line (`fri -> 2026-12-04 (Fri)`). "Today" is the project time zone through an injected clock. Pure parser with a table test.
4. Key bar: `Enter answer  Up back  Ctrl+S save draft  Esc leave`. `Ctrl+S` is Post/Apply in `composer.py:76`, `setting_form.py:44`: no clash in the runner; keymap tests get new entries.
5. Tests: save twice then send = one submission, no draft left; Ctrl+S then resume shows answers; Esc branches; two weekdays across a month end; `mon` on a Monday.

## Rules
No change to forms commands, `tl_core/forms` or schema; a draft is visible only to its author; no new read.

## Gate
`just check`; `just gate-changed`. Report `docs/reports/P2-UX1/U4.md` at most 15 lines. Subject `P2-UX1-U4:`.
