# P2-RT2A-S8a adopt first

## Deviations
1. `assign/testing.py` is not changed. Its package is a file of the schema directory, so it is in force there without an adoption, and a
   pin in that world is never read (its provider has no ledger registry). A test holds this: `adopted_package` answers 1.0.0 there.
2. Two test files outside the S8a allowed paths: new `packages/tl-modules/route/tests/test_adoption.py` (S8b names the same file) and one
   added test in `tests/tools/test_demo_project_route.py`.
3. Not run: demos P2-FIELD, P2-FORMS and P2-SITEFORMS, whose ledgers come from the demo project and so may now hold the adoption.

## Built (code `1eb6b56fb`, about 45 production lines)
- `route_source.adopted_package(scope, name)` gives `name@version` as the scope has it in force, else `MSG_ROUTE_NOT_IN_FORCE`.
  It has no caller until S8b. `require_in_force` and `reconfigure.target_package` are unchanged.
- No command, API, schema or openapi change; every sender keeps `name@version`.

## Who adopts what
| Project | Package | When | By (author is `ipetrov`) |
|---|---|---|---|
| P200, demo project route section | co.acme.routes@1.0.0 | after publish, day TODAY-12, before the first traveler | `mokafor`, the approver |
| P200, RT-1 demo `create` | co.acme.routes@1.0.0 | before its traveler, only when P200 has no pin | `mokafor` |
| P200, RT-2a demo clause 7 (unchanged) | co.acme.routes@1.1.0 | after travelers on 1.0.0 exist | `mokafor` |

P2-REGISTER's travelers use the piping pack it already adopts; not changed.

## Tests and mutation
Written first; the first run failed at import. Mutants of `adopted_package` against `test_adoption.py` (4 tests): sentinel (fixed answer)
killed; 4/4 killed (any package name, company scope, highest published version, no refusal).

## Gates
`just check`: exit 0 (`0 errors, 0 warnings, 0 informations`; it prints `baseline stale: just compat-update`, not run).
`just pins`: `pins: 19 entries, 98 s, exit 0`. `just test-parity` on `test_adoption.py`: `6 passed, 1 deselected in 5.49s`.
```
bash dev/gate.sh packages/tl-modules/route/tests packages/tl-modules/assign/tests
part 1: exit 0, 707 passed in 511.02s (0:08:31)
gate: PASS
bash dev/gate.sh dev/tests
part 1: exit 0, 475 passed in 205.36s (0:03:25)
gate: PASS
bash dev/gate.sh tests/tools
part 1: exit 0, 358 passed in 1311.43s (0:21:51)
gate: PASS
```
## Demos
```
  ok P200 has adopted co.acme.routes@1.0.0
P2-RT1 demo: all clauses passed on sqlite postgres (1 2 3 4 5 6 7 8; 695 s)
PASS clause 7: earned 50 after the confirmed steps, 90 after the pour; unconfirmed work moved nothing
[postgres] clauses of 1 2 3 4 5 6 7 8 run in 561 s
[sqlite] clauses of 1 2 3 4 5 6 7 8 run in 133 s
  ok P200 has adopted co.acme.routes@1.1.0
P2-RT2A demo: all clauses passed on sqlite postgres (1 2 3 4 5 6 7; 732 s)
PASS clause 7: traveler P200-TRV-0004 is on version 2 with the slump step; the stale hash and a fresh hash from lhartmann were refused with nothing written; the location is shown
[postgres] clauses of 1 2 3 4 5 6 7 run in 564 s
[sqlite] clauses of 1 2 3 4 5 6 7 run in 167 s
```
## Claims without a test
- The RT-1 demo's adopting branch: the seed adopts first, so the full demos only take the "already pinned" branch. Checked once by hand with
  the seed's call removed (`CLAUSES="1 2"`, SQLite): `PASS clause 2`. That run is not repeatable from a test.
- The demo keeping a pin of another version: seen in no run.
