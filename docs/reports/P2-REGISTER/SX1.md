# P2-REGISTER SX1: fixes of the first register security review

## Round 2 (review of b3e3c423c)
Deviations: (a) item 1 "the same test as `check_filing`" covers module commands too: a planned one now needs
the agent's `user` grant in that module (before, `/raise rfi` was filed with a grant elsewhere). (b) New test
file `techreg/tests/test_agent_dispatch.py`. No test loosened.

| # | How |
|---|---|
| 1 | `check_dispatch_proposal` puts every planned command through `check_command`, the body of `check_filing` (effects: the core branch). The thread's record is in the envelope. A hidden key keeps the planner's answer |
| 2 | `accept_proposal` runs `names_a_closed_record` for an `agent:` proposal on the stored command; a dispatch on the envelope and the accepter's plan, before anything runs. Row ends `failed`: `an agent cannot propose this change` |
| 3 | DEFERRED row extended |

`names_a_closed_record` is the one predicate of filing, plan and accept; class filter first.
Mutants (baseline 17 green): sentinel, dispatch check off, accept check off, type before class filter: all killed.
`just check`: exit 0.

Gate (sqlite, threads, proposal, agent, dispatch, rows, techreg agent tests): `part 1: exit 0, 583 passed in 278.88s (0:04:38)`
Gate-pg (tl-core proposal and dispatch tests, both adapters): `part 1: exit 0, 146 passed in 170.31s (0:02:50)`

## Round 1
Scaffold question (F3): decided in round 2 by the spec: scaffold, assign, channel and route stay closed.
"Closes all its commands" also requires that the module proposes nothing (`permits` marks `RequestPermit`
`excluded:reserved` and still offers it). `commands.py`: `_checked_values`, a small helper, the `cast` import.

| F | How |
|---|---|
| F1 | `techreg.Item` in `SCANNED_STREAM_TYPES`: events, stream, history, activity, webhook judge tested |
| F2 | raise to restricted refused while a replaced, internal, readable item points here; one query per 500 ids |
| F3 | a generic command carrying a readable record of a closed module: `no scope ...`; hidden = absent |
| F5 | T007 also for `credit.from`; new T008 (item types bind no set elsewhere; `extends` not judged) |
| F6 | `load_plain` refuses a repeated key with fixed text |
| F7 | every string in register property values passes `clean_text` |

F1 cost (statements): history 18 to 19 (112 events), `/events?limit=100` 17 to 18.
Rebuild proof: demo project built by 59c228140 (10,515 events, 126 `cur_` tables) and a ledger with U+202E
and a newline in an item value: rebuild exit 0, same digests; shipped packages stay clean.
Gates: techreg 215, the mixed run 1300 + 1 known red (`alias_saving_keeps_headroom[user:treyes]`), tests/kit
318, gate-pg 384 and 75. Mutants: sentinel and F1, F2, F3, F5, F6 killed.

## Open
1. F2 also refuses "restrict" on a successor already restricted by inheritance while the old item is internal.
2. F6 is a parse rule: a stored package with a repeated key would be refused on read (none shipped). F5 refuses
   at Publish a package approved before it.
3. A webhook owner with clearance still gets the full `Item.Superseded` with the restricted successor's id.
4. Accept judges for the filing agent: a record restricted after a pre-check filing is hidden from the agent,
   so it is not looked at and the accepting person's own access decides.

Learning candidate: nothing says in one place whether agents may file or propose on a module.
