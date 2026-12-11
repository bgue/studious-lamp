# P2-MOD2 S4 — the bytes route, `viewer/open` and the two byte settings

Status: ready (r3; S3 merged; plan check F5, F17, F20, Q7)
kind: piece
tier: builder
review: full
Labels: api, web, security, settings
Depends on: S3 (merged: resolver, packet builder, token module)
Branch: `p2/mod2-s4-bytes-open`
Approver: the repository owner, gates 7 and 8 of ADR-0033 ("the bearer route `/viewer-bytes/` and its signing key"; the route and tool allows), one `95` line before this piece MERGES; the human PR approval is the owner too (F20). The orchestrator raises `95`. The orchestrator also runs the early Sec2 review at the merge (D7).

## Goal
A signed-in person opens a model in the pane: `POST /web/p/{project}/viewer/open` resolves the fragment as that reader and answers the open packet (JSON the bridge hands to the viewer unchanged), whose stored sources are short-lived signed URLs; `GET /viewer-bytes/{token}` serves those bytes outside `/web`, so no cookie is sent. Every refusal is one answer. Closes Sec2 and off-test (c).

## Brief references (pasted, abridged)
ADR-0033 decision 4 (bytes) is in `docs/adr/0033-viewer-host-and-fragment-contract.md` lines 114 to 148: read it whole. The decisions this spec fixes on top of it:
- Redemption: signature and expiry by `verify_token(key, token, now=...)`; then the class filter again AS THE ISSUING ACCOUNT (`Claims.account`): an account that is disabled, or an agent that is stopped, or a file the account can no longer read, or a file of another project than `Claims.project`, or over `viewer.bytes_max_size`, or not in a servable state, is the same 404 as a bad token. One status, one body, same headers, with and without `Range`.
- Headers on every answer of the route, the 404 included: `Access-Control-Allow-Origin` exactly the viewer origin (the one the CSP was built from; none set when there is no origin), `Vary: Origin`, never `Access-Control-Allow-Credentials` and never `*`, `Access-Control-Expose-Headers: Accept-Ranges, Content-Length, Content-Range`, `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff`, `Content-Type: application/octet-stream`, `Accept-Ranges: bytes`. `OPTIONS` answers `Allow-Methods: GET, HEAD`, `Allow-Headers: Range`, `Max-Age: 600`, the same for every token, valid or not, without reading it. One range per request: 206 with `Content-Range`; several ranges or an unsatisfiable one: 416. `HEAD` gives `Content-Length`. The route reads no cookie and sets none.
- Q7 (decided): the key is `derive_key(web_secret)` computed ONCE in `tl_web.app.mount` from the secret it already holds (`app.state.web_secret`, from `csrf.load_secret`) and put on `app.state`; the route and `viewer/open` read only that, no second environment read. The route exists only when the web is mounted (`TL_WEB` on): it is included by `create_app` next to `web_mount`, and its public path entry is active only then (the `web_paths` flag of `AuthenticationMiddleware`). With the web off, `/viewer-bytes/...` answers exactly what any unknown path answers today. `load_secret` already refuses a missing or short `TL_WEB_SECRET` outside dev (test that, do not change it).
- `viewer/open`: form field `fragment` (the bridge posts `application/x-www-form-urlencoded` with `X-CSRF-Token`; look at `static/viewerbridge.js` lines 242 to 330, do not edit it). Order: CSRF (`csrf.verify`), then the count (below), then `pane_visible(conn, project, person)` (off for any reason is the refusal), then `resolve_fragment` as the signed-in reader, then `build_open_packet`. Every refusal, whatever the cause (pane off, malformed, hidden, missing, unknown, other project, stored drawing, retired, `PacketError`), is the SAME status (404), body (`REFUSAL_TEXT`, imported from `tl_mod_models.resolve`) and headers, byte for byte, and writes nothing. Success is the JSON packet, `Cache-Control: no-store`. `sign` for the packet issues a token (`issue_token`, `ttl_seconds` from `viewer.bytes_ttl_seconds`) and returns `<api.public_base_url>/viewer-bytes/<token>`; when `api.public_base_url` is unset the request's own base URL is used in dev and test only, else the refusal. The token's `account` is the signed-in account id (look at `request_person` and the principal), its `project` the path project. The issue is logged at INFO: actor, project, model record id, file id, expiry, `token_id` (never the token); redemption logs `token_id`, status, byte count.
- The count (F5): every `viewer/open` call is counted before anything is resolved, refused ones too, through `scan_limit.MissCounter` (60 per session and 10 minutes; address limit 240, say why in the report); never refunded. Over the limit: 429 with a fixed text and `Retry-After`, the same for any fragment. Agents have no web session (the middleware answers 401 first).
- Settings: two rows in `schema/settings/platform.yaml`, company scope, platform admin may set, written the way the `viewer.*` rows above them are: `viewer.bytes_ttl_seconds` (integer, default 300, 60 to 900, effect `live`) and `viewer.bytes_max_size` (integer bytes, default 2147483648, effect `live`, a positive upper bound you choose and report). Read them at use (`value_of`), never cached. A missing or invalid value falls back to the default.
- The access-log filter (`tl_api/main.py` `_CODE_PATHS`): add `/viewer-bytes/` as a head so the token is redacted from the access log like a scan code.

## What to build
`packages/tl-api/src/tl_api/routes/viewer_bytes.py` (create; the route: GET, HEAD, OPTIONS), its `include_router` in `tl_api/app.py` beside `web_mount`, the open-path entry in `tl_api/auth.py` (one prefix constant, active only with `web_paths`), the log pattern in `tl_api/main.py`; `packages/tl-web/src/tl_web/viewer_open.py` (create; the page route), its line in `PAGE_MODULES` of `tl_web/routers.py` and the twin list in `packages/tl-web/tests/test_web_imports.py` (L-P2-VP2 D31: the supervisor never edits `routers.py`; you do); the key line in `tl_web/app.py` `mount`; the two settings rows; tests; the report. The route reads `Claims.account` and builds that account's viewer the way `AuthenticationMiddleware` does (`viewer_for(principal)`; find how a token or account id becomes a `Principal`; a system or controller account is read as it is, an agent as the agent viewer). If an account cannot be turned into a viewer without a new function in `tl_core/auth`, STOP (*Blocked*).

## Context (read these, nothing else; at most 10)
- `docs/adr/0033-viewer-host-and-fragment-contract.md` lines 114 to 148 (decision 4), 534 to 549 (decision 11), 551 to 568 (Sec rows)
- `docs/reports/P2-MOD2/S3.md` (signatures as built) and `packages/tl-core/src/tl_core/viewer/bytes_token.py`
- `packages/tl-modules/models/src/tl_mod_models/resolve.py` and `packet.py` (public names only)
- `packages/tl-web/src/tl_web/pane.py`, `preferences.py`, `app.py` (`mount`, `request_person`, `pane_for`, `viewer_of`), `scan_limit.py`, `pages/scan.py` (how the counter is used), `csrf.py`
- `packages/tl-api/src/tl_api/routes/files.py` (`download_file`: how a file's bytes are opened and streamed), `tl_api/auth.py` (`AuthenticationMiddleware`, `OPEN_PATHS`, `viewer_for`), `tl_api/main.py` (`_CODE_PATHS`)
- `packages/tl-core/src/tl_core/viewer/pane.py` (`pane_visible`, `KEY_PRODUCT`, `in_dev`), `schema/settings/platform.yaml` lines 795 to 870
- `packages/tl-web/tests/test_pane_off.py` (the pane-off test style)

## Allowed paths
- `packages/tl-api/src/tl_api/routes/viewer_bytes.py` (create), `tl_api/app.py` (the include only), `tl_api/auth.py` (the one prefix entry), `tl_api/main.py` (the log pattern only)
- `packages/tl-web/src/tl_web/viewer_open.py` (create), `tl_web/routers.py` (`PAGE_MODULES` line only), `tl_web/app.py` (the key line in `mount` only)
- `schema/settings/platform.yaml` (two rows); `packages/tl-web/pyproject.toml` only if `test_declared_dependencies` demands a line (name it)
- tests: `packages/tl-api/tests/test_viewer_bytes.py`, `packages/tl-web/tests/test_viewer_open.py` (create); the pins that move with it, in their own files (listed in the report): `packages/tl-web/tests/test_web_imports.py`, `tests/settings/test_phase2_keys.py`, `packages/tl-core/tests/test_settings_definitions.py`, the route-order and auth-review pins, the TUI settings-list snapshot, `docs/reference/openapi.json` is NOT yours (the orchestrator regenerates it), the CI shard durations row for each new test file
- `docs/reports/P2-MOD2/S4.md` (create)
Not allowed: `viewerbridge.js` or any JS, `pane.py` and `origin.py` of `tl_core.viewer`, `bytes_token.py` (S3's; a gap is *Blocked*), `tl_mod_models/*`, `confidentiality.py`, any record, command or schema file other than the two settings rows, `uv.lock`.

## Tests to add
- Bytes: GET full file, HEAD length, one range 206, two ranges and an unsatisfiable range 416, preflight identical for a valid and a garbage token; CORS headers exact on 200, 206, 404 and OPTIONS, no credentials header ever; bad, expired, wrong-file (another file's token with this file's id swapped), tampered, truncated tokens: one status, one body (compare whole answers incl. headers) and the same with and without `Range`; reclassified file (class raised above the issuer after issue) and disabled issuing account and stopped issuing agent (F17) give that same 404; a file of another project; over `bytes_max_size` (set the row low); the file bytes are the stored bytes. A request carrying a session cookie gets the same answer and no `Set-Cookie`. With the web off the path answers as an unknown path does. The token never appears in a caplog record or the access-log filter output.
- Open (off-test c): with the pane on, a stored model on a public document answers a packet that validates against the kit schema (`docs/reference/viewer-contract/bridge-messages.schema.json`) and whose signed URL is redeemable by the bytes route; an external model hands its locator over unchanged; hidden, missing, unknown, malformed, other-project, stored-drawing and retired inputs give one answer byte for byte; pane off by default, personal off, company lock and `viewer.pane.allowed` false each give that answer, byte-equal to the hidden case; CSRF missing is the csrf refusal; every call is counted, refused ones included: after 60 calls (all refused) the 61st is 429, and a call with a good fragment past the limit is also 429; an agent token gets the middleware's 401.
- Five readers (user, controller, admin, system; the agent is the 401): a restricted stored model opens for the readers who may read it, is the one refusal for the others.
- Key: the key is computed once at mount (patch `derive_key` and count calls over several requests), the route reads `app.state` only; `TL_WEB_SECRET` short or missing outside dev fails the start (existing behaviour pinned); `test_web_imports` twin and allowlist unchanged (no new entry; if one is needed, STOP).
- Settings: both rows exist with the stated default and bounds, are company scope and platform-admin only; the ttl row bounds 60 to 900 are enforced by `issue_token`; an out-of-range stored value falls back to 300.

## Mutation cap
Sentinel (redemption skips the class re-filter: the reclassified-file test fails) plus at most 5 targeted mutants, 3 lines: (1) a disabled issuing account still redeems; (2) the 404 differs when `Range` is present; (3) a refused `viewer/open` call is not counted; (4) `Allow-Origin` echoes the request origin or adds credentials; (5) pane-off check removed (off-test c fails); (6, if budget) the access-log filter misses `/viewer-bytes/`.

## Gate
`just check`, then once each, naming test files (a directory-wide gate of `tl-api` runs past 30 minutes, S1 report): `just gate packages/tl-api/tests/test_viewer_bytes.py packages/tl-web/tests packages/tl-core/tests/viewer packages/tl-core/tests/test_settings_definitions.py tests/settings/test_phase2_keys.py <each pin file you moved>` and `just gate-pg packages/tl-api/tests/test_viewer_bytes.py`. Run what is named, once. At most 2 heavy test runs on the box at once: if two other builders are gating, wait.

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-MOD2/S4.md`; first line deviations or none. Name: the route and the open handler signatures, how the issuing account becomes a viewer, the shape on `app.state`, the rows with their bounds and effect, the limits chosen and why, the pins moved, three mutation lines, gate lines, candidate learnings. The orchestrator raises the gate 7 and 8 `95` from the report.

## Escalation triggers
Stop and write *Blocked* if: an account id cannot become a viewer without a `tl_core/auth` change; `test_web_imports` needs a new allowlist entry; the bytes route cannot read a file as a given account through an existing file function; the ADR text and this spec disagree on a header; a change to `bytes_token.py` or `resolve.py` is needed; two failed gates.

## Blocked
(builder writes here)

## Decision
r3 supervisor: Q7 and F5, F17 stand. The route lives in `tl_api` but is mounted by the web switch; the key is not a setting and never leaves `app.state`. Reversible: the limits (60 and 240) and the max-size bound.
