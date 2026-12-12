# Reference: places of a record and the viewer open

Purpose: the route that answers where a record sits, the locator contract and its three locators, the open answer and the signed bytes route, and the settings that bound them, as built (P2-MOD2, ADR-0023, ADR-0033). Operator steps are in [`docs/runbooks/viewer-locations.md`](../runbooks/viewer-locations.md); the module is described in [`packages/tl-modules/models/README.md`](../../packages/tl-modules/models/README.md). Access words: [`access-words.md`](access-words.md).

## Route

`GET /records/{record_id}/locations`

| Parameter | Where | Rule |
|---|---|---|
| `record_id` | path | the record |
| `kinds` | query | `model`, `drawing`; none given means both |
| `limit` | query | 1 to 50; default 20 |
| `cursor` | query | at most 4096 characters; from `next_cursor` of an earlier page |

There is no body. The route has no total, no count and no "has more"; a next page exists only when `next_cursor` is not null.

### Answer

| Field | Meaning |
|---|---|
| `hits[]` | the visible places, in order |
| `hits[].kind` | `model` or `drawing` |
| `hits[].fragment` | a `tlf:1` text: the place's address |
| `hits[].label` | the display label |
| `hits[].confidence` | a number, or null |
| `hits[].matched_on` | what the locator matched |
| `hits[].notice` | a text, or null |
| `hits[].open` | `{kind, url}`; `kind` is `pane`, `pdf` or `none`; `url` is set for `pdf`, otherwise null |
| `next_cursor` | the cursor of the next page, or null |
| `index_as_of` | the time the locator's index was read, or null |
| `offered` | false when no locator is on |

### Errors

| Status | Code | When |
|---|---|---|
| 404 | `record_not_found` | the record is missing, or hidden from the reader; text `no record '<id>'` (the same for both) |
| 403 | `forbidden` | the reader has no `models.view` on the record's project |
| 400 | `bad_cursor` | the cursor is malformed or changed |
| 503 | `locator_unavailable` | the locator cannot answer; `Retry-After` gives seconds; 30 when the locator is set up wrongly |

### Order of checks

1. The record, as the reader reads it. A hidden record and a missing record take the same path (404).
2. The access word `models.view` on the record's project (403 without it).
3. The places, through the locator.

### Hidden is absent

Hits the reader may not read are left out before the limit is applied. A page with no visible hit has no cursor, the same as a record with no hits.

Known limit: a reader whose visible hits lie behind more than 10 raw pages (50 hits each) of hidden hits gets an empty page and no cursor. The time a request takes grows with the number of hidden hits, up to that bound; the time is not claimed to be equal for hidden and visible hits.

## Locator contract

`TL_LOCATOR` names the locator (contract module `tl_core.locators.contract`, registry `tl_core.locators.registry`).

| Value | Locator |
|---|---|
| unset or empty | `none`: no places; `offered` is false |
| `fake` | demo data in code: drawing hits for the demo keys `200-V-1027` and `300-T-101`; model hits need Models records keyed `P200-300-MDL-0001` and `MDL-0001` |
| `xref` | reads the `xref` property set of the record (its promoted columns) from the `tl.spatial@1.0.0` package in `schema/fixtures/` |
| other name | an entry point of group `throughline.locators` naming a factory `(conn) -> Locator`; built per request |

An unknown name, or one that cannot be built, answers `503 locator_unavailable`.

### The three locators

- `none`: answers nothing.
- `fake`: answers from the demo data above only; for the dev ledger.
- `xref`: answers from the stored `xref` values. Reads answer from what is stored: a stale value shows as a hit with `open.kind` `none`, or not at all.

### The xref write guard

A write of `xref` is refused when:
- the model or drawing does not exist, or the writer cannot read it;
- the value is stricter than the record;
- the columns disagree with the fragment.

## Open

`open.kind`:

| Kind | `url` | What the client does |
|---|---|---|
| `pane` | null | asks `POST /web/p/{project}/viewer/open` with the fragment |
| `pdf` | the server path of the PDF page of a stored drawing | opens it; `?page=` and `&box=` are read by the page viewer |
| `none` | null | nothing to open |

### `POST /web/p/{project}/viewer/open`

The answer is either an open packet (signed sources, `ttl_seconds`, capabilities) or the one refusal. The refusal is the same bytes for every cause: hidden, missing, unknown, malformed, pane off, and no word.

### `GET /viewer-bytes/{token}`

Serves the stored file of a packet. The token is signed with a key derived from the web secret.

- Methods: GET and HEAD; one byte range.
- One 404 for every bad, expired, wrong-file or reclassified token.
- The token lives `viewer.bytes_ttl_seconds`.

### Limits

- 60 opens per session and 240 per address in 10 minutes. Refused calls count too.

## Settings and variables

| Name | Kind | Default | Bounds and rule |
|---|---|---|---|
| `api.public_base_url` | setting | empty (unset) | `https`; the packet's addresses are built from it. On plain `http` a stored model is refused |
| `viewer.bytes_ttl_seconds` | setting | 300 | 60 to 900; read at use |
| `viewer.bytes_max_size` | setting | 2147483648 | 1 to 8589934592; a larger file is left out of the packet |
| `viewer.origin` | setting | empty (unset) | the origin of the viewer; checked by `tl_core.viewer.origin` |
| `viewer.pane.allowed` | setting | false | whether the company allows the pane |
| `viewer.pane.enabled` | setting | false | whether the pane is on |
| `TL_LOCATOR` | environment | unset (`none`) | the locator name, above |
| `TL_WEB_SECRET` | environment | generated in dev, test and ci | required outside dev, test and ci; at least 32 bytes; the token key is derived from it |

The pane settings are described in [`docs/runbooks/web-client.md`](../runbooks/web-client.md).

In dev each process makes its own `TL_WEB_SECRET`; with several workers a token from one worker fails on another.

## Who may read

- A person with the word `models.view` reads the route, and sees what that person reads.
- An agent may call the route (action `locations.read`, word `models.view`) and the tools `get_locations`, `list_models` and `get_model`. It reads exactly what a person with the word reads.
- An agent has no web session, so it cannot open a viewer.
