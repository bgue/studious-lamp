# P2-VP2-T01a — contract kit, part 1: the bridge message schema and the four sample open packets

Status: ready (r3)
Tier: haiku
review: lite
Labels: docs, tests
Depends on: S1 merged (done, b3964cd5)
Branch: `p2/vp2-t01a-kit-schema`
Approver: none (ADR-0033 accepted; kit rules in `docs/build-spec/viewer-contract-kit.md`)

## Goal
The two machine-checked artefacts of the viewer contract kit are on the branch: the closed JSON Schema of the six bridge message types (version 1) and the four sample open packets the owner's viewer is built against. Both exist as reference files; this ticket places them byte for byte and proves them with the provided test. The contract is frozen at v1: you do not edit, reformat or "improve" a reference file (a flaw is *Blocked*). No xeokit or web-ifc code, name in an import, or sample model, anywhere (ADR-0006).

## Brief references (pasted, ADR-0033 decision 5, abridged)
Every message is `{tl: 1, type, id, json, blob?}`; `json` is a string of at most 64 KiB parsed against a closed shape per type; `blob` only on the two hand-over types (PNG or JPEG, at most 2 MiB). Types: `ready` (viewer to page), `open` (page to viewer; the open packet: fragment, label, up to 20 sources, each `signed` or `external`), `selection-changed` (viewer to page), `create-from-selection` and `attach-view` (viewer to page; fragment, viewpoint, snapshot blob), `result` (page to viewer). Sample signed URLs name the host `viewer-bytes.example` with a made-up token; no real id, project, person or address.

## Files to create (copy; do not retype)
| From (`docs/tickets/P2-VP2/provided/`) | To |
|---|---|
| `bridge-messages.schema.json` | `docs/reference/viewer-contract/bridge-messages.schema.json` |
| `samples/signed.json`, `external.json`, `mixed.json`, `drawing.json` | `docs/reference/viewer-contract/samples/` (same names) |
| `test_viewer_kit_schema.py` | `packages/tl-core/tests/locators/test_viewer_kit_schema.py` (byte-identical; if `just check` wants only formatting, run `ruff format` on it and say so) |
T01b writes the pages and the fake host page; add nothing else here.

## Context (read these, nothing else)
- `docs/tickets/P2-VP2/provided/test_viewer_kit_schema.py` (what the schema must satisfy)
- `docs/reference/viewer-contract/fragment-vectors.json` (head only: the ids the samples use)

## Allowed paths
- `docs/reference/viewer-contract/bridge-messages.schema.json`, `docs/reference/viewer-contract/samples/*.json` (create)
- `packages/tl-core/tests/locators/test_viewer_kit_schema.py` (create)
- `docs/reports/P2-VP2/T01a.md` (create)

## Acceptance
```
just check
just gate packages/tl-core/tests/locators/test_viewer_kit_schema.py
just scan-secrets
```
Expected: `just check` clean; 16 passed; `gate: PASS`; the secret scan clean on the new files. Run each once; paste the last lines in the report. Parity is not run (no adapter touched).

## Tests to add
None beyond the provided one.

## Report requirements
Standard report (`docs/templates/haiku-report.md`), at most 60 lines; first line deviations or none. Say that the schema and the samples are byte-identical to the reference copies (`cmp` output), that the test is byte-identical or formatted, and the three command results.

## Escalation triggers
Stop and report *Blocked* if: a reference file fails its provided test; `just check` or the secret scan rejects a reference file; any path outside Allowed paths would change.

## Blocked
(implementer writes here)

## Decision
r3 supervisor (D19): the schema and samples are provided reference files, not written by the implementer, because the contract is frozen and the test cannot pin every field; the shapes beyond the ADR text (the `ready` body with `versions`, the closed `result` texts, the exactly-one-camera rule) are decided in the reference and listed in `docs/tickets/P2-VP2/STATE.md` D19 for the owner to see.
