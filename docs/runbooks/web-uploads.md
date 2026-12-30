# Runbook — Photo uploads on the web: the upload route, attaching a photo to a create, and what refuses it

Purpose: send a photo from the web form, attach it to a punch item, technical item or requisition, and read what each
refusal means. Route reference: [API compatibility](../reference/api-compat.md#retries-and-photos). Package:
[tl-web](../../packages/tl-web/README.md).

## When to use
- A crew member adds photos to a punch item on the web form.
- A photo is refused, or a create says a photo is missing or too late, and you need to know why.
- A platform admin sets the upload limits or the late window.

## Before you start
- Sign in on the web. The upload needs the session cookie and the page's CSRF token (sent as the `X-CSRF-Token`
  header; a form field is not read).
- The web client must be on (`TL_WEB`).
- The upload words for the project are the `user` word on `project:<id>`. An agent token gets 401.

## Steps

### 1. The upload route
1. `POST /web/uploads/p/{project}` takes one multipart request with these fields:
   - `file`: one image (the only part that is read as the image). A request with no `file` part is `bad_upload`.
   - `sha256` (optional): the hash the sender computed. A different hash is `hash_mismatch`.
   - `kind` (optional, default `photo`): any other value is `kind_not_supported`.
2. Only JPEG, PNG and WebP are taken. The type is read from the file's first bytes, not from its name.
3. Limits: a body over 16 MiB is `413 payload_too_large`. One file over 15 MiB is `413 file_too_large`.
4. A good upload answers `201` with `upload_id`, `sha256`, `size`, `media_type` and `repeated`.
5. The same bytes sent again answer the same `upload_id`, with `repeated` true. Nothing is stored twice.
6. The page reads the upload's id and sends it with the create (step 2). At most 10 photos per create.

### 2. The photo field on a create
1. The punch item form is `/web/p/{project}/new/RaisePunchItem`. Its field is labelled `Photos`. The field is on the
   punch item row only; the technical item and requisition rows have no photo field yet.
2. The create sends `upload_ids` (at most 10 ids) and `captured_at` (ISO-8601 with an offset). A row without the
   photo field ignores both.
3. A create that names an id the server no longer holds is refused as `upload_missing`.

### 3. The late window
1. A queued create that carries a photo may be older than the usual 72 hours. The window is 168 hours for
   `RaisePunchItem`, `RaiseTechnical` and `RaiseRequisition`, and 72 hours for every other create.
2. The 168 hours come from the setting `forms.late_accept_hours_with_photo`. The setting is used only while
   `72 <= value < idempotency.retention_days x 24`; otherwise the window is 72 hours.
3. The age is measured from the time the person pressed Submit (`captured_at`) to receipt. A create with no photo
   is not checked here; the 72 hour rule for it is separate.
4. `RecordStep` uses the same setting for its `done_at`: a step may be recorded as done up to 168 hours ago when it
   cites a photo on the traveler whose bytes the recorder still holds as an unclaimed upload, else 72 hours.

### 4. Refusals and what they mean
| Status and code | Meaning | What to do |
|---|---|---|
| 403 `csrf_refused` | The header is missing or from another origin | Reload the page and try again |
| 401 | No session, or an agent token | Sign in |
| 413 `payload_too_large` | The body is over 16 MiB | Send fewer or smaller photos |
| 413 `file_too_large` | One file is over 15 MiB | Send a smaller photo |
| 422 `bad_upload` | No `file` part | Send one image as `file` |
| 422 `empty` / `not_an_image` / `kind_not_supported` / `hash_mismatch` | The file is empty, not a JPEG, PNG or WebP, the kind is not photo, or the hash differs | Send the image again |
| 429 `rate_limited` | Too many uploads in 10 minutes; `Retry-After` is set | Wait, then send again |
| 429 `held_full` | Too many or too many bytes are held and not yet attached; `Retry-After` is set | Attach or wait for the held ones to leave |
| 409 `too_late` | The create is older than its window (header `X-Refusal-Reason: too_late`) | Raise it again: "This was raised too long ago to be accepted. Raise it again." |
| 422 `upload_missing` | A named photo is no longer held (header `X-Refusal-Reason: upload_missing`) | Add the photo again: "One of the photos is no longer available. Add it again." |

A refused create writes nothing. A `too_late` refusal frees the photos it named. An `upload_missing` refusal frees nothing.

### 5. Held photos
- An upload that no record has claimed is held. It leaves the hold when a create attaches it, or after 24 hours.
  After 24 hours the hold ends. The row and its bytes are removed when `tl file sweep-held` runs (a person's own next upload also removes up to 50 of their own expired rows).
- Sweep: run `uv run tl file sweep-held` every hour from cron or a timer; the server has no scheduler for it. It prints `swept <n>`.
- Settings (platform admin; each row is live, read on each request):

| Key | Default | Allowed | Meaning |
|---|---|---|---|
| `web.upload.rate_per_10min` | 120 | 1 to 1000 | Uploads one person may start in 10 minutes |
| `web.upload.held_max_count` | 100 | 1 to 10000 | Held uploads one account may have |
| `web.upload.held_max_bytes` | 524288000 | 1048576 to 10737418240 | Held bytes one account may have (default 500 MiB) |
| `forms.late_accept_hours_with_photo` | 168 | 72 to 335 | The late window for the three commands above and for a step's `done_at` |
| `idempotency.retention_days` | 14 | 1 to 90 | Bounds the late window: 72 <= window < retention x 24 |

- The phone outbox (queued creates from a phone) is not here. It is Phase 3 (SF-CREATE).

## Verify
1. Sign in, open `/web/p/P123/new/RaisePunchItem`, add one JPEG to `Photos`, and submit. The create is accepted.
2. Send the same JPEG again; the upload answers the same `upload_id` with `repeated` true.
3. Send a text file as `file`; the answer is `422 not_an_image`.

## Roll back
- Held bytes leave when the sweep runs after the 24 hours; run `tl file sweep-held` by hand to clear them now.
- To stop new uploads for one person, lower `web.upload.rate_per_10min`; to stop holding more, lower
  `web.upload.held_max_count` or `web.upload.held_max_bytes`.
- To return a setting, set it back to its default in the table above.
