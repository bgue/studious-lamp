# P2-MOD3-T5 (plan id M5) — the `handOver` hook and the record page's "Attach a model view" button

Status: ready (r4, 2026-12-14; checklist run: 5 files plus report, about 380 lines; S2, T4a, T4e merged and in the tree)
Tier: haiku
review: full
Labels: web, security
Depends on: S2, T4a, T4e merged (in the tree)
Branch: `p2/mod3-t5-handover-hook`

## Goal
When the person presses Create or Attach in the viewer, the page does the rest. A new ES module `handover.js` sets `handlers.handOver` of `viewerbridge.js`: it uploads the snapshot picture (kind `snapshot`), then either arms the next "New <label>" create form with the fragment, the viewpoint and the snapshot id (`create-from-selection`), or posts them to the record page's attach-view route (`attach-view`). The record page gains one button "Attach a model view" (pane on only) that carries the route's URL and tells the person to press Attach in the viewer. Nothing from the viewer is ever put in markup; every text shown or returned is fixed.

## Decisions (r4, D21 to D23; do not reopen)
- D21 The viewer's message names no target command. The hook arms ONE pending hand-over `{project, fragment, viewpoint (JSON text), snapshot_upload_id}` for 5 minutes (injected clock). The next htmx request to `/web/p/<project>/new/<Command>/form` (the page's own "New <label>" buttons, `button[data-new]`) carries the three fields in its parameters, then the pending hand-over is cleared. If the page has exactly one `button[data-new]` the hook clicks it itself; with several the person picks; with none the answer is `That did not work.` and nothing is uploaded.
- D22 Result texts (the five fixed ones of the bridge): create armed: `Shown on the page.`; attach done: `Attached.`; any refusal, upload failure, missing button or exception: `That did not work.`. `Created.` is never returned (the person submits the form later).
- D23 Attach needs a record page: the hook reads the URL from `#rec-attach-view` (`data-attach-url`, built by the server from the page's own record id). No such button on the page: `That did not work.` The button, pressed, opens the pane if it is closed (clicks `#tl-viewer-rail` when its `aria-expanded` is not `"true"`) and writes one fixed line into `#rec-attach-status`. The button is shown to every reader of the pane; the route and the command re-check everything (a reader without `models.annotate` gets the refusal, shown to the viewer as `That did not work.`).

## Brief references (pasted)
> ADR-0033 decision 3 (b): "the page uploads the snapshot through the web upload route (decision 7) and posts fragment and viewpoint to `POST /web/p/{project}/new/{command}/form`" ... "`attach-view` runs the same steps without a target command, on the record of the page shown; the record id comes from the server-rendered page, never from the message."
> Decision 5: "The page treats all three [fragment, viewpoint, snapshot] as untrusted; the server checks again." Hand-over `id` repeats are dropped by the bridge; hand-overs are limited to 6 a minute.

## Interfaces (verbatim from the tree)
```js
// static/viewerbridge.js (frozen v1; do not edit): `export const handlers = { handOver: null }`;
// at each hand-over the bridge awaits  handlers.handOver(message)  with
//   message = { type: "create-from-selection" | "attach-view", id, fragment, viewpoint /* object */, blob /* Blob | null (PNG or JPEG, 1 B to 2 MiB) */ }
// and sends the viewer `result` only if the answer is { ok: boolean, text } with text one of RESULT_TEXTS:
export const RESULT_TEXTS = ["Created.", "Attached.", "That location is not available.", "That did not work.", "Shown on the page."];
// static/photoupload.js (existing, import it): export async function sha256Hex(blob, cryptoApi = globalThis.crypto)
// upload route (tl_web/uploads.py): POST /web/uploads/p/{project}, multipart/form-data, header X-CSRF-Token,
//   text fields `sha256` (optional) and `kind` ("photo" default | "snapshot"), one `file`; at most 2 text fields.
//   201 {"upload_id", "sha256", "size", "media_type", "repeated"}; every refusal is another status with {"error","message"}.
// create form route (tl_web/create.py): POST /web/p/{project}/new/{command}/form reads the posted `fragment`,
//   `viewpoint` (JSON text), `snapshot_upload_id` (FRAGMENT_FIELDS) and answers the form into #log-panel.
// attach route (tl_web/attach_view.py, T4e): POST /web/p/{project}/records/{record_id}/attach-view, header X-CSRF-Token,
//   urlencoded `fragment`, `viewpoint` (JSON text), `snapshot_upload_id` (optional); 200 with HX-Refresh on success.
// base.html: the pane block (`{% if tl_pane_project %}`) ends with the two module tags:
//   <script type="module" src="/web/static/viewerbridge.js"></script>
//   <script type="module" src="/web/static/viewerprefs.js"></script>
// record/frame.html (abridged): <div class="tl-record" data-project="{{ project }}"> ... {% include "actions.html" %}
//   <div id="log-panel" class="tl-panel"></div> ... ; `record["id"]` and `project` are in its context; `tl_pane_project` is set by the render seam.
```
The module pattern to copy (an injectable, node-testable ES module that starts itself only in a browser) is `static/locations.js` and its test `tests/js/locations.test.mjs`.

## Context (read these, nothing else)
- `packages/tl-web/src/tl_web/static/locations.js` (the whole file, 29 lines) and `packages/tl-web/tests/js/locations.test.mjs` (lines 1-80: the fake document pattern)
- `packages/tl-web/src/tl_web/static/photoupload.js` (lines 1-45: `sha256Hex`, `uploadFile`, the refusal handling)
- `packages/tl-web/src/tl_web/templates/base.html` (lines 20-45) and `packages/tl-web/src/tl_web/templates/record/frame.html` (17 lines)
- `packages/tl-web/tests/test_web_locations_button.py` (lines 1-75: how a page test loads `test_pane.py` helpers by path, `configure`, `signed_in`, a record page of the world)
may explore: none (do not read `viewerbridge.js` beyond the interface above)

## Allowed paths
- `packages/tl-web/src/tl_web/static/handover.js` (create)
- `packages/tl-web/tests/js/handover.test.mjs` (create)
- `packages/tl-web/src/tl_web/templates/base.html` (one line: the `handover.js` module tag after the `viewerbridge.js` tag, inside the pane block)
- `packages/tl-web/src/tl_web/templates/record/frame.html` (the button block, inside `{% if tl_pane_project %}`, after `{% include "actions.html" %}`)
- `packages/tl-web/tests/test_web_handover_page.py` (create)
- `docs/reports/P2-MOD3/T5.md` (create)

## Steps
1. `handover.js`, exports (all dependencies injected so `node --test` runs them): `makeHandOver(env)` with `env = { document, fetch, crypto, FormData, clock, reload, project }` returning `async function handOver(message)`; `armCreate`/`consume` are internal. `install(handlers, env)` sets `handlers.handOver` and adds ONE `htmx:configRequest` listener on `env.document.body` (the pending hand-over rides only a POST whose `detail.path` matches `^/web/p/<project>/new/[A-Za-z0-9]+/form$`; set `detail.parameters.fragment`, `.viewpoint`, `.snapshot_upload_id` (only when there is one); clear the pending one; an expired one is dropped), and ONE click listener for `#rec-attach-view` (D23). Self-start at the bottom, guarded like `locations.js`: `import("/web/static/viewerbridge.js").then((m) => install(m.handlers, browserEnv()))`; `project` from `location.pathname` (`/^\/web\/p\/([^/]+)\//`); no match: install nothing.
2. Upload (only when `message.blob` is not null): a `FormData` with `file` (the blob), `sha256` (`sha256Hex`), `kind` = `snapshot`, `fetch("/web/uploads/p/<project>", { method: "POST", credentials: "same-origin", headers: { "X-CSRF-Token": <meta csrf-token content> }, body })`. Success is status 201 and a string `upload_id`; anything else, or a throw, is the D22 failure. Never log or show the refusal text.
3. `create-from-selection`: find `button[data-new]` first (none: failure, no upload); upload; arm; click the single button when there is exactly one; answer `{ ok: true, text: "Shown on the page." }`. `viewpoint` is `JSON.stringify(message.viewpoint)`.
4. `attach-view`: read `data-attach-url` of `#rec-attach-view` (none: failure, no upload); upload; `fetch(url, { method: "POST", credentials: "same-origin", headers: { "X-CSRF-Token": ..., "Content-Type": "application/x-www-form-urlencoded" }, body: new URLSearchParams({ fragment, viewpoint, snapshot_upload_id? }).toString() })`; `response.ok` then `env.reload()` and `{ ok: true, text: "Attached." }`, else failure.
5. The button press (D23): click `#tl-viewer-rail` if its `aria-expanded` is not `"true"`; set `#rec-attach-status` `textContent` to `Choose the view in the model, then press Attach there.`
6. `frame.html`: inside `{% if tl_pane_project %}` after the actions include: `<p class="tl-attach"><button type="button" class="tl-btn" id="rec-attach-view" data-attach-url="/web/p/{{ project }}/records/{{ record.id }}/attach-view">Attach a model view</button> <span id="rec-attach-status" role="status" aria-live="polite"></span></p>`. `base.html`: `<script type="module" src="/web/static/handover.js"></script>` right after the `viewerbridge.js` tag.
7. Every text is set with `textContent`; no `innerHTML`, no `eval`, no inline script.

## Acceptance
```
just check
just gate packages/tl-web/tests/test_web_handover_page.py packages/tl-web/tests/test_js_suite.py packages/tl-web/tests/test_pane.py packages/tl-web/tests/test_pane_off.py packages/tl-web/tests/test_pane_storage.py packages/tl-web/tests/test_pane_menu.py
```
Expected: all pass (`test_js_suite.py` runs every `tests/js/*.test.mjs`, so the new one is in the gate). Save the summary: `mkdir -p .gate` then `| tee .gate/summary.txt`.

## Tests to add
`tests/js/handover.test.mjs` (fake document, fake fetch, fake FormData, fake clock; no network):
- create with a blob and exactly one `data-new` button: one upload (`kind` = `snapshot`, `sha256` of the blob, CSRF header), the button clicked once, answer `Shown on the page.`; the next form request carries the three fields; a second form request carries none (cleared).
- create with two buttons: no click, answer `Shown on the page.`, the next matching request carries the fields; a request to another path (`/web/p/<project>/new/X`, another project, a GET path) carries nothing and does not clear it; after 5 minutes (fake clock) nothing is carried.
- create without a blob: no upload, no `snapshot_upload_id` parameter. No `data-new` button: `That did not work.`, no upload. Upload answered 422, 429, 500, a throw, or 201 without a string id: `That did not work.`, no click, nothing armed.
- attach: upload then one POST to the button's URL with the three fields urlencoded and the CSRF header; `ok` then `reload` called once and `Attached.`; a 404 or 422 or a throw: `That did not work.`, no reload. No button on the page: `That did not work.`, no upload.
- the button press: clicks the rail only when it is not expanded; writes the fixed line; reads nothing from the page into the line.
- no value of the message is ever assigned to `innerHTML` (the fake elements have no `innerHTML` setter: a write throws).
`tests/test_web_handover_page.py` (pytest; load the helpers of `test_pane.py` by path as `test_web_locations_button.py` does): pane on: a record page has the `handover.js` tag once, after `viewerbridge.js`, and `id="rec-attach-view"` once with `data-attach-url` equal to `/web/p/<project>/records/<its record id>/attach-view` and the status span; a log page has the tag and no button; pane off (every `OFF_REASONS` of `test_pane_off.py` is too many: use the personal-off helper or `configure(world, enabled=False)`): neither `handover.js` nor `rec-attach-view` is in the bytes; no inline script, no `onclick` on the new markup; the file `handover.js` contains no `innerHTML` and no `eval`.

## Report requirements
Standard (`docs/templates/haiku-report.md`), 60 lines, plus: the gate summary line; the exact text of the two lines added to `base.html` and `frame.html`; which request shape `htmx:configRequest` parameters took in the test (plain object) and the note that htmx 2.0.4 hands a proxy whose assignment sets the field (not run in a browser here).

## Escalation triggers
Stop and report *Blocked* if: the bridge hands a message the interface above does not describe; `viewerbridge.js` or `tl_web/uploads.py` would have to change; a pin outside Allowed paths breaks that is not a script-tag or markup count (rule 12 covers only those: list them); the record page has no `record["id"]` in its context.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
