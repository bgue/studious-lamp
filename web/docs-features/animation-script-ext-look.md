# Animation script: the look extension

The look statements change how elements are drawn while a film plays, and say what the colours mean. They are part of the core language (no `use` line, no set-up); this page is their reference. The grammar rules (`Ghost`, `Desaturate`, `Highlight`, `ClearLook`, `Tint`, `TintBy`, `Legend`) are in section 3.4 of `animation-script-grammar.md`.

| Statement | What it does | Lasts |
|---|---|---|
| `ghost <elements> [by N percent] [fading over N]` | Makes the elements see-through, 85 percent by default. `ghost <elements> off` takes it away. | the fading time |
| `desaturate <elements> [by N percent] [fading over N]` | Pulls the colour toward grey, fully by default. `off` takes it away. | the fading time |
| `highlight <elements> [<colour>] [fading over N] [for N]` | Colours the elements strongly, yellow by default, above any tint. With `for N` it ends by itself. `off` takes it away. | `for N` when given, else the fading time |
| `clear look [of <elements>] [fading over N]` | Removes every ghost, desaturate, highlight and tint of the elements; of all elements when none are named. | the fading time |
| `tint <elements> by <field> [...]` | Colours the elements by a column or property. | the fading time |
| `legend ["Title"] [with <colour> "label", ...] [for N]` | Shows a colour key on the screen. `legend off` removes it. | nothing: it does not wait |

All of them are instant unless you give `fading over N`.

## Ghost, desaturate, highlight

```xrayanim
ghost everything except class IfcWindow, IfcDoor by 85 percent fading over 1 seconds
desaturate class IfcSlab by 100 percent
highlight class IfcDoor orange for 3 seconds
clear look fading over 1 seconds
```

- A ghost goes **on top of** show and hide. Ghost the walls, hide them with a fade and show them again, and they come back ghosted, not solid. `ghost ... off` is the way back.
- `by N percent` is how far: 85 percent see-through is nearly gone, 20 percent is a light veil. The amount is 0 to 100 (case `look.percent-range`).
- Desaturate pulls the element's own colour toward its grey. A tint put on afterwards keeps its colour: `desaturate everything` then `tint class IfcWindow red` leaves red windows in a grey house. It is a colour change, so it is not exact for textured elements or for a mode that shades by itself.
- Highlight is stronger than a tint (90 percent toward the colour) and sits above it, so a highlighted element can still be tinted below. `highlight ... for 3 seconds` makes the script wait three seconds and then clears the highlight; without `for` it stays until `highlight ... off` or `clear look`.
- `clear look` also removes tints, so it is the one statement that gives everything back.

## Tint by a field

```xrayanim
tint everything by class
tint class IfcWindow by Pset_WindowCommon.ThermalTransmittance ramp heat steps 3
tint where storey = "Erdgeschoss" by class colours red, blue, green fading over 2 seconds
```

`<field>` is any column of the model (`class`, `storey`, `name`, `type`, `material`, `fourd.percent`) or a property written with its set, as a name or in quotes: `Pset_WallCommon.FireRating`, `"Pset_WallCommon.Fire Rating"`. The elements are read once, when the script is compiled, and each one goes into a **bucket**; every bucket becomes one plain `tint` cue, so the score holds nothing new.

- **Text** gives each value its own colour from the palette `safe` (the eight Okabe and Ito colours, which tell apart for colour-blind readers). The most common value comes first, ties by value. At most 12 buckets: the 11 most common get a colour and the rest share a grey **Other** (warning `look.too-many-values`).
- **Numbers** go into 2 to 9 equal steps (5 by default) from the lowest value to the highest, or from `from A to B`; a value outside is put in the first or last step. Steps nobody falls into are left out. The default ramp is `viridis`.
- A **missing** value is left untinted; an element with no value for the field keeps its colour.
- Whether the field is numbers or text is read from the values: all numbers means numbers. `as categories` makes numbers count as text (each different value its own colour); `as numbers` reads text such as "2,5" as numbers.

| Option | Meaning |
|---|---|
| `ramp <name> [reversed]` | The colours. Ramps for numbers: `viridis`, `heat`, `blues`, `traffic` (green, amber, red), `diverging` (blue, white, red). Palettes, for either: `safe`, `bright`. |
| `colours c, c, ...` | Your own colours, in order (for numbers they are the stops of a ramp). Cannot be combined with `ramp`. |
| `from A to B` | The numeric range to spread the steps over. |
| `steps N` | 2 to 9 steps. |
| `as categories` / `as numbers` | Force how the values are read. |

A ramp that needs numbers (`viridis`, `heat`, ...) on text is an error (`look.ramp-needs-numbers`); leave it out to give each value its own colour.

## Legend

```xrayanim
tint everything by class
legend "Element class"
wait 2 seconds
legend off
legend "Status" with red "Late", green "On time" for 4 seconds
```

`legend` draws a panel with a colour and a label for each entry, on the picture itself, so it is in a recorded film. With no list it shows the entries of the **last** `tint ... by` (in the same order as its cues, with the same labels); with `with colour "label", ...` it shows yours. The title is the first quoted text; without one, a legend of a tint is titled by the field. It does not wait: the next statement starts at once. It stays until `legend off`, or for the `for N` seconds. A second `legend` replaces the first. Long lists run in columns; the panel sits bottom left, or top left when a caption or the 4D date is there.

## Example: progress on the FZK-Haus

The ground floor is done and keeps its colour, with a legend that says what the colours are; the rest of the house is ghosted and grey.

```xrayanim
-- The ground floor is done: it keeps its colour. The rest of the house is see-through and grey.
ghost everything except where storey = "Erdgeschoss" by 85 percent fading over 1 seconds
desaturate everything except where storey = "Erdgeschoss" fading over 1 seconds
tint where storey = "Erdgeschoss" green fading over 1 seconds
legend "Progress" with green "Done: ground floor", grey "Still to come"
fly to where storey = "Erdgeschoss" over 3 seconds
caption "Ground floor finished" "The upper floors are still to come." for 3 seconds
```


## Messages

| Code | When |
|---|---|
| `look.tint-field-empty` | No element has a value for the field. |
| `look.ramp-needs-numbers` | A numeric ramp on a text field. |
| `look.too-many-values` | More than 12 different values (warning). |
| `look.legend-empty` | `legend` with nothing to show yet. |
| `look.percent-range` | A `by` amount outside 0 to 100. |
| `look.ramp-unknown` | A ramp or palette name that does not exist. |
| `look.ramp-and-colours` | Both `ramp` and `colours`. |
| `look.steps-range` | `steps` outside 2 to 9. |
| `look.not-numbers` | `as numbers` on a field with no numbers. |
| `look.from-to-text` | `from` and `to` on a text field. |
| `look.colours-few` | Fewer `colours` than values (warning). |
| `look.colour-unknown` | A colour name that does not exist. |
| `look.nothing-matched` | The elements match nothing (warning). |

## In the score

`ghost`, `desaturate`, `highlight` and `clear look` each give one `look` cue (`ghost` is the see-through amount 0 to 1, `saturation` the colour that is left, 1 for none taken away, `highlight` a colour; `null` takes a look away; `clear` takes all of them). `tint ... by` gives plain `tint` cues. `legend` gives one `legend` cue with its entries; entries `null` removes the panel. The ghost is an alpha factor the viewer multiplies into every other alpha writer (visibility fades, the 4D alpha), and it is a ceiling for an alpha that was read back from the screen, so a hide and a show never lift a ghost to 1.
