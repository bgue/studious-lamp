# Animation script: the revision extension

What is new, changed or deleted since an earlier model. The comparison is made in memory: nothing is stored and no review walk opens. `deleted` elements are not in the open model, so they cannot be hidden, isolated or labelled.

- `use revision "<earlier model>"`: Name the earlier model to compare with: a stored one by name, or an IFC file (the viewer asks for it when it is not stored). Nothing is stored by the comparison.
- `new | changed | changes | deleted`: The elements that are new, changed (also an element that kept its look but got a new GlobalId), new or changed, or gone since the earlier model. `deleted` is not in the open model: count it and list it; it cannot be hidden or labelled.
- `repeat for each change in changes [where <filter>] [in order of category|storey|class]`: Visit each change. `it` is the element; read category, flags, move, class, name, storey and element with `the <field> of it`.
- `revision.new | revision.changed | revision.category | revision.flags | revision.move`: Columns of every element for criteria and `tint ... by`.

```ebnf
RevisionSet   ::= "new" | "changed" | "deleted" | "changes"       /* changes: new and changed together */
RevisionOption ::= String                                          /* the earlier model: a stored one by name, or an IFC file */
RevisionLoop  ::= "repeat" "for" "each" "change" "in" "changes" ( "where" Criteria )? ( "in" "order" "of" ( "category" | "storey" | "class" ) ( "descending" )? )?
RevisionColumn ::= "revision.new" | "revision.changed" | "revision.category" | "revision.flags" | "revision.move"
```

See `animation-script-grammar.md`, section 13, for the index of the extension pages.
