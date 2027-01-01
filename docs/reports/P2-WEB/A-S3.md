# A-S3: the feed page, read only

Branch `p2/register-web-s3`, code at `30fda4462`.

## Deviations
- The `just gate` run was replaced, as dispatched, by `just check` plus the named test files.
- A card's line drops the actor id it starts with (`svc:scanner processed a file` reads
  `processed a file`): the author line names the actor by label, and the id would be a technical
  id for a plain user.
- An agent author reads `<name>` with a gear, as the terminal's plain `author_text` does.
- Posts show their reaction counts, as the terminal's `item_text` does; cards show none.
  Suggestions are not shown.

## Done
`pages/feed.py`, `templates/feed.html`, `.tl-feed-item` rules in `static/tl.css` (outside the
phone block), `tests/test_web_feed.py` (10 tests). The page makes one `get_feed` read and adds no
filter: the route hides every item that tags a hidden record. A `ForbiddenError` and a bad
project id are the one 404. An agent behind the cookie gets 401, as on every web route.

## Results
- `just check`: passed (pyright 0 errors, no drift).
- pytest (new file, imports, confidentiality walk, plain walk, phone layout, headers): 89 passed.
- `TL_DEMO_BACKENDS=sqlite CLAUSES=6 just demo P2-WEB-A`: clause 6 passed.
- At 390 px (playwright, seeded test world): no sideways scroll, a long URL wraps, each item is a
  block with author, time, text and key links.

## Mutants
Sentinel killed; 5/5 killed (label gate, refusal to 404, `before` pattern, `type` list, escaping).
No test added after the run.

## Open
- The page shows `someone` for a person the reader's people source cannot name, and the card
  wording is the ledger's (`defined a technical`), both as in the terminal.

## Security review: pass for the page; F4 and F5 fixed by the orchestrator
- An empty older page says "Nothing older."; the hidden-post test says in its name that it starts after a closed card.
- F1 to F3 and F6 are older faults of the core card builder (`tl_core/feed/cards.py`), also in the API and the terminal: a hidden
  event can remove or split a visible card, and enrichment cards name no record. They are in DEFERRED, before first site use.
