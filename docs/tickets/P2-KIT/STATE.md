# P2-KIT STATE  r=1 base=b83268443 C=C4 ck=1 gate=owner-baselines wt=/home/user/wt/kit
## BOARD
S1 p mrg f cbf702bc0 compiler, wave 1, fourth
S2 p mrg f 3f88b5057 projector, wave 1
S3 p mrg f a77911e4e engine, wave 1
S4 p mrg f 58a48d892 reads, wave 1
S5 p mrg f 7382e21d2 api and clients, wave 2
S6 p mrg f dcae49d09 cli and mcp, wave 2, fourth
S7 p mrg f 95e947c37 presentation, wave 2
S8 p mrg f 2490ede05 scaffold port, wave 2
S9 p mrg f 7bea10576 terminal, wave 3
S10 p mrg f 612aa4874 web, wave 3, on p2/kit-c3
S11 p mrg f 5418e4bad author's kit, wave 3, on p2/kit-c3
S12 p mrg f e651233c6 lists that repeat the schema become checks; on p2/kit-c3
K1 p mrg f e00dcc5ff register needs: reference filter, export mode and word, verbs in a module group; on p2/kit-c3
S13 p mrg f d08a16adf fixes of the security review; on p2/kit-c3
LM1 p mrg f a138fabc8 a log reads again after an outage
LM2 p mrg f 13bc2f3d9 connection states shown in order
## SEC
review of b83268443..538a802ba: HI 0, MD 4, LO 7; scaffold leaks nothing new
F1 MD fixed@d08a16adf a child list shows rows of a register its reader is refused
F2 MD fixed@d08a16adf a hiding column no event fills leaves the record open, and the suite writes the column itself
F3 MD fixed@d08a16adf a child with its own class is told by its parent's history
F4 MD fixed@d08a16adf the text promises more than `view_word` and `agent_read` hold
F5 F7 F8 F9 F10 LO fixed@d08a16adf
F6 LO owner Q7
F11 LO owner Q8
## OPEN
Q1 owner reviews of KIT-1 to KIT-5 pending (FANOUT Human gates)
Q3 S8 budget: `hooks.py` is 211 of the 350 lines of E3
Q5 S9: every terminal log (`widgets/log_screen.py`) may keep a paint made before the table measured its columns, so cells are cut to the heading width; seen in tests only, cause inferred. Own ticket: reproduce first
Q6 scaffold events make feed cards though `events.yaml` says "a scaffold makes no feed card" (`feed_policy: none` counts only for types in `POLICY_EVENT_TYPES`); the old module did the same. Owner: silence them, or correct the text
Q7 owner: the four old scaffold routes answer agents, the register does not (`agent_read` false). Keep, close the routes, or open the register
Q8 owner: `agent_read: true` and `hidden: {open: ...}` open data and have no line in a reviewed list; add one before the first module uses either
## DEC
D11 2026-12-22 S9 and S11 were cut from p2/kit plus the reviewed, not yet gated S5, S6 and S8, so wave 3 does not wait for the test slots. The combined tree showed one clash (S6 `show` against `RecordIR.sections`), fixed on that base; it comes to p2/kit with the S6 merge
D12 2026-12-22 S9: a child line starts with the declared Number column and shows the stored result word (`fail`, `pass`); the register export is the old twelve columns, then the kit's own four. The old screen tests say so now
D13 2026-12-22 the log panel shows every child row (terminal and web): the declared order is oldest first, so a cut panel hid the latest inspection
D14 2026-12-22 checkpoint 2 runs on `p2/kit-c2` (`/home/user/wt/kit-c2`) = p2/kit + S6, S8, S9 (with its review fixes); green there is their gate, then p2/kit takes that tree
D15 2026-12-22 S11: `kit_tests(KIT, *cases)`, one case per acted record; names up to 20 characters (header docstring wrapped); the feed policy list is asked for only when an event declares `full` or `minimal`
D16 2026-12-22 K1 comes before the whole suite and the security review, so both cover its new access path; `p2/kit-c3` (`/home/user/wt/kit-c3`) holds S1 to S11 and is the base of K1; S12 and K1 merge there, then p2/kit takes it
D17 2026-12-22 K1: the reference filter names the hidden set once (`WITH ... AS MATERIALIZED`) and tests the record and the referenced id against it; two copies pass the 20,000-byte cap, a correlated test may run the set for each row. `export: cli | none` closes the file, not the paged list
D18 2026-12-22 no more runs on p2/kit-c2: the parts that ran (all packages, modules, auth and confidentiality; not the last tests/* parts) were green but for the owner's baselines and the twin walk (which did not know the two agent tools, fixed on p2/kit-c3); the whole suite on p2/kit-c3 is the gate of S6, S8, S9
D19 2026-12-22 security review: S13 fixes F1 to F5, F7 to F10 before the whole suite; a reference column shows only records of the project and company-wide ones (was Q2)
D20 2026-12-22 S13 ruling: a hiding column takes only the sources an allow list names, and the projector keeps the stored value when a declared update brings null or empty text, so no module and no hook can open a hidden record by an update; clearing is a `custom` event. Three review rounds of compile rules each left one more way in; the guard now sits where the row is written
D21 2026-12-22 the whole suite on p2/kit-c3 (460f69eff) covers S6, S8, S9, S13 and the merged P2-SITEFORMS S10, S11; Postgres runs after it on kit, scaffold, forms, permits and channel tests
D22 2026-12-23 closed: whole suite (3f340a1b8) red only on the two baselines and the web import rule, fixed f2c15e121; terminal, web, integration and kit tests again on the final tree, 4,987 passed. Report `docs/reports/P2-KIT.md`
## OPEN (added)
Q9 the compile rule "a `with_record` column takes an id slot" waits for `for_record_id` of `Scaffold.Registered` to get `range: Ulid` (`schema/modules/scaffold/events.yaml`): an event schema line, needs owner. Until then the suite fails a made row whose value names no record
## NEXT
1. owner: KIT-1 to KIT-5, the two baselines, Q6 to Q9
2. one merge into p2/register, then its S1b
## TRAPS
`just gate PATHS` runs one process whatever the slots: export `TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile"` for tl-api, tl-cli, tl-tui, tl-web paths. A background run dies at 2 h, waiting for a slot included.
compat check red on the base, owner-held. The container restarts when idle: gates run harness-tracked.
`tests/tools` never runs with `-n 2`: `dev/seed/demo_project/overlay.py` deletes and rebuilds `dev/data/demo-project-schema`, so two workers break each other (19 errors in S11's gate). The whole-suite gate runs it with one process.
