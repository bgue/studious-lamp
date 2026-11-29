# P2-UX1-U1 · People by name
kind: piece · review: full · branch `p2/ux1-u1-people` · worktree `/home/user/wt/ux/u1` · base `p2/ux1`
Process: `docs/build-spec/process-v3.md` section 2. Read `.claude/skills/tui-layout/SKILL.md` ("Values in the reader's words").

## Goal
No plain-mode screen shows `user:mreyes` or a bare username. Today `tl_tui.display.actor_label` returns the text after `user:`; `Labels` has no people map.
Demo clause 1.

## Build
1. `Labels.people: Mapping[str, str]` (actor id to display name) in `packages/tl-tui/src/tl_tui/display.py`; loaded once per screen by `labels_load.py` from the reads the viewer already
   has (account list or directory read the app uses; Q1). `actor_label(labels, actor)`: service by label; user by `people` name; unknown user `someone`; technical mode returns the id.
2. `find_technical(text) -> list[str]` (display.py): flags bare usernames and raw `user:`/`svc:` ids in plain text; used by the T6 sweep and a new tests pair. Rule: a token `user:<name>` or a lone
   lowercase account name that appears in `people` keys.
3. Fix every `*_text.py` caller that passes `Labels()` (empty) to `actor_label` (e.g. `weekly_text.py`: 5 sites) so it receives the screen's labels; thread `labels` through the builder signatures with a default so other callers still work.
4. Tests: unit tests for `actor_label` (user, service, unknown, technical), a sweep over text builders using fixtures with people, and removal of the matching `lint_known.txt` entries.

## Rules
Confidentiality: the people map only holds names from reads the viewer is allowed; never add a new read that lists users the viewer cannot see. No schema, API or command change. No edit of `confidentiality.py`. Consequential pins (rule 12) are updated and listed, with a technical-mode counterpart.

## Gate
`just check`; `just gate-changed`. Report `docs/reports/P2-UX1/U1.md` at most 15 lines. Subject `P2-UX1-U1:`.
