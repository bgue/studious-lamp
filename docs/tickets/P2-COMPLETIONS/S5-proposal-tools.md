# S5 the agent tools `propose_system` and `propose_members`

kind: piece | review: full (agent surface) | Branch: `p2/register-comp-s5` | Depends on: S3 merged; may run beside S4a |
Stop: 170 production lines
Not a ticket: it fails the checklist on question 5 (the allow line in `identity.py` is authorization) and question 4 (more
than 5 files). Gates: G2 (agent proposal tools; Q28 stays open). Pending; do not record approval.
Contract: ADR-0090 d11 (these two are proposable, no other completions command is), ADR-0014 section 8. Lines at `7ad10cb9b`.

## Goal
Demo clause 8: an agent files a pending proposal for a subsystem, and one for its members; a person accepts each.

## Facts
- The rows exist: `CreateSystem` (`propose_tool: propose_system`) and `AssignMembers` (`propose_members`) in
  `schema/modules/completions/kit.yaml`, both `eligible`. The tool modes are listed already (`test_mcp_write_tools.py:476`).
- Precedent, followed line by line: `packages/tl-mcp/src/tl_mcp/issue_tools.py` (commit `aad20a58c`): a `*_MCP_ACTIONS` set,
  `propose_..._impl`, `register_...`, `guarded`, `_result`, `Summary`, `IntentParam`; its line in `identity.py:121`; the `tools=`
  entry of the module spec (`quality/module.py:271`).
- `proposals.submit` runs the command dry as the agent first (`services/proposals.py:801`), so a refusal of S2 or S3 reaches the
  agent at once in its own words, read as the agent's viewer. Accepting runs it as the person, under that person's word.
- Agents read the systems register already (`agent_read: true`; `list_register`, `get_register_record`, no computed tables).

## Build
`packages/tl-mcp/src/tl_mcp/completions_tools.py`, `COMPLETIONS_MCP_ACTIONS = {"mcp.propose_system", "mcp.propose_members"}`.
| Tool | Inputs | Command |
|---|---|---|
| `propose_system` | `project`, `kind` (system, subsystem), `key` (1..64), `title` (1..200), `parent_key` or none, `summary`, `intent` | `CreateSystem`; default summary `Create {kind}: {key}` |
| `propose_members` | `project`, `system_key`, `tags` (list of 1..100 tag numbers), `summary`, `intent` | `AssignMembers` with the numbers joined by line ends; default summary `Assign {n} tags to {system_key}` |
- `parent_key` and `system_key` are resolved with `get_record` in the project's scope as the agent. Unknown, hidden, voided, of
  another type or of another project: one text, `no record with that key`.
- A tag number holding a comma or a line end is refused by the input model (it would become two tags); so is a blank one.
- The tool adds no check of a tag and no word about one: what is refused is the command's refusal.
- The default summary names no tag. The proposal itself stores the tag numbers as text, and the filter of a proposal's readers
  works on record ids (STATE F1): not reachable while no tag has a class. Do not try to solve it here; repeat it in the report.
- The docstrings say that nothing is made now and that a person accepts in the review queue. No tool removes members,
  generates ITRs, records, confirms, waives or signs.
- `module.py`: `tools=("tl_mcp.completions_tools:register_completions_tools",)`. `identity.py`: the import and one line.
  `tl-mcp` gains the dependency `tl-mod-completions` (`uv lock`).
- Module README and `docs/modules/completions/README.md`: one line each.

## Tests (`packages/tl-mcp/tests/test_completions_tools.py`; rig as `test_issue_tools.py`, databases as it does)
- A subsystem proposal makes no record; `uma` accepts; the subsystem and its turnover traveler exist with `uma` as creator. Then
  a members proposal for it; accepted; the links have source `module`.
- A person without `completions.system.edit` cannot accept either; nothing is written.
- Unknown key, another project's key, a tag's key in place of a system: the one text, no proposal filed. A hidden system answers the
  same (real filter, a `ConfidentialSource` stood in for `completions.System`).
- A tag already in a subsystem, unknown or restricted: refused at filing; unknown and restricted answer the same bytes.
- Members for a system whose proposal is still pending: `no record with that key` (the demo accepts the first, then files the second).
- An accepted proposal whose tag joined another subsystem meanwhile is refused and changes nothing.
- The server's tools with `system` or `member` in the name are exactly these two; an agent token posting `CreateSystem` or
  `AssignMembers` to the API is refused.
- One sentinel and at most 2 mutants: drop the type check of the key; drop the comma check.

## Command lists the two join
`packages/tl-mcp/tests/{test_mcp_server,test_module_tool_hooks,test_intent_param}.py`; the comment in
`test_mcp_write_tools.py:476`; the references `just gen` writes. Run `git grep -l propose_issue` once for another.

## Gate paths
`uv lock && uv sync --all-packages`; `just gen`; `just check`; `just gate packages/tl-mcp/tests
packages/tl-modules/completions/tests tests/tools`; `just gate-changed`; `just pins`.

## Allowed paths
`packages/tl-mcp/src/tl_mcp/{completions_tools,identity}.py`, `packages/tl-mcp/pyproject.toml`, `packages/tl-mcp/tests/**`,
`packages/tl-modules/completions/src/tl_mod_completions/module.py` (the `tools=` line), the two READMEs, `uv.lock`, generated
output, `docs/reports/P2-COMPLETIONS/S5.md`. S4a also edits `uv.lock` and the module docs: whoever merges second runs `uv lock`
again after the merge, never by hand. Not the model or drawing viewers, not `packages/tl-web/tests/test_web_imports.py`.

## Stop
Past 170 lines; if a proposal could be accepted by a delegation without a person (Q28); or if a permission or confidentiality
question comes up that this spec does not answer.
