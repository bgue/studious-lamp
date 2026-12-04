# Issue relations

Status: built. Builds on `field-issues.md` (issue table, filter, sets), `partitions.md` (unit, part, cell), `operators.md`.

## 1. What it is

Find the issues that have a given type and stand in a given relation to one reference: "all inspections on the same level as ABC-123", "RFIs within 5 m of #12". One query language serves the list, the pins, saved issue sets, the top-bar search and the operator, so there is nothing new to store: a relation is a query.

## 2. Reference resolution (`issues/relations.ts`)

A reference is a text. It is tried in tiers; the first tier with a match decides, and two matches in one tier are an error that lists the candidates (at most 8, `#12 "title" (EXT-ID)`), never a guess.

| Tier | Text | Matches |
| --- | --- | --- |
| 1 | `#12` | pin number |
| 2 | `ABC-123` | `field.externalId` (case ignored) |
| 3 | `7` or a server id | BCF `serverAssignedId`, then BCF `index` |
| 4 | a guid | topic guid |
| 5 | exact title | title (case ignored) |
| 6 | element | GlobalId, then `Attr.Tag`, then name (case ignored) |

An issue reference gives: its pin (IFC frame), level, location entries and property sets. An element reference gives the centre of its bounds (viewer frame to IFC with `originShift`), its storey, and the partition cells of the model table (`unit`, `part`, `cell`, `zone`, `system`) and its `Set.Prop` values. A reference without the value a relation needs (no level, no pin) is an error naming it.

## 3. Query language

Four functions, issue queries only. A function call is an operand: `name( literal, ... )` with text or number arguments; its position is kept for errors. Names ignore case. Element criteria reject them with "works in issue queries only".

| Call | Value | Use |
| --- | --- | --- |
| `sameLevel('ref')` | TRUE when the issue is on the level of the reference | `Type = 'Inspection' AND sameLevel('ABC-123')` |
| `same('ref', key)` | TRUE when the key has the reference's value; key is `unit`, `part`, `cell`, `level`, `zone`, `system` or `Set.Prop` | `same('#12', 'unit')` |
| `distance('ref')` | metres between the pins, 3D, IFC frame; NULL without a pin | `distance('ABC-123') <= 10` |
| `planDistance('ref')` | the same in plan (x, y) | `planDistance('#12') < 5` |

NULL on either side never matches (three-valued logic as everywhere). The reference issue itself matches its own relation (distance 0). The reference is resolved when the query is compiled, so a typo is reported at once, at the position of the text.

## 4. Quick form and list

Issue detail, "Find related…": type (any, or several), relation (same level, unit, part, cell, within N m, within N m in plan), reference (the current issue's id: external id, else `#number`, else guid). "Apply" writes the query into the filter query (`FieldState.setQuery`), so the list, the pins and "Save as set" all use it. `FieldState.relation` is read from the query text (`relationOf`): while a distance relation is in the query the list shows a Distance column, sorted nearest first, the reference row is marked, and a translucent ring (plan) or sphere (3D) of radius N is drawn around the reference pin (`issues/relationRing.ts`); clearing the filter removes it.

## 5. Top-bar search

`issues/relationPhrase.ts` parses, conservatively, `<types> same <level|unit|part|cell|zone|system> as <ref>` and `<types> within <N> m [in plan] of <ref>` (also `on the same level as`, `near`-less). Type words: inspection(s), RFI(s), punch(es), work order(s), issue(s)/anything. The phrase must match whole; anything else is normal text search. A hit is a row in the Issues section "Issues related to ABC-123: inspections, same level" with the count; Enter applies the query to the filter and opens the Issues tab.

## 6. Operator

`issues.related {ref, relation, within?, types?}`, effect `read`, surfaces palette, script, mcp, cli. `relation`: `level|unit|part|cell|zone|system|distance|planDistance|<Set.Prop>`; the two distance kinds need `within`. Returns the matching issues (number, externalId, title, type, status, level, distance, nearest first for distance) and prints a table through `ctx.log`. Headless: `xray run issues.related --param ref=ABC-123 --param relation=level --param types=Inspection model.ifc --issues issues.bcf` (`--bcf` is an alias of `--issues`). The pure core `relatedIssues()` is the same code the query uses.

## 7. Not done

Relations between two issues in the file (all pairs within N m), route distance, and element-to-element relations.
