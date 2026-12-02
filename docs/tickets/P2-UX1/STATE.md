# P2-UX1 STATE  r=3 base=9e5473c3 C=C0 ck=- gate=n/a wt=/home/user/wt/tools-plan
Plan: README.md (plan check answered). Specs: v3/H1, U1a, U1b, U2, U3a, U3b, U4, U5, U6, U7a, U7b. Integration branch p2/ux1 from p2/tools; wave 1 needs only T6.
## BOARD  unit step state review commit note
H1 s1 todo f+sec - permit and inspection action hooks (D5); APPROVALS; before U3a
U2 s2 todo f  - busy helper, single flight per app; owns log_screen.py
U1a s2 todo f  - labels, 61 call sites, demo skeleton
U6 s2 todo f  - four empty states via empty_text; merges after U2
U3a s3 todo f+sec - RecordPage base, punch, permit; needs H1, U2
U4 s3 todo f  - form runner; y = yesterday
U1b s3 todo f+sec - setting + members read; APPROVALS; needs U1a
U3b s4 todo f+sec - inspection, IWP, requisition; needs U3a, H1
U7a s4 todo f  - collapse of all-dash sections; needs Q8
U7b s4 todo f  - per-builder lint rows; after U7a
U5 s5 todo f  - last; alone in log_screen.py
U1c later - authors of readable records; only if U1b says small
## DEC
D1 2026-11-29 owner "Proceed": tooling wave (P2-TOOLS) first, then these screen fixes
D2 2026-11-29 plan check: U3 split into U3a/U3b (F13); U2 one command per screen (F14); U7 conditional (F15)
D3 2026-11-29 owner: Q1 name source is CONFIGURABLE (a setting choosing A admin list / B project members' names / C name on each readable record), default B; U1 builds the setting and B, security review + APPROVALS; A and C behind the setting, C may be a later unit if large (U1 says)
D4 2026-11-29 owner "All good": Q2 empty texts yes; Q3 `p` folds panel, `/` one-line filter yes; Q4 date shortcuts `t` today, `y` yesterday (as put to the owner), `+N`, `mon`..`sun` yes
D5 2026-11-30 r3 guidance pass: H1 hooks chosen over per-screen offers() (server-checked, no state table that ignores the viewer; U3a/U3b consume); U1 split U1a/U1b; U3 base named RecordPage, distinct from RecordScreen; U6 full review; U7 -> U7a, U7b
D6 2026-11-30 owner "All defaults": Q6 yes (the signed-in person always sees their own name); Q7 yes (authors of a record the viewer can read show by name, even off the viewer's project: option C for authors, unit U1c); Q8 yes (an all-dash section collapses to one line); Q9 yes (permit and inspection screens offer only server-checked actions, H1; APPROVALS line)
D7 2026-11-30 owner (B1): U1c (authors of readable records shown by name off the viewer's project) is its own unit in the next wave; this wave ships project members' names plus own name; off-project authors read "someone" until then
## SEC
(none yet; U3a, U3b and U1 rows in README; one wave review at DONE, range p2/ux1 base..head)
## OPEN
W-F5 wave review LO: action hooks never see the asker, so permit Approve/Reject (requester), Revalidate/Hand back (non-holder), inspection Verify (recorder) are offered then refused with fixed texts; follow-up: viewer-aware ActionsHook (core interface, APPROVALS) next wave. needs owner

Q5 Branch p2/ux1 is cut from p2/tools (T6 merged: cut now). needs orch
## NEXT
1. cut p2/ux1 from p2/tools; step 1 with TOOLS: dispatch H1 (needs Q9 and APPROVALS before merge)
2. step 2: U2, U1a (+ U6 in a free slot; merge U2 then U6); Q6 before U1a merges
3. step 3: U3a, U4, U1b (Q7 before U1b merges); step 4: U3b, U7a (Q8), U7b; step 5: U5
4. wave security review at DONE; whole suite, demo, report from STATE
## REFS
Specs rewritten r3 with Notes (file:line). Layout lint `tl_tui.layout.lint` (T6); fixtures `packages/tl-tui/tests/fixtures/lint.py`; known defects `packages/tl-tui/tests/lint_known.txt`; existing `display.find_technical`; people read today `GET /admin/accounts`.
## TRAPS
same box limits as P2-TOOLS: 3 heavy agents, 2 heavy runs; tour needs the wait
