# P2-SCH2-T05 — MCP read tools for certified schedules

Status: merged r6 (0713afe; orchestrator ruling r6 D23: the actions are NOT listed in identity.py, agents stay closed). Was: dispatched r5 (re-read against merged T01 and T04; Q6 default applied by the orchestrator: build now; D20, D21)
Tier: haiku
Kind: ticket
Review: full
Labels: mcp, confidentiality
Depends on: T01 merged (the hook `tl_mod_schedule.certified_tools:register_certified_tools` and its stub exist from S2)
Branch: `p2/sch-t05-mcp-tools`
Worktree: `/home/user/wt/sch/t05` (from `p2/sch`)

## Goal
`certified_tools.py` registers four read-only tools that return the T01 models. They are **closed to agents** until the
orchestrator lists the actions in `packages/tl-mcp/src/tl_mcp/identity.py`; this ticket exports the names and does not edit
that file.

## Rules
- Tools: `list_certified_schedules(project, schedule?, kind?, status?, as_of?, limit?, offset?)`,
  `get_certified_schedule(project, schedule, number)`, `list_certified_activities(project, schedule, number, limit?, offset?)`,
  `list_certified_relationships(project, schedule, number, limit?, offset?)`; each returns the matching `certified.py` model.
  Same bounds as the routes (`limit` 1 to 5000, a violation is a refusal, never clamped).
- Export `CERTIFIED_MCP_ACTIONS: frozenset[str]` = the four `mcp.<tool>` action names (exactly as `FORMS_MCP_ACTIONS` is exported
  by `tl_mod_forms.tools`, so `identity.py` can OR it in). Do not add them to `identity.py`; the report says so and names the one line the orchestrator adds.
- Each tool body runs inside `guarded(ctx, "<tool>", resource_name(...))` from `tl_mcp.errors` (pattern of `schedule_read_tools.py`;
  import `READ_ONLY`, `Project`, `Schedule` from `tl_mcp.schedule_read_tools`, `ctx.factory(True)` for the read). The closed
  authorizer is the only entry check: agents hold no module word, so there is no `schedule.view` check here (D21). A missing or
  other-project item is `certified.py`'s one `ScheduleNotFoundError` text `no such certified schedule`, which `guarded` passes on.
- Reads only; no resource, no prompt (module resources are refused); no write tool, no `propose_` tool.

## Context (read these, nothing else)
- `packages/tl-modules/schedule/src/tl_mod_schedule/certified_tools.py` (the S2 stub), `certified.py`
- `packages/tl-mcp/src/tl_mcp/schedule_read_tools.py` lines 1-120 (`McpContext`, `guarded`, registration shape)
- `packages/tl-modules/forms/src/tl_mod_forms/tools.py` (an exported `*_MCP_ACTIONS`; read only the export and one tool)
- `packages/tl-mcp/tests/test_module_tool_hooks.py` `test_a_module_tool_is_closed_until_its_action_is_allowed` (an `authorize_hook` that allows a set of actions; `McpHarness.build(tmp_path, authorize_hook=...)`), `test_mcp_schedule_tools.py` lines 1-60 (`ScheduleWorld(harness.db, tmp_path / "objects")`, `world.certify(id, kind, at=...)` as `three_published` in `test_certified_views.py`)
may explore: `packages/tl-mcp/tests/`

## Allowed paths
- `packages/tl-modules/schedule/src/tl_mod_schedule/certified_tools.py` (edit)
- `packages/tl-mcp/tests/test_certified_mcp.py` (create)
- `packages/tl-mcp/tests/test_mcp_server.py` and `packages/tl-mcp/tests/test_module_tool_hooks.py`: only the four new tool names in the
  pinned name sets (`READING`, `OLD_TOOL_NAMES`), one comment each; list both in the report
- `docs/reports/P2-SCH2/T05.md` (create)

## Acceptance
```
uv run ruff format --check packages/tl-modules/schedule packages/tl-mcp/tests/test_certified_mcp.py
uv run ruff check packages/tl-modules/schedule packages/tl-mcp/tests/test_certified_mcp.py
uv run pyright packages/tl-modules/schedule packages/tl-mcp/tests/test_certified_mcp.py
just gate packages/tl-mcp/tests/test_certified_mcp.py packages/tl-mcp/tests/test_mcp_server.py packages/tl-mcp/tests/test_module_tool_hooks.py
```

## Tests to add (`test_certified_mcp.py`)
1. The four tools appear in the tool list; each returns the same rows as the view for the same arguments.
2. An agent whose actions do not include them is refused before any read (closed by default); with the four actions added to
   the test identity only (not to `identity.py`), the reads succeed.
3. The twin: another project, an unknown schedule, an unknown number and the list with `schedule="NOPE"` (D16) give the same refusal
   text. No word test: that gate is the routes' (T03, T04).
4. `limit=5001` is refused, not clamped; `CERTIFIED_MCP_ACTIONS` equals the registered tool names with the `mcp.` prefix.

## Report requirements
Standard report; the last line names the `identity.py` line for the orchestrator.

## Escalation triggers
- Stop and write *Blocked* if a tool needs an edit in `tl-mcp` source.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
