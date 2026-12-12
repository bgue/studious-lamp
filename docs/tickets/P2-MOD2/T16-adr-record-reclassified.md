# P2-MOD2-T16 — ADR-0033 Sec7 row: a record reclassified later

Status: ready (r8; Sec review F3 LO)
Tier: haiku
kind: ticket
review: lite
Labels: docs
Depends on: —
Branch: `p2/mod2-t16-adr-record-reclassified`
Approver: none (one sentence recording a known limit; no decision is reopened)

## Goal
The ADR-0033 Sec7 row for `xref` lists "a model reclassified later" as a known limit. The Sec review (F3) found the twin limit: the guard runs at write only, so a record reclassified after it points at a model keeps its `xref`, and the check-then-append of a write can race a reclassification of the document. The ADR says so after this ticket.

## Brief references (pasted, abridged)
The row today (ADR-0033, Sec table, row `S7`, about line 560): `| S7 | \`xref\` and viewpoint class (added) | Write refused when the model is stricter than the record; snapshot never on the target record; known limit: a model reclassified later leaves ids in \`xref\` (the locations read hides the hit) |`

## Edit (exact)
In `docs/adr/0033-viewer-host-and-fragment-contract.md`, the row whose first cell is `S7` and whose second cell is `` `xref` and viewpoint class (added) ``: replace the ending `(the locations read hides the hit) |` with `(the locations read hides the hit); a record reclassified later keeps its \`xref\` to a model that is now stricter than it or external to it, because the guard runs at write only, and a write can race a reclassification of the document (known limit, P2-MOD2 Sec review F3; re-running the guard on a record class change is a DEFERRED row) |`. Change nothing else in the file.

## Context (read these, nothing else)
- `docs/adr/0033-viewer-host-and-fragment-contract.md` (only the row and its neighbours: `grep -n 'reclassified later'`)

## Allowed paths
- `docs/adr/0033-viewer-host-and-fragment-contract.md`
- `docs/reports/P2-MOD2/T16.md` (create)
Not allowed: any other file, any code.

## Acceptance
```
grep -c 'a record reclassified later' docs/adr/0033-viewer-host-and-fragment-contract.md
just check
```
Expected: `1`; `just check` passes. Run each once and paste the last lines. No gate: text only.

## Tests to add
None. Report: the diff stat (one line changed) and `done`.

## Escalation triggers
Stop and report *Blocked* if the quoted text is not found exactly once (name what is there), or `just check` fails on the wording.

## Blocked
(implementer writes here)

## Decision
r8 supervisor: Sec review F3 (LO). The code side (re-running the guard on a record class change) is a DEFERRED row at DONE, not built here.
