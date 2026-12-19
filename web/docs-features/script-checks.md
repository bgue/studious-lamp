# Check blocks

A **check block** is a rule you write in a task script and run on a model. The rule looks at each element of a kind, says pass, fail or warning for it, and gives the reason. The results stay in the page: you see them in the Script tab, read them in the script, and write a report only when you ask for one. A film cannot hold a check block; the script must start with `script task` (see [task scripts](script-tasks.md)).

## Write a rule

```xraytask
script task
check "Doors in fire walls are rated" for each door in class IfcDoor
  where property "Pset_WallCommon.FireRating" of the host of it is not empty
  expect property "Pset_DoorCommon.FireRating" of it is not empty else "The door has no fire rating"
  expect property "Pset_DoorCommon.FireRating" of it >= property "Pset_WallCommon.FireRating" of the host of it else "Rated lower than its wall"
end check
```

- `check "<rule>" for each <word> in <elements> [as warning]` starts the rule. The name is a text and must be new in the script (a second rule with the same name is an error before the run). `<elements>` is any element list of the language: `class IfcDoor`, `where ...`, `set "Fire doors"`, `the selection`, `everything`. In the lines below, `it` and `<word>` both name the element.
- `where <condition>`: when it is false, the rule does not apply to that element. The element is not counted and has no result.
- `expect <condition> [else "<reason>"]`: the lines run in order and the first one that is false ends the element with **fail** (or **warning** when the rule says `as warning`). The reason is the text after `else`; without it, the reason is the condition as you wrote it. An element that passes every line is **pass**.
- Other statements may stand between the lines, for example `put the host of it into wall`. A rule with no `expect` line gets a warning, because every element would pass.
- A `check` stands at the top level of a task: not inside `repeat`, `if`, `try` or a handler.

## Check the source tree

With a source tree loaded (see source-tree.md), a rule may run over its nodes: `check "<rule>" for each n in the nodes [where <condition>] [as warning]`. The condition on the head reads `kind`, `name`, `id`, `key` and `path` of the node as plain names; the lines below read it as `n` or `it`.

```
script task
check "Every upstream door reached the IFC" for each n in the nodes where kind = "instance" and the name of the parent of the parent of n = "Doors"
  expect the count of the elements of n > 0 else "Not exported"
end check
```

A result row of a node has the node's path where an element row has a name, its key where an element row has a GlobalId and its kind where an element row has a class. Without a tree the rule is an error that says it needs the source tree. A rule over elements can read the tree too: `the node of it` and `property "Fire Rating" of the node of it`.

The words `check` and `expect` are still free as names of your own values.

## The five results

| Result | Meaning |
| --- | --- |
| pass | Every `expect` line was true. |
| fail | An `expect` line was false in a rule that is an error (the default). A missing value against a number (`expect property "Qto_DoorBaseQuantities.Width" of it >= 0.85 m` on a door with no width) makes the line false, and the reason ends in `(no value)`. |
| warning | An `expect` line was false in a rule that says `as warning`. |
| not checked | A `where` or `expect` line needed a value the viewer cannot know (the file has no source for it, or the full property index is not there). The reason is `Cannot tell: <condition>`. A condition that asks `is unknown` can be answered, and does not give this result. |
| error | A line failed while it ran (a word compared with a number, a refused operator). The message is the reason; the other elements go on. |

The viewer never guesses: an element with an unknown value is not counted as a pass or a fail.

A property set that the model does not have at all (a rule set written for many models, run on one without `Qto_DoorBaseQuantities`) is a warning once, with the set named, and its properties read as empty. In a film the same name is an error, as it is most likely a typo.

`class IfcWall` takes the IFC subtypes the model has: IFC files often put most walls in `IfcWallStandardCase` (slabs, beams, columns and others have `StandardCase` and `ElementedCase` subtypes too), and a rule on `class IfcWall` checks them all. An abstract class works the same way: `class IfcBuildingElement` is every wall, slab, door, window and the rest (IFC2X3, IFC4 and IFC4X3 names). A criteria written out, `where class = "IfcWall"`, is that class alone; when the model has elements of a subtype it leaves out, the check warns with the count, for example `The model also has 282 IfcWallStandardCase, which where class leaves out.`

## Read the results in the script

```xraytask
script task
check "Walls are rated" for each wall in class IfcWall
  expect property "Pset_WallCommon.FireRating" of it is not empty else "No fire rating"
end check
put the checks into rules
log "Rules: " & the count of rules
put the results of check "Walls are rated" into rows
log "Results: " & the count of rows
log "Failed: " & the count of failures of check "Walls are rated"
select failures of check "Walls are rated"
tint failures of check "Walls are rated" red
run sets.save(name = "Walls without rating", from = failures of check "Walls are rated")
```

- `the results of check "<rule>"` is a list of records with `rule`, `globalid`, `name`, `class`, `result`, `reason` and `line`.
- `the checks` is a list of records, one per rule that has ended, with `rule`, `severity`, `pass`, `fail`, `warning`, `notChecked`, `error` and `total`.
- `failures of check "<rule>"` is the elements that failed or have a warning. It goes where elements go: `select`, `tint`, `isolate`, `hide`, `show`, `label`, `section box around`, `the count of`, and as the `from` value of `sets.save`.

All three exist after the `end check` of that rule. A name that is not a rule of the script is an error before the run, with the names it has.

Each element that goes through a rule counts as a statement toward `scripts.task.maxSteps`, and so does each line of the rule that runs.

## The Script tab

After a run, the Script tab lists one line for each rule: its name, whether it is a warning rule, and the counts passed, failed, warnings, not checked and errors. Nothing shows when the run had no check block.

- Click the **rule name** to select the elements that failed.
- Click the **failed count** to tint them red. Click it again to take the tint off. It is one undo step, and a new run clears it.

The lines are plain text. They never leave the page by themselves.

## Write a report

```xraytask
script task
check "Walls are rated" for each wall in class IfcWall
  expect property "Pset_WallCommon.FireRating" of it is not empty else "No fire rating"
end check
export report.write(name = "wall-check", format = "csv")
```

`report.write(name, format = csv|json|bcf)` gives the results of the last run as a file. It is an export: in a script write `export report.write(...)`, and the viewer asks first.

- **csv**: one row for each result, with the columns `rule,severity,result,reason,globalid,name,class,line`.
- **json**: `{ "checks": [...], "results": [...] }`, the same records as `the checks` and `the results of`.
- **bcf**: one topic for each element that failed or has a warning. The element is the selection of its viewpoint, and the title is `<rule>: <reason>`. The file uses the viewer's BCF writer and names no person: the author reads `unknown`.

File names are made safe: other characters than letters, digits, space, dot, dash and underscore become `-`, and the right ending is added.

## From the command line

```
xray check rules.xrayanim model.ifc [more.ifc ...] [--report out.csv|out.json|out.bcf] [--json] [--param k=v] [--viewer FILE|URL] [--size WxH]
```

A headless Chromium runs the viewer (Playwright, as `xray film` does), loads the models, runs the script as a task and prints one line for each rule:

```
Doors in fire walls are rated: 41 passed, 6 failed
Doors are named D-###: 40 passed, 7 warnings
```

`--report` writes the results to a file, in the format of its ending. `--json` prints `{ "checks": [...], "results": [...] }` on standard output instead of the lines. `--param` sets a `param` of the script.

| Exit code | Meaning |
| --- | --- |
| 0 | Every rule passed (warnings are fine). |
| 1 | Bad input: a missing file, an unknown option. |
| 2 | The script has errors; they are printed with line and column. |
| 3 | The run failed (a refused operator, a limit). |
| 4 | At least one element failed a rule, or had an error in a rule that is not `as warning`. |
| 5 | No Chromium: install Playwright and its browser. |

In `xray live`, each rule's counts print after a chunk that has a check block.

## Examples

**Names that match a pattern, as a warning:**

```xraytask
script task
check "Doors are named D-###" for each door in class IfcDoor as warning
  expect the name of it matches "D-###"
end check
```

**A quantity with a unit:**

```xraytask
script task
check "Doors are wide enough" for each door in class IfcDoor
  expect property "Qto_DoorBaseQuantities.Width" of it >= 850 mm else "Narrower than 850 mm"
end check
```

**A value that may be missing in the file:**

```xraytask
script task
check "Walls have a rating we can read" for each wall in class IfcWall
  expect property "Pset_WallCommon.FireRating" of it is not unknown else "The file does not say"
  expect property "Pset_WallCommon.FireRating" of it is not empty else "No fire rating"
end check
```
