# Runbook — Places of a record and the viewer open: choose the locator, read a record's places, and check why a place does not open

Purpose: choose which locator answers a record's places (`TL_LOCATOR`), set the public address the signed links are built from, read a record's places with curl, and find the cause when a place does not open. Brief: §24 (Operations). Reference: [`docs/reference/locators.md`](../reference/locators.md). ADRs: ADR-0023, ADR-0033.

## When to use
- Trigger: a record shows no places, or the places are listed but the open button does nothing.
- Trigger: a reviewer asks which drawing or model a record points to, and the answer must come from the API.
- Trigger: a locator answers `503 locator_unavailable`.
- Trigger: a stored model does not open on a plain `http` address.

## Before you start
- Access needed: a signed-in account with the word `models.view` on the record's project (for the route), and `TL_WEB_SECRET` set in the environment of every API and web process outside dev.
- Safe to run during business hours: yes. Reads only; the route and the open write nothing.
- The locator is read per request. Change `TL_LOCATOR` and restart the API process so every worker sees the same value.

## Steps
1. Choose the locator.
   - Unset or empty: `none`. No places; `offered` is false. This is the default.
   - `fake`: demo data in code. Use it on the dev ledger only.
   - `xref`: reads the `xref` property set of each record from the `tl.spatial@1.0.0` package.
   - Any other name, or a name whose factory cannot be built, answers `503`. A locator supplied by an entry point of group `throughline.locators` is named the same way.
   ```
   TL_LOCATOR=fake
   ```
   Expected: the API starts with the locator named. A `fake` place appears for the demo drawing keys `200-V-1027` and `300-T-101`.
2. Set the public address. The signed links are built from `api.public_base_url`. It must be `https`.
   - On plain `http`, a stored model is refused. Set an `https` value; for a local demo, rewrite the address in your curl call instead.
   Expected: the setting reads back as the `https` address of the API.
3. Read a record's places with curl.
   ```
   curl -s "<api address>/records/<record id>/locations?kinds=model&limit=20"
   ```
   `<api address>` is the API address, with scheme and port (for example `http://127.0.0.1:8765` on a local dev setup).
   `kinds` takes `model`, `drawing`, or both when it is left out. `limit` is 1 to 50 (default 20). `cursor` is at most 4096 characters and comes from `next_cursor`.
   Expected: JSON with `hits`, `next_cursor` (or null), `index_as_of` (or null), and `offered`. A page with no visible hit has no cursor.
4. Tune the address lifetime and size if needed.
   - `viewer.bytes_ttl_seconds`: default 300, allowed 60 to 900, read at use.
   - `viewer.bytes_max_size`: default 2147483648, allowed 1 to 8589934592. A larger file is left out of the packet; it is never cut short.
   Expected: the new value applies to the next open, with no restart.
5. Set the secret. Outside dev, `TL_WEB_SECRET` must be set (at least 32 bytes). In dev each process makes its own secret, so with several workers a token from one worker fails on another. Set the same value for all workers.

## Verify
- `curl` of step 3 returns `200` and `offered` is true when a locator is on, and false with `TL_LOCATOR` unset.
- A `drawing` hit with `open.kind` `pdf` has a `url` of the form `?page=` and, when a region is set, `&box=`.
- A `model` hit with `open.kind` `pane` is opened by the client through `POST /web/p/{project}/viewer/open`. A refused open gives the same bytes for every cause (hidden, missing, unknown, malformed, pane off, no word).

## Roll back
- Unset `TL_LOCATOR` (or set it to `none`) and restart the API. Places stop being offered; no data changes.
- Set `viewer.bytes_ttl_seconds` and `viewer.bytes_max_size` back to their defaults, as a platform admin changes any platform setting (declared in `schema/settings/platform.yaml`).
- A write refused by the `xref` guard leaves the stored value as it was; a value that was written before stays in the ledger. Correct it with a new write, never by editing the record.

## Create from a place
- The person selects in the viewer and presses Create. The page uploads the snapshot (kind `snapshot`, PNG or JPEG,
  at most 2 MiB, re-encoded by the server); the next "New <label>" form carries the fragment, the viewpoint and the
  snapshot id.
- `Attach a model view` on a record page replaces that record's place.
- Navigation (the reverse read, `GET /projects/{project}/locations/records`) is off until the person's switch is on.
- The word is `models.annotate`. The same `TL_WEB_SECRET` on every worker keys the cursor.

## Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| `offered` is false and `hits` is empty | `TL_LOCATOR` is unset or `none` | Set `TL_LOCATOR` (step 1) and restart. |
| `503` with `Retry-After: 30` | The locator is set wrongly or cannot be built | Check the name in `TL_LOCATOR`; a name that is not known or cannot be built is refused. |
| `503` with a `Retry-After` other than 30 | The locator answers that it cannot be used now | Retry after the interval given. |
| `400 bad_cursor` | The cursor is over 4096 characters or was changed | Start again from the first page without a cursor. |
| `403 forbidden` | The caller has no `models.view` on the project | Use an account with the word; an agent needs the `locations.read` action. |
| `404 record_not_found` | The record is missing or hidden from the reader | Check the record id; a hidden record answers the same as a missing one. |
| A stored model does not open on `http` | Plain `http` is refused for a stored model | Set `api.public_base_url` to an `https` address (step 2). |
| A place opens in one request and fails in the next | Several workers, and `TL_WEB_SECRET` differs between them | Set one `TL_WEB_SECRET` for all workers (step 5). |
| A bytes link returns `404` | The token is bad, expired, for another file, or the file was reclassified | Ask the viewer for a fresh open; the link lifetime is `viewer.bytes_ttl_seconds`. |
| A hit shows `open.kind` `none` | The stored value is stale: the model or drawing is no longer there | Correct the `xref` value with a new write. |
| Opens stop working for a while | Limit of 60 opens per session or 240 per address in 10 minutes; refused calls count too | Wait for the window to pass; retrying does not reset it. |
| `422 snapshot_type` or `image_refused` on a snapshot upload | The picture is not a PNG or JPEG, or the server could not process it | Take a new snapshot. |
| `upload_missing` or `too_late` on a create | The photo was not uploaded by this person, or is older than the late window | Add the photo again. |
| `503 locator_unavailable` on the reverse read | The web is not mounted, or `TL_WEB_SECRET` is unset | Start the web with the secret (step 5). |

## Related
- Reference: [`docs/reference/locators.md`](../reference/locators.md)
- Web client, the viewer pane and its settings: [`docs/runbooks/web-client.md`](web-client.md)
- Models: [`docs/runbooks/models.md`](models.md)
- Module: [`packages/tl-modules/models/README.md`](../../packages/tl-modules/models/README.md)
- Demo: [`dev/demos/P2-MOD3.sh`](../../dev/demos/P2-MOD3.sh)
- ADR-0023 (drawings model locator), ADR-0033 (viewer host and fragment contract)
