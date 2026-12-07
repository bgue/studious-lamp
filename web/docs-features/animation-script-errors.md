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
| `name.ambiguous` | error | `{name}` could be `{a}` or `{b}` here. | Write the full name, or add `use {ns}` at the top to choose it for the whole script. |  |
| `name.namespace-typo` | warning | No column is called `{name}`, so it reads as empty for every element. | {dym} |  |
| `name.shadows-statement` | warning | Your handler `{name}` has the same name as the statement `{usage}`; this script calls your handler. | Rename the handler to use the statement. |  |
| `syntax.expected-word` | error | Expected `{word}` after {after}. | For example: within 2 m of class IfcStair, or near class IfcStair within 2 m. |  |
| `syntax.more-errors` | info | and {n} more. | Fix the first ones; the rest may go with them. |  |
| `syntax.unknown-statement` | error | I do not know the statement `{word}`. | {dym} | Change to `{best}`. |
| `value.length-not-here` | error | A distance such as `{text}` cannot stand here. | Write a plain number; distances belong after `within`, `radius` and the like. |  |
| `value.length-unit-missing` | error | A distance needs a unit: {n} what? | Write {n} mm, 2 cm or 0.02 m. |  |
| `value.length-unit-unknown` | error | I do not know the distance unit `{unit}`. | Distances are in m, cm or mm. |  |
<!-- errors:end -->
