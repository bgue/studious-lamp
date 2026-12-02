# P2-UX1-U1a · People by name: labels and call sites
kind: piece · review: full · branch `p2/ux1-u1a-labels` · worktree `/home/user/wt/ux/u1a` · base `p2/ux1`
Process: `docs/build-spec/process-v3.md` section 2. Read `.claude/skills/tui-layout/SKILL.md` ("Values in the reader's words"). U1b (wave 3) adds the setting and the members read; U1a works with whatever source exists today.

## Goal
No plain-mode screen shows `user:mreyes` or a bare username. Owner decisions (default yes, Q1 and Q2 below): the signed-in person always sees their own name; an author of a record the viewer can read shows by name. Demo clause 1; U1a creates the skeleton of `dev/demos/P2-UX1.sh`.

## Build
1. `Labels.people: Mapping[str, str]` (actor id to name) in `display.py`; `actor_label` (`display.py:177`): service by label; user by `people`; the signed-in person by their own name from the session; any other unresolved user `someone`; technical mode returns the id.
2. `labels_load.py` fills `people` from the reads the viewer already has (`client.list_accounts()` when allowed); one function `Labels.with_people(...)` is the seam U1b feeds.
3. Extend the existing `display.find_technical` (do not add a second) to flag a raw `user:<name>` token and a lone key of `people`.
4. Thread labels through the 61 call sites of `actor_label` (11 pass an empty `Labels()`, e.g. `weekly_text.py`, 5 sites), including `thread_text.py:28`, `feed_pane.py:60`, `header.py:38`; builder signatures take labels with a default.
5. Tests: `actor_label` (user, self, service, unknown, technical); a sweep over text builders with people fixtures; remove the matching `lint_known.txt` entries; consequential pins updated with a technical-mode counterpart (rule 12).

## Notes
- Labels are cached per client for 20 s (`labels_load.py:80-113`): confirm the client is per signed-in person; call `forget_labels` on sign-in (U1b also calls it on a setting change).
- The log filter searches cell text: an unresolved person must not be findable by username (test: filter `mreyes` as a restricted viewer finds nothing). `m` Mine compares ids, not names: unchanged.
- Under a restricted source, admins, ex-members and services outside the project read `someone`; "Approved by someone" may alarm site users (owner knows, Q1).

## Rules
No new read, schema, API or command change; no edit of `confidentiality.py`. An unresolved person reads `someone`, exactly like one who does not exist.

## Gate
`just check`; `just gate-changed`. Report `docs/reports/P2-UX1/U1a.md` at most 15 lines. Subject `P2-UX1-U1a:`.
