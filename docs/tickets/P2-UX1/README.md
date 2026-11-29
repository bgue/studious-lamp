# P2-UX1: screen fixes from the owner's walkthrough (people, feedback, one record page, forms, small terminals)

Status: planned 2026-11-29 (round 1; plan check requested). Runs AFTER P2-TOOLS DONE (the layout lint T6 and the faster gate are its tools).
Process: `docs/build-spec/process-v3.md`. Read before building any unit: `packages/tl-tui/README.md` ("Plain and technical display", "Log screens"),
`.claude/skills/tui-layout/SKILL.md`. Board: `STATE.md`. Branch `p2/ux1` cut from `p2/tools`; unit branches `p2/ux1-<id>-<slug>`,
worktrees `/home/user/wt/ux/<id>`.

## Objective
People read screens, not ids. After this wave every screen shows people by name, a command shows that it is working and then that it is done without
freezing the screen, the five Phase 2 record screens (punch, permit, inspection, IWP, requisition) are one layout with one set of keys, the form runner
saves drafts and asks before it throws work away, the app is usable at 80x24, and empty screens say what to do next.

## Demo (headless Textual pilot at 80x24 and 120x40; `dev/demos/P2-UX1.sh`, prints wall time, `PASS clause N` after a real check)
1 U1: a punch log and a permit record show `Maria Reyes`, never `user:mreyes`, in plain mode; technical mode (`Ctrl+T`) shows the id.
2 U2: run a slow command on a log; the status shows `Working...` within 100 ms while a keypress still scrolls, then `Done: <what>`.
3 U3: open each of the five record screens: same breadcrumb, same key bar, F5 reloads, Esc goes back, actions equal `allowed_actions`.
4 U4: in a form, edit, `Ctrl+S` saves a draft, `Esc` asks `Save draft, discard, or keep editing`, `t` in a date field enters today.
5 U5: every log and record screen renders at 80x24 without clipping; the panel folds with one key; the filter is one line.
6 U6: the three empty states show their text. 7 Wave: `layout.lint` sweep (T6) has an empty `lint_known.txt`.

## Units
Tier B = builder piece, C = cheapest tier. Specs in `v3/`.

| Wave | Unit | What | Tier | Review | Sec rows |
|---|---|---|---|---|---|
| 1 | U1 people | `Labels.people`, `actor_label`, `find_technical` flags bare usernames | B | full | names only from reads the viewer is already allowed |
| 1 | U2 busy | busy/done helper, commands off the UI thread in `LogScreen` | B | full | - |
| 1 | U6 empty | three empty-state texts | C | lite | empty hidden looks like empty missing |
| 2 | U3 record | `widgets/record_page.py` base, five record screens on it | B | full + security | actions come from `allowed_actions`, access-worded actions unchanged |
| 2 | U4 forms | form runner Ctrl+S draft, Esc asks, date shortcuts | B | full | - |
| 3 | U5 small | 80x24, foldable panel, one-line filter | B | full | - |

## Order and seams
Wave 1: U1, U2, U6 in parallel (3 slots); U1 owns `display.py` and `labels_load.py`; U2 owns the busy helper `widgets/busy.py` and `log_screen.py`; U6 touches only text builders named in its spec.
Wave 2: U3 (uses U2's helper and U1's labels) and U4 (form runner only; no shared file with U3 beyond `keymap.py`: U3 adds record keys, U4 adds form keys, merge U3 then U4).
Wave 3: U5 after U2 and U3 (it edits `log_screen.py` after U2 and every record screen after U3). One merge at a time in `log_screen.py`: U2, then U5.
Each unit must keep `layout.lint` (T6) green and may shrink `lint_known.txt`; U1 removes the username entries, U3 the record-page ones, U6 the empty-state ones.
Whole suite and demo at DONE through the T1 gate.

## Security review
U3 only: the record page builds action buttons from `allowed_actions` (access-worded: approve, release, verify, accept). Reviewer proves the page never shows an action `allowed_actions` omits, never hides one it returns, and a hidden record answers exactly as a missing one on all five screens (five-reader walk, pattern `tests/confidentiality/`). U1: names come only from lists the viewer's reads already return (OPEN Q1). No unit changes `confidentiality.py`, routes or schema.

## Plan check
Requested (`4 PLANCHK`) together with P2-TOOLS.
