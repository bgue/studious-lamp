# ADR-0043 — Technical register: one engine of items, discipline packs, items as their own confidentiality source

Status: proposed
Date: 2026-12-19
Deciders: design session for roadmap row 6 (drafts); the owner decides (schema, new record type, access words,
confidentiality, core interfaces of `route` and `awp`)
Brief sections: §9 M2, §9 M6, §9 M7, §12, §25.5; ADR-0016 (confidentiality), ADR-0029 (delegation), ADR-0034 (no
legacy before first deployment), ADR-0040 (Route, Step, Traveler, Assignment), ADR-0041 (statement headroom, proposed)

Number note: 0041 is on branch `p2/process-v3`; 0042 is left to the parallel quality design (`p2/des-quality`). If
either number is taken differently at merge, the orchestrator renumbers this file and ADR-0044.

## Context
Roadmap row 6 (owner, 2026-12-10, direction 2; renamed the technical register on 2026-12-19) asks for one engine of
uniquely identified technical items with a pack per discipline, so that a new discipline is a pack and not a module.
ADR-0040 made the Route the place of work steps, so a pack declares routes instead of state lists, and left the
item's identity, numbering, import and model mapping to this ADR. The Phase 3 piping and pressure-testing designs
(`module-designs/piping.md`, `pressure-testing.md`) each hand-write records and state lists. The hidden-record SQL
statement has about 347 bytes of headroom (ADR-0041), and each `SUBJECT_LINKS` row costs about 900. The design is
`docs/build-spec/module-designs/technical-register.md`; the build plan is `docs/tickets/P2-REGISTER/README.md`.

## Decision
Build one module `techreg` with one record type `techreg.Item`; a discipline is a pack (a schema package) that defines
item types, psets, numbering, import maps, credit, samples, model mapping and routes; an item has record status only
and its work is its Traveler; items are their own confidentiality source and add no subject row; progress reaches AWP
through the existing progress-source interface, with the scope item as the budget line.

1. **One record type, pack item types.** `techreg.Item` with an `item_type` value (`piping.weld`) and a `parent_id`.
   Why: no schema change, table, subject row or pin per item type; X5a type packages are not needed. Consequence:
   one table `cur_techreg_item`, record status `Active`, `Superseded`, `Void` only.
2. **A pack is a schema package.** New package section `register` (`item_types`, `import_maps`, `samples`) beside
   the existing `psets` and `routes` sections; published and adopted by the registry. A pack declares no command,
   word, state or code. Why: configuration reviewed like schema; in-flight items keep their pack version.
   Consequence: the section format is frozen at its merge (human gate), section by section as units use them.
3. **No discipline state lists.** A weld's progress is its traveler's step history (ADR-0040 d9, d10); line and iso
   status are roll-up counts over children (`cur_techreg_rollup`). Consequence: the `piping.md` and
   `pressure-testing.md` state lists are withdrawn as written.
4. **Items are a `ConfidentialSource`; zero new `SUBJECT_LINKS` rows.** Class column `class`, NULL = `internal`,
   copied from the parent at create and import, and set on a subtree by `SetItemClass` in one unit. Travelers,
   inspections, assignments, submissions and scan codes reach the item within two hops through rows that exist. A
   record raised from a register traveler or its inspection names the item or the traveler as its subject, never the
   inspection (a third hop would let the traveler govern). Why: the statement cap; one class per item is what a
   restricted iso needs. Consequence: one source part in the statement (size measured in U1); a depth test over every
   record type that can hang on an item.
5. **The route module gets a subject provider interface.** Per subject record type: `when` values, IWP of the subject,
   one-live-traveler check. `route` registers `awp.ScopeItem`; `techreg` registers `techreg.Item`. `applies_to` uses
   its `subtype` part for the item type. Consequence: core interface of `route` (owner gate, APPROVALS line).
6. **The AWP scope item is the budget line; register items are its population.** Each item of an IWP has a
   `belongs_to` link to one scope item; a register progress source claims that scope item with
   `sum(credit_qty x confirmed earned fraction) / sum(credit_qty)`. A scope item has route travelers on itself or
   register members, never both. Consequence: no change to the AWP engine; one registration in `spec()`.
7. **Tags stay in `engineering`.** An item type with `tag_family` names its tag (`tag_id`) and takes the tag number as
   its key; keys are checked by the standards edition's numbering patterns; lines are not tags by default.
8. **Seven access words** (`techreg.view`, `.item.create`, `.item.revise`, `.item.void`, `.item.classify`,
   `.import`, `.sample.select`); void and classify are `excluded:reserved` for delegation; the rest are proposable
   and accepted by a person. Reads are open to agents at the lowest class (owner question R6).
9. **The build waits on ADR-0041 HSQL-S1.** If the measured source part does not fit after option A, the register
   waits for option C.

## Consequences
- Contracts changed: new module `techreg`, record type `techreg.Item`, tables `cur_techreg_item`,
  `cur_techreg_sample`, `cur_techreg_rollup`; events `Item.Created`, `.Revised`, `.Superseded`, `.Voided`,
  `.ClassSet`, `.SampleSelected`, `.ReconfigFlagged`; package section `register`; route subject provider interface;
  a register progress source; seven access words; `ScanCardProvider` row; `tl report techreg`.
- Tickets re-issued: Phase 3 I3 and I4 as written are withdrawn; `piping.md` and `pressure-testing.md` are inputs only.
- Gates affected (owner, each with an APPROVALS line): acceptance of this ADR and ADR-0044; schema merge of
  `techreg`; the new record type; the access words; the `register` section format freeze; the route subject
  provider (core interface); the confidentiality source and its five-reader walks (security review); numbering
  allocation for field-added items; MCP allow lines of any `techreg` tool.

## Alternatives considered
| Option | Why not |
|---|---|
| A module per discipline (the Phase 3 plan) | Identity, numbering, import, credit and reports written three times; the owner asked for one engine |
| A record type per item type (X5a type packages) | A table, subject row, offline row and pin set per type; X5a is not built |
| Pack-declared state lists | A second copy of the route's steps; does not survive a second client's weld procedure (route memo §5) |
| Items hidden through their parent (one `SUBJECT_LINKS` row `parent_id`) | About 900 bytes; the parent chain is deeper than two hops (weld, spool, iso, line), so the governing record would vary |
| Register items as AWP scope items | Mixes the budget line with its population; 10^5 scope items in IWP screens; credit rules duplicated |
| Items as tags | Tag lifecycle (rename, split, merge, ITR per class) on every weld; the owner kept lines out of tags |
