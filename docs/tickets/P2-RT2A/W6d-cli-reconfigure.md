# W6d `tl traveler preview | reconfigure | due | location`

kind: ticket | tier: haiku | review: full | Status: draft (after S6b; paste the due function) | Branch `p2/register-rt2a-w6d`
Size about 180 lines plus 170 of tests. Parallel with W6a to W6c (no shared file).

## Goal
The four verbs exist on the `traveler` group, over the same plan, due read and commands as the API.

## Verbs
| Verb | Does |
|---|---|
| `preview KEY --project P [--to N]` | prints target, added, dropped, changed, kept with why, inspections to plan and cancel, earned before and after, `completes the traveler`; `none` for an empty list; no hash, no id |
| `reconfigure KEY --project P --reason R [--to N] [--yes]` | prints the same preview, asks, sends the `delta_hash` of what it printed; a change in between is the command's refusal |
| `due --project P [--after KEY] [--limit 1..100]` | `KEY  ITEM  vN  why` per row, then `next: KEY` when set; no total |
| `location KEY PLACE --project P` | `SetTravelerLocation` |

`--to` absent: the highest version of the route in the target package (as the API).

## Interfaces (verbatim)
```python
# tl_mod_route/cli.py: traveler_app, enter(db, scope, actor), _read(uow, scope, key, who) (hidden = missing),
#   _run(db, handler, Model, actor=..., scope=..., ...), Key, Project, Reason, Yes, Actor, cell(), fail()
# tl_mod_route.reconfigure.plan(conn, traveler, target_version) -> Plan(route_package, route_version, lines, added, dropped, changed,
#   kept, plan_inspections, cancel_inspections, earned_before, earned_after, delta_hash, completes)
# handlers.reconfigure.handle_reconfigure_traveler ; <paste: S6b location handler, due function, default-version function>
```
`plan` takes a `TravelerRow`: read the traveler as the actor first, then `readiness` gives the row (see handlers/reconfigure.py).

## Context
`tl_mod_route/cli.py`, `reconfigure.py` (signature and `Plan`), `handlers/reconfigure.py`, `packages/tl-cli/tests/test_traveler_cli.py`.
## Allowed paths
`packages/tl-modules/route/src/tl_mod_route/cli.py`, `packages/tl-cli/tests/test_cli_reconfigure.py` (create), report.
## Tests
Each verb; hidden traveler answers as a missing key; `--yes` absent and answer `n` writes nothing; an actor without the word refused.
## Acceptance
`just check`; `just gate packages/tl-cli/tests/test_cli_reconfigure.py packages/tl-cli/tests/test_traveler_cli.py` (`-n 2`).
## Stop
The due logic lives only inside the API route (say so: the supervisor moves it in a piece).
