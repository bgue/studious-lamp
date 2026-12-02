# P2-UX1: screen fixes from the owner's walkthrough (people, feedback, one record page, forms, small terminals)

Status: re-planned 2026-11-30 (round 3, after a guidance pass: `GUIDANCE-2026-11-30.md`; spec defects 1-8 fixed, units restructured). Waves are joint steps with P2-TOOLS (see Order); they need only the layout lint T6.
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
3 U3a/U3b (H1 first): open each of the five record screens: same breadcrumb, same key bar, F5 reloads, Esc goes back, actions equal what the server offers (hooks for permit and inspection).
4 U4: in a form, edit, `Ctrl+S` saves a draft, `Esc` asks `Save draft, discard, or keep editing`, `t` in a date field enters today, `y` yesterday.
5 U5: every log and record screen renders at 80x24 without clipping; the panel folds with one key; the filter is one line.
6 U6: the four empty states show their text. 7 Wave: `layout.lint` sweep (T6) has an empty `lint_known.txt` (every entry is owned by U1a, U3a/U3b, U4, U6, U7a or U7b).
U1a creates the skeleton of `dev/demos/P2-UX1.sh`; every other unit appends its clause.

## Units
Tier B = builder piece, C = cheapest tier. Specs in `v3/`. Step = joint step with P2-TOOLS (README there).

| Step | Unit | What | Tier | Review | Sec rows |
|---|---|---|---|---|---|
| 1 | H1 hooks | action hooks for `permits.Permit` and `quality.Inspection` (D5), parity test | B | full + security, APPROVALS | offers never wider than the guards; hidden = missing |
| 2 | U2 busy | busy/done helper, single flight per app, commands off the UI thread; owns `log_screen.py` | B | full | - |
| 2 | U1a labels | `Labels.people`, `actor_label`, 61 call sites, demo skeleton | B | full | restricted viewer reads `someone` |
| 2 | U6 empty | four empty states through one `empty_text` (merges after U2) | B | full | empty hidden = empty missing |
| 3 | U3a record | `RecordPage` base, punch and permit, five-reader walk harness | B | full + security | offers only; hidden = missing |
| 3 | U4 forms | form runner draft, Esc, dates (`y` = yesterday) | B | full | - |
| 3 | U1b members | setting `ui.people_source` + project-members read on API, client, MCP | B | full + security, APPROVALS | no new read lists users the viewer cannot see; agents denied by default |
| 4 | U3b record | inspection, IWP, requisition on the base | B | full + security (short) | same rows |
| 4 | U7a collapse | shared collapse of all-dash sections + missing-value helper | B | full | hidden page = missing page |
| 4 | U7b builders | per-builder lint fixes; `lint_known.txt` ends empty | B | full | - |
| 5 | U5 small | 80x24, fold by height, one-line filter, rebind `p` | B | full | - |
| later | U1c authors | names of authors of readable records outside the project; only if U1b says it is small enough | B | full + security | scoped from the U1b report |

## Order and seams
Joint order (from the guidance; 3 builders, 2 heavy runs, never two whole suites at once):
1. Step 1: T3 and T5 build (P2-TOOLS), H1 in the third slot. T3 merges alone, then T5; H1 merges when green.
2. Step 2: T2, U2, U1a in parallel; U6 takes the first free slot. Merge U2, then U6's `log_screen.py` part, then U1a.
3. Step 3: U3a, U4, U1b in parallel. Merge U3a, then U4 (`keymap.py`), then U1b.
4. Step 4: U3b, U7a, U7b (U7b after U7a). 5. Step 5: U5 last, alone in `log_screen.py` and the record base; then the wave security review and one whole suite.
Seams: U1a owns `display.py` and `labels_load.py` until it merges, U1b edits them after; U2 owns `widgets/busy.py` and `log_screen.py`; U3a adds record keys to `keymap.py`, U4 form keys (merge U3a then U4); U7a owns `details/__init__.py` and `layout.py` render.
Each unit keeps `layout.lint` (T6) green and may shrink `lint_known.txt`; T6's report assigns every entry; U7a and U7b take what no one else owns. `display.find_technical` already exists: U1a extends it.
Whole suite and demo at DONE through the T1 gate.

## Security review
One fresh security review for the wave at DONE, scoped to the Sec rows, commit range `<p2/ux1 base>..<p2/ux1 head>`. H1, U3a, U3b: the record page builds action buttons from the server's offers (`allowed_actions`; hooks for permit and inspection from H1; access-worded: approve, release, verify, accept). Reviewer proves the page never shows an action the server omits, never hides one it returns, and a hidden record answers exactly as a missing one on all five screens (five-reader walk, pattern `tests/confidentiality/`). U1a, U1b: names come only from the source the setting chooses (D3); a restricted viewer's unresolved person reads as `someone`, the same as a person who does not exist; the reviewer checks no new read lists users the viewer cannot see. No unit changes `confidentiality.py`, routes or schema (except H1 and U1b, builder pieces that add hooks and a read, each with an APPROVALS line first).

## Plan check
Planner-tier check of round 1, answered in round 2 (findings numbered as in the P2-TOOLS README, which answers F1-F10, F12 (TOOLS part), F16, F17).

- F11 HI U1: the only read of people is `GET /admin/accounts` (guard `admin.accounts.list`), so restricted viewers see `someone` everywhere; `find_technical` already exists. fixed: U1 is HELD until owner Q1 (three options below); U1 gets `full + security` and a restricted-viewer test pinning `someone`; U1 build 2 extends the existing `find_technical` instead of adding one.
- F12 MD seams: T6 duplicated `find_technical`; `P2-UX1.sh` created by parallel units. fixed: U1 owns the skeleton (U2 if Q1 is open at dispatch), others append; U1 build 2.
- F13 HI U3 (base plus five screens, 1,812 lines) exceeds one sitting. fixed: split into U3a (base, punch, permit; builder, security) and U3b (inspection, IWP, requisition after U3a merges; builder, short security); U3a's walk harness takes three more rows; units table, specs `v3/U3a-record.md`, `v3/U3b-record.md`.
- F14 MD U2 worker thread on the embedded SQLite client: two actions at once give `database is locked`. fixed: one command per screen (a second action shows `Still working` and does nothing); tests assert event order with a blocking fake, not 100 ms; U2 build 1 and 3.
- F15 MD clause 7 needs an empty `lint_known.txt`; T6 maps only U1/U3/U6, rules 3-6 unowned. fixed: T6's report assigns every entry; conditional U7 added for the unowned ones; clause 7 reads "every entry owned".
- F16 MD no wave security range; U1 Sec row without review. fixed: range stated in Security review; U1 is `full + security`.
- F17 LO T6 tier: waived, no change (builder stays).

## Round 3 (2026-11-30)
- Guidance defects fixed in specs: 1 hooks (H1, D5), 2 U1 split, B read, 3 U5 files, 4 `p` rebinding in U5, 5 `y` yesterday, 6 U6 create key, 7 and 8 in P2-TOOLS T2 and T3.
- Owner questions raised (plain English, with the recommended default): see STATE OPEN Q6-Q9.
