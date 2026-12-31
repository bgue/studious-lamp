# P2-RT2A-S7a report: agents read travelers, assignments and crews

## Deviations
1. The tool files are `tl_mod_route/tools.py` and `tl_mod_assign/tools.py`, not `tl_mcp/{route,assign}_tools.py`, and the hooks name
   them: `route` and `assign` are not in `tl_core.modules.IN_TREE_SURFACES`, so a `tl_mcp.` ref stops the module from loading. Adding
   both names there (core, outside the allowed paths) was the other way; not taken.
2. Edits outside the lists the spec names: `tl-api/tests/test_routes_rt1.py` (four reads answer an agent 200, was 403),
   `test_api_registers.py` and `test_confidentiality_walk.py` (the agent's register list now holds `crews`).
3. Owner edits under `tests/confidentiality`: `twin_channels.py` (`register` values gain `crews`); `test_twin_walk.py` `_FULL` mcp
   866 -> 914 with a comment (+48: two lists, two gets by 15 keys, `crews` by 1 + 15). `test_web_imports.py` not edited.
4. No agent account can lack the view word today (every agent role holds `read`). The REST tests of "without the word" take the
   roles away by monkeypatch; the MCP tests use an actor with no account.

## PERMISSION DELTA (gate G3, owner; no approval recorded)
| What | Change |
|---|---|
| `AGENT_ACTIONS` | +`route.view`, +`assign.view` |
| `MCP_ACTIONS` | +`mcp.list_travelers`, +`mcp.get_traveler`, +`mcp.list_assignments`, +`mcp.get_assignment` |
| Guard actions, closed to agents | +`route.reconfiguration.read` (preview, due), +`assign.my_work.read` (my-work) |
| Crew register `agent_read` | false -> true (REST register routes, MCP `list_register`/`get_register_record`, CLI kit group) |
| Commands, access words, delegation, proposable | none (`pins_update --delta-only`: all +0; it does not see the rows above) |

## Person data an agent sees
- Crew: name, trade, state; members and foremen as account actor ids (`user:rob`) with from and to days. No display names.
- Assignment: `assignee_id` and `assignee_name` (account actor id; for a crew the record id, and its key and name), `offered_by`,
  `confirmed_by`, window, place, free-text reasons and line texts, and the instants: with `on_the_way_at` and `on_site_at` an agent
  sees when a named account set out and arrived. A username may hold `@`, so an account id can be an email address.
- Traveler: how many accounts recorded a step, never who; held and refused reasons.
- Record ids are in traveler and assignment replies, as over REST. No history or event read was added.
- An agent can list by `assignee` and `on`, so it can put together one person's work of a day, though `my-work` is closed (ADR-0070 d7
  allows the lists). Crews of that person need the crew register.

## Gate
`just check`: green (`event schemas are additive over the baseline (baseline stale: `just compat-update`)`; not run).
`just pins`: `pins: 19 entries, 154 s, exit 0`; `hidden-sql headroom: 13538 bytes (cap 20000, largest statement 6462)`; no pin file changed.
```
route, assign, services, rt1 + twin walks: part 1: exit 1, 4 failed, 1521 passed, 3 xfailed, 4 warnings in 1048.70s
  (the 4: test_twin_walk, the MCP call count) -> twin walk rerun: 10 passed, 4 xfailed, 4 warnings in 226.56s
tl-mcp: part 1: exit 0, 814 passed, 1 skipped in 924.74s
tl-api + tl-web files: 7 failed, 339 passed in 706.47s (deviation 2) -> the three files rerun: 118 passed in 159.14s
gate-pg, the three new test files: part 1: exit 0, 48 passed in 175.44s
test_module_hooks_api, test_k1_kit_group, test_register_second: 25 passed
```
The first gate and the tl-api run were not repeated whole after the fixes (test files only). `openapi.json` unchanged.

## Mutants
Sentinel killed (7 failed); 5/5 killed: my-work on `assign.view` (1), preview on `route.view` (1), a tool with an admin viewer (3),
a tool without `require_word` (2), `agent_read` false (1).

## Claims without a test
- On Postgres a null character in `project` makes the generic register tools answer a bare `Error executing tool` (probed once);
  keys and filters are refused cleanly. `kit_tools.py` is outside this piece. The four new tools refuse it as a missing key.
- The hidden-assignment step test forces the step statement's filter: an assignment takes its traveler's class, so no data builds one.
- The CLI crew register read by an agent is covered by the kit group's generic test, not with `crews`.

## Security review (stronger tier, 9ecc3e16f): no restricted record leaks; 2 MD, 4 LO
F1 MD the traveler of a quality issue was open to agents: now a missing one (REST, MCP). F2 MD `p2_qual_demo.py` expected 403: rows updated
(outside the allowed paths, as are both `views.py` and `test_issue_tools.py`). F3 LO null characters in keys and filters refused, the project text DEFERRED. F4 LO said above. F5 LO the
command line reads: DEFERRED. F6 LO READMEs corrected.
Re-check of f7605057c: pass. F7 LO (an `agent:` name of a person's account, dev tokens only) and F8 LO (this list) done.
