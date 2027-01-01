# P2-READY STATE  r=1 base=b78c5ab05 C=C0 ck=- gate=n/a wt=/home/user/wt/site-ready-plan

## BOARD
S2 p todo f - feed cards
S3 p todo f - free text rules
S5 p todo f - impact counts travelers
S6 p todo f - calibration; part B waits Q2
T2 t todo f - done on, every step
T3 t todo f - null character 422
S4 p todo f - after T2 merged
S1 p blk f - waits G1; spec next round
T1 t blk f - after S1
T4 t todo f - last: demo, runbooks, DEFERRED

## DEC
D1 2027-01-01 feed counted per reader at read, no schema change; README Decisions
D2 2027-01-01 the shown state goes in `status` of every read, no second field (plan check F1, default Q1); README
D5 2027-01-01 plan check: all 15 accepted; README Plan check
D3 2027-01-01 classify permits.kinds row already gone; README
D4 2027-01-01 pickers, offline draft, person names stay deferred; README

## SEC
(none yet; Sec1..Sec6 in README)

## OPEN
G1 shown_states hook needs owner raised S1
Q1-Q6 README owner questions need owner; Q2 holds S6 part B

## NEXT
1. Send owner the gate block.
2. Dispatch wave 1: S2, S3, T2+T3; then S5, S6.
3. After T2 merge: S4. After G1: write S1 spec, dispatch.
4. After S1: T1, then T4, then security review and full gate.

## REFS
README.md (faults, gate block, Sec, demo); specs beside it. Worktree per spec under /home/user/wt/ready-*.

## TRAPS
Nothing was run in round 1. test_web_record_step.py pins "Done on only with photos": T2 changes that pin.
