# P2-VP2-T01d — contract kit, part 3: the fake host page

Status: ready (r4). Dispatch after T01c is merged (it reads the samples); it may run in the same workflow as T01b (no shared file).
Tier: haiku
review: full
Labels: docs, tests
Depends on: T01c merged
Branch: `p2/vp2-t01d-fake-host`
Approver: none

## Goal
One static file, `dev/viewer-kit/fake-host.html`, that stands in for OUR page so the owner can try his viewer without our server. It frames a viewer address typed by hand, answers `ready` with `hello`, posts the four sample packets, answers `need-packet` with a fresh `open`, has a "Navigation on" tick box (off by default), and prints every message it gets with its verdict. HTML with inline `<style>` and exactly one inline `<script>` (no `src`, no dependency, no server). No xeokit or web-ifc (ADR-0006).

## Behaviour (ADR-0033 decision 5 and 5a; read the bridge table and the hostile cases there)
- Controls: a text input for the viewer address (https, or `http://localhost`), a "Load" button, the tick box "Navigation on" (id `nav`, no `checked` attribute), one `<iframe sandbox="allow-scripts allow-same-origin allow-downloads" allow="" referrerpolicy="no-referrer">` whose `src` the script sets from the input on Load, four "Send signed/external/mixed/drawing" buttons, "Send show", "Send clear", "Send close", a log area. The send buttons stay disabled until a `ready` is accepted; "Send show" and "Send clear" stay disabled while the tick box is off.
- The samples sit between the lines `// SAMPLES-BEGIN` and `// SAMPLES-END` as exactly `const SAMPLES = <json of {signed, external, mixed, drawing}>;` (paste the four `samples/*.json` files; the test compares). Opens are sent with the sample's own `capabilities` replaced by `["navigate"]` or `[]` according to the tick box (the packet and `hello` must agree).
- On `message` the script uses `event.origin` and `event.source` literally. Verdicts, each printed with its reason and nothing else changed: dropped when the origin differs from the typed address's origin, the source is not the frame's window, the origin is `"null"`, no `ready` yet, the type is unknown or is page-to-viewer (wrong direction: `hello`, `open`, `show`, `clear`, `close`, `result`), `tl` is not 1, `json` is not a string, is over 65536 characters, is not JSON or has a top-level key outside the type's key list (`ready`: viewer_version, versions, verbs; `selection-changed`, `navigate`: fragment; `create-from-selection`, `attach-view`: fragment, viewpoint; `need-packet`: none), a `blob` on a type that takes none, a `navigate` while the tick box is off.
- `ready` accepted: enable the buttons, and answer ONCE with `hello` `{version: 1, capabilities: ["navigate"] or []}`. `need-packet` accepted (only after an open was sent): send the last sample again as `open` with the SAME `id` as the need-packet message, with `ttl_seconds` still present when a source is signed. `navigate` accepted (tick box on): print "would ask the server" and answer `result` `{ok: true, text: "Shown on the page."}` with the message's `id`. The hand-overs `create-from-selection` and `attach-view` accepted: print them and answer `result` `{ok: true, text: "Created."}` or `"Attached."`. `selection-changed`: print only.
- Messages sent: `{tl: 1, type, id, json: JSON.stringify(body)}` with `targetOrigin` equal to the origin of the typed address, never `"*"`. `show` carries the `mixed` sample's fragment, a label and mode `select`; `clear` and `close` carry `{}`.
- Every printed value goes in with `textContent`, never `innerHTML`.
- The script is at most 200 lines outside the SAMPLES block (the old 150 line cap was too small for twelve types); if it needs more, say so in *Blocked*.

## Tests (provided, byte-identical)
`docs/tickets/P2-VP2/provided/test_viewer_kit_host.py` to `packages/tl-core/tests/locators/test_viewer_kit_host.py` (already formatted). It runs `node --check` on the script (node 22 is on PATH), pins the sandbox attributes, the one inline script, the samples, the line cap, the words above and the unchecked tick box. It does not run the page: say so in the report.

## Context (read these, nothing else)
- the provided test; `docs/reference/viewer-contract/samples/*.json` and `samples/bodies/` (T01c); ADR-0033 decision 5 table and hostile cases (lines 146 to 258)

## Allowed paths
- `dev/viewer-kit/fake-host.html` (create)
- `packages/tl-core/tests/locators/test_viewer_kit_host.py`, `docs/reports/P2-VP2/T01d.md` (create)
Not allowed: any `.js`, `.mjs`, `.wasm` or `.map` file, the pages and schema, any code package.

## Acceptance
```
just check
just gate packages/tl-core/tests/locators/test_viewer_kit_host.py
just scan-secrets
```
Expected: clean; 3 passed; `gate: PASS`. Run each once; paste the last lines in the report.

## Report requirements
Standard report, at most 60 lines; first line deviations or none; the script's line count outside the block; which of the 24 hostile cases the page's script checks itself (the rest are the viewer's or S2's test); that no browser was used.

## Escalation triggers
Stop and report *Blocked* if: the page needs a dependency, a second script or a server; a rule above and the ADR disagree; any path outside Allowed paths would change.

## Blocked
(implementer writes here)

## Decision
r4 supervisor: split out of T01b (section 6 check). The script cap is 200 lines outside the sample block (was 150). The real proof is the owner opening it against a blank viewer page and seeing `ready` accepted (kit page, "Done when").
