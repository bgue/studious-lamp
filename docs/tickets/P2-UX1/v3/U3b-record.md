# P2-UX1-U3b · Inspection, IWP and requisition screens on the record page
kind: piece · review: full + security (short: the three screens) · branch `p2/ux1-u3b-record` · worktree `/home/user/wt/ux/u3b` · base `p2/ux1` (U3a merged; U1 if Q1 answered)
Process: `docs/build-spec/process-v3.md` section 2. Read `.claude/skills/tui-layout/SKILL.md`, `widgets/record_screen.py`, `record_view.py`, `widgets/record_page.py` (U3a), and the three screens `inspection_log.py`, `iwp_register.py`, `requisition_register.py` with their `*_text.py` builders.

## Goal
Inspection, IWP and requisition records move onto the U3a base so all five look and behave the same. Demo clause 3 (all five).

## Build
1. Do not change `record_page.py` beyond what a screen needs (list it in the report). Move inspection, IWP and requisition onto it, one at a time, committing and pushing after each green step. Keep each screen's existing keys; map them into the shared key bar; no screen loses a capability.
2. Subclass hooks as U3a defined them.
3. Actions: shown exactly those `allowed_actions` returns for this viewer and record state; an action the user cannot take is absent (not greyed with a reason that leaks a hidden fact). Access-worded actions (approve, release, verify, accept) keep their current command calls and confirmation texts unchanged.
4. Tests: per screen a pilot test (breadcrumb, action bar equals `allowed_actions`, F5, Esc); three rows added to the U3a five-reader walk (the walk then covers all five screens) (a hidden record opens as the same not-found text as a missing key); `layout.lint` sweep green with the record entries removed from `lint_known.txt`.

## Rules
Do not change commands, `allowed_actions` or client signatures. No new dependency. A pin outside Allowed paths that breaks only because the screen shows what this unit intends is updated and listed (rule 12). Wording through `messages.py`.

## Gate
`just check`; `just gate-changed`; `TL_DEMO_BACKENDS=sqlite just demo P2-UX1` for clause 3. Security review in the unit: only the actions and walk rows in the README. Report `docs/reports/P2-UX1/U3b.md` at most 15 lines. Subject `P2-UX1-U3b:`.
