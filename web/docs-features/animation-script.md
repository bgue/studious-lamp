# Animation script

A short text that animates the model: camera moves, settings, showing and hiding elements with fades, selection and captions, and,
for a 4D plan, the schedule with its explode, section box and tint.
Write it in the **Script** tab of the right sidebar (`src/plugins/animScript.ts`, `src/anim/scriptPanel.ts`). The language is plain
English in the style of HyperTalk, small and strict. It compiles to a **score** (`src/anim/score.ts`), the timeline format that the
score player plays, so a script plays, records and restores the view the same way as a fly-through of the Views tab.

```
-- A walk around the pumps
mode ghost
fly to class IfcPump over 3 seconds
together
  orbit 120 degrees about class IfcPump over 6 seconds
  caption "Four pumps" "Seen from every side" for 6 seconds
end together
select nothing
```

**See also:** the [formal grammar](animation-script-grammar.md) (EBNF, limits, timing rules) and the
[guide for coordinators](animation-script-guide.md) (first steps, recipes, reading the errors).

## How time works

- Statements run in order. **Each starts when the one before it has ended.**
- Fly, orbit, `set ... over`, `fading`, caption, label, hover and wait last their time. Mode, apply preset, select and a plain
  show or hide are instant and take no time.
- `caption`, `label` and `hover` last 3, 3 and 2 seconds unless `for N seconds` says otherwise, and the next statement waits for them.
  Put them in a `together` block to run them beside a camera move.
- `together` starts every statement inside at the same moment; the block lasts as long as its longest statement.
- Keywords ignore case. A comment starts with `--` or `#` and runs to the end of the line (also glued to a number: `5--3` is a 5 and a comment). One statement per line; indentation is free.
  Text goes in "double quotes". A number may carry `s`, `sec`, `secs`, `second` or `seconds` (`2s`, `2 seconds`); durations are in seconds or minutes (`wait 2 minutes`); a time with no unit still counts as seconds but gets a warning, and a statement cannot continue on the next line.
- 4D: `schedule` does not wait, and `at date` / `at milestone` put the statements after them at that moment of the plan's clock, even
  before the end of earlier ones (see the [grammar](animation-script-grammar.md#31-the-4d-statements) and chapter 12 of the guide).
- `if`, `repeat while|until|with` and your own commands (`on` handlers, `function`s) are decided when the script compiles, over numbers,
  text, names, the model (`the count of <elements>`, `there are <elements>`) and the plan; the score stays a fixed timeline. A handler's
  statements start where it is called and take time like inline statements.
- Issues and drawings are hidden while a script plays (the player does that). A script shows them only when it says so (`show issues`,
  `show drawings`); they come back as they were when playback ends.
- Limits: a script runs at most 1 hour, makes at most 5000 steps, runs a loop at most 500 times and at most 20000 statements in all.
  Calls of handlers and functions nest at most 16 deep.

## Statements

<!-- statements:start -->
### Camera

- `fly to <elements> [over N seconds] [ease in|out|in out|linear] [margin N]`: Move the camera to frame the elements. Lasts 2 seconds unless told. Margin 1 to 6 is the room around them.
- `fly to view|shot "<name>" [over N seconds] [ease ...]`: Move the camera to a saved view (a shot) of the Views tab. `shot` and `view` mean the same.
- `orbit N degrees [about <elements>] [over N seconds] [ease ...]`: Turn the camera around the elements, or around the model. Lasts 3 seconds unless told.

### Look

- `set <path> to <value> [over N seconds] [ease ...]`: Change one setting by its parameter path. Numbers blend over the time; on, off and text switch at its end.
- `mode ghost|solid|radiograph|glow|cutaway|see-through`: Switch to a mode of the top bar. Instant.
- `apply preset "<id or name>"`: Apply a built-in or saved preset. Instant.

### Visibility

- `show <elements> [fading over N seconds]`: Show hidden elements, with a fade or at once. `show everything` brings back all.
- `hide <elements> [fading over N seconds]`: Hide elements, with a fade or at once.
- `isolate <elements> [fading over N seconds]`: Show only these elements and hide the rest.

### Selection and notes

- `select <elements> | select nothing`: Select elements, or clear the selection. Instant.
- `caption "Title" ["More text"] [for N seconds]`: Show a caption. Lasts 3 seconds unless told, and the next statement waits for it.
- `label <elements> with <field>, <field> [for N seconds]`: Pin a tag to each element (at most 12 show, with "+N more"). Fields: name, class, storey, material, globalid, type, activity, percent, finish (the last three for 4D), or a property as "Pset_X.Prop". Lasts 3 seconds.
- `hover <elements> [for N seconds]`: Show the hover card of the first element, near it with a leader line. Lasts 2 seconds unless told.
- `export <operator>(name = value, ...)`: Hand out a file: runs an export operator, which only reads and changes nothing stored, so the browser downloads it (one file, or one zip when there are several). The one export operator of a script is issues.overhead: the overhead plan of the issues as SVG or HTML, for a subset (where, near and radius, region, level) or one file per value (splitBy). Run is for read and view operators and refuses an export.
- `run <operator>[(name = value, ...)]`: Run a read or view operator of the registry, such as model.info or select.where. Instant. Operators that change stored data cannot run from a script. The pins of the issues: issues.pinsColour(by = "Type"), issues.pinsHide(where = "Type = 'RFI'"), issues.pinsShow, issues.pinsOnly, issues.pinsReset, issues.filter.
- `log "<text>" [& <more>]`: Write a line to the browser console while the script plays: [script], the simulated clock (hh:mm:ss) and the text. Join text with &, as in a caption. Instant.

### Timing and variables

- `wait N [seconds]`: Do nothing for a time.
- `together ... end together`: Start the statements inside at the same moment. The block lasts as long as the longest.
- `repeat N times ... end repeat`: Run the statements inside again and again. `index` counts from 1. At most 500 times.
- `repeat for each element in <elements> ... end repeat`: Run the statements once for each element. `it` is the element. At most 500 elements.
- `repeat for each set in sets ... end repeat`: Run the statements once for each stored selection set. `it` is the set.
- `repeat for each item|word|line|char <name> in <text> ... end repeat`: Run the statements once for each piece of a text: items are between commas, words between spaces, lines between line breaks. The name holds the piece. At most 500 times.
- `set the random seed to N`: Start the random numbers of random() and random(n) from seed N. Without it the seed comes from the script text, so the same script always gives the same film.
- `add <number> to <name> | subtract <number> from <name>`: Change a number you `put`: add 1 to count. The name must hold a number already. Instant.
- `put <value> into <name>`: Keep a number, text ("a" & b joins text), a yes/no, a list [1, 2] or a record {name: "Wall"} under a name. Use the name wherever a number goes. Signs: + - * / and ( ).
- `put <value> into item <n> of <list> | put <value> into the <field> of <record> | put <value> into field "<name>" of <record>`: Change one item of a list or one field of a record (a new field is added). The list or record in the name is replaced by a changed copy, so nothing else that holds it changes. Item -1 is the last. Places nest: item 2 of the rows of data.
- `append <value> to <list> | prepend <value> to <list>`: Add an item at the end or the front of a list. A list holds at most 10 000 items.
- `insert <value> into <list> at <n>`: Put an item into a list so that it becomes item n (1 is the front, the length plus 1 the end).
- `delete item <n> of <list> | delete field "<name>" of <record>`: Take one item out of a list, or one field out of a record.
- `repeat for each <name> in <list> | repeat for each <key>, <name> in <record>`: Run the statements once for each item of a list (the name holds it, `index` counts from 1) or each field of a record (the key and the value). At most 500 times in a film.

### Decisions, loops and your own commands

- `if <condition> then ... [else if <condition> then ...] [else ...] end if`: Run the statements of the first branch whose condition is true. Decided when the script compiles, so the timeline has no branches. Conditions: = <> < > <= >= on numbers and text (text ignores case), `is` and `is not` (the same as = and <>), is empty, is unknown (a property the viewer cannot know), is a number, is one of "A", "B", name matches "D-###" (# digit, @ letter, ? one character, * any run, [A-C] a set; matches exactly cares about case), numbers with units (900 mm, 2.1 m, 12 m2, 0.5 m3, 30 kg are SI; x in mm converts), fire ratings ("REI 90" >= "EI 60" compares minutes; the minutes of "1 h"), and, or, not, ( ), the count of <elements>, there are <elements>.
- `if <condition> then <statement>`: The one-line form: one plain statement, no `end if`.
- `repeat while <condition> ... end repeat`: Run the statements again and again while the condition is true. Something inside must change what it tests. At most 500 times, then an error names the line.
- `try ... catch [<name>] ... end try`: Run the first part; when it has a run-time error (a refused operator too, whatever `on error` says), the part after `catch` runs instead. The name, and `the error`, hold a record: message, code, line and op (when an operator refused). Syntax errors, the checks before a run, the limits and Stop are not caught.
- `throw "<text>" | throw   (alone, inside a catch)`: Raise an error with code script.thrown. `throw` alone inside a `catch` raises the caught error again.
- `repeat until <condition> ... end repeat`: Run the statements again and again until the condition becomes true.
- `repeat with <name> from <a> to|down to <b> [by <step>] ... end repeat`: Count from a to b (or down). The name holds the count and is given back after the loop. At most 500 times.
- `on <name> [param, param] ... end <name>`: Define your own command (a handler). Call it as a statement: name value, value. Its statements go on the timeline where it is called. Parameters and names it `put`s are its own; it can read the script's names. It may stand anywhere at the top level.
- `<name> [value, value]`: Call a handler: its statements run here, one after the other, with the values as its parameters. Calls may nest up to 16 deep (recursion).
- `function <name> [param, param] ... return <value> ... end <name>`: Define a function: it works out a value and gives it back with `return`. Use it in an expression: name(value, value). A function computes only; it does not move the camera or wait.
- `return [<value>]`: Inside a function: give the value back and stop. Inside a handler: stop early (no value).
- `exit repeat`: Leave the loop that holds it, at once. An error outside a loop.
- `next repeat`: Skip the rest of this round of the loop and go on with the next one.
- `exit <handler name>`: Leave the handler it stands in (the name must be that handler's own). Like `return` in a handler.

### Reusable scripts

- `param <name> default <"text"|number|yes|no>`: Declare a value the person can change without editing the script: the Parameters form of the Script tab, xray-4d render --param, xray-pack --script-param. Top level only. The name works like a name you `put`.
- `use "<saved script>"`: Pull in the handlers and functions (only those) of another saved script of the Script tab, by name. A script that uses itself in a circle, or a missing script, is an error. A handler of this script wins over one of the library, with a warning. Top level only.
- `global <name>[, <name>]`: Inside a handler or function: use the script's own name of that spelling instead of a new local one, so a change made inside stays after it ends.

### Tasks

- `script task   (the first line)`: Makes the script a task: it runs one statement after another on the open viewer, can change stored data and ask questions. A task has no timeline, so it cannot be recorded.
- `run <operator>(...) [into <name>]   then: the result, the error, the <field> of the result`: In a task, run now and wait. The result is text (a list is lines, a record is key: value lines). A refusal stops the task unless `on error continue`.
- `on error continue | stop on error`: In a task: carry on after a refused operator (the error holds the message), or stop at it again (the default).
- `ask "<question>" [default "<text>"]`: In a task: ask for a line of text; it holds the answer. Without a person the default is used, or the task stops.
- `answer "<text>" [with "<button>", "<button>"]`: In a task: show buttons; it holds the one chosen.
- `confirm "<text>"`: In a task: ask yes or no; it holds yes or no.
- `stop task ["<message>"]`: In a task: end the run here, with an optional message. Not a failure.
- `value "<key>" of <x> | put <v> into value "<key>" of <x> | the keys of <x>`: Key-value text: lines of key: value (a record works too). Read one, set one, or list the keys (one per line, so a loop can walk them; a record gives a list).
- `check "<rule>" for each <word> in <elements> [as warning] ... where <condition> ... expect <condition> [else "<reason>"] ... end check`: In a task: a rule. Every element goes through the lines; `it` and the word are the element. A `where` that is false leaves the element out (not applicable). The first `expect` that is false gives the result fail (warning with `as warning`) and its reason, else the text of the condition. A value the viewer cannot know makes the element "not checked"; a run-time error is that element's result `error` and the others go on. Other statements may stand between the lines. Results: the Script tab, `the results of check "<rule>"`, `the checks`, `failures of check "<rule>"`, `report.write`, `xray check`.

### Playback

- `show|hide issues|drawings   (or: issues and drawings)`: Show or hide the issue pins and the drawings during playback. Both are hidden while a script plays unless it shows them, and come back as they were afterwards. Instant.
- `fade new elements over N seconds | fade new elements instantly`: Set how long elements that appear or disappear from here on fade (show, hide, schedule activities). Instantly is 0.

### Issue rounds

- `repeat for each issue [in issues] [where <criteria>] [in order of nearest|priority|number|route] ... end repeat`: Run the statements once for each issue that has a pin. `it` is the issue: the title, type, status, number, priority and level of it, and property "Set.Prop" of it, read in captions and conditions. The criteria work as for every other collection over the fields title, status, number, priority, level and type (`where status = "open" and priority = High`); the older form, the text of the Issues filter in quotes (`where "Type = 'Inspection'"`), still works. Order: nearest (a nearest-neighbour route from the camera), priority (most urgent first), number (the default) or route (an efficient walk: level by level, each level a short path made with nearest neighbour and 2-opt, between levels by the nearest stair, ramp or ladder; the line `route:` in the console gives the length and the time). At most 500. A script with issue statements shows the pins, as if it began with `show issues`.
- `walk to issue <it|number> [at N metres per second | over N seconds]`: An inspector marker (a dot with its heading) walks in a straight line on the plan to the pin, leaving a fading trail; the 3D camera follows behind and above at eye height. The pace is 1.4 metres per second, but a walk is sped up so that it lasts at most 12 seconds; `at` or `over` give exact timing. The plan and the 3D view show it in the split screen, in the overhead plan, and in the plain 3D view.
- `cut levels on|off|auto`: While a round walks a level, also cut the 3D view with the section box: its top is the next storey's floor (the top storey: its floor plus 1.8 m, to look under a pitched roof). auto, the default, does it for buildings only; a plant keeps its open steel. The section box is put back when the script ends or stops. The plan is always cut at the level.
- `speed up N times`: Play the whole film N times faster (0.1 to 100). The simulated clock (`the elapsed time`, the walked distance, the lines of the console) stays real: walking at 1.4 metres per second plus the examining times. Without it, a film of more than 2 minutes is fitted to about 100 seconds; `speed up 1 times` keeps real film time.
- `fly to issue <it|number> [over N seconds]`: Fly the camera to the issue: its own viewpoint when it has one, else a frame of its pin. Lasts 2 seconds unless told.
- `examine issue <it|number> [for N seconds]`: Ring and pulse the pin in the plan and in 3D, and show a caption with its number, type and title. Lasts 3 seconds unless told.
- `set status of issue <it|number> to "<status>"`: Simulated: the pin takes the colour of the status (closed green with a tick, in progress amber) and the counter on the screen reads "Closed 12 / 58". Only while the script plays: when it ends or is stopped every issue is as it was. Nothing is written to the issues. Instant.
- `complete issue <it|number>`: The same as setting the status to "Closed" (simulated, instant).

### 4D schedule

- `schedule "<plan>" [view planned|actual|variance] [from "<date>"] [to "<date>"] [over N seconds] [fade N seconds]`: Play a 4D plan by name over a time (default: the plan's film length). It runs in the background: the statements after it start with it. View, from and to go to the step for the host to rebuild the plan with. Fade is how long a new element fades in.
- `at date "<YYYY-MM-DD[THH:MM]>"`: The statements after it start when the running schedule reaches that date, whether or not the ones before have ended.
- `at milestone "<name>"`: The statements after it start when the running schedule reaches that milestone.
- `tint <elements> <#rrggbb|colour name|off> [fading over N seconds]`: Colour elements, with a fade or at once; `off` takes the tint away. Names: red, orange, yellow, green, teal, cyan, blue, indigo, purple, magenta, pink, brown, grey (or gray), white, black.
- `explode storeys|radial [by N] [over N seconds]`: Move the storeys apart (or push every element out from the centre). By is the factor (default 1). Lasts 2 seconds unless told.
- `collapse [over N seconds]`: Bring an exploded building back together. Lasts 2 seconds unless told.
- `focus <elements> | focus nothing`: Set the x-ray focus: what stands in front of these elements ghosts. `focus active` follows the active work of the schedule; `focus nothing` gives the focus back to the selection. Instant.
- `section box around <elements>|storey "<name>" [over N seconds]`: Clip the model to a box around the elements or a storey. Lasts 1.5 seconds unless told.
- `section box off [over N seconds]`: Take the section box away, opening it out over the time.
<!-- statements:end -->

`ease` takes `in`, `out`, `in out` or `linear`; the default is `in out` for camera moves and for numbers that blend.

### Values and text

Expressions (`put`, `if`, captions, arguments) can read the model and work on text and numbers. All of it is worked out when the script compiles; see the [guide](animation-script-guide.md), chapters 14 and 15, and the [grammar](animation-script-grammar.md).

<!-- expressions:start -->
- `the name|class|storey|type|globalid|material of <element>`: A fact of an element, as text; empty when the element has none. The element is `it` inside `repeat for each element`, or a GlobalId in text.
- `property "<Pset.Prop>" of <element>`: A property of an element: text, a number or yes/no; empty text when the element has none.
- `element "<GlobalId>" | storey "<name>" | set "<name>" | system "<name>" | view "<name>" | file "<name>" | issue <number> | the model`: An object of the model that you can name and ask. A name the model does not have is an error, with the names it has. As text it shows its name; `=` against text compares the text, between two objects it compares which thing it is.
- `the name|class|globalid|material|storey|type|file|height|width|depth|volume of <element> | the name|elevation|elements of <storey>`: Facts of an object. Height, width and depth are the sizes of its box and take a unit (`the height of it in mm`). A storey, type, set, system, view, file and issue also give `the elements of` them.
- `the host|fillers|openings|parent|parts|connected|systems of <element>`: Relations of an element: the wall that holds a door (host), the doors and windows in a wall (fillers), how many openings it has, the aggregate it belongs to and the parts of one, what is connected to it, its systems. One-valued ones are empty when there is none; many-valued ones are lists, for `repeat for each door in the fillers of it`.
- `node "<path or name>" | node key "<key>" | the nodes | the node of <element>`: Source tree: a node of the upstream tree that is loaded from its .tree.json. Its facts are name, kind, id, key, path, file, parent, children and elements (the elements of it and everything below); `property "Fire Rating" of n` reads an upstream property. Without the tree each of these says it needs the source tree.
- `the results of check "<rule>" | the checks`: What check blocks found, once the block has ended. The results of a rule are a list of records (rule, globalid, name, class, result, reason, line); the checks are a list of records, one per rule (rule, severity, pass, fail, warning, notChecked, error, total).
- `the names|globalids|classes|storeys|types of <elements>`: The values of many elements as comma-separated text (empty ones left out), at most 500. Use it with `repeat for each item`.
- `<a> contains|begins with|ends with <b> | <a> is [not] in <b>`: Text tests for conditions, without regard to case. `a is in b` is true when b contains a.
- `<a> & <b> | <a> && <b>`: `&` joins text; `&&` joins with one space between.
- `item|word|line|char <n> [to <m>] of <text>`: A piece of a text. Items are between commas (spaces around them dropped), words between spaces, lines between line breaks. Counting starts at 1; past the end gives empty text. Ranges join the pieces again.
- `the number of items|words|lines|chars in <text>`: How many pieces a text has.
- `sort items|words|lines of <text> [descending] [numeric]`: The pieces in order, as text. Alphabetical without regard to case ("Level 2" before "Level 10"); `numeric` sorts as numbers.
- `[a, b, c] | {key: v, "other key": w} | [ ] | { }`: A list (ordered, any values, nested) and a record (text keys to values, in the order written). Both are values: put them in a name, pass them to a call, give them to an operator parameter. They are never changed in place: a change makes a copy. At most 10 000 items, 1 000 fields, 16 levels.
- `item <n> of <list> | item -1 of <list> | items <n> to <m> of <list> | the first|last of <list> | the number of items in <list>`: The items of a list: counting from 1, from the end with a minus sign, a range as a list. A place past the end gives empty text (and a warning in a film). On a text the same words keep their old meaning.
- `the <field> of <record> | field "<name>" of <record> | the keys|values of <record> | <record> has field "<name>"`: The fields of a record. A field it does not have gives empty text (and a warning in a film). `field k of r` takes the name from a name that holds it.
- `<list> contains <v> | <v> is [not] in <list> | <list> = <list>`: Look for an item, or compare two lists or records part by part (text without regard to case). On a text, `contains` still looks for a piece of text.
- `sort <list> [descending] [numerically] [by <field>]`: The list in order: numbers as numbers, text alphabetically without regard to case ("Level 2" before "Level 10"); a list of records by a field with `by`. A new list; `sort items of <text>` still gives text.
- `list(...) reverse(l) unique(l) join(l, sep) split(text, sep) sum(l) min(l) max(l) count(l) keys(r) values(r) json(x) fromJson(text)`: Functions of lists and records. `join` writes the items as text; `split` is its opposite; `json` and `fromJson` turn a value into JSON text and back.
- `the title|type|status|number|priority|level of it | property "<Set.Prop>" of it`: A fact of an issue, inside `repeat for each issue`; `the number of it` is the number on the pin, and `the status of it` follows `set status` and `complete` earlier in the script. A property of the Issues table (Field.Specialty) reads as text.
- `the elapsed time | the walked distance`: The simulated clock of an issue round, in seconds, and the metres walked, up to this line: walks count their real time at pace (1.4 metres per second unless `at` or `over`), examining and `wait` their seconds. Worked out when the script compiles.
- `round(x[, digits]) trunc(x) floor(x) ceil(x) abs(x) min(a, b, ...) max(a, b, ...) sqrt(x) number(text)`: Maths on numbers. round goes away from zero at .5. sqrt of a negative is an error.
- `<a> mod <b>   <a> div <b>   <a> ^ <b>   pi`: mod and div (whole division, rounded down) with a zero on the right are errors. ^ is the power, tighter than * and /. pi is 3.14159.
- `random(n) | random()`: A whole number from 1 to n, or a number from 0 up to 1. Seeded: the same script text gives the same numbers every time (set the random seed to change them).
<!-- expressions:end -->

### Elements

Wherever a statement says `<elements>`:

- `where <criteria>`: the [criteria query language](sets-query.md). Text values may be bare words or in double quotes:
  `where class = IfcPump and storey = "Level 2"`, `where name like "P-1%"`, `where "Pset_WallCommon.IsExternal"`. A value with a
  space must be in double quotes. The words `over`, `ease`, `margin`, `fading`, `for`, `with`, `about`, `by`, `then` and `into`
  end the criteria; in a `tint` so does a colour at the end of the line (or before `fading`), as in `tint where class = IfcWall red`.
  `where name contains "xd"` finds the names with that text in them (any case); the text is a value, so quotes are optional
  when it has no spaces. In a condition, `the name of it contains "xd"` is the text test of expressions, not this operator.
- `class IfcPump` or `class IfcPump, IfcValve`: shorthand for the elements of those classes and their IFC subtypes: `class IfcWall` also takes IfcWallStandardCase and IfcWallElementedCase, `class IfcBuildingElement` every wall, slab, door and the rest. `where class = "IfcWall"` is that class alone.
- `set "Name"`: the members of a stored selection set ([sets-query.md](sets-query.md)).
- `the selection`, `everything`, `it`, `elements "gid1", "gid2"` (by GlobalId).
- `everything except <elements>`: all the elements but those, as in `hide everything except class IfcSlab`.
- Parentheses group: `(class IfcSlab) within 1 m of class IfcStair`.
- **Relations** narrow the elements before them: `class IfcSlab within 1 m of class IfcStair` keeps the slabs whose bounding boxes lie within 1 metre of a stair (touching is 0 m); `near class IfcStair within 1 m` says the same the other way round. Relations can be chained, and extensions add their own (`connected to`, `inside zone`, ...). A relation word ends a `where` only outside parentheses, only when no value is due, and only with its partner word, so `where connected = true` and `where name = within` stay criteria.
- **Distances** need a unit: `2 m`, `20 cm`, `20 mm` (also `metres`, `meters`), or glued, `2m`. A bare `20` is an error that says so. Seconds stay seconds: `2s`.
- `active`, `completed`, `critical`: 4D, the elements of the running schedule in that state at that moment.
- `the count of` and `there are` take the short forms too: `the count of class IfcDoor`, `there are set "Pumps"`. After a `where`, put the elements in parentheses when more follows: `the count of (where class = IfcDoor and storey = "Level 1") > 3`.

### Objects and relations

Some things of the model can be named and asked as values. They are **objects**: an element, a storey, a type, a set, a system, a view, an issue, a file, a node of the source tree and the model.

| Write | Gives |
| --- | --- |
| `element "2O2Fr$t4X7Zf8NOew3FLOH"` | the element with that GlobalId |
| `storey "Level 2"`, `set "Fire doors"`, `system "Heating"`, `view "Entrance"`, `file "arch.ifc"` | that storey, set, system, saved view, file |
| `issue 12` (also `issue "#12"` or a guid) | that issue |
| `node "Clinic.rvt/Level 1/Doors"`, `node "Doors"`, `node key "367888"` | that node of the source tree: by path, by name when only one has it, by its upstream key |
| `the nodes`, `the node of it` | every node (a list); the first node an element is linked from, empty when none |
| `the model` | the model |
| `the storey of it`, `the type of it`, `the file of it`, `the systems of it` | the object an element has (`systems` is a list) |

A name the model does not have is an error before the run, with the names it has (did you mean). Names ignore case. `set "Name"` in an element position stays the stored selection set it was. Without a loaded model, naming an object is an error that says so.

**Text form.** An object shows as text by its name: an element by its name (its GlobalId when it has none), an issue by its title, the others by their name. `=` and `is` between an object and text compare the text (ignoring case), so `if the storey of it = "Level 2"` still works; an element also equals its GlobalId as text, so `if the fillers of wall contains it` finds `it`. Between two objects they compare which thing it is. `json()` writes an object as a record with `kind`, `name` and `key`. Operator parameters get an element's GlobalId, an issue's guid and the name of the others. Objects are plain data: they live in variables of `xray live` between lines.

**Facts** (`the <fact> of <object>`):

- Element: `name`, `class`, `globalid`, `material`, `storey`, `type`, `file`, `height` (the size of its box up), `width` (the larger horizontal size), `depth` (the smaller), `volume`, and `property "Pset.Prop"`. Sizes and volume take units: `the height of it in mm`. Height, width and depth are always these box sizes; to read a property of that name write `property "Height" of it`.
- Node: `name`, `kind`, `id`, `key`, `path` (names joined by `/`), `file` (the root), `parent`, `children`, `elements` (its own and everything below), and `property "Fire Rating" of n`. A tree is loaded from its `.tree.json` (see source-tree.md); without it each node form is an error that says it needs the source tree.
- Storey: `name`, `elevation`, `elements`. Type (a class with one type name, as `the type of it` gives): `name`, `class`, `property "..."` (from the type's own properties; unknown until the full property index has read the file) and `elements`. Set, system, view, file: `name`, `elements`. Issue: `name` (its title), the usual issue facts, `elements` (what its viewpoints select). The view's elements are those visible in it.

**Relations of an element:** `host` (the wall of a door), `fillers` (the doors and windows in a wall), `openings` (a number), `parent` and `parts` (aggregates), `connected` (by ports), `systems`, and `the elements of <object>`. A one-valued relation with nothing gives empty text; a many-valued one gives a list: `repeat for each door in the fillers of it`, `the count of doors`, `the number of items in the parts of it`.

**In an element position** (select, tint, isolate, show, hide, label, section box, fly to, the count of) you can give an object or a list of objects: `select the host of it`, `isolate (storey "Level 2")`, `hide the fillers of it`. An object gives itself or, if it is not an element, its elements; a list gives all of theirs; empty text gives none. In parentheses a value is told from criteria by how it starts: `the <fact> of ...`, an object word with a name (`storey "..."`), or one bare name that holds a value. Anything else in parentheses is criteria as before.

```
repeat for each door in class IfcDoor
  put the host of door into wall
  if the openings of wall > 3 then log "busy wall: " & the name of wall
end repeat
select the elements of storey "Level 2"
```

### Decisions, loops and your own commands

- **Conditions**: `=`, `<>` (also `!=`, `≠`), `<`, `>`, `<=`, `>=` on numbers and text (text ignores case), joined with `and`, `or`, `not` and
  parentheses. `the count of <elements>` is a number; `there are <elements>` / `there is <elements>` is true when it is more than 0
  (`there are no <elements>` the opposite). They need the model. Put a `where` in parentheses when more follows it:
  `if the count of (where class = IfcDoor) > 3 and n > 1 then`.
  `the count of clashes` (also `changes`, `activities`, `systems`, `issues`, `storeys`, `sets`) is the number of rows of that collection, the
  ones a `repeat for each` over it would visit; count the elements of a set with parentheses: `the count of (clashing)`.
- **`if`** `<condition>` **`then`** ... **`else if`** ... **`else`** ... **`end if`**, or the one-line `if <condition> then <statement>`.
- **`repeat while|until <condition>`** and **`repeat with i from a to|down to b [by step]`**, closed by `end repeat`. A loop stops with an
  error that names its line after 500 passes in a film, or after `scripts.task.maxSteps` passes in a task (100 000 unless changed). The counter of `repeat with` has its earlier value again after the loop.
- **`on name params ... end name`** defines a handler, called as `name value, value`; **`function name params ... return value ... end name`**
  defines a function, called in an expression as `name(value)`. Definitions may stand anywhere at the top level. Parameters and names a
  handler `put`s are its own; it reads the script's names and `it`, and a `put` inside never changes an outer name. Recursion is allowed up to
  16 calls deep. A function only computes (no camera, wait or caption). A name clash with a statement or reserved word is an error.
- A bare word in a `where` value position that is the name of a variable stands for its value: `where storey = name`.
- **`is` and `is not`** are the same as `=` and `<>`: `if property "Pset_WallCommon.IsExternal" of it is true then`, `if status is not "Closed" then`. `is in` and `is not in` (text tests) and `there is` / `there are` are unchanged.
- **`is unknown`** / **`is not unknown`**: a third state for a property read. A property is *unknown* when the viewer cannot know it: the element has no IFC source to read (a model opened from a format with no IFC file), or the full property index is off, still being read (in a film, which does not wait), or failed, and the key is not among the 24 properties the model keeps. `is unknown` is true then. A property the file has is known, and one the file lacks (with the index ready) is known and empty. Unknown reads as `""` in text, compares as `""`, and `is empty` is false for it, so `if p is empty` never claims "this wall has no fire rating" when the viewer simply could not look. Test `is unknown` first when the answer matters. In a task the property read waits for the index (progress is shown, Stop ends the wait). See [All properties](properties-full.md).
- **`is empty`** / **`is not empty`**: true for `""` (a property the element does not have reads as `""`) and for an empty list or record, whatever type the value is otherwise. A property that is there, a yes/no or a number, is not empty, and `is empty` gives no type error for it (`v = empty` does, for a yes/no value).
- **`is a number`** / **`is not a number`**: a number, or text that reads as one (`"12.5"`). **`is one of "A", "B", "C"`** / **`is not one of ...`** compare like `=`; one list on the right (`is one of names`) stands for its items.
- **`matches`** tests a whole text against a simple pattern, ignoring case (`matches exactly` cares about case): `if the name of it matches "D-###" then`, `"*-EXT-*"`, `"[A-D]##.@"`. In the pattern `#` is one digit, `@` one letter, `?` one character, `*` any run of characters (also none), `[A-C]` or `[XYZ]` one character of a set, and `\#`, `\*`, `\?`, `\[` the sign itself. A number is read as its text. It is safe on a shared page: no regular expression is built from your text, and the work grows only with the length of the text times the length of the pattern. A pattern that is not valid (`"[A-C"`, `"[]"`, `"[C-A]"`, a `\` at the end) is the error `pattern.bad`: before the run when the pattern is written in the script, at run time when it comes from a name. `matches` works in every condition (`if`, `repeat while`, `put`); inside a `where` write the query language's `like` instead.
- **Units on numbers**: in a condition or a `put`, a number may carry a unit, `2.1 m`, `900 mm`, `90 cm`, `12 m2` (or `12 m²`), `0.5 m3` (`m³`), `30 kg` (also `metres`, `meters`, `kilograms`, and glued: `900mm`, `12m2`, `30kg`). It becomes the SI number the viewer keeps (metres, square metres, cubic metres, kilograms), so `property "Qto_DoorBaseQuantities.Width" of it >= 900 mm` compares in metres, and a bare number compares with the SI value as it always did. `x in mm` (also `cm`, `m`, `m2`, `m3`, `kg`) gives the SI number `x` as a number of that unit, for a reason text: `put 0.9 in mm into w` holds 900. `in` binds tighter than `&` and looser than `+` and `-`: `"Width " & w in mm` converts `w`, and `2.1 m + 50 cm in mm` is 2600. A comparison or a `+` or `-` that joins units of different kinds written in the script (`2 m > 3 m2`) is the error `unit.kind-mismatch` before the run; when a side is a name or a property the script cannot know its kind and no check is made. A unit works in full expressions and in the values of a text (`log "w " & w in mm`, a caption); `wait 2kg` is `unit.not-here`; distances after `within` and times (`2s`, `2 seconds`) read as before. A unit follows a number written in the script, so write a sum as `2 m + 50 cm`.
- **Fire ratings** compare by minutes when both sides read as a rating: `EI 60`, `REI 90`, `E 30`, `F60`, `F 60`, `60 min`, `1 h`, `1 hr`, `2 HR`, and the EN 13501-2 forms with a suffix (`EI 30-C`, `EI 30CS`, `EI2 30-Sa`, `EI 60 S200`, `E 30 (o->i)`: the suffix is read and does not count when ratings compare) (write them as text in quotes). `"REI 90" >= "EI 60"` is true; for `>` and `>=` the left rating must also have every letter of the right one (`"E 60" >= "EI 60"` is false), for `<` and `<=` the right one must have every letter of the left; a duration like `1 h` has no letters, so `"1 h" >= "EI 60"` is false. `=` and `is` need the same minutes and the same letters. A plain number is minutes only next to a rating with letters or a duration (`"EI 60" >= 60` is true); `60` against `60` stays a number compare, and text that is not a rating compares as before. `the minutes of "EI 60"` is `60`, and empty text when the value is not a rating.
- **`the count of elements where <query>`** and **`the number of elements where <query>`** are the same as `the count of where <query>`; `the number of elements in class IfcDoor` works too. They use the model the way `repeat for each element` does (a film and a task). Put the elements in parentheses when more follows the `where`: `the number of (elements where class = IfcDoor) is 3`.

### Errors inside a script: try, catch and throw

```xrayanim
try
  run issues.createOn(where = "GlobalId = '" & the globalid of it & "'", title = "No fire rating")
catch problem
  log "Could not make the issue: " & the message of problem
end try
```

- **`try` ... `catch [name]` ... `end try`**: the `catch` part runs when anything in the `try` part has a run-time error: a bad number, a list place that is not there, an operator that was refused (whatever `on error` says), or a `throw`. The code after `end try` runs either way. There is no `finally`.
- **The error** is a record in the `name` and in `the error` while the `catch` part runs: `message`, `code` (the stable code of the message list, for example `value.math`, `list.index-range`, `op.refused`, `script.thrown`), `line`, and `op` (the operator) when an operator refused. After `end try` the name keeps the record and `the error` is what it was before.
- **`throw "text"`** raises an error with the code `script.thrown`, in a task and in a film. **`throw`** alone, inside a `catch`, raises the caught error again (to an outer `try`, or to the end of the script).
- **Not caught**: syntax errors and the check before a run (an unknown name or operator is found there, and also in a film); the limits (statements, passes of a loop, the time of a task); Stop; `stop task`. A script cannot keep itself alive.
- **Films**: errors the compiler finds while it unrolls the loops are caught at compile time, so each pass decides. A task catches at run time. `return`, `exit repeat` and `next repeat` work inside a `try` and a `catch`. Tries nest, and a `try` may stand in a handler or a function.

### Loops over collections

`repeat for each <item> [name] in <collection> [where <criteria>] [in order of <field> [descending]]` ... `end repeat` is one loop for everything a script can walk through. The core collections are `elements` (`repeat for each element in <elements>`), `sets`, `storeys` and `issues`; extensions add their own (clashes, changes, systems, ...). Inside, `it` is the row: `the name of it`, `the elevation of it` read its fields, and an optional name after the item word (`repeat for each storey floor in storeys`) holds it too. A storey is also the elements on it, so `isolate where storey = the name of it` works inside. `where` filters the rows with the [criteria language](sets-query.md) over the fields of the collection; `in order of` takes one of its orders or any field. A loop runs at most 500 times; a longer collection is an error that says how to narrow it. The older forms (`repeat for each element in ...`, `repeat for each set in sets`, `repeat for each issue ...`) work as before.

### Extensions

Some features belong to an extension that a script names once, at the top: `use clash`, `use revision "earlier.ifc"`, `use plant tolerance 50 mm`. The word after `use` is an extension; `use "Name"` in double quotes still loads a saved script. Each extension has its own options and its own page (see the index at the end of the [grammar](animation-script-grammar.md)). Its words are reachable short (`clashes`) and with the extension in front (`clash.clashes`); when two extensions use the same short word the script must say which, and a handler of your own with the same name as a statement wins, with a warning. Data an extension has to work out (clashes, changes) is prepared when you press Run; the editor check leaves such loops unchecked and says so, and **Check with data** works the data out and checks again. Every message has a code; see [animation-script-errors.md](animation-script-errors.md).

### Look statements (syntax)

The look statements are read by the language and played by the look extension: `ghost <elements> [off | by N percent] [fading over N seconds]`, `desaturate <elements> [off | by N percent] [fading ...]`, `highlight <elements> [<colour>] [fading ... | for N seconds]`, `clear look [of <elements>] [fading ...]`, `tint <elements> by <field> [ramp <name> [reversed] | colours <c>, <c> | from A to B | steps N | as categories | as numbers]`, and `legend ["Title"] [with <colour> "label", ...] [for N seconds]` or `legend off`. Without the look extension in the build they report that they are not available.

### Variables and numbers

`put 2 * 1.5 into pause` keeps a number (or text, or a yes/no) under a name; use the name wherever a number goes (`wait pause seconds`). Signs: `+ - * /` and
parentheses. Inside `repeat`, `index` counts from 1. In text, join pieces with `&`: `caption "Pump " & index`. `it` in text is the
set name (in a set loop) or the GlobalId (in an element loop). Names are case-insensitive and cannot be words of the language.

### Settings paths

`set` takes the paths of the parameters document ([docs/SETTINGS.md](../../docs/SETTINGS.md)), for example `cinematic.glowStrength`. The
compiler checks them against the paths of this build when a model is loaded; a path it does not know gives a warning with the
nearest known paths and the player skips it. A setting that is a number blends over the time; on, off and text switch at the end of
the cue.

## What each statement becomes

| Statement | Cue of the score |
| --- | --- |
| `fly to <elements>` | `camera` with `to: { frame: <ref>, margin }`, 2 seconds, `inOut` |
| `fly to view "name"` | `camera` with `to: { view }` |
| `orbit N degrees [about ...]` | `camera` with `to: { orbitDeg, about }`, 3 seconds |
| `set path to value` | `param` with `path` and `to` (number, boolean, text or a list of numbers) |
| `mode m` | `preset` with the id of the built-in preset of the mode (`solid`, `coordination`, `radiograph`, `focus-glow`, `peel-only`) |
| `apply preset "x"` | `preset` with the id (a name is looked up) |
| `show` / `hide` / `isolate` | `visibility` with `show`, `hide`, `isolate` or `showAll`; `dur` is the fading time |
| `select` / `select nothing` | `select` with `elements` or `null` |
| `caption` | `caption` with `title` and `text` |
| `label` | `label` with `elements` and `fields` |
| `hover` | `hover` with `elements` |
| `schedule "plan" ...` | `schedule4d` with `plan: { name }`, the `over` time, and `view`, `from`, `to` when given (for the host to rebuild the plan with), and `fadeIn` for `fade N seconds` |
| `at date` / `at milestone` | no cue: sets the time of the statements after it, through the plan's time map |
| `show` or `hide` `issues` or `drawings` | `overlays` with `issues` and/or `drawings` (booleans); instant |
| `fade new elements over N seconds` / `instantly` | `fadeDefault` with `seconds`; instant |
| `if`, `repeat while`, `until`, `with`, `on` calls | no cue of their own: the compiler works them out and emits the cues of the statements that run |
| `tint <elements> <colour>` | `tint` with `elements`, `colour` (`#rrggbb`, null for `off`), `dur` the fading time |
| `explode` / `collapse` | `explode` with `mode` and `factor`, `collapse`; 2 seconds, `inOut` |
| `focus` | `focus` with `elements` (or null) |
| `run <operator>(...)` | `op` with `op` (the id) and `params`; instant, runs once |
| `export <operator>(...)` | the same `op` cue with `export: true`; the viewer downloads the file (one zip when there are several) |
| `section box ...` | `sectionBox` with `around` (elements, `{ storey }` or null); 1.5 seconds, `inOut` |

Every cue has `line`, the line of the script, which the editor highlights while the cue plays. Elements stay references (a query, a set
name, GlobalIds, the selection) for the player to resolve when playback starts. Only `repeat for each element` needs the model while
compiling: it expands to one pass per element, with `it` as `{ globalIds: [id] }`. Without a model it is an error.

## The HUD

Captions, labels and the hover card are drawn by the HUD layer over the view, not by the player: see [Fly-through, The HUD](flythrough.md#the-hud) for how they look (fade in and out over 0.3 s, word wrap, safe margins, no overlapping tags). The progress bar (chapter marks at the start of each caption and label), the compass and the scale bar come from the HUD settings in the **Fly-through** section of the Views tab (**On-screen display**); they apply to scripts too and are stored with the model's fly-throughs, not in the script.

## The Script tab

Rules that check a model (`check`, `where`, `expect`) are described in [check blocks](script-checks.md): their results, the lines in this tab, `report.write` and `xray check`.

- **Editor** with line numbers and light colours: statement words blue, options purple, text green, numbers orange, comments grey.
  A wavy underline marks the place of an error (red) or a warning (amber). `Ctrl+Enter` runs; Enter keeps the indentation.
- **Problems** list under the editor, live as you type. Each row has line, column, a message and a hint ("Did you mean `fading`?", the
  nearest setting paths, the nearest preset names). A click jumps to the place. The tab button shows the number of errors.
- **Run, Pause, Stop** use the score player. Run first works out the data that extensions need (`use clash`, ...), then compiles. **Check with data** appears when the check left a loop unchecked for that reason; it does the same preparing and checks again. The line being played is highlighted. If the player is not part of the build, Run says so.
- **Examples** menu: a walk around the pumps (process-plant sample), peeling back the slabs storey by storey (synth5k), highlighting each
  selection set with a caption, and changing the look over time.
- **Parameters**: when the script has `param` lines, a small form above Run holds one field for each. The values stay in this browser only (not in share links). **Reset to defaults** clears them. The example "One script, any floor" uses a parameter and the saved library "Floor helpers" (`use`).
- **Saved scripts**: give the script a name and **Save**. Scripts are kept per model (the model identity of
  `src/markup/scope.ts`) in `localStorage["xray.anim.<model>"]`, together with the text you were editing, so a reload brings it back.
- **Record** compiles the script and opens the video export dialog (size, frame rate, quality, format, captions and labels, file name; the
  name of the script is the file name). The export plays the script frame by frame at a fixed step, so the video holds duration x fps frames
  on any machine; the viewer is busy until it ends or you cancel. Fix errors first: Record jumps to the first error instead. See
  [flythrough.md](flythrough.md), Export.
- **Export** downloads the text as `<name>.xrayanim` (plain text, the script itself); **Import** reads such a file (or a `.txt`).
- **Statement reference** with an **Insert example** button for each statement.
- On a phone the right sidebar is a bottom sheet; the tab has one column, 16 px text and large buttons.

Scripts are the person's own text. They are **never** part of the parameters document, share links, saved views or presets, and no
tool copies them anywhere on its own; only the browser's storage and exported files hold them. A packed page carries a script only
when you name its exported file yourself (`xray-pack --scripts a.xrayanim --autoplay script:a`, see [xray-pack.md](xray-pack.md)).

A script of a 4D film can come from the 4D tab: **Open as script** in its film bar loads the film, camera moves included, into the editor under the schedule's name, unsaved.

Command line, interactive: `xray live model.ifc --out DIR` keeps the viewer and the model loaded and runs the script you type, chunk by chunk ([xray-live.md](xray-live.md)).

## For scripts and smoke tests

```js
const r = window.__xrayScript.compile('fly to everything over 3 seconds');  // { score, errors }
window.__xrayScript.run(text);       // compile and play; { ok, message, errors, score }
window.__xrayRecord.run(score, { size: '1280x720', fps: 30, format: 'auto', name: 'tour' });  // export a score as a video (a promise)
window.__xrayScript.list();          // the saved scripts of this model
window.__xrayScript.save('Tour', text);
window.__xrayScript.load('Tour');
window.__xrayScript.compile(text, { params: { floor: 'Level 2' } });  // values for `param` lines; { score, errors, params }
window.__xrayScript.state();         // { errors, playingLine, status, running, ... } once the tab was shown
```

The pure modules are in `src/anim/script/`: `lexer.ts`, `parser.ts` (syntax tree with line and column), `compiler.ts` (tree to score),
`scriptHelp.ts` (this reference), `examples.ts`, `highlight.ts`, `runner.ts`. They use no DOM, no storage and no network, and no `eval`.
`compileScript(text, options)` takes optional `params` (values for `param` lines), `library` (the text of a saved script by name, for `use`), `elementField` (a fact of an element),  `resolve` (query to GlobalIds), `setNames`, `paramPaths`, `presets`, `views` and `plans` (4D plan by name; default: the registry of `src/anim/fourd/plans.ts`) from the app.

Command line: `xray-4d render|pack ... --script film.xrayanim --param name=value` (repeatable) and `--use-dir folder` (libraries for `use`); `xray-pack --scripts ... --script-param name=value`; the skill checker `xrayanim_check.mjs film.xrayanim --param name=value` resolves `use` against files next to the script.
