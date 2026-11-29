# P2-UX1-U1 · People by name
kind: piece · review: full + security · branch `p2/ux1-u1-people` · worktree `/home/user/wt/ux/u1` · base `p2/ux1`
Process: `docs/build-spec/process-v3.md` section 2. Read `.claude/skills/tui-layout/SKILL.md` ("Values in the reader's words").

## Goal
No plain-mode screen shows `user:mreyes` or a bare username. Today `tl_tui.display.actor_label` returns the text after `user:`; `Labels` has no people map. HELD until owner Q1 (name source) is answered: the only read of people today is `GET /admin/accounts` (guard `admin.accounts.list`), so a viewer without it gets `someone` everywhere under option A.
Demo clause 1.

## Build
1. `Labels.people: Mapping[str, str]` (actor id to display name) in `packages/tl-tui/src/tl_tui/display.py`; loaded once per screen by `labels_load.py` from the reads the viewer already
   has (the source chosen in Q1; option A: `client.list_accounts()` as `_read_labels` already does for services). `actor_label(labels, actor)`: service by label; user by `people` name; unknown user `someone`; technical mode returns the id.
2. `display.find_technical(text, labels)` ALREADY EXISTS (display.py, `TECHNICAL_PATTERNS`); extend it only to flag a raw `user:<name>` token and, when `labels.people` is given, a lone account name that is a key of `people`. T6's sweep calls it. Do not add a second function.
3. Fix every `*_text.py` caller that passes `Labels()` (empty) to `actor_label` (e.g. `weekly_text.py`: 5 sites) so it receives the screen's labels; thread `labels` through the builder signatures with a default so other callers still work.
4. Tests: unit tests for `actor_label` (user, service, unknown, technical), a sweep over text builders using fixtures with people, and removal of the matching `lint_known.txt` entries.

## Rules
Confidentiality: the people map only holds names from reads the viewer is allowed; never add a new read that lists users the viewer cannot see. A person the viewer cannot resolve shows `someone`, exactly as one who does not exist (hidden looks like missing); a test with a restricted viewer pins the text. No schema, API or command change. No edit of `confidentiality.py`. Consequential pins (rule 12) are updated and listed, with a technical-mode counterpart.

## Gate
`just check`; `just gate-changed`. Demo clause 1 appends to `dev/demos/P2-UX1.sh`; U1 creates that file's skeleton (clause runner, wall time, `PASS clause N`); if Q1 is still open at dispatch, U2 creates it and U1 appends. Report `docs/reports/P2-UX1/U1.md` at most 15 lines. Subject `P2-UX1-U1:`.
