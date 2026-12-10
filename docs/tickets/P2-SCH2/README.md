# P2-SCH2 — Certified schedules and a simple read API for downstream reporting

Status: review (C3 reached: every item merged; C4 whole-suite gate, gate-pg and the merge to `p2/vp2` are the orchestrator's). 2 pieces,
10 tickets (T06b added in r6): under the 10-ticket line at planning, so no plan check. Board: `STATE.md`. Report: `docs/reports/P2-SCH2.md`.
Sources: owner direction 2026-12-10 ("give the XERs a simplified API out with our DB for current (and past) certified
schedules; useful for downstream reporting"), `docs/build-spec/roadmap-2026-12-10.md` row 1 and Open S1 to S3, ADR-0034
(no legacy, no migration: every shape below is final), ADR-0015 (the schedule module), ADR-0029 (module hooks).
Branch `p2/sch` from `p2/vp2` @1a62d0ee. Worktree `/home/user/wt/p2-sch`. Piece branches `p2/sch-s<n>-<slug>`, ticket
branches `p2/sch-t<nn>-<slug>`, their worktrees `/home/user/wt/sch/<id>`.

## Objective
A document controller certifies a published XER snapshot: who, when, a note, and a kind word from the project's list
(baseline, update, recovery by default). Certification is one act by one holder of `schedule.certify`, and it is
immutable: a later certification of the same kind supersedes it and the old one stays readable. Anyone holding
`schedule.view` reads the certified schedules through flat, stable routes: the current ones, the past ones, and the one
in force on a given day, with their activities and relationships as JSON or CSV, paged so that no page ever cuts rows
silently. The same reads exist as an MCP tool set and a `tl certified` CLI group. Everything is declared on the
`ModuleSpec` hooks (P2-X4): no `tl-api`, `tl-mcp` or `tl-cli` source file is edited. Out of scope: resource and cost
loading, reporting periods (S3), approval chains (S1), a graphical display, any migration.

## Shape (decisions D1 to D9 in STATE)
- Record `schedule.Certification`, key `MAIN#C2` (the second certification of schedule MAIN), table
  `cur_schedule_certification`. Facts: schedule, snapshot number, kind, note, certified by, certified at, and copies of
  the snapshot's data date, source file hash and typed-rows hash. No state, no update path. **Current** is derived: the
  highest number of its (schedule, kind); every other one is **past** and says which number superseded it.
- Command `CertifyScheduleSnapshot` (snapshot id, kind, optional note). Access word `schedule.certify` (table word
  `controller`, held by the schedule superuser, which the document controller derives). Not proposable, never an agent.
- Setting `schedule.certification_kinds` (list; platform, company, project). Read word `schedule.view` (table word `read`).
- A published (Published or Superseded) snapshot only. A snapshot may hold several kinds at once; certifying it again
  for a kind it already holds as current is refused.
- "On a date" is the day the certification was made (UTC, the end of that day), not the data date.

## Read API (declared in the module package, JSON unless `format=csv`)
All under `/projects/{project}`. Every route: `guard("schedule.certified.read")` (an action on no agent list, as `qr.read` is, so
an agent token is refused before any lookup), then the word `schedule.view` on the project, before any read. A missing, other-project, unknown or hidden item is one 404 with one fixed text.
| Route | Answers |
|---|---|
| `GET /certified-schedules?schedule=&kind=&status=current\|past\|all&as_of=YYYY-MM-DD&limit&offset` | Header rows. `status` defaults to `current`; `as_of` returns what was in force that day for each (schedule, kind) and ignores `status` |
| `GET /certified-schedules/{schedule}/{number}` | One header: kind, status, superseded_by, certified_by, certified_at, note, snapshot number, data date, source name and SHA-256, typed-rows SHA-256, counts, the two table paths |
| `GET /certified-schedules/{schedule}/{number}/activities?format=&limit&offset` | Flat activities, file order |
| `GET /certified-schedules/{schedule}/{number}/relationships?format=&limit&offset` | Flat relationships, file order |
Paging: default 1000 rows, at most 5000 (a larger `limit` is refused with 422, never clamped). JSON pages carry `total`,
`offset`, `limit`, `next_offset` (null on the last page). CSV pages carry the same facts as headers `X-Total-Count`,
`X-Offset`, `X-Row-Count`, `X-Next-Offset` (empty on the last page), and a header row each page. A certification never
changes, so offsets are stable between calls.
Activity columns: `activity_id, name, wbs_id, wbs_path, calendar_id, calendar_name, status, target_start, target_finish,
early_start, early_finish, actual_start, actual_finish, percent_complete, remaining_duration_days, total_float_days,
critical`. Days are hours divided by the activity's own calendar day (8 when unknown), two decimals, as the comparison does.
Relationship columns: `pred_activity_id, succ_activity_id, relationship_type, lag_hours` (P6 stores lag in hours on a
lag calendar the file does not name, so it is not converted).

## Demo (`dev/demos/P2-SCH2.sh`, `just demo P2-SCH2`, both adapters)
1. Three XER snapshots built and published. A person without `schedule.certify` is refused; the document controller
   certifies snapshot 1 as `baseline` (C1), snapshot 2 as `update` (C2). Refused: a Valid unpublished snapshot, a kind not
   in the list, the same snapshot and kind again.
2. Certify snapshot 3 as `update` (C3). `status=current` lists C1 and C3; `status=all` lists C1, C2, C3 with C2 `past`,
   `superseded_by` 3. The certification of C2 is byte-identical before and after (header and activities).
3. As of a day between C2 and C3 the list holds C2 for `update`; as of a day before C1 it is empty, not an error.
4. Activities, JSON: walk every page by `next_offset`; each row appears once and the count equals `total`, which equals the
   header's `activity_count`. The same walk as CSV gives the same rows. `limit=5001` is a 422.
5. Relationships likewise. A CSV text cell that starts with `=` comes out with a leading apostrophe.
6. Twin world: no word, other project, unknown schedule, unknown number: the unknown ones answer byte-identical 404;
   no word is the one 403; an agent token is refused before any lookup.
7. `tl certified ls|show|activities|relationships --format csv` rows equal the routes' rows; `tl certified certify` is the
   command.
8. The four MCP tools are registered; an agent is refused on each (closed, not opened: Q9, D23); the reporting reader (an ordinary
   account holding `schedule.view`) reads the same rows through the routes.

## Checkpoints
C1 S1 merged (schema, setting, words; APPROVALS). C2 S2 merged (command, rules, hooks, stubs). C3 every ticket merged or
abandoned. C4 whole-suite gate, `gate-pg` on the touched directories, demo on both adapters, security review closed.

## Items
Tier B = builder piece; H = implementer ticket. Sec = a row for the security review. Rev = review tier.
| ID | Title | Tier | Depends | Sec | Rev | Wave | Status |
|---|---|---|---|---|---|---|---|
| S1 | Certification schema, event, projector, setting `schedule.certification_kinds`, words `schedule.view` and `schedule.certify`, registry reads | B | `p2/sch` | yes | full | 1 | mrg |
| T02 | `certified_csv.py`: column tuples and the CSV writer with the injection guard | H | - | yes | full | 1 | mrg |
| S2 | `CertifyScheduleSnapshot` and its rules, `certified_rules.py` (current, past, in force on a day), `ScheduleWorld.certify`, hook refs with stub routers, tool registrar and CLI group, dependencies and lock | B | S1 | yes | full | 2 | mrg |
| T01 | `certified.py`: view models and the four reads (list, header, activities page, relationships page) | H | S2, T02 | yes | full | 3 | mrg |
| T03 | Routes `routes_certified.py`: list and header | H | T01 | yes | full | 4 | mrg |
| T04 | Routes `routes_certified_tables.py`: activities and relationships, JSON and CSV with the paging headers | H | T01 | yes | full | 4 | mrg |
| T06 | CLI group `tl certified` (reads and `certify`) | H | T01 | - | full | 4 | mrg |
| T05 | MCP tools (four reads), registered; agents stay closed (D23) | H | T01 | yes | full | 5 | mrg |
| T06b | `tl certified ls` takes `--limit` and `--offset` and ends a partial page with a footer (D22) | H | T06 | - | full | 5 | mrg |
| T07 | Walking test as five readers over the routes | H | T03, T04 | yes | full | 5 | mrg |
| T08 | Demo script and driver | H | T04, T06 | - | full | 5 | mrg |
| T09 | Docs: reference page, runbook, module README and AGENTS, spec page, root `AGENTS.md` row | H | T08 | - | lite | 6 | mrg |

### Follow-up slice (not scheduled; needs its own plan round and plan check)
The display tail, `roadmap-2026-11-07.md` row 5 (P2-SCHED, wave 4: 3 pieces and 8 tickets): a text Gantt in the terminal
(W4-1), comments on the schedule as the existing record threads (W4-2), the readiness overlay. It would double this plan,
so it is planned after C3 as P2-SCH3. The graphical Gantt waits for the web increment.

## Waves (workflows of at most 3 items; two heavy runs at once)
W1 S1 + workflow {T02} (disjoint: schema and registry, one new file). W2 S2. W3 T01. W4 workflow {T03, T04, T06}: the
route tickets both regenerate `route_order.txt` and `openapi.json`; the second to merge regenerates them (code 131).
W5 workflow {T05, T07, T08} and T06b. W6 T09. Then DONE.

## Approvals (APPROVALS lines before merge; the orchestrator never self-approves)
- S1: schema `schema/modules/schedule/{certification,events,module}.yaml` (additive), setting `schedule.certification_kinds`,
  words `schedule.view` and `schedule.certify`, the event compatibility baseline (additive, `just compat-update`).
- S2: dependency lines `fastapi`, `mcp`, `typer` in `tl-mod-schedule` (as `tl-mod-qr` does) and `uv.lock`; a new
  controller-gated command.
- None for the MCP tools: `CERTIFIED_MCP_ACTIONS` is NOT added to `packages/tl-mcp/src/tl_mcp/identity.py` (orchestrator ruling r6,
  D23; the owner's default of Q3 and Q9). Adding it later is an owner decision and a one-line orchestrator edit.

## Security rows (for the wave review)
S1 insert-only projector, no update path, unique (schedule, number); S2 access word at the door, kind only from the
setting, snapshot of another project refused as not found, actor never an input, cap per schedule; T02 spreadsheet
injection in CSV text cells; T03 to T05 word before read, one 404, bounds on `limit` and `offset`, agents refused;
T07 five readers.

## Risks and escalation triggers
- `tl-mod-schedule` imports `tl_api` (routes) while `tl-api` depends on it (as the QR module does). The module does not
  declare `tl-api`. A cycle found by the layering tests is an escalation, not a workaround.
- The `commands` hook rows of this module are `ApiCommand` rows with the Literal coarse words; a fine word needs a row
  type that carries a text word (as `QrCommand`). S2 changes the row type without changing the six existing commands'
  access or tests. Any drift in those six is an escalation.
- No new error class: not-found and refusals raise the module's existing classes, so no `tl_api/errors.py` row (D9).
- Event or OpenAPI gates failing on something other than the additive change go to the orchestrator (ADR-0034).
- Restore: a certification whose snapshot's typed rows are not yet reconciled answers with the existing "rows missing"
  error (503 `schedule_unavailable`), never an empty page.

## Questions to the owner (plain words; each has a default that is already applied)
1. Does "the certified schedule on 2026-03-01" mean the one certified by that day (default), or the one whose data date is
   latest on or before that day?
2. May a mistaken certification be withdrawn (default: no; certify again and the new one supersedes it)?
3. How does the reporting tool sign in (default: a service account with a viewer role on the project; agent tokens stay
   closed)?
4. Is the activity field list enough (default: the 17 columns above; no late dates, free float, constraints, codes or user
   fields)?
5. Is the display tail (text Gantt, comments) wanted next, after C3 (default: yes, as P2-SCH3 with its own plan check)?
6. Should agent tokens ever read the certified schedules (default: no; agents stay closed, the four MCP tools exist but no agent
   can reach them, and downstream reporting signs in through a service account with a viewer role; STATE Q9)?

## Blocked / Decision
(none yet)
