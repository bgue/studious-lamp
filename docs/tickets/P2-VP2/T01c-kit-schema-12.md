# P2-VP2-T01c — contract kit, part 1b: the bridge schema and samples brought to the twelve-type v1 table

Status: ready (r4)
Tier: haiku
review: lite
Labels: docs, tests
Depends on: T01a merged (done, 3f7ffaa5)
Branch: `p2/vp2-t01c-kit-schema-12`
Approver: none (ADR-0033 decision 5 as amended 2026-12-09; the owner approved the table)

## Goal
T01a placed the schema and samples of the first six-type draft. ADR-0033 decision 5 now has twelve types, two switches and one more result text. The reference files were rewritten to match (D25 in `STATE.md`); this ticket places them over T01a's copies byte for byte and proves them with the provided test. You do not edit, reformat or "improve" a reference file; a flaw is *Blocked*. No xeokit or web-ifc anywhere (ADR-0006).

## What changed (for the report; do not retype any of it)
Twelve types with directions; `hello`, `show`, `clear`, `close`, `navigate`, `need-packet` are new; `ready.verbs` allows seven words; the open packet takes `capabilities` (required, `navigate` or empty) and `ttl_seconds` (60 to 900, required when a source is `signed`); `result.text` has a fifth text, "Shown on the page."; `navigate` carries one model fragment with `s` or `e` (at most 20 ids) and nothing else; `clear`, `close`, `need-packet` are empty objects. Samples: the four open packets gained `capabilities` (and `ttl_seconds` where signed; `mixed` lists `navigate`); `samples/bodies/` holds one body for each of the other eleven types.

## Files (copy; do not retype). All paths are under `docs/tickets/P2-VP2/provided/` on the left
| From | To (overwrite) |
|---|---|
| `bridge-messages.schema.json` | `docs/reference/viewer-contract/bridge-messages.schema.json` |
| `samples/{signed,external,mixed,drawing}.json` | `docs/reference/viewer-contract/samples/` (same names) |
| `samples/bodies/*.json` (eleven files, new) | `docs/reference/viewer-contract/samples/bodies/` |
| `test_viewer_kit_schema.py` | `packages/tl-core/tests/locators/test_viewer_kit_schema.py` (byte-identical; it is already formatted) |

## Context (read these, nothing else)
- the provided test (what the files must satisfy); the existing T01a report `docs/reports/P2-VP2/T01a.md` (the commands)

## Allowed paths
- `docs/reference/viewer-contract/bridge-messages.schema.json`, `docs/reference/viewer-contract/samples/*.json`, `docs/reference/viewer-contract/samples/bodies/*.json`
- `packages/tl-core/tests/locators/test_viewer_kit_schema.py`
- `docs/reports/P2-VP2/T01c.md` (create)

## Acceptance
```
just check
just gate packages/tl-core/tests/locators/test_viewer_kit_schema.py
just scan-secrets
```
Expected: `just check` clean (it takes over 120 s: run it in the background and read the output); 21 passed; `gate: PASS`; the secret scan clean (run it again after the commit: it reads tracked files only). Run each once; paste the last lines in the report. Parity is not run.

## Tests to add
None beyond the provided one.

## Report requirements
Standard report, at most 60 lines; first line deviations or none. Give the `cmp` result for every pair (schema, four samples, eleven bodies, test) and the three command results.

## Escalation triggers
Stop and report *Blocked* if: a reference file fails its provided test; `just check` or the secret scan rejects one; a path outside Allowed paths would change.

## Blocked
(implementer writes here)

## Decision
r4 supervisor: reference files, not an edit by the implementer, for the reason of T01a (D19): a frozen contract is not rewritten by hand. The new shapes beyond the ADR text are listed in `STATE.md` D25 for the owner to see in the kit.
