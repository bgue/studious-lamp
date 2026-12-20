# ADR-0100 — Web shell: the today page, one navigation table, deep links that open the thing

Status: proposed
Date: 2026-12-20
Deciders: web design session (drafts); the owner decides (auth and session surface, confidentiality of the menu)
Brief sections: §16 ("Web readiness"), §19.1; ADR-0016, ADR-0030, ADR-0031, ADR-0036

## Context
The web client has pages but no shell. `GET /web/` redirects to the RFI log; there is no menu; a link in a notice or a
printed label arrives signed out because the cookie is `SameSite=Strict`, and `next` after sign-in is accepted only for
scan paths (`tl_web/app.py` `SCAN_NEXT`). A phone user following a text link lands on the RFI log. Roadmap row 7 and
the field loop need the shell, and a menu is a new place where "hidden equals missing" can fail.

## Decision
1. **One navigation table** in `tl_web/nav.py`: rows of slug, label, read word, tile read. A row is data; a page ticket adds
   its own row. A row shows only when the viewer holds its word, and a tile's count is the length of the list that
   page would show to this viewer (the page's own read, called once). No second count query, no count of hidden rows.
2. **A today page** `/web/p/{project}/today` replaces the redirect target of `/web/`. It lists the menu rows the viewer
   holds as tiles, then "New" tiles from `CREATE_UI` rows whose `view_word` the viewer holds. A project the viewer
   may not read answers the one 404 page.
3. **`next` is a closed list of own-path patterns** (scan path, record page, my-work, assignment, traveler, forms for a
   record, the feed), full-match, a path on the same origin; anything else is `/web/`. The cookie stays `SameSite=Strict`.
4. **`GET /web/go?next=`** is an interstitial: the same page, status and byte size for every value, no read, no cookie
   set, `Referrer-Policy: no-referrer` (the header set of `headers_for` covers sign-in only today and is extended), a link to the
   validated `next` (or `/web/`). Following it is a same-site navigation, so the cookie is sent and a signed-in
   person arrives signed in; a signed-out person goes through sign-in with `next` kept.
5. Channel notice links and label text point at `/web/go?next=...`; the link builder is the channel module's (P2-FIELD),
   and a ticket (P2-WEB A-T09) changes it after P2-FIELD is merged.
6. The nav table has a row for `/web/me/channels` (P2-FIELD's binding page).

## Consequences
- Contracts changed: `tl_web` only (`nav.py`, `app.py` `safe_next`, one route, `base.html`). No schema, event, word
  or `tl_api` route. `NO_RECORD_TEXT` gains one row with a reason.
- Tickets re-issued: P2-WEB A-S1, A-S2 and A-T09, A-T10; P2-QUAL t14 and the register web tickets add one nav row each.
- Gates affected: security review of the session and sign-in surface (A-S2); the owner approves the list.

## Alternatives considered
| Option | Why not |
|---|---|
| Relax the cookie to `SameSite=Lax` | Sign-in has no CSRF token and relies on Strict (README Rules); a change to the protection model for a convenience |
| A module hook (`ModuleSpec` web pages and menu rows) | The pages live in `tl_web` over module reads; a hook is an interface for later when modules ship their own pages; a data table is enough now |
| Tile counts from a count route | A second read path to keep in step with the filter; the page's own list is the truth |
