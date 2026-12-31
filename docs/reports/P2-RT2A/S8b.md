# P2-RT2A S8b: `CreateTraveler` takes the route package by name

Status: built, parked for the owner gate (G6). No approval recorded. Not pushed, not merged.
## Deviations
- **`just demo P2-QUAL` is red at clause 8 as committed.** `dev/demos/p2_qual_demo.py` expects the agent's issue and step tools
  to be `["propose_issue"]`; S7b (merged) added `propose_step_record`. Not caused by this piece (no tool name changes) and not
  fixed here: it is a check on agent access. With that one list edited locally, clauses 1 to 9 pass on both databases; the edit
  was reverted and is not committed.
- Bulk commands do not resolve once per run: each `CreateTraveler` part resolves the name, as it already read the version in
  force per item. Once per run needs a new argument through the route handler.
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
| demo P2-QUAL | see deviations |

## Mutants (`test_adoption.py`)
| Mutant | Result |
|---|---|
| sentinel: every name refused as versioned | killed (5 failed) |
| scope item skips the adoption check | killed (1 failed) |
| `name@version` accepted | killed (5 failed) |
| event stores the bare name | killed (3 failed) |
