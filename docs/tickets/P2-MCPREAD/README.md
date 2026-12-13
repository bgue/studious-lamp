# Increment plan — P2-MCPREAD MCP reads a person at the person's own clearance

Status: planning
Supervisor session: 2026-12-13 (r1, plan only)
Brief sections: §8 (permissions), §9 M10 (confidentiality applies to every view), §25.5 (confidentiality filters are a human gate); ADR-0016 sections 2 and 3; P2-MOD2 decision D5 and demo clause 9
Branch: `p2/mcpread` (the piece branches from `p2/mod2` at the r1 plan commit; the orchestrator merges into the same line as P2-MOD2)

## Objective
Owner decision 2026-12-13 ("yes"): a person who reads through MCP reads at their own clearance, and an agent stays at the lowest. Today `guarded` in `packages/tl-mcp/src/tl_mcp/errors.py` sets the lowest viewer on every tool and resource call for every actor, so a restricted-clearance person misses over MCP what the API and the TUI show (found in P2-MOD2 demo clause 9). After this increment `guarded` takes the viewer from the actor kind: agent or unknown, the lowest (fail closed); person or simulated person, the viewer the embedded TUI and the API give that account, read on each call; any failure, the lowest. No schema, no new access word, no new field. It closes the DEFERRED row "MCP reads at the LOWEST clearance for every caller" and reverses the T11d expectation of demo clause 9 check (b).

## Demo
The demo is P2-MOD2 clause 9, which this increment flips back to its original expectation (no new script):
```
CLAUSES="9" TL_DEMO_BACKENDS=sqlite just demo P2-MOD2      # builder, once
just demo P2-MOD2                                          # orchestrator, both backends, at DONE
```
They see: `ok MCP as ipetrov: list names MDL-0002, get_model answers it`; `ok MCP as lhartmann: list lacks MDL-0002; get_model answers as for a missing id`; the API and TUI lines as before; `RESULT restricted: ... the API, MCP and the TUI show the place to ipetrov only`.

## Supervisor-built pieces (in order)
| # | Piece | Why builder-tier | Reviewer | Status |
|---|---|---|---|---|
| S1 | `guarded` derives the viewer from the actor (`reader_of`); five-reader MCP walk; person-actor pins; demo clause 9 (b); ADR-0016 sentence; DEFERRED row closed | Confidentiality filter path (01-tiers section 3, "Auth, RBAC/ABAC, confidentiality filters"); human PR approval at merge | full | ready |

## Tickets
None. The implementer checklist (01-tiers section 6) was run on every part of S1 and each fails item 5 (a confidentiality path) or item 4 and 6 (the pins and tests it moves are the same path): the demo flip, the docs lines and the wording pass are pieces of the same change, so they stay inside S1 (skill rule 12, size by coherence). A wording-only ticket for the docstrings can be split off if the builder returns `gr` on size.

## Order of work
1. Round 1 (this): plan, S1 spec, STATE. Relay `19` with S1.
2. Orchestrator: dispatch S1 to a builder, then the twin walk (`just gate tests/confidentiality/test_twin_walk.py`) on the branch, then the review (full), then the `95` line.
3. Round 2 (only on `gr`, `blk` or review changes): decide, re-spec or split.
4. DONE round: STATE, a short report `docs/reports/P2-MCPREAD.md` (at most 80 lines), mark L-P2-MOD2-12 superseded, STATUS line by the orchestrator.

## Security rows (for the one review at DONE, scoped to the S1 diff)
| Row | Question | Where proved |
|---|---|---|
| Sec1 | An agent or an unknown actor never reads above the lowest, even with a person account under the same name | S1 test 4a to 4d |
| Sec2 | Any failure building the viewer reads as the lowest and never wider | S1 test 4f, mutant 1 |
| Sec3 | A disabled or demoted person is narrowed at the next call (no memo); a refused hook builds no viewer | S1 tests 4e, 5, mutants 2 and 3 |
| Sec4 | MCP and API give the same person the same answer; hidden equals missing for every reader | S1 tests 1 to 3, the twin walk `mcp` channel for ctl, boss, amy |
| Sec5 | No wire path for a person was added (`TL_AGENT_TOKEN` stays agent-only) | S1 test 5 (pin of `token_authorizer`) |

## Risks and escalation triggers
- A person-actor test or demo assumed "lowest for everyone": listed in S1 (week walk, materials tools, forms MCP walk; check models tools, thread walk). Each is updated per reader in S1, not loosened.
- The twin walk's MCP channel for ctl, boss and amy may show a difference in a call whose reply carries a world-specific id: that is `gr` to S1, never a mask.
- Forms: `is_author` over MCP turns true for an author reading their own submission; a draft must still be read by no tool.
- Triggers: S1 needs a change to `tl_core/confidentiality.py`, `identity.py` or a tool signature; the viewer functions disagree for a person; a pin outside S1's allowed paths must move.

## Blocked / Decision
D1 to D4 in STATE.md. Nothing blocked.
