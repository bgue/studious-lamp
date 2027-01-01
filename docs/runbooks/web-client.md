# Runbook — Run the web client on the dev ledger

Purpose: start the web client (`/web`, package `tl_web`) on the dev ledger, sign in, open the logs and a record, and
recover from first-run problems. Package: `packages/tl-web/README.md`. Spec: `docs/build-spec/specs/web-client-i1.md`.

## When to use and before you start
- Trigger: a developer or a demo needs the pages in a browser, or a page answers 404, 403 or 503.
- Access: the repository, `uv` and `just` (the SessionStart hook installs both). Safe during business hours: yes (a
  local file ledger, `dev/data/tl.db`, git-ignored). The web is mounted only when `TL_WEB` is on.

## Steps
1. Create the dev ledger and a record, as in `docs/runbooks/tui-dev.md` step 1:
   ```
   uv run tl init --dev
   uv run tl record create --project P123 --key V-0001 --title "Valve 1"
   ```
2. Start the server, which serves the API and the web on one port:
   ```
   TL_PROJECT=P123 just serve       # 127.0.0.1:8765
   ```
   `GET /web/` redirects (303) to `/web/p/<TL_PROJECT>/today`; without `TL_PROJECT` it answers 404.
3. Sign in at `/web/sign-in` with `demo` / `demo` (the dev admin from `tl init --dev`). Expected: a 303 to the page you
   opened, when its address is on the sign-in list (`NEXT_PATTERNS` in `packages/tl-web/src/tl_web/app.py`), else a 303
   to `/web/`, which lands on today. Agent accounts have no password and no web session.
4. Open the other pages by path, for example `/web/p/P123/correspondence` or `/web/p/P123/wbs`. A record opens at
   `/web/p/P123/records/<record_id>` with the tabs Details, Properties, History, Links, Trace, Thread and Files.
   `?mode=technical` shows record ids, for an admin only.
5. Sign out (a POST to `/web/sign-out`): the cookie is cleared and the browser goes to `/web/sign-in`.
6. Pages: the requisition log `/web/p/P123/requisitions` and the work order log `/web/p/P123/work-orders` (`?kind=` and `?state=` narrow them).
7. Routes: a create form runs at `POST /web/p/P123/new/<Command>` (its question form at `.../form`) and is offered by a "New ..." button on its log; no form is offered until its row is in `CREATE_UI` (`packages/tl-web/README.md`, "Create forms").
8. Route and assignment pages (P2-RT1): travelers `/web/p/P123/travelers` and `/web/p/P123/travelers/<key>` (record a step, offer work), my work `/web/p/P123/my-work`, an assignment `/web/p/P123/assignments/<key>` (accept, mark done, confirm). Reads need `route.view` or `assign.view`; a hidden key answers the one 404 page.

   Recording a step that needs a form (`concrete-pour` `pour`): fill and submit the form first (`/web/forms/my?project=<project>`), then on the traveler page choose the submission under the step, add the photos and press Record. The list holds at most 50 submitted forms of the step's form and version that you may read, those about the traveler or its item first, newest first within each. A submission only some readers of the traveler may read is refused (`the evidence is missing or does not fit the step`). `One of the photos is no longer available. Add it again.` means the upload expired, was used already or was refused by the scan. After that message the step shows an empty photo field: add the photos again and press Record. Photos need a configured file store.

9. Site forms pages (P2-SITEFORMS): define a form `/web/forms/define` (T1) and my forms `/web/forms/my` (T2a), the phone landing page for what is due. Both are stubs until their tickets (the reads are `GET /forms/my` and `GET /forms/distributions`, word `forms.view`).
10. The fill page reaches more (P2-SITEFORMS S9): `/web/forms/for/<key>?project=P&stage=sign_on|hand_back` (and its POST) runs a permit's sign-on or hand-back form as the person (`tl form for|record KEY --stage ...` the same); `/web/forms/t/<id>?subject=<record key>` fills a general form about a record; a `signature` question is drawn on a canvas (`signature.js`), held through `POST /web/uploads/p/<id>` and claimed into a file of the submission at submit (a refusal says only `that signature could not be used`).

11. Site pages (P2-WEB A): `/web/p/P123/today` (the landing page: one count per list, each from that list's own read),
    `/web/p/P123/inspections` (`?state=`, `?mine=true`, `?day=today`), `/web/p/P123/permits` (live permits; `?view=all`
    lists all; Suspend and Resume in the panel, Resume only with the version and gas tests its form showed) and
    `/web/p/P123/feed` (read only; `?type=post|card`, `?before=<seq>`). A record key, `/web/p/P123/records/<KEY>`, goes to
    the record's id address.

## The demo
`just demo P2-WEB-A` runs `dev/demos/P2-WEB-A.sh` over HTTP, as `just demo P2-WEB1` does below. It runs clauses
`1 2 3 4 6 7` by default. `CLAUSES="4"` (a space list) runs only the named clauses, each building what it needs; clause 5
is not driven (existing tests pin it). `TL_DEMO_BACKENDS=sqlite` runs one backend; the default is `sqlite postgres`,
where Postgres is a throw-away database on `TL_PG_URL`, dropped afterwards (both backends took about twelve minutes on
the dev box, most of it the Postgres seed). A failing clause does not stop the others; the run exits 1 at the end.

`just demo P2-WEB1` runs `dev/demos/P2-WEB1.sh` over HTTP with a cookie jar (curl), against a `tl serve` on a free
loopback port, on SQLite and on Postgres. Each of its seven clauses ends in a PASS line.

## Scan labels

A printed label opens `<api.public_base_url>/web/q/<code>`. Crews must check the address bar before they
sign in: it is the site's own address, never another host. A signed-out visitor is always sent to the sign-in
page (the same page for every code, whether or not the code exists) and returns to the card after sign-in.
Every miss (malformed, unknown, revoked, expired, hidden, no view word, no card provider) is the same 404 page.

Lookups are limited in process: a session may miss 10 times and an address 30 times in 10 minutes
(`tl_web/scan_limit.py`). Past either limit every lookup of that session or address answers 429 with
`Retry-After` and one fixed text, hit or miss, until the oldest miss leaves the window. Only misses count.
The address is the socket peer, or the last entry of `TL_TRUSTED_PROXY_HEADER` when it is set.

The API's own access log (`uvicorn.access`) shows `/web/q/<redacted>` and `/qr/resolve/<redacted>` in place of
the code (`tl_api.main.install_access_log_filter`, installed when the server starts). A reverse proxy in front
writes its own access log and the filter cannot reach it: configure the proxy to strip or mask the path after
`/web/q/` and `/qr/resolve/` (and the `next` query value of `/web/sign-in`) in what it logs. The same holds for the
one-use `fill` query value of a form link (`/web/forms/t/...`), which the API's own log shows as `<redacted>`.

## The model pane

The model pane is a frame on the right of a project page. It loads a model viewer that the company hosts on another
site. The pane is off until the company and the project both turn it on. The contract is
[ADR-0033](../adr/0033-viewer-host-and-fragment-contract.md); the kit is [docs/reference/viewer-contract/](../reference/viewer-contract/).

### Turn it on
Do these steps in order. Each step needs the one before it.
1. Set the viewer's address at the company (a platform admin). It is `https://host` or `https://host:port`, with no
   path. Its registrable domain must differ from the product's own, and `api.public_base_url` must be set first.
   ```
   uv run tl config set viewer.origin https://viewer.example.net --company --reason "model viewer host" --accept-risk
   ```
2. Allow the pane at the company (a platform admin).
   ```
   uv run tl config set viewer.pane.allowed true --company --reason "model viewer allowed"
   ```
3. Switch the pane on for each project.
   ```
   uv run tl config set viewer.pane.enabled true --project P123
   ```
4. Restart the server (`tl serve`). The origin is read once, at start-up. Check with
   `uv run tl config get viewer.origin --long`: no `pending restart` line means it is in force.

The full list of rows is in `docs/runbooks/settings.md`, "Viewer pane settings".

### What a person sees
- A 40 px rail on the right edge of the page.
- Nothing loads in the rail until the person presses it. The rail offers "Show the model". The frame loads only after that.

### The two personal switches
- `/web/me/preferences` has two switches for the signed-in person: the model pane (`ui.web.viewer_pane`, on by default)
  and navigation (`ui.web.viewer_navigation`, off by default).
- The rail's menu has "Turn off for me". It turns the pane off for that person only.
- A company lock fixes a switch on or off for everyone. The switch then shows as fixed and cannot be changed.

### What off means
With the pane off, the page has no rail, no frame and no pane. `/pane` answers empty. The page's
Content-Security-Policy still names the viewer origin, because the policy is built at start-up.

### Navigation
Navigation between the viewer and the page is off by default. It works only where all of these hold:
- the pane is on for the page;
- the project flag `viewer.navigation.enabled` is on (it is on by default; a project sets it off to force navigation
  off for everyone);
- the person's own switch `ui.web.viewer_navigation` is on.

### Browser keys
The browser keeps two keys for the rail: `tl.viewer.open` (open or closed) and `tl.viewer.width`. Sign-out clears both.

### Development
- `dev/viewer-kit/fake-host.html` is a fake host page for the viewer's builder. It stands in for the product page.
- `just test-js` runs the bridge's node tests (`packages/tl-web/tests/js/`).

## Settings
- `TL_WEB`: `on` or `off`. Unset means on where `TL_ENV` is dev, test or ci, and off elsewhere. Anything else is refused.
- `TL_WEB_SECRET`: at least 32 bytes; required outside dev, test and ci, refused at start-up when short. Dev makes one
  per process, so a restart invalidates the CSRF tokens of open pages.
- `TL_WEB_ORIGIN`: the origin a POST must carry when it is not the request's own (for example behind a proxy).

## Sessions and cookie
- Sign-in sets `tl_session`, the same opaque 12-hour token `POST /auth/sign-in` returns: `HttpOnly`,
  `SameSite=Strict`, `Path=/web`, `Max-Age=43200`, and `Secure` except on a loopback host in dev, test or ci.
- The cookie is read for `/web/` paths only; the JSON API ignores it and stays bearer-only.
- A role change, a disabled account or an expired session applies on the next request.

## Screenshots
The page tests save PNGs with their `shoot` helper to `/home/user/wt/p2-web1/.accept/shots`, outside the repository.
`.accept/` is git-ignored, so do not add the PNGs to a commit. The helper needs `node` and Chromium.

## Where errors show
- A refused action appears on the status line `#log-status`, prefixed `! `.
- A hidden record, file or number, and an absent one, get the same 404 page.
- Sign-in attempts are audited in the ledger; server errors go to the `tl_api` logger on the `just serve` terminal.
  A password is never logged or echoed.

## Troubleshooting
- **404 on a page or a row.** Hidden (ADR-0016) or absent. By design; do not work around it in the page.
- **"the page after sign-in is today, not the one I opened".** The address is not on the sign-in list
  (`NEXT_PATTERNS`, `packages/tl-web/src/tl_web/app.py`), so sign-in goes to `/web/`. Open the page again once signed in.
- **403 `csrf_refused`.** The POST had no `X-CSRF-Token` or `csrf` field, or its `Origin` (else `Referer`) is neither
  the server's own nor `TL_WEB_ORIGIN`. Reload for a fresh token; behind a proxy set `TL_WEB_ORIGIN`.
- **503 `preview_busy` on a picture or a viewer.** Two renders are running. The answer carries `Retry-After: 2`. A file
  over 50 MB, or one that is not a PDF, is not drawn: 404 `no_preview`.
- **Sent back to `/web/sign-in`.** The 12-hour session ended, the server restarted with a dev secret, or the browser
  refused the cookie (`Secure` on plain http to a non-loopback host).
- **`TL_WEB` refused at start-up.** The value is not `on` or `off`.
- **Empty table, no error.** No rows are visible to the person. Compare with the terminal's list (`uv run tl rfi ls`
  is the RFI log; see `docs/runbooks/correspondence.md`).
- **Pane missing.** The pane shows only when four conditions hold, checked in this order: the viewer origin is set
  (`viewer.origin`); the company allows the pane (`viewer.pane.allowed`); the project has it on (`viewer.pane.enabled`);
  the person's own switch is on (`ui.web.viewer_pane`, and no "Turn off for me", not locked off). Check each with
  `uv run tl config get <key> --project P123 --long`.
- **Frame blank.** The frame loads `viewer.origin` plus `viewer.entry_path`, and nothing else. Check both values with
  `uv run tl config get <key> --long`. A change to either needs a restart. Open the same address in a browser tab to
  see what the viewer serves there.
- **A viewer message is ignored.** The bridge drops any message that is not one of the twelve version 1 message
  types (ADR-0033, decision 5). The page does not act on it. The message shapes are in `docs/reference/viewer-contract/`.

## Roll back
Stop `just serve`. The web client keeps no store of its own; its sessions are the API's. To start over, delete
`dev/data/tl.db` and run `uv run tl init --dev`.
