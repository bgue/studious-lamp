# 23A. Scripts that decide: logic, text and reuse

A script from chapter 23 plays every line, in order. Real work needs more. "Show the pumps if there are any." "Visit floors 1 to 5,
but skip a floor with no walls." "Label each wall with its fire rating." "The same film for any floor." Copying lines and editing them
by hand does not scale, and it breaks when the model changes.

## 23A.1 Decide, count and repeat

### The idea

The script looks at the model while you press **Run**, then plays a fixed list of steps. Nothing is decided during playback. So an
`if` is like a person writing a to-do list after looking at the model: the lines that do not apply are never written.

### Try it

Use the **Process plant** sample. In the **Script** tab type:

```
if there are class IfcPump then
  fly to class IfcPump over 3 seconds
  caption "Pumps" "There are " & the count of class IfcPump for 3 seconds
else
  caption "No pumps" for 2 seconds
end if
```

Press **Run**. The caption names the number of pumps. Change `IfcPump` to `IfcDuctSegment` (the plant has none) and Run again: the `else` line plays.

Now count and wait:

```
put 1 into gap
repeat while gap < 10
  caption "Pause of " & gap & " seconds" for 1 seconds
  wait gap
  put gap * 2 into gap
end repeat
```

### How it works

- **Conditions** compare numbers and text with `=`, `<>`, `<`, `>`, `<=`, `>=` (text ignores capitals) and join with `and`, `or`,
  `not` and brackets. `there are <elements>` is yes or no. `the count of <elements>` is a number.
- **One-line form:** `if the count of class IfcPump > 3 then caption "A big pump room" for 2 seconds`.
- **Loops that count:** `repeat with i from 1 to 5` (add `by 2`, or `down to`). `repeat while` and `repeat until` go on until
  the condition changes, so something inside the loop must change it. A loop stops after 500 passes, with a message that names its line.
- **Leaving early:** `exit repeat` leaves a loop. `next repeat` skips to the next pass. `exit <handler>` leaves your own command.
- When a `where` is followed by more words, put it in brackets: `if there are (where class = IfcDoor and storey = "Level 1") and n > 2 then`.

### Routes, the log, numbers and the clock

- **`in order of route`** plans an efficient walk: the issues are grouped by level (starting at the level the viewer is on, else the lowest, then
  level by level), nearest neighbour inside a level, improved by a capped 2-opt pass (fast for 200 issues, never longer than the input order), and
  between levels the walk passes the nearest stair, ramp or ladder of the model (a straight line when there is none). The script logs one line:
  `route: 74 issues on 4 levels (...), about 631 m, 7.5 min walking at 1.4 m/s`.
- **`log "text" & value`** writes a line to the browser console as `[script] hh:mm:ss text`, with the simulated time. The round also logs by itself,
  quietly: each walk (distance, time), each arrival, each examine, each status change with the counter, each level change and, at the end, a summary
  (`round: 74 issues visited, 619 m walked, 00:11:13 simulated time, closed 12 / 74`).
- **Numbers and text**: `add 1 to seen`, `subtract 2 from seen`, `put "Level " & n into label`, and `else if`. `the elapsed time` is the simulated
  clock in seconds and `the walked distance` the metres walked so far; both count real walking at 1.4 m/s plus examine and wait time.
- **Playback speed**: a walk is shown faster than it would take, and a round longer than two minutes is fitted to about 100 seconds, so about 60 issues
  play in one to two minutes. `speed up 4 times` makes the whole film four times faster. The logs and the summary still report real distance and time.

### Cutting the levels

While a round walks a level, the plan shows only that level (a cutaway 1.5 m above its floor, pins of other levels dimmed) and the log says
`plan cut: <level>`. In a **building** the 3D view is cut too, with the section box: its top is the next storey's floor (the top storey: its floor plus
1.8 m, to look under a pitched roof), and the log says `3d cut: <level> (top at 4.50 m)`. A plant keeps its open steel and is not cut in 3D. Choose with
`cut levels on|off|auto` (auto, the default, is buildings only). The section box you had is put back when the script ends or you press Stop.

### Sample issues and the built-in round

Open the process plant or the FZK-Haus (`?model=fzk-haus`) and choose **Issues > ⋯ > Load sample issues** (the entry is there only when the open model
has a sample set; the operator is `issues.loadSample`, with an optional `name`). The plant set has 81 issues (all four types, statuses Open, In
progress, Resolved and Closed, four priorities, four levels: grade, platform, rack tiers) including column platforms, the pipe rack deck, the air cooler
walkway, the compressor shelter and the control building. The house set has 28 issues on doors, windows, walls, the spiral stair, slabs and the roof, on
the ground floor and the upper floor with the attic. Importing again updates the same issues. Then pick **Examples > Walk the issues (route by level)**:
it turns the split screen on, walks all open issues in route order, examines each, closes the low priority punch items and starts the inspections in
the simulation, logs everything and ends with a caption.

### Limits and gotchas

- `the count of` and `there are` need a model. They cannot count `active`, `completed` or `critical`, which are known only while
  a schedule plays.
- Blocks nest at most 8 deep.

## 23A.2 Your own commands and functions

### The idea

When you write the same four lines for the third time, give them a name. A **handler** is a command you define. A **function** is a
calculation you define.

### Try it

```
on showFloor name
  if there are (where class = IfcWall and storey = name) then
    show where storey = name fading over 0.5 seconds
    fly to where storey = name over 2 seconds
    caption name for 2 seconds
  end if
end showFloor

hide everything
repeat with i from 1 to 5
  showFloor "Level " & i
end repeat
show everything fading over 1 seconds
```

Run it on **Synth 5k**. The film visits each floor that has walls and skips the rest. A function returns a value instead:

```
function plural n
  if n = 1 then return n & " pump"
  return n & " pumps"
end plural
caption "The plant" "It has " & plural(the count of class IfcPump) for 3 seconds
```

### How it works

A handler's lines go on the timeline where it is called, one after another, so it can fly, caption and wait. A function only
computes. Each has its own names: a `put` inside never changes a name outside. They can call each other, up to 16 calls deep.
A handler may stand below the lines that call it. Their names cannot be words of the language.

## 23A.3 Issues, drawings and fades

While a script plays, issue pins and drawings are hidden, so the film is clean. They come back as they were when it ends. Say
`show issues` or `show drawings` to keep them (and `hide issues`, `hide drawings` to take them away again). The same default holds for
fly-throughs and 4D films (chapters 22 and 27), which have their own tick boxes.

`fade new elements over 1.5 seconds` sets how long elements fade in or out from that line on. In a 4D line,
`schedule "Plan" over 60 seconds fade 0.8 seconds` sets the fade-in of that schedule.

### Handing out files: `export`

A script can also make the overhead pictures of a subset of the issues, for a round or a hand-over:

```
export issues.overhead(format = "html", where = "Priority = 'High'")
export issues.overhead(format = "html", look = "glow", splitBy = "level", where = "Status = 'Open'")
export issues.overhead(format = "svg", near = "#12", radius = 15, sameLevel = true, title = "Around #12")
```

`export` is the one statement that makes the browser download a file. It stands for an operator that only **reads** the model and the issues
and hands out a file: nothing stored changes, so a script may do it, but only when you write `export`, never by a `run`. `run
issues.overhead(...)` is refused and the message says to write `export`. One file is one download; when the statement makes several (a
`splitBy`) they come as **one zip** with an `index.html` that lists them with the number of issues in each. The parameters are those of
the operator (chapter 36, `issues.overhead`): `region` (`model`, `level:<storey>`, `cell:<scheme>/<key>`, `bbox:x0,y0,x1,y1`), `where` (the
issue query of chapter 8: `Type`, `Status`, `Priority`, `Level`, `unit`, `Field.Area`), `near` with `radius` (metres in plan) and `sameLevel`,
`splitBy` (`level`, `unit`, `type`, `priority`, `status` or a property), `look`, `format`, `gps`, `props`, `title` and `fileName`. The
Issues filter of the panel applies as well unless `filter = false`. A browser may ask you once to allow several downloads.

## 23A.4 Facts, text, lists and maths

### Try it

On a model whose walls carry `Pset_WallCommon.FireRating`:

Try it on **Synth 5k** (240 of its walls carry `FireRating`) or the **Process plant** (5 walls).

```
repeat for each element in class IfcWall
  put property "Pset_WallCommon.FireRating" of it into rating
  if rating contains "60" then
    caption the name of it && "has" && rating for 1 seconds
  end if
end repeat
```

Then a list:

```
put "Level 3, Level 1, Level 2" into floors
put sort items of floors into ordered
repeat for each item floor in ordered
  caption floor && "of" && the number of items in floors for 1 seconds
end repeat
```

### How it works

- **Facts of an element**, inside `repeat for each element`: `the name of it`, `the class of it`, `the storey of it`, `the type of it`,
  `the globalid of it`, and `property "Pset.Name" of it`. A missing fact is empty text. `the names of class IfcPump` gives all the
  names, separated by commas.
- **Text:** `&` joins; `&&` joins with one space. The tests `contains`, `begins with`, `ends with`, `is in` and `is not in` ignore capitals.
- **Lists are text.** Items are separated by commas, words by spaces, lines by line breaks. `item 2 of x`, `word 3 of x`, `line 1 of x`,
  `char 1 to 3 of x`, `the number of items in x`, `sort items of x` (add `descending` or `numeric`).
- **Maths:** `round(x)`, `round(x, 1)`, `trunc`, `floor`, `ceil`, `abs`, `min`, `max`, `sqrt`, `x mod y`, `x div y`, `x ^ y`, `pi`.
  Division by zero, or the root of a negative number, is an error.
- **Random:** `random(6)` gives 1 to 6, `random()` 0 to 1. The numbers are seeded from the script text, so the same script always makes the
  same film. `set the random seed to 7` picks another.

### Limits and gotchas

- A list or `names of` is cut at 500 pieces. A `repeat for each item` over more is an error.
- The seed means a "random" pause is the same every run. That is on purpose: a film you recorded can be recorded again.

## 23A.5 One script, any floor: param and use

### The idea

A script that mentions "Level 1" in six places is a script for one floor. Declare that value once at the top, and change it without
editing the script.

### Try it

```
param floor default "Level 1"
param pause default 3
fly to where storey = floor over 3 seconds
caption "Now showing" && floor for pause seconds
```

Run it. A **Parameters** form appears above **Run** in the Script tab with `floor` and `pause`. Change `floor` and run again. The
**Examples** menu has "One script, any floor" and "Label the fire-rated walls", which show both ideas on a real model.

### How it works

`param name default value` takes a text, a number or yes or no. The form is yours, in this browser; it is not in a share link. The same value
can be given from `xray-4d render --param floor="Level 2"` (chapter 32) and `xray-pack --script-param` (chapter 30). A value for a name the
script does not declare is a warning.

`use "Floor helpers"` pulls in the handlers and functions of another saved script, and nothing else. A missing library, or two libraries
that use each other, is an error. If your script has a handler of the same name, yours wins, with a warning. On the command line,
`--use-dir folder` finds libraries as `.xrayanim` files in that folder.

### Limits and gotchas

- Names of handlers and functions are checked at Run. A call with the wrong number of values names its line in the Problems list.
- The full grammar and every limit are in the grammar document (`web/docs-features/animation-script-grammar.md`) and in 23.3.

## 23A.6 Issue rounds: walk to the issues, look, close

### The idea

You can script a person walking round the issues: to each pin, a look at it, and a close-out. It is a film of the work, not the work:
nothing is written to the issues. Use it to rehearse an inspection, to show a client how the punch list will be closed, or to see how long
a round is.

### Try it

Open the process-plant sample and import its punch list (Issues tab, **Import**). Optionally open the split screen (**Issues > ⋯ > Overhead + 3D
split screen**) or the overhead plan. In the Script tab pick **Examples > Inspection round** and press **Run**. Or type:

```
repeat for each issue in issues where "Type = 'Inspection'" in order of nearest
  walk to issue it
  examine issue it for 3 seconds
  if the status of it = "In progress" then
    complete issue it
  end if
end repeat
```

A person marker walks across the plan, leaving a trail that fades; in the 3D view the camera follows it behind and above at eye height. At
each pin the marker stops, the pin rings and pulses in the plan and in 3D, and a caption gives its number, type and title. The pins that
were In progress turn green with a tick, and a counter on the screen reads **Closed 3 / 16**. When the script ends, or you press **Stop**,
every pin and every status is as it was.

### How it works

- `repeat for each issue [in issues] [where "<filter>"] [in order of nearest|priority|number]` runs its lines once per issue that has a pin
  (at most 500). `it` is the issue. The filter is the text of the Issues filter in quotes, for example `"Type = 'Punch' and Priority = 'High'"`.
  `nearest` is a nearest-neighbour route that begins at the camera; `priority` begins with the most urgent; `number` (the default) follows the
  pin numbers.
- Facts of `it`: `the title of it`, `the type of it`, `the status of it`, `the number of it` (the number on the pin), `the priority of it`,
  `the level of it`, and `property "Field.Specialty" of it`. `the status of it` reads what `set status` and `complete` have made of it so far.
- `walk to issue it [at N metres per second | over N seconds]` walks in a straight line on the plan at 1.4 metres per second. A walk that
  would take more than 12 seconds at that pace is sped up to 12 so that a round stays watchable; `at` and `over` are exact. An issue can also be
  named by its pin number: `walk to issue 12`.
- `fly to issue it [over N seconds]` flies the 3D camera to the issue's own viewpoint, or frames its pin.
- `examine issue it [for N seconds]` rings the pin and shows the caption (3 seconds unless told).
- `set status of issue it to "In progress"` and `complete issue it` (the same as "Closed") change the pin's colour and the counter: closed is
  green with a tick, in progress is amber, anything else blue. **They are simulated**: nothing is written to the Issues, the ledger, a BCF file
  or any other file, and the real statuses come back when the script ends or is stopped.
- A script that uses these statements shows the issue pins by itself, as if it began with `show issues`.

It works in the plain 3D view, in the overhead plan and in the split screen. In the split both panes move together: the marker and its trail on the
plan, the camera glyph with its cone following the walker, the same pin ringed in both. If the plan is closed, the 3D part still runs; the
plan draws only when it is open.

### Limits and gotchas

- Issues without a pin are not visited. The marker walks straight lines: it does not follow corridors or avoid walls.
- With about 200 issues or more the 3D view draws the pins as a points layer: they take the status colours, but there are no ticks or rings
  there (the plan has them).
- Run the script from the Script tab or the command palette; the counter counts the issues the script touches, not every issue of the model.

## See also

Chapter 23 (first scripts, errors, statement reference), chapter 8 (the query language used in `where`), chapter 15 (issues, the overhead plan and the split screen), chapter 27 (4D statements and films).
