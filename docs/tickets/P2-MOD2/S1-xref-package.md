# P2-MOD2 S1 — the `tl.spatial@1.0.0` package and the `xref` property set

Status: ready (dispatched r2; plan check answered, no change to this spec beyond the approver line)
kind: piece
tier: builder
review: full
Labels: schema, core
Depends on: none
Branch: `p2/mod2-s1-xref-package` (the harness gives its own worktree path)
Approver: the repository owner, gate 5 of ADR-0033 ("the `tl.spatial` package and the `xref` property set"): one APPROVALS line before this piece MERGES; the orchestrator raises `95`. (Plan check F20: the approver is the owner, by the `95` line at merge.) The diff summary of the package goes in your report.

## Goal
Records of six types can carry the place they refer to: a property set `xref` (kind, document, revision, scope, viewpoint, page, fragment, location text) whose six id-like fields are promoted columns, so the locations read and the reverse read are indexed reads with no new table, event, ledger column or hash change. This piece adds the package and proves, on both databases, that it binds and promotes without P2-X5a. It does NOT add the write rule (S6) and writes no reader.

## Step zero: the check (do this first; stop on a no)
ADR-0033 decision 6 and the tranche plan ask for this check before MOD-2 is cut. The supervisor read the code but ran nothing; you run it:
1. A package of `kind: company` can carry `psets:` with `applies_to` naming six record types and `materialize: true` properties (the engineering fixture does for `core.Record` and others); promoted columns are `pset__<pset>__<property>` on `cur_core_record`, added by `ensure_promoted_columns` (called from `_set_pset_values`). Confirm for the six types: `requisitions.LaborRequisition`, `requisitions.MaterialRequisition`, `requisitions.GeneralRequisition`, `quality.PunchItem`, `correspondence.TechnicalItem`, `quality.Inspection`.
2. Where the file must live to be read by default. `PackageRegistry.from_directory` loads `*.yaml` at the top of the schema directory only; the awp fixture says the `packages/` folder is "kept out of the directory the registry reads at start so no scope adopts it unasked". ADR-0033 names `schema/fixtures/packages/`. Find out whether a file there is live for any scope (adoption, pins) and choose the path that makes `xref` available on all six types in every scope by default (expected: the top of `schema/fixtures/`). Write the answer first in your report.
3. `compose()` handles a second company package beside `co.acme.engineering@3.2.0` and `co.acme.awp` without a conflict; no effective-schema test that pins a package count, a hash or a pset list moves except by this change.
4. A `SetPsetValues` with `layer: standard` on each of the six types writes `xref` values, updates the six promoted columns, and a `None` value clears one (the ledgered clear); sqlite and postgres.
If any of 1, 3 or 4 fails without work on P2-X5a, or the pset cannot be live by default, STOP and write *Blocked* with the failing step. Do not add a core interface, a migration or a shim (ADR-0034).

## Brief references (pasted, ADR-0033 decision 6, abridged)
"The `xref` property set. Defined in the platform schema package `tl.spatial@1.0.0`, `applies_to` the three requisition types, `quality.PunchItem`, `correspondence.TechnicalItem` and `quality.Inspection`; other types join by a package version. Written with `SetPsetValues`, so it is current state and can be corrected later."
| Field | Type | Promoted column (`materialize: true`) |
|---|---|---|
| `kind` | `model` or `drawing` | yes |
| `document_id` | record id | yes |
| `revision_id` | record id, empty when floating | yes |
| `scope_id` | record id, optional | yes |
| `viewpoint_id` | record id, optional | yes |
| `page` | integer, drawings only | yes |
| `fragment` | canonical string, at most 6 000 characters | no |
| `location_text` | plain text, at most 200 characters | no |
"A write is refused when the model document's class is stricter than the record's class (the actor reads both, so the refusal tells nothing new)": that rule is S6's, not yours. "Schema label: `schema`; approver: the owner; one APPROVALS line."

## What to build
1. `tl.spatial@1.0.0.yaml` at the path step zero settles: `package: tl.spatial`, `version: 1.0.0`, `kind: company`, title and description in plain words; one pset `xref` with the eight properties above. Types: `kind` an enum code list (`model`, `drawing`) closed; ids the `ref` kind or the closest the package language has for a record id (the promoted type map has `ref` to string); `page` int, minimum 1, maximum 9999; `fragment` string, maximum 6 000; `location_text` string, maximum 200; the six marked columns `materialize: true`. Enforcement and adoption words as the nearest existing company pset that must always apply; say which you chose and why in the report.
2. Tests (below). No reader, no write guard, no command, no route, no `tl_core/locators` file.
3. Consequential pins that break only because the schema directory now holds this package (counts, hashes, lists) are updated in this piece, listed in the report (skill rule 12; L-P2-VP2-1).

## Context (read these, nothing else)
- `docs/adr/0033-viewer-host-and-fragment-contract.md` lines 298 to 315 (decision 6)
- `schema/fixtures/co.acme.engineering@3.2.0.yaml` (one pset with `materialize`, `applies_to`) and `schema/fixtures/packages/co.acme.awp@1.1.0.yaml` (header comment only)
- `packages/tl-schema/src/tl_schema/registry.py` (`from_directory`), `packages.py` (kinds and rules), `generators/promoted.py`
- `packages/tl-core/src/tl_core/projection/promoted.py` and `services/psets.py` (`_set_pset_values`)
- one existing test that loads the fixtures directory with promoted columns (grep `ensure_promoted_columns` under `packages/*/tests` and `tests/`)

## Allowed paths
- `schema/fixtures/tl.spatial@1.0.0.yaml` (create; or the path step zero settles inside `schema/fixtures/`)
- `packages/tl-schema/tests/`, `packages/tl-core/tests/psets/` or the directory of the nearest existing test (create tests; extend pins)
- `docs/reports/P2-MOD2/S1.md` (create)
Not allowed: `psets.py`, `modules.py`, any `ModuleSpec`, `confidentiality.py`, `schema/core/**`, `schema/modules/**`, `schema/settings/**`, any other package's source, `pyproject.toml`, `uv.lock`.

## Tests to add
- Package: parses with `load_package`; the file name matches `tl.spatial@1.0.0.yaml`; the effective schema for `company` and for a project scope has `xref` on exactly the six types and on no other type (a seventh type, `requisitions.WorkOrder`, does not take it: `SetPsetValues` raises `UnknownPsetError`).
- Promoted: after `ensure_promoted_columns` the six columns `pset__xref__kind`, `pset__xref__document_id`, `pset__xref__revision_id`, `pset__xref__scope_id`, `pset__xref__viewpoint_id`, `pset__xref__page` exist on `cur_core_record` and `fragment` and `location_text` do not; the column types are string, string, string, string, string, integer.
- Write: for each of the six types a `SetPsetValues` writes `xref` and the columns hold the values; a second write changes one field; a `None` clears it; `kind: model` with `page` set is allowed by the package (the rule is S6's) and `kind: sphere` is refused; `fragment` over 6 000 characters and `location_text` over 200 are refused.
- No ledger change: the event row for the write is an ordinary `Record.PsetValuesSet` (or the name the repo has); no new event type, column or hash input appears (assert the event types and the ledger columns list unchanged).
- Postgres parity for the promotion and write tests: `just gate-pg` on the one test file.

## Mutation cap
Sentinel (drop `materialize: true` on `document_id`: the promoted-column test fails) plus at most 5 targeted mutants, 3 lines: (1) `applies_to` drops `quality.Inspection`; (2) `fragment` max raised to 6 001; (3) `kind` code list accepts a third value; (4) `page` minimum 0; (5) `scope_id` loses `materialize`.

## Gate
`just check`, then once each: `just gate` on the test directories you touched plus every directory whose tests load `schema/fixtures` (grep and list them, at most 6; name them in the report) and `just gate-pg <your promoted-column test file>`. Run what is named, once.

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-MOD2/S1.md`. First line: deviations or none. Then: step zero answers 1 to 4 in one line each (with the path chosen), the package diff summary for the owner, the pins you moved, the three mutation lines, the gate lines. Candidate learnings.

## Escalation triggers
Stop and write *Blocked* if: step zero fails (above); the package language cannot express a closed enum, an integer bound or a record-id field; a pin you must move is outside the tests; the change needs a migration, a new table, a ledger column, an event field or a core code change; two failed gates.

## Blocked
(builder writes here)

## Decision
r1 supervisor: the write guard (S6) and the readers (S5, S7) are separate pieces so this one stays a schema-and-proof piece. If step zero puts the file in `schema/fixtures/packages/`, say how a scope adopts it and stop: adoption by hand is not "live by default" and needs the orchestrator.
