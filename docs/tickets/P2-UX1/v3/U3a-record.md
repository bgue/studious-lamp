# P2-UX1-U3a · One record-page base, punch and permit screens
kind: piece · review: full + security · branch `p2/ux1-u3a-record` · worktree `/home/user/wt/ux/u3a` · base `p2/ux1` (U1, U2 merged)
Process: `docs/build-spec/process-v3.md` section 2. Read `.claude/skills/tui-layout/SKILL.md`, `widgets/record_screen.py`, `record_view.py`, and the two screens `punch_log.py`, `permit_log.py` with their `*_text.py` builders (the other three are U3b).

## Goal
The base class plus punch and permit on it. The five Phase 2 record screens (1,812 lines with the base) are too much for one sitting, so U3b ports inspection, IWP and requisition after this merges. Demo clause 3 (punch and permit).

## Build
1. `packages/tl-tui/src/tl_tui/widgets/record_page.py`: `RecordPage(Screen)`: breadcrumb line (Project > Log > Record number), body is a `layout.Page` (rendered from a `page()` the subclass provides, identity line first), an
   action bar built from the record's `allowed_actions` (never a hand-written list), a key bar (`keymap.py`), status line (U2 `run_command`), `F5` reload, `Esc` back. Subclasses give: `load()`, `page()`, and a
   map action-name to command call. Pure bits (breadcrumb text, action-bar text) Textual-free with unit tests.
2. Move punch, then permit, onto it, committing and pushing after each green step. Keep each screen's existing keys; map them into the shared key bar; no screen loses a capability.
3. Actions: shown exactly those `allowed_actions` returns for this viewer and record state; an action the user cannot take is absent (not greyed with a reason that leaks a hidden fact). Access-worded actions (approve, release, verify, accept) keep their current command calls and confirmation texts unchanged.
4. Tests: per screen a pilot test (breadcrumb, action bar equals `allowed_actions`, F5, Esc); a five-reader walk parametrised over the screens ported so far (a hidden record opens as the same not-found text as a missing key), written so U3b adds three rows without editing the harness; `layout.lint` sweep green with the record entries removed from `lint_known.txt`.

## Rules
Do not change commands, `allowed_actions` or client signatures. No new dependency. A pin outside Allowed paths that breaks only because the screen shows what this unit intends is updated and listed (rule 12). Wording through `messages.py`.

## Gate
`just check`; `just gate-changed`; `TL_DEMO_BACKENDS=sqlite just demo P2-UX1` for clauses 1-3. Security review in the unit: only the actions and walk rows in the README. Report `docs/reports/P2-UX1/U3a.md` at most 15 lines. Subject `P2-UX1-U3a:`.
