# Animation script: the zones extension

Zones draw a planning shape on the model for a while: a disc or a sector around an element or a point, or a ribbon along a route. They are overlays, not elements, and they are not part of any export of the model. `inside zone` then picks the elements that stand in a zone, so a script can tint, hide or count them.

Zones need no `use` line. A script may write `use zones` to say it relies on them.

See `animation-script-grammar.md`, section 13, for the index of the extension pages.

## The grammar

```ebnf
Zone          ::= "zone" String ZoneShape ZoneOpt* "around" ZoneAnchor FadingOpt?
ZoneShape     ::= "radius" Length
                | "swing" Length ( "from" Expr "to" Expr ( "degree" | "degrees" | "deg" )? )?
ZoneOpt       ::= "height" Length | "inner" Length | ( "colour" | "color" ) TintColour
ZoneAnchor    ::= Elements | Point
Point         ::= "point" Expr "," Expr ( "," Expr )?              /* IFC metres: x, y and, when given, z */
Route         ::= "route" String RouteOpt* "through" RouteStop ( "then" RouteStop )+ FadingOpt?
RouteOpt      ::= "width" Length | ( "colour" | "color" ) TintColour
RouteStop     ::= ElemBase | Point
RemoveZone    ::= "remove" ( ( "zone" | "route" ) String | "zones" ) FadingOpt?
InsideZone    ::= "inside" "zone" String
```

## What the words mean

- `zone "Name" radius 3 m around <elements>` is a disc of that radius around the middle of the elements. `swing` is a sector of a disc: `swing 18 m from 20 to 200 degrees` is the arc a crane jib sweeps. Angles are plan angles of the model: counter-clockwise from the +x axis, north up.
- `inner 2 m` cuts a hole out of the middle. `height 6 m` makes the zone a volume from the floor of the anchor up; without it the zone is a thin plate. `colour` is any colour of `tint`; the default is red.
- `around point 10, -8` anchors the zone on a point in model metres (IFC x, y and, if given, z) instead of elements.
- `route "Name" width 3 m through <A> then <B> then <C>` draws a ribbon along the stops. A stop is an element set or a point.
- `remove zone "Name"`, `remove route "Name"` and `remove zones` take shapes away. `fading over N seconds` fades them in or out.
- `<elements> inside zone "Name"` is a relation. It holds for an element whose box touches the zone, in plan and in height. It is part of the element criteria, so it works after `tint`, `hide`, `isolate` and the others.
- A zone name is checked while the script is checked: a zone must exist, at that point of the script, before it is removed or used. At most 50 zones are alive at once.

## Examples

```xrayanim
-- A zone around a pump, then the pipes inside it.
zone "Exclusion" radius 3 m colour red around where name contains "P-101A"
tint class IfcPipeSegment inside zone "Exclusion" yellow
remove zone "Exclusion" fading over 1 seconds
```

```xrayanim
-- A crane swing and a delivery route.
zone "Crane" swing 18 m from 20 to 200 degrees inner 2 m height 12 m colour orange around point 10, -8
route "Delivery" width 3 m through point 0, 0 then point 20, 5 then point 30, 30
wait 2 seconds
remove zones fading over 1 seconds
```
