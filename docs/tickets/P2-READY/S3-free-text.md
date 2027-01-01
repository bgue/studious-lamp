# S3: free text cannot ask whether a record is hidden, or hide what it says

kind: piece | tier: builder | review: full | Branch `p2/ready-s3` | Worktree `/home/user/wt/ready-s3` | from `p2/register`

## Read
`tl_core/text.py`, `tl_core/confidentiality.py` (`SCANNED_STREAM_TYPES`, `payload_record_ids`),
`tl_core/services/proposals.py`, `tl_mod_route/tools.py` (`refuse_ids`), ADR-0016.

## Do
1. One helper in `tl_core/text.py`: refuse text holding an id-shaped token anywhere (the pattern of `_ULID` in
   `confidentiality.py`). Fixed message, nothing echoed, before any lookup.
2. Use it on the free-text fields (reason, note, location text) of the commands that write a scanned stream type: route,
   assign, techreg, awp IWP and weekly plan. Fields that are references by design keep their ids. Thread messages stay
   as they are (they tag records). List every field covered and every one skipped, with why, in the report.
3. An agent's proposal: same rule on the free text of the proposed command in `proposals.propose` (title, description,
   note, reason), so a hidden id and a never-made id answer alike.
4. Extend `FORBIDDEN_TEXT` with zero-width and tag characters. `clean_text` on the one-line fields an agent proposes:
   `CreateRecord.title`, `AddLink.note`, `ChangeSetting.reason`, `TransitionWorkflow.reason`, intent `why`. Multi-line
   fields (`description`, dispatch text) allow newline and tab and refuse the rest.
No schema change. No command field added.

## Tests to add or extend
| Touched | Test |
|---|---|
| `text.py` | `packages/tl-core/tests/test_text.py` |
| `proposals.py` | `tests/services/test_proposals.py`: hidden and never-made id give the same answer |
| route, assign commands | `packages/tl-modules/route/tests/test_acts.py`, `assign/tests/test_acts.py` |
| techreg, awp commands | one test per module beside its command tests |
| core commands | `tests/services/test_proposals.py`, `test_link_commands.py` |

## Allowed paths
The files above, the `commands.py` of route, assign, techreg and awp, `tl_core/intent.py`, `services/{commands,links,
workflow,settings}.py`, `threads/dispatch.py`, their tests, `docs/reports/P2-READY/S3.md`.

## Gate
`just check`; `just gate packages/tl-core/tests tests/services packages/tl-modules/{route,assign,techreg,awp}/tests
packages/tl-api/tests packages/tl-mcp/tests packages/tl-web/tests`.
