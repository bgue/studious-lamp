# S7a agents read travelers, assignments and crews

kind: piece | tier: builder | review: full | Branch `p2/register-rt2a-s7a` off `p2/register` (S6b merged) | Worktree `/home/user/wt/rt2a-s7a`
Size about 320 production lines (tools about 250 of them), stop at 450 (split and report).
Gates: G3 agent rows (owner; print the PERMISSION DELTA). Record no approval.
Contract: ADR-0070 d7, design `route-crew-and-agents.md` 4.1. Reads only: no command, no propose tool (that is S7b).

## Interfaces
```python
# tl_core/auth/provider.py: AGENT_ACTIONS: frozenset[str]  (closed by default)
# tl_api/routes/route.py, assign.py: view_reader(project, ctx, actor = guard(VIEW_WORD), principal); VIEW_WORD = "route.view" / "assign.view"
#   S6b adds preview and reconfiguration-due under the same guard; my-work is in assign.py
# tl_mod_route.views: traveler_list(conn, scope, *, state, subject_key, limit, viewer); traveler_detail(conn, scope, key, *, viewer)
# tl_mod_assign.views: assignment_list(conn, scope, *, state, assignee_id, on, limit, viewer); assignment_detail(conn, scope, key, *, viewer)
# tl_mcp: guarded(ctx, tool, resource_name(...)); READ_ONLY; errors.MAX_PART; copy the shape of insp_tools.py
# identity.py: MCP_ACTIONS ORs one frozenset per tool file; ModuleSpec.tools = ("tl_mcp.route_tools:register_route_tools",)
# schema/modules/assign/kit.yaml Crew: `agent_read: false  # S7 turns it on` (generic list_register / get_register_record)
```

## Changes
1. `AGENT_ACTIONS` gains `route.view`, `assign.view`; `AGENT_MAY` gains them, `AGENT_MAY_NOT` loses them.
2. Three reads stay closed by their own guard action, still asking the view word: preview and due list guard
   `route.reconfiguration.read`; my-work guards `assign.my_work.read`. Both actions join `AGENT_MAY_NOT`. `view_reader` itself
   keeps its guard (the web client calls it).
3. `tl_mcp/route_tools.py`: `list_travelers`, `get_traveler`. `tl_mcp/assign_tools.py`: `list_assignments`, `get_assignment`. Each
   checks the module view word with `require_word` for the agent, then calls the view with `viewer=confidentiality.current_viewer()`.
   One text for hidden, missing and other project: `no traveler KEY` / `no assignment KEY`.
4. Crew `agent_read: true`, `just gen`. No crew tool of our own.

## Rules (tests: route `tests/test_agent_reads.py`, assign `tests/test_agent_reads.py`, `tl-mcp/tests/test_route_assign_tools.py`)
| Rule | Fails if |
|---|---|
| agent reads the four lists and details and the crew register, REST and MCP | still 403 |
| agent sees only the lowest class; hidden equals missing; totals drop by the hidden; a hidden assignment's key is absent from a traveler step | leak |
| five kinds of reader on each tool | walk |
| agent refused: my-work, due list, preview, every route and assign command and every POST under `/web` for travelers and assignments | opened by the view word |
| agent without the view word on the project refused | word not asked |
| crew detail shows members to an agent; no `tl assign` crew command for it | write opened |
| every tool name in `MCP_ACTIONS`; none of the four verbs confirms, refuses, accepts, answers | allow drift |

## Mutants (sentinel plus 5)
My-work back on `assign.view`; preview back on `route.view`; a tool reads with the person viewer; a tool skips `require_word`;
`agent_read` left false.

## Lists to join
`test_auth_review.py`, `test_mcp_server.py` tool sets, `test_module_tool_hooks.py`, `twin_channels.py` (Crew now answers agents),
pins. `tests/confidentiality` edits are owner edits: name them in the report. No `openapi.json` change expected.

## Gate
`just gen`; `just check`; `just gate` route, assign, tl-mcp tests, `tests/services`, `tests/confidentiality/test_rt1_walk.py`,
`test_twin_walk.py`; tl-api and tl-web files of the list with `-n 2 --dist loadfile`; `just pins`; `just gate-pg` new tests.

## Allowed paths
`provider.py`, `tl_api/routes/{route,assign}.py`, `tl_mcp/{route_tools,assign_tools,identity}.py`, route and assign `module.py`,
`schema/modules/assign/kit.yaml`, generated output, the tests and list files above, `docs/reports/P2-RT2A/S7a.md`.
Not: views, handlers, viewers, `handlers/confirm.py`. Stop if a read needs a new filter in a view.
