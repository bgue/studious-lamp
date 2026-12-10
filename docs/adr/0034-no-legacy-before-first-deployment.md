# ADR-0034 — No legacy and no migration before the first deployment

Status: accepted by the owner 2026-12-10 (the principle, in the owner's words: "no legacy is needed, this is not deployed").
The rules under Decision are the orchestrator's reading of that principle; the owner may strike or narrow any of them.
Date: 2026-12-10
Deciders: repository owner (decides); orchestrator (drafts the operating rules).
Brief sections: §25.5 (human gates), §29.6 (legacy loaders), §6.3 (schema layers).

## Context
Nothing built so far is deployed. No instance holds data anyone needs to keep: the databases are demo, seed, test and
tour databases that `just seed` rebuilds in minutes. Yet the build carries the cost of a live system: event-schema
and OpenAPI compatibility gates that refuse a non-additive change (P2-GUARD, P2-X1), rules that a change be additive,
"keep the old shape readable" decisions, and tickets that spend points on upcasting, backfills and dual paths. The
owner expects no deployment for months. Until then those costs buy nothing.

## Decision
Until the first deployment, the build carries no legacy and writes no migration. A deployment means any instance that
holds data the owner wants to keep, a pilot included. The owner says when that happens.

1. **No migration code.** No data migration, upcaster, backfill, dual read, dual write, deprecated alias, or branch
   for "rows written by an older version". A change to a schema, record shape, event payload, setting key, command
   or route is made once, in its final shape, and every demo, seed and test fixture is regenerated to match.
2. **Breaking changes are allowed.** An event-schema or OpenAPI change need not be additive. The compatibility gates
   (`tl_schema.compat --check`, `tl_api.openapi --compat`) stay in `just check` as detectors. When one fails on a
   change that is breaking on purpose, the orchestrator approves a baseline reset, records it in
   `docs/reports/APPROVALS.md`, and the author refreshes the baseline in the same commit. A ticket never refreshes a
   baseline on its own, and a failing gate is never silenced another way. A flag for the reset is built when it is
   first needed.
3. **Existing databases are disposable.** A dev, demo, seed or tour database that no longer matches the schema is
   deleted and rebuilt, not repaired. No runbook, report or ticket describes how to upgrade one.
4. **What does not relax.** Within one database the ledger stays append-only and hash-chained. Access rules,
   confidentiality, security reviews, the test gates, and the rules for what an agent may do are unchanged. A
   contract that an outside party already builds against stays versioned, because that party is a reader we do not
   control: today that is the viewer contract kit (`tl:1` fragment grammar, bridge version 1), frozen at the S2 merge.
5. **Legacy loaders are not extended.** The legacy-loader module (`tl-mod-legacy`, importing a spreadsheet or CSV
   export of an incumbent system) stays as built. No new loaders, no sync adapters against live legacy systems, no
   work whose point is to read an older system's data. The two DEFERRED rows for external-source links and hourly
   resync stay deferred.
6. **Tickets say so.** A ticket that would add a shim, an alias or an upgrade path stops and writes *Blocked*; the
   orchestrator decides. Reviewers flag any compatibility code as a finding.

The decision ends at the first deployment. Then this ADR is superseded by one that sets the baselines, makes the
compatibility gates strict again, and lists what an upgrade must keep readable.

## Consequences
- Contracts changed: none now. Event and API baselines may be reset by approval, as in decision 2.
- Tickets re-issued: none. P2-VP2 and later fixes take the simpler shape when a choice exists.
- Gates affected: none removed. The compatibility gates remain; their failure on an intended break goes to the
  orchestrator instead of forcing an additive redesign.
- Recorded risk: when deployment comes, the first schema becomes the one that must be kept. The superseding ADR is
  the moment to review the whole schema for the changes that were cheap to make early.
- `AGENTS.md` carries one rule that points here.

## Alternatives considered
| Option | Why not |
|---|---|
| Keep additive-only evolution as a discipline | It costs points and shapes designs around data that does not exist. The owner expects no deployment for months. |
| Remove the compatibility gates | They still catch an accidental break. Keeping them as detectors costs nothing and keeps the reset a conscious act. |
| Decide per ticket | Every ticket would ask the same question. One rule is cheaper. |
