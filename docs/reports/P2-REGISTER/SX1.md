# P2-REGISTER SX1: fixes of the first register security review

## Deviations and blocked
- **Blocked, F3 (needs a decision).** The spec's rule ("a module that closes all its commands to agents") also
  covers the scaffold module: all 9 of its commands are `excluded:reserved` and it proposes none. The spec's test
  cell says "scaffold and an RFI: as before". Both cannot hold. Built the rule as written (fail closed): an agent's
  generic filing on a scaffold is now refused. The test says so (`test_agent_filing.py`). It also covers
  `assign`, `channel` and `route` records. If scaffolds must stay open, say by what a module is told apart.
- "Closes all its commands" also requires that the module proposes nothing: `permits` marks `RequestPermit`
  `excluded:reserved` and still offers it to agents, so the delegation word alone is not enough.
- F2 and F3 have a follow-up commit each (module text wrap; test types).
- `commands.py`: `_checked_values` plus a small recursive helper and the `cast` import.

## Fixes
| F | How |
|---|---|
| F1 | `techreg.Item` is in `SCANNED_STREAM_TYPES`. Tested: events filter (events route and stream), history, activity, the webhook judge. Old tests tightened: no bare successor id |
| F2 | `SetItemClass` to restricted: `restrict the item it replaced first`, when a written item is `superseded_by` of an internal item outside the act that the actor can read. One query per 500 ids |
| F3 | `check_filing`: a generic command carrying the id of a readable record of a closed module answers `no scope ...`. Hidden ids are not looked at, so they answer as absent |
| F5 | T007 also for the set of `credit.from`; new T008 for a pack with item types that binds a set elsewhere (`psets` of the package; `extends` not judged) |
| F6 | `load_plain` refuses a repeated key: `a mapping key is repeated` |
| F7 | every string in register property values, at any depth, passes `clean_text` |

## F1 cost (statements, viewer with and without clearance alike)
| route | before | after |
|---|---|---|
| `/records/{id}/history` (112 events; the route has no page) | 18 | 19 |
| `/events?limit=100` | 17 | 18 |

## Rebuild proof
Demo project built by the base code (59c228140): 10,515 events, 126 `cur_` tables. Rebuild by this code: exit 0,
same table digest before and after; its 3 stored packages parse and pass the item-type rules. A ledger written by
the base code with U+202E and a newline in an item value and a restricted successor: rebuild exit 0, same digest.
Pack `co.acme.techreg.piping@1.0.0` and every shipped package stay clean.

## Gates
`just check`: exit 0.
| run | result |
|---|---|
| sqlite techreg | 215 passed |
| sqlite rows, confidentiality, tl-core agent scope and hidden SQL, tl-schema, MCP proposals | 1300 passed, 1 failed |
| sqlite tests/kit | 318 passed |
| gate-pg techreg (both adapters) | 384 passed |
| gate-pg test_techreg_rows.py (both adapters) | 75 passed |
The one failure is the known `test_the_alias_saving_keeps_headroom[user:treyes]`.

## Mutants (baseline green for each)
Sentinel (event filter drops nothing) killed. F1, F2, F3, F5, F6: 5/5 killed.

## Open
1. F3 scaffold, above.
2. F2 as written also refuses "restrict" on a successor that is already restricted by inheritance, while the item
   it replaced is internal (the act would make it its own act).
3. F6 is a parse rule, and stored package text is parsed again when the schema is composed: a package stored before
   this change with a repeated key would now be refused on read. None is shipped. F5 also refuses at Publish a
   package approved before it.
4. A webhook owner with clearance still gets the full `Item.Superseded` of an internal item, which holds the
   restricted successor's id (same treatment as the other scanned streams).

## Learning candidate
`delegation` meta does not say whether agents may file or propose on a module; nothing does in one place.
