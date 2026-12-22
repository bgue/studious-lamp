# P2-KIT STATE  r=0 base=b83268443 C=C0 ck=- gate=- wt=/home/user/wt/kit
## BOARD
S1 p mrg f cbf702bc0 compiler, wave 1, fourth
S2 p mrg f 3f88b5057 projector, wave 1
S3 p mrg f a77911e4e engine, wave 1
S4 p mrg f 58a48d892 reads, wave 1
S5 p mrg f 7382e21d2 api and clients, wave 2
S6 p disp f - cli and mcp, wave 2, fourth
S7 p mrg f 95e947c37 presentation, wave 2
S8 p disp f - scaffold port, wave 2
S9 p disp f - terminal, wave 3
S10 p mrg f 612aa4874 web, wave 3, on p2/kit-c3
S11 p mrg f 5418e4bad author's kit, wave 3, on p2/kit-c3
S12 p disp f - derived pins, cut at kit-s11 5418e4bad
K1 p mrg f e00dcc5ff register needs: reference filter, export mode and word, verbs in a module group; on p2/kit-c3
## OPEN
Q1 owner reviews of KIT-1 to KIT-5 pending (FANOUT Human gates)
Q2 security review, Sec-1: a reference to a readable record of another project shows its key and title, as the old scaffold views do; keep or cut
Q3 S8 budget: `hooks.py` is 211 of the 350 lines of E3
Q5 S9: every terminal log (`widgets/log_screen.py`) may keep a paint made before the table measured its columns, so cells are cut to the heading width; seen in tests only, cause inferred. Own ticket: reproduce first
Q6 scaffold events make feed cards though `events.yaml` says "a scaffold makes no feed card" (`feed_policy: none` counts only for types in `POLICY_EVENT_TYPES`); the old module did the same. Owner: silence them, or correct the text
## DEC
D11 2026-12-22 S9 and S11 were cut from p2/kit plus the reviewed, not yet gated S5, S6 and S8, so wave 3 does not wait for the test slots. The combined tree showed one clash (S6 `show` against `RecordIR.sections`), fixed on that base; it comes to p2/kit with the S6 merge
D12 2026-12-22 S9: a child line starts with the declared Number column and shows the stored result word (`fail`, `pass`); the register export is the old twelve columns, then the kit's own four. The old screen tests say so now
D13 2026-12-22 the log panel shows every child row (terminal and web): the declared order is oldest first, so a cut panel hid the latest inspection
D14 2026-12-22 checkpoint 2 runs on `p2/kit-c2` (`/home/user/wt/kit-c2`) = p2/kit + S6, S8, S9 (with its review fixes); green there is their gate, then p2/kit takes that tree
D15 2026-12-22 S11: `kit_tests(KIT, *cases)`, one case per acted record; names up to 20 characters (header docstring wrapped); the feed policy list is asked for only when an event declares `full` or `minimal`
D16 2026-12-22 K1 comes before the whole suite and the security review, so both cover its new access path; `p2/kit-c3` (`/home/user/wt/kit-c3`) holds S1 to S11 and is the base of K1; S12 and K1 merge there, then p2/kit takes it
D17 2026-12-22 K1: the reference filter names the hidden set once (`WITH ... AS MATERIALIZED`) and tests the record and the referenced id against it; two copies pass the 20,000-byte cap, a correlated test may run the set for each row. `export: cli | none` closes the file, not the paged list
## NEXT
1. checkpoint 2 green but for the owner's two baselines (OpenAPI, event schemas): approvals for S6, S8, S9
2. S12: full review, merge into p2/kit-c3
3. whole suite and security review (Sec-1 to Sec-8, K1's export gate and reference filter, Q2) on p2/kit-c3; then p2/kit takes that tree
## TRAPS
`just gate PATHS` runs one process whatever the slots: export `TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile"` for tl-api, tl-cli, tl-tui, tl-web paths. A background run dies at 2 h, waiting for a slot included.
compat check red on the base, owner-held. The container restarts when idle: gates run harness-tracked.
`tests/tools` never runs with `-n 2`: `dev/seed/demo_project/overlay.py` deletes and rebuilds `dev/data/demo-project-schema`, so two workers break each other (19 errors in S11's gate). The whole-suite gate runs it with one process.
