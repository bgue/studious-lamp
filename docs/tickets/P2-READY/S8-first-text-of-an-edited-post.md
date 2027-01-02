# S8: the first text of an edited post stays hidden

kind: piece | review: full (security) | size: S | base: `p2/register` | wt: `/home/user/wt/ready-s8`, branch `p2/ready-s8`

## Why
The events of a post follow the tags it has TODAY. A post that tagged a restricted record and was edited so that it no
longer does is readable again, and so is its first event `Feed.Posted` with the old text and the old tag (S7 review F8).

## Rule
An event of a `core.ActivityPost` stream is hidden from a reader when the post is hidden today (as now) OR when a tag of
that event's OWN payload names, by its resolved record id, a record the reader may not read. Only the tags count. The body
is never scanned: a typed id would then tell whether it is such a record (S3). Do not add the stream to
`SCANNED_STREAM_TYPES`, which scans the whole payload.

## Allowed paths
`packages/tl-core/src/tl_core/confidentiality.py` (the event rule only; S2 is open on a branch and changes other lines:
keep the diff small, move nothing), every other place that decides on one event and does not use it (find them: webhooks,
`GET /events`, activity, history, `tl_lake/sync.py` bronze, exports, MCP), their tests, a new
`tests/services/test_edited_posts.py`, `docs/reports/P2-READY/S8.md`. Never `tests/confidentiality`, pins or baselines.

## Build
1. List in the report every read that returns post events or their text, with the rule it uses today.
2. One function for the rule, used by all of them, in chunks: no query per event.
3. Lake: an event copied before its record became restricted follows the existing rule for records (bronze keeps it until
   `tl lake rebuild`); a post event hidden from the lowest reader at copy time is never copied.

## Tests (red first, both databases)
- Posted with a tag on a restricted record, then edited without it, as five readers (no clearance, document controller,
  admin, agent, system): the first event absent for the first and the agent, present for the others; the edit event and the
  post as shown present for all.
- Posted open, edited to tag a restricted record, edited back: only the middle event is hidden.
- The record is restricted after the post, then lowered: hidden, then back.
- An id typed in the body, of a hidden and of a never-made record: the event shows to everyone, alike.
- A post with open records only, and a retracted one: as before. 600 events in one call: statements do not grow in a chunk.
Mutants: sentinel; the own-tags branch removed; the body scanned; the chunk; the lake branch.

## Gate
Touched test files on both databases, `flock /tmp/claude-0/tl-pyright.lock just check`. The full suite runs on GitHub. A
`tests/confidentiality` case that needs another expectation: do not edit it; file, line and new text in the report.
