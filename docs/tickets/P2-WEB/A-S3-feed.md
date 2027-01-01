# A-S3: the feed page, read only

kind: piece | tier: builder | review: full (security) | Branch `p2/register-web-s3` | Worktree `/home/user/wt/web-s3` | After A-T02

## Goal
`GET /web/p/{project}/feed` shows the project's posts and cards, newest first: where a muted notice falls back to. No posting.

## Context
Stub `src/tl_web/pages/feed.py`. Read (A-T02): `client.feed_page(scope, item_type=None, limit=50, before_seq=None)` returns
`tl_core.services.feed_queries.FeedPage` (`items`, `labels`: record id to key, `next_before`). Items (`tl_core/feed/types.py`, abridged):
```python
class FeedItem: id: str; item_type: Literal["post","card"]; scope: str; actor: str; at: datetime; seq: int
    summary: str; importance: Importance; record_ids: tuple[str, ...]; event_count: int; retracted: bool; reactions: dict[str,int]
```
Terminal rendering to follow (do not import it, it is a textual widget): `tl_tui/widgets/feed_pane.py` `author_text`, `item_text`,
`labels_suffix`. Names and plain text: `present.load_labels(present.as_client(client), scope, ("core.Record",))`, `present.display`.
Time: minutes, `YYYY-MM-DD HH:MM UTC`. `tl_core` may be imported only under `TYPE_CHECKING` (`test_web_imports.py`).

## Do
- `templates/feed.html` (extends `base.html`): the "Today" link as on logs, one `<article class="tl-card">` per item: author, time,
  text (autoescaped, no links made from the text), high importance marked in words, one link per `record_ids` that has a label, to
  `/web/p/{project}/records/{id}` with the label as its text. A record id with no label shows nothing.
- `?type=post|card` filters (other values: absent). `?before=<int>` for the older page; "Older" link when `next_before`.
- A bad project id is the one 404. A `ForbiddenError` is the one 404. No `q`, `sel` or other query value is echoed.
- The page adds no filter of its own and shows no count of hidden items.

## Allowed paths
`pages/feed.py`, `templates/feed.html`, `present.py` (re-exports only), `static/tl.css` (`.tl-card` rules only if missing),
`tests/test_web_feed.py` (new), `docs/reports/P2-WEB/A-S3.md`.

## Tests
With the `world` fixture of `tests/conftest.py`: five readers (`bob`, `ctl`, `boss`, `amy`, `bot`); no marker of a record the reader
may not read (use `walk.targets`); a hidden card leaves no gap text; no technical id for `bob` (`present.find_technical` on the
visible text); a planted `<script>` post renders as text; `before` with junk is ignored. Then run the two web walks.

## Gate
`just check`; `just gate packages/tl-web/tests`.

## Demo
Clause 6.
