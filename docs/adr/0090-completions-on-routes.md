# ADR-0090 — Completions on routes: one system record, ITRs as tag traveler steps, certificates as signed steps with an attestation

Status: accepted (owner defaults, 2026-12-20)
Date: 2026-12-19
Deciders: completions design session (drafts); the owner decides (schema, route module interface, access words, link
vocabulary, confidentiality)
Brief sections: §9 M8, §12, §18.10, §24.4, §25.5; ADR-0040, ADR-0050, ADR-0051, ADR-0043, ADR-0019 d8, ADR-0016, ADR-0041

## Context
Roadmap row 8 (completions) was designed in `module-designs/systems-completion.md` v0.1 with six record types, each with
a hand-written state list (System, Subsystem, ITRTemplate, ITR, Certificate, HandoverDossier) and a readiness-engine
subject for certificates. Since then ADR-0040 made a Route the home of step lists, ADR-0050 and ADR-0051 put issues on
travelers with sign words, ready blockers and a subject registry, and ADR-0043 made the technical register a pack
engine. The owner wants the fastest module build (process v3) with confidentiality designed in and no new
`SUBJECT_LINKS` row where avoidable (about one row of hidden-statement headroom after ADR-0041 option A). The design is
`docs/build-spec/module-designs/completions.md`; the plan is `docs/tickets/P2-COMPLETIONS/README.md`.

## Decision
1. **One record type.** `completions.System` with `kind` `system` or `subsystem` (one level of parent), key the client's
   number (rule `external`, pattern-checked, never allocated), offline class `none`, events `System.Created`,
   `System.Edited`, `System.Voided`. There is no ITR, certificate, template or dossier record type.
2. **An ITR is a step of the tag's traveler.** Completions declares `engineering.Tag` in the route subject registry
   (ADR-0051 d1) with subtype field `class_code` and a pure `when` reader (`class_code`, `area`, `mnemonic`, `psets.*`),
   and declares `completions.System` with subtype field `kind`. Each declaration carries a class reader that returns
   the lowest class for both types (the route projector reads a traveler's class from its root through the registry;
   a traveler is never its own source, owner answer R18 of 2026-12-19). A module may declare a subject type it does not
   own; **each type has at most one declarer, and module loading refuses a second** (a core-interface rule the owner
   approves at G0). At most one live traveler per tag. The ITR check sheet
   is the step's `evidence` form by code and version; the doer records, another person confirms (ADR-0040 d23). The
   `sign` rule of ADR-0051 d3 is unchanged: ITR steps carry no sign word (a sign word owned by the declaring module
   would need an amendment of d3, not made here).
3. **A `completions` package section** beside the routes holds `phases` (key, label, the turnover step it feeds),
   `itr_steps` (route id to step key to phase) and `holds` (turnover step to the checks of design section 3.6). Publish
   refuses an ITR route step with no phase, a phase naming no turnover step, or an unknown hold check. The route format
   itself is unchanged (no `phase` key).
4. **Membership is a `belongs_to` link from member to subsystem with link source `module`**, a new value of the core
   `LinkSource` enum, written only by module commands. It is built once, by completions unit C1b (its single owner);
   the register's member link of ADR-0043 section 1.4 (`by_module techreg` in its design) uses the same value. The core `AddLink` refuses source `module`. A member belongs to at most one
   subsystem per scope. Slice 1 members are tags; register items are a later unit.
5. **Certificates are `sign` steps of a turnover traveler on the system** (route `subsystem-turnover`: `mc`, optional
   client hold, `rfc`, `rfsu`; route `system-handover`: `handover`; chosen by subtype `kind`), signed with
   `completions.cert.sign` or `completions.handover.sign` (module words of the subject's declaring and owning module,
   so ADR-0051 d3 holds as written). Prerequisites are one completions ready blocker (ADR-0051 d4) over the members'
   ITR steps by phase, open deficiency and punch issues whose subject is the system or a member (quality
   `open_issues` with a `belonging_to` join filter), subsystem stages (system level) and `test_packages` (`n_a` until
   built; `n_a` never blocks).
   A re-certification is `AddStep` and a new attempt; the earlier confirmed attempt reads as superseded.
6. **Attestation at confirm (route amendment).** The route module reads an entry point group of `Attestor`s per
   subject type: a pure read returning `{hash, counts}` for a step key it names, or nothing. `ConfirmStep` takes an
   optional `attest_hash`. For a step an attestor names, the hash is required; in the unit, after the ready blocker,
   the route recomputes it under the confirmer's viewer, refuses with a fixed text when it differs or when the
   confirmer cannot read every record of the support set (the coverage text), and stores `{hash, counts}` (at most
   2 KB, counts only) in a new optional field `Step.Confirmed.attest`. Travelers whose subject type has no attestor are
   unchanged, and the RT-1 route hashes and traveler fixtures stay byte-identical (pin test).
   **Fail closed:** a subject declaration marks its attested steps (completions: every `sign` step of a System
   traveler); when the attestor of such a step is missing from the group or raises, `ConfirmStep` refuses the step and
   writes nothing. The attestor runs on a read-only connection. A test covers both cases.
   **Evidence author is a doer:** the doer set of ADR-0040 d23 gains the author of every form submission named as
   evidence on the attempt, for every traveler (tighter; the RT-1 fixtures, where recorder and author are one person,
   do not change).
   The preview's hash and counts, and any later comparison with the stored attestation, are shown only to a reader
   whose clearance covers the support set, else `n/a`, so they are not an oracle.
7. **Certificate pages and dossiers are generated reads** of route, quality, forms and document data. The dossier
   export is a CLI bulk export under a new controller word `completions.dossier.export` with the ADR-0019 d8 rules
   (classes named, default `internal`, never `privileged`, the exporter's viewer, formula cells quoted), refused
   unless the exporter covers every record of the dossier; its index states the class limit and no count of what was
   left out. No HTTP or MCP route.
8. **Consumer request on P2-QUAL U1b.** `open_issues` accepts a join filter `belonging_to=(record id, link source)`:
   issues whose subject is that record or a record with an active `belongs_to` link of that source to it, in one join
   (no list of ids, which would break statement and variable caps on large subsystems). Issues raised on a tag
   traveler resolve their root to the tag (already the ADR-0050 rule). Before the punch fold only the `deficiency`
   type exists; `punch` counts from the fold on.
9. **Confidentiality: zero new `SUBJECT_LINKS` rows and zero new source parts.** A system and a tag name no subject and
   are at the lowest class; every completions chain is at most two hops (design section 6.1). Percents and certificate
   counts are shown only to a viewer whose clearance covers every member and counted issue, else `n/a` (the owner's
   R16 answer of 2026-12-19); signing and export use the coverage text.
10. **Internal acts.** `CreateSystem` creates the turnover traveler and `VoidSystem` voids it, as internal parts of the
   completions command checked against the completions word only (ADR-0051 d10 pattern). Route commands sent directly
   cannot create or void a traveler whose subject is a `completions.System`.
11. **Words and agents.** New words `completions.view` (read), `completions.system.edit` (user),
   `completions.cert.sign` (controller) in slice 1; `completions.system.void`, `completions.handover.sign`,
   `completions.dossier.export` (controller) in slice 2 with their commands. Every completions command is `delegation: excluded:reserved`; `CreateSystem` and `AssignMembers` are
   proposable (`propose_system`, `propose_members`); confirm, refuse, waive, add, void, sign and export never are.
   Reads are open to agent tokens at the lowest class.

## Amendments (accepted by the owner, 2026-12-30)
Where a line below differs from a decision above, the line below holds.
- **2:** `engineering.Tag` is declared as a traveler subject by engineering, its owner; a module declares only its own
  types. No class reader is declared: a type with no source reads as internal. `applies_to.subtype` of an
  `engineering.Tag` route is a tag class code; other types keep the lower case code. A replaced or deleted tag takes no
  traveler.
- **3, 5:** Slice 1 has no `completions` package section: ITR routes hold construction checks only and `mc` waits for
  every such traveler to be Complete. Phases arrive with the second certificate.
- **4:** No generic link command (accept, decline, re-pin, verify, flag, retract) acts on a link with source `module`;
  the administrator's repair commands (`AdminFlagLink`, `AdminRetractLink`) do, with a reason.
- **5:** In slice 1 a Complete turnover traveler is final: no act reopens or voids it.
- **6:** Slice 1 signs through `ConfirmStep` under the ready blocker, without attestation. The attestation is built
  before first site use. Evidence a confirmer cannot read refuses the confirm; a hidden check sheet refuses a waiver too.
- **8:** Completions reads open category A punch items and deficiencies through `open_category_a`; `open_issues` is not
  needed for it.
- **11:** `CreateSystem` and `AssignMembers` are `delegation: eligible`, because the kit offers a proposal tool only for
  such a command. No delegation policy acts on it today; it is settled again before one can accept a proposal.

## Consequences
- Contracts changed: new module `completions` (record type, table `cur_completions_system`, generated
  `cur_completions_itr_step`, three events); route subject registry gains two declarations; route `ConfirmStep` input
  `attest_hash`, event field `Step.Confirmed.attest`, entry point group for attestors; core `LinkSource` value `module`
  and the `AddLink` refusal; quality `open_issues` `belonging_to` join filter; package section `completions`.
- Supersedes the record and state lists of `systems-completion.md` v0.1 (that file keeps its users and screens).
- Tickets re-issued: none built. The register's member link (ADR-0043 1.4) should use link source `module` (relayed by
  the orchestrator).
- Slice 1 builds decisions 1 to 6 and 8 to 11 for the `mc` certificate; decision 7 (dossier), the RFC, RFSU and
  handover steps, `EditSystem` and `VoidSystem` are slice 2 (plan check F11, F13).
- Gates affected (owner, APPROVALS lines): schema merge of `completions`, of the route event field and of `LinkSource`;
  record type `completions.System`; numbering pattern for system keys; the six words; the route module interface
  (attestor group, fail-closed rule, evidence author in the doer set; core interface review, asked at G0); the
  one-declarer rule of decision 2; the `completions` section freeze; forms and checklist fixtures (schema
  label); MCP allow lines; security review of rows S1 to S7 (design 6.4).

## Alternatives considered
| Option | Why not |
|---|---|
| ITR as its own record type with a state list | Duplicates the doer rule, evidence, holds, attempts, history, web pages, QR card and text replies that steps have; ADR-0051 rejected two doors to one step |
| One traveler per ITR (several travelers per tag) | Breaks the one-live-traveler rule and the register's precedent; phases become routes and certificate holds would match by route lists |
| A `phase` key in the route format | A route format change (ADR-0040 d4) for one module's grouping; the package section carries it without touching the format |
| Certificate as a record with the readiness engine | A second state machine and a readiness subject; the turnover traveler already gives sign words, doer rule, holds and attempts |
| Snapshot recomputed from the ledger as of the confirm event | Needs an as-of read of every supporting table; a stored hash with counts is cheap and lets drift show on read |
| Membership as completions events naming member ids | The system's history would name hidden members' ids to every reader; links are filtered per viewer |
| Systems as confidentiality sources | A source part costs hidden-statement bytes (ADR-0041) for no current need |
