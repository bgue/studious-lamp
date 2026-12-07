# Animation script: the clash extension

Penetrations of the Penetrations tool (in the scope that tool is set to) and, on request, the clearance results. `the count of clashes` is the number of clashes, the same rows the loop visits; `the count of (clashing)` counts the elements in them.

- `repeat for each clash in clashes [where <filter>] [in order of severity|nearest|route|storey]`: Visit each penetration of the model, worst first. `it` is the pair of elements; `the title of it` and the other fields (severity, priority, status, gap, storey, x, y, z) are read with `the <field> of it`.
- `clashes | clashing`: Every element that is in a clash. `the count of clashes` is the number of clashes (rows), not of elements; count the elements with `the count of (clashing)`.
- `<elements> clashing with <elements>`: The elements that clash with the ones named after `with`.
- `use clash check penetration, clearance`: Choose the checks: penetration (the default) is the Penetrations tool; clearance reads what the Clearance tool found.
- `clash.count | clash.clashing | clash.worst`: Columns of every element for criteria: how many clashes it is in, whether it is in one, the worst severity.

```ebnf
ClashSet      ::= "clashes" | "clashing"                           /* the elements of every clash */
ClashWith     ::= "clashing" "with" ElemBase
ClashOption   ::= "check" ClashCheck ( "," ClashCheck )*
ClashCheck    ::= "penetration" | "clearance"
ClashLoop     ::= "repeat" "for" "each" "clash" "in" "clashes" ( "where" Criteria )? ( "in" "order" "of" ClashOrder ( "descending" )? )?
ClashOrder    ::= "severity" | "nearest" | "route" | "storey" | "priority" | ClashField
ClashField    ::= "title" | "check" | "severity" | "priority" | "status" | "gap" | "storey" | "first" | "second" | "x" | "y" | "z"
ClashColumn   ::= "clash.count" | "clash.clashing" | "clash.worst"
```

See `animation-script-grammar.md`, section 13, for the index of the extension pages.
