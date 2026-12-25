# P2-TOOLS-PV1: the payload check covers module events

Deviations: (1) the ratchet judges each session in memory, not the merged file, so it needs no CI step
and no `just` recipe; (2) tl-core and `tests/*` (not tools, confidentiality) were collected too;
(3) after the build the orchestrator collected quality, forms,
channel, tl-api, tl-mcp, tl-tui, dev/tests and tests/confidentiality: one raw fixture payload found and fixed; tl-cli and
tl-web are left to the hosted run; (4) the first list of 84 entries include rows seen only
in other worktrees' full runs (invented types, `Action.Requested`).

## Findings (the full list with each writer: `tests/tools/payload_known.toml`)
| Events | Key, reason | Writer (`file:line`, under `tl_mod_*`) | Verdict |
|---|---|---|---|
| `Inspection.Planned` | `record_id` required | quality `handlers/inspection.py:168` | payload wrong; **fixed on p2/qual-t01-planned-record-id** |
| `Inspection.` Scheduled, ResultRecorded, Verified, Cancelled | `record_id` required | `inspection.py:235,337,375,426` | payload wrong |
| `PunchItem.` Raised, Edited, Cleared, Verified, Reopened, Voided | `record_id` required | `punch.py:153,261,296,311,321,331`; `inspection.py:303` | payload wrong |
| `Checklist.` Created, Edited, Published, Retired | `record_id` required | `checklist.py:147,182,193,236` | payload wrong |
| `Submission.` six events | `record_id` required | forms `submission.py:198,265,410`, `review.py:68,110` | payload wrong |
| `Template.` four, `Distribution.` two | `record_id` required | forms `template.py`, `distribution.py:136,172` | payload wrong |
| `IntakeCode.` two, `IntakeItem.` Accepted, Purged, Rejected | `record_id` required | forms `intake.py` | payload wrong |
| `Channel.MessageSent` | `status` required | channel `handlers/proof.py:133` | payload wrong (schema: "normally `sent`") |
| `IntakeCode.Issued` | `context_id`, `context_type` type | forms `intake.py:194` | schema wrong: a code with no context sends null |
| `Link.*` (8), `Link.Verified` | `link_id`, `note` extra_forbidden | core `services/links.py` | schema wrong (known since P2-GUARD) |
| 40 entries: projector tests, scaffolds, invented types | various | tests and testkit | test fixture raw |

By verdict: payload wrong 33, schema wrong 11, test fixture raw 40. The merged event docs settle
`record_id`: quality and forms `events.yaml` say each payload names it, so the payload side is wrong.

## What was built
- A type with no class is validated against `properties.data.properties.detail` of its catalog schema
  (`$defs` from the same file, empty registry so nothing is fetched, formats asserted), compiled once
  per type and version, on the stored (JSON) form. `NO_CLASS` stays for a type the catalog lacks.
- Reason is the keyword; the key is built from schema property names only (`[]` item, `*` open key).
- `off` returns before any schema or `jsonschema` import. `enforce` now also raises for module events.
- Ratchet: root `conftest.py` fails the session on an unlisted `(event, key, reason)` and prints
  `FAILED payload ratchet: ...`, which `dev/gate.sh` lists. xdist workers report to the controller.

## Limits
- Catalog schemas leave extra keys open: an undeclared key in a module event is not reported.
- A slot tagged `tl:webhook: omit` is not `required` there (10 events, `answers` among them).
- The ratchet cannot see a suite that did not run, or an append in a subprocess (demo scripts, CLI).
- One writer is named per finding (the first seen); others may share it.
- A stale entry (fixed payload) does not fail; remove it with the fix.

## Time (CPU/wall, single process, load 1.9 to 2.6)
- CPU inside the check: quality 0.49 s of about 72 s (schema part 0.23 s); tl-core-1 1.41 s of 100 s.
- tl-core-1 wall before 97.4 s, after 100.2 s and 97.3 s. quality before 67.9 s, after 76.5 s and
  67.4 s (the 76.5 s run was noise). The new session tests add about 23 s to `tests/tools`.

## Mutation
Sentinel (check returns at once): killed. Fallback never called: killed. `required` ignored: killed.

## Gates
At `edadce912`, `TL_GATE_PART_CAP=7000`, all PASS with the ratchet on:
`just check` rc 0; `just pins` 248 passed (hidden-SQL headroom warns at 1403 bytes; no SQL changed);
adapters + quality + route + services 1521 passed; techreg 411 passed; tests/tools 349 passed.
The tl-core collection run had one failure, the known
`test_the_alias_saving_keeps_headroom[user:treyes]`.
