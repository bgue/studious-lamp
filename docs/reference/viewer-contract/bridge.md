# Viewer bridge: the messages, `tl: 1`

This page is the messaging page of the viewer contract kit. ADR-0033 decision 5 and decision 5a are the source of
every rule here. The machine-readable form is `bridge-messages.schema.json` beside this page, and where the two
differ the ADR wins.

## Status and what may still change

Version 1 shapes may still GROW until WEB-V1 merges: whole types and optional fields only. Once WEB-V1 merges the
shapes are frozen. A change after that merge is `tl: 2` and an owner decision. Each kit release before the freeze
lists what it added.

This release adds, to the first design: the types `hello`, `show`, `clear`, `close`, `navigate` and `need-packet`;
the capabilities `capabilities` and `ttl_seconds` on the open packet; three more `verbs` on `ready`; and the fifth
`result` text, "Shown on the page.".

## Navigation in the kit

Navigation is off unless the page says otherwise, so a viewer built against the kit must work with an empty
capability list: no "records here" control, no `navigate` sent, `show` and `clear` never arrive. A viewer that does
not list `show` in `ready.verbs` is never sent one. With `navigate` listed, the viewer may send `navigate` on the
person's press only (at most 1 a second) and gets back `result` with the one text "Shown on the page."; it learns
nothing about which records matched. The switch, its keys and what off guarantees are ADR-0033 decision 10.

## What a packet is

A packet is one small bundle of plain data that one side hands the other over the bridge. Nothing else crosses.
- **The open packet** is how our page tells the viewer what to show. It holds: the canonical fragment (the place);
  a plain label of at most 120 characters; 1 to 20 sources, each a URL marked `signed` (our stored file; the URL
  carries a token that works for a few minutes, for that one file) or `external` (the owner's own link, which we
  never check); the capability list (what the page accepts beyond the basics; in version 1 the one word `navigate`,
  or empty); and `ttl_seconds`, how long the signed URLs last, counted from receipt.
- **Who makes it.** Only the server, in `viewer/open`, after it has checked as the signed-in reader that they may
  see the model. The page script passes it on unchanged. The viewer never builds one; the page never edits one.
- **Why it is separate from the frame address.** The frame always loads the same fixed viewer address. A place or
  a token put in that address would reach the viewer host's logs, the browser history and referrers. The packet
  travels by message, inside the browser, to the one origin named in the setting.
- **A fresh packet.** Signed URLs run out (default 300 seconds). When a source answers 404 or `ttl_seconds` has
  passed, the viewer sends `need-packet`. The page asks the server again for the place the PAGE last opened (the
  viewer names nothing), the server runs the same checks again, and the page sends `open` with the same `id`. The
  viewer keeps its camera and loads what it still needs. If the reader lost access meanwhile there is no packet:
  the page sends `close`.
- **The hand-over packets** go the other way, when the person presses Create or Attach in the viewer: the fragment
  (what is selected), the viewpoint (camera, clipping planes, selected ids; at most 16 KiB) and one snapshot
  picture (PNG or JPEG, at most 2 MiB). The page treats all three as untrusted; the server checks again.
- **The small ones.** `show` (page to viewer) and `navigate` (viewer to page) carry one fragment; `clear`, `close`
  and `need-packet` carry nothing. `show`, `clear` and `navigate` exist only while navigation is on.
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

## The envelope, the caps and the version rule

Every message is `{tl: 1, type, id, json, blob?}`.

- `json` is a string of at most 64 KiB, parsed against the closed shape of its type. A key outside that shape drops
  the message.
- `blob` is allowed only on the two hand-over types, `create-from-selection` and `attach-view`. It is a PNG or JPEG,
  checked by its signature, of at most 2 MiB. The viewpoint inside `json` is at most 16 KiB.
- The page accepts a message only when `event.origin` equals `viewer.origin` exactly **and** `event.source` is the
  frame's own window. It drops anything else silently.
- The page posts with `targetOrigin` set to exactly `viewer.origin`, never `*`.
- No session token, CSRF token, cookie value or account name ever crosses the bridge. What crosses is the fragment,
  the label and the source URLs of decision 4, signed or external.

**Version rule.** `tl` is the bridge version and only 1 exists. Either side drops, silently, a message whose `tl` it
does not know. `ready` lists the versions the viewer speaks, and the page answers in the highest both know. A later
`tl: 2` may add types or fields. The shapes of version 1 never change, and a page that knows only 1 drops every
`tl: 2` message.

## The twelve types

Version 1 has twelve types, six each way. `(Nav)` marks the three that exist only while navigation is on for the
person. Each row is copied from the ADR table.

| Type | Direction | Body | Effect |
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

## Sequences

Navigation is off by default, and that is the state WEB-V1 ships first. One switch per person turns both directions on.

**Sequence "person opens a record, the pane follows"** (the page drives the viewer):

1. The record page renders, with no frame. The viewer loads on demand only.
2. The person presses "Show the model". `/pane` answers the frame and says whether navigation is on.
3. Viewer `ready`, page `hello`.
4. The page posts the record's first location to `viewer/open` and sends `open`.
5. The person clicks another location or row: `show`, or `open` for another model.
6. The pane collapses: `close`.

With navigation off, steps 1 to 4 and 6 are the same and step 5 is "View in model", which sends `open`.

**Sequence "person clicks an element, goes to a record"** (the viewer drives the page):

1. The person selects an element and presses the viewer's "records here" control, which the viewer shows only when
   `navigate` is listed.
2. The viewer sends `navigate` with the fragment.
3. The bridge checks origin, source, shape, the parser, the switch and the rate, else drops.
4. The page posts the fragment to `POST /web/p/{project}/viewer/records` with the cookie and CSRF token.
5. The server resolves and reads as the reader, and answers a rendered list.
6. The page puts it in the pane header under "Records at this place" and sends `result` "Shown on the page.", the
   same text for no rows and for many.
7. The person clicks a row: an ordinary link the server built, a full page load.
8. On the new page the pane follows as above, once the person shows the model.

## Hostile cases

Each case below is dropped: no server call, no answer, no change on the page. The one exception is case 16, where
the text is shown as text and never as markup.

1. A message from another origin (`event.origin` is not `viewer.origin` exactly).
2. The right origin from a window that is not the frame (a second tab, a nested frame).
3. Origin `null`.
4. Any message before `ready`.
5. An unknown `type`.
6. An unknown `tl`.
7. A type sent in the wrong direction (`result` or `open` from the viewer).
8. `json` missing, not a string, over 64 KiB, or not JSON.
9. A key outside the closed shape (`__proto__` and `constructor` included).
10. A fragment the parser refuses.
11. A `blob` on a type that takes none.
12. A `blob` over 2 MiB, not a `Blob`, or not PNG or JPEG by signature (SVG and HTML are named as images and refused).
13. A transferred port or other transferable (ignored).
14. A repeated hand-over `id` (the first counts).
15. A flood: `selection-changed` over 4 a second, or hand-overs over 6 a minute.
16. Viewer text that carries markup (shown as text, never as markup).
17. A message after the pane closed, or after the frame navigated elsewhere.
18. A `navigate` while navigation is off for the person.
19. `hello`, `show`, `clear` or `close` sent by the viewer (wrong direction).
20. A `navigate` whose fragment is a drawing, has neither `s` nor `e`, or has more than 20 ids.
21. A `navigate` or `need-packet` with any other key (an address, a record id, a label, or a fragment on `need-packet`).
22. A `navigate` flood: over 1 a second or 30 in 10 minutes. One is in flight, and later ones are dropped.
23. A `need-packet` before the page has sent any `open`.
24. A `need-packet` over 1 in 10 seconds or 12 in 10 minutes.

## Asserted, not dropped

These three are asserted by the design and are not dropped messages:

- An accepted `navigate` leaves the page address unchanged and follows no link. Only a click on the page's own list does.
- An accepted `navigate` leaves a form the person is filling untouched.
- No text from the viewer appears in the list.

## Samples

The kit has four open packets, in `samples/`. Each is one open packet with its signed or external sources:

- `signed.json`: the whole model at a pinned revision, with two signed sources, `capabilities` empty and
  `ttl_seconds` 300.
- `external.json`: the whole model at the current revision, with one external locator and no `ttl_seconds`, since no
  source is signed.
- `mixed.json`: one element of the model, with one signed and one external source, `capabilities` listing `navigate`,
  and `ttl_seconds` 300.
- `drawing.json`: a region of page 2 of a drawing, with one external source and empty `capabilities`.

The signed URLs in the samples are expired, use the host `viewer-bytes.example`, and carry placeholder tokens.

The other eleven bodies, one for each remaining type, are in `samples/bodies/`: `hello.json`, `show.json`,
`clear.json`, `close.json`, `result.json`, `ready.json`, `selection-changed.json`, `create-from-selection.json`,
`attach-view.json`, `navigate.json` and `need-packet.json`. The machine-readable form of every type is
`bridge-messages.schema.json`.
