# B-T02: proposals page, read only

Status: ready | Tier: ticket (cheapest) | review: full | Labels: tui, tests | Depends on: B-T00, B-T01
Branch `p2/register-web-b-t02` off `p2/register-web-b-t00`, then merge `p2/register` into it (waits for B-G1)
Worktree `/home/user/wt/web-b-t02`

## Goal
`/web/p/{project}/proposals` lists the project's pending agent proposals (`?status=all` for every status); the panel says
what one would do. No Accept, Reject or any other button.

## Interfaces
Model: `pages/requisitions.py`. `LOG_NAME = "Proposals"`, `HIDE_FORBIDDEN = True`, `register("proposals", ...)`.
Read: `client.list_proposals(f"project:{project}", status="pending", all_statuses=<?status=all>, limit=500)`.
`ProposalView` (`tl_core/proposals/types.py`): `proposal_id, tool, agent, command_type, command (dict), summary, status,
decided_by, reason, seq, intent`. Do not import it outside `if TYPE_CHECKING`.
Columns `("Number", "Summary", "State", "Agent")`; Number is `P<seq>`; `row_key` is `proposal_id`; `row_record` is
`(f"P{seq}", summary)`; `row_open_key` returns `None`; `actions_for` returns `[]`; State is the status word capitalised;
Agent and `decided_by` go through `present.display.actor_label(self.labels, ...)`.
Panel lines: `P<seq> · <summary>`, state, agent, what (`command_type` split into words), `decided by`, `reason`, intent
when set, and "Accept or reject it with the command line." for a pending one. In `self.technical` only, add
`proposal_id`, `tool` and the command fields as `name: value`.
`kept_query()` returns `{"status": "all"}` when asked. Summary: `N proposals · from the oldest 500 filed` (the
read cuts before its class filter, so the page cannot know whether it was cut).

## Context (read these, nothing else)
- `src/tl_web/pages/requisitions.py`, `src/tl_web/log.py` (class `WebLog`), `tests/test_web_requisition_log.py`
- `packages/tl-api/tests/test_api_proposals.py` lines 1 to 45 (how to file one)

## Allowed paths
- `packages/tl-web/src/tl_web/pages/proposals.py`, `packages/tl-web/tests/test_web_proposals.py` (create),
  `docs/reports/P2-WEB/B-T02.md`

## Acceptance
```
just check
uv run pytest packages/tl-web/tests/test_web_proposals.py packages/tl-web/tests/test_web_confidentiality_walk.py packages/tl-web/tests/test_web_plain_walk.py -q
```
## Tests to add
Rows and `?status=all`; a proposal on a restricted record is in no row or count for a plain reader and its panel equals the
unknown number's 404; a reader without `proposal.read` gets the 404 for page and panel; `<script>` in a summary is
escaped; no `<button>` in `#log-panel` or `#log-actions`; plain mode shows no proposal id.

## Escalation triggers
- `list_proposals` needs a filter of our own to hide a row: stop (that is a security finding).
