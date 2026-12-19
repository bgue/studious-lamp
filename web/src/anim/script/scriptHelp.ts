// The statements of the animation script language, each with a one-line description and an example. The editor's reference,
// the docs (docs-features/animation-script.md, kept in step by tests/animscript-docs.test.ts) and the examples menu use this
// list. Pure data: no DOM.

import { extensions, userExtensions } from './ext/registry';
import './ext';

export interface StatementHelp {
  id: string;
  group: 'Camera' | 'Look' | 'Visibility' | 'Selection and notes' | 'Timing and variables' | 'Decisions, loops and your own commands' | 'Reusable scripts' | 'Playback' | 'Issue rounds' | '4D schedule' | 'Tasks';
  /** The statement as written; `[ ]` marks what may be left out. */
  syntax: string;
  /** One line: what it does and how long it lasts. */
  summary: string;
  example: string;
}

export const STATEMENT_HELP: readonly StatementHelp[] = [
  { id: 'fly', group: 'Camera', syntax: 'fly to <elements> [over N seconds] [ease in|out|in out|linear] [margin N]', summary: 'Move the camera to frame the elements. Lasts 2 seconds unless told. Margin 1 to 6 is the room around them.', example: 'fly to class IfcPump over 3 seconds ease in out margin 2.5' },
  { id: 'flyView', group: 'Camera', syntax: 'fly to view|shot "<name>" [over N seconds] [ease ...]', summary: 'Move the camera to a saved view (a shot) of the Views tab. `shot` and `view` mean the same.', example: 'fly to shot "Plant room" over 4 seconds' },
  { id: 'orbit', group: 'Camera', syntax: 'orbit N degrees [about <elements>] [over N seconds] [ease ...]', summary: 'Turn the camera around the elements, or around the model. Lasts 3 seconds unless told.', example: 'orbit 90 degrees about where class = IfcPump over 6 seconds' },
  { id: 'set', group: 'Look', syntax: 'set <path> to <value> [over N seconds] [ease ...]', summary: 'Change one setting by its parameter path. Numbers blend over the time; on, off and text switch at its end.', example: 'set cinematic.glowStrength to 1.2 over 2 seconds' },
  { id: 'mode', group: 'Look', syntax: 'mode ghost|solid|radiograph|glow|cutaway|see-through', summary: 'Switch to a mode of the top bar. Instant.', example: 'mode radiograph' },
  { id: 'preset', group: 'Look', syntax: 'apply preset "<id or name>"', summary: 'Apply a built-in or saved preset. Instant.', example: 'apply preset "Peelback"' },
  { id: 'show', group: 'Visibility', syntax: 'show <elements> [fading over N seconds]', summary: 'Show hidden elements, with a fade or at once. `show everything` brings back all.', example: 'show everything fading over 1.5 seconds' },
  { id: 'hide', group: 'Visibility', syntax: 'hide <elements> [fading over N seconds]', summary: 'Hide elements, with a fade or at once.', example: 'hide class IfcSlab fading over 2 seconds' },
  { id: 'isolate', group: 'Visibility', syntax: 'isolate <elements> [fading over N seconds]', summary: 'Show only these elements and hide the rest.', example: 'isolate set "Pumps" fading over 1 seconds' },
  { id: 'select', group: 'Selection and notes', syntax: 'select <elements>   |   select nothing', summary: 'Select elements, or clear the selection. Instant.', example: 'select where storey = "Level 2"' },
  { id: 'caption', group: 'Selection and notes', syntax: 'caption "Title" ["More text"] [for N seconds]', summary: 'Show a caption. Lasts 3 seconds unless told, and the next statement waits for it.', example: 'caption "The pump room" "Four pumps feed the loop" for 4 seconds' },
  { id: 'label', group: 'Selection and notes', syntax: 'label <elements> with <field>, <field> [for N seconds]', summary: 'Pin a tag to each element (at most 12 show, with "+N more"). Fields: name, class, storey, material, globalid, type, activity, percent, finish (the last three for 4D), or a property as "Pset_X.Prop". Lasts 3 seconds.', example: 'label class IfcPump with name, storey, "Pset_PumpCommon.Reference" for 4 seconds' },
  { id: 'hover', group: 'Selection and notes', syntax: 'hover <elements> [for N seconds]', summary: 'Show the hover card of the first element, near it with a leader line. Lasts 2 seconds unless told.', example: 'hover set "Pumps" for 2 seconds' },
  { id: 'export', group: 'Selection and notes', syntax: 'export <operator>(name = value, ...)', summary: 'Hand out a file: runs an export operator, which only reads and changes nothing stored, so the browser downloads it (one file, or one zip when there are several). The one export operator of a script is issues.overhead: the overhead plan of the issues as SVG or HTML, for a subset (where, near and radius, region, level) or one file per value (splitBy). Run is for read and view operators and refuses an export.', example: 'export issues.overhead(format = "html", where = "Priority = \'High\'", splitBy = "level")' },
  { id: 'run', group: 'Selection and notes', syntax: 'run <operator>[(name = value, ...)]', summary: 'Run a read or view operator of the registry, such as model.info or select.where. Instant. Operators that change stored data cannot run from a script. The pins of the issues: issues.pinsColour(by = "Type"), issues.pinsHide(where = "Type = \'RFI\'"), issues.pinsShow, issues.pinsOnly, issues.pinsReset, issues.filter.', example: 'run select.where(criteria = "class = IfcWall")' },
  { id: 'log', group: 'Selection and notes', syntax: 'log "<text>" [& <more>]', summary: 'Write a line to the browser console while the script plays: [script], the simulated clock (hh:mm:ss) and the text. Join text with &, as in a caption. Instant.', example: 'log "Examining " & the title of it' },
  { id: 'wait', group: 'Timing and variables', syntax: 'wait N [seconds]', summary: 'Do nothing for a time.', example: 'wait 1.5 seconds' },
  { id: 'together', group: 'Timing and variables', syntax: 'together ... end together', summary: 'Start the statements inside at the same moment. The block lasts as long as the longest.', example: 'together\n  fly to class IfcPump over 3 seconds\n  caption "Pumps" for 3 seconds\nend together' },
  { id: 'repeat', group: 'Timing and variables', syntax: 'repeat N times ... end repeat', summary: 'Run the statements inside again and again. `index` counts from 1. At most 500 times.', example: 'repeat 3 times\n  orbit 120 degrees over 2 seconds\nend repeat' },
  { id: 'forEachElement', group: 'Timing and variables', syntax: 'repeat for each element in <elements> ... end repeat', summary: 'Run the statements once for each element. `it` is the element. At most 500 elements.', example: 'repeat for each element in class IfcPump\n  fly to it over 2 seconds\nend repeat' },
  { id: 'forEachSet', group: 'Timing and variables', syntax: 'repeat for each set in sets ... end repeat', summary: 'Run the statements once for each stored selection set. `it` is the set.', example: 'repeat for each set in sets\n  select it\n  caption it for 2 seconds\nend repeat' },
  { id: 'forEachItem', group: 'Timing and variables', syntax: 'repeat for each item|word|line|char <name> in <text> ... end repeat', summary: 'Run the statements once for each piece of a text: items are between commas, words between spaces, lines between line breaks. The name holds the piece. At most 500 times.', example: 'repeat for each item floor in "Level 1, Level 2, Level 3"\n  caption floor for 1 seconds\nend repeat' },
  { id: 'seed', group: 'Timing and variables', syntax: 'set the random seed to N', summary: 'Start the random numbers of random() and random(n) from seed N. Without it the seed comes from the script text, so the same script always gives the same film.', example: 'set the random seed to 7' },
  { id: 'add', group: 'Timing and variables', syntax: 'add <number> to <name>   |   subtract <number> from <name>', summary: 'Change a number you `put`: add 1 to count. The name must hold a number already. Instant.', example: 'put 0 into count\nadd 1 to count\nsubtract 1 from count' },
  { id: 'put', group: 'Timing and variables', syntax: 'put <value> into <name>', summary: 'Keep a number, text ("a" & b joins text), a yes/no, a list [1, 2] or a record {name: "Wall"} under a name. Use the name wherever a number goes. Signs: + - * / and ( ).', example: 'put 2 * 1.5 into pause' },
  { id: 'putInto', group: 'Timing and variables', syntax: 'put <value> into item <n> of <list>   |   put <value> into the <field> of <record>   |   put <value> into field "<name>" of <record>', summary: 'Change one item of a list or one field of a record (a new field is added). The list or record in the name is replaced by a changed copy, so nothing else that holds it changes. Item -1 is the last. Places nest: item 2 of the rows of data.', example: 'put [1, 2, 3] into ids\nput 20 into item 2 of ids\nput {status: "Open"} into row\nput "Closed" into the status of row' },
  { id: 'append', group: 'Timing and variables', syntax: 'append <value> to <list>   |   prepend <value> to <list>', summary: 'Add an item at the end or the front of a list. A list holds at most 10 000 items.', example: 'put [] into ids\nappend 12 to ids\nprepend 3 to ids' },
  { id: 'insert', group: 'Timing and variables', syntax: 'insert <value> into <list> at <n>', summary: 'Put an item into a list so that it becomes item n (1 is the front, the length plus 1 the end).', example: 'put ["a", "c"] into names\ninsert "b" into names at 2' },
  { id: 'delete', group: 'Timing and variables', syntax: 'delete item <n> of <list>   |   delete field "<name>" of <record>', summary: 'Take one item out of a list, or one field out of a record.', example: 'put [1, 2, 3] into ids\ndelete item 2 of ids\nput {a: 1, b: 2} into row\ndelete field "a" of row' },
  { id: 'forEachValue', group: 'Timing and variables', syntax: 'repeat for each <name> in <list>   |   repeat for each <key>, <name> in <record>', summary: 'Run the statements once for each item of a list (the name holds it, `index` counts from 1) or each field of a record (the key and the value). At most 500 times in a film.', example: 'repeat for each v in [1, 2, 3]\n  wait v seconds\nend repeat' },
  {
    id: 'if',
    group: 'Decisions, loops and your own commands',
    syntax: 'if <condition> then ... [else if <condition> then ...] [else ...] end if',
    summary: 'Run the statements of the first branch whose condition is true. Decided when the script compiles, so the timeline has no branches. Conditions: = <> < > <= >= on numbers and text (text ignores case), `is` and `is not` (the same as = and <>), is empty, is unknown (a property the viewer cannot know), is a number, is one of "A", "B", name matches "D-###" (# digit, @ letter, ? one character, * any run, [A-C] a set; matches exactly cares about case), numbers with units (900 mm, 2.1 m, 12 m2, 0.5 m3, 30 kg are SI; x in mm converts), fire ratings ("REI 90" >= "EI 60" compares minutes; the minutes of "1 h"), and, or, not, ( ), the count of <elements>, there are <elements>.',
    example: 'if there are class IfcPump then\n  fly to class IfcPump over 2 seconds\nelse if there are class IfcValve then\n  fly to class IfcValve over 2 seconds\nelse\n  caption "No pumps or valves"\nend if',
  },
  { id: 'ifOne', group: 'Decisions, loops and your own commands', syntax: 'if <condition> then <statement>', summary: 'The one-line form: one plain statement, no `end if`.', example: 'if the count of class IfcPump > 3 then caption "Many pumps"' },
  { id: 'while', group: 'Decisions, loops and your own commands', syntax: 'repeat while <condition> ... end repeat', summary: 'Run the statements again and again while the condition is true. Something inside must change what it tests. At most 500 times, then an error names the line.', example: 'put 1 into n\nrepeat while n < 4\n  caption "Step " & n for 1 seconds\n  put n + 1 into n\nend repeat' },
  { id: 'try', group: 'Decisions, loops and your own commands', syntax: 'try ... catch [<name>] ... end try', summary: 'Run the first part; when it has a run-time error (a refused operator too, whatever `on error` says), the part after `catch` runs instead. The name, and `the error`, hold a record: message, code, line and op (when an operator refused). Syntax errors, the checks before a run, the limits and Stop are not caught.', example: 'try\n  run issues.createOn(where = "class = IfcDoor", title = "No fire rating")\ncatch problem\n  log "Could not make the issue: " & the message of problem\nend try' },
  { id: 'throw', group: 'Decisions, loops and your own commands', syntax: 'throw "<text>"   |   throw   (alone, inside a catch)', summary: 'Raise an error with code script.thrown. `throw` alone inside a `catch` raises the caught error again.', example: 'try\n  throw "No model"\ncatch e\n  log the code of e & ": " & the message of e\n  throw\nend try' },
  { id: 'until', group: 'Decisions, loops and your own commands', syntax: 'repeat until <condition> ... end repeat', summary: 'Run the statements again and again until the condition becomes true.', example: 'put 1 into n\nrepeat until n > 3\n  wait 1\n  put n + 1 into n\nend repeat' },
  { id: 'repeatWith', group: 'Decisions, loops and your own commands', syntax: 'repeat with <name> from <a> to|down to <b> [by <step>] ... end repeat', summary: 'Count from a to b (or down). The name holds the count and is given back after the loop. At most 500 times.', example: 'repeat with i from 1 to 5\n  caption "Level " & i for 1 seconds\nend repeat' },
  {
    id: 'on',
    group: 'Decisions, loops and your own commands',
    syntax: 'on <name> [param, param] ... end <name>',
    summary: 'Define your own command (a handler). Call it as a statement: name value, value. Its statements go on the timeline where it is called. Parameters and names it `put`s are its own; it can read the script\'s names. It may stand anywhere at the top level.',
    example: 'on showFloor name\n  show where storey = name fading over 1 seconds\n  caption name for 2 seconds\nend showFloor\nshowFloor "Level 1"',
  },
  { id: 'call', group: 'Decisions, loops and your own commands', syntax: '<name> [value, value]', summary: 'Call a handler: its statements run here, one after the other, with the values as its parameters. Calls may nest up to 16 deep (recursion).', example: 'on pause n\n  wait n\nend pause\npause 2' },
  {
    id: 'function',
    group: 'Decisions, loops and your own commands',
    syntax: 'function <name> [param, param] ... return <value> ... end <name>',
    summary: 'Define a function: it works out a value and gives it back with `return`. Use it in an expression: name(value, value). A function computes only; it does not move the camera or wait.',
    example: 'function double x\n  return x * 2\nend double\nwait double(1.5) seconds',
  },
  { id: 'return', group: 'Decisions, loops and your own commands', syntax: 'return [<value>]', summary: 'Inside a function: give the value back and stop. Inside a handler: stop early (no value).', example: 'on early n\n  if n > 1 then return\n  caption "small"\nend early\nearly 1' },
  { id: 'exitRepeat', group: 'Decisions, loops and your own commands', syntax: 'exit repeat', summary: 'Leave the loop that holds it, at once. An error outside a loop.', example: 'repeat with i from 1 to 10\n  if i > 3 then\n    exit repeat\n  end if\n  caption "Step " & i for 1 seconds\nend repeat' },
  { id: 'nextRepeat', group: 'Decisions, loops and your own commands', syntax: 'next repeat', summary: 'Skip the rest of this round of the loop and go on with the next one.', example: 'repeat with i from 1 to 5\n  if i = 3 then\n    next repeat\n  end if\n  caption "Step " & i for 1 seconds\nend repeat' },
  { id: 'exitHandler', group: 'Decisions, loops and your own commands', syntax: 'exit <handler name>', summary: 'Leave the handler it stands in (the name must be that handler\'s own). Like `return` in a handler.', example: 'on early n\n  if n > 1 then\n    exit early\n  end if\n  caption "small"\nend early\nearly 1' },
  { id: 'param', group: 'Reusable scripts', syntax: 'param <name> default <"text"|number|yes|no>', summary: 'Declare a value the person can change without editing the script: the Parameters form of the Script tab, xray-4d render --param, xray-pack --script-param. Top level only. The name works like a name you `put`.', example: 'param floor default "Level 1"' },
  { id: 'use', group: 'Reusable scripts', syntax: 'use "<saved script>"', summary: 'Pull in the handlers and functions (only those) of another saved script of the Script tab, by name. A script that uses itself in a circle, or a missing script, is an error. A handler of this script wins over one of the library, with a warning. Top level only.', example: 'use "Floor helpers"' },
  { id: 'global', group: 'Reusable scripts', syntax: 'global <name>[, <name>]', summary: 'Inside a handler or function: use the script\'s own name of that spelling instead of a new local one, so a change made inside stays after it ends.', example: 'put 0 into total\non bump\n  global total\n  add 1 to total\nend bump\nbump' },
  { id: 'taskHeader', group: 'Tasks', syntax: 'script task   (the first line)', summary: 'Makes the script a task: it runs one statement after another on the open viewer, can change stored data and ask questions. A task has no timeline, so it cannot be recorded.', example: 'put 1 into a\nadd 1 to a' },
  { id: 'runInto', group: 'Tasks', syntax: 'run <operator>(...) [into <name>]   then: the result, the error, the <field> of the result', summary: 'In a task, run now and wait. The result is text (a list is lines, a record is key: value lines). A refusal stops the task unless `on error continue`.', example: 'run model.info into info\nlog the name of info\nlog the result' },
  { id: 'onError', group: 'Tasks', syntax: 'on error continue   |   stop on error', summary: 'In a task: carry on after a refused operator (the error holds the message), or stop at it again (the default).', example: 'on error continue\nrun model.info\nstop on error' },
  { id: 'ask', group: 'Tasks', syntax: 'ask "<question>" [default "<text>"]', summary: 'In a task: ask for a line of text; it holds the answer. Without a person the default is used, or the task stops.', example: 'ask "Which level?" default "Level 1"\nput it into level' },
  { id: 'answer', group: 'Tasks', syntax: 'answer "<text>" [with "<button>", "<button>"]', summary: 'In a task: show buttons; it holds the one chosen.', example: 'answer "Close the issues?" with "Close", "Keep"' },
  { id: 'confirm', group: 'Tasks', syntax: 'confirm "<text>"', summary: 'In a task: ask yes or no; it holds yes or no.', example: 'confirm "Go on?"\nif it then log "yes"' },
  { id: 'stop', group: 'Tasks', syntax: 'stop task ["<message>"]', summary: 'In a task: end the run here, with an optional message. Not a failure.', example: 'stop task "Nothing to do"' },
  { id: 'keyValue', group: 'Tasks', syntax: 'value "<key>" of <x>   |   put <v> into value "<key>" of <x>   |   the keys of <x>', summary: 'Key-value text: lines of key: value (a record works too). Read one, set one, or list the keys (one per line, so a loop can walk them; a record gives a list).', example: 'put "a: 1" into x\nput 2 into value "b" of x\nlog the keys of x' },
  { id: 'check', group: 'Tasks', syntax: 'check "<rule>" for each <word> in <elements> [as warning] ... where <condition> ... expect <condition> [else "<reason>"] ... end check', summary: 'In a task: a rule. Every element goes through the lines; `it` and the word are the element. A `where` that is false leaves the element out (not applicable). The first `expect` that is false gives the result fail (warning with `as warning`) and its reason, else the text of the condition. A value the viewer cannot know makes the element "not checked"; a run-time error is that element\'s result `error` and the others go on. Other statements may stand between the lines. Results: the Script tab, `the results of check "<rule>"`, `the checks`, `failures of check "<rule>"`, `report.write`, `xray check`.', example: 'check "Doors in fire walls are rated" for each door in class IfcDoor\n  where property "Pset_WallCommon.FireRating" of the host of it is not empty\n  expect property "Pset_DoorCommon.FireRating" of it is not empty else "The door has no fire rating"\n  expect property "Pset_DoorCommon.FireRating" of it >= property "Pset_WallCommon.FireRating" of the host of it else "Rated lower than its wall"\nend check' },
  { id: 'overlays', group: 'Playback', syntax: 'show|hide issues|drawings   (or: issues and drawings)', summary: 'Show or hide the issue pins and the drawings during playback. Both are hidden while a script plays unless it shows them, and come back as they were afterwards. Instant.', example: 'show issues and drawings' },
  { id: 'fadeNew', group: 'Playback', syntax: 'fade new elements over N seconds   |   fade new elements instantly', summary: 'Set how long elements that appear or disappear from here on fade (show, hide, schedule activities). Instantly is 0.', example: 'fade new elements over 1.5 seconds' },
  { id: 'forEachIssue', group: 'Issue rounds', syntax: 'repeat for each issue [in issues] [where <criteria>] [in order of nearest|priority|number|route] ... end repeat', summary: 'Run the statements once for each issue that has a pin. `it` is the issue: the title, type, status, number, priority and level of it, and property "Set.Prop" of it, read in captions and conditions. The criteria work as for every other collection over the fields title, status, number, priority, level and type (`where status = "open" and priority = High`); the older form, the text of the Issues filter in quotes (`where "Type = \'Inspection\'"`), still works. Order: nearest (a nearest-neighbour route from the camera), priority (most urgent first), number (the default) or route (an efficient walk: level by level, each level a short path made with nearest neighbour and 2-opt, between levels by the nearest stair, ramp or ladder; the line `route:` in the console gives the length and the time). At most 500. A script with issue statements shows the pins, as if it began with `show issues`.', example: 'repeat for each issue in issues where "Type = \'Inspection\'" in order of nearest\n  walk to issue it\n  examine issue it for 3 seconds\nend repeat' },
  { id: 'walkIssue', group: 'Issue rounds', syntax: 'walk to issue <it|number> [at N metres per second | over N seconds]', summary: 'An inspector marker (a dot with its heading) walks in a straight line on the plan to the pin, leaving a fading trail; the 3D camera follows behind and above at eye height. The pace is 1.4 metres per second, but a walk is sped up so that it lasts at most 12 seconds; `at` or `over` give exact timing. The plan and the 3D view show it in the split screen, in the overhead plan, and in the plain 3D view.', example: 'walk to issue it at 1.4 metres per second' },
  { id: 'cut', group: 'Issue rounds', syntax: 'cut levels on|off|auto', summary: 'While a round walks a level, also cut the 3D view with the section box: its top is the next storey\'s floor (the top storey: its floor plus 1.8 m, to look under a pitched roof). auto, the default, does it for buildings only; a plant keeps its open steel. The section box is put back when the script ends or stops. The plan is always cut at the level.', example: 'cut levels off' },
  { id: 'speed', group: 'Issue rounds', syntax: 'speed up N times', summary: 'Play the whole film N times faster (0.1 to 100). The simulated clock (`the elapsed time`, the walked distance, the lines of the console) stays real: walking at 1.4 metres per second plus the examining times. Without it, a film of more than 2 minutes is fitted to about 100 seconds; `speed up 1 times` keeps real film time.', example: 'speed up 4 times' },
  { id: 'flyIssue', group: 'Issue rounds', syntax: 'fly to issue <it|number> [over N seconds]', summary: 'Fly the camera to the issue: its own viewpoint when it has one, else a frame of its pin. Lasts 2 seconds unless told.', example: 'fly to issue it over 3 seconds' },
  { id: 'examineIssue', group: 'Issue rounds', syntax: 'examine issue <it|number> [for N seconds]', summary: 'Ring and pulse the pin in the plan and in 3D, and show a caption with its number, type and title. Lasts 3 seconds unless told.', example: 'examine issue it for 4 seconds' },
  { id: 'statusIssue', group: 'Issue rounds', syntax: 'set status of issue <it|number> to "<status>"', summary: 'Simulated: the pin takes the colour of the status (closed green with a tick, in progress amber) and the counter on the screen reads "Closed 12 / 58". Only while the script plays: when it ends or is stopped every issue is as it was. Nothing is written to the issues. Instant.', example: 'set status of issue it to "In progress"' },
  { id: 'completeIssue', group: 'Issue rounds', syntax: 'complete issue <it|number>', summary: 'The same as setting the status to "Closed" (simulated, instant).', example: 'complete issue it' },
  { id: 'schedule', group: '4D schedule', syntax: 'schedule "<plan>" [view planned|actual|variance] [from "<date>"] [to "<date>"] [over N seconds] [fade N seconds]', summary: 'Play a 4D plan by name over a time (default: the plan\'s film length). It runs in the background: the statements after it start with it. View, from and to go to the step for the host to rebuild the plan with. Fade is how long a new element fades in.', example: 'schedule "Tower A" view actual from "2026-09-01" to "2028-05-30" over 120 seconds fade 0.8 seconds' },
  { id: 'atDate', group: '4D schedule', syntax: 'at date "<YYYY-MM-DD[THH:MM]>"', summary: 'The statements after it start when the running schedule reaches that date, whether or not the ones before have ended.', example: 'at date "2027-01-18"' },
  { id: 'atMilestone', group: '4D schedule', syntax: 'at milestone "<name>"', summary: 'The statements after it start when the running schedule reaches that milestone.', example: 'at milestone "Envelope closed"' },
  { id: 'tint', group: '4D schedule', syntax: 'tint <elements> <#rrggbb|colour name|off> [fading over N seconds]', summary: 'Colour elements, with a fade or at once; `off` takes the tint away. Names: red, orange, yellow, green, teal, cyan, blue, indigo, purple, magenta, pink, brown, grey (or gray), white, black.', example: 'tint critical #e53935 fading over 1 seconds' },
  { id: 'explode', group: '4D schedule', syntax: 'explode storeys|radial [by N] [over N seconds]', summary: 'Move the storeys apart (or push every element out from the centre). By is the factor (default 1). Lasts 2 seconds unless told.', example: 'explode storeys by 1.5 over 2 seconds' },
  { id: 'collapse', group: '4D schedule', syntax: 'collapse [over N seconds]', summary: 'Bring an exploded building back together. Lasts 2 seconds unless told.', example: 'collapse over 2 seconds' },
  { id: 'focus', group: '4D schedule', syntax: 'focus <elements>   |   focus nothing', summary: 'Set the x-ray focus: what stands in front of these elements ghosts. `focus active` follows the active work of the schedule; `focus nothing` gives the focus back to the selection. Instant.', example: 'focus active' },
  { id: 'section', group: '4D schedule', syntax: 'section box around <elements>|storey "<name>" [over N seconds]', summary: 'Clip the model to a box around the elements or a storey. Lasts 1.5 seconds unless told.', example: 'section box around storey "Level 3" over 1.5 seconds' },
  { id: 'sectionOff', group: '4D schedule', syntax: 'section box off [over N seconds]', summary: 'Take the section box away, opening it out over the time.', example: 'section box off over 1 seconds' },
];

/** Values you can compute with: element facts, text tests, lists and chunks, maths. Used wherever an expression goes (`put`, `if`, captions, arguments). */
export const EXPRESSION_HELP: readonly { id: string; syntax: string; summary: string; example: string }[] = [
  { id: 'fact', syntax: 'the name|class|storey|type|globalid|material of <element>', summary: 'A fact of an element, as text; empty when the element has none. The element is `it` inside `repeat for each element`, or a GlobalId in text.', example: 'the storey of it' },
  { id: 'property', syntax: 'property "<Pset.Prop>" of <element>', summary: 'A property of an element: text, a number or yes/no; empty text when the element has none.', example: 'property "Pset_WallCommon.FireRating" of it' },
  { id: 'object', syntax: 'element "<GlobalId>"   |   storey "<name>"   |   set "<name>"   |   system "<name>"   |   view "<name>"   |   file "<name>"   |   issue <number>   |   the model', summary: 'An object of the model that you can name and ask. A name the model does not have is an error, with the names it has. As text it shows its name; `=` against text compares the text, between two objects it compares which thing it is.', example: 'put storey "Level 2" into s' },
  { id: 'objectFact', syntax: 'the name|class|globalid|material|storey|type|file|height|width|depth|volume of <element>   |   the name|elevation|elements of <storey>', summary: 'Facts of an object. Height, width and depth are the sizes of its box and take a unit (`the height of it in mm`). A storey, type, set, system, view, file and issue also give `the elements of` them.', example: 'the height of it in mm' },
  { id: 'relation', syntax: 'the host|fillers|openings|parent|parts|connected|systems of <element>', summary: 'Relations of an element: the wall that holds a door (host), the doors and windows in a wall (fillers), how many openings it has, the aggregate it belongs to and the parts of one, what is connected to it, its systems. One-valued ones are empty when there is none; many-valued ones are lists, for `repeat for each door in the fillers of it`.', example: 'select the host of it' },
  { id: 'node', syntax: 'node "<path or name>"   |   node key "<key>"   |   the nodes   |   the node of <element>', summary: 'Source tree: a node of the upstream tree that is loaded from its .tree.json. Its facts are name, kind, id, key, path, file, parent, children and elements (the elements of it and everything below); `property "Fire Rating" of n` reads an upstream property. Without the tree each of these says it needs the source tree.', example: 'put node "Clinic.rvt/Level 1/Doors" into n' },
  { id: 'checkResults', syntax: 'the results of check "<rule>"   |   the checks', summary: 'What check blocks found, once the block has ended. The results of a rule are a list of records (rule, globalid, name, class, result, reason, line); the checks are a list of records, one per rule (rule, severity, pass, fail, warning, notChecked, error, total).', example: 'item 1 of the checks' },
  { id: 'elist', syntax: 'the names|globalids|classes|storeys|types of <elements>', summary: 'The values of many elements as comma-separated text (empty ones left out), at most 500. Use it with `repeat for each item`.', example: 'the names of class IfcPump' },
  { id: 'textTests', syntax: '<a> contains|begins with|ends with <b>   |   <a> is [not] in <b>', summary: 'Text tests for conditions, without regard to case. `a is in b` is true when b contains a.', example: 'the name of it contains "Fire"' },
  { id: 'join', syntax: '<a> & <b>   |   <a> && <b>', summary: '`&` joins text; `&&` joins with one space between.', example: '"Level" && 2' },
  { id: 'chunks', syntax: 'item|word|line|char <n> [to <m>] of <text>', summary: 'A piece of a text. Items are between commas (spaces around them dropped), words between spaces, lines between line breaks. Counting starts at 1; past the end gives empty text. Ranges join the pieces again.', example: 'item 2 of "a, b, c"' },
  { id: 'number', syntax: 'the number of items|words|lines|chars in <text>', summary: 'How many pieces a text has.', example: 'the number of items in "a, b, c"' },
  { id: 'sort', syntax: 'sort items|words|lines of <text> [descending] [numeric]', summary: 'The pieces in order, as text. Alphabetical without regard to case ("Level 2" before "Level 10"); `numeric` sorts as numbers.', example: 'sort items of "b, c, a" descending' },
  { id: 'listLiteral', syntax: '[a, b, c]   |   {key: v, "other key": w}   |   [ ]   |   { }', summary: 'A list (ordered, any values, nested) and a record (text keys to values, in the order written). Both are values: put them in a name, pass them to a call, give them to an operator parameter. They are never changed in place: a change makes a copy. At most 10 000 items, 1 000 fields, 16 levels.', example: '[1, "two", the name of it]' },
  { id: 'listAccess', syntax: 'item <n> of <list>   |   item -1 of <list>   |   items <n> to <m> of <list>   |   the first|last of <list>   |   the number of items in <list>', summary: 'The items of a list: counting from 1, from the end with a minus sign, a range as a list. A place past the end gives empty text (and a warning in a film). On a text the same words keep their old meaning.', example: 'items 2 to 3 of ["a", "b", "c"]' },
  { id: 'recordAccess', syntax: 'the <field> of <record>   |   field "<name>" of <record>   |   the keys|values of <record>   |   <record> has field "<name>"', summary: 'The fields of a record. A field it does not have gives empty text (and a warning in a film). `field k of r` takes the name from a name that holds it.', example: 'the status of {status: "Open"}' },
  { id: 'listTests', syntax: '<list> contains <v>   |   <v> is [not] in <list>   |   <list> = <list>', summary: 'Look for an item, or compare two lists or records part by part (text without regard to case). On a text, `contains` still looks for a piece of text.', example: '["a", "b"] contains "B"' },
  { id: 'listSort', syntax: 'sort <list> [descending] [numerically] [by <field>]', summary: 'The list in order: numbers as numbers, text alphabetically without regard to case ("Level 2" before "Level 10"); a list of records by a field with `by`. A new list; `sort items of <text>` still gives text.', example: 'sort rows by priority descending' },
  { id: 'listFunctions', syntax: 'list(...) reverse(l) unique(l) join(l, sep) split(text, sep) sum(l) min(l) max(l) count(l) keys(r) values(r) json(x) fromJson(text)', summary: 'Functions of lists and records. `join` writes the items as text; `split` is its opposite; `json` and `fromJson` turn a value into JSON text and back.', example: 'join(unique(["a", "b", "a"]), ", ")' },
  { id: 'issueFact', syntax: 'the title|type|status|number|priority|level of it   |   property "<Set.Prop>" of it', summary: 'A fact of an issue, inside `repeat for each issue`; `the number of it` is the number on the pin, and `the status of it` follows `set status` and `complete` earlier in the script. A property of the Issues table (Field.Specialty) reads as text.', example: 'the title of it' },
  { id: 'simClock', syntax: 'the elapsed time   |   the walked distance', summary: 'The simulated clock of an issue round, in seconds, and the metres walked, up to this line: walks count their real time at pace (1.4 metres per second unless `at` or `over`), examining and `wait` their seconds. Worked out when the script compiles.', example: 'the elapsed time' },
  { id: 'maths', syntax: 'round(x[, digits]) trunc(x) floor(x) ceil(x) abs(x) min(a, b, ...) max(a, b, ...) sqrt(x) number(text)', summary: 'Maths on numbers. round goes away from zero at .5. sqrt of a negative is an error.', example: 'round(2.456, 1)' },
  { id: 'operators', syntax: '<a> mod <b>   <a> div <b>   <a> ^ <b>   pi', summary: 'mod and div (whole division, rounded down) with a zero on the right are errors. ^ is the power, tighter than * and /. pi is 3.14159.', example: '7 mod 3 + 2 ^ 3' },
  { id: 'random', syntax: 'random(n)   |   random()', summary: 'A whole number from 1 to n, or a number from 0 up to 1. Seeded: the same script text gives the same numbers every time (set the random seed to change them).', example: 'random(6)' },
];

/** What `<elements>` can be. */
export const ELEMENT_HELP: readonly { syntax: string; summary: string; example: string }[] = [
  { syntax: 'where <criteria>', summary: 'Elements that match a criteria query. Text values need no quotes unless they hold spaces.', example: 'where class = IfcPump and storey = "Level 2"' },
  { syntax: 'class A[, B]', summary: 'Shorthand for the elements of one or more classes.', example: 'class IfcPump, IfcValve' },
  { syntax: 'set "Name"', summary: 'The members of a stored selection set.', example: 'set "Pumps"' },
  { syntax: 'the selection', summary: 'What is selected at that moment.', example: 'the selection' },
  { syntax: 'everything', summary: 'All elements.', example: 'everything' },
  { syntax: 'it', summary: 'The current element or set inside `repeat for each`.', example: 'it' },
  { syntax: 'elements "id", "id"', summary: 'Elements by GlobalId.', example: 'elements "2O2Fr$t4X7Zf8NOew3FLOH"' },
  { syntax: 'failures of check "<rule>"', summary: 'Tasks: the elements that failed or gave a warning in a check block that has run.', example: 'failures of check "Doors are rated"' },
  { syntax: 'active | completed | critical', summary: '4D: the elements of the running schedule that are being built, are done, or are being built on the critical path, at that moment.', example: 'active' },
];

/** The rules of timing, for the reference. */
export const TIMING_NOTES: readonly string[] = [
  'Statements run in order. Each starts when the one before it has ended.',
  'Fly, orbit, set, fading, caption, label, hover and wait last their time. Mode, apply, select and plain show or hide are instant.',
  'Use `together` to run statements side by side, for example a camera move with a caption.',
  'Keywords ignore case. Comments start with -- or #. One statement per line. Text goes in "double quotes".',
  '`schedule` does not wait: the statements after it start with it. `at date` and `at milestone` put the statements after them at that moment of the schedule (through the plan\'s time map), whether or not the ones before have ended. Explode, collapse and section box last their `over` time; tint lasts its `fading` time.',
  '`if`, `repeat while`, `repeat until`, `repeat with` and your own commands are worked out when the script compiles, from numbers, text, the model (`the count of`, `there are`) and the 4D plan; the result is a fixed timeline. Nothing is decided while it plays.',
  'Names: a handler or function has its own names (its parameters, and what it `put`s); it can read the script\'s names and `it`, but a `put` inside never changes one outside.',
  'Issues and drawings are hidden while a script plays; `show issues` and `show drawings` bring them in, `hide` takes them away. A script with issue statements (`walk to issue`, `examine issue`, ...) shows the pins by itself.',
  'Issue rounds: a walk lasts its distance at 1.4 metres per second, at most 12 seconds unless `at` or `over` says exactly; fly, examine and caption last their time; `set status` and `complete` are instant. Statuses are simulated while the script plays and put back when it ends.',
  'Text, lists and maths are worked out when the script compiles too. `random` is seeded from the script text, so the same script always gives the same film.',
  'A script runs at most one hour, makes at most 5000 steps and loops at most 500 times. Calls of your own commands nest at most 16 deep.',
];

/** The markdown list of the expressions (the docs page holds it between markers). */
export function expressionsMarkdown(): string {
  return EXPRESSION_HELP.map((e) => `- \`${e.syntax.replace(/\s+\|\s+/g, ' | ')}\`: ${e.summary}`).join('\n');
}

/** A markdown reference, the same text as the docs page uses for its statement list. */
export function referenceMarkdown(): string {
  const lines: string[] = [];
  let group = '';
  for (const s of STATEMENT_HELP) {
    if (s.group !== group) {
      group = s.group;
      if (lines.length > 0) lines.push('');
      lines.push(`### ${group}`, '');
    }
    lines.push(`- \`${s.syntax.replace(/\s+\|\s+/g, ' | ')}\`: ${s.summary}`);
  }
  return lines.join('\n');
}

/** The help entries the registered extensions contribute, each with the group of its extension. */
export function extensionHelp(): Array<{ id: string; group: string; syntax: string; summary: string; example: string; ns: string }> {
  return extensions().flatMap((e) => e.help.map((h) => ({ ...h, group: h.group || e.title, ns: e.ns })));
}

/** Markdown of the extension help (appended to the reference by hosts that show extensions). */
export function extensionReferenceMarkdown(): string {
  const lines: string[] = [];
  let group = '';
  for (const h of extensionHelp()) {
    if (h.group !== group) {
      group = h.group;
      if (lines.length > 0) lines.push('');
      lines.push(`### ${group}`, '');
    }
    lines.push(`- \`${h.syntax.replace(/\s+\|\s+/g, ' | ')}\`: ${h.summary}`);
  }
  return lines.join('\n');
}
