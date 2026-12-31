# T10a demo clauses 8 and 9: what an agent reads and proposes, hidden equals missing

kind: ticket | tier: haiku | review: full | Status: draft (after S7b, T8b) | Branch `p2/register-rt2a-t10a`
Size about 260 lines of driver, 25 of shell

## Goal
`dev/demos/P2-RT2A.sh` runs clauses 8 and 9 on SQLite and Postgres.

## Clause 8 (driver `dev/demos/p2_rt2a_demo_d.py agents`)
1. `mokafor` makes an agent account and a token as `p2_qual_demo.py` does. Over MCP and REST the agent lists travelers, assignments and
   crews; every row it gets is at the lowest class.
2. REST `my-work`, `reconfiguration-due` and the preview answer the agent 403 `... is not open to agents`; no MCP tool of those exists.
3. The agent proposes a step record of a photo-free step (`propose_step_record`), a location and an offer: three pending proposals, the
   ledger holds no event of the commands.
4. `lhartmann` accepts the record: `recorded_by` is `user:lhartmann`; `lhartmann` is then refused the confirm of that step; `mokafor` confirms.
5. `lhartmann` accepts the location; `lhartmann` accepts the offer: `offered_by` is `user:lhartmann`.
6. An offer to `agent:<name>` is refused at propose. No tool name of the server holds confirm, refuse, waive, lift, accept, missed or reconfigure
   together with traveler, step or assignment.

## Clause 9 (`... hidden`)
Restrict the scope item of one traveler with an assignment to a crew, as clause 9 of `p2_qual_demo.py` restricts a drawing. For `treyes` and
the agent, before and after: traveler list and detail, assignment list and detail, due list and preview (person), crew page, the four MCP reads,
the propose tools, the web traveler, preview, due and assignment pages, `tl traveler show`, `tl assign show-assignment`. After: each answers as for
a never-made key, byte for byte once the key is replaced, and each count drops by the hidden ones. Before: each tells the two apart (the control).
`mokafor` still reads both, and disbands the crew without a word about the hidden assignment.

## Rules
Every act through the API, web, CLI or MCP as a user would; the ledger is only read. A refusal leaves the event count unchanged. Dates from
`p2_rt1_world.TODAY`. A clause ends with `RESULT <one sentence>` and may run once on a ledger. A leak is a product fault: stop and report it.

## Context
`dev/demos/P2-RT2A.sh`, `p2_rt2a_demo_c.py`, `p2_rt1_world.py`, `p2_qual_demo.py` (agent token, `Surface`, `check_silent`, clause 9),
`tl_mod_route/tools.py`, `tl_mod_assign/tools.py`.
## Allowed paths
`dev/demos/P2-RT2A.sh`, `dev/demos/p2_rt2a_demo_d.py` (create), report `docs/reports/P2-RT2A/T10a.md`.
## Acceptance
`CLAUSES=8` and `CLAUSES=9` alone, then all nine on both databases; `just check`; `just gate dev/tests`.
