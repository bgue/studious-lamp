# S3: free text cannot ask whether a record is hidden, or hide what it says

kind: piece | tier: builder | review: full | Branch `p2/ready-s3` | Worktree `/home/user/wt/ready-s3` | from `p2/register`

## Read
`tl_core/text.py`, `tl_core/confidentiality.py` (`SCANNED_STREAM_TYPES`, `payload_record_ids`),
`tl_core/services/proposals.py`, `tl_mod_route/tools.py` (`refuse_ids`), ADR-0016.

## Do
1. One helper in `tl_core/text.py`: refuse text holding an id-shaped token anywhere (the pattern of `_ULID` in
   `confidentiality.py`) that has at least one letter, so a 26-digit barcode passes. Fixed message "use the record's key,
   not its address or id" (a pasted page address holds the id), nothing echoed, before any lookup.
2. Use it on the free-text fields (reason, note, location text) of the commands that write a scanned stream type: route,
   assign, techreg, awp IWP and weekly plan. Fields that are references by design keep their ids. Thread messages stay
   as they are (they tag records). List every field covered and every one skipped, with why, in the report.
3. An agent's proposal: same rule on the free text of the proposed command in `proposals.propose` (title, description,
   note, reason), so a hidden id and a never-made id answer alike.
4. Agents' text: a SECOND pattern, used only in `proposals.propose`, refuses zero-width and tag characters and, in
   one-line fields (title, note, reason), line breaks. Multi-line fields (`description`, dispatch text) allow newline and
   tab. `FORBIDDEN_TEXT`, its copies and the command models do NOT change: people's names and emoji use U+200C and U+200D,
   and modules build these commands with their own text. A refused character is shown as `U+XXXX` (`\u%04x` is ambiguous
   for five-digit tag characters).
No schema change. No command field added.

## Tests to add or extend
| Touched | Test |
|---|---|
| `text.py` | `packages/tl-core/tests/test_text.py` (id, page address, 26 digits pass, key passes) |
| `proposals.py` | `tests/services/test_proposals.py`: hidden and never-made id give the same answer |
| route, assign commands | `packages/tl-modules/route/tests/test_acts.py`, `assign/tests/test_acts.py` |
| techreg, awp commands | one test per module beside its command tests |
| agents' text | `tests/services/test_proposals.py`: each character class refused for an agent; the same text from a person is kept |

## Allowed paths
The files above, the `commands.py` of route, assign, techreg and awp, their tests, `docs/reports/P2-READY/S3.md`.

## Gate
`just check`; `just gate packages/tl-core/tests tests/services packages/tl-modules/{route,assign,techreg,awp}/tests
packages/tl-api/tests packages/tl-mcp/tests`, and the tl-web test files that post a reason (name them).
