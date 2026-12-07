# Animation script: the plant extension

Connections come from the ports of the file or, when it has none, from ends that touch within a tolerance (a warning says so). Flow direction comes from `use plant flow from`.

- `connected to <elements> | upstream of <elements> | downstream of <elements>`: Pipework next to, before or after elements. Connections are read from the ports of the file, or worked out from ends that touch (a warning says so). Upstream and downstream need to know where the flow starts: use plant flow from <elements>.
- `repeat for each system in systems [where <filter>] [in order of name|count]`: Visit each system of the model. `it` is its elements; `the name of it` and `the count of it` read its fields.
- `use plant [flow from <elements>] [tolerance <length>]`: Where the flow starts, and how close two ends must be to touch (default 20 mm).
- `plant.system | plant.connections`: Columns of every element for criteria and `tint ... by`.

```ebnf
PlantRelation ::= "connected" "to" ElemBase
                | ( "upstream" | "downstream" ) "of" ElemBase
PlantOption   ::= "flow" "from" ElemBase | "tolerance" Length
PlantLoop     ::= "repeat" "for" "each" "system" "in" "systems" ( "where" Criteria )? ( "in" "order" "of" ( "name" | "count" ) ( "descending" )? )?
PlantColumn   ::= "plant.system" | "plant.connections"
```

See `animation-script-grammar.md`, section 13, for the index of the extension pages.
