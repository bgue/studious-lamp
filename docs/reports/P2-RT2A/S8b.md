# P2-RT2A S8b: `CreateTraveler` takes the route package by name
Status: built, parked for the owner gate (G6). No approval recorded. Not pushed, not merged.
## Deviations
- Commands of modules resolve the package when they plan and again for each traveler. They hand over the version they planned with
  (`planned_package`), and a different one is refused, as before this piece: found by the review (F1), fixed by the orchestrator, one test for
  each of the four commands.
- Files outside the spec's allowed paths: `route_source.py`, `tl_mod_route/tools.py`, the route README, the runbook, `DEFERRED.md`.
- A proposal takes the version in force when it is accepted, not when it was filed.
- Test rules that changed, not only senders: `test_traveler_subjects` (a scope item no longer takes any published version),
  three tests of techreg `test_travelers` (the name takes the version in force; a weld whose adopted pack has no route now
  answers `that route is not published`), `test_create_traveler` (an unknown name answers "not in force").
- `require_in_force` removed (no caller left).

## Behaviour (`POST /commands/CreateTraveler`, MCP `propose_traveler`)
| Request | Before | After |
|---|---|---|
| `co.acme.routes` | not published | creates on the version in force; stored as `name@version` |
| `co.acme.routes@1.0.0` | creates | `give the route package by its name, without a version` |
| scope item, package not in force | creates | `that route package is not in force here` |
| unknown name | `that route is not published` | `that route package is not in force here` |

`openapi.json` is unchanged. A package of the schema directory is in force without an adoption. Running travelers are unchanged.
A `CreateTraveler` proposal stored with `name@version` fails on accept (`Proposal.Failed`, nothing written). Its reason reads
`RouteRuleError: the module refused the command`, the platform text for every module refusal (ADR-0016).

## Senders changed
- Modules: completions `handlers/create.py`, `handlers/members.py`; quality `handlers/issue.py`; techreg `handlers/travelers.py`.
- Seed and demos: `dev/seed/demo_project/route.py`; `p2_rt1_demo.py`, `p2_rt1_world.py`, `p2_register_demo.py`,
  `p2_register_demo_c.py`, `p2_rt2a_demo_c.py`, `p2_rt2a_demo_d.py`, `p2_rt2a_demo_e.py`.
- Agents: `tl_mod_route/tools.py` (description of `route_package`).
- Tests: `assign/testing.py`; route, completions, quality, techreg, tl-web and tl-mcp tests.
- None in tl-cli, tl-web forms, tl-tui or the offline client.

Owner edits (`tests/confidentiality`, the sent value only): `test_rt1_walk.py` (2 lines), `test_issue_depth.py` (1),
`test_techreg_sections.py` (1).

Docs: route README, runbook `route-and-assign.md` (refusal rows), DEFERRED row "Package adoption by scope for a route" removed.

## Gates
At 350f8ef83: full hosted run 53059630081 green; demos P2-QUAL, P2-RT2A, P2-RT1, P2-COMPLETIONS, P2-REGISTER pass on sqlite and
postgres; review re-check pass. Before `p2/register` was merged in:

| Gate | Result |
|---|---|
| route, assign, completions, techreg, quality | 2227 passed, 3 skipped, 2 failed (techreg `test_travelers`, fixed after) |
| techreg again, after the fix | 554 passed |
| tl-mcp | 841 passed, 1 skipped |
| tl-web | 1564 passed |
| confidentiality (3), tl-api commands and proposals, seed, `dev/tests` | 1144 passed |
| `gate-pg` route `test_adoption.py` | 27 passed |
| `just pins` | 254 passed |
| `just check` | pass |
| demos P2-RT1, P2-RT2A, P2-REGISTER, P2-COMPLETIONS, sqlite and postgres | all clauses pass |

## Mutants (`test_adoption.py`)
| Mutant | Result |
|---|---|
| sentinel: every name refused as versioned | killed (5 failed) |
| scope item skips the adoption check | killed (1 failed) |
| `name@version` accepted | killed (5 failed) |
| event stores the bare name | killed (3 failed) |
