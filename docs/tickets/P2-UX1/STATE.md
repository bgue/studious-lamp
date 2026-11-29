# P2-UX1 STATE  r=2 base=9e5473c3 C=C0 ck=- gate=n/a wt=/home/user/wt/tools-plan
Plan: README.md (plan check answered). Specs: v3/U1..U6 (U3 split into U3a, U3b). Integration branch p2/ux1 from p2/tools; wave 1 needs only T6.
## BOARD  unit wave state review commit note
U2 1 todo f  - busy helper, one command per screen; owns demo skeleton if Q1 open
U6 1 todo l  - three empty states
U1 1 todo f+sec - HELD until Q1; owns demo skeleton once released
U3a 2 todo f+sec - record_page base, punch, permit, walk harness
U4 2 todo f  - form runner draft, Esc, dates
U3b 2 todo f+sec - three ports after U3a merges
U5 3 todo f  - after U2, U3a, U3b
U7 3 todo f  - only if T6 report leaves unowned lint entries
## DEC
D1 2026-11-29 owner "Proceed": tooling wave (P2-TOOLS) first, then these screen fixes
D2 2026-11-29 plan check: U3 split into U3a/U3b (F13); U2 one command per screen (F14); U7 conditional (F15)
D3 2026-11-29 owner: Q1 name source is CONFIGURABLE (a setting choosing A admin list / B project members' names / C name on each readable record), default B; U1 builds the setting and B, security review + APPROVALS; A and C behind the setting, C may be a later unit if large (U1 says)
D4 2026-11-29 owner "All good": Q2 empty texts yes; Q3 `p` folds panel, `/` one-line filter yes; Q4 date shortcuts `t` today, `y` yesterday (as put to the owner), `+N`, `mon`..`sun` yes
## SEC
(none yet; U3a, U3b and U1 rows in README; one wave review at DONE, range p2/ux1 base..head)
## OPEN
Q5 Branch p2/ux1 is cut from p2/tools once the layout lint (T6) is merged. needs orch
## NEXT
1. when P2-TOOLS wave 3 has free slots (T6 merged): cut p2/ux1; dispatch U2, U6 (U1 once Q1 answered)
2. merge U2, U6, U1; wave 2: U3a and U4; merge U3a, U4; U3b after U3a
3. wave 3: U5 (+ U7 if the T6 report lists unowned entries); wave security review; DONE: whole suite, demo, report from STATE
## REFS
Layout lint `tl_tui.layout.lint` (T6); fixtures `packages/tl-tui/tests/fixtures/lint.py`; known defects `packages/tl-tui/tests/lint_known.txt`; existing `display.find_technical`; people read today `GET /admin/accounts`.
## TRAPS
same box limits as P2-TOOLS: 3 heavy agents, 2 heavy runs; tour needs the wait
