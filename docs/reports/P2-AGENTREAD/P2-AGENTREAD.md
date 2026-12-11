# Report P2-AGENTREAD: agents read certified schedules

Deviations first: one addition beyond the brief. The four MCP tools had no module-word check (the closed
authorizer was the only entry check), so opening them alone would have let an agent without `schedule.view` read.
`certified_tools.py` now asks `schedule.view` on the project (`require_word`, as the routes do) before any read.
Branch `p2/agentread` from `p2/vp2` `b0fc90239`. Owner decision Q9 (2026-12-11); ruling D23 is withdrawn.

## What changed
- `AGENT_ACTIONS` (`tl_core/auth/provider.py`) gains `schedule.certified.read`; `MCP_ACTIONS` (`tl_mcp/identity.py`)
  gains `CERTIFIED_MCP_ACTIONS`. `AGENT_DIRECT_COMMANDS` is untouched: `CertifyScheduleSnapshot` is still refused
  to agents (not a direct command, not proposable, `control.command.CertifyScheduleSnapshot` still in `AGENT_MAY_NOT`).
- How the word applies to an agent: the routes call `require_word` with `holder_for_principal`; the resolver
  (`effective_roles`) treats an agent as a principal with its own grants, capped at `agent_roles` (viewer, user,
  both hold `read` = `schedule.view`). Explicit grants on the project replace derived roles; else the account
  role derives it (every shipped account role does). Other MCP module reads check no word (module roles never
  filter reads, ADR-0016); the certified ones are the exception because the routes already ask it.
- Tests: `test_certified_agent_closed.py` renamed `test_certified_agent_open.py` (with the word reads; without it
  one refusal text and no read; word on another project does not read this one; no tool, action or command
  certifies for an agent). Updated: `test_mcp_identity.py`, `test_certified_mcp.py` (the harness agent gets an
  account), `test_auth_review.py` (`AGENT_MAY`), `test_certified_walk.py` (reader 5 = agent `triage` with the word,
  `blind` without), `test_api_certified.py`, `test_api_certified_tables.py`.
- Demo `p2_sch2_demo.py` and `P2-SCH2.sh`: clause 6 the agent reads the reader's bytes; clause 8 the agent reads the
  routes' rows over MCP with the real authorizer, and without the word is refused (made in process by emptying the
  agent's derived word on another project, as the walk tests do; over HTTP no account can lack the word).
- Docs: reference, runbook, module README, package README, `AGENTS.md` row; dated notes in `P2-SCH2.md` and
  `P2-SCH2/T05.md` (history kept).

## Mutation check
- Remove `schedule.certified.read` from `AGENT_ACTIONS`: 4 tests fail (allowance, walk refused and agent reads, auth review).
- Remove `CERTIFIED_MCP_ACTIONS` from `MCP_ACTIONS`: 6 tests fail (open test, identity decision table).
- Remove the MCP word check: 2 tests fail (without the word, other project). All mutants restored.

## Runs
- Each changed test file alone: passed. `just check`: exit 0 (openapi `--check` and `--compat` clean, no baseline touched).
- `tests/confidentiality/test_twin_walk.py` alone: 10 passed, 4 xfailed in 491 s; `_FULL` counts unchanged
  (the walk counts calls, and the agent made the same calls), no new leak; the four xfails are the strict known leaks.
- Demo `TL_DEMO_BACKENDS=sqlite just demo P2-SCH2`: `DEMO P2-SCH2 PASSED (sqlite)`. Postgres leg not run here.
- Gate (`just gate` on tl-core auth tests, tl-mcp, the four tl-api certified/auth-review tests, tl-modules/schedule): part 1: exit 0, 1193 passed, 1 skipped in 982.03s; gate: PASS.

## For the orchestrator
- F1 (events feed shows `Certification.Made` to agents) is now moot: agents may read certification headers.
- A later increment designs selective grants of fine words to agents (row 9, ADR first); nothing built here.
