# ADR-0043 — Technical register: one engine of items, discipline packs, items as their own confidentiality source

Status: accepted (owner defaults, 2026-12-20; plan check F1 to F17 applied 2026-12-19)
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
2. **A pack is a schema package.** New package section `techreg` (`item_types`, `import_maps`, `samples`) beside
   the existing `psets` and `routes` sections; published and adopted by the registry. A pack declares no command,
   word, state or code. Why: configuration reviewed like schema; in-flight items keep their pack version.
   Consequence: the section format is frozen at its merge (human gate), section by section as units use them.
3. **No discipline state lists.** A weld's progress is its traveler's step history (ADR-0040 d9, d10); line and iso
   status are roll-up counts over visible children, computed on read. Consequence: the `piping.md` and
   `pressure-testing.md` state lists are withdrawn as written.
4. **Items and travelers are `ConfidentialSource`s; zero new `SUBJECT_LINKS` rows.** Item class column `class`,
   NULL = `internal`, only `internal` or `restricted` (no clearance table, so `privileged` would hide from everyone);
   carried in `Item.Created` from `child_class(parent)`, set on a subtree by `SetItemClass` with one `Item.ClassSet`
   per item (a lowering never lowers a child restricted by its own act; at most 5,000 items per unit); a supersede
   copies the class; `parent_id` never changes. `route.Traveler` gains a `class` column written by the route projector
   from its subject (scope-item travelers stay NULL), so any chain that ends at a traveler, such as a QR code on a hold
   inspection, is governed by the item's class; a `ChildSource` was rejected because a child with no root is hidden,
   which would hide every scope-item traveler. The subject of any record raised against register work (an issue, a
   punch, an NCR, a traveler) is the **item only**, never the traveler (ADR-0051 d1: an issue on a traveler would
   stop the chain at a classless record); the traveler class is a guard for chains that end at a traveler, not a
   subject to name. A punch cannot be raised from an inspection or a traveler (`punch.py`
   `SOURCE_REFUSED`, read). One Assignment per traveler. A generated depth lint fails any chain that can end, at hop
   two, at a record that is not a source or a source's child. Every roll-up, child count and report aggregate applies
   the hidden filter before aggregating; no stored per-parent total. Why: the statement cap; a restricted iso must
   vanish with everything on it. Consequence: two source parts in the statement (measured at U1a step zero).
5. **The register consumes the Route subject registry; it does not build one.** The registry of traveler subject
   types with a pure `when`-value reader and `applies_to.subtype` are ADR-0051 d1 and d2, built in quality piece U0
   (P2-QUAL), merged first. `techreg` declares `techreg.Item` (subtype field `item_type`, values `key`, `credit_qty`,
   `psets.*`, `samples.*`) and its IWP lookup through the scope item. Consequence: no route interface piece in the
   register; a dependency on P2-QUAL U0.
6. **The AWP scope item is the budget line; register items are its population.** Each item has a `belongs_to`
   link to one scope item, written only by the register (`CreateItem` field and import column `scope_item`); a
   generic `AddLink` of that relation is never counted. A register progress source claims the scope item with
   `sum(credit_qty x confirmed earned fraction) / sum(credit_qty)` over Active members of one item type (zero
   members: `None`, manual rules apply). A scope item has route travelers on itself or register members, never both,
   refused with one neutral text. The stored IWP figure over members some readers cannot read is owner question R16.
   Consequence: no change to the AWP engine; one registration in `spec()`.
7. **Tags stay in `engineering`.** An item type with `tag_family` names its tag (`tag_id`) and takes the tag number as
   its key; keys are checked by the standards edition's numbering patterns; lines are not tags by default.
8. **Eight access words** (`techreg.view`, `.item.create`, `.item.revise`, `.item.void`, `.item.classify`,
   `.import`, `.sample.select`, `.export`); `tl report techreg` is a controller CLI act under `.export` (ADR-0019 d8).
   Slice 1 is closed to agents as RT-1 is (every command `excluded:reserved`, every read `AGENT_MAY_NOT`); opening
   reads at the lowest class and the propose tools is REG-2 with its own MCP unit and allow line (owner question R6).
   User-facing text says "Technical register" from one `LABEL` constant; `techreg` is the code name only.
9. **The build waits on ADR-0041 HSQL-S1.** If the two measured source parts do not fit after option A, the register
   waits for option C. The pure planner, the pack loader, fixtures and the route interface may start before.

## Consequences
- Contracts changed: new module `techreg`, record type `techreg.Item`, tables `cur_techreg_item`,
  `cur_techreg_sample`; column `class` on `cur_route_traveler` (a second source); events `Item.Created`, `.Revised`, `.Superseded`, `.Voided`,
  `.ClassSet`, `.SampleSelected`, `.ReconfigFlagged`; package section `techreg`;
  a register progress source; a `techreg.Item` row in the route subject registry (ADR-0051 d1); eight access words; `ScanCardProvider` row; `tl report techreg`.
- Tickets re-issued: Phase 3 I3 and I4 as written are withdrawn; `piping.md` and `pressure-testing.md` are inputs only.
- Gates affected (approver: the owner, each with an APPROVALS line; ids in `docs/tickets/P2-REGISTER/README.md`):
  acceptance of this ADR and ADR-0044; schema merge of `techreg`; the new record type; the access words; the
  `techreg` section format freezes; the traveler class column (schema of `route`; the subject registry is
  ADR-0051's gate); the two confidentiality sources and their five-reader walks (security review); numbering
  allocation for field-added items; the neutral core key text (R17); MCP allow lines (none in slice 1).

## Alternatives considered
| Option | Why not |
|---|---|
| A module per discipline (the Phase 3 plan) | Identity, numbering, import, credit and reports written three times; the owner asked for one engine |
| A record type per item type (X5a type packages) | A table, subject row, offline row and pin set per type; X5a is not built |
| Pack-declared state lists | A second copy of the route's steps; does not survive a second client's weld procedure (route memo §5) |
| Items hidden through their parent (one `SUBJECT_LINKS` row `parent_id`) | About 900 bytes; the parent chain is deeper than two hops (weld, spool, iso, line), so the governing record would vary |
| Register items as AWP scope items | Mixes the budget line with its population; 10^5 scope items in IWP screens; credit rules duplicated |
| Items as tags | Tag lifecycle (rename, split, merge, ITR per class) on every weld; the owner kept lines out of tags |
