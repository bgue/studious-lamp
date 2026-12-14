# ADR-0033 — Viewer host and fragment contract: one fragment URI, VIEW and CREATE, a sandboxed pane, signed model bytes

Status: accepted by the owner 2026-12-09, all decisions. Decisions 7, 7a and 8 were accepted earlier, 2026-12-08 (7a
with the longer late window for photo records and the idempotency retention default of 14 days). Decision 10 was
amended on acceptance with the personal pane preference; the viewer limits of decision 5 are accepted for v1.
Amended 2026-12-09, owner-directed: the bridge of decision 5 is two-way (navigation by model, optional and **off by
default**, decision 5a and the keys of decision 10); the viewer may ask for a fresh packet (`need-packet`, supervisor
question Q10: yes); the six drafted message shapes (P2-VP2 decision D19) are approved as drafted and merged into one
version 1 table of twelve types; "What a packet is" added to decision 5
Amended 2026-12-09 (P2-VP2 Q14, accepted by the orchestrator): the origin rules and the pinned public suffix list live
in core, `packages/tl-core/src/tl_core/viewer/` (`origin.py`, `data/public_suffix_list.dat`, `PSL.md`), not in `tl-web`;
the settings write check runs in core and shares one function with the mount check. Shared path-style hosts (object
storage and static-hosting domains where every tenant is a path or subdomain of one host) are refused as a viewer origin
(`SHARED_PATH_HOSTS`, found by the S2 security review)
Date: 2026-12-08
Deciders: repository owner (decides; approver of every gate); design lead (draft); orchestrator (plan of record
`build-spec/tranche-2026-12-08.md`, check F1 to F15). New CSP, bearer route, core interface, schema package and
settings: a human gate (§25.5). Revised 2026-12-08 on the owner's answers (external mode, hosting, decisions 7, 7a and 8) and 2026-12-09 on
acceptance (pane preference, viewer limits, the wave 2 re-cut as increment P2-VP2 on main, base `f083d275`).
Brief sections: §10 (`xref` fields), §10.6, §23 (models), §16, §8, §18.12 (agents propose), §20.1 (file slots), §25.5.
Builds on ADR-0006 (no AGPL code in the product), ADR-0009, ADR-0010, ADR-0016, ADR-0017, ADR-0029, ADR-0031. Folds
in and partly supersedes ADR-0023 (decision 9). Specs: `specs/drawings-model-panel.md`, `module-designs/models.md`.

## Context
The owner has a client-side model viewer on xeokit and web-ifc, with its own markup, BCF issues and exports to static
HTML and PDF. xeokit is AGPL, so the viewer stays a separate app loaded by URL from its own origin, never bundled or
served by us. The owner wants it as a collapsible pane on any web page, behind a flag, with two verbs: VIEW (an
element, a mini-model scope or a drawing region) and CREATE (start a record from a model fragment, with a photo). No
URI convention exists. Today the web client sends one constant policy (`tl_web/app.py` `CSP`, no `frame-src`), `/web/`
bodies are capped at 64 KiB (`tl_api.auth.BODY_LIMITS`), `tl_web/files.py` mirrors file reads only, and the session
cookie is `Path=/web`. Models (lite) has no element index, so no element id can be mapped to a record. A fragment is
a new way to name hidden things, so hidden, missing and unknown must answer alike (phrase 140, ADR-0016).

## Decision

1. **The fragment URI.** One ASCII string names a place in a model or on a drawing:
   ```
   fragment = "tlf:1/" kind "/" doc "@" rev [ "?" param *( "&" param ) ]
   kind     = "m" (model) | "d" (drawing)      doc = record id of the document (26-character id)
   rev      = revision record id | "~"         "~" floats to the current revision the reader may see
   model params, in this order, each at most once:
     s=<scope id>                  a mini-model scope (26-character id)
     e=<gid>*("."<gid>)            1 to 200 element ids; gid = [0-3][0-9A-Za-z_$]{21} (IFC GlobalId), no repeats
     b=minx,miny,minz,maxx,maxy,maxz        section box, model units, min < max on each axis
     c=p,<pos x,y,z>,<target x,y,z>,<up x,y,z>,<fov 1..179>  or  c=o,<pos>,<target>,<up>,<scale > 0>
   drawing params: p=<page 1..9999> then r=x0,y0,x1,y1 (fractions 0..1 of the page, origin top left, x0<x1, y0<y1)
   number   = ["-"] 1*7DIGIT ["." 1*4DIGIT]    no exponent, no "+", no leading zeros, no "-0"
   ```
   Worked examples (D, R, S stand for 26-character ids; G1 to G3 for GlobalIds such as `2O2Fr$t4X7Zf8NOew3FLOH`):
   | # | Fragment | Means |
   |---|---|---|
   | 1 | `tlf:1/m/D@~` | The whole model, current revision |
   | 2 | `tlf:1/m/D@R` | The model pinned to revision R |
   | 3 | `tlf:1/m/D@~?s=S` | Mini-model scope S of the current revision |
   | 4 | `tlf:1/m/D@R?e=G1` | One element |
   | 5 | `tlf:1/m/D@R?s=S&e=G1.G2.G3` | Three elements inside a scope |
   | 6 | `tlf:1/m/D@R?e=G1&b=10.5,-4,100,22.5,8,106.25&c=p,30,-12,110,16,2,103,0,0,1,60` | Element, section box, perspective camera |
   | 7 | `tlf:1/m/D@~?c=o,0,0,150,0,0,100,0,1,0,45` | Plan view, orthographic camera |
   | 8 | `tlf:1/d/D@R?p=2&r=0.41,0.22,0.47,0.28` | A region of page 2 of a drawing revision |
   Parsing rules: one pure function in `tl_core/locators/fragment.py` parses and prints; the printed form is canonical
   and is the only form stored or compared. Refused: more than 6 000 characters, any byte outside printable ASCII,
   any `%` (no percent-encoding exists in the grammar), an unknown key, a repeated key, keys out of order, a model key
   on a drawing or the reverse, `r` without `p`, more than 200 ids, a bad id shape. Element ids are opaque: they are
   format-checked, stored and handed back, and never looked up in a model, counted or mapped to model content. The
   one use (added 2026-12-09): the reverse read of decision 9 compares them, as strings, with the ids stored in the
   `xref` values of records the reader can read; there is still no element index. The syntax check uses
   the string alone; every check after it reads data as the signed-in reader. The person sees one text for every
   refusal, malformed or not: **"That location is not available."** The API answers 422 `fragment_malformed` for a
   syntax failure and 404 `fragment_not_available` for everything else, both with that text and nothing more.
   *Reason: a closed, printable grammar with one canonical form can be compared, stored, logged and refused safely.*

2. **VIEW.** The pane is a slot in `base.html`: a 40 px rail, collapsed by default, no request and no frame element
   until the person opens it. Opening fetches `GET /web/p/{project}/pane`, which returns the frame (decision 5) only
   when the flags and the origin setting allow it (decision 10), else nothing. To show something, the page script
   posts the fragment to `POST /web/p/{project}/viewer/open`. The server parses it, resolves the document, revision
   and scope under the reader's class filter, and answers an **open packet**: the canonical fragment, a plain label
   (at most 120 characters), for a model up to 20 source URLs (signed or external, decision 4), the capability list
   and `ttl_seconds` (decision 5, "What a packet is"). The script hands
   the packet to the frame over the bridge, unchanged. The frame `src` is always the fixed viewer entry address; a fragment never
   appears in a URL sent to the viewer's host. A stored drawing does not use the frame: the server answers the PDF
   page `/web/p/{project}/files/{file_id}/view?page=&box=`. A record's own locations come from `GET
   /records/{id}/locations` (decision 9). The TUI shows the hits as text, each with an "open in the browser" link.
   **Page navigation (decided 2026-12-09).** Every `/web` page is a full server render, so a frame does not live
   across a page change. The viewer loads on demand only, never on every page: a new page draws the rail (or the
   open pane at its remembered width, decision 10) with no frame, no `/pane` request and no bridge traffic until
   the person presses "Show the model" in the pane or "View in model" on that page. Keeping one frame alive across
   pages is not built.
   *Reason: the server builds every link and every byte URL, so the page and the viewer never name a file.*

3. **CREATE.** One command, `models.CreateFromFragment` `{target_command, target_args, fragment, viewpoint?,
   snapshot_upload_id?}`, in the Models module, runs for people and is what an agent's proposal holds. `target_command` is a
   closed list: `RaiseRequisition` (labour, material, general), `RaisePunchItem`, `RaiseTechnical`, `PlanInspection`.
   Flow: (a) the viewer posts `create-from-selection` with a fragment, a BCF-style viewpoint and an optional snapshot;
   (b) the page uploads the snapshot through the web upload route (decision 7) and posts fragment and viewpoint to
   `POST /web/p/{project}/new/{command}/form`; (c) the server parses, resolves as the reader and returns the create
   form (decision 8) with the canonical fragment and viewpoint as hidden fields and the prefill; (d) on submit the
   server parses and resolves again, trusting nothing from the page, and in one unit of work (the seam of ADR-0031
   decision 17) runs the target command through the command door with its own access word, writes the `xref` values
   (decision 6), saves a `models.Viewpoint` linked to the new record, and attaches the photos; any refusal rolls all
   of it back. The command answers the target's own result (the stream id is the new record), so the web create
   route's photo hooks attach the photos in the same unit of work (decision 7a); the command has no `upload_ids`
   field. The snapshot is attached by `snapshot_upload_id`, in the same unit, to the Viewpoint and never to the
   target. **Viewpoint record:** `models.Viewpoint` follows the BCF viewpoint fields so a later BCF connector is a
   mapping: `guid` (the viewer's, optional), `perspective_camera` or `orthogonal_camera` (view point, direction, up
   vector, field of view or view-to-world scale), `clipping_planes` (at most 6, location and direction),
   `components.selection` (at most 200 GlobalIds), `fragment`, model, pinned revision, scope, `title` (at most 120
   characters), and the snapshot in its own file slot `snapshot`. The viewpoint JSON is capped at 16 KiB. Markup, BCF
   topics and comments stay in the viewer. A viewpoint takes the class of its model document, so the snapshot (a
   picture of the model) is hidden with the model; it is never a file of the target record. **Prefill** comes only
   from rows the reader can read: the model and scope titles as location text, and the record a visible link ties to
   the scope (an IWP or CWA) as `for_record_id`. A value that would come from a hidden row is simply empty, with no
   note. `attach-view` runs the same steps without a target command, on the record of the page shown; the record id
   comes from the server-rendered page, never from the message. It is the command `models.AttachView {record_id,
   fragment, viewpoint?, snapshot_upload_id?}` behind `POST /web/p/{project}/records/{record_id}/attach-view`; it
   replaces the record's `xref`. (Both commands use the word `models.annotate`, held by a person, never by an
   agent.) An agent calls the MCP tool
   `propose_create_from_fragment`, which files a proposal holding the command; agents attach no photo in v1.
   *Reason: one typed command gives people and agents the same checks, and a proposal can hold exactly one command.*

4. **Model bytes: two modes, set per file on the Models record (`storage`).**
   **`stored` (enforced).** The file is a file of a document revision in our store; the record holds no URL. The
   viewer fetches it only from `GET /viewer-bytes/{token}`, outside `/web`, so the session cookie is never sent and
   none is set. A token is issued only inside an open packet, after the class filter; it is an HMAC-SHA-256 over
   `{file id, project, account, expiry, random id}` under a key derived from the web secret with its own label.
   Scope: one file per token, GET and HEAD, byte ranges allowed. TTL: `viewer.bytes_ttl_seconds`, default 300,
   bounds 60 to 900; the viewer asks for a fresh packet when one runs out (the `need-packet` message of decision 5;
   every fresh packet is a new `viewer/open` call, filtered again and counted in the limit below). At redemption the server checks signature
   and expiry and runs the class filter again as the issuing account, so a reclassification or a disabled account
   bites at once. Every failure is one 404 with one body. Headers: `Access-Control-Allow-Origin` exactly the viewer
   origin, no credentials, `private, no-store`, octet-stream, `nosniff`. **CORS and ranges:** `Vary: Origin`; never
   `Access-Control-Allow-Credentials`; `Access-Control-Expose-Headers: Accept-Ranges, Content-Length,
   Content-Range`; a `Range` request header needs a preflight, so `OPTIONS` answers `GET, HEAD` and the one header
   `Range` (max age 600 s) the same for every token, valid or not, without reading it; `Accept-Ranges: bytes`; one
   range per request (206 with `Content-Range`; several ranges or an unsatisfiable one answer 416); `HEAD` gives the
   length; the 404 carries the same CORS headers, so the viewer reads the status and asks for a new packet. A file over `viewer.bytes_max_size` is
   refused, never truncated (R-P3-6). Limits: 20 sources per packet, 60 packets per person per 10 minutes. Logged:
   at issue the actor, project, model record, file id, expiry and token id (a hash); at redemption the token id,
   status and byte count; never the token (the access-log filter for `/web/q/` codes also hides this path).
   **`external` (not enforced).** The file stays in the owner's storage; the record holds one `https` locator (at
   most 2 000 characters, no user or password part) and no bytes. Our server never fetches, proxies, caches, signs
   or checks it; the open packet hands the locator to the viewer, which fetches it itself under its own rules. The
   frame allows no popup, so no interactive sign-in can run there: in v1 an external locator is in practice a
   public or a pre-signed link (owner 2026-12-09), and no credential passes through us or the bridge. A revision of
   an external file is the locator recorded on it; a new locator is a new revision. What we promise:
   the Models record, its fragments, the locations read, resolve and prefill follow the class filter as for any of
   OUR records, so hidden still equals missing for them. What we cannot promise: who can fetch the bytes (anyone
   holding the locator), a TTL, a fetch log, a size bound, or that a pinned revision still names the same bytes.
   Rules: no separate setting (owner 2026-12-08: external mode is available wherever the pane is); an external model or scope record is class
   `internal` and a stricter class is refused while it is external; a `restricted` or `privileged` record may not
   carry an `xref` to it and a Viewpoint of it is always `internal`, so it cannot link to such a record (ordinary
   refusals: the actor reads both ends); the record screens, the pane header, the hit list and the TUI list show
   **"external, access not enforced by the platform"** beside it; a snapshot of it is still re-encoded and stored by
   us. An external drawing opens in the viewer frame only, never in our PDF page. A packet may mix both modes; each
   source says `signed` or `external`.
   *Reason: stored bytes leave only after the filter, for minutes; external bytes were never ours to guard, so we say so.*

5. **Origin, CSP, sandbox, bridge.** One company setting `viewer.origin` holds an `https` origin (scheme, host,
   optional port; `http://localhost` allowed in dev and test only). It is refused when it equals the product's own
   origin or shares its registrable domain. `viewer.entry_path` (default `/`) is the path loaded.
   **Registrable domain (WEB-V1).** "Same registrable domain" needs the public suffix list. WEB-V1 vendors one
   pinned copy as a data file in `tl_core/viewer/` (amended 2026-12-09: core, so the settings write check and the
   mount share one function; unmodified, with its notice, date and hash; MPL-2.0 data, not code), read
   once at first use: no new dependency and no network read. A newer list arrives by a ticket. An unknown suffix
   follows the list's default rule; an IP address is refused as a viewer origin outside dev and test.
   **Deployment:** the viewer is a static app, so the owner may host its files on any separate domain (object storage
   or a CDN) and name it in the setting; same-site hosting stays refused. **CSP:** `CSP`
   becomes a function of that one value, read once at mount (setting effect `restart`): `frame-src <origin>` when
   set, `frame-src 'none'` when not; nothing else changes (`frame-ancestors 'none'`, `script-src 'self'` stay). No
   record, model, external locator or request can add an origin, and `/web` pages gain no `connect-src` or
   `img-src` host: external bytes are fetched inside the frame, under the viewer's own policy. **Frame:** `sandbox="allow-scripts allow-same-origin
   allow-downloads"`, `allow=""`, `referrerpolicy="no-referrer"`. `allow-same-origin` is needed so the frame keeps
   its real origin (without it `event.origin` is `null` and no exact target origin can be used); it is safe only
   because the origin is never ours, which the setting check enforces. No top navigation, popups, popups escaping
   the sandbox, forms, modals or pointer lock. **Embedding constraints, accepted by the owner for v1 (2026-12-09):**
   the sandboxed frame as written; no cross-origin isolation headers on `/web`, so no `SharedArrayBuffer` and web-ifc
   runs single-threaded; no popups, so no interactive sign-in for external files (decision 4); no fullscreen
   (`allow=""` stays and the frame has no `allowfullscreen`), so the pane at its widest is the largest view. The
   viewer build must work inside these; they are listed in the contract kit (`build-spec/viewer-contract-kit.md`).
   **What a packet is** (plain words, for the owner and the viewer builder; the kit's messaging page carries this
   text). A packet is one small bundle of plain data that one side hands the other over the bridge. Nothing else
   crosses.
   - **The open packet** is how our page tells the viewer what to show. It holds: the canonical fragment (the
     place); a plain label of at most 120 characters; 1 to 20 sources, each a URL marked `signed` (our stored file;
     the URL carries a token that works for a few minutes, for that one file) or `external` (the owner's own link,
     which we never check); the capability list (what the page accepts beyond the basics; in version 1 the one word
     `navigate`, or empty); and `ttl_seconds`, how long the signed URLs last, counted from receipt.
   - **Who makes it.** Only the server, in `viewer/open`, after it has checked as the signed-in reader that they may
     see the model. The page script passes it on unchanged. The viewer never builds one; the page never edits one.
   - **Why it is separate from the frame address.** The frame always loads the same fixed viewer address. A place
     or a token put in that address would reach the viewer host's logs, the browser history and referrers. The
     packet travels by message, inside the browser, to the one origin named in the setting.
   - **A fresh packet.** Signed URLs run out (default 300 seconds). When a source answers 404 or `ttl_seconds` has
     passed, the viewer sends `need-packet`. The page asks the server again for the place the PAGE last opened (the
     viewer names nothing), the server runs the same checks again, and the page sends `open` with the same `id`.
     The viewer keeps its camera and loads what it still needs. If the reader lost access meanwhile there is no
     packet: the page sends `close`.
   - **The hand-over packets** go the other way, when the person presses Create or Attach in the viewer: the
     fragment (what is selected), the viewpoint (camera, clipping planes, selected ids; at most 16 KiB) and one
     snapshot picture (PNG or JPEG, at most 2 MiB). The page treats all three as untrusted; the server checks again.
   - **The small ones.** `show` (page to viewer) and `navigate` (viewer to page) carry one fragment; `clear`,
     `close` and `need-packet` carry nothing. `show`, `clear` and `navigate` exist only while navigation is on.
   - **What never travels, in either direction:** cookies, session or CSRF tokens, account or person names, record
     ids, record titles or text, how many records matched, and any address for the page to go to.
   ```
   page to viewer:  {"tl":1,"type":"open","id":"p-17","json":"{\"fragment\":\"tlf:1/m/D@R?e=G1\",
     \"label\":\"Pipe rack A, level 2\",\"sources\":[{\"url\":\"https://viewer-bytes.example/viewer-bytes/<token>\",
     \"mode\":\"signed\"}],\"capabilities\":[],\"ttl_seconds\":300}"}
   viewer to page:  {"tl":1,"type":"create-from-selection","id":"v-4","json":"{\"fragment\":\"tlf:1/m/D@R?e=G1.G2\",
     \"viewpoint\":{\"perspective_camera\":{...},\"components\":{\"selection\":[\"G1\",\"G2\"]}}}",
     "blob":<the PNG, 310 KiB>}
   ```
   **Bridge** (`static/viewerbridge.js`): every message is
   `{tl: 1, type, id, json, blob?}`, where `json` is a string of at most 64 KiB parsed against a closed shape per
   type, and `blob` is allowed only on the two hand-over types (PNG or JPEG, at most 2 MiB). Version 1 has twelve
   types, six each way (owner 2026-12-09: the six first shapes approved as drafted, `need-packet` added, navigation
   added). "Nav" marks the three that exist only while navigation is on for the person (decision 5a).
   | Type | Direction | Body (closed) | Effect |
   |---|---|---|---|
   | `ready` | viewer to page | `viewer_version`, `versions` (`[1]`), `verbs` (the types the viewer handles or sends, from `open`, `show`, `selection-changed`, `create-from-selection`, `attach-view`, `navigate`, `need-packet`) | The page may now post; nothing is posted before it |
   | `hello` | page to viewer | `version` (1), `capabilities` (closed list; `navigate` or empty) | The page's one answer to `ready`: the version both speak, and whether navigation is on. The viewer hides its "records here" control unless `navigate` is listed |
   | `open` | page to viewer | open packet: `fragment`, `label`, `sources` (1 to 20 of `{url, mode}`), `capabilities`, `ttl_seconds` (when a source is signed) | The viewer loads the sources and shows the fragment. With the `id` of a `need-packet` it is a fresh packet: keep the view, load what is needed |
   | `show` (Nav) | page to viewer | `fragment`, `label`, `mode` (`select`, `highlight` or `isolate`) | No bytes: show another place in the model already open. The fragment's `e` names the elements, `b` the section box, `c` the camera (none: fit to the elements). Sent only for the same `kind/doc@rev` as the last `open`; the viewer ignores any other |
   | `clear` (Nav) | page to viewer | empty | Drop what `show` selected, highlighted or isolated; the model stays loaded |
   | `close` | page to viewer | empty | Unload the model and free memory: the pane collapsed, or a fresh packet was refused |
   | `result` | page to viewer | `ok`, `text` (one of five fixed texts: the four drafted and "Shown on the page.") | Ends the viewer message with the same `id` (a hand-over or a `navigate`) |
   | `selection-changed` | viewer to page | `fragment` | Enables Create and Attach; no server call; at most 4 a second. Never starts navigation |
   | `create-from-selection` | viewer to page | `fragment`, `viewpoint`, snapshot blob | Starts decision 3 |
   | `attach-view` | viewer to page | `fragment`, `viewpoint`, snapshot blob | Decision 3 on the shown record |
   | `navigate` (Nav) | viewer to page | `fragment` (a model, with `s` or with `e` of at most 20 ids) and nothing else | The person asked in the viewer for the records at this place. The page asks the server (decision 9, reverse read) and lists the answer in the pane header. The page never changes address on a message |
   | `need-packet` | viewer to page | empty | The signed URLs ran out. The page calls `viewer/open` again for the fragment it last opened and sends `open` with this `id`; refused, it sends `close` |
   Shapes drafted in P2-VP2 (D19) and approved: one camera exactly in a viewpoint; a source is `{url (https), mode}`;
   `blob` is described in the schema by `{type, size}`. Added here, all additive: `hello`, `show`, `clear`, `close`,
   `navigate`, `need-packet`; three more `verbs`; `capabilities` and `ttl_seconds` on the packet; the fifth text.
   The page accepts a message only when `event.origin` equals `viewer.origin` exactly **and** `event.source` is the
   frame's own window, and drops anything else silently. It posts with `targetOrigin` set to exactly `viewer.origin`,
   never `*`. No session token, CSRF token, cookie value or account name ever crosses the bridge; what crosses is the
   fragment, the label and the source URLs of decision 4 (signed or external). Navigation adds no data to that
   (checked 2026-12-09): page to viewer it adds one capability word, a number of seconds, a mode word and one fixed
   text; viewer to page it adds only a fragment. Viewer text is shown as text only.
   **Version rule.** `tl` is the bridge version and only 1 exists. Either side drops, silently, a message whose `tl`
   it does not know. `ready` lists the versions the viewer speaks and the page answers in the highest both know. A
   later `tl: 2` may add types or fields; the shapes of version 1 never change, and a page that knows only 1 drops
   every `tl: 2` message. **What freezes when (2026-12-09):** the fragment grammar is frozen now (its parser is
   merged). The version 1 message shapes may still GROW, by whole types and optional fields only, until WEB-V1
   merges; from that merge they are frozen and any change is `tl: 2` and an owner decision. The kit says so on its
   first page, and each kit release before the freeze lists what was added.
   **Hostile cases the conformance test must cover** (each is dropped with no server call, no answer and no change
   on the page): a message from another origin; the right origin from a window that is not the frame (a second
   tab, a nested frame); origin `null`; any message before `ready`; an unknown `type`; an unknown `tl`; a type sent
   in the wrong direction (`result` or `open` from the viewer); `json` missing, not a string, over 64 KiB, not
   JSON, or with a key outside the closed shape (`__proto__` and `constructor` included); a fragment the parser
   refuses; a `blob` on a type that takes none, over 2 MiB, not a `Blob`, or not PNG or JPEG by signature (SVG
   and HTML named as an image); a transferred port or other transferable (ignored); a repeated hand-over `id`
   (the first counts); a flood (`selection-changed` over 4 a second, hand-overs over 6 a minute); viewer text
   that carries markup (shown as text); a message after the pane closed or the frame navigated elsewhere.
   Added with navigation and `need-packet` (2026-12-09), each dropped the same way: a `navigate` while navigation
   is off for the person; `hello`, `show`, `clear` or `close` sent by the viewer (wrong direction); a `navigate`
   whose fragment is a drawing, has neither `s` nor `e`, or has more than 20 ids; a `navigate` or `need-packet`
   with any other key (an address, a record id, a label, a fragment on `need-packet`); a `navigate` flood (over 1 a
   second or 30 in 10 minutes; one in flight, later ones dropped); a `need-packet` before the page has sent any
   `open`, or over 1 in 10 seconds or 12 in 10 minutes. And three that are asserted, not dropped: an accepted
   `navigate` leaves the page address unchanged and follows no link (only a click on the page's own list does); it
   leaves a form the person is filling untouched; no text from the viewer appears in the list.
   The owner implements the viewer side. FRAG-0 publishes the contract kit he builds against (grammar and vectors,
   the message schema, sample packets, a fake host page that stands in for our page, the constraints sheet). WEB-V1
   delivers the reference page (the fake viewer, one static file that stands in for his viewer) and the message
   conformance test that either side can run. The release proof is the fake viewer; a run against the real viewer
   is the owner's own sign-off, separate from the release.
   *Reason: one static origin keeps the policy constant, and the viewer is treated as untrusted content throughout.*

5a. **Navigation by model, both ways (owner-directed 2026-12-09; optional, off by default).** One switch per
   person (decision 10) turns both directions on. Off is the default and the state WEB-V1 ships first.
   **The page drives the viewer.** While the frame is alive on a page, a click or Enter on a location the server
   rendered (a record's locations, a row of a hit list or log, decision 9) makes the pane follow: the same model
   gets `show`, another model a new `viewer/open` and `open`, a record with no place the reader can see gets
   `clear` and the one text in the pane header. Highlight, isolate, section box and camera are the `mode` word and
   the fragment's own `b` and `c`; there is no separate camera message. The page sends only fragments the server
   gave it, never one echoed from the viewer, and at most 4 `show` a second. Sequence "person opens a record, the
   pane follows": (1) the record page renders, with no frame (decision 2 stands: the viewer loads on demand); (2)
   the person presses "Show the model"; `/pane` answers the frame and says whether navigation is on; (3) viewer
   `ready`, page `hello`; (4) the page posts the record's first location to `viewer/open` and sends `open`; (5) the
   person clicks another location or row: `show`, or `open` for another model; (6) the pane collapses: `close`.
   With navigation off, steps 1 to 4 and 6 are the same and step 5 needs "View in model", which sends `open`.
   **The viewer drives the page.** Sequence "person clicks an element, goes to a record": (1) the person selects
   an element and presses the viewer's "records here" control, which the viewer shows only when `navigate` is
   listed; (2) the viewer sends `navigate` with the fragment; (3) the bridge checks origin, source, shape, the
   parser, the switch and the rate, else drops; (4) the page posts the fragment to `POST
   /web/p/{project}/viewer/records` with the cookie and CSRF token; (5) the server resolves and reads as the reader
   (decision 9, reverse read) and answers a rendered list; (6) the page puts it in the pane header under "Records
   at this place" and sends `result` "Shown on the page.", the same text for no rows and for many; (7) the person
   clicks a row: an ordinary link the server built, a full page load; (8) on the new page the pane follows as
   above, once the person shows the model.
   **Navigation is a suggestion from an untrusted frame.** So: the server decides which records exist for the
   reader, never the viewer; the message carries a fragment only, so there is no address or record id to trust; the
   page shows what it would open (type, number, title, from the server) and moves only on the person's own click in
   our page, even for a single row, because a frame that could move the page could throw away a half-filled form;
   limits are 1 `navigate` a second and 30 in 10 minutes at the bridge, and 60 reverse reads per person per 10
   minutes at the server (429); nothing about the answer goes back to the viewer but the fixed text.
   **Not built (listed in `DEFERRED.md`):** going straight to the record when one row matches; loading the viewer
   by itself on the next page so the pane follows across a page change; `create` and `attach` capability words; an
   element index; the reverse read as an MCP tool; live follow of the selection without the "records here" press.
   *Reason: following is useful only if the person asked for it, and a viewer may point but never steer.*

6. **The `xref` property set.** Defined in the platform schema package `tl.spatial@1.0.0`
   (`schema/fixtures/`, file `tl.spatial@1.0.0.yaml`; amended 2026-12-12: the registry reads only the top of the directory), `applies_to` the three requisition types, `quality.PunchItem`,
   `correspondence.TechnicalItem` and `quality.Inspection`; other types join by a package version. Written with
   `SetPsetValues`, so it is current state and can be corrected later. A module may name a guard for a pset write (`ModuleSpec.pset_guards`, amended 2026-12-12, owner-approved with P2-MOD2 S6): it runs after validation in the same transaction, fails closed, and the Models module registers the `xref` guard that refuses a reference to a model the writer cannot read or that is stricter than the record.
   | Field | Type | Promoted column (`materialize: true`) |
   |---|---|---|
   | `kind` | `model` or `drawing` | yes |
   | `document_id` | record id | yes |
   | `revision_id` | record id, empty when floating | yes |
   | `scope_id` | record id, optional | yes |
   | `viewpoint_id` | record id, optional | yes |
   | `page` | integer, drawings only | yes |
   | `fragment` | canonical string, at most 6 000 characters | no |
   | `location_text` | plain text, at most 200 characters | no |
   A write is refused when the model document's class is stricter than the record's class (the actor reads both, so
   the refusal tells nothing new). Schema label: `schema`; approver: the owner; one APPROVALS line.
   *Reason: a property set is current state, editable, already allowed on all four targets, and needs no ledger change.*

7. **Photo slot and web upload.**
   Status: accepted by the owner 2026-12-08 as written, with one condition: "we might be offline (potentially
   mobile) and syncing the photo and ledger later". Decision 7a answers the condition.
   A file slot `photo` on the four targets: JPEG, PNG and WebP by signature
   (`tl_core.filesig`), at most 15 MiB each and 10 per record, optional everywhere. A person's photo is stored as
   uploaded, EXIF and GPS included; thumbnails are derived without metadata. EXIF is part of the file, so only people
   who can read the record can read it; any path that sends a file outside the company (guest link, transmittal,
   webhook, export, email) sends a re-encoded copy without metadata, and until such a path can do that it leaves
   `photo` files out. A viewer snapshot is always re-encoded by the server in the bounded worker (at most 2 MiB in,
   16 megapixels, 4 096 px a side, metadata dropped) before it is stored. **Upload route:**
   `POST /web/uploads/p/{project}`, multipart, one file per request, cookie session plus `csrf.verify` (token and
   origin), `guard("file.upload")`, its own body-limit row of 16 MiB placed before the `/web/` row, images only in
   v1, 30 uploads per person per 10 minutes. It answers an upload id, which only the same account may attach, and only
   through decision 3 or the record's own attach action; an upload not attached within 24 hours is removed.
   *Reason: a slot bounds type and size where an unslotted file would allow any type up to 5 GiB.*

7a. **Offline and later sync (the owner's condition on decision 7).** Status: accepted by the owner 2026-12-08
   (with the longer window for photo records). A phone that is offline
   queues the create command and its photos in the store and forward outbox of ADR-0031 (decisions 9, 10, 16, 17;
   `module-designs/forms-store-and-forward.md` §4). No new mechanism, no replica, nothing written while offline.
   - **(a) Order and ids.** Bytes first, command second (§4.3): the outbox uploads each photo, puts the answered ids
     in `upload_ids`, then delivers the command once with one `Idempotency-Key` minted at Submit (P2-X1); a command
     whose uploads are not all answered is not sent. The upload id stays server-issued. The phone sends the SHA-256
     of the bytes with each upload; the server computes its own, refuses a mismatch, and answers the same id when
     the same account sends the same bytes to the same project again while the first upload is unattached. The
     online create route takes the same key as a hidden field, so a double submit on a poor connection writes once.
     *Reason: a dropped connection is retried without a second file, and no id chosen by a client has to be trusted.*
   - **(b) The 24 hours** count from the moment the server has the bytes, never from when the photo was taken; days
     offline cost nothing, because the phone holds the bytes until its command is accepted. Sending the same bytes
     again restarts the clock, and the outbox does that for any upload older than 12 hours before it delivers. A
     command that names a removed, unknown or other account's upload is refused whole with the reason `upload_missing`
     and writes nothing; the item goes to "Needs attention" with its photos, and "Send again" uploads them and uses a
     new key.
     *Reason: a record that quietly lost its photo is worse than one that arrives late.*
     **Late window for photo records (owner 2026-12-08: 72 hours is too short for them).** A queued create that is
     delivered with at least one upload (a photo, or a viewer snapshot) may be up to 7 days old:
     `forms.late_accept_hours_with_photo`, default 168, a setting of its own. 7 days is the proposed default; the
     owner can change the setting. It applies to the create commands that carry a `photo`: `RaisePunchItem`,
     `RaiseTechnical` and `RaiseRequisition`, sent directly or as the `target_command` of `CreateFromFragment`
     (`PlanInspection` has the slot but is never queued, see f). Every other queued item, a create without uploads
     included, keeps the 72 hours of `forms.late_accept_hours` (ADR-0031 decision 16). Age is measured as decision 16
     measures it, from Submit to receipt. "Too late" for such a record means: the command is refused whole with the
     reason `too_late`, nothing is written, the uploads it names are freed at once, and the item is listed under
     "Needs attention" with its photos, the same as `upload_missing`. Nothing is sent again by itself: the person
     looks at it and submits it again as a new item (new Submit time, new key), or discards it.
     Checked for a phone offline the full 7 days: the phone keeps the bytes and the server holds them only from the
     moment they arrive, so the 24 hour hold and the held bound never see the days offline; uploads go up just
     before their command, so the 12 hour refresh only matters when a drain is interrupted, as before; the session
     has ended (12 hours), so the person signs in before anything is sent; the outbox checks the age before it
     uploads, so an item past the window costs no bytes, and the server's check stays the authority. One condition:
     a key must not outlive the idempotency window, so the setting is refused unless it is at least
     `forms.late_accept_hours` and below `idempotency.retention_days`. That default was 7 days, which 168 hours
     equals and does not stay below. **Accepted by the owner 2026-12-08:** the `idempotency.retention_days` default
     becomes 14 days, so it stays above the photo window of 168 hours (7 days), which does not change. The default
     is defined in `schema/settings/platform.yaml` (key `idempotency.retention_days`, `default: 7`, maximum 90, so
     14 is inside the range); W2 changes it there to 14, and updates the "default 7" text in
     `schema/core/idempotency.yaml` with it. It is an additive settings default change and rides W2. The purge job
     is not shipped, so nothing behaves differently today.
     *Reason: a photo record raised on a remote site is the costliest item to lose and to raise again from memory.*
   - **(c) Limits for a backlog.** 15 MiB a file and 10 a record stay. The rate becomes 120 uploads per person per
     10 minutes, and a second bound caps what one account holds unattached: 100 uploads and 500 MiB. Over either
     answers 429 with `Retry-After`. A repeat of bytes already held counts against neither. The outbox drains one
     record at a time (its photos, then its command, which frees the held space), so a backlog of any length passes.
     *Reason: bound what the server holds for one account, not how fast an honest backlog drains.*
   - **(d) Times.** As ADR-0031 decision 17: the receipt time is the only time applied. `recorded_at` and the typed
     dates of the new record are the authority's; `captured_at` (the device clock at Submit) and the measured skew
     are kept on the delivery event and shown on the record as "Raised on site <captured>, received <received>". A
     photo's EXIF time stays in the file and is never read as a time of the record. Fragment, access and class are
     resolved at receipt as the person then is (decision 3 step d): a create has no target version, so only lost
     access, a hidden or missing thing, or `upload_missing` refuse it. Anything the phone shows offline (pick lists,
     location text) is last-known under "As of <time>. Not live." (ADR-0031 decision 15).
   - **(e) Viewer offline.** Whether the viewer page and a model open offline is the viewer's own caching; stored
     bytes need a fresh signed URL, so they do not. If the viewer does post `create-from-selection` offline, the phone
     queues what the page was given: the fragment string, the viewpoint JSON (16 KiB) and the raw snapshot (2 MiB) as
     a blob. Nothing needs the server before queuing: the form comes from `CREATE_UI` without prefill, and at sync
     the snapshot goes through the upload route marked as a snapshot and is re-encoded there before it is stored.
   - **(f) Schema and settings, all additive.** The unattached upload row (W2) holds `content_sha256`, `received_at`
     and `kind` (`photo` or `snapshot`). Company settings, platform admin: `web.upload.rate_per_10min` (120),
     `web.upload.held_max_count` (100), `web.upload.held_max_bytes` (500 MiB), `forms.late_accept_hours_with_photo`
     (168; `forms.late_accept_hours` itself arrives with P2-FORMS-SF, unchanged at 72), and the existing platform
     setting `idempotency.retention_days`, whose default W2 raises from 7 to 14 in `schema/settings/platform.yaml`
     (owner 2026-12-08). The owner confirmed the
     three upload numbers on 2026-12-08. `models.Viewpoint` is
     `tl:offline: draft_only` with the drafting command `CreateFromFragment`, which may be queued only when
     `capture_allowed` allows its `target_command` on the target type; the Models module makes both calls. One new
     refusal word, `upload_missing`; `too_late` is the word of ADR-0031, reused. No core interface changes here:
     these ride gates 3 and 6. `PlanInspection` is not a drafting command, so an inspection is planned online only
     (owner confirmed 2026-12-08; no offline-class change).
   - **(g) Work.** This tranche builds the server half, so a phone outbox needs no change to it later (owner
     confirmed 2026-12-08; the phone outbox stays Phase 3): W2 +0.75 (0.5: hash and repeat upload, held bound, 12 and
     24 hour clocks, snapshot kind, key on the create route; 0.25: the late window setting, `captured_at` beside the
     key on the create route, the `too_late` refusal that frees its uploads), MOD-3 +0.25
     (whole refusal on `upload_missing`, the capture rule, create without prefill), MOD-1 and PHOTO-1a unchanged.
     The phone half is a new item SF-CREATE, about 2 points, built with P2-FORMS-SF in Phase 3 (ADR-0031 decision
     17): create forms and photo blobs in the outbox, "Needs attention", the age check before upload, the snapshot
     queue. Deferred (listed in
     `DEFERRED.md`): SF-CREATE itself, device or EXIF time as a record time, stored model bytes offline, queued
     `PlanInspection`, resumable upload of one large photo, last-known prefill for offline create forms.

8. **Create forms: ACTION_UI-style forms built from command models, not forms-engine create sources.**
   Status: accepted by the owner 2026-12-08. Read in the code: `FormSource.binding` is frozen and keyed on an existing record, so a create source is a change to a frozen
   contract; a template per create command would repeat the field rules the command model already holds; format 2
   has no record picker and no repeated lines; the web fill projection leaves photo fields out; and fragment, viewpoint and
   photos are server-held context, not answers. `ACTION_UI` already turns answers into a command model and runs it
   through `run_command`, but its route needs an existing record and an offer. So: a sibling table `CREATE_UI`
   (`tl_tui/create_ui.py`, re-exported by `present.py`, importing no Textual module) with one row per create command
   (fields, build function, the page it is offered on), and a route pair in `tl_web` beside `actions.py`:
   `POST /web/p/{project}/new/{command}/form` and `POST /web/p/{project}/new/{command}`, CSRF on both, the command's
   own access word as the only gate on the command, a command not in `CREATE_UI` answering the 404 page. As built
   in P2-VP1 and accepted: a project the person cannot read answers the 404 page before the access word is asked. `FormField` gains the kinds
   `number`, `date` and `record` (a pick from rows the reader can see). **For W1** this means no new framework: one
   builder piece (table, route pair, three field kinds, the form template) and one H ticket per form. The forms
   engine stays the path for checklists, permits and store and forward; a create source can be projected from
   `CREATE_UI` when the Phase 3 outbox needs it. The X5a C4 wait is waived for these forms.
   *Reason: the command model is already the one source of field rules, and the terminal can reuse the same table.*

9. **Locator contract, and ADR-0023.** ADR-0023 is accepted as amended here. Kept: its decisions 3 (the route owns
   the filter), 5 (one client method) and 6 (scope). Superseded text: in decision 1, `LocatorQuery` holds the record
   id and the kinds only (no caller-passed tag, identifiers, bounds or CRS; spec check F6) and a hit has no `rank`
   and no `hit_id` (F1, F2); `ModelHit.view` and the drawing page and region fields are replaced by one `fragment`
   (decision 1), with the label, confidence and `matched_on` kept; in decision 4, `TL_MODEL_VIEWER_URL`, the
   `workspace` and `external` open kinds and the base64 view of at most 2 KB are dropped, and `open` becomes
   `{kind: pane | pdf | none}` with the fragment; the preview route stays deferred. Added to decision 2: a built-in
   locator `xref` that reads the promoted columns of decision 6 for the record itself; `fake` stays for tests and
   `none` stays the default. The fragment grammar and its parser freeze when FRAG-0 merges (the owner builds against
   them); the other types freeze in `tl_core/locators/contract.py` when MOD-2 merges.
   **Reverse read, place to records (added 2026-12-09 for decision 5a; MOD-2).** `tl_core.locators.referrers(viewer,
   project, fragment)`, `ClientInterface.referrers`, the API route `GET /projects/{project}/locations/records` (a GET, so the twin walk
   reaches it) and its web mirror `POST /web/p/{project}/viewer/records` (a POST with the CSRF token, as the shipped
   bridge posts it; the data is read through the API's function). Input: one model fragment with `s`, or `e` of at most 20
   ids. Steps: parse; refuse unless navigation is on for the reader; resolve document, revision and scope as the
   reader; read the rows of the six `xref` types whose promoted `kind` is `model` and `document_id` is that
   document (and `scope_id` that scope, when the fragment has no `e`) through the reader's class filter, newest
   first, at most 2 000; for `e`, parse each row's stored `fragment` and keep the rows that share an id. The
   revision is not compared: a GlobalId names the same element in every revision. Answer: at most 50 rows (type,
   number, title, location text, a link the server builds) and a "More" cursor; no total. No row, a hidden model
   and a missing one give one text, "No records you can see mention this place."; a refusal gives the text of
   decision 1. **What it needs:** only the promoted columns of decision 6 and the parser of decision 1; no new
   table, column, index, event or schema line. **What it costs:** up to six reads on a promoted column and at most
   2 000 short parses a call (when the cap is reached, counted after the filter, the list says "Only the newest
   2 000 records on this model were searched."); about 0.5 point in MOD-2. It returns rows only once records carry
   `xref` values, which the web writes from MOD-3 on. The cursor is keyed (label `referrers-cursor-v1`; the MAC covers project,
   document, fragment, position and clearance) with a key derived from the web secret; an agent reads navigation as
   off.
   *Reason: one fragment string replaces three ways of describing a place, and the leaks the spec check found go.*

10. **Feature flag and settings.**
    | Key | Scope | Default | Who may set |
    |---|---|---|---|
    | `viewer.origin`, `viewer.entry_path` | company | empty, `/` | platform admin; effect `restart`, risk `dangerous` |
    | `viewer.pane.allowed` | company | false | platform admin |
    | `viewer.pane.enabled` | project | false | project admin or platform admin |
    | `viewer.bytes_ttl_seconds`, `viewer.bytes_max_size` | company | 300, 2 GiB | platform admin |
    | `ui.web.viewer_pane` (bool) | platform, company, project, user | true | the person, for themselves; lockable; effect `live` |
    | `viewer.navigation.enabled` | project | true | project admin or platform admin; the project's force-off |
    | `ui.web.viewer_navigation` (bool) | platform, company, project, user | **false** | the person, for themselves; lockable; effect `live` |
    The pane exists for a request only when the origin is set, `allowed` is true, the project's `enabled` is true
    and `ui.web.viewer_pane` resolves to true for the person. Setting `enabled` to true while `allowed` is false is
    refused by a settings check; turning `allowed` off turns every project off at once. An agent never sets any of
    them (it proposes, ADR-0017).
    **The personal pane preference (owner 2026-12-09).** Where a project allows the pane it is ON for everyone and
    COLLAPSED to the 40 px rail: opt-out, not opt-in. Layer rules for `ui.web.viewer_pane`: a person writes only
    their own layer; a company (platform admin) may lock the key on or off, and a lock beats every personal value; a
    project value is only a default for its members; a project forces the pane off only through its existing flag
    `viewer.pane.enabled`, never through this key. The person's switch is on a new page "My preferences"
    (`/web/me/preferences`, this one switch; shown fixed, with one line saying so, when the company locked it) and
    as the item "Turn off for me" in the rail menu (a CSRF post that writes the caller's own layer). Turning it back
    on is on the preferences page, since the rail is then gone. Open or collapsed, and the width, are remembered per
    browser in browser storage (two keys, no id, fragment or token in them; cleared at sign-out). They are not
    settings and never reach the server.
    **What off guarantees** (personal off, or locked off), on every `/web` page: no rail, no slot element, no bridge
    script tag and no layout column in the HTML; `GET /web/p/{project}/pane` answers the same empty body as when the
    project flag is off; `POST /web/p/{project}/viewer/open` refuses with the one text of decision 1, so no token is
    minted and nothing is logged as issued; the "View in model" action is not drawn anywhere. **What off keeps:** the
    location text on records and hit lists, and a stored drawing's PDF page (our own page, no frame).
    **Links when off (owner 2026-12-09):** a link that would have opened the pane (the TUI's "open in the browser",
    a copied address) opens the record page with its location text and no pane; a stored-drawing link still opens
    the PDF page; nothing offers the model.
    **The honest limit:** `frame-src` stays the company's viewer origin in the header for every person. The policy
    is one value read at mount (effect `restart`), not a per-person header, so off means nothing we send creates a
    frame or mints a token, not that the browser would refuse one.
    **Off-state tests** (A2; each run for personal off and for locked off):
    (a) page bytes: no rail, slot element, bridge script tag or layout column on a record page, a log page and the
    document viewer, compared with the same pages for a person who has it on;
    (b) `/pane` is empty and byte-equal to the answer when the project flag is off;
    (c) `viewer/open` refuses a valid fragment of a visible model with the one text, and the signing function is
    never called (no token, no issue log line);
    (d) no "View in model" action on record pages and hit lists; the location text is there and the stored-drawing
    PDF page opens;
    (e) layers: locked off beats personal on, locked on beats personal off, the project flag off beats all of them, a
    project value of the key is a default only, and `enabled` without `allowed` is still refused;
    (f) writes: the switch and "Turn off for me" need the CSRF token, write only the caller's own layer and take
    effect on the next request with no restart; an agent and another person cannot set it;
    (g) the `Content-Security-Policy` header is the same for on and off (the limit above, pinned), and sign-out
    clears the two browser storage keys.
    **Navigation switch (owner-directed 2026-12-09; default off).** Navigation (decision 5a) is on for a request
    only when the pane exists for it (the four conditions above), the project's `viewer.navigation.enabled` is true
    and `ui.web.viewer_navigation` resolves to true for the person. The layer rules are those of the pane key: a
    person writes only their own layer; a company may lock the key on or off and a lock beats every personal value;
    a platform, company or project value is only a default (a company that wants it on for everyone sets its layer
    to true, with or without a lock); a project forces it off only through `viewer.navigation.enabled`. The shipped
    default is off at every layer, so a person opts in: a second switch on "My preferences", "Follow records in the
    model and find records from the model", drawn only where the pane is on, shown fixed when locked.
    **Checked in two places.** Server: one function decides it; its answer is in the `/pane` answer (an attribute
    of the frame), in the capability list of every open packet (`viewer/open`), and is the first check of the
    reverse read. Client: the bridge reads the attribute once when the frame is made and keeps it; no message can
    change it.
    **What navigation off guarantees:** the page script never sends `show` or `clear` and follows nothing by
    itself; a `navigate` from the viewer is dropped with no server call, no list and no answer; `hello` and every
    packet list no `navigate`, so the viewer hides its control; the reverse read refuses with the one text for any
    fragment and reads nothing. **What it keeps:** `open` on "View in model", `need-packet`, `close`, both
    hand-overs, and `selection-changed`, which enables Create and Attach only and never causes a server call.
    **Navigation off-tests** (each for the default, personal off, locked off and the project flag off):
    (h) the `/pane` attribute and every packet's capability list are empty (the packet part is MOD-2's);
    (i) the bridge drops `navigate` and makes no request, and never posts `show` or `clear` (WEB-V1, node test);
    (j) the reverse read refuses a valid fragment with the one text and the read function is never called (MOD-2);
    (k) layers as (e), and: a new person has it off; pane off means navigation off; locked on does not beat the
    project flag (A2);
    (l) writes as (f): the switch needs the CSRF token and writes only the caller's own layer (A2).
    *Reason: plain booleans say exactly who allowed what, and off is the state with no frame, no request and no token.*

11. **Confidentiality per route.** In every row a hidden, a missing and an unknown thing give the same status, body
    and timing class. Each route is classified in the five-reader walking tests (`test_confidentiality_walk.py` in
    `tl-api` and `tl-mcp`, and a new twin in `tl-web`): user, controller, agent, admin, system.
    | Route | Request | Hidden, missing or unknown answers |
    |---|---|---|
    | `GET /records/{id}/locations` | record id, kinds, limit, cursor | Record: 404 `record_not_found`. A hit on a hidden document: not there; no count, one empty text |
    | `POST /web/p/{project}/viewer/open` (MOD-2) | fragment | The one refusal text (decision 1); no packet, no label, no token. The same refusal when the pane is off for the person (decision 10) |
    | `GET /viewer-bytes/{token}` | token | One 404 body for bad, expired, hidden, deleted and oversize |
    | `POST /web/p/{project}/new/{command}/form` | fragment, viewpoint | Fragment: the one refusal. Prefill from a hidden row: empty field, nothing said |
    | `POST /web/p/{project}/new/{command}` | form, fragment, viewpoint, upload ids | The one refusal; nothing written. A hidden `record` field value fails as an unknown one |
    | `POST /web/p/{project}/records/{record_id}/attach-view` (MOD-3) | fragment, viewpoint, snapshot id | The record id is the path's, never the body's. A hidden, missing or other-project record: the one 404 page. A hidden model: the one refusal; nothing written |
    | `POST /web/uploads/p/{project}` | one image | Unknown or hidden project: the 404 page. Another person's upload id: unknown |
    | `GET /web/p/{project}/pane` | none | Empty when off for the company, the project or the person; depends on settings only, never on what exists. The navigation attribute likewise depends on settings only |
    | `POST /web/p/{project}/viewer/records` and `GET /projects/{project}/locations/records` (MOD-2, MOD-3) | one model fragment | Navigation off, or the model hidden, missing or unknown: the one refusal text of decision 1. No visible record: one empty text. Hidden records are not there; no total, no gap |
    | `GET` and `POST /web/me/preferences` (A2) | the one switch | The caller's own layer only; names no project, record or model |
    | MCP `propose_create_from_fragment`, `get_locations` | as above | The same functions and texts; an agent reads `internal` only |
    | Viewpoint and snapshot reads (records, files) | ids | Hidden with the model document, as any record and its files |

## Sec rows (decision 12)
| # | Row | What the review must see |
|---|---|---|
| S1 | Fragment resolve, prefill and locations answer hidden like missing | Five-reader walk on each; a twin test compares whole answers for missing against hidden; no count, rank or id gap |
| S2 | Stored model bytes only through signed URLs after the filter | No other route serves a stored model file to the viewer origin; TTL, one file per token, filter again at redemption, no cookie, token never logged. CORS and ranges as decision 4: exact origin with `Vary: Origin`, never credentials, never `*`; the preflight allows only `GET`, `HEAD` and `Range` and answers alike for any token; one range per request (206, else 416); only the three length and range headers exposed; the 404 looks the same with and without a `Range` |
| S3 | CSP, sandbox and bridge | `frame-src` from the one setting, unchanged by any external locator; reference page and conformance test pass, the hostile cases of decision 5 included; an unknown `tl` version is dropped; own origin and same site refused against the vendored public suffix list; origin and source checks; exact target origin; size caps; closed shapes; no tokens; no `allowfullscreen`, `allow=""`; twelve types, each accepted in its one direction only; `need-packet` re-opens only the fragment the page holds |
| S4 | Photo upload | Cookie and CSRF; signature check; size and count caps; body-limit row; snapshot re-encode in the bounded worker; upload id bound to its account |
| S5 | Exports are downloads only | Static HTML exports served by `download_headers` (octet-stream, attachment, sandbox policy); never inline, never framed, no `frame-src 'self'` |
| S6 | Prefill only from readable rows | Prefill reads through the reader's filter; a hidden source gives an empty field and the same page bytes otherwise |
| S7 | `xref` and viewpoint class (added) | Write refused when the model is stricter than the record; snapshot never on the target record; known limit: a model reclassified later leaves ids in `xref` (the locations read hides the hit); a record reclassified later keeps its `xref` to a model that is now stricter than it or external to it, because the guard runs at write only, and a write can race a reclassification of the document (known limit, P2-MOD2 Sec review F3; re-running the guard on a record class change is a DEFERRED row) |
| S8 | Settings and the pane preference (added; amended 2026-12-09) | Only a platform admin sets origin and `allowed` and locks `ui.web.viewer_pane`; an origin change needs a restart; `enabled` without `allowed` refused; a person writes only their own layer of the preference, with CSRF, and an agent never; the off-state tests (a) to (g) of decision 10 pass for personal off and locked off; the stated limit is checked as a limit: `frame-src` is the same for on and off |
| S9 | EXIF (added) | No external path sends an original `photo` file; thumbnails carry no metadata |
| S10 | External models (added) | No separate setting (owner 2026-12-08), so the notice and class rules carry the weight; the server never fetches or proxies a locator; `https` only; class rules refuse restricted and privileged references; the notice shows on every surface; our record still answers hidden like missing (walk and twin tests) |
| S12 | Navigation by model (added 2026-12-09, decisions 5a, 9, 10) | Off by default; off-tests (h) to (l) pass; the page never changes address on a message and a click on the page's own list is the only way out; `navigate` carries a fragment only; the bridge and server limits hold under a flood; the reverse read is in the five-reader walk and the twin test (hidden model like missing; hidden records absent, no total); nothing about the answer reaches the viewer but the fixed text; no text from the viewer in the list |
| S11 | Offline uploads (added, decision 7a) | The 24 hour removal runs and is tested; the held bound per account holds under a flood; the server's own hash decides and files are never shared between accounts, so a hash or id another account uses answers `upload_missing` like an unknown one; a repeat delivery writes once; access is checked at receipt, never as it was at capture; a create past its late window is refused whole as `too_late`, writes nothing and frees its uploads; the photo window setting is refused unless it is below the idempotency retention (default 14 days after W2 changes `idempotency.retention_days` in `schema/settings/platform.yaml`; photo window 168 hours) |
One review covers the range `f083d275..<head>` (main after the P2-VP1 merge; wave 2 is increment P2-VP2 on main);
S3 and S8 are also reviewed when WEB-V1 and A2 merge (see notes). S12 is reviewed in parts: the bridge half with
S3 (WEB-V1), the key with S8 (A2), the reverse read with MOD-2.

## Gates (decision 13)
Each gate has the owner as approver and one APPROVALS line before its merge.
1. Acceptance of this ADR, and of ADR-0023 as amended by decision 9.
2. The CSP, frame and bridge change and the settings of decision 10 (WEB-V1), the personal keys
   `ui.web.viewer_pane` and `ui.web.viewer_navigation` and their page (A2), with `specs/web-client-i1` section 5.
   The two-way bridge table is inside this gate; the owner directed it on 2026-12-09.
3. The Models schema: model, scope (both with `storage` and the external locator), viewpoint, `CreateFromFragment`.
4. The `photo` slot on the four types (PHOTO-1a).
5. The `tl.spatial` package and the `xref` property set (MOD-2).
6. The web upload route and its body-limit row (W2a).
7. The bearer route `/viewer-bytes/` and its signing key (MOD-2).
8. New route and tool allows (locations, the reverse read, viewer open, the create pair, the MCP tools) and the `tl_core.locators`
   contract freeze with its entry-point group (MOD-2, MOD-3); the fragment grammar freezes earlier, with FRAG-0.

## Consequences
- Contracts changed: new `tl_core/locators/` (contract, fragment parser, registry, fake, `xref` locator) and the
  entry-point group `throughline.locators`; `ClientInterface.locations` and `.referrers`; module `models` (lite) with `models.Model`,
  `models.Scope`, `models.Viewpoint`, the command `CreateFromFragment` and two MCP tools; package `tl.spatial@1.0.0`;
  the slot `photo` on four types; the settings of decisions 7a and 10, the personal keys `ui.web.viewer_pane` and
  `ui.web.viewer_navigation` included; `CREATE_UI` and three `FormField` kinds; in `tl-web` the pane slot, the bridge script, the "My
  preferences" page, a vendored public suffix list (data), the routes of decision 11 and a CSP that is no longer a constant; one body-limit row and one
  public-path entry in `tl_api.auth`; subject rows in `tl_core/confidentiality.py` by the wave's one owner (MOD-1).
- Existing events unchanged: no event, ledger column, hash or archive format changes; `xref` and files use the
  existing events. No data migration: no existing table or row changes; promoted columns use the existing mechanism.
- ADR-0023 is accepted as amended; `module-designs/models.md` keeps its converter for Phase 3. Not built here: BCF import and export, a converter, an element index, drawing-region CREATE, mechanical automation.

## Alternatives considered
| Option | Why not |
|---|---|
| Bundle the viewer in `tl-web` (no frame) | xeokit is AGPL (ADR-0006); its script would also run in our origin with the session |
| A viewer origin per model or project | `frame-src` would depend on data; one bad row would widen the policy (plan check F3) |
| `xref` as a key on commands, like `intent` | A ledger column, a hash change and an archive verifier change; not current state; cannot be edited (F12) |
| The viewer's storage as the only place for model files | No enforced mode at all (F1); kept as the labelled `external` mode, never for restricted work |
| Forms-engine create sources | Decision 8: frozen record-keyed contract, duplicate field rules, no pickers or lines, no photo projection |
| Cookie-authenticated byte route with credentialed CORS | Sends our session to requests made by untrusted script; a token names one file for minutes |
| A sandbox without `allow-same-origin` | Opaque origin: no origin check, target origin `*`, and the viewer's own workers and storage break |
| Snapshot attached to the target record | A picture of a restricted model readable by anyone who reads the record |
| Show HTML exports in a frame on our origin | Needs `frame-src 'self'` on `/web`; exports carry script (F13) |

## Effort (plan sizes, weekly points)
Re-cut 2026-12-09 on acceptance. The sizes are the plan's (`build-spec/tranche-2026-12-08.md`, section 5); the plan governs.
| Wave | Stream | Item | Size | What this ADR fixes for it |
|---|---|---|---|---|
| 1 (done) | | ADR-0033 | 1 | This file; gate 1 |
| 1 (done) | | W1 (P2-VP1) | 3 | Decision 8: `CREATE_UI`, the route pair, three requisition forms, requisition and work order pages |
| 1 (done) | | FIX-1 | 0.25 | None |
| 2 | A | FRAG-0 | 1.25 | Decision 1: the fragment parser and its vectors (moved out of MOD-2); the owner's contract kit (`build-spec/viewer-contract-kit.md`), now with twelve message types and "What a packet is" (+0.25) |
| 2 | A | WEB-V1 | 2.25 | Decisions 2, 5, 5a, 10: pane slot, `/pane`, CSP, frame, bridge, settings, public suffix list, the fake viewer, conformance test. `viewer/open` moved to MOD-2. +0.5: `hello`, `need-packet`, `close`, the navigation types behind the switch, their limits and hostile cases, `viewer.navigation.enabled`, off-test (i) |
| 2 | A | A2 | 0.75 | Decision 10: `ui.web.viewer_pane`, "My preferences", "Turn off for me", the off-state tests (a) to (g). +0.25: `ui.web.viewer_navigation`, its switch, off-tests (k) and (l) |
| 2 | B | MOD-1 | 3 | Model, scope, viewpoint (decision 3 fields), commands, CLI, subject rows, the web Models list page. MCP read tools and the workflow moved to MOD-2 |
| 2 | C | PHOTO-1a | 0.5 | Decision 7: slot definition; first in its stream |
| 2 | C | W2a | 1.75 | Decisions 7, 7a: upload route, body-limit row, repeat upload by hash, held bound, the late window, key and `captured_at` on the create route, the `idempotency.retention_days` default 7 to 14 |
| 2 | C | W2b | 1.5 | Decision 8: punch and RFI forms with a photo field on `CREATE_UI`; the inspection form is the tail, dropped first on a slip |
| 3 | | MOD-2 | 3.75 | Decisions 1, 2, 4, 6, 9: resolver, `viewer/open`, byte route, `xref`, locator, locations route, the Models MCP read tools and workflow. +0.5: the reverse read and its two routes, the packet's capability list and `ttl_seconds`, off-tests (h) and (j) |
| 3 | | PANEL | 1.75 | Decision 2: locations in the pane, TUI list and link. +0.25: follow on a click (`show`), the "Records at this place" list |
| 4 | | MOD-3 | 3.75 | Decisions 3, 7a: `CreateFromFragment`, prefill, agent proposal, `upload_missing`, the capture rule |
| 4 | | Close | 2 | Sec rows, review, demos |
| | | Total | 26.5 | Wave 2 (P2-VP2): A 4.25, B 3, C 3.75, in all 11. Reserve about 0.5 inside the 27 planned; SF-CREATE (about 2, Phase 3) is outside |

Against the plan before the re-cut (about 23.5): plus 0.5 for the preference (A2), 0.5 for the contract kit (FRAG-0) and
0.25 for the Models list page. The other moves cancel: the parser (0.5) leaves MOD-2 for FRAG-0, `viewer/open` (0.25)
leaves WEB-V1 for MOD-2, the MCP read tools and workflow (0.5) leave MOD-1 for MOD-2. W2 stays 3.25, cut as W2a and W2b.
Navigation and `need-packet` (owner 2026-12-09) add 1.75: FRAG-0 0.25, WEB-V1 0.5, A2 0.25, MOD-2 0.5, PANEL 0.25. The
reserve falls from about 2.25 to about 0.5; the plan (`tranche-2026-12-08.md`) is the orchestrator's to update.
Order: stream C lands its rows in `schema/settings/platform.yaml` first; WEB-V1 and A2 add theirs on top (both streams
edit that file). In stream A, FRAG-0 goes first so the owner has the kit while WEB-V1 is built.

## Design lead notes
Not part of the decision.
1. **The byte route is in the wrong item.** WEB-V1 (wave 2) cannot build the signed-URL route: it needs the resolver
   and Models records. I moved it to MOD-2, and on 2026-12-09 `viewer/open` with it, for the same reason: WEB-V1
   proves the pane against the fake viewer with a canned packet and mints nothing.
2. **W1 and the ADR.** Settled: the owner accepted decision 8 on 2026-12-08, so W1's form piece may start.
3. **Sizes.** W1 at 2 covers two logs, two record pages, the create table and three forms (the plan check asked for
   2 pieces and 8 tickets; the plan gives 1 and 4): I expect 3. MOD-3 carries a composite command across four modules,
   one unit of work and the agent path: I expect 3.5. Plan for 27 in all, and build MOD-3 as requisitions, punch,
   RFI, inspection so a slip drops the tail. `PlanInspection` is planning, not a field raise: the weakest fit.
4. **Model bytes, two modes.** With "either", loading files into our store is off the critical path: a model can
   start `external` and move to `stored`. Every model that restricted work points at still needs the (unsized) load.
5. **The viewer side of the bridge** is the owner's work, in parallel, against the contract kit of FRAG-0. The
   release proof is the fake viewer; a run against the real viewer is the owner's separate sign-off. The close demo
   of P2-VP2 proves the server half of offline with a scripted late delivery, and the release note says plainly that
   the phone outbox is Phase 3.
6. **The sandbox trade.** Exact origin checks need `allow-same-origin`, safe only when the viewer is on another
   site. The owner is agnostic on hosting, so this costs nothing: static files on a separate domain, named once.
7. **Missed: the 64 KiB `/web/` body cap** lives in `tl_api/auth.py`, which no stream owns in the plan. W2a owns
   that row, and the public-path entry for `/viewer-bytes/` belongs to MOD-2. The same care for the settings file:
   WEB-V1, A2 and W2a all add rows to `schema/settings/platform.yaml`, so stream C lands first.
8. **Missed: class mismatch.** An internal punch item pointing at a restricted model leaks through raw property values
   and a snapshot on the record. Decisions 3 and 6 close the write side; a later reclassify is a known limit (S7).
9. **Missed: the CSP is asserted as a constant** in the web spec and its tests. The gate must cover the spec edit,
   and the setting must be restart-only or the header becomes a database read on every answer.
10. **Missed: two issue lists** (the viewer's BCF issues, our punch items). Relabel the viewer's button when embedded.
11. **Review timing.** The close is late for the CSP and bridge: review S3 when WEB-V1 merges and S8 when A2
    merges, the rest at the close, over `f083d275..<head>`.
12. **Cut or defer.** Drawing-region CREATE; `selection-changed` (the page needs nothing until a hand-over); agent
    photos; HEIC (refused in v1, taken as the default). The TUI link opens the sign-in page first; say so. Cut on
    2026-12-09 and listed in `DEFERRED.md`: fullscreen, multi-threaded web-ifc, interactive sign-in for external
    files, one frame kept across pages, turning the pane back on from the rail.
13. **Check before MOD-2 is cut:** a platform package binding `xref` to all four types without X5a (seen for one).
14. **Navigation (2026-12-09).** Three things I held back, each in `DEFERRED.md`: going straight to a single
    matching record (a frame must not move the page); loading the viewer by itself on the next page (it reverses
    "on demand only", decided the same day; the owner's call); an element index (the scan over promoted columns is
    enough until one model carries thousands of readable records). The reverse read is empty until MOD-3 writes
    `xref` from the web, so its demo belongs to the close. Check when MOD-2 is cut: that promoted `document_id`
    columns are indexed, or the 2 000 cap is the only bound.
