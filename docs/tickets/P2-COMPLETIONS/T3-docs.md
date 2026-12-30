# P2-COMPLETIONS-T3 — runbook, reference page, module pages, DEFERRED rows

Status: ready
Tier: implementer | kind: ticket | review: lite
Labels: docs
Depends on: T4 merged. Branch: `p2/register-comp-t3`

## Goal
Slice 1 can be run and looked up from the repository. You copy and insert the texts below; you write none of your own.

## Context (read these, nothing else)
- `docs/tickets/P2-COMPLETIONS/provided/completions-runbook.md`, `provided/completions-reference.md`
- `docs/runbooks/README.md`, `docs/modules/completions/README.md`, `packages/tl-modules/completions/README.md`
- the last 20 lines of `docs/build-spec/DEFERRED.md`; `docs/templates/haiku-report.md`
may explore: (none)

## Allowed paths
`docs/runbooks/completions.md` (create), `docs/runbooks/README.md`, `docs/reference/completions.md` (create),
`docs/modules/completions/README.md`, `packages/tl-modules/completions/README.md`, `docs/build-spec/DEFERRED.md`,
`docs/reports/P2-COMPLETIONS/T3.md` (create). **Not `AGENTS.md`** (owner gate G5).

## Steps
1. Copy `provided/completions-runbook.md` to `docs/runbooks/completions.md`, byte for byte.
2. Copy `provided/completions-reference.md` to `docs/reference/completions.md`, byte for byte.
3. `docs/runbooks/README.md`, after the line starting `` - `quality-issues.md` ``:
   `` - `completions.md` — put tags into a subsystem, run their ITRs, read what holds the certificate and sign it (P2-COMPLETIONS). ``
4. `docs/modules/completions/README.md`: append at the end
   ```
   ## Known limits (slice 1)
   A signed certificate cannot be withdrawn and keeps no frozen count. ITR routes hold construction checks only. The sample
   package has ITRs for pumps, motors and valves; a tag of another class does not hold the certificate. How to work with
   these limits: [runbook](../../runbooks/completions.md). Names and texts: [reference](../../reference/completions.md).
   ```
5. `packages/tl-modules/completions/README.md`: after the `members.py` bullet add
   `` - `holds.py`: what holds the certificate (`checks_of`, `blockers`). Runbook: `docs/runbooks/completions.md`. ``
6. `docs/build-spec/DEFERRED.md`: append at the end, rows unchanged:
   ```

   ## P2-COMPLETIONS follow-ups (2026-12-30)
   | Item | Why deferred | Phase |
   |---|---|---|
   | The route's refusal "this step waits for a linked record to be closed" misleads for the other holds of a certificate (no tag, ITR not verified, replaced tag, failed walkdown) | One fixed route text for every ready blocker; the subsystem page says which check blocks | With the next route piece |
   | Completions batch 1b: the attestation (preview with counts and hash, refusal when it moved, stored counts, refusal of a bare confirm of a signed System step) and `tl report completions` | The demo signs without a frozen count (owner question Q19) | Before first site use |
   | A pending members proposal stores tag numbers as text, and the filter of a proposal's readers works on record ids (S3 review, F1) | No tag has a class today, so none can be restricted | Before a tag can be restricted |
   | Withdrawal of a signed certificate: no void and no reopen (owner question Q32) | Accepted for the demo | Before first site use |
   | A way to redo the ITRs of a tag whose class or ITR route changed: a finished traveler takes no void (owner question Q38) | Accepted for the demo; the runbook says so | Before first site use |
   | A second signed step on a turnover route (ready for commissioning) without a check sheet can be recorded but neither confirmed nor waived: the walkdown check fails a step that has no sheet (S4b review) | The sample route has one signed step, and it has a sheet | With slice 2, before that step is added |
   | The web evidence list of a turnover step reads 500 sheets of a form in the project and then picks the subsystem's, so a sheet past the cut cannot be cited there (S4b) | No project is near 500 walkdowns | With the next web piece |
   ```
7. Report: quote this row under *Open questions* as "PROPOSED `AGENTS.md` row, not applied (G5)":
   ```
   | Completions (P2-COMPLETIONS slice 1: `completions.System` systems and subsystems, tags as members, ITRs as travelers, the mechanical completion certificate held by its checks; `tl completions`, agent tools `propose_system`, `propose_members`; ADR-0090; runbook `docs/runbooks/completions.md`; reference `docs/reference/completions.md`; demo `dev/demos/P2-COMPLETIONS.sh`) | `packages/tl-modules/completions/`, `schema/modules/completions/`, `docs/modules/completions/`; MCP `packages/tl-mcp/src/tl_mcp/completions_tools.py`; sample package `dev/seed/demo_project/data/co.acme.completions@1.0.0.yaml` |
   ```

## Confirm when S4b lands [S4b] (orchestrator, before dispatch)
In the reference: the three table names and columns, the eight tag status words, "the first row shows only when blocked".
In the runbook: the titles "Before mechanical completion", "Changed since signing", "Open now"; `blocked` and `n/a`.

## Acceptance
```
just check
cmp docs/runbooks/completions.md docs/tickets/P2-COMPLETIONS/provided/completions-runbook.md
cmp docs/reference/completions.md docs/tickets/P2-COMPLETIONS/provided/completions-reference.md
uv run python dev/tools/audit_docs.py --package completions
```
Expected: `just check` passes, `cmp` prints nothing, the audit adds no finding.

## Tests to add
None.

## Escalation triggers
- Stop and report *Blocked* if an anchor line named in a step is not there.

## Blocked

## Decision
Orchestrator, 2026-12-30: the lines marked [S4b] are confirmed against `sections.py`. Work starts on the T4 branch; the merge
waits for T4.
