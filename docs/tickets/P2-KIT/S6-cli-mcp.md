# P2-KIT-S6 — the command line and the agent read tools

kind: piece | labels: cli, mcp, access | review: full | wave 2 (needs S3, S4) | branch `p2/kit-s6-cli-mcp`

## Goal
Every installed kit module with a register gets a CLI group, built from its declaration: `tl scaffold list|due|show|export` and
one verb per command (`tl scaffold erect P123-SCF-0001 --note "..."`). Agents get two read tools for the registers that allow
them. Proposal tools are deferred (FANOUT D6). A new kit module adds no CLI or MCP file.

## Context
`tl_cli/main.py:125-175`, `tl_cli/insp_write.py:1-200` (the write path to match), `tl_cli/session.py:360-400`,
`tl_core/kit/{registry,reads,answers}.py`, `tl_mcp/server.py:120-185`, `tl_mcp/identity.py`,
`tl_mod_permits/tools.py` (the read tools to match).

## Allowed paths
`packages/tl-cli/src/tl_cli/kit_group.py` (create), `tl_cli/main.py` (one call), `packages/tl-mcp/src/tl_mcp/kit_tools.py`
(create), `tl_mcp/server.py` (one call), `tl_mcp/identity.py` (two actions),
`packages/tl-cli/tests/test_kit_group*.py`, `packages/tl-mcp/tests/test_kit_tools*.py`, tool and command list pins that
enumerate them, `docs/reference/` CLI or tool lists if a check demands it, `docs/reports/P2-KIT/S6.md`.

## Rules
1. A verb is the command name in kebab case without the record's name (`TagScaffoldGreen` is `tag-green`); two that clash keep
   the full name. The group is the module's name. A name a group already has is refused with the fixed hook message, as module
   groups are now. Building the groups must not slow `tl --help`: measure before and after, at most 100 ms more.
2. An act takes the key as its argument, a create takes options only. Options come from `inputs` (`--request-id` takes a key),
   help from the label and `help`, text through `parse_answers`, records through `resolve_record`. `--expected-version` is
   optional; without it the version read with the record is sent, so a change in between is refused.
3. Reads and writes run as the acting person's viewer; a write goes through `require_command` before the handler; reads
   through `require_word` with the register's view word. The word comes before any lookup: a verb checks the command's word at the
   project before it resolves a key, then `require_command` runs as well. Errors print as `service_errors` prints them.
4. `confirm` asks unless `--yes`; with no terminal and no `--yes` it is a usage error.
5. `list` prints the list's columns; `--all-columns`, `--json`, `--filter name=value`, `--limit`. No record id is printed.
6. Agent reads: `list_register(project, register, list, filters, limit)` and `get_register_record(project, register, key)`.
   A register without `agent_read` answers exactly as an unknown one. Order: the register exists and has `agent_read`, `require_word` with its
   `view_word` for the agent, then the read. The viewer is the one `guarded` sets.

## Tests
Scaffold end to end by CLI from register to removed; every refusal once; hidden equals missing by output; `--json` shape;
clashing verbs (a test module); no word. MCP with a test module through `use_modules`: `agent_read` on and off, an agent without the
view word. Mutants: `require_command`; `require_word`; the `agent_read` check; the version sent.

## Gate
`just check`; `just gate packages/tl-cli/tests tests/kit`; `just gate packages/tl-mcp/tests`; `just pins`.
