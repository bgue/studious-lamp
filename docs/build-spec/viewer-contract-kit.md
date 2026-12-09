# Viewer contract kit (plan stub)

Status: plan, 2026-12-09. This page lists what FRAG-0 (increment P2-VP2, stream A) publishes; it is not the kit.
Source of every rule: `docs/adr/0033-viewer-host-and-fragment-contract.md` (accepted 2026-12-09). If the kit and the
ADR differ, the ADR is right and the kit is fixed.
Amended 2026-12-09 (owner-directed): the bridge is two-way, with navigation by model that is optional and off by
default; the viewer may ask for a fresh packet; the six drafted shapes are approved; the messaging page explains
packets in plain words (section "What a packet is" below).

## Why
The owner builds the viewer side of the bridge in parallel with wave 2. The kit is everything that build needs from
us, published first in the stream, so neither side waits for the other. The release proof stays our fake viewer
(WEB-V1); a run against the real viewer is the owner's own sign-off.

## What FRAG-0 publishes
| # | Artefact | What it holds | Where it will live |
|---|---|---|---|
| 1 | Grammar page | The `tlf:1` grammar, the parsing and refusal rules, the canonical form, the eight worked examples (decision 1) | `docs/reference/viewer-contract/fragment.md` |
| 2 | Vector file | Accepted fragments with their canonical print, and refused ones with the reason class; the parser's own tests read this same file | `docs/reference/viewer-contract/fragment-vectors.json` |
| 3 | Bridge message schema | One closed JSON Schema per message type, twelve in version 1. Page to viewer: `hello`, `open`, `show`, `clear`, `close`, `result`. Viewer to page: `ready`, `selection-changed`, `create-from-selection`, `attach-view`, `navigate`, `need-packet`. Also the envelope `{tl: 1, type, id, json, blob?}`, the direction of each type, the size caps and rates, the version rule and the hostile cases (decision 5, the navigation and `need-packet` cases included). `bridge.md` is the messaging page: it opens with "What a packet is", then the table (type, direction, body, effect), the two sequences of decision 5a, and which three types exist only while navigation is on | `docs/reference/viewer-contract/bridge-messages.schema.json`, with `bridge.md` beside it |
| 4 | Sample packets | Open packets: one with `signed` sources, one with `external` sources, one mixed, one drawing (decisions 2 and 4), each with `capabilities` and, when a source is signed, `ttl_seconds`; one of them with `navigate` listed. One sample body for each of the other eleven types | `docs/reference/viewer-contract/samples/` (open packets) and `samples/bodies/` (the other eleven; the bodies sit in their own folder so the four open samples stay the only files of `samples/`) |
| 5 | Fake host page | One static file that stands in for OUR page: it frames a viewer address typed in by hand, answers `ready` with `hello`, posts the sample packets, answers `need-packet` with a sample `open` carrying the same `id`, has a "Navigation on" tick box (off by default) that decides the `hello` capability list, whether `show` and `clear` can be sent and whether a `navigate` is accepted (it then prints "would ask the server" and answers `result`), and prints every message it gets with the verdict (accepted, or dropped and why) | `dev/viewer-kit/fake-host.html` |
| 6 | Embedding constraints sheet | The frame attributes, what the sandbox refuses, and the v1 limits the owner accepted: single-threaded web-ifc (no `SharedArrayBuffer`), no popups, no interactive sign-in for external files, no fullscreen; the byte route's CORS and range behaviour | `docs/reference/viewer-contract/embedding-constraints.md` |

The fake host page (5) is the mirror of the fake viewer that WEB-V1 delivers (`tl-web`, test only): the fake viewer
stands in for the owner's viewer, the fake host stands in for us.

## Rules for the kit
- No xeokit code and no web-ifc code, in any artefact, in any form: no copied source, no bundle, no script tag or
  import that names them, no sample model converted with them (ADR-0006). The kit is text, JSON and one plain
  HTML file with its own small script and no dependency.
- Sample signed URLs are made with a throwaway key, are already expired, and name the host `viewer-bytes.example`;
  the secret scan must pass on them. No real record id, project, person or locator appears.
- The vector file is the one source: the kit and `tl_core/locators/fragment.py` tests cannot drift apart.
- The grammar is frozen now (its parser is merged). The version 1 message shapes may still grow, by whole types
  and optional fields only, until WEB-V1 merges; the kit's first page says so and each kit release before then lists
  what was added. From the WEB-V1 merge they are frozen. A change after a freeze is a new version (`tlf:2`,
  `tl: 2`) and an owner decision.
- The schema's `x-directions` map names all twelve types, `ready.verbs` allows the seven words of the ADR table,
  the open packet takes `capabilities` (closed list: `navigate`) and `ttl_seconds` (60 to 900), `result.text` has
  five fixed texts, `navigate` holds a fragment only and `clear`, `close` and `need-packet` are empty objects.
- Nothing in the kit needs a running server. The fake host page opens from a file or any static host.

## What a packet is (the text `bridge.md` must carry, as written)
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

## Navigation in the kit
Navigation is off unless the page says otherwise, so a viewer built against the kit must work with an empty
capability list: no "records here" control, no `navigate` sent, `show` and `clear` never arrive. A viewer that does
not list `show` in `ready.verbs` is never sent one. With `navigate` listed, the viewer may send `navigate` on the
person's press only (at most 1 a second) and gets back `result` with the one text "Shown on the page."; it learns
nothing about which records matched. The switch, its keys and what off guarantees are ADR-0033 decision 10.

## Not in the kit
The viewer itself, model files, the conformance test runner (WEB-V1), `viewer/open`, the reverse read and the byte
route (MOD-2).

## Done when
The six artefacts are on main, the parser tests read the vector file, `just check` and the secret scan pass, and
the owner has opened the fake host page against a blank viewer page and seen `ready` accepted.
