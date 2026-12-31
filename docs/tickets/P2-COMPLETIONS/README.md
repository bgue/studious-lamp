# Increment plan — P2-COMPLETIONS Completions: systems, ITRs as traveler steps, certificates, dossiers

## Re-plan r5 (2026-12-31): slice 1b, before first site use
Base `p2/register` @01367ed51. Specs are the source; this section holds order, gates and slice 2.
| Id | What | Waits for | Demo clause |
|---|---|---|---|
| T5 | `tl report completions` | nothing | 9 |
| T6 | own check sheets: a runbook section, nothing to build (Q27) | nothing | 13 |
| S10 | withdraw a signed certificate (Q32) | Q44 | 10 |
| S11 | redo ITRs and hold on an ended sheet (Q38, Q41) | S10, Q45, Q46 | 11, 12 |
| S8 | confirm hook: a signature carries what it covers | P2-RT2A S7c merged, Q43 | none |
| S9 | frozen record on the certificate (Q19) | S8, Q42 | 9, 12 |
| T7, T8 | demo clauses 9 to 13; docs | S9, S10, S11, T5 | 9 to 13 |
Shared files: S8 and P2-RT2A S7c both change route `commands.py` and `errors.py` (S7c first). S11 and S8b both change
completions `handlers/members.py` (one line in S8b; second merger rebases). S8b's route `create.py` is touched by no piece
here. S8 and S10 change route handlers apart from each other; S9 and S11 both change `holds.py` or `sections.py`: one at
a time (S10, S11, then S8, S9).

Owner gates, all PENDING (none approved): G6 S8 core `TravelerSubject.attest`, `ConfirmStep`/`WaiveStep` `attest_hash`,
event field `attest`, traveler detail response field, baselines; G7 S9 certificate rows; G8 S10 command and API route
`WithdrawCertificate`, event `System.CertificateWithdrawn` (feed, webhook rows), workflow `route.traveler` v2; G9 S11
command and API route `RedoItrs`, a finished traveler may be voided by it; G10 T5 report (export of tag numbers).
No new access word, no new schema file, no API removal. ADR-0090 amendment lines for d5 (Complete is final no longer),
d6 (Q42, Q43) go with G6 and G8.

### Slice 2 outline (not planned yet)
1. Package section `completions`: phases per ITR step and holds per certificate step; publish checks.
2. ITRs of phases B and C (content from the company); travelers already made get them by reconfigure.
3. `mc` holds on phase A only; `rfc` then `rfsu` as further signed steps on the subsystem traveler; client acceptance.
4. Handover of a system once its subsystems reach RFSU; `EditSystem`, `VoidSystem`.
5. Dossier and controller export; burn-down; register items as members; punch `open_issues` if still wanted.
Blocked by: the walkdown check fails a signed step with no check sheet, so `rfc` needs a sheet or that check changed
(DEFERRED); finished travelers cannot take a new step (needs S10's reopen); B and C check sheets and the phase words come
from the owner; withdrawal must undo later certificates first (order rule); register members need the restricted-member
rule (a member the lowest reader cannot read holds, Q33); one blocker statement per check must stay flat at site size.

## Re-plan r1 (2026-12-29)
This section wins over everything below it. The text below is the 2026-12-19 plan, kept for its detail on slice 2.
ADR-0090 is accepted (2026-12-20) and design questions Q1 to Q18 stand on their defaults. Base: `p2/register` @245cdc7f8.
### What changed underneath the plan
| Built since | What it means here |
|---|---|
| Traveler subject registry, `applies_to.subtype`, ready blockers, `ordered`, sign words (P2-QUAL) | Certificates and their holds need no route change. A subject may only be declared by the module that owns the type, so engineering declares `engineering.Tag`, not completions. A second declarer is already refused. A traveler's class needs no reader of ours |
| Module kit (P2-KIT), detail sections (P2-REGISTER T05) | List, record page, export, CLI, API, terminal, web and MCP of a system are one declaration. Progress, holds and certificate are computed tables on the record page |
| Stored record subject (P2-HSQL) | A new `SUBJECT_LINKS` row no longer costs statement bytes. Headroom printed 18,640 of 20,000. We still add no row |
| Quality issues | `open_issues` and `itp_compliance` were not built. The punch list is still its own record. No read takes a set of subjects |
| Attestation (ADR-0090 d6) | Nothing is built. `traveler_version` exists only on quality's own issue acts and does not see changes in other records |
### Slice 1, the site demo
A subsystem, its tags, ITRs (construction checks) per tag class recorded and verified, a mechanical completion (MC)
certificate that cannot be signed until they are all complete and no category-A punch or deficiency is open, then signed.
The signature is the ordinary confirm of the turnover step, under the sign word `completions.cert.sign`.

Demo `just demo P2-COMPLETIONS`, both databases, project P200:
1. `co.acme.completions@1.0.0` published and adopted.
2. System `200` and subsystem `200-01` created; the turnover traveler exists. 13 tags assigned; a tag already in `200-02` is refused.
3. Generate: one traveler per pump, motor and valve; the vessel is listed with no ITR route; a second run creates nothing.
4. A technician records two pump ITRs with check sheets and may not confirm them; nor may the author of a check sheet that
   another person recorded. A lead refuses one and verifies one.
5. A category-A punch item on `200-01` and a category-A deficiency on a member tag. Recording the walkdown is refused
   (`this step waits for a linked record to be closed`); the subsystem page lists each thing that holds it.
6. All ITRs verified, both items closed: walkdown recorded; the recorder and a person without the sign word are refused;
   the commissioning manager signs.
7. The subsystem page shows who signed and when; a punch raised afterwards shows under "open now".
8. An agent proposes `200-03` and its members (r3: `200-02` is made in clause 2); it reads the systems register; it has no verify or sign tool.
The old clauses "hidden" and "report" leave the demo: every slice 1 input is at the lowest class; the report is slice 1b.
### Old units
| Old | Verdict | Now |
|---|---|---|
| C0 stub | drop | driver is one ticket (T2) after S4 |
| C1a spine | shrink | S2 (kit record, turnover traveler, words) |
| C1b membership | shrink | link source and refusal in S1; assign and remove in S3 |
| C2 section and ITRs | shrink | `GenerateItrs` in S3; the package section, phases and `cur_completions_itr_step` move to slice 2 |
| T-fix1 to T-fix3 | shrink | one ticket T1; turnover route and walkdown sheet ship in S2 |
| C3 views, C4b2 certificate, T-tui, T-web, T-surf, T-mcpr | drop | kit declaration plus computed tables (S4) |
| C4a route attestor | move | slice 1b, before first site use (only the evidence-author rule stays, in S1) |
| C4b1 holds and attestor | shrink | holds in S4; attestor to slice 1b |
| P-agents | drop | `propose_tool` and `agent_read` keys in S2 and S3 |
| t-report | move | slice 1b (ITR log across systems) |
| t-walk | drop | the kit conformance suite, plus one hold test in S4 |
| T-gen | drop | the demo driver makes its own system and members on seeded tags |
| T-drv1, T-drv2 | shrink | T2 |
| T-done | keep | T3 |
### Units and waves
| Id | Kind | What | Needs | Review | Lines (stop) |
|---|---|---|---|---|---|
| S1 | piece | link source `module` and its protection; `engineering.Tag` as subject; evidence author may not confirm | base | full | 150 |
| S2 | piece | module `completions` on the kit: `System`, `CreateSystem` with turnover traveler, words, package and walkdown sheet | base | full | 350 |
| T1 | ticket | ITR routes (construction checks) and check sheets for pump, motor, valve in the package file | S2 | lite | 0 (data) |
| S3 | piece | `AssignMembers`, `RemoveMembers`, `GenerateItrs` | S1, S2, T1 | full | 250 |
| S4a | piece | MC holds (ready blocker), `open_category_a` (split of S4, r3) | S3 | full | 260 |
| S4b | piece | the three tables on the subsystem page, the offered acts, the web evidence list | S4a | full | 170 |
| S5 | piece | `propose_system`, `propose_members` (clause 8) | S3 | full | 170 |
| T2 | ticket | demo script and driver, clauses 1 to 4, both databases | S3 | full | 0 (tests) |
| T4 | ticket | demo clauses 5 to 8, written after S4b and S5 | S4b, S5, T2 | full | 0 (tests) |
| T3 | ticket | runbook, module page, reference page, `AGENTS.md` row, DEFERRED rows | T4 | lite | 0 |

Waves: W1 S1 and S2 side by side. W2 T1, then S3. W3 S4a, S5 and T2 side by side, then S4b. W4 T4, T3, one security
review, full gate. Six pieces, four tickets, about six rounds. At most 3 heavy agents and 2 heavy test runs. Specs of W1: `S1-core-seams.md`,
`S2-module-spine.md`. No unit touches the model or drawing viewers, or needs register S7 (earned credit) or P2-RT2A.
**S3.** `AssignMembers(system, tags)` takes tag keys as text (so every surface has a form), writes one `belongs_to` link
per tag with source `module`, refuses the whole act for an unknown or hidden tag (the missing-record text), for a system
that is not a subsystem (`only a subsystem takes tags`) and for a tag already in one (`{tag} is already in subsystem
{key}`; a hand-made link in the way: `{tag} already has a link to this subsystem; retract it first`). `RemoveMembers`
retracts through the module door. `GenerateItrs` follows `techreg` `handlers/travelers.py`: needs the route create word,
picks the highest version of the adopted route whose `applies_to` is the tag's class, skips tags with a live traveler or
no route, at most 30 travelers a run (the database lock), a second run finishes the rest.
**S4.** Blocker on `completions.System`: holds `mc` when there is no member; when a member whose class has an adopted ITR
route has no Complete traveler; when no member at all has one; or when a category-A punch item (state Open or Cleared,
raised from the system or a member) or a category-A deficiency (Open, rooted at the system or a member) exists. All reads
go through the class filter at the lowest viewer: a traveler that is filtered out counts as not complete. `open_category_a`
lives in quality `views.py`, joins the member links (no id list) and takes a viewer. Tables on the record page: Tags
(tag, class, steps confirmed of all), Before mechanical completion (check, ok or blocked, count), Certificate (recorded
by, signed by, date, open now). Note: a restricted member could be dropped by the filter and not hold; slice 1 cannot
have one (tags only). Register items as members must revisit this before they are accepted. The Certificate table also says `changed since
signing`, with the tags added or removed after the signature (Q7), as slice 1 keeps no frozen count: the signature must never seem to
cover a tag it did not. A waiver of `mc` meets the same holds and needs the sign word; a test proves it. S2 made the walkdown
name its own subsystem or traveler. S4 also holds the confirm while the recorded walkdown has a failed answer (Q31).
### Later
**1b, before first site use:** the attestation of ADR-0090 d6, built inside completions plus one route field: preview with
counts and hash, refusal when it moved, stored counts, and a refusal of a bare confirm of a System sign step. And
`tl report completions` (one row per ITR step). **Slice 2:** package section and phases, B and C steps, RFC, RFSU,
handover, client acceptance, edit, void, dossier and export, burn-down, register items as members. B and C steps on travelers already made need `ReconfigureTraveler`, which is not built.
### ADR-0090 amendment lines, accepted by the owner and applied (2026-12-30)
- d2: "`engineering.Tag` is declared as a traveler subject by engineering, its owner; a module declares only its own
  types. No class reader is declared: a type with no source reads as internal."
- d4: "No generic link command (accept, decline, re-pin, verify, flag, retract) acts on a link with source `module`; the
  administrator's repair commands (`AdminFlagLink`, `AdminRetractLink`) do, with a reason."
- d3, d5: "Slice 1 has no `completions` package section: ITR routes hold construction checks only and MC waits for every
  such traveler to be Complete. Phases arrive with the second certificate."
- d6: "Slice 1 signs through `ConfirmStep` under the ready blocker, without attestation. The attestation is built before
  first site use. Evidence a confirmer cannot read refuses the confirm; a hidden check sheet refuses a waiver too."
- d2 (route format, S1): "`applies_to.subtype` of an `engineering.Tag` route is a tag class code; other types keep the lower
  case code. A replaced or deleted tag takes no traveler."
- d8: "Completions reads open category-A punch items and deficiencies through `open_category_a`; `open_issues` is not
  needed for it."
- d10: no change; S2 enforces it (`tl_mod_route.errors.OWNED_TRAVELER`). `VoidSystem` itself is slice 2.
- d11: "`CreateSystem` and `AssignMembers` are `delegation: eligible`, because the kit offers a proposal tool only for such a
  command. No delegation policy acts on it today; it is settled again before one can accept a proposal." (Q28)
- d5: "In slice 1 a Complete turnover traveler is final: no act reopens or voids it." (Q32)
### Owner gates (all PENDING; no agent approves one)
| Gate | Item | At |
|---|---|---|
| G1 | core link source `module` and the link refusal (schema, core); the confirm rule for evidence authors | S1 merge |
| G2 | schema `completions`, record type, three access words, module access files, new package, agent proposal tools | S2 merge |
| G3 | words of the screens and refusals; baselines (`just compat-update`, openapi) are the owner's | S3, S4 merges |
| G4 | the ADR lines above (accepted 2026-12-30) | with G1 |
| G5 | security review of the wave; `AGENTS.md` row | W4 |
### New owner questions (the build proceeds on the default; Q1 to Q18 stay)
| # | Plain question | Default |
|---|---|---|
| Q19 | May the first demo sign a certificate without keeping a frozen count of what it covered, if that is added before real site use? | yes |
| Q20 | May the first ITR sheets cover construction checks only, with pre-commissioning and commissioning added later? | yes |
| Q21 | Should a tag's membership of a subsystem be removable only through completions, never by the general "remove link" button? | yes |
| Q22 | May a tag whose class has no ITR (for example a vessel) be in a subsystem without holding its certificate? | yes, and it is listed |
### Found in built code (not fixed here)
1. `tl_mod_quality/traveler_subject.py` `_blockers` reads issue rows with no viewer filter, against the class-filter rule
   of `AGENTS.md`; its docstring argues it is safe. For the wave reviewer and the owner (register Q23 is the same kind).
2. `tl_mod_route/errors.py` `MSG_LINKED` says "a linked record"; for any other kind of hold the words mislead.
3. Route `handlers/confirm.py` does not count the author of an evidence form as a doer (accepted in ADR-0090 d6; S1).
4. The text below says ADR-0090 is proposed and U0 is unbuilt; both are out of date.

Status: planning (2026-12-19), not started; plan check answered (below). Process: `docs/build-spec/process-v3.md`
(demo first, units not tickets, stack do not wait, confidentiality test runs deferred).
Supervisor session: none yet; the orchestrator dispatches units from this plan.
Brief sections: §9 M8, §12, §16 Phase 4 exit, §18.10, §24.4
Branch: `p2/completions` (integration)
Design: `docs/build-spec/module-designs/completions.md` (v0.2). Contract: `docs/adr/0090-completions-on-routes.md`
(proposed; the build starts after the owner accepts it). Roadmap row 8.

## Objective
Slice 1: a project defines systems and subsystems, assigns tags to subsystems, generates the ITRs of each tag from the
route of its class, records and verifies them with the check sheet as evidence (the doer, including the check sheet's
author, never verifies), sees the MC prerequisites (ITRs of phase A, open category-A issues) as holds on the
subsystem's turnover step, signs the MC certificate with an attestation that is refused when the evidence moved since
the preview, and reads the certificate page. One record type, zero new `SUBJECT_LINKS` rows, zero new confidentiality
source parts; hidden records answer as missing on every surface. Slice 2 (before the Phase 4 exit): dossier and its
export, RFC, RFSU, handover, client acceptance, edit and void, burn-down, reconfigure, register members.

## Preconditions and start order
1. ADR-0090 accepted at G0, with the route interface items of G3 and the one-declarer rule asked in the same batch;
   design owner questions Q1 to Q18 answered or defaulted.
2. P2-QUAL U0 (subject registry, `applies_to.subtype`) on the base, or C0 and C1a stacked on its branch (at most two
   deep, process-v3 3a), for C1a to C3. P2-QUAL U2a (`sign` for module words, ready blockers) on the base for C4a.
   P2-QUAL U1b with the `belonging_to` join filter of ADR-0090 d8 (requested of QUAL U1b now) for C4b1. **The punch
   fold stage is not a precondition**: holds count category-A deficiencies; punch items count once the fold lands.
3. P2-REGISTER U1a (the depth lint) merged before C1a, which adds rows for `completions.System` and tag travelers; if
   it is late, C1a's lint rows move to ticket t-walk and C1a records a DEFERRED row.
4. The link source `module` (ADR-0090 d4) has one owner, C1b; the register consumes it (the orchestrator relays this
   to P2-REGISTER).
5. Headroom: none consumed (no row, no source part, restated after the owner's R18 answer in design 6.1). Every unit
   report still prints the `test_hidden_sql_size` spare.

## Branches and merge rules
Integration branch `p2/completions`, cut from trunk after P2-QUAL U0 merges (or stacked on `p2/qual-u0`). Unit
branches `p2/completions-<unit>` (for example `p2/completions-c1a-spine`), worktrees `/home/user/wt/comp-<unit>`
(prefixed ids, L-P2-MOD3-2). Builders push after each green step; only the orchestrator merges, `--no-ff`, after the
gate, the review and `dev/approval-class.sh`. The orchestrator resolves conflicts; a generated file is regenerated by
the later side (`just gen`), never hand-merged. Route files are edited by C4a only, in the place the RT-2a file-order
table gives it (`docs/tickets/P2-RT2A/README.md`: `confirm.py`, `module.py`, `names.py`, `commands.py` after RT-2a U1b;
`errors.py`, the new `attest.py` and the route event schema).

## Demo
`just demo P2-COMPLETIONS` runs `dev/demos/P2-COMPLETIONS.sh` on SQLite and Postgres over the full demo project P200.
The clause table, people and grants are design section 7; in short:

```
just demo P2-COMPLETIONS
#  1 publish      co.acme.completions@1.0.0 adopted; a step with no phase refused
#  2 systems      200 and 200-01 created; 13 tags assigned; a tag in 200-02 refused
#  3 generate     12 travelers, 36 ITR rows (A 16, B 16, C 4); Vessel listed "no ITR route"
#  4 ITR          hsato records two pump ITRs; hsato's confirm and the sheet author's confirm refused with MSG_DOER;
#                 jlee refuses one, verifies one
#  5 holds        category-A deficiency on 200-01; mc: itrs_phase_A blocked, issues_A_closed blocked,
#                 test_packages n_a (not blocking)
#  6 sign         lhartmann (doer) MSG_DOER; jlee word refusal; stale hash refused; rpatel signs; stage mc
#  7 certificate  cert show: counts, "no change"; a member removed: "changed since signing"
#  8 hidden       restricted check sheet and drawing as treyes: missing, n/a (SQLite, in process)
#  9 agents       propose_system and propose_members pending; MCP reads; no verify, sign, generate or export tool
# 10 report       tl report completions equals tl completions itr ls --all
```

At C1 (first checkpoint) the script and its driver stub exist with every clause written and run red (C0); each unit
turns its clauses green. Clauses run in process where possible; clause 8 runs on SQLite only, in process (the Postgres
confidentiality run waits for the pre-live checklist).

## Units, slice 1 (sizes in points, one point about one builder sitting; `p` piece, `t` cheap-tier ticket)
Pins column: the shared registries the unit moves (`ls`-checked in its gate, L-P2-RT1-2). Where the same registry is
moved by P2-QUAL, P2-REGISTER or RT-2a in the same week, the orchestrator names the merge order in STATE.md and the
later branch rebases and regenerates (F14).

| Unit | Kind | What | Needs | Clauses | Review | Pts | Pins moved | Owner-gate classes (approval matrix) |
|---|---|---|---|---|---|---|---|---|
| C0 stub | t | demo script, driver stub (10 clauses red), seed stub | none | all red | lite | 0.3 | durations-baseline row `mod-completions` | none expected (AUTO) |
| C1a spine | p | schema `completions` (record type, table, `System.Created`, feed row), words `completions.view`, `.system.edit`, `.cert.sign`, `ModuleSpec` and module files, registry declarations for `engineering.Tag` and `completions.System` (subtype, `when` reader, lowest-class class reader, attested steps), the one-declarer load check, internal turnover traveler, `CreateSystem`, all commands `excluded:reserved`, numbering pattern for system keys, depth-lint rows | QUAL U0 on base; register U1a (lint) | 2 (create) | full | 1.2 | access-words count, module-roles snapshot, `test_modules_offline`, proposable exclusions and delegation marks, agent command count, event catalog and `POLICY_EVENT_TYPES`, webhook scenario rows, generated type labels | schema; words; access (`names.py`, `module.py`, `roles.py`); permission-pin; dependency (new package); config if a package top-level `.toml` |
| C1b membership | p | core `LinkSource` value `module` and the `AddLink` refusal; `AssignMembers` (at most 500), `RemoveMembers`, one subsystem per member, the `AddLink` bypass test | C1a | 2 | full | 0.8 | link vocabulary pins, agent command count | schema (core links); core-product (tl-core link service) |
| C2 section and ITRs | p | `completions` section loader and publish checks, `GenerateItrs` (500 per run, remaining reported), generated `cur_completions_itr_step` with phase | C1a | 1, 3 | full | 1.2 | generated DDL and catalog | schema (section freeze, generated table) |
| T-fix1 | t | package `co.acme.completions@1.0.0` (section, three ITR routes, `subsystem-turnover` with `mc`), its conformance test, form `mc-walkdown` | C2 | 1 | lite | 0.2 | none | schema (fixtures under `schema/`) |
| T-fix2 | t | forms `itr-pump-a01`, `-a02`, `-b01`, `-c01` from the design's table | C2 | 3, 4 | lite | 0.2 | none | schema (fixtures) |
| T-fix3 | t | forms `itr-motor-a01`, `-b01`, `-b02`, `itr-valve-a01`, `-b01` | C2 | 3, 4 | lite | 0.2 | none | schema (fixtures) |
| C3 views | p | `views.py`: `systems`, `system`, `itrs`; hidden filter before every aggregate; the `n/a` rule | C2 | 3, 4 (CLI) | full | 1 | none | none expected (module source) |
| t-report | t | `report_rows` and `tl report completions` registration | C3 | 10 | full | 0.3 | report registry | none expected |
| t-walk | t | the walk world (restricted check sheet, restricted drawing) and clause 8 driver leg on SQLite in process; a NEW walk file | C3 | 8 | full | 0.3 | none | none expected (a new walk file is AUTO) |
| T-gen | t | generator section `completions` (systems 200 to 600, subsystems, members, partial ITR progress, one restricted sheet), seed `registry.py` ORDER | C2 | 2, 8 | full | 0.4 | seed ORDER | none expected |
| C4a attestor | p (route) | ADR-0090 d6: `Attestor` group read by `route` in a new `attest.py`, `attest_hash` on `ConfirmStep`, optional `Step.Confirmed.attest`, fail closed (missing or raising attestor refuses, read-only connection, no event; test), evidence author in the doer set (test), fixed texts; RT-1 route hashes and traveler fixtures unchanged (pin) | QUAL U2a on base; route file order | 4 (author refusal) | full | 1 | event-schema compat entry (additive), webhook scenario rows | schema (route event field); baseline; core-interface (owner review of the route interface, asked at G0) |
| C4b1 holds and attestor | p | the completions ready blocker (`itrs_phase_A`, `issues_A_closed` through `open_issues` `belonging_to`, `test_packages` `n_a` not blocking), the attestor over the support set, the coverage text | C2, C4a; QUAL U1b on base | 5, 6 | full | 1.2 | none | security (read-path confidentiality: rows S1, S4) |
| C4b2 certificate | p | `prerequisites` and `certificate` reads with `n/a` unless covered, the `stage` projection | C3, C4b1 | 6, 7, 8 | full | 0.8 | none | security (rows S3, S4) |
| T-tui | t | system tree and subsystem log, ITR log (`tui-layout` skill) | C3 | 2 to 5 (terminal) | full | 0.4 | TUI snapshots (new files only) | words (`tl_tui/completions_text.py`) |
| T-surf | t | surfaces from the module manifest when the generator is on the base (API read routes in the module package via `read_routers`, CLI read verbs via `cli_groups`, `WebReadClient` methods and mirror count, `NO_RECORD_TEXT`, `PAGE_MODULES`, `OLD_GROUPS`, webhook scenario rows); else split into T-api, T-cli, T-webc | C3, C4b2 | 4, 7, 10 | full | 0.5 to 1.2 | `PAGE_MODULES`, mirror count, `OLD_GROUPS`, `test_module_hooks_api` route set, twin walk counts | core-product only if a route lands in `tl-api` (keep it in the module package) |
| T-mcpr | t | MCP read tools `list_systems`, `get_system`, `list_itrs`, `get_certificate` (module `tools` hook) | C3 | 9 (reads) | full | 0.3 | MCP tool list | access (`tl_mcp/*_tools.py` if placed there; keep in the module package) |
| P-agents | p | `propose_system`, `propose_members`, `AGENT_MAY` rows for the reads, `MCP_ACTIONS` lines, the never-delegable walk rows | C1b, T-mcpr | 9 | full | 0.5 | `AGENT_MAY`, `MCP_ACTIONS`, proposable exclusions, agent command count | access; allow-list; permission-pin |
| T-web | t | subsystem list and detail; certificate page (printable); ITR record and verify link to the RT-1 traveler pages | T-surf | 4, 6 (web), 7 | full | 0.4 | `walk.py` marker block | words (tl_web text files) |
| T-drv1, T-drv2 | t | driver clauses 1 to 5 and 6 to 10 | C4b2, P-agents | all | full | 0.8 | none | none expected |
| T-done | t | runbook `docs/runbooks/completions.md`, module README and AGENTS rows, `AGENTS.md` "Where things go" row, reference page `docs/reference/completions.md`, DEFERRED rows (walk runs pre-live, `test_packages` `n_a`, punch count after the fold, slice 2) | all | none | lite | 0.2 | none | gates-and-rules (`AGENTS.md` row) |

Slice 1: 8 pieces (C1a, C1b, C2, C3, C4a, C4b1, C4b2, P-agents, each 0.5 to 1.2 points) and 14 tickets (T-surf may
become three): about 13 points nominal, 17 to 19 at RT-1's 1.4 overrun, about 9 rounds.
Slice 2 units: C5 dossier (1; clause 11), C8 turnover steps RFC, RFSU, handover, client acceptance, supersede, edit and
void (1.2; clauses 12 to 14), t-burn (0.3; clause 15), C6 reconfigure (0.5, after RT-2a U3b on trunk), C7 register
members (1, after P2-REGISTER on trunk).

## Waves (at most three heavy agents and two heavy test runs at once across P2-QUAL, P2-REGISTER, RT-2a and this plan)
Completions takes at most 2 heavy-agent slots and 1 heavy test run while those increments run; the orchestrator allots
slots per round in STATE.md (F12).

| Wave | Units | Starts when |
|---|---|---|
| W0 | owner reads ADR-0090, the G3 route interface items, the one-declarer rule and Q1 to Q18 (gate G0) | now |
| W1 | C0, C1a (stacked on `p2/qual-u0` if U0 is not merged) | G0; register U1a lint on base or the fallback of precondition 3 |
| W2 | C1b, C2; C4a when QUAL U2a is on the base and its route-file turn comes | C1a merged (checkpoint C1) |
| W3 | C3, C4b1 (needs QUAL U1b); T-fix1 to T-fix3, T-gen | C2 merged |
| W4 | C4b2; t-report, t-walk, T-tui, T-mcpr (one workflow, file-disjoint); P-agents | C3 and C4b1 merged. Checkpoint C2: whole suite detached (`just gate-bg`) once C1b, C2 and C4b1 registrations merge |
| W5 | T-surf, then T-web; T-drv1, T-drv2, then T-done; one security review over `<p2/completions base>..<head>` (rows S1 to S7) | C4b2 merged |

Critical path: (QUAL U0) C1a, C2, C4b1 (with C4a and QUAL U2a, U1b), C4b2, T-drv2, T-done. C3 runs beside C4b1 and is
off the path.
Merge order into `p2/completions`: C0, C1a, C1b, C2, T-fix1, T-fix2, T-fix3, C4a, C3, C4b1, T-gen, C4b2, t-report,
t-walk, T-tui, T-mcpr, P-agents, T-surf, T-web, T-drv1, T-drv2, T-done.

## Owner gates (approver: the owner; one APPROVALS line each naming the commit range; the orchestrator never approves them)
| Gate | Item | At |
|---|---|---|
| G0 | ADR-0090 acceptance; this design and plan (`docs/build-spec/*`, `docs/adr/*`, the RT-2a file-order row: gates-and-rules); the G3 route interface items asked now (attestor group, fail-closed rule, evidence author as doer, `Step.Confirmed.attest`); the one-declarer rule (ADR-0090 d2, core interface); Q1 to Q18 | before W1 |
| G1 | Schema merge of `completions` (record type `completions.System`, event, table); numbering pattern for system keys; three access words; module access files; the new package dependency entries; permission pins (PERMISSION DELTA pasted) | C1a merge |
| G1b | Core `LinkSource` value `module` and the `AddLink` refusal | C1b merge |
| G2 | Section freeze `completions` and the generated ITR step table; forms fixtures (schema label); package publish `co.acme.completions@1.0.0` | C2, T-fix1 to T-fix3 merges |
| G3 | The merge of the route interface and event field approved at G0 (confirming the diff matches); event-schema compat entry | C4a merge |
| G4 | Words files of the terminal and web texts | T-tui, T-web merges |
| G5 | MCP tools, `AGENT_MAY` rows, `MCP_ACTIONS` lines, propose tools | T-mcpr, P-agents merges |
| G6 | Security review rows S1 to S7 (design 6.4) over `<p2/completions base>..<head>`, first-parent | W5 |
| G7 | `AGENTS.md` row (gates-and-rules) | T-done merge |

Everything else is AUTO under `docs/build-spec/approval-matrix.md` (module source outside the access files, tests, new
walk files, demos, seed, tickets, reports, runbooks), logged with class and verdict. No spend, no migration, no money and
no contractual clock is involved. Owner items are asked in one batched question per checkpoint; dependents stack on the
unmerged branch, at most two deep.

## Security rows (one review at W5; walks written per unit, runs deferred to the pre-live checklist)
S1 to S7 with their units are in design section 6.4: S1 doer (incl. evidence author) and sign words; S2 agents never
reach acts; S3 hidden equals missing, counts after the filter, `n/a`, coverage text; S4 attestation (viewer, counts
only, fail closed, `n/a` to non-covering readers); S5 dossier export (slice 2); S6 membership only by `module` links;
S7 depth lint.

## Learnings to pass to each builder
L-P2-RT1-2, L-P2-MOD3-1, L-P2-VP2-1, L-P2-MOD2-1 (pins moved by a new module, command or event; name and `ls` them);
L-P2-RT1-3 (`feed_policy: none` rows in `POLICY_EVENT_TYPES`); L-P2-RT1-7 (evidence by stable `form_code`);
L-P2-RT1-1, L-P2-RT1-8, L-P2-MOD2-13 (long gates detached); L-P2-RT1-9 (no Postgres confidentiality run before
pre-live); L-P2-RT1-6 (docs tickets name test paths); L-P2-RT1-4 (walk.py marker blocks); L-P1-I6-6 (an event that names
no record makes a card nobody can hide); L-P2-MOD3-4 (copied text re-checked per reader: walkdown and check sheet
answers on the certificate); L-P1-I7A-15 (every new reader reads as a viewer); L-P2-MOD2-12 (MCP reads at the lowest
clearance); L-P1-UX-3 (pass `today`, never read the clock); L-P2-MOD3-3 (run every demo mode once before review);
L-P2-MOD3-2 (prefixed worktree ids).

## Risks and escalation triggers
- QUAL U1b lands without the `belonging_to` filter: C4b1 stops; the orchestrator relays the request (ADR-0090 d8), never
  an id list.
- C4a conflicts with another branch on a route file: stop; the RT-2a file-order table decides.
- The depth lint finds a completions chain over two hops: stop; a subject rule, never a deeper chain or a new row.
- Any need for a `SUBJECT_LINKS` row or a source part: stop and escalate (owner, ADR-0041 option C).
- List reads or the attestation over a 10^4-tag subsystem exceed the speed budget: the orchestrator decides between an
  index and splitting the support set by phase.
Full table in design section 9.

## Blocked / Decision
(filled during escalation)

## Plan check
4 PLANCHK docs/tickets/P2-COMPLETIONS/README.md | verdict GO AFTER FIXES (F1 to F5 before W1)
F1 HI W4/C4b: the punch stage (QUAL fold, 262 files) sits on the critical path; fix: C4b needs U1b only, clauses 5 and 6 use category-A `deficiency`, `punch` joins when the stage lands.
F2 HI C4a: the attestor fails open if its entry point is missing or raises; fix: refuse every System-subject sign step then, read-only connection, as RT-2a Sec-G, with a test.
F3 HI demo 4, 6: hsato (user) and lhartmann hold no confirm or sign word, so the refusals are word refusals, never the doer text; fix: give the doers both words, assert the doer text, name two recorded ITRs in clause 4.
F4 HI C1 seams: register holds `by_module techreg` link source and R18 (traveler class source, projector reads subject class); fix: one LinkSource owner (C1), a lowest-class subject reader for Tag and System, restate "zero source part" after R18, register U1a depth lint a named precondition.
F5 HI C4a/G3: confirm.py, module.py, names.py, commands.py, views.py are contended; fix: add C4a to the RT-2a file-order table, ask the owner for G3 at G0; list the d2 one-declarer rule (no gate names it).
F6 MD C4b sec: "since signing" and the preview hash run under the reader's viewer, so a non-covering reader sees "changed" (oracle); fix: `n/a` unless covered, in clause 9 and row C4.
F7 MD C1 sec: the doer set is `recorded_by` only; a check-sheet author who did not record can verify; fix: add the evidence submission's author to the refusal, row C1 test.
F8 MD seam: an `open_issues` `subjects` list of 10^4 ids breaks SQL variable and statement caps, and edits quality after U1b; fix: ask QUAL U1b to build a subsystem-join filter now.
F9 MD tiers: C1 (15 deliverables, 7 gate classes) and C4b (5 concerns) are too big; fix: C1a record and commands, C1b core `LinkSource` and `AssignMembers`; C4b1 holds and attestor beside C3, C4b2 certificate.
F10 MD tiers: `t` not piece: C3 `burn_down`, `report_rows`, walk world; T-mcp read tools. T-fix fails the 5-file test (13 sheets): 3 tickets from one table. T-mcp propose tools and `AGENT_MAY` rows stay `p`.
F11 MD scope: no clause needs `burn_down`, `EditSystem`, `VoidSystem`, the handover route and word, `rfc` or `rfsu` signing, client witness or the `client_cosign` checklists; fix: cut (about 0.8 pt) or add one assertion each.
F12 MD waves: no wave exceeds 3 alone, but slots are shared with QUAL, REGISTER, RT-2a; C3 leaves the critical path (C1, C2, C4b1, C4b2, C5, T-drv2); stack C0 and C1 schema on qual-u0 while HSQL-S1 runs.
F13 MD cost: about 17 to 19 pts (RT-1 ran 1.4x), about 10 rounds, 8 pieces after splits (target 5), 12 to 14 tickets; dearest C4b, C1, C3; or move C5 to slice 2 (one piece, one round less).
F14 MD pins: shared registries (`AGENT_MAY`, `MCP_ACTIONS`, `PAGE_MODULES`, `OLD_GROUPS`, seed ORDER, proposable exclusions, agent-command count) have no owner across four increments; fix: a pins line per unit, the orchestrator names the order.
F15 LO gates: security rows C6, C7 collide with units C6, C7; fix: rename S1 to S7 with a Units column. Also cap `GenerateItrs` (500 per run), state `n_a` does not block, run clause 9 on SQLite in process.
73 sound: ITR counts (12 travelers, 36 rows, A 16 B 16 C 4) check; chains of at most 2 hops and no new `SUBJECT_LINKS` row hold today; one record type; every gate names the owner; one security review over one range.
30

### Answers (2026-12-19)
- F1 fixed: the punch stage is off the path; C4b1 needs QUAL U1b only; holds count category-A `deficiency` (and
  `punch` once the fold lands, no completions change); clauses 5 and 6 use deficiencies (design 3.6, 7; ADR-0090 d5, d8).
- F2 fixed: attested steps are marked in the subject declaration; a missing or raising attestor refuses every
  System-subject sign step, read-only connection, no event; test in C4a (design 3.7, ADR-0090 d6, row S4).
- F3 fixed: the driver grants `hsato`, `jlee`, `lhartmann` and `rpatel` the confirm word (and `lhartmann`, `rpatel` the
  sign word), so doer refusals assert `MSG_DOER` verbatim; clause 4 names `200-P-1001/a-install` and `/a-align`
  (design 7).
- F4 fixed: C1b is the single owner of link source `module` (register consumes, relayed); the Tag and System
  declarations carry a lowest-class class reader; "zero source part" restated after R18 (design 6.1, ADR-0090 d2, d4);
  register U1a depth lint is precondition 3, with a fallback.
- F5 fixed: C4a added to the RT-2a file-order table (`docs/tickets/P2-RT2A/README.md`) after RT-2a U1b, new code in
  `attest.py`; the G3 items and the one-declarer rule are asked at G0 (ADR-0090 d2).
- F6 fixed: preview hash and counts, "Prerequisites at signing" and "Since signing" read `n/a` unless the reader covers
  the support set (design 3.7, 4.1, 6.2; clause 8; row S4).
- F7 fixed: the evidence submission's author joins the doer set for every traveler (ADR-0090 d6; design 3.3; clause 4;
  row S1; owner question Q18).
- F8 fixed: `open_issues` gets a `belonging_to=(record id, link source)` join filter requested of QUAL U1b now; no id
  list (ADR-0090 d8, design 3.6).
- F9 fixed: C1 split into C1a (record, commands, declarations) and C1b (core link source, membership); C4b split into
  C4b1 (holds, attestor) and C4b2 (prerequisites and certificate reads, stage).
- F10 fixed: `report_rows` (t-report), the walk world (t-walk) and the MCP read tools (T-mcpr) are tickets; propose
  tools and `AGENT_MAY` rows stay a piece (P-agents); T-fix split into T-fix1 to T-fix3, each at most 5 files.
- F11 fixed by cutting to slice 2: `burn_down`, `EditSystem`, `VoidSystem`, the handover route and word, RFC and RFSU
  signing, the client witness and `client_cosign` checklists (design 2.3, 2.4; owner question Q17). Slice 1 words: 3.
- F12 fixed: slot sharing stated (at most 2 agents, 1 test run); C3 off the critical path; C0 and C1a may stack on
  `p2/qual-u0`. HSQL-S1 (option A) is already in the tree (alias prefix `_c`), so nothing waits on it.
- F13 fixed: C5 dossier moved to slice 2; estimate restated (8 small pieces, 14 tickets, about 13 points nominal, 17 to
  19 with overrun, about 9 rounds). Eight pieces exceed the target of 5 in count, not in size (largest 1.2 points);
  waived as split on the check's own advice (F9).
- F14 fixed: a "Pins moved" column per unit; the orchestrator names the order across increments in STATE.md.
- F15 fixed: security rows renamed S1 to S7 with a Units column (design 6.4); `GenerateItrs` at most 500 travelers per
  run; `n_a` never blocks (design 3.6); clause 8 (hidden) runs on SQLite in process.
- Waived: none (F13's piece count noted above).
