# P2-READY STATE  r=2 base=b78c5ab05 C=C0 ck=- gate=n/a wt=/home/user/wt/site-ready-plan

## BOARD
S2 p mrg f 2635146fa feed cards, per reader
S7 p mrg f e5bf07a10 links of hidden posts
S8 p mrg f bc8ec2fe9 first text of an edited post
S9 p mrg f 8a478a2b8 every cited sheet must stand
S3 p mrg f 43f577340 typed record ids refused
S5 p mrg f 5516987a2 impact report counts travelers
S6 p mrg f a19da43a9 part A calibration, part B who may restrict
T2 t mrg l - done on, every step
T3 t mrg f f7c2488f8 null character 422
S4 p mrg f 41cc61315 check page links; every recorder
S1 p mrg f e931d78aa shown state in general reads
T1 t mrg f acdc7775e terminal and CLI
T4 p mrg f a2192e415 demo, runbooks, DEFERRED
T5 p mrg f 9d7092952 null in a query; stored ids
S10 p pass f d6d20e523 card tags; waits for owner: one entry, twin_channels.py
S11 p mrg f a03778169 increment review F2 to F8
S12 p todo f - week outcome, proposals list, insp show, permit states
S13 p todo f - certificate asks every cited sheet

## DEC
D1 2027-01-01 feed counted per reader at read, no schema change; README Decisions
D2 2027-01-01 the shown state goes in `status` of every read, no second field (plan check F1, default Q1); README
D5 2027-01-01 plan check: all 15 accepted; README Plan check
D3 2027-01-01 classify permits.kinds row already gone; README
D4 2027-01-01 pickers, offline draft, person names stay deferred; README
D6 2027-01-01 S1: hook check in shown_state.py, modules.py gets G1 lines only; S1 spec
D7 2027-01-01 T4 is a builder piece (size); T4 spec

## SEC
S2: F1 HI F2 HI F3 MD F4 MD F5 LO fixed@88bf9708d; F6 LO owner row; F7 MD F8 LO open -> S7 (older faults)

## OPEN
(G1 approved by the owner 2027-01-01; Q1 to Q6 go on with the defaults)

## NEXT
1. Finish and merge S2, S3; then T2+T3, S5, S6 as slots free.
2. After T2 merge: S4. After S2, S3 merge: S1.
3. After S1: T1, then T4, then security review and full gate.

## REFS
README.md (faults, gate block, Sec, demo); specs beside it. Worktree per spec under /home/user/wt/ready-*.

## TRAPS
Nothing was run in round 1. test_web_record_step.py pins "Done on only with photos": T2 changes that pin.
