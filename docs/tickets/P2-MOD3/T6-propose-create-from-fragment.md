# P2-MOD3-T6 (plan id M6) — MCP tool `propose_create_from_fragment`

Status: ready (r3, 2026-12-14; checklist run: one tool over the `propose_requisition` pattern, 3 files; MCPREAD S1 is merged into p2/mod3)
Tier: haiku
review: full
Labels: mcp, security
Depends on: S1, MCPREAD S1 (both in the tree)
Branch: `p2/mod3-t6-propose-create-from-fragment`

## Goal
An agent files `propose_create_from_fragment` over MCP; a pending proposal holding one `CreateFromFragment` appears in the review queue; nothing is written until a person who holds `models.annotate` and the target's own word accepts it, and the accepting person is the actor. Agents attach no photo and no snapshot in v1 (no such parameter).

## Registry lines already committed by the supervisor (D8; do not redo, they are why four pins are red today)
`module.py`: the proposable row has `agent_tool=True`. `tools.py`: `MODELS_MCP_ACTIONS` holds `mcp.propose_create_from_fragment` (the allow line, gate 8; `95` at the merge). Pins already moved: `test_tools.py`, `test_module_spec.py`, `test_create_from_fragment.py`, `test_mcp_server.py` (`TOOLS`), `test_mcp_write_tools.py` (the proposing set). Your tool makes `test_mcp_write_tools.py`, `test_mcp_server.py` and `test_module_tool_hooks.py` green again. The twin walk `_FULL` mcp 834 does NOT move (propose tools are not walked); assert it in the report by running nothing: say that the file is untouched.

## Brief references (pasted)
> ADR-0033 decision 3: "An agent calls the MCP tool `propose_create_from_fragment`, which files a proposal holding the command; agents attach no photo in v1." Sec B: an agent never holds `models.annotate`; a proposal runs as the accepting person. Sec1: hidden and missing model answer alike.
> `propose_requisition` (`tl_mcp/requisition_tools.py`) is the pattern: `guarded`, build the command with `model_validate`, `proposals.submit`, `_result(view)`.

## Interfaces (verbatim from the tree)
```python
# tl_mod_models/create_from_fragment.py
class CreateFromFragment(_Strict):  # actor, source, scope (project:<id>), intent?, then:
    target_command: str   # RaiseRequisition | RaisePunchItem | RaiseTechnical | PlanInspection else ValueError(MSG_TARGET)
    target_args: dict[str, Any]   # the target's fields; a reserved name is ValueError(MSG_RESERVED_ARG)
    fragment: str (1..MAX_FRAGMENT); viewpoint: ViewpointInput | None; snapshot_upload_id: None here
# tl_mod_models/resolve.py: resolve_fragment(uow, project, text, *, viewer) -> Resolved | None  (None for every refusal)
# tl_mod_models/tools.py (existing): _require_view(ctx, uow, project); _scope(project); register_models_tools(server, ctx)
# tl_mcp.write_tools: PROPOSES, Summary, _result(view);  tl_mcp.intent_param: IntentParam
# tl_core.services.proposals: submit(factory, *, tool, agent, command, summary) -> view;  source_for(actor)
```
The target's own argument check and the resolve run again at accept time (S1); the tool does not duplicate the target check. It does resolve once at propose time so an agent that names a hidden or missing model gets the one text and no proposal.

## Context (read these, nothing else)
- `packages/tl-modules/models/src/tl_mod_models/tools.py`
- `packages/tl-mcp/src/tl_mcp/requisition_tools.py` (lines 176-275: `propose_requisition_impl`, and the `propose_requisition` registration at the end)
- `packages/tl-modules/models/src/tl_mod_models/create_from_fragment.py` (lines 85-140: the command model and the texts)
- `packages/tl-mcp/tests/test_models_tools.py` (the `agent` fixture, `Setup`, `refusal_text`)
may explore: none

## Allowed paths
- `packages/tl-modules/models/src/tl_mod_models/tools.py`
- `packages/tl-mcp/tests/test_models_tools.py` (update the three-tools pins; add nothing else here)
- `packages/tl-mcp/tests/test_models_propose.py` (create)
- `docs/reports/P2-MOD3/T6.md` (create)
Nothing else, `module.py` and the other pins included (they are done).

## Steps
1. In `tools.py` add `propose_create_from_fragment_impl(ctx, *, project, target_command, target_args, fragment, viewpoint, intent, summary)`: inside `ctx.factory(True)`, `_require_view`, then `resolve_fragment(uow, project, fragment, viewer=confidentiality.current_viewer())`; `None` raises `ValueError(REFUSAL_TEXT)` (import it from `tl_mod_models.resolve`; the fixed text, nothing of the input). Then build `CreateFromFragment.model_validate({...})` with `actor=ctx.actor`, `source=proposals.source_for(ctx.actor)`, `scope=f"project:{project}"`, no `snapshot_upload_id`, and `proposals.submit(ctx.factory, tool="propose_create_from_fragment", agent=ctx.actor, command=command, summary=summary or f"Create {target_command} at {resolved.label}")`; return `_result(view)`. Pass the label only from the resolved row (it is already cleaned).
2. In `register_models_tools` add `@server.tool(annotations=PROPOSES) def propose_create_from_fragment(project: Project, target_command: Literal[...four...], target_args: dict[str, Any], fragment: Annotated[str, Field(min_length=1, max_length=MAX_FRAGMENT)], viewpoint: ViewpointInput | None = None, intent: IntentParam = None, summary: Summary = None) -> ProposalResult`, wrapped in `guarded(ctx, "propose_create_from_fragment", resource_name("models", project))` as the reads are. A docstring that says what it does for an agent: files a proposal, nothing changes until a person accepts, the person becomes the actor, no photos.
3. Update `test_models_tools.py`: the pins that say "three tools, all read-only" now say three reads plus the one proposal (`PROPOSES` hints, not read-only); the "no tool writes" test keeps its meaning (no tool writes; the proposal files only).

## Acceptance
```
just check
just gate packages/tl-mcp/tests/test_models_propose.py packages/tl-mcp/tests/test_models_tools.py packages/tl-mcp/tests/test_mcp_write_tools.py packages/tl-mcp/tests/test_mcp_server.py packages/tl-mcp/tests/test_module_tool_hooks.py packages/tl-modules/models/tests/test_tools.py packages/tl-modules/models/tests/test_module_spec.py packages/tl-modules/models/tests/test_create_from_fragment.py
```
Expected: all pass. Save the summary: `mkdir -p .gate` then `| tee .gate/summary.txt`.

## Tests to add (`test_models_propose.py`)
- The tool is registered, its hints are `PROPOSES` (not read-only), its action is in `MCP_ACTIONS`; the agent files a proposal for a punch item at a public model: status pending, nothing written (record and Viewpoint counts unchanged).
- A person with `models.annotate` and the target's word accepts it: record, `xref`, one Viewpoint; every event of the new record has the accepting person as actor, never the agent; the agent holds no `models.annotate` (no `command.CreateFromFragment` in the agent or MCP action sets).
- Five readers as the accepting person (`user`, `controller`, `admin`, `system`, and the agent token for the filing): a restricted model gives the agent the one `REFUSAL_TEXT` and no proposal, byte-equal to a missing model.
- A target outside the four, a `target_args` that names `actor` or `psets`, and a viewpoint over the cap are refused with the fixed texts of S1 and no proposal.
- The agent with no `models.view` is refused with the one text and reads nothing (copy the pattern of the existing "without the word" test).

## Report requirements
Standard, 60 lines, plus the gate summary line and the sentence: `test_twin_walk.py` untouched, mcp 834 unchanged.

## Escalation triggers
Stop and report *Blocked* if: `proposals.submit` refuses the command for a reason outside the interfaces above; the agent cannot reach the tool through the real authorizer (name the action); a test outside the named gate breaks; a change outside Allowed paths looks needed.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
