# Report P2-SCH2: certified schedules and a simple read API

> Note 2026-12-11 (P2-AGENTREAD): ruling D23 (agent tokens closed to certified reads), the "closed to agents" lines and the open question Q9 below are history. The owner answered Q9: agents may read certified schedules and headers. `schedule.certified.read` and the four `CERTIFIED_MCP_ACTIONS` are now in the agent allow-lists, and each read still needs `schedule.view` on the project. Certifying stays refused to agents. See `docs/reports/P2-AGENTREAD/P2-AGENTREAD.md`.

Status: done (C4 2026-12-10). Branch `p2/sch` (pushed), from `p2/vp2` `1a62d0ee`, which is merged back in. 2 pieces and 10 tickets merged, none abandoned. Plan `docs/tickets/P2-SCH2/README.md`; board `docs/tickets/P2-SCH2/STATE.md`.

## Outcome
Objective met: yes. `just demo P2-SCH2` passed all 8 clauses on SQLite and Postgres at T08 and again at the DONE head. Fresh-clone run: not done.
- A document controller certifies a Published or Superseded XER snapshot with `CertifyScheduleSnapshot` (`tl certified certify`): kind from the project's list (baseline, update, recovery by default), note, who, when. It is immutable; a later one of the same kind supersedes it and the old one stays readable.
- Four views: certified list (current, past, all, or in force on a day), header, activities (17 columns), relationships (4 columns).
- Four routes under `/projects/{project}/certified-schedules`, JSON or CSV, paged (default 1000, max 5000, over is 422, never clamped). CSV text cells that start with `=`, `+`, `-`, `@`, tab or CR get a leading apostrophe.
- CLI group `tl certified` (`ls`, `show`, `activities`, `relationships`, `certify`; `ls` pages with `--limit`, `--offset` and a footer).
- Four MCP read tools, registered but closed to agents (D23).
- Reference page `docs/reference/certified-schedules.md`, runbook `docs/runbooks/certified-schedules.md`, module README and AGENTS, spec page, one root `AGENTS.md` row.
- No `tl-api`, `tl-mcp` or `tl-cli` source file was edited; everything is declared on the `ModuleSpec` hooks.

## Tickets
| ID | Outcome | Notes (review rounds are in each ticket report) |
|---|---|---|
| S1, S2 | merged | schema, setting, words, projector; command, rules, hook stubs, deps and lock; APPROVALS written for both |
| T02, T01 | merged | CSV writer with injection guard; `certified.py` views and reads |
| T03, T04, T06 | merged | routes list and header; routes tables; CLI group |
| T05, T06b | merged | MCP tools (agents closed); `ls` paging and footer (added r6, D22) |
| T07, T08, T09 | merged | five-readers walk; demo script and driver; docs |

## Gates
| Gate | Result |
|---|---|
| ticket gates | each ticket: `just check` exit 0 and its named `just gate` paths PASS (report per ticket); T01 12 sq and 23 pg |
| demo P2-SCH2 | T08: PASS both adapters, exit 0 |

whole-suite gate: PASS at the DONE head (76 parts, `gate: PASS`; first run found 9 failing tests, fixed by the FX branches below)
gate-pg on the touched directories (schedule tests, certified API, MCP and CLI tests, webhook parity): 560 passed, `gate: PASS`

## Deviations from plan (first)
- D26 (found by the DONE gate, supersedes D15): `Certification.Made` now carries `record_id`, as the webhook catalog requires. The handler creates the record, then appends the event on the same stream (the permits pattern). Reviewed, pass. The webhook scenario now also causes the Models events and `Certification.Made`.
- D27: the certify row carries no delegation meta (in-tree modules keep empty meta; a missing mark already means excluded); the mark moved to `tests/tools/delegation_marks.toml`. Agents stay refused.
- The P2-VP2 whole-suite gate never reached the `tests-*` parts, so the DONE gate here also fixed what P2-VP2 left (webhook scenario types, twin walk call counts, two settings snapshots). Pins fixed: agent-refusal count, walk path candidates, MCP tool decisions and two string bounds (`kind`, `as_of`).
- D14: `certified_at` is `iso_utc(event.effective_at)`, not recorded_at (equal in production; tests and the demo place days with effective time). One projector line in S2, no schema change.
- D15: `record_id` stays required in the schema and the payload omits it, as punch does; the 12-kind bound is enforced in the handler.
- D16: an unknown or other-project `schedule` filter is the one not-found error, not an empty list; status is derived in Python over an unpaged read (cap 500 a schedule).
- One 404 text, "no such certified schedule", for missing, other-project, unknown and hidden (D9).
- D23 (orchestrator ruling): `CERTIFIED_MCP_ACTIONS` is NOT added to `identity.py`. Agent tokens stay closed; reporting reads through an ordinary account holding `schedule.view`. T07 and T08 prove the refusal.
- D25: a company admin reads certified schedules by the platform rule (`effective_roles` step 2: an admin holds every module word). The ticket line "admin is not clearance" was withdrawn; the T07 test flipped to 200; no production change.
- T08 rulings: (1) clause 6 has no "no word" case, because every shipped role derives `schedule.view`; (2) clauses 1 to 3 certify in process with effective time, since `tl certified certify` has no such option; (3) clause 8 checks the authorizer's denial record, not the text `not allowed`.
- T01 commit `a095dd90d` carries a trailer that names the wrong model line; accepted, not rewritten (D18).
- T09: the first attempt was labelled BLOCKED in its report because a whole-suite gate was red on `p2/sch` for lack of the P2-VP2 triage fixes T25 to T32. Those are merged in (`3dac73f5b`); the label is corrected to done and the ticket gate is the single-file gate. A staged note said `tl schedule certified`; the group is `tl certified`.
- Also accepted: FineCommand row for the certify command (D17); `TypedRowsMissingError` is 409 `typed_rows_missing` (D1 of T04); `AGENT_MAY_NOT` gained `CertifyScheduleSnapshot` (D20).

## Security review (rows for the wave review)
| Row | Sev | Status | Finding |
|---|---|---|---|
| F1 | MD | open, owner | Agents can read certification headers (kind, note, hashes, data date) through `GET /events` and `/stream`; events are open to agents unless a type is confidential. Fix is to hide `Certification.Made` with the `confidential` hook, a core change. Not P2-SCH2 code. Decide with Q9 and Q9b |
| F2 | LO | accepted | generic reads give key and title only; `lake_query` already exposes silver activity tables (old); `tl certified` reads the DB with no word check, as `tl xer` does (needs a shell) |
| F3 | LO | accepted | agent 403 text differs from the person 403 text; nothing sensitive |
| F4 | LO | accepted | `number: int` unbounded on the table routes (404 anyway); the header route bounds it |
| F5 | LO | accepted | bounded slicing in Python |
| F6 | LO | accepted | `sim-*` back-dating is the platform rule |
| F7 | LO | accepted | a concurrent certify number clash is caught by the unique index; the response mapping is not checked |

## Open questions for the owner (defaults already applied)
- Q1: "certified on 2026-03-01" means the day certified (default), not the latest data date on or before it.
- Q2: a mistaken certification cannot be withdrawn (default); certify again.
- Q3 and Q9: how the reporting tool signs in (default: a service account with a viewer role) and whether agent tokens may ever read certified schedules (default no; adding `CERTIFIED_MCP_ACTIONS` is a one-line owner-approved edit).
- Q9b: whether to hide `Certification.Made` from the events feed for agents (F1).
- S3 (roadmap): "time period" as reporting period or resource and cost loading. Unanswered; neither is built, the API carries the data date.
- F1 and F2 of the field loop (roadmap): SMS provider and first loop. Not touched here.
- Q4 (17 columns enough) and Q5 (P2-SCH3 next) keep their defaults.

## Learnings
Appended to `docs/memory/LEARNINGS.md`: `L-P2-SCH2-1` to `L-P2-SCH2-4`. Declined: ticket-local notes that stay in their reports (MCP default harness allows every action, `just check` has no docs step).

## Docs
`docs/reference/certified-schedules.md`, `docs/runbooks/certified-schedules.md`, `packages/tl-modules/schedule/{README,AGENTS}.md`, `docs/modules/schedule/README.md`, root `AGENTS.md` (one row), `docs/reference/openapi.json` (additive). Generated pins moved by `just gen`.

## Follow-ups filed
- P2-SCH3 (display tail: text Gantt, comments, readiness overlay; `roadmap-2026-11-07.md` row 5): to be planned with its own plan check after the merge to `p2/vp2`.
- Owner decision on F1 (core `confidential` hook change).
