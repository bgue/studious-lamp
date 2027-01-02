# S10: a card names every record its event names

kind: piece | tier: builder | review: full | Branch `p2/ready-s10` | Worktree `/home/user/wt/ready-s10` | from `p2/ready-t4`
Increment security review F1 (MD): an event of a scanned stream that names a restricted record is hidden in `/events`
and shown as a card in `/feed`. Example: restrict a document, `PinIwpDocument` it to an IWP. For the lowest viewer the
`IWP.DocumentPinned` event is hidden; the feed still says "mokafor pinned a document to an IWP", with no record id.

## Read
`tl_core/projection/feed.py` (`_subjects`, `_cards`), `tl_core/feed/cards.py` (`subjects_of`, `disposition`),
`tl_core/services/feed_queries.py`, `tl_core/confidentiality.py` (`SCANNED_STREAM_TYPES`, `named_record_ids`,
`payload_record_ids`, `hidden_answer_templates`, `hidden_event_streams`), the reader rule of events
(`tl_core/integration/visibility.py` and what `/events` calls), ADR-0016 section 4, `docs/reports/P2-READY/S2.md`.

## The invariant (this is the piece)
For every card, every viewer: `event_count` equals the number of the card's events which that viewer may read in
`/events`; a card with none is absent. Cards of events that no class rule can hide keep today's behaviour.

## Change
- For an event whose `stream_type` is in `SCANNED_STREAM_TYPES`, the tags are what today's rules give, then the
  stream's own record, then `named_record_ids(stream_type, payload)`; no repeats, a stable order. This holds for cards
  with a `feed_policy` too (today only the stream's record).
- Live and rebuilt tags must be equal (feed alone and all). So do not decide by a look in a table another projector may
  not have filled yet, unless you show both orders give the same.
- `record_ids` of a card answer must hold only ids of records the reader may read, and no id that is not a record
  (a payload may hold a file, event or step id): leave such ids out at read, in `feed_queries.py`. A reader's screens
  must not print a raw id or a longer list than is useful; say in the report what a card of each scanned type now names.
- A proposal with the answers of a restricted form template is judged by the template (`hidden_answer_templates`):
  check that its card follows the event; if it cannot with tags alone, say so, do not widen the piece.
- No schema, route, response field or event change. `just rebuild-projections feed` is already asked for by S2; its
  runbook line stays true.

## Tests
- `tests/services/test_feed_card_invariant.py` (create): a small ledger with one event of each scanned stream type that
  gives a card (IWP, weekly plan, transmittal, register item, traveler, assignment, counter, proposal as far as they
  give cards), each once naming a restricted record and once an open one; the invariant for LOWEST, a cleared person
  and the system viewer; the example above by name; bursts that mix hidden and open events; live tags equal to tags
  after a rebuild of the feed and after a rebuild of all. SQLite and Postgres.
- Existing: `tests/services/test_feed_*.py`, `packages/tl-core/tests/*feed*`, `packages/tl-api/tests/test_api_feed.py`,
  feed pages of `tl-web` and `tl-tui` by file, `tests/confidentiality/test_rt1_walk.py`, `test_twin_walk.py`.

## Allowed paths
The four core files above, the tests above that are not protected, the `/feed` row of `docs/adr/0016-*.md`,
`docs/build-spec/DEFERRED.md` (feed rows), `docs/reports/P2-READY/S10.md`. Nothing in `tests/confidentiality`: a red test
there is returned with the exact lines. Statement-count pins that change: list old and new.

## Gate
`just check`; the files above on SQLite, the new file and `test_feed_*` on Postgres.
