# T1: terminal and CLI print the shown state

Status: ready once S1 is merged | Tier: ticket (cheapest) | review: full | Labels: tui, cli, tests | Depends on: S1
Branch `p2/ready-t1` off `p2/register` | Worktree `/home/user/wt/ready-t1`

## Goal
The embedded terminal and the CLI, which read records without the API, say `Lapsed` for a lapsed permit. (Over a
server the terminal already does: S1 changed the routes. Link list, trace, picker and palette are done in S1.)

## Interfaces (from S1; read `tl_core/shown_state.py` for the exact helper)
`shown_states(conn, [(record_id, record_type)], now) -> {id: state}`; `now` is `tl_core.util.utcnow()` read before
the record read. Only a printed value changes; nothing passed to a command.

## Changes
| File, place | What |
|---|---|
| `tl_tui/embedded.py` `list_records`, `query_records`, `get_record`, `get_record_by_id` | set `status` in the returned envelope(s), one helper call per method, inside the same `uow` |
| `tl_cli/record.py` `show` | the `status:` line |
| `tl_cli/wf.py` `show` | the `state:` line prints the helper's value when it has one, else `found.state` |
| `tl_tui/widgets/workflow_menu.py` `header_text` | leave out `(since <time>)` when `permit_text.dates_stored_state(status.state_label)` is false |
This covers the record grid, context panel, details tab and record screen: all read through those four methods.
Do not change the other `embedded.py` callers of `queries` (files, forms, metadata).

## Context (read these, nothing else)
- `packages/tl-tui/src/tl_tui/embedded.py` lines 505 to 565; `widgets/workflow_menu.py` lines 20 to 45
- `packages/tl-tui/src/tl_tui/permit_text.py` lines 88 to 100
- `packages/tl-cli/src/tl_cli/record.py` lines 150 to 170; `wf.py` lines 85 to 115
- `packages/tl-testkit/src/tl_testkit/permits/permit_world.py` (`active_many`, `at`)

## Allowed paths
- the four source files; `packages/tl-tui/tests/test_embedded_shown_state.py` (create),
  `packages/tl-cli/tests/test_cli_shown_state.py` (create), `docs/reports/P2-READY/T1.md`

## Acceptance
```
just check
uv run pytest packages/tl-tui/tests/test_embedded_shown_state.py packages/tl-tui/tests/test_embedded_client.py packages/tl-cli/tests/test_cli_shown_state.py packages/tl-cli/tests/test_cli_wf.py -q
```
## Tests to add
Each of the four client methods and both commands on a lapsed permit reads Lapsed and on a current one Active;
`tl wf show` of a non-permit is unchanged; `header_text` for `Lapsed` has no `since`; a hidden permit reads as missing.
Patch `utcnow` where the file under test reads it.

## Escalation triggers
- A screen or command that prints a permit's stored state and is not in the table: stop and name it.
- A snapshot outside Allowed paths breaks for another reason than the word Lapsed: stop.
