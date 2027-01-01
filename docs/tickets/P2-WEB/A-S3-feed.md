# A-S3: the feed page, read only

kind: piece | tier: builder | review: full (security) | Branch `p2/register-web-s3` | Worktree `/home/user/wt/web-s3`
**Stacked on unmerged `p2/register-web-t00`** (waits for A-G1): branch from it, then merge `p2/register` (A-T02 in it).

## Goal
`GET /web/p/{project}/feed` shows the project's posts and cards, newest first: where a muted notice falls back to. No posting.

## Context
Stub `src/tl_web/pages/feed.py`. Read: `client.feed_page(scope, item_type=None, limit=50, before_seq=None)` returns `FeedPage`
(`items`, `labels`: record id to key, `next_before`). Items (`tl_core/feed/types.py`, abridged):
```python
class FeedItem: id: str; item_type: Literal["post","card"]; scope: str; actor: str; at: datetime; seq: int
    summary: str; importance: Importance; record_ids: tuple[str, ...]; event_count: int; retracted: bool; reactions: dict[str,int]
```
Terminal rendering to follow (do not import it, a textual widget): `tl_tui/widgets/feed_pane.py` `author_text`, `item_text`,
`labels_suffix`. Names: `present.load_labels(present.as_client(client), scope, ("core.Record",))`, `present.display.actor_label`.
Time: `YYYY-MM-DD HH:MM UTC`. `tl_core` only under `TYPE_CHECKING` (`test_web_imports.py`).

## Do
- `templates/feed.html` (extends `base.html`): first the line `<p class="tl-home"><a href="/web/p/{{ project }}/today">Today</a></p>`,
  one `<article class="tl-feed-item">` per item: author, time, text (autoescaped, no links made from it), high importance said in
  words, one link per `record_ids` with a label, to `/web/p/{project}/records/{id}`. A record id with no label shows nothing.
  Do **not** use or restyle `.tl-card` (sign-in, scan and forms use it).
- `static/tl.css`: rules for `.tl-feed-item` only.
- `?type=post|card` filters (other values: absent). `?before=<int>` is the older page; "Older" link when `next_before`.
- A bad project id is the one 404. A `ForbiddenError` is the one 404. No query value is echoed.
- No filter of our own, no count of hidden items.

## Allowed paths
`pages/feed.py`, `templates/feed.html`, `static/tl.css`, `tests/test_web_feed.py` (new), `docs/reports/P2-WEB/A-S3.md`.

## Tests
`world` fixture of `tests/conftest.py`: five readers (`boss`, `ctl`, `bob`, `amy`, `bot`); no marker of a record the reader may
not read (use `walk.targets`); a hidden card leaves no gap text; no technical id for `bob` (`present.find_technical` on the
visible text); a planted `<script>` post renders as text; junk `before` ignored. Then run the two web walks.

## Gate
`just check`; `just gate packages/tl-web/tests`.

## Demo
Clause 6.
