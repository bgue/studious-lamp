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

## Round 2 (security review of cceb035f9..fd548f5a9: changes requested; the rule and the acts are right, side reads are not)
One meaning everywhere: for a reader, a post that tags a record hidden from them does not exist, nor do its links.
| F | Where | Do |
|---|---|---|
| F1 MD | `feed_queries.py` `_about_ids` | The hidden check runs first, with and without `include_linked`, and returns `[]`; the callers answer as for an unknown id. Test with a link made by `AddLink` from the post (a suggested link makes no card) |
| F2 MD | `tl_core/numbering/detect.py` `suggest_chips`, `resolve_chips` | A `linked_to` that is a hidden record, or a post about one, counts as an unknown id: `link_status` null. Test both, in the service and through `POST /keys/detect` |
| F3 MD | `tl_lake/sync.py` `_VISIBLE_ENDS`, `_visible_guard`, `_purge_hidden` | The row of `cur_links` also needs both ends to pass `not_hidden_item` for the lowest reader. A row copied before its post became hidden is purged by the same pass; a post that becomes readable again brings its links back (as `_links_of` does for records) |
| F4 LO | `tl_mod_documents/reports.py` `document_register` | `stale_links` leaves out links from a hidden post |
| F5 LO | `confidentiality.py` `hidden_event_streams` | No join of links and tags: take the ends the first query already returned, then read `cur_feed_tags` once by `item_id IN (ends)`, chunks of 500. 500 links of one post with 600 tags read at most about 600 tag rows. Keep the statement-count test |
| F6 LO | `tests/services/test_hidden_post_links.py` | `flag`, `repin`, `verify`, the admin flag and retract, and `RepinDocumentLink` (`RecordNotFoundError`) join the parametrized act test |
| F7 LO | `docs/reports/P2-READY/S7.md` | Bring it up to date (max 60 lines), checks of both rounds |
F8 (an edited post's first text is readable again once the restricted tag is edited out) is S8, not here. A card in the
feed of the open record that names the hidden post goes with S2.

Allowed paths, added: `tl_core/numbering/detect.py`, `tl_lake/sync.py`, `tl_mod_documents/reports.py`, and the test files of
those three. Mutants: sentinel, and one per F1 to F4. Gate: touched files on both databases, `just check`.
