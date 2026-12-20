# ADR-0044 — Technical register: import, revisions, duplicates and numbering

Status: accepted (owner defaults, 2026-12-20; plan check F2, F4, F14, F17 applied 2026-12-19)
Date: 2026-12-19
Deciders: design session for roadmap row 6 (drafts); the owner decides (numbering, schema, access)
Brief sections: §9 M1 (derivation pipeline), §9 M2 (bulk import, provenance), §24.5 (compensation), §25.5; ADR-0014,
ADR-0016, ADR-0034, ADR-0043

## Context
A pack's items arrive as lists from design: a line list, an iso list, a weld list, a cable schedule, as CSV or a
spreadsheet, and arrive again at each design revision. ADR-0014 makes the derivation pipeline create-only and
compensable; the tag import (`docs/modules/engineering/tags.md`, "Bulk import") already plans `new`, `changed`,
`unchanged`, `removed`, `invalid` and applies changes by a direct import. A key in Throughline is unique per scope
across record types (`record.yaml`, unique `scope, key`), and weld numbers repeat on every iso. An import that answers
"exists" for a key the importer cannot read would reveal a hidden record (ADR-0016). Design:
`docs/build-spec/module-designs/technical-register.md` section 3.

## Decision
Use one pure planner behind two doors, record every change as an item revision with before and after values, never
let an import void or rewrite a traveler, give every unavailable key one text, and number items by three pack rules.

1. **One planner, two doors.** `plan_register_import` classifies rows as the tag import does. The direct door
   (`tl techreg import`, CSV or XLSX through `tl-extract`) applies new and changed rows in one unit with source
   `import:<run>`; the derived door (`PublishDerivedRegisterItems`, `target_kind techreg_items`) publishes new rows
   only, create-only and compensable, with provenance; it is built in REG-2. Both need `techreg.import`
   (controller); agents propose only from REG-2 (slice 1 is closed to agents). Every plan is made under a viewer:
   rows, keys and counts cover readable items only, and the apply re-plans under the applier's viewer in the unit
   and refuses if the plan changed. The import never writes a class (it takes the parent's). The map column
   `scope_item` names the item's budget line; the import writes the `belongs_to` link.
2. **A revision is `Item.Revised`** with the file's design revision label and `{field: [before, after]}`. When a
   changed field is a `when` input of the item's traveler configuration, the server writes `Item.ReconfigFlagged`;
   the traveler changes only by a person's `ReconfigureTraveler` (ADR-0040 d15). A row missing from the file is
   listed as `removed` and never touched.
3. **Invalid rows have fixed texts**; a repeated key invalidates both rows; parents resolve from the file or the
   scope; a parent the viewer cannot read answers `parent not found`, as a missing one; a key held by a voided,
   superseded, other-type, other-record or **unreadable** item answers one text, `key not available`, in the import
   and in `CreateItem`, `ReviseItem`, `SupersedeItem` and `allocate_key`; the core unique-key text is the same oracle
   for every module and is owner question R17; a pattern break is kept as `key_status violation`, as tag imports keep them.
4. **Numbering rules per item type:** `external` (file column, optional pattern), `composed`
   (`{parent.key}-{local}`), `allocated` (`{parent.key}-FW{seq:02}` through `allocate_key`, builder tier, human gate).
   A key is never reused; a key change is `SupersedeItem` with a `supersedes` link; a repair keeps the key and shows
   the traveler attempt.

## Consequences
- Contracts changed: import map format in the pack (`techreg.import_maps`); document schema `target_kind`
  `techreg_items`; CLI group `tl techreg import`; events of ADR-0043 with the `changes` payload.
- Tickets re-issued: none (new increment).
- Gates affected (approver: the owner, with APPROVALS lines): numbering allocation; schema merge; the import plan's hidden-key text in the
  security review; the `techreg.import_maps` section freeze.

## Alternatives considered
| Option | Why not |
|---|---|
| Updates through the derivation pipeline | ADR-0014 keeps publications create-only so compensation stays exact |
| Auto-void removed rows | A design list that drops a row by mistake would erase field history; a person decides |
| Auto-reconfigure travelers on revision | A silent change of the work to do; ADR-0040 d15 asks for a visible, reviewed delta |
| A per-iso key namespace | Keys are unique per scope across record types; composed keys need no core change |
| Distinct texts for voided and hidden keys | Reveals that a hidden item exists |
