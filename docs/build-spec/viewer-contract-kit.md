# Viewer contract kit (plan stub)

Status: plan, 2026-12-09. This page lists what FRAG-0 (increment P2-VP2, stream A) publishes; it is not the kit.
Source of every rule: `docs/adr/0033-viewer-host-and-fragment-contract.md` (accepted 2026-12-09). If the kit and the
ADR differ, the ADR is right and the kit is fixed.

## Why
The owner builds the viewer side of the bridge in parallel with wave 2. The kit is everything that build needs from
us, published first in the stream, so neither side waits for the other. The release proof stays our fake viewer
(WEB-V1); a run against the real viewer is the owner's own sign-off.

## What FRAG-0 publishes
| # | Artefact | What it holds | Where it will live |
|---|---|---|---|
| 1 | Grammar page | The `tlf:1` grammar, the parsing and refusal rules, the canonical form, the eight worked examples (decision 1) | `docs/reference/viewer-contract/fragment.md` |
| 2 | Vector file | Accepted fragments with their canonical print, and refused ones with the reason class; the parser's own tests read this same file | `docs/reference/viewer-contract/fragment-vectors.json` |
| 3 | Bridge message schema | One closed JSON Schema per message type (`ready`, `open`, `selection-changed`, `create-from-selection`, `attach-view`, `result`), the envelope `{tl: 1, type, id, json, blob?}`, the size caps, the version rule and the hostile cases (decision 5) | `docs/reference/viewer-contract/bridge-messages.schema.json`, with `bridge.md` beside it |
| 4 | Sample open packets | One packet with `signed` sources, one with `external` sources, one mixed, one drawing (decisions 2 and 4) | `docs/reference/viewer-contract/samples/` |
| 5 | Fake host page | One static file that stands in for OUR page: it frames a viewer address typed in by hand, posts the sample packets, and prints every message it gets with the verdict (accepted, or dropped and why) | `dev/viewer-kit/fake-host.html` |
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
- The grammar and the version 1 message shapes are frozen when FRAG-0 merges. A change after that is a new version
  (`tlf:2`, `tl: 2`) and an owner decision.
- Nothing in the kit needs a running server. The fake host page opens from a file or any static host.

## Not in the kit
The viewer itself, model files, the conformance test runner (WEB-V1), `viewer/open` and the byte route (MOD-2).

## Done when
The six artefacts are on main, the parser tests read the vector file, `just check` and the secret scan pass, and
the owner has opened the fake host page against a blank viewer page and seen `ready` accepted.
