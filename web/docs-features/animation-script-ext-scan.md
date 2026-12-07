# Animation script: the scan extension

The grammar and the `scan.no-cloud` message. The per element deviation numbers are not built yet: the columns are empty and a set gives `scan.not-computed` when a cloud is open.

- `scan deviation <op> <length>`: The elements the point cloud deviates from by more (or less) than a distance: the 95th percentile of the distance of the points that belong to the element. Needs an open, aligned point cloud. The per element numbers are not built yet.
- `use scan tolerance <length>`: The distance under which a point counts as on the element (default 20 mm).
- `scan.deviation | scan.max | scan.mean | scan.points`: Columns of every element, in metres (points: a count). Not built yet: they are empty.

```ebnf
ScanSet       ::= "scan" "deviation" CmpOp Length
ScanOption    ::= "tolerance" Length
ScanColumn    ::= "scan.deviation" | "scan.max" | "scan.mean" | "scan.points"
```

See `animation-script-grammar.md`, section 13, for the index of the extension pages.
