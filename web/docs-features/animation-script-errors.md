# Animation script: messages

Every message the script compiler can give has a stable code, `<area>.<name>`, and comes from a template: the kernel's (areas `syntax`, `name`, `block`, `value`, `ext`, `collection`) and each extension's. `{name}` marks a part that is filled in. A hint may say what could stand instead (did you mean ...). A fix is a one-click edit in the editor. Messages of the older statements keep their wording and have no code yet.

## Details: the technical part of a message

Each message has two parts. The **human part** is the message and its hint: one sentence of what is wrong and what to do. The **technical part** is for a developer or an agent: where in the grammar the compiler was, what it found, what it could have accepted, and what it was resolving. Fix the text yourself from either part; the editor offers no fix button.

In the Script tab each problem has a collapsed **Details** line under it, with the technical block in monospace (it scrolls sideways on a narrow screen). **Copy details** copies every problem as text: the human line, then the block. The command line tools that compile scripts print the same block with `--verbose` (`xray film --check --verbose`, `xray-4d script --verbose`, the skill checker `xrayanim_check.mjs --verbose`). With `--json` they print each diagnostic as JSON, `trace` included. The agent tools `script_check` and `script_run` return the same `trace` in their diagnostics.

```
error[syntax.unexpected] line 3, col 22
2 | wait 1 second
3 | select class IfcPump withn storey "L1"
  |                      ^^^^^
phase: parse
rule: Script > Statement > Simple > SelectStmt > Elements > Relation
found: word "withn"
expected: within | near | clashing | connected | upstream | downstream | inside | except
hint: Did you mean `within`? A select statement is `select <elements>` or `select nothing`.
```

The lines of the block, in order. Lines that do not apply are left out.

| Line | Meaning |
| --- | --- |
| `error[code] line, col` | Severity, the stable code from the table below, and the place. |
| the excerpt | The source line with a line-number gutter and carets under the marked columns; one line of context before and after when they have text. |
| `phase` | `lex` (characters to words), `parse` (words to statements), `compile` (names, values, the model), `prepare` (data an extension works out first) or `run` (the player). |
| `rule` | The grammar productions the parser was in, outermost first. Every name is a rule of the [formal grammar](animation-script-grammar.md). |
| `found` | The word, string, number, sign or character the parser stopped at, or `end-of-line` or `end-of-input`. |
| `expected` | The words or signs that would have been accepted there, at most 8. |
| `hint` | The hint of the human part. |
| `statement` | Compile phase: the kind of the statement being compiled (`run`, `select`, `flyTo`, ...). |
| `resolving` | Compile phase: what was being looked up. An operator argument gives the operator id, the JSON-schema path and the keyword that failed (`schema=/properties/n keyword=type`); a column gives `namespace` and `column`; a collection gives the `collection` and the `field`. |
| `internal` | Only for `internal.error`: the JavaScript error and the frames of its stack inside `src/anim/script`. |

### The JSON form

A diagnostic is a plain object. The fields from `severity` to `related` are the human part and the data of the editor; `trace` is the technical part. All fields of `trace` except `phase` are optional.

```json
{
  "severity": "error", "line": 3, "col": 22, "end": 27, "code": "syntax.unexpected",
  "message": "I did not expect `withn` here.", "hint": "Did you mean `within`? ...",
  "expected": ["within", "near", "..."], "suggestions": ["within"],
  "trace": {
    "phase": "parse",
    "rule": ["Script", "Statement", "Simple", "SelectStmt", "Elements", "Relation"],
    "found": { "kind": "word", "text": "withn", "line": 3, "col": 22 },
    "expected": ["within", "near", "..."],
    "excerpt": "2 | wait 1 second
3 | select ...
  |   ^^^^^"
  }
}
```

`trace.found.kind` is `word`, `string`, `number`, `punct`, `colour`, `character` (the lexer met a character that belongs to no word), `end-of-line` or `end-of-input`. `trace.stmt` and `trace.resolving` (an object with a `kind` and plain facts) are set by the compiler. `trace.internal` is `{ name, message, stack }`.

`formatDiagnostic(d)` is the one human line; `formatDiagnosticDetail(d)` is the block above; `diagnosticJson(d)` is the JSON form (all in `web/src/anim/script/diagnostics.ts`).

### Bugs in the compiler

If the parser or the compiler throws something that is not a script error, that is a bug in the compiler. It is not swallowed: the line gets the error `internal.error` ("Something went wrong inside the script compiler at line N."), the other lines are still checked, and the trace carries the JavaScript error name, its message and its stack. Copy the details into a bug report. A player that throws while a script starts gives the code `run.player-failed` in the `failure` of the run result, with the same kind of trace (phase `run`).

## All messages

<!-- errors:begin -->
| Code | Kind | Message | Hint | Fix |
| --- | --- | --- | --- | --- |
| `block.catch-misplaced` | error | {what} | `catch` goes once inside `try ... end try`, on its own line (or `catch name` to keep the error in a name). |  |
| `block.try-no-catch` | error | This `try` has no `catch`. | Put `catch` on its own line after the statements that may fail, then the statements for the failure, then `end try`. |  |
| `block.unclosed` | error | This `{kind}` is never closed. | Add `end {word}` after its last statement. | Add `end {word}` after line {last}. |
| `block.wrong-end` | error | `end {given}` closes nothing here: the open block is the `{kind}` of line {line}. | Close the {kind} first with `end {word}`. |  |
| `check.duplicate` | error | There is already a check called "{name}" (line {line}). | Give each check its own name. |  |
| `check.film` | error | `check` works only in a task. | A film only plays. Make the script a task with `script task` as its first line. |  |
| `check.no-expect` | warning | This check has no `expect` line, so every element passes. | Add `expect <condition>` lines after the `where` lines. |  |
| `check.not-run` | error | The check "{name}" has not run yet at this point. | Put its `check` block above this line: the results exist once the block has ended. |  |
| `check.not-top-level` | error | A `check` block goes at the top level of the script. | Move it out of the other block or the handler; ordinary statements may stand around it. |  |
| `check.outside` | error | `{word}` belongs inside a `check` block. | Write: check "Rule" for each door in class IfcDoor, then the `where` and `expect` lines, then `end check`. |  |
| `check.unknown` | error | There is no check called "{name}" in this script. | {dym} {list} |  |
| `clash.check-unknown` | error | I do not know the clash check `{name}`. | The checks are penetration and clearance. Write: use clash check penetration, clearance. |  |
| `clash.pending` | info | The clash check runs when the script runs, so `{what}` is not checked yet. | Press Run, or Check with data, to work it out now. |  |
| `collection.field-unknown` | error | {a} {item} has no `{name}`. | {dym} {a} {item} has {fields}. | Change `{name}` to `{best}`. |
| `collection.item-mismatch` | error | The things in `{plural}` are called `{item}`, not `{given}`. | Write: repeat for each {item} in {plural}. | Change `{given}` to `{item}`. |
| `collection.needs-model` | error | `repeat for each {item}` needs the model, and none is loaded. | Open a model, then run the script again. |  |
| `collection.order-unknown` | error | I cannot put {plural} in order of `{name}`. | {dym} The orders are {orders}, or any field of a {item}; add `descending` to turn it round. |  |
| `collection.too-many` | error | There are {count} {plural}; a loop can run at most {max} times. | Narrow them, for example: {example}. |  |
| `collection.unknown` | error | I do not know what to loop over in `{name}`. | {dym} You can loop over {list}, or over the items, words, lines and chars of a text. | Change to `{best}`. |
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
| `fourd.bad-date` | error | `{text}` is not a date. | Write it as year-month-day in double quotes, like at date "2027-03-01". |  |
| `fourd.bad-percent` | error | `{what}` takes a percent from 0 to 100, and {value} is outside it. | Write it like {what} 70 percent. |  |
| `fourd.no-plan` | error | `{what}` needs a 4D plan, and none is loaded. | Link a schedule in the 4D tab, then run the script again. |  |
| `fourd.pending` | info | The plan is read when the script runs, so `{what}` is not checked yet. | Press Run, or Check with data, to read it now. |  |
| `fourd.plan-unknown` | error | There is no 4D plan called "{name}". | {list} |  |
| `fourd.which-plan` | error | `{what}` needs one plan, and {count} are loaded ({list}). | Say which at the top: use fourd plan {first}. |  |
| `internal.error` | error | Something went wrong inside the script compiler at line {line}. | This is a bug in the script compiler, not in your script. Copy the details and report them. |  |
| `issues.export-what` | error | Expected {expected} in the export statement, found {found}. | For example: export field "Level 2 walk" as html with gps, compass, nearby. |  |
| `issues.select-what` | error | Say which issues to select: found {found}. | Write `select all issues`, `select issues 3, 5, 9`, `select issues within 10 m of issue 12 on the same level` or `select issues where "Status = 'Open'"`. |  |
| `list.as-number` | error | {what} is {got}, not a number. | Take one item out with `item 1 of`, count them with `the number of items in`, or add them up with `sum(...)`. |  |
| `list.change-type` | error | `{name}` is {got}, not {want}. | Start it with `put [] into {name}` (a list) or `put {} into {name}` (a record). |  |
| `list.empty` | warning | The list is empty, so there is no {which} item and this is empty text. | Check it first: if count(list) > 0 then ... |  |
| `list.field-missing` | warning | The record has no field `{name}`, so this is empty text. | {dym} The fields are {list}. |  |
| `list.field-unknown` | error | No record has a field `{name}`. | {dym} The fields are {list}. |  |
| `list.index-range` | error | The list has {count} {items}, so there is no item {index}. | Counting starts at 1 and -1 is the last item; `append` adds one at the end. |  |
| `list.index-type` | error | The place of an item must be a whole number, and this is {got}. | Write item 2 of list, or item -1 for the last one. |  |
| `list.item-missing` | warning | The list has {count} {items}, so item {index} is empty text. | Counting starts at 1 and -1 is the last item. |  |
| `list.json` | error | "{text}" is not JSON text. | JSON writes text in double quotes: [1, 2] or {"name": "Wall"}. Inside a script text write a double quote twice, or build the text with json(x). |  |
| `list.not-a-list` | error | {what} needs a list, and this is {got}. | Make one with [1, 2, 3], list(1, 2, 3) or split("a,b", ","). |  |
| `list.not-a-record` | error | {what} needs a record, and this is {got}. | Make one with {name: "Wall", height: 3}. |  |
| `list.sort-number` | error | {value} is not a number, so the list cannot be sorted numerically. | Leave out `numerically` to sort as text. |  |
| `list.too-deep` | error | Lists and records can be nested at most {max} deep. | Flatten the value: keep the inner list in its own name. |  |
| `list.too-long` | error | A list can hold at most {max} items (this one has {n}). | Work on part of it with `items 1 to 100 of`, or keep only what you need. |  |
| `list.too-many-keys` | error | A record can hold at most {max} fields (this one has {n}). | Use a list of records instead of one record with a field for each row. |  |
| `look.colour-unknown` | error | I do not know the colour "{name}". | {dym} Write #rrggbb (like #e53935) or one of {names}. |  |
| `look.colours-few` | warning | You gave {given} colours and `{field}` has {count} different values; the rest are grey. | Give a colour for each value, or leave out `colours` to use the palette. |  |
| `look.from-to-text` | error | `from {from} to {to}` needs numbers, and `{field}` is text (for example "{sample}"). | Leave out `from` and `to`, or tint by a numeric field. |  |
| `look.legend-empty` | error | There is nothing for the legend to show yet. | Put a `tint ... by <field>` before it, or list the entries: legend "Status" with red "Late", green "On time". |  |
| `look.not-numbers` | error | `{field}` has no numbers here (for example "{sample}"), so it cannot be tinted `as numbers`. | Leave out `as numbers` to give each value its own colour. |  |
| `look.nothing-matched` | warning | No element matches these elements, so nothing is {done}. | Check the elements after `{stmt}`. |  |
| `look.percent-range` | error | The amount {n} is outside 0 to 100 percent. | `{stmt} ... by 85 percent` makes the elements 85 percent {effect}. |  |
| `look.ramp-and-colours` | error | `ramp` and `colours` cannot both be given. | A ramp makes the colours itself. Keep one of the two. |  |
| `look.ramp-needs-numbers` | error | `ramp {ramp}` needs numbers, and `{field}` is text (for example "{sample}"). | Leave out the ramp to give each value its own colour. | Leave out `ramp {ramp}` |
| `look.ramp-unknown` | error | I do not know the ramp `{name}`. | {dym} The ramps are {ramps}; the palettes are safe and bright. |  |
| `look.steps-range` | error | The number of steps {n} is outside 2 to 9. | For example: tint everything by Pset_WallCommon.ThermalTransmittance ramp heat steps 5. |  |
| `look.tint-field-empty` | error | No element here has a value for `{field}`. | {dym} Use a column of the model, such as class or storey, or a property written with its set, such as Pset_WallCommon.FireRating. |  |
| `look.too-many-values` | warning | `{field}` has {count} different values here; the {shown} most common get a colour and the rest are grey. | Tint by a field with fewer values, or narrow the elements. |  |
| `name.ambiguous` | error | `{name}` could be `{a}` or `{b}` here. | Write the full name, or add `use {ns}` at the top to choose it for the whole script. |  |
| `name.column-unknown` | error | `{name}` is not a column of the {ns} extension. | {dym} The {ns} columns are {list}. | Change to `{best}`. |
| `name.namespace-typo` | warning | No column is called `{name}`, so it reads as empty for every element. | {dym} |  |
| `name.namespace-unknown` | error | There is no extension called `{ns}`, so `{name}` is not a column. | {dym} The extensions are {list}. | Change `{ns}` to `{best}`. |
| `name.shadows-statement` | warning | Your handler `{name}` has the same name as the statement `{usage}`; this script calls your handler. | Rename the handler to use the statement. |  |
| `object.needs-model` | error | {what} needs the model, and none is loaded. | Open a model, then run the script again. |  |
| `object.no-fact` | error | {a} has no `{name}`. | {dym} {a} has {facts}. |  |
| `object.no-property` | error | {a} has no properties to read with `property`. | Ask it a fact, like the name of it. An element, a type and an issue have `property "..."`. |  |
| `object.not-available` | error | {what} is not available here. | {hint} |  |
| `object.not-elements` | error | This is {got}, not elements. | Give an element, a list of elements, or an object that has elements: a storey, set, system, type, file, issue or the model. |  |
| `object.unknown` | error | There is no {kind} {name}. | {dym} {list} |  |
| `op.param-invalid` | error | `{name}`{problem}. | The operator {op} is described in the command palette. |  |
| `op.param-missing` | error | `{op}` needs the parameter `{name}`. | Give it as an argument, for example: run {op}({name} = ...).{others} |  |
| `op.param-type` | error | `{name}` should be {want}, got {got}. | Write it like this: run {op}({name} = {sample}). |  |
| `op.param-unknown` | error | `{name}` is not a parameter of `{op}`. | {dym} {list} | Change `{name}` to `{best}`. |
| `pattern.bad` | error | The pattern "{pattern}" is not valid: {why}. | In a pattern # is a digit, @ a letter, ? any character, * any run, [A-C] one of a set; write \# \* \? \[ for the sign itself. |  |
| `plant.flow-nothing` | error | The flow source matches no pipe, valve or other distribution element. | Check the name in `use plant flow from ...`, or use `select ...` to see what it matches. |  |
| `plant.inferred` | warning | This model has no ports, so connections are worked out from ends that touch within {mm} mm ({links} links). | Check the result on a run you know. Change the distance with: use plant tolerance 50 mm. |  |
| `plant.no-direction` | error | `{word}` needs to know which way the flow goes, and this model does not say (it has no ports with a flow direction). | Say where the flow starts, at the top: use plant flow from where name = "P-101A". `connected to` works without it. |  |
| `plant.nothing-connected` | warning | Nothing is connected to these {count} elements. | Only distribution elements (pipes, ducts, fittings, valves, pumps and the like) have connections; these are {classes}. |  |
| `revision.deleted-not-here` | error | `{stmt} deleted` cannot work: deleted elements are not in this model. | They can be counted and listed: the count of deleted, repeat for each change in changes where category = "deleted". |  |
| `revision.deleted-nothing` | warning | `{stmt} deleted` has nothing to act on: deleted elements are not in this model, and drawing them as ghosts is not built. | Count them or list them: the count of deleted, repeat for each change in changes where category = "deleted". |  |
| `revision.earlier-not-found` | error | I cannot find the earlier model "{name}". | {list} On the command line give the file with --earlier. |  |
| `revision.no-earlier` | error | `{word}` needs an earlier model to compare with, and none is named. | Add a line at the top: use revision "earlier.ifc". | Add the line. |
| `revision.pending` | info | The comparison with the earlier model runs when the script runs, so `{what}` is not checked yet. | Press Run, or Check with data, to work it out now. |  |
| `scan.no-cloud` | error | `scan deviation` needs a point cloud, and none is open. | Open a point cloud and align it, then run the script again. |  |
| `scan.not-computed` | error | `scan deviation` is not built yet: the point cloud does not say which element each point belongs to. | The deviation colours of the point cloud tool are available; per element numbers are not. |  |
| `script.thrown` | error | {text} | The script raised this error itself with `throw`. |  |
| `select.field-unknown` | warning | No element matches, and no column is called `{name}`. | {dym} The columns include {list}. | Change `{name}` to `{best}`. |
| `select.nothing-matched` | warning | No element matches these elements, so nothing is {done}. | Check the elements after `{stmt}`. |  |
| `shots.conflict` | error | A named view sets the direction, so `{word}` cannot be given with it. | Write camera {name} to turn to the view, or camera azimuth ... elevation ... for your own angles. `roll`, `distance`, `lens` and `fov` can go with a view. |  |
| `shots.empty` | error | A camera statement needs an angle or a named view. | For example: camera azimuth 45 elevation 30, or camera top fit selection. |  |
| `shots.expected` | error | Expected an angle word or a named view, found {found}. | {dym} The words are azimuth, elevation, distance, roll, lens, fov, over, fit, and the views top, bottom, front, back, left, right and iso. |  |
| `shots.fit-needs-view` | error | `fit` needs a named view. | For example: camera top fit selection. With angles, use `fly to <elements>` to frame things. |  |
| `shots.fit-what` | error | Expected `selection` or `model` after `fit`, found {found}. | For example: camera iso ne fit model. |  |
| `shots.lens-and-fov` | error | `lens` and `fov` both set the field of view. | Give one of them. |  |
| `shots.range` | error | The {what} {value} is outside {min} to {max} {unit}. | {rule} |  |
| `shots.twice` | error | `{word}` is given twice in this camera statement. | Give each angle once. |  |
| `shots.unknown-view` | error | "{name}" is not a named view. | {dym} The views are top, bottom, front, back, left, right and iso (iso ne, iso nw, iso se, iso sw). |  |
| `syntax.expected-word` | error | Expected `{word}` after {after}. | For example: within 2 m of class IfcStair, or near class IfcStair within 2 m. |  |
| `syntax.more-errors` | info | and {n} more. | Fix the first ones; the rest may go with them. |  |
| `syntax.throw-bare` | error | `throw` alone raises the caught error again, so it goes inside a `catch`. | Write `throw "text"` to raise a new error anywhere. |  |
| `syntax.unexpected` | error | I did not expect {word} here. | {dym} {usage} | Change to `{best}`. |
| `syntax.unknown-statement` | error | I do not know the statement `{word}`. | {dym} | Change to `{best}`. |
| `unit.kind-mismatch` | error | {a} cannot be {how} {b}. | Use units of one kind: m, cm, mm for lengths, m2 for areas, m3 for volumes, kg for masses. |  |
| `unit.not-here` | error | A number with a unit such as `{text}` cannot stand here. | Units work in conditions and values: if property "Pset_Door.Width" of it >= 900 mm then. Elsewhere write a plain number. |  |
| `value.length-not-here` | error | A distance such as `{text}` cannot stand here. | Write a plain number; distances belong after `within`, `radius` and the like. |  |
| `value.length-unit-missing` | error | A distance needs a unit: {n} what? | Write {n} mm, 2 cm or 0.02 m. |  |
| `value.length-unit-unknown` | error | I do not know the distance unit `{unit}`. | Distances are in m, cm or mm. |  |
| `value.time-unit-missing` | warning | A time needs a unit: {n} what? | Write {n} {sec} or {n} {min}; a plain number still counts as seconds, but the unit makes the script clear. | Add `{sec}`. |
| `zones.bad-size` | error | The {what} of "{name}" must be {rule}. | For example: {example}. |  |
| `zones.expected` | error | Expected {what}, found {found}. | {example} |  |
| `zones.no-anchor` | warning | Nothing is at the anchor of "{name}", so the zone is not drawn. | Check the elements after `around`: {example}. |  |
| `zones.not-measurable` | error | `inside zone "{name}"` cannot be worked out: {why}. | Anchor the zone on elements of the model, or on a point, so the shape is known when the script is checked. |  |
| `zones.too-many` | error | There are already {max} zones at this point of the script; "{name}" would be one more. | Take some away first: remove zone "Name", or remove zones. |  |
| `zones.unknown` | error | There is no zone called "{name}" at this point of the script. | {dym} A zone exists from its `zone` line until `remove zone`. |  |
<!-- errors:end -->
