# S2: a feed card tells each reader only what they may read

kind: piece | tier: builder | review: full | Branch `p2/ready-s2` | Worktree `/home/user/wt/ready-s2` | from `p2/register`

## Read
`tl_core/feed/cards.py`, `tl_core/projection/feed.py`, `tl_core/services/feed_queries.py`,
`tl_core/confidentiality.py` (`not_hidden_item` and its callers), ADR-0016.

## Do
1. Projector: a card's record tags are one row per (card, record, event): `tag_row_id` carries the event `seq`, so the
   events of a card can be told apart. Post tags unchanged. No schema change.
2. Visibility: a card is hidden only when it has record tags and every tagged event of it has a hidden record. A link
   event is hidden when either end is. A post keeps today's rule. Check every caller of `not_hidden_item`.
3. At read: a card with record tags counts and lists only readable events: count = distinct records, for `Link.*` the
   number of events; summary rendered from that count; `record_ids` and `labels` hold no hidden id. A card without record
   tags keeps its stored count. Its shown time is that of its latest readable event (read from the ledger by `seq`).
4. At read, unfiltered list only: merge neighbouring cards with the same actor and event type whose first events are
   within `CARD_WINDOW_SECONDS` once hidden items are gone. Never merge policy cards or across a visible post. Paging
   (`next_before`) keeps working: a page may hold fewer than `limit` items.
5. `Enrichment.*` and `Action.*` events name their record: from the payload (`target`, `targets`) or, where the payload
   has none, from `cur_enrichment_value` / `cur_action_invocation_target` (as `File.*` reads `cur_files`). A rebuild of
   the feed alone and of everything give the same rows.
6. Wording: a phrase for every event type that can make a card; the fallback reads as words (no `threadassigned`). A
   test walks the event catalog and fails on a card summary built by the fallback from a run-together name.

## Tests to add or extend
| Touched | Test |
|---|---|
| `feed/cards.py` | `packages/tl-core/tests/test_feed_cards.py` |
| `projection/feed.py` | `tests/property/test_feed_projection.py` (rebuild equals live, new tag rows) |
| `services/feed_queries.py`, `confidentiality.py` | `tests/services/test_feed_queries.py`: five kinds of reader; hidden extends, hidden splits, all hidden, hidden link end, paging, record filter |
| enrichment and action subjects | `tests/integration/test_int_projectors.py` |
| API and web answers | `packages/tl-api/tests/test_api_feed.py`, `packages/tl-web/tests/test_web_feed.py` |
| completion, post links | `tests/services/test_feed_completion.py`, `test_feed_post.py` stay green |

Mutants: card hidden when one event is hidden; count over all events; hidden id left in `record_ids`; merge across a post.

## Allowed paths
The four source files above, `tl_core/services/feed.py`, `feed_completion.py`, `link_queries.py` (callers only), the
tests above, pins that break only by this (list them), `docs/reports/P2-READY/S2.md`.

## Gate
`just check`; `just gate packages/tl-core/tests tests/services tests/property tests/integration packages/tl-api/tests
packages/tl-web/tests`; `just gate-pg` on the same.
