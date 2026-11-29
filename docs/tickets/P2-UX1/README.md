# P2-UX1: screen fixes from the owner's walkthrough (people, feedback, one record page, forms, small terminals)

Status: planned 2026-11-29 (round 2; plan check answered). Wave 1 (U2, U6, and U1 once Q1 is answered) needs only the layout lint T6 and starts in P2-TOOLS wave 3's free slots; later waves use the faster gate after P2-TOOLS DONE.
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
3 U3a/U3b: open each of the five record screens: same breadcrumb, same key bar, F5 reloads, Esc goes back, actions equal `allowed_actions`.
4 U4: in a form, edit, `Ctrl+S` saves a draft, `Esc` asks `Save draft, discard, or keep editing`, `t` in a date field enters today.
5 U5: every log and record screen renders at 80x24 without clipping; the panel folds with one key; the filter is one line.
6 U6: the three empty states show their text. 7 Wave: `layout.lint` sweep (T6) has an empty `lint_known.txt` (every entry is owned by U1, U3a/U3b, U6 or U7).
U1 creates the skeleton of `dev/demos/P2-UX1.sh` (U2 if Q1 is open at dispatch); every other unit appends its clause.

## Units
Tier B = builder piece, C = cheapest tier. Specs in `v3/`.

| Wave | Unit | What | Tier | Review | Sec rows |
|---|---|---|---|---|---|
| 1 | U2 busy | busy/done helper, one command per screen, commands off the UI thread in `LogScreen` | B | full | - |
| 1 | U6 empty | three empty-state texts | C | lite | empty hidden looks like empty missing |
| 1 | U1 people | `Labels.people`, `actor_label`; HELD until Q1 | B | full + security | names only from the chosen source; restricted viewer sees `someone` like a missing person |
| 2 | U3a record | `widgets/record_page.py` base, punch and permit on it, five-reader walk harness | B | full + security | actions come from `allowed_actions`; hidden record = missing |
| 2 | U4 forms | form runner Ctrl+S draft, Esc, date shortcuts | B | full | - |
| 2 | U3b record | inspection, IWP and requisition on the base (after U3a merges) | B | full + security (short) | same rows, three screens |
| 3 | U5 small | 80x24, foldable panel, one-line filter | B | full | - |
| 3 | U7 lint leftovers | only if the T6 report has `lint_known.txt` entries no unit owns (rules 3-6) | B | full | - |

## Order and seams
Wave 1: U2, U6 (+ U1 when Q1 is answered); U1 owns `display.py` and `labels_load.py`; U2 owns `widgets/busy.py` and `log_screen.py`; U6 touches only the text builders named in its spec.
Wave 2: U3a first (uses U2's helper, U1's labels if merged); U4 in parallel (form runner only; shares only `keymap.py` with U3: U3a adds record keys, U4 form keys, merge U3a then U4); U3b after U3a merges.
Wave 3: U5 after U2, U3a and U3b (it edits `log_screen.py` after U2 and every record screen after U3); U7 if needed. One merge at a time in `log_screen.py`: U2, then U5.
Each unit keeps `layout.lint` (T6) green and may shrink `lint_known.txt`; U1 removes the username entries, U3a/U3b the record-page ones, U6 the empty-state ones. T6's report assigns every entry; the supervisor scopes U7 for the rest.
`display.find_technical` already exists; T6 and U1 reuse it (U1 only extends it).
Whole suite and demo at DONE through the T1 gate.

## Security review
One fresh security review for the wave at DONE, scoped to the Sec rows, commit range `<p2/ux1 base>..<p2/ux1 head>`. U3a/U3b: the record page builds action buttons from `allowed_actions` (access-worded: approve, release, verify, accept). Reviewer proves the page never shows an action `allowed_actions` omits, never hides one it returns, and a hidden record answers exactly as a missing one on all five screens (five-reader walk, pattern `tests/confidentiality/`). U1: names come only from the source the owner chose (Q1); a restricted viewer's unresolved person reads as `someone`, the same as a person who does not exist; the reviewer checks no new read lists users the viewer cannot see. No unit changes `confidentiality.py`, routes or schema (unless Q1 option B/C is chosen: then U1 becomes a builder piece with an APPROVALS line first).

## Plan check
Planner-tier check of round 1, answered in round 2 (findings numbered as in the P2-TOOLS README, which answers F1-F10, F12 (TOOLS part), F16, F17).

- F11 HI U1: the only read of people is `GET /admin/accounts` (guard `admin.accounts.list`), so restricted viewers see `someone` everywhere; `find_technical` already exists. fixed: U1 is HELD until owner Q1 (three options below); U1 gets `full + security` and a restricted-viewer test pinning `someone`; U1 build 2 extends the existing `find_technical` instead of adding one.
- F12 MD seams: T6 duplicated `find_technical`; `P2-UX1.sh` created by parallel units. fixed: U1 owns the skeleton (U2 if Q1 is open at dispatch), others append; U1 build 2.
- F13 HI U3 (base plus five screens, 1,812 lines) exceeds one sitting. fixed: split into U3a (base, punch, permit; builder, security) and U3b (inspection, IWP, requisition after U3a merges; builder, short security); U3a's walk harness takes three more rows; units table, specs `v3/U3a-record.md`, `v3/U3b-record.md`.
- F14 MD U2 worker thread on the embedded SQLite client: two actions at once give `database is locked`. fixed: one command per screen (a second action shows `Still working` and does nothing); tests assert event order with a blocking fake, not 100 ms; U2 build 1 and 3.
- F15 MD clause 7 needs an empty `lint_known.txt`; T6 maps only U1/U3/U6, rules 3-6 unowned. fixed: T6's report assigns every entry; conditional U7 added for the unowned ones; clause 7 reads "every entry owned".
- F16 MD no wave security range; U1 Sec row without review. fixed: range stated in Security review; U1 is `full + security`.
- F17 LO T6 tier: waived, no change (builder stays).
