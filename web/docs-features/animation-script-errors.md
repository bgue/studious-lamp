# Animation script: messages

Every message the script compiler can give has a stable code, `<area>.<name>`, and comes from a template: the kernel's (areas `syntax`, `name`, `block`, `value`, `ext`, `collection`) and each extension's. `{name}` marks a part that is filled in. A hint may say what could stand instead (did you mean ...). A fix is a one-click edit in the editor. Messages of the older statements keep their wording and have no code yet.

<!-- errors:begin -->
| Code | Kind | Message | Hint | Fix |
| --- | --- | --- | --- | --- |
| `block.unclosed` | error | This `{kind}` is never closed. | Add `end {word}` after its last statement. | Add `end {word}` after line {last}. |
| `block.wrong-end` | error | `end {given}` closes nothing here: the open block is the `{kind}` of line {line}. | Close the {kind} first with `end {word}`. |  |
| `collection.field-unknown` | error | A {item} has no `{name}`. | {dym} A {item} has {fields}. |  |
| `collection.item-mismatch` | error | The things in `{plural}` are called `{item}`, not `{given}`. | Write: repeat for each {item} in {plural}. | Change `{given}` to `{item}`. |
| `collection.needs-model` | error | `repeat for each {item}` needs the model, and none is loaded. | Open a model, then run the script again. |  |
| `collection.order-unknown` | error | I cannot put {plural} in order of `{name}`. | {dym} The orders are {orders}, or any field of a {item}; add `descending` to turn it round. |  |
| `collection.too-many` | error | There are {count} {plural}; a loop can run at most {max} times. | Narrow them, for example: {example}. |  |
| `collection.unknown` | error | I do not know what to loop over in `{name}`. | {dym} You can loop over {list}, or over the items, words, lines and chars of a text. |  |
| `ext.not-built` | error | `{word}` is not available in this build. | It belongs to the {ns} extension, which has not been installed here. |  |
| `ext.option-unknown` | error | The {ns} extension has no option `{name}`. | {dym} Write: {usage}. |  |
| `ext.pending` | info | The {what} are worked out when the script runs, so this loop is not checked yet. | Press Run, or Check with data, to work them out now. |  |
| `ext.unavailable` | error | `{use}` needs the {ns} extension, and it cannot work here: {reason}. | {help} |  |
| `ext.unknown` | error | There is no extension called `{name}`. | {dym} The extensions are {list}. |  |
| `ext.use-string-is-extension` | error | There is no saved script called "{name}". | For the {name} extension write `{usage}` without quotes around `{name}`. | Remove the quotes. |
| `ext.use-twice` | error | `use {ns}` is given twice with different {what} ({first} on line {line}, {second} here). | A script {once}. Remove one of the lines. |  |
| `ext.use-word-is-library` | warning | `use {name}` turns on the {name} extension; your saved script "{name}" is not loaded by it. | For the saved script write `use "{name}"` with double quotes. | Add the quotes. |
| `film.empty` | error | A {what} needs some text. | For example: {example}. |  |
| `film.picture-name` | error | The picture name "{name}" cannot be a file name. | Use letters, digits, spaces, `-` and `_`: export picture(name = "{good}"). |  |
| `look.colour-unknown` | error | I do not know the colour "{name}". | {dym} Write #rrggbb (like #e53935) or one of {names}. |  |
| `look.colours-few` | warning | You gave {given} colours and `{field}` has {count} different values; the rest are grey. | Give a colour for each value, or leave out `colours` to use the palette. |  |
| `look.from-to-text` | error | `from {from} to {to}` needs numbers, and `{field}` is text (for example "{sample}"). | Leave out `from` and `to`, or tint by a numeric field. |  |
| `look.legend-empty` | error | There is nothing for the legend to show yet. | Put a `tint ... by <field>` before it, or list the entries: legend "Status" with red "Late", green "On time". |  |
| `look.not-numbers` | error | `{field}` has no numbers here (for example "{sample}"), so it cannot be tinted `as numbers`. | Leave out `as numbers` to give each value its own colour. |  |
| `look.nothing-matched` | warning | No element matches these elements, so nothing is {done}. | Check the elements after `{stmt}`. |  |
| `look.percent-range` | error | The amount {n} is outside 0 to 100 percent. | `{stmt} ... by 85 percent` makes the elements 85 percent {effect}. |  |
| `look.ramp-and-colours` | error | `ramp` and `colours` cannot both be given. | A ramp makes the colours itself. Keep one of the two. |  |
| `look.ramp-needs-numbers` | error | `ramp {ramp}` needs numbers, and `{field}` is text (for example "{sample}"). | Leave out the ramp to give each value its own colour. |  |
| `look.ramp-unknown` | error | I do not know the ramp `{name}`. | {dym} The ramps are {ramps}; the palettes are safe and bright. |  |
| `look.steps-range` | error | The number of steps {n} is outside 2 to 9. | For example: tint everything by Pset_WallCommon.ThermalTransmittance ramp heat steps 5. |  |
| `look.tint-field-empty` | error | No element here has a value for `{field}`. | {dym} Use a column of the model, such as class or storey, or a property written with its set, such as Pset_WallCommon.FireRating. |  |
| `look.too-many-values` | warning | `{field}` has {count} different values here; the {shown} most common get a colour and the rest are grey. | Tint by a field with fewer values, or narrow the elements. |  |
| `name.ambiguous` | error | `{name}` could be `{a}` or `{b}` here. | Write the full name, or add `use {ns}` at the top to choose it for the whole script. |  |
| `name.namespace-typo` | warning | No column is called `{name}`, so it reads as empty for every element. | {dym} |  |
| `name.shadows-statement` | warning | Your handler `{name}` has the same name as the statement `{usage}`; this script calls your handler. | Rename the handler to use the statement. |  |
| `syntax.expected-word` | error | Expected `{word}` after {after}. | For example: within 2 m of class IfcStair, or near class IfcStair within 2 m. |  |
| `syntax.more-errors` | info | and {n} more. | Fix the first ones; the rest may go with them. |  |
| `syntax.unknown-statement` | error | I do not know the statement `{word}`. | {dym} | Change to `{best}`. |
| `value.length-not-here` | error | A distance such as `{text}` cannot stand here. | Write a plain number; distances belong after `within`, `radius` and the like. |  |
| `value.length-unit-missing` | error | A distance needs a unit: {n} what? | Write {n} mm, 2 cm or 0.02 m. |  |
| `value.length-unit-unknown` | error | I do not know the distance unit `{unit}`. | Distances are in m, cm or mm. |  |
| `zones.bad-size` | error | The {what} of "{name}" must be {rule}. | For example: {example}. |  |
| `zones.expected` | error | Expected {what}, found {found}. | {example} |  |
| `zones.no-anchor` | warning | Nothing is at the anchor of "{name}", so the zone is not drawn. | Check the elements after `around`: {example}. |  |
| `zones.not-measurable` | error | `inside zone "{name}"` cannot be worked out: {why}. | Anchor the zone on elements of the model, or on a point, so the shape is known when the script is checked. |  |
| `zones.too-many` | error | There are already {max} zones at this point of the script; "{name}" would be one more. | Take some away first: remove zone "Name", or remove zones. |  |
| `zones.unknown` | error | There is no zone called "{name}" at this point of the script. | {dym} A zone exists from its `zone` line until `remove zone`. |  |
<!-- errors:end -->
