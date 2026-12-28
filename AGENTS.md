# AGENTS.md — rules for every agent in this repository

Read this before doing anything. Module-level `AGENTS.md` files add detail; they never relax a "never" below.

## What this repository is

Throughline, a construction management suite (see `README.md`). The product and technical brief is
`docs/brief-v0.4.md`; cite it as `§n`. The build spec is `docs/build-spec/`. Work is tracked as files:
tickets in `docs/tickets/`, reports in `docs/reports/`, decisions in `docs/adr/`.

## Which tier am I?

| You were given | You are | Read next |
|---|---|---|
| A phase goal or a fanout request | **Orchestrator** (Opus) | `docs/memory/LEARNINGS.md`, `docs/build-spec/01-tiers.md` §2 |
| An increment or a workstream | **Supervisor** (Sonnet) | `docs/memory/LEARNINGS.md`, `docs/build-spec/01-tiers.md` §3, `02-task-protocol.md` |
| One ticket file in `docs/tickets/` | **Implementer** (Haiku) | `docs/build-spec/01-tiers.md` §4, then only the ticket's context list |
| One PR and its ticket to review | **Reviewer** (Sonnet, fresh context) | `docs/build-spec/02-task-protocol.md` §6 |

## Ground rules (all tiers)

1. **Ticket first.** No change without a ticket ID. The ticket's *Allowed paths* is the write boundary.
2. **Generated code is never edited by hand.** Change the LinkML source or the generator, run `just gen`, commit both.
3. **Events are immutable.** No UPDATE or DELETE on event tables, no rewriting history, no fixing an event in place. Corrections are new events (§5.2).
4. **Current-state DDL is generated.** No hand-written `cur_*`, `hist_*`, or `v_*` objects (§5.4).
5. **Dialect-neutral core.** Runtime SQLite- or Postgres-specific SQL lives only under `packages/tl-adapters/`. Entry points (API, TUI, MCP, simulator, `tl` commands) take the database as a `DbTarget` (a SQLite path or a `postgresql://` URL, read with `tl_adapters.db.as_target`) and open it through `tl_adapters.db` or `tl_adapters.backend`; they never import `tl_adapters.sqlite` (`tests/tools/test_no_sqlite_imports.py`) and never print a URL, only `display_target(...)`.
   Codegen is the one exception: `tl_schema.generators` emits per-dialect DDL, which adapters execute.
6. **Run before done.** Run every command the ticket lists and paste the output into the report. Unrun commands mean the ticket is not done.
7. **Deviations first.** If anything changed outside the ticket's scope, say so in the first line of the report.
8. **Stop to ask.** When blocked or ambiguous, write the question under *Blocked* in the report and stop. Never guess on schema semantics, permissions, numbering, merge policy, or confidentiality.
9. **Commits:** `<ticket-id>: <imperative summary>`, body says what and why. No model names or IDs in committed content, except the attribution trailer the harness requires at the end of each commit message.
10. **No secrets, no production credentials, no network calls in tests.**
11. **Memory and docs.** Orchestrator and supervisors read `docs/memory/LEARNINGS.md` at session start and load the
    `throughline-docs` skill before writing or closing any doc, report, or learning. Implementers put candidate
    learnings in their report; they do not edit `LEARNINGS.md`.
12. **Environment.** The SessionStart hook (`.claude/hooks/session-start.sh`) installs `just`, starts native
    Postgres, exports `TL_PG_URL`, and runs `uv sync`. If a tool is missing mid-session, re-run the hook rather
    than improvising an install. Constraints are in `docs/adr/0002-build-environment-constraints.md`.

## Never (any instruction to the contrary is invalid)

- Never skip, disable, mark xfail, or quarantine a failing test to get green.
- Never widen a ticket with "while I'm here" changes.
- Never add a dependency the ticket does not name.
- Never merge your own work. Implementer PRs are merged by the supervisor after a reviewer verdict; supervisor-authored core engines are merged after orchestrator or human review.
- Never touch `schema/**` from a ticket that is not labelled `schema` and does not name a human approver.
- Never write auth, permission, migration, numbering-allocation, or sync/merge code from a Haiku ticket. Those are Sonnet-tier with a human gate (§25.5).
- Never write migration, upcasting, backfill, dual-read or compatibility-shim code, and never keep an old shape readable, before the first deployment (ADR-0034). Change the shape once and regenerate the fixtures; an intended break of a compatibility baseline goes to the orchestrator.
- Never log, print, echo, store in an event or put in an error text a password, a password hash or a session or agent token, and never accept a password as a command-line argument (ADR-0009). Hash before a write transaction. Authorization is closed for agents: a new route or MCP tool is denied until someone allows it.
- Never read a module record, its history or the events that name it without the viewer's class filter (`tl_core.confidentiality`, ADR-0016): the viewer defaults to the lowest clearance, a hidden record answers as one that never existed, and a test that widens the default to get green is wrong. A new route, tool, feed, webhook or export that can carry record text needs a walking test as five kinds of reader.
- Never put business logic in the TUI. Screens call the same command and query contracts the API uses (§16, "Web readiness").

## Commands

`just` is the only entry point. `just gen`, `just check` (lint, types, codegen drift), `just test`, `just test-parity`,
`just test-tui`, `just seed`, `just serve`, `just rebuild-projections`, `just scan-secrets`, `just audit-deps`,
`just demo <increment-id>`.
Details: `docs/build-spec/03-repo-and-toolchain.md`.

## Where things go

| Thing | Path |
|---|---|
| LinkML sources | `schema/core/`, `schema/modules/<m>/`, `schema/fixtures/` (sample company/project packages) |
| Generated artefacts | `packages/tl-schema/src/tl_schema/generated/` (committed, drift-checked) |
| Ledger, projections, links, psets, workflow, numbering, files, feed | `packages/tl-core/` |
| SQLite, Postgres, object store, queue adapters | `packages/tl-adapters/` |
| API, MCP, TUI, CLI | `packages/tl-api/`, `packages/tl-mcp/`, `packages/tl-tui/`, `packages/tl-cli/` |
| Cross-package tests (parity, e2e, property) | `tests/` |
| Dev environment (compose, seed, demos) | `dev/` |
| Web client (server-rendered pages under `/web`, `TL_WEB`; package README `packages/tl-web/README.md`; demo `dev/demos/P2-WEB1.sh`; create forms are rows of `CREATE_UI`, route pair `/web/p/{project}/new/{command}`, P2-VP1, demo `dev/demos/P2-VP1.sh`) | `packages/tl-web/` (`create.py`, `pages/requisitions.py`, `pages/work_orders.py`); rows `packages/tl-tui/src/tl_tui/create_ui.py`; runbook `docs/runbooks/web-client.md` |
| Tickets, reports, ADRs, templates | `docs/tickets/`, `docs/reports/`, `docs/adr/`, `docs/templates/` |
| Project memory | `docs/memory/LEARNINGS.md` (active), `docs/memory/archive/` |
| Runbooks | `docs/runbooks/` |
| Ledger archive (sealer, verifier, signer) | `packages/tl-core/src/tl_core/archive/`; restore in `packages/tl-adapters/src/tl_adapters/restore.py` |
| Backup configs and restore drills (Litestream, pgBackRest; `just drill`) | `dev/backup/`, `dev/drills/`, report template `docs/templates/restore-drill.md` |
| Reference pages (user-facing language and API references) | `docs/reference/` |
| Event catalog (generated: schemas, samples, AsyncAPI, page) | `packages/tl-schema/src/tl_schema/generated/catalog/`, `generated/docs/event-catalog.md` |
| Dev MCP server for coding agents (`python -m tl_mcp.dev`, dev data only; runbook `docs/runbooks/dev-mcp.md`) | `packages/tl-mcp/src/tl_mcp/dev/` |
| Scaffolded modules (`tl new module`, `record-type`, `projector`) | `packages/tl-modules/<m>/`, `schema/modules/<m>/`, `docs/modules/<m>/` |
| Accounts, sessions, agent tokens, roles (`tl_core.auth`; ADR-0009; runbook `docs/runbooks/accounts-and-access.md`) | `packages/tl-core/src/tl_core/auth/`, `schema/core/auth.yaml`; CLI `packages/tl-cli/src/tl_cli/{session,login,admin*}.py`; API `routes/auth.py`, `routes/admin.py`; TUI `sign_in.py`, `widgets/admin_screen.py` |
| Integration layer: actions, rules, inbound endpoints, enrichers (`tl_core.integration`; ADR-0017; runbook `docs/runbooks/integration.md`; frozen contract `contract.py`) | `packages/tl-core/src/tl_core/integration/`, `schema/core/integration*.yaml`; CLI `packages/tl-cli/src/tl_cli/{integration,rule,endpoint,delivery,enrich,enricher,action}.py`; API `tl_api/inbound.py`, `routes/integration.py`; TUI `widgets/{review_queue,integration_screen}.py`, `integration_text.py`; demo `dev/demos/P1-I7.sh` |
| Correspondence (M10: items, threads, response clocks, parties, clauses, the General and Document-control domains, email in; Technical/RFI and Commercial items with escalation and the evidence trail; `tl corr`, `tl rfi`, `tl comm`, `tl evidence`, TUI `F12` and `Ctrl+G`; ADR-0016, ADR-0019; runbook `docs/runbooks/correspondence.md`) | `packages/tl-modules/correspondence/`, `schema/modules/correspondence/`, `schema/fixtures/correspondence/`, `schema/fixtures/calendars/`, `docs/modules/correspondence/`; CLI `packages/tl-cli/src/tl_cli/corr*.py`, `rfi.py`, `comm.py`, `evidence.py`; API `routes/correspondence.py`; MCP `correspondence_tools.py`; TUI `widgets/correspondence_screen.py`, `widgets/domain_screen.py` |
| Schema registry and workbench (packages, adoption pins, waivers, conformance dashboard, export/import; `tl schema ...`, TUI `Ctrl+O`; runbook `docs/runbooks/schema-package-change.md`) | `packages/tl-modules/schemareg/`, `schema/modules/schemareg/`; classify `packages/tl-schema/src/tl_schema/classify*.py`; CLI `packages/tl-cli/src/tl_cli/schema*.py`; TUI `widgets/schema_screen.py`, `widgets/schema_review_screen.py` |
| Requisitions and work orders (M9: raise, edit, approve, reject, cancel, the work order lifecycle, the propose tool; `tl req`, `tl wo`; runbook `docs/runbooks/requisitions.md`) | `packages/tl-modules/requisitions/`, `schema/modules/requisitions/`; CLI `packages/tl-cli/src/tl_cli/req.py`, `req_write.py`, `req_read.py`; fulfilment `packages/tl-modules/requisitions/src/tl_mod_requisitions/handlers/fulfil.py`; API `packages/tl-api/src/tl_api/routes/requisitions.py`; MCP `packages/tl-mcp/src/tl_mcp/requisition_tools.py`; TUI `packages/tl-tui/src/tl_tui/requisition_text.py`, `work_order_text.py`; demos `dev/demos/P2-I4.sh`, `dev/demos/P2-REQ1.sh` |
| Legacy loaders and lake marts (`LoadRun`, `tl load`; documents and schedule-history marts, `tl lake mart`; runbooks `docs/runbooks/legacy-load.md`, `lake-sync.md`) | `packages/tl-modules/legacy/`, `schema/modules/legacy/`, CLI `packages/tl-cli/src/tl_cli/load.py`, `lake.py`; marts `packages/tl-lake/` |
| Confidentiality enforcement (viewer, class filters, event and row filters) | `packages/tl-core/src/tl_core/confidentiality.py`; walking tests `packages/tl-api/tests/test_confidentiality_walk.py`, `packages/tl-mcp/tests/test_confidentiality_walk.py` |
| Punch list (quality: `quality.PunchItem`, P2-PUNCH; runbook `docs/runbooks/punch-list.md`) | `packages/tl-modules/quality/`, `schema/modules/quality/`, `docs/modules/quality/`; CLI `packages/tl-cli/src/tl_cli/punch.py punch_write.py punch_read.py`; API `routes/punch.py`; MCP `punch_tools.py`; TUI `punch_text.py widgets/punch_log.py`; demo `dev/demos/P2-PUNCH.sh`; generator `dev/seed/demo_project/quality.py` |
| Work packaging (awp: WBS, CWA, CWP, IWP, readiness, hold and waive rules, the weekly cycle, rules of credit and progress, KPI tiles, IWP work pack; runbooks `docs/runbooks/awp.md`, `iwp-readiness.md`, `weekly-cycle.md`, `rules-of-credit.md`, `iwp-pack.md`) | `packages/tl-modules/awp/`, `schema/modules/awp/`, `schema/fixtures/workflows/awp-weekly-plan.yaml`, `schema/fixtures/packages/co.acme.awp@1.1.0.yaml`; CLI `packages/tl-cli/src/tl_cli/awp_week.py` (`tl awp week`), `awp_roc.py` (`tl awp roc`), `awp_progress.py` and `awp_pack.py` (`tl awp iwp progress`, `iwp pack`), `awp_export.py`; API `packages/tl-api/src/tl_api/routes/awp.py`; MCP `packages/tl-mcp/src/tl_mcp/iwp_tools.py` (`propose_progress`, `propose_week_commitment`), `awp_week_tools.py`; TUI `widgets/weekly_screen.py` (weekly cycle), `landing.py`; demo `dev/demos/P2-I5.sh` |
| Scaffold (P2-I4B: requests to scaffolds, lifecycle, inspections, green tag, `scaffold_tagged` and `labour_requested` readiness checks, due list, export; toolcrib screen; runbook `docs/runbooks/scaffold.md`) | `packages/tl-modules/scaffold/`, `schema/modules/scaffold/`, `docs/modules/scaffold/`; API `packages/tl-api/src/tl_api/routes/scaffold.py`, client `client/scaffold.py`; TUI scaffold register and record screens, toolcrib screen (`F2`, `F3`, `Ctrl+R`); demo `dev/demos/P2-I4.sh` clauses 5 to 7, driver `dev/demos/p2_i4b_demo.py`; seed `dev/seed/demo_project/scaffold.py`; tour shots 13 to 15 in `dev/tour/phase2.py` |
| Docs and memory rules | `.claude/skills/throughline-docs/SKILL.md` |
| Retried writes: `Idempotency-Key` header or body field, replay, mismatch, in-progress, retention (`tl_core.services.idempotency`; P2-X1; runbook `docs/runbooks/api-retries.md`; reference `docs/reference/api-compat.md`; demo `dev/demos/P2-X1.sh`) | `packages/tl-core/src/tl_core/services/idempotency.py`, `schema/core/idempotency.yaml`; API `packages/tl-api/src/tl_api/commands.py`, `errors.py`; MCP `packages/tl-mcp/src/tl_mcp/write_tools.py` |
| OpenAPI compatibility gate (`tl_api.openapi --compat` in `just check`, `--baseline` as a release step; runbook `docs/runbooks/api-retries.md`; reference `docs/reference/api-compat.md`) | `packages/tl-api/src/tl_api/openapi.py`, `docs/reference/openapi.baseline.json`, `packages/tl-api/tests/test_openapi_baseline.py` |
| Agent stop and queue cap (P2-X2: `tl agent stop|resume|stopped`, `Agent.Stopped`/`Agent.Resumed`, held proposals, filing check on explicit grants, `ai.agents.max_pending_per_project`; runbook `docs/runbooks/accounts-and-access.md`; demo `dev/demos/P2-X2.sh`) | `packages/tl-core/src/tl_core/services/agent_stop.py`, `agent_scope.py`, `proposals.py`; CLI `packages/tl-cli/src/tl_cli/agent_stop.py`; API `routes/admin.py`; TUI `widgets/admin_screen.py` |
| Module hooks and the new-module guide: `ModuleSpec` hooks `commands`, `read_routers`, `tools`, `cli_groups` and `pset_guards` (lazy refs; ADR-0029; `tl new module`; runbook `docs/runbooks/new-module.md`; demo `dev/demos/P2-X4.sh`) | paths: core `packages/tl-core/src/tl_core/modules.py`; API `packages/tl-api/src/tl_api/commands.py`; MCP `packages/tl-mcp/src/tl_mcp/server.py`; CLI `packages/tl-cli/src/tl_cli/main.py`; scaffold `packages/tl-cli/src/tl_cli/scaffold/` |
| Worked module fixture `ext_demo` (never installed; loaded with `use_modules`; `tests/ext_demo/README.md`) | `tests/ext_demo/`; tests `tests/services/test_ext_demo_conformance.py`, `packages/tl-api/tests/test_ext_demo_api.py`, `packages/tl-mcp/tests/test_ext_demo_mcp.py` |
| Inspections and checklists (P2-INSP: `quality.Inspection`, `quality.Checklist`, plan, schedule, record, verify, reinspect, cancel; checklist create, edit, publish, revise, retire; readiness `inspections_planned`; runbook `docs/runbooks/inspections.md`; reference `docs/reference/inspections.md`; demo `dev/demos/P2-INSP.sh`; generator section `dev/seed/demo_project/quality.py`) | `packages/tl-modules/quality/` (`insp_rules.py`, `insp_views.py`, `checks.py`, `scan_card.py`, `handlers/inspection.py`, `handlers/checklist.py`), `schema/modules/quality/{inspection,checklist}.yaml`; CLI `packages/tl-cli/src/tl_cli/insp*.py checklist*.py`; API `packages/tl-api/src/tl_api/routes/insp.py`; MCP `packages/tl-mcp/src/tl_mcp/insp_tools.py`; TUI `packages/tl-tui/src/tl_tui/inspection_text.py widgets/inspection_log.py` |
| QR scan codes at the workface (module `qr`: `qr.view`, `qr.issue`, `qr.revoke`; hash-only codes; `api.public_base_url`; P2-QR, ADR-0030; runbook `docs/runbooks/qr-labels.md`) | module package `packages/tl-modules/qr/` (`tl_mod_qr`); schema `schema/modules/qr/`; contract `packages/tl-core/src/tl_core/qr/`; CLI `packages/tl-modules/qr/src/tl_mod_qr/cli.py`; API `packages/tl-modules/qr/src/tl_mod_qr/routes.py`; web `packages/tl-web/src/tl_web/pages/scan.py`, `packages/tl-web/src/tl_web/scan_limit.py`; demo `dev/demos/P2-QR.sh` |
| Certified schedules (P2-SCH2: `schedule.Certification` and `CertifyScheduleSnapshot`, the read routes and paging, four MCP tools open to agents that hold `schedule.view` (Q9), certifying never, `tl certified`; `schedule.certify` and `schedule.view`) | module files `packages/tl-modules/schedule/src/tl_mod_schedule/certified*.py`, `routes_certified*.py`, `handlers/certify.py`; schema `schema/modules/schedule/certification.yaml`; CLI `packages/tl-modules/schedule/src/tl_mod_schedule/certified_cli.py`; reference `docs/reference/certified-schedules.md`; runbook `docs/runbooks/certified-schedules.md`; demo `dev/demos/P2-SCH2.sh` |
| Places of a record and the viewer open (P2-MOD2: locators, `GET /records/{id}/locations`, `viewer/open`, the signed bytes route, the xref guard; ADR-0023, ADR-0033; runbook `docs/runbooks/viewer-locations.md`; reference `docs/reference/locators.md`; demo `dev/demos/P2-MOD2.sh`) | `packages/tl-core/src/tl_core/locators/`, `packages/tl-modules/models/src/tl_mod_models/` (`xref_locator.py`, `locations.py`, `xref_guard.py`, `resolve.py`, `packet.py`); API `packages/tl-api/src/tl_api/routes/locations.py`, `routes/viewer_bytes.py`; web `packages/tl-web/src/tl_web/viewer_open.py`; token `packages/tl-core/src/tl_core/viewer/bytes_token.py` |
| Create a record from a model fragment and the reverse read (P2-MOD3: `models.CreateFromFragment` and `AttachView`, word `models.annotate`, prefill from readable rows, the snapshot on the Viewpoint, `GET /projects/{project}/locations/records`, the web create and attach-view routes, MCP `propose_create_from_fragment`, the `handOver` hook; ADR-0033 decisions 3 and 9; runbook `docs/runbooks/viewer-locations.md`; demo `dev/demos/P2-MOD3.sh`) | `packages/tl-modules/models/src/tl_mod_models/` (`create_from_fragment.py`, `snapshot_attach.py`, `prefill.py`, `referrers.py`, `tools.py`); web `packages/tl-web/src/tl_web/create.py`, `attach_view.py`, `viewer_open.py`, `static/handover.js`; API `packages/tl-api/src/tl_api/routes/locations.py`, `preview/snapshot.py`; demo drivers `dev/demos/p2_mod3_demo.py`, `p2_mod3_views.py` |
| Route and assignment (modules `route` and `assign`, P2-RT1: `route.Traveler` and `assign.Assignment`, the route `concrete-pour` v1 in a schema package, six route and five assign commands, two-word confirm, credit to the IWP's earned percent; read routes, web pages, `tl traveler`, `tl assign`, the traveler QR card; ADR-0040; demo `dev/demos/P2-RT1.sh`) | `packages/tl-modules/route/`, `packages/tl-modules/assign/`, `schema/modules/route/`, `schema/modules/assign/`; API `packages/tl-api/src/tl_api/routes/route.py`, `assign.py`; web `packages/tl-web/src/tl_web/pages/{travelers,steps,assignments,assignment_acts,assignment_confirm}.py`; demo drivers `dev/demos/p2_rt1_demo.py`, `p2_rt1_demo_b.py`, `p2_rt1_demo_c.py`, `p2_rt1_world.py` |
