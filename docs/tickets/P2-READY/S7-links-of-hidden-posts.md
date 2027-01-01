# S7: the events of a link from a hidden post are hidden too

kind: piece | review: full (security) | size: S | base: `p2/register` | wt: `/home/user/wt/ready-s7`, branch `p2/ready-s7`

## Why
A post that tags a record the reader may not read is a 404 for that reader, and so are its links. Its events are not.
Posting "see #0001 and #0002" writes one `Link.Suggested` per record. With 0002 restricted, a reader without clearance still
gets the event for 0001 from `GET /events` and `/records/{0001}/activity`: `from_ref` is the hidden post's id, and the
event gives its author and time. Nobody has to accept the link. Found by the security review of S2 (F7, F8).

## Allowed paths
`packages/tl-core/src/tl_core/confidentiality.py` (`hidden_event_streams` only),
`packages/tl-core/src/tl_core/services/feed_queries.py`
(`_about_ids` and its callers only), `services/links.py` (`require_link_visible` only, step 3) and its call in
`tl_mod_documents/resolver.py`, `tests/services/test_link_queries.py`, `tests/services/test_feed_queries.py`, a new
`tests/services/test_hidden_post_links.py`, `packages/tl-api/tests/test_api_feed.py`, `docs/reports/P2-READY/S7.md`.
Never `tests/confidentiality`. S2 is open on a branch and changes other lines of both source files: keep the diff small, move nothing.

## Build
1. `hidden_event_streams`: a link whose either end is a feed item about a hidden record is hidden. One more query in the
   list (`cur_links` joined to `cur_feed_tags` with `kind = 'record'`, for `from_id` and for `to_id`), same chunks, same
   `about` map. No query per link. Update the docstring.
2. `_about_ids`: with `include_linked`, a `record_id` that is a feed item or a record hidden from the viewer brings no
   neighbours: the answer equals that of an unknown id. Use the filter that exists (`not_hidden_item`, `hidden_among`).
3. Added after the build: `require_link_visible` asks the same rule (`hidden_event_streams`), so accept, decline,
   retract, flag and repin of a hidden post's link answer as for an unknown id.

## Tests (red first)
- Post with one open and one restricted record, as five readers (no clearance, document controller, admin, agent, system):
  `Link.Suggested`, and after accept, decline and retract their events: absent for the first and the agent, present for
  the others, in events, record activity, history, and both webhook modes (`tl_core/webhooks/dispatch.py`).
- The same post with open records only: every event present (no over-hiding). A direct link between two open records: present.
- The post becomes hidden later (its record is restricted after posting): its link events go. Lowered again: they are back.
- `/feed?record_id=<hidden post>&include_linked=true` equals the answer for an unknown id, in status and body.
- 600 links in one call (over one chunk): right answer, and the number of statements does not grow with the links in a chunk.
Each on SQLite and Postgres. Mutants: sentinel, `from_id` branch removed, `to_id` branch removed, `kind` check removed, F8 check removed.

## Gate
The touched test files on both databases, `flock /tmp/claude-0/tl-pyright.lock just check`. The full suite runs on GitHub.
If a `tests/confidentiality` case would need another expectation, do not edit it: give file, line and the new text in the report.
