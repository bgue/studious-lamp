# SP2 One projector registry per process

Deviations first:
- The spec's gate with all four paths in one command fails at collection (`tests/kit` and `techreg/tests` both
  import as `tests`). Run as two SQLite gates: techreg alone, then the other three paths.
- `module_projectors` gained an optional `specs` argument (`tl_core/modules.py`), so a set is built from the
  specs it is keyed by.
- 105 projector instances from 88 source files (the spec says 85 files).

## Built
`default_registry()` returns a fresh `InMemoryRegistry` over instances built once per tuple of `ModuleSpec`
objects, matched by identity, held, under a lock; four sets, least recently used dropped.
## Time
`uv run pytest packages/tl-modules/techreg/tests` (164 tests), before then after, twice, box load 4 to 5:
| run | before | after |
|---|---|---|
| 1 | 128.7 s | 99.1 s |
| 2 | 105.6 s | 92.2 s |
A warm `default_registry()` cost 1.5 ms per unit of work before the change.
## State found
Read: AST pass over every method but `__init__` of every class of every registered instance and of what it
holds (now `test_projector_state.py`), plus a pass for writes to module globals in those modules and helpers.
One write after `__init__`: `tl_core.kit.projector._Statement._sql`, SQL text cached by the tuple of columns.
It depends on the RowOp only; a race compiles the same text twice. Allowed, by name. Nothing made local.
Instance attributes set in `__init__`: `KitProjector` (from the kit declaration), `PackageProjector` (from
the record type), `OutboxProjector._lookups` (constant). All others have none.

Looked at, by group:
- core (34): Record, Pset, Link, Numbering, Workflow, File, WebhookSubscription, WebhookState, Account,
  AgentStop, AuthState, TelemetryState, Proposal, TypeRegistration, RecordBody, BodyQuarantine, Setting, Feed,
  Thread, JobQueue, Idempotency, PendingUpload, the seven Integration projectors and IntegrationState,
  Constraint, Kit (scaffold, techreg; their custom event hooks too), Outbox
- assign: Assignment. awp: Wbs, Path, Cwa, Cwp, Package x2, Rollup, Iwp, ScopeItem, Readiness, Week, Progress
- channel: Binding. correspondence: Correspondence, Thread, Clock, Clause, Party, Technical, Commercial
- cost: CostCode, CostSnapshot. documents: Document, Revision, Rendition, Transmittal, ReviewCycle,
  DocumentSchema, DerivedDocument, ProcessingJob
- engineering: Standard, CodeValue, TagClass, Tag. forms: Template, Submission, IntakeCode, IntakeItem,
  Distribution. legacy: LoadRun. materials: ItemMaster, ProjectItem, Location, PoLine, Lot, Receipt, Mto, Stock
- models: Model, Revision, Scope, Viewpoint. permits: Permit, Isolation, GasTest. qr: ScanCode
- quality: PunchItem, Checklist, Inspection. requisitions: Requisition, WorkOrder. route: Traveler
- schedule: Schedule, Snapshot, ActivityRef, Certification, ScheduleTables. schemareg: SchemaPackage,
  Adoption, Waiver

## `for_event` index: left alone
The scan takes 8.6 us. Building a dictionary takes 51 us and a registry is new per unit of work.
## Mutants (sentinel + 4, all killed)
reversed order (2 tests); `==` for `is`; one registry object per set (2); no bound; a write to `self` in
`KitProjector.apply`. Removing the least-recently-used line is also killed.

## Gates
`just check`: ruff, format, pyright, generate --check, pin manifest, check-pins pass; stops at
`tl_schema.compat` (Permit.Requested, owner-held). By hand: `openapi --compat` and licences pass;
`openapi --check` fails (owner-held).
- SQLite `packages/tl-modules/techreg/tests`: 164 passed. Run before the eviction fix (`207ac2f9b`).
- SQLite `tl-core/tests tl-adapters/tests tests/kit`: 5332 passed, 10 skipped, 1 failed, the known red
  `test_the_alias_saving_keeps_headroom[user:treyes]`. The first run also failed
  `test_use_modules_has_its_own_set...`: a hit did not refresh a set's age. Fixed in `c3c697b91`.
- `gate-pg tl-adapters/tests techreg/tests`: 639 passed, PASS.

Blocked: nothing.
