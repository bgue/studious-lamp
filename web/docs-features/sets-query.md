# Selection sets and criteria queries

The **Sets** tab of the left sidebar keeps named groups of elements per model. A set is either

- **static**: an explicit list of elements, saved from the current selection; or
- **criteria** (funnel icon): a query such as `class = 'IfcWall' AND "Pset_WallCommon.IsExternal" = TRUE`. Its members
  are found again when the model loads, when you apply the set and when you pick **Re-evaluate now**, so the set follows
  changes to the model.

The query language is a small subset of the SQL `WHERE` clause, run by a tokenizer, a recursive-descent parser and a
compiled predicate in `web/src/query/` (no SQLite or wasm: a 1 MB engine would double the single-file viewer). A query over
100,000 elements runs in about 20 ms.

## Using the Sets tab

- **Save selection as…** stores the selection under the typed name (static set).
- **New criteria set** opens the editor (below).
- **Export** / **Import**: JSON file `xray-sets/1` (same names are replaced on import).
- **Filter sets**: shows the sets whose name or query contains the text; Down arrow moves into the list, Escape clears.
- Each set is one line: name, element count, **+** and **⋯**.
  - Click the name: select the set and frame it (Shift+click adds to the selection).
  - **+** adds the set to the selection.
  - **⋯** opens a menu: **Update from selection** (static) or **Re-evaluate now** (criteria), **Rename**,
    **Edit criteria…** (criteria), **Duplicate**, **Delete** (click twice to confirm).
  - A count `n/m` means `m - n` members of the set are not in the loaded model.
- Keyboard: Up/Down/Home/End move between sets (Up from the first set returns to the filter box), Left/Right move
  between the name, **+** and **⋯**, Enter or Space activates, Enter or Space on **⋯** opens the menu, arrow keys move in
  the menu, Escape closes it and returns to **⋯**. The Delete key opens the menu of the focused set.

The list is a plain scrolling list of one-line rows with `content-visibility: auto`; 250 sets lay out in about 2 ms.

## Criteria editor

- **Name** of the set.
- **Rows**: field (with suggestions from the columns present in the model, with counts), operator
  (`=`, `≠`, `<`, `<=`, `>`, `>=`, `LIKE`, `NOT LIKE`, `IN`, `NOT IN`, `IS NULL`, `IS NOT NULL`) and value (suggestions are
  the distinct values of the field, most frequent first). **Match all / any** joins the rows with `AND` / `OR`.
  The rows write the query text; numbers and `TRUE`/`FALSE` stay unquoted when the column holds numbers or booleans.
- **Query** box: the text itself, for anything the rows cannot express (parentheses, `NOT`, `BETWEEN`, comparisons
  between two columns). While the text is not a flat AND or OR of simple conditions, the rows are greyed out.
  Ctrl+Enter saves.
- The live line below shows `n matches of N elements`, or the error with its position and a caret under it, and warns
  about columns that no element has (they read as NULL, which is usually a typo).
- **Preview** selects and frames the matches without saving. **Save** stores the set (or the changes).

## Properties context menu

Right-click any row of the Properties tab of the right sidebar (Class, Name, Storey, Material, GlobalId and every property of the
**Properties** list), or use the **⋯** button that shows on hover (always on touch screens):

| Item | Query |
| --- | --- |
| Select all with this value | `"Pset_WallCommon.IsExternal" = TRUE`, `class = 'IfcWall'`, `storey IS NULL` for "No storey" |
| Add to selection all with this value | same, added to the selection |
| Select all with this property | `"Pset_WallCommon.FireRating" IS NOT NULL` (properties, Name, Storey, Material) |
| Copy value | the value as shown |
| Save as criteria set… | opens the criteria editor with the query and a suggested name |

Selections go through `app.selectIds`, as for the tree and the sets. Bucket, alpha and the other x-ray rows only offer
**Copy value**.

## Query language

```
query     := or
or        := and ( OR and )*
and       := not ( AND not )*
not       := NOT not | primary
primary   := ( or ) | operand [ tail ]
tail      := cmpOp operand | [NOT] LIKE operand | [NOT] IN ( operand, ... )
           | [NOT] BETWEEN operand AND operand | IS [NOT] NULL
           | CONTAINS 'text'
operand   := column | call | 'text' | number | -number | TRUE | FALSE | NULL
call      := name ( [ 'text' | number , ... ] )      -- issue queries only, see "Issue queries: relations"
number    := digits [ . [digits] ] [ e|E [+|-] digits ]  |  . digits [ e|E [+|-] digits ]
cmpOp     := = | == | != | <> | < | <= | > | >=
```

- Precedence, low to high: `OR`, `AND`, `NOT`, comparison. Keywords ignore case.
- Strings in single quotes (`'it''s'`), column names in double quotes (`"Pset_WallCommon.Fire Rating"`); a dotted name
  without spaces may stay bare (`Pset_WallCommon.IsExternal`). A keyword used as a column needs quotes (`"not"`).
- A column alone is a test for TRUE: `"Pset_WallCommon.IsExternal"` means `... = TRUE`.
- `col CONTAINS 'xd'` is `col LIKE '%xd%'`: the column has that text in it, ignoring case (`%` and `_` in the text stay
  wildcards). `contains` is a word that the parser reads where an operator belongs, not a reserved keyword, and the text must
  be in quotes (`CONTAINS 5` and `CONTAINS other_column` are errors). Put `NOT` in front of the column
  (`NOT name CONTAINS 'xd'`); `name NOT CONTAINS 'xd'` is not accepted. In an animation script write the text in double
  quotes or bare, and it works the same inside `where` ([the grammar](animation-script-grammar.md#8-criteria-the-query-language)).
- Numbers may have an exponent (`2.5e-2`, `1E3`). A letter right after a number is an error. The animation script's own lexer
  does not accept an exponent in the criteria of a `where`.

### Columns

With the full property index ready (see [properties-full.md](properties-full.md)) every `<Set>.<Property>` of the IFC file is a column too.

| Column | Value |
| --- | --- |
| `class` (also `ifcClass`, `type`) | IFC class |
| `name`, `material` | NULL when empty |
| `storey`, `storeyElevation` (also `elevation`) | storey name and elevation in m; NULL without a storey |
| `globalId` (also `guid`), `id` | IFC GlobalId, viewer element index |
| `xMin` `yMin` `zMin` `xMax` `yMax` `zMax` (also `minX` ...) | bounds in viewer coordinates, m (y is up) |
| `sizeX` `sizeY` `sizeZ`, `volume` | bounds size in m (`sizeY` is the height), bounding-box volume in m3 |
| any property key | `"Attr.ObjectType"`, `"Pset_WallCommon.IsExternal"`, `"BaseQuantities.NetVolume"` ... |

Core column names ignore case; property keys match exactly first and then ignoring case. Properties are those of the
sidecar (`ElementRecord.props`, at most 24 per element, see [hover-info.md](hover-info.md)).

**How a name is resolved** (`ModelTable.resolve`, the same everywhere a column is named: queries, the criteria of a script and
`by` in a summary), in this order, first match wins:

1. A core column or an alias, in any case: `ifcClass` and `type` mean `class`; `guid` and `globalid` mean `globalId`;
   `elevation` means `storeyElevation`; `minX` ... `maxZ` mean `xMin` ... `zMax`.
2. A property key, exactly as written, then ignoring case.
3. A **facet shortcut**: the bare name of a classification facet stands for its code, `trade` for `XR_Trade.Code`, and in
   the same way `phase`, `placement`, `orientation`, `classrepair` (`XR_ClassRepair.Code`) and the concrete facets
   (`concreteGeometry`, `concreteElement`, `concreteMethod`, `concreteSpec`, `concreteReinforcement`). It applies only when the
   model carries that property; `material` stays the core material column, never the facet.
4. A **bare property name**: the part after the dot, ignoring case (`firerating` for `Pset_WallCommon.FireRating`,
   `discipline` for `XR_Classification.Discipline`). It works only when exactly one property set has that name. A name that
   several sets share (the facet sets all have `Confidence`, `Source` and `NeedsReview`) goes to `XR_Classification` when that
   set has it, and otherwise matches nothing: write the full key.

A name that matches nothing is not an error in a query: the column reads as NULL, and the criteria editor warns.

### Semantics

- **NULL**: a missing property, an empty name or material and "no storey" are NULL. SQL three-valued logic applies: a
  comparison with NULL is UNKNOWN, `NOT UNKNOWN` is UNKNOWN, and a row matches only when the query is TRUE. So
  `"Pset_WallCommon.IsExternal" != TRUE` skips elements without the property; write
  `... != TRUE OR "Pset_WallCommon.IsExternal" IS NULL` to include them. `x = NULL` never matches; use `IS NULL`.
- **Types**: two numbers compare as numbers; a number and a numeric string compare as numbers (`'0.24' = 0.24`); two
  strings compare as text. Booleans compare as 0/1 with numbers and as `true`/`false` (also `yes`/`no`) with strings.
- **Case**: string comparison ignores case (`class = 'ifcwall'` finds `IfcWall`).
- **LIKE**: `%` any run of characters, `_` one character, anchored, ignores case; `\%` and `\_` are literal.
- `BETWEEN a AND b` is inclusive. `IN` with a NULL member follows SQL (`x NOT IN ('a', NULL)` matches nothing).
- Errors name the character position: `Expected ")" to close the "(" at character 23, found the end of the query (at
  character 38)`.

### Issue queries: relations

The issue filter (Issues tab, [issues.md](issues.md); the columns are in `docs/design/field-issues.md`) uses the same language
over the issues, with four functions for "the issues that stand in a relation to another issue or element". They are not
part of element criteria (`sameLevel('x')` on elements is the error `sameLevel( ) works in issue queries only, not on elements`).
Names of functions ignore case; arguments are texts in single quotes (or numbers). The **reference** is one of:

| Reference | Matches |
| --- | --- |
| `#12` | the pin number |
| `ABC-123` | the external id of an imported issue |
| `7`, `SRV-9` | the BCF index or server assigned id |
| a guid, or a title | the topic guid, or the exact title |
| a tag, a name or a GlobalId | an element of the model (its centre, storey and cells are used) |

Issue references are tried before elements, in the order above; the first group with a match decides. Two matches in one
group is an error that lists them (`"dup-1" is ambiguous (2 external id match): #6 "Twin" (DUP-1); #7 ...`), never a guess.

| Call | Value |
| --- | --- |
| `sameLevel('ABC-123')` | TRUE when the issue's level is the reference's level |
| `same('ABC-123', key)` | TRUE when the issue has the reference's value of `key`: `unit`, `part`, `cell`, `level`, `zone`, `system`, `Set.Prop`, or any issue column |
| `distance('ABC-123')` | metres between the pin and the reference pin, in 3D (IFC project frame); NULL for an issue without a pin |
| `planDistance('ABC-123')` | the same in plan (x and y only) |

```sql
Type = 'Inspection' AND sameLevel('ABC-123')
Type IN ('RFI', 'Punch') AND same('#12', 'unit')
Type = 'Inspection' AND distance('ABC-123') <= 10
planDistance('#12') BETWEEN 2 AND 5
```

The reference issue is itself in the result (distance 0). NULL never matches: an issue without a pin is never "within"
anything, one without a level is never on a level. A reference that lacks what the relation needs (no pin, no level, no
value of the key) is an error that names it. The reference is resolved when the query is read, so a typo is reported
at its position (`sameLevel( ): No issue or element matches "NOPE" ... (at character 10)`). The Issues tab offers the
same queries as a form ("Find related...") and the top-bar search as a phrase; `issues.related` runs them from a script or
the command line ([search.md](search.md), [issues.md](issues.md)).

Examples:

```sql
class IN ('IfcWall', 'IfcWallStandardCase') AND "Pset_WallCommon.IsExternal"
"BaseQuantities.NetVolume" > 2 AND storey = 'Erdgeschoss'
name LIKE 'Riser%' OR "Attr.ObjectType" LIKE '%duct%'
sizeY BETWEEN 2.4 AND 3.2 AND NOT class = 'IfcColumn'
"Pset_WallCommon.FireRating" IS NULL AND class LIKE 'IfcWall%'
```

## Summaries

A text that starts with `count`, `sum`, `avg`, `min` or `max` gives numbers instead of a list of elements: a quantity summary.
It runs in the **search bar** only (and `window.__xraySearch.summarize(text)`); it is not part of the criteria of a set and
it is not available in animation scripts, which count with `the count of <elements>`. The code is `web/src/query/aggregate.ts`;
the full description, with the quantity names, estimates and the card, is [search.md](search.md#quantity-summaries).

```
summary   := [ ? ] agg ( ( , | AND ) agg )* { where query | by column }
agg       := COUNT | ( SUM | AVG | MIN | MAX ) [ OF ] quantity
quantity  := words | ( words )          words: one or more names or "quoted keys"
```

- `count where class like 'IfcWall%'`, `sum length, count by storey`, `avg length, max length where class = 'IfcBeam'`.
- The `where` part is the query language above, ending at the first `by`. `where` and `by` may come in either order, each
  once: `sum volume by class where storey = 'Level 2'` is the same as `sum volume where storey = 'Level 2' by class`.
- A `?` in front is ignored: `? sum length`.
- `by <column>` gives one subtotal per value and a total. The names `level` and `floor` mean `storey`; `classes`, `ifcclass` and
  `type` mean `class`; any other name is a column or property, resolved as in [Columns](#columns). Elements with no value in
  that column (NULL or empty) are counted in a group called `(none)`.
- Without `where` the summary covers the elements that are not hidden; with it, every matching element, hidden or not.

## Storage

`localStorage` key `xray.sets.<model>`, JSON `{ "version": 1, "sets": [...] }`, unchanged for static sets
(`{ "name", "globalIds" }`). A criteria set adds `"kind": "criteria"` and `"query"`; its `globalIds` hold the members of
the last evaluation, so older viewers and the cinematic tour still read it as a static set. Export files (`xray-sets/1`)
and the `selectionSets` section of the params document carry the same objects. A hand-written criteria set may leave
out `globalIds`. Sets are stored by GlobalId, so they survive a reconversion of the IFC file.

## Code

- `web/src/query/lexer.ts`, `parser.ts`, `compile.ts`: tokens, AST, predicate (`QueryError` has `pos`).
- `web/src/query/table.ts`: the virtual flat row per element (`ModelTable`, columns, distinct values).
- `web/src/query/index.ts`: `runQuery(model, text)`, quoting helpers, rows-to-text and text-to-rows for the builder.
- `web/src/selectionSets.ts`: storage, `kind`/`query`, list operations.
- `web/src/ui/setsView.ts`, `criteriaEditor.ts`, `popupMenu.ts`, `propsView.ts`; wiring in `web/src/plugins/sidebar.ts`.
- Tests: `web/tests/query-engine.test.ts`, `web/tests/selection-sets-criteria.test.ts`.
