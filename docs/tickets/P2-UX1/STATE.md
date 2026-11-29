# P2-UX1 STATE  r=1 base=9e5473c3 C=C0 ck=- gate=n/a wt=/home/user/wt/tools-plan
Plan: README.md. Specs: v3/U1..U6. Starts after P2-TOOLS DONE; integration branch p2/ux1 from p2/tools.
## BOARD  unit wave state review commit note
U1 1 todo f  - people by name
U2 1 todo f  - busy helper, LogScreen
U6 1 todo l  - three empty states
U3 2 todo f+sec - record_page base, five screens
U4 2 todo f  - form runner draft, Esc, dates
U5 3 todo f  - after U2 and U3
## DEC
D1 2026-11-29 owner "Proceed": tooling wave (P2-TOOLS) first, then these screen fixes
## SEC
(none yet; U3 and U1 rows in README)
## OPEN
Q1 U1 name source: default only names the viewer's reads already return; an unknown person shows `someone`, the id only in technical mode | needs owner
Q2 U6 which three empty states: default log with no records, filter matching nothing, a record tab with no files or links | needs owner
Q3 U5 fold key and filter: default `p` folds the panel; filter `/` opens one line, `Esc` clears | needs owner
Q4 U3 split: default one piece, builder pushes after each screen (punch, permit first); split into U3a/U3b only if the first report shows over 1,200 lines | needs orch
Q5 U4 date shortcuts: default `t` today, `y` tomorrow, `+N` days, `mon`..`sun` next weekday | needs owner
Q6 base: default p2/ux1 from p2/tools after DONE (needs T6 lint) | needs orch
## NEXT
1. plan check on both READMEs (PLANCHK)
2. after P2-TOOLS DONE: cut p2/ux1; dispatch U1, U2, U6
3. merge U1, U2, U6; dispatch U3, U4; merge U3 then U4
4. U5; DONE: whole suite, demo, report from STATE
## REFS
Layout lint `tl_tui.layout.lint` (T6); fixtures `packages/tl-tui/tests/fixtures/lint.py`; known defects `packages/tl-tui/tests/lint_known.txt`.
## TRAPS
same box limits as P2-TOOLS: 3 heavy agents, 2 heavy runs; tour needs the wait
