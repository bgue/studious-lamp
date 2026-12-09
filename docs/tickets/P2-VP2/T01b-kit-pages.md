# P2-VP2-T01b — contract kit, part 2: the grammar page, the bridge page and the constraints sheet

Status: ready (r4; rewritten for the twelve-type table; the fake host page moved to T01d). Dispatch only after T01c is merged: the pages name its files.
Tier: haiku
review: full
Labels: docs, tests
Depends on: S1 merged (done); T01c merged (schema, `samples/`, `samples/bodies/`)
Branch: `p2/vp2-t01b-kit-pages`
Approver: none

## Goal
Three pages the owner builds the viewer from. Text only: no code, no `.js` file, no dependency. Exact and frozen at v1 where a rule is quoted: copy it from its source; if two sources differ, the ADR wins and the difference goes under *Blocked*. No xeokit or web-ifc code, import or script tag (ADR-0006; naming web-ifc as a constraint in prose is fine). The provided test pins what it can; the reviewer reads the rest against the ADR.

## Sources (read these; they are the content)
- `docs/adr/0033-viewer-host-and-fragment-contract.md`: decision 1 (grammar, lines 31 to 66), decision 4 (byte route CORS and range rules, "Model bytes"), decision 5 (lines 146 to 258: origin, frame, **What a packet is**, the bridge table, version rule, hostile cases) and decision 5a (the two sequences).
- `docs/build-spec/viewer-contract-kit.md`: the rules for the kit and the text "What a packet is", which `bridge.md` must carry as written.
- `docs/reference/viewer-contract/` (T01c's schema, `samples/`, `samples/bodies/`; `fragment-vectors.json`); `packages/tl-core/src/tl_core/locators/fragment.py` (`REASONS` only).

## Files to create
1. **`fragment.md`**: the grammar, the parsing and refusal rules, the canonical form (strict numbers, one spelling), the eight worked examples (the `input` of vectors `ex1` to `ex8` from `fragment-vectors.json`, each with its `note`), a table of every reason class (each word of `REASONS`, with the `note` of its first refused vector), the one refusal text "That location is not available.", and a line that the vector file is the source of truth and the parser tests read it.
2. **`bridge.md`**, in this order:
   a. First page: version 1 shapes may still GROW (whole types, optional fields) until WEB-V1 merges and are then frozen; a change after that is `tl: 2` and an owner decision; this release adds (list) `hello`, `show`, `clear`, `close`, `navigate`, `need-packet`, `capabilities` and `ttl_seconds` on the packet, three more `verbs`, the fifth `result` text. Navigation is off unless the page says otherwise (one paragraph from the kit page, "Navigation in the kit").
   b. `## What a packet is`: the text and the two-example block of the kit page, **verbatim** (the test compares them after collapsing white space).
   c. The envelope `{tl: 1, type, id, json, blob?}`, the caps (`json` 64 KiB; `blob` PNG or JPEG by signature, 2 MiB, only on the two hand-over types; viewpoint 16 KiB), the Version rule, the origin rules (`event.origin` exactly, `event.source` the frame's window, `targetOrigin` exactly the viewer origin, never `*`).
   d. The table: ONE row for each of the twelve types, columns Type, Direction, Body, Effect, copied from the ADR table. Write the type as `` `ready` `` at the start of the row; add `(Nav)` after the type name on exactly `show`, `clear`, `navigate` (they exist only while navigation is on).
   e. `## Sequences`: the two sequences of decision 5a, with their quoted titles ("person opens a record, the pane follows"; "person clicks an element, goes to a record") and the sentence that with navigation off steps 1 to 4 and 6 are the same and step 5 is "View in model".
   f. `## Hostile cases`, numbered 1 to 24, each "dropped, no server call, no answer, no change on the page": 1 another origin; 2 the right origin from a window that is not the frame; 3 origin `null`; 4 any message before `ready`; 5 unknown `type`; 6 unknown `tl`; 7 a type in the wrong direction (`result` or `open` from the viewer); 8 `json` missing, not a string, over 64 KiB or not JSON; 9 a key outside the closed shape (`__proto__`, `constructor`); 10 a fragment the parser refuses; 11 a `blob` on a type that takes none; 12 a `blob` over 2 MiB, not a `Blob`, or not PNG or JPEG by signature (SVG and HTML named as an image); 13 a transferred port or other transferable (ignored); 14 a repeated hand-over `id` (the first counts); 15 a flood (`selection-changed` over 4 a second, hand-overs over 6 a minute); 16 viewer text that carries markup (shown as text); 17 a message after the pane closed or the frame navigated elsewhere; 18 a `navigate` while navigation is off; 19 `hello`, `show`, `clear` or `close` sent by the viewer; 20 a `navigate` whose fragment is a drawing, has neither `s` nor `e`, or has more than 20 ids; 21 a `navigate` or `need-packet` with any other key; 22 a `navigate` flood (over 1 a second or 30 in 10 minutes; one in flight, later ones dropped); 23 a `need-packet` before the page has sent any `open`; 24 a `need-packet` over 1 in 10 seconds or 12 in 10 minutes.
   g. `## Asserted, not dropped` (three bullets, ADR "three that are asserted"): an accepted `navigate` leaves the page address unchanged and follows no link; it leaves a form the person is filling untouched; no text from the viewer appears in the list.
   h. The samples: what each of the four open packets shows, where the other eleven bodies are (`samples/bodies/`), and the sentence that `bridge-messages.schema.json` is the machine-readable form.
3. **`embedding-constraints.md`**: the frame attributes in a code block (`sandbox="allow-scripts allow-same-origin allow-downloads"`, `allow=""`, `referrerpolicy="no-referrer"`), what the sandbox refuses, the accepted v1 limits (single-threaded web-ifc, no `SharedArrayBuffer`, no popups so no interactive sign-in for external files, no fullscreen), a fragment never in the viewer host's URL, and the byte route (MOD-2, not yet built): CORS exactly the viewer origin, no credentials, `Range` preflight, `Accept-Ranges`, one range per request (206; several or unsatisfiable 416), a source URL lives 300 s by default (60 to 900), any failure is one 404 with the same CORS headers. Say plainly that the viewer asks for a fresh packet with `need-packet` when a source answers 404 or `ttl_seconds` has passed.

## Tests (provided, byte-identical)
`docs/tickets/P2-VP2/provided/test_viewer_kit_docs.py` to `packages/tl-core/tests/locators/test_viewer_kit_docs.py` (it is already formatted). It reads the three pages, the vector file, the kit plan page and checks that no `.js`/`.wasm` file or viewer-library import sits in the kit folders.

## Allowed paths
- `docs/reference/viewer-contract/{fragment.md,bridge.md,embedding-constraints.md}` (create)
- `packages/tl-core/tests/locators/test_viewer_kit_docs.py`, `docs/reports/P2-VP2/T01b.md` (create)
Not allowed: the schema, samples, vector file, `dev/viewer-kit/` (T01d), any code package.

## Acceptance
```
just check
just gate packages/tl-core/tests/locators/test_viewer_kit_docs.py
just scan-secrets
```
Expected: clean; 7 passed; `gate: PASS`. Run each once; paste the last lines in the report.

## Report requirements
Standard report, at most 60 lines; first line deviations or none; the line count of each page; that the "What a packet is" block is verbatim (the test says so).

## Escalation triggers
Stop and report *Blocked* if: a quoted rule and the parser, the schema or the ADR disagree; a page needs more than ~260 lines; any path outside Allowed paths would change.

## Blocked
(implementer writes here)

## Decision
r4 supervisor: split from the old T01b by the section 6 check (the old ticket plus the new text passed 400 lines): the fake host page is T01d. The Q10 line of r3 ("no refresh message") is withdrawn: the owner added `need-packet` (2026-12-09).
