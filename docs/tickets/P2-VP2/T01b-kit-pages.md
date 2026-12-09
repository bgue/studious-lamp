# P2-VP2-T01b — contract kit, part 2: grammar page, bridge page, constraints sheet, fake host page

Status: ready (r3; can run beside T01a, the test reads T01a's samples, so merge T01a first or put both in one workflow)
Tier: haiku
review: full
Labels: docs, tests
Depends on: S1 merged (done); T01a (samples and schema; same workflow)
Branch: `p2/vp2-t01b-kit-pages`
Approver: none

## Goal
Four files the owner builds the viewer from: the grammar page, the bridge page, the embedding constraints sheet, and one static fake host page (`dev/viewer-kit/fake-host.html`) that stands in for OUR page: it frames a viewer address typed by hand, posts the four sample packets and prints every message it gets with a verdict. Text and one plain HTML file with one inline script, no dependency, no server. Exact and frozen at v1: where this ticket quotes a rule, copy it; if two sources differ, the ADR wins and the difference goes under *Blocked*. No xeokit or web-ifc code, import or script tag (ADR-0006; naming web-ifc as a constraint in prose is fine).

## Brief references (pasted, ADR-0033; abridged)
**Grammar (decision 1).** `fragment = "tlf:1/" kind "/" doc "@" rev [ "?" param *( "&" param ) ]`; kind `m` (model) or `d` (drawing); doc a 26-character record id; rev a revision id or `~` (floats to the current revision the reader may see). Model params in this order, each at most once: `s=<scope id>`, `e=<gid>*("."<gid>)` (1 to 200 ids, `[0-3][0-9A-Za-z_$]{21}`, no repeats), `b=minx,miny,minz,maxx,maxy,maxz` (min < max on each axis), `c=p,<pos x,y,z>,<target x,y,z>,<up x,y,z>,<fov 1..179>` or `c=o,<pos>,<target>,<up>,<scale > 0>`. Drawing params: `p=<page 1..9999>` then `r=x0,y0,x1,y1` (fractions 0..1, origin top left, x0<x1, y0<y1). Numbers are STRICT (decision D4): `["-"] 1*7DIGIT ["." 0..3DIGIT 1..9]`, one spelling only: no exponent, no `+`, no leading zeros, no `-0`, no trailing zero in the fraction. Refused: over 6 000 characters, any byte outside printable ASCII, any `%`, an unknown key, a repeated key, keys out of order, a model key on a drawing or the reverse, `r` without `p`, over 200 ids, a bad id shape. One printed canonical form is the only form stored or compared. The person sees one text for every refusal: **"That location is not available."** (API: 422 `fragment_malformed` for syntax, 404 `fragment_not_available` for the rest.) Element ids are opaque.
**Bridge (decision 5).** Table of the six types (`ready` viewer to page; `open` page to viewer; `selection-changed` viewer to page, at most 4 a second, no server call; `create-from-selection` and `attach-view` viewer to page, with a snapshot `blob`; `result` page to viewer, `id`, `ok`, one fixed text). The page accepts a message only when `event.origin` equals the viewer origin exactly and `event.source` is the frame's own window; it posts with `targetOrigin` set to exactly the viewer origin, never `*`. No session token, CSRF token, cookie or account name ever crosses; viewer text is shown as text only. **Version rule:** `tl` is the bridge version, only 1 exists; either side drops silently a message whose `tl` it does not know; `ready` lists the versions the viewer speaks and the page answers in the highest both know. The shapes of version 1 never change. Caps: `json` at most 64 KiB; `blob` PNG or JPEG by signature, at most 2 MiB, only on the two hand-over types; viewpoint JSON at most 16 KiB.
**Hostile cases, each dropped with no server call, no answer, no change on the page** (number them 1 to 17 on the page): 1 a message from another origin; 2 the right origin from a window that is not the frame; 3 origin `null`; 4 any message before `ready`; 5 an unknown `type`; 6 an unknown `tl`; 7 a type sent in the wrong direction (`result` or `open` from the viewer); 8 `json` missing, not a string, over 64 KiB, or not JSON; 9 a key outside the closed shape (`__proto__` and `constructor` included); 10 a fragment the parser refuses; 11 a `blob` on a type that takes none; 12 a `blob` over 2 MiB, not a `Blob`, or not PNG or JPEG by signature (SVG and HTML named as an image); 13 a transferred port or other transferable (ignored); 14 a repeated hand-over `id` (the first counts); 15 a flood (`selection-changed` over 4 a second, hand-overs over 6 a minute); 16 viewer text that carries markup (shown as text); 17 a message after the pane closed or the frame navigated elsewhere.
**Embedding constraints (accepted by the owner for v1).** Frame: `sandbox="allow-scripts allow-same-origin allow-downloads"`, `allow=""`, `referrerpolicy="no-referrer"`; no top navigation, popups, forms, modals or pointer lock. `allow-same-origin` keeps the frame's real origin, safe only because the viewer origin is never ours. No cross-origin isolation headers on `/web`, so no `SharedArrayBuffer` and web-ifc runs single-threaded. No popups, so no interactive sign-in for external files (an external address is in practice public or pre-signed; no credential passes through us or the bridge). No fullscreen (`allow=""`, no `allowfullscreen`): the pane at its widest is the largest view. A fragment never appears in the URL of the viewer's host; the frame `src` is the fixed entry address. Byte route (MOD-2, not yet built): `Access-Control-Allow-Origin` exactly the viewer origin, no credentials; a `Range` request header needs a preflight, `OPTIONS` answers `GET, HEAD` and the header `Range` (max age 600 s); `Accept-Ranges: bytes`; one range per request (206), several or unsatisfiable answer 416; a stored source URL lives 300 s by default (60 to 900) and any failure is one 404 with the same CORS headers; sources per packet at most 20.

## Files to create
1. `docs/reference/viewer-contract/fragment.md`: the grammar, parsing and refusal rules above, the canonical form, the eight worked examples copied from `fragment-vectors.json` (the `input` of vectors `ex1` to `ex8`, each with its `note`), a table of every reason class (the words of `REASONS` in `tl_core/locators/fragment.py`, each with the `note` of its first refused vector), the one refusal text, and a line that the vector file is the source of truth and the parser tests read it.
2. `docs/reference/viewer-contract/bridge.md`: envelope, the table of six types with direction and body fields (read `bridge-messages.schema.json` and `samples/`; do not change them), the caps, the Version rule, a section `## Hostile cases` with the 17 numbered items above, a section on the sample packets (what each shows), and the sentence that the schema file is the machine-readable form.
3. `docs/reference/viewer-contract/embedding-constraints.md`: the constraints above as a short sheet, the frame attributes in a code block State plainly that version 1 has no message by which the viewer asks for a fresh packet: a source that answers 404 means the person opens the model again from the page (open question Q10, the owner decides; do not invent a message).
4. `dev/viewer-kit/fake-host.html`: `<!doctype html>`, `<meta charset>`, viewport meta, inline `<style>`, an input for the viewer's address (https, or `http://localhost`), a "Load" button, one static `<iframe ... sandbox="allow-scripts allow-same-origin allow-downloads" allow="" referrerpolicy="no-referrer">` whose `src` the script sets from the input, four "Send <sample>" buttons, a log area. One inline `<script>` (no `src`) of at most 150 lines that: holds the four samples between the lines `// SAMPLES-BEGIN` and `// SAMPLES-END` as exactly `const SAMPLES = <json of {signed, external, mixed, drawing}>;` (the test compares them with `samples/*.json`; paste the files' content); on a message applies the verdict rules (drop with the reason: origin differs, source is not the frame window, origin `null`, before `ready`, unknown type or `tl`, wrong direction, `json` not a string or over 65536 characters or not JSON or with a top-level key outside the type's key list, `blob` where none is allowed); a `ready` is accepted and enables the send buttons; sends `{tl: 1, type: "open", id, json: JSON.stringify(sample)}` with `targetOrigin` equal to the origin of the typed address, never `*`; prints each message and its verdict with `textContent`, never `innerHTML`. Use `event.origin` and `event.source` literally.

## Tests (provided, byte-identical)
`docs/tickets/P2-VP2/provided/test_viewer_kit_docs.py` to `packages/tl-core/tests/locators/test_viewer_kit_docs.py`. It reads the four files, `fragment-vectors.json`, `samples/` (T01a) and runs `node --check` on the page's script (node 22 is on PATH).

## Context (read these, nothing else)
- the provided test; `docs/reference/viewer-contract/fragment-vectors.json`; `docs/reference/viewer-contract/bridge-messages.schema.json` and `samples/*.json` (T01a's copies, or their reference copies under `docs/tickets/P2-VP2/provided/`); `docs/build-spec/viewer-contract-kit.md` (rules for the kit)

## Allowed paths
- `docs/reference/viewer-contract/{fragment.md,bridge.md,embedding-constraints.md}` (create), `dev/viewer-kit/fake-host.html` (create)
- `packages/tl-core/tests/locators/test_viewer_kit_docs.py` (create), `docs/reports/P2-VP2/T01b.md` (create)
Not allowed: any `.js`, `.wasm` or `.map` file in these folders, the schema, the samples, the vector file, any code package.

## Acceptance
```
just check
just gate packages/tl-core/tests/locators/test_viewer_kit_docs.py
just scan-secrets
```
Expected: clean; 6 passed; `gate: PASS`. Run each once; paste the last lines in the report. Open the page with `node --check` only (no browser here); say so.

## Report requirements
Standard report, at most 60 lines; first line deviations or none; the line counts of the four files; which of the 17 hostile cases the fake host's script checks itself (the others are the owner's viewer's or WEB-V1's test).

## Escalation triggers
Stop and report *Blocked* if: a quoted rule and the parser or the schema disagree; the page needs a dependency, a second script or a server; the script needs more than 150 lines; any path outside Allowed paths would change.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
