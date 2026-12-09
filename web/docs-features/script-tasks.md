# Script tasks

A **task** is an animation script that works instead of plays. Its first line is `script task`, and it runs one statement after another on the open
model: it can ask you a question, change issues and settings, take pictures, run a classification and hand out files. A film (a script without that line)
stays a timeline you can play, scrub and record; a task cannot be scrubbed or recorded. The rules, every statement and the limits are in the
[grammar](animation-script-grammar.md), section 3.5. This page shows tasks at work.

## How to run one

- **Script tab:** write or load the task. The button reads **Run task**. While it runs you see the line and the operator, and **Stop** ends it between two statements. What the task did and logged is listed under the editor.
- **Command palette:** **Run task...** lists the saved scripts that are tasks.
- **Command line:** `xray run-task task.xrayanim --param name=value --answer "Closed" --yes model.ifc`. `--answer` gives the answers of `ask`, `answer` and `confirm` in order; `--yes` confirms a destructive operator. An operator that needs the viewer stops the task with that reason.
- **Agents:** `script_run` accepts a task; it needs the `answers` it asks for and the "Allow destructive operators" chip for exports and deletes.

**Undo.** The whole run is one undo step: Undo puts back the camera, the selection, the settings, the issues, the saved views and whatever an operator can take back itself. When a write operator has no way back, the status line names it. Every operator a task runs is written to the activity ledger with the way `task`.

**What a task may run.** Any operator that has a script, palette or MCP surface. Read, view and write operators run; an export operator runs only behind `export`; a destructive one asks you first (a dialog, `--yes`, or the agent chip). `run ... into name` keeps a result, `the result` is the last one, and a refused operator stops the task with the line, unless the task says `on error continue`.

## 1. Set the status of issues from a filter

Ask for the status, show what will change, ask for confirmation, then change all matching issues at once.

```xraytask
script task
param filter default "status = 'Open' and priority = 'Low'"
ask "Set the matching issues to which status?" default "Closed"
put it into newStatus
run issue.list(where = filter, fields = "number") into rows
put the number of lines in rows into n
confirm "Set " & n & " issues to " & newStatus & "?"
if it = yes then
  run issue.bulkUpdate(where = filter, fields = {status: newStatus})
  log the result
else
  stop task "Nothing was changed."
end if
```

`fields` is a record: `{status: newStatus}`. Several fields go between the same braces, `{status: "Closed", priority: "High"}`. The older text form, `"status: Closed"`, still works.

## 2. Close one issue and say why

```xraytask
script task
param number default 1
ask "Why is issue " & number & " closed?" default "Fixed on site"
put it into why
run issue.update(number = number, fields = {status: "Closed"})
run issue.comment(number = number, text = why)
log the result
```

## 3. A shot and a still for every storey

For each storey: isolate it, fly to it, save it as a shot and hand out a picture. The pictures are downloaded one by one, so each needs its own `export`.

```xraytask
script task
ask "Name for the shots?" default "Plan"
put it into prefix
repeat for each storey in storeys
  isolate where storey = it
  fly to everything over 1 seconds
  run shot.save(name = prefix & " " & it)
  export still.take(shot = prefix & " " & it, width = 1600)
end repeat
show everything
run shot.list
log the result
```

## 4. Change settings and save a settings file

`settings.set` writes a setting (it is a write operator, so Undo takes it back); `settings.export` hands out the file.

```xraytask
script task
run settings.set(path = "film.record.fps", value = 24)
run settings.set(path = "film.record.size", value = "1280x720")
log "frame rate " & the value of the result
export settings.export(prefix = "film.record")
```

## 5. Classify, then export the result

```xraytask
script task
confirm "Classify the whole model?"
if it = yes then
  run classify.run(scope = "all")
  log the result
  export classify.export(format = "csv", scope = "all")
  export quantities.export(by = "class")
end if
```

## 6. A 4D progress round

Read the progress records already there, then mark an activity as started on the date you give. `addDays` and `today()` work with dates written as `YYYY-MM-DD`.

```xraytask
script task
ask "Which activity started?" default "Level 2 slab"
put it into activity
ask "On which date? (today is " & today() & ")" default today()
put it into startDay
run fourd.progressMark(state = "started", activity = activity, date = startDay, note = "Due " & addDays(startDay, 14))
log the result
run fourd.progressList(limit = 20)
log the result
```

## 7. A question with buttons

`answer` shows buttons and holds the one chosen; `confirm` holds yes or no. Without a person, the answers come from `--answer` in the order of the questions.

```xraytask
script task
answer "What do you want to produce?" with "Pictures", "Issue list", "Nothing"
put it into choice
if choice = "Nothing" then
  stop task
end if
if choice = "Pictures" then
  export still.take(width = 1920, name = "overview")
else
  export bcf.export(version = "2.1")
end if
```

## 8. Walk the issues of a list

A list result is a real list, so `repeat for each` walks it (the older `repeat for each line` still works on the same result).

```xraytask
script task
run issue.list(where = "status = 'Open'", fields = "number, title") into rows
put 0 into done
repeat for each row in rows
  add 1 to done
  log done & ": " & row
  if done >= 5 then exit repeat
end repeat
```

## 9. Keep going after a refusal

By default the first refused operator stops the task and names its line. `on error continue` lets the task look at `the error` and go on.

```xraytask
script task
on error continue
run issue.update(number = 9999, fields = {status: "Closed"})
if the error <> "" then
  log "Skipped: " & the error
end if
stop on error
run issues.summary
log the result
```

## 10. Records and your own commands

Key-value text keeps related facts under one name; `global` lets a command change a name of the script.

```xraytask
script task
put "" into report
on note key, v
  global report
  put v into value key of report
end note
note "storeys", the number of items in "A,B,C"
note "today", today()
note "next week", addDays(today(), 7)
repeat for each line k in the keys of report
  log k & " = " & value k of report
end repeat
```

## 11. Lists and records

A list is written `[1, "two", it]`, a record `{status: "Closed", priority: "High"}`. Both can nest, both are copied when you change them, and `log` shows them as `[a, b]` and `{k: v}`.

```xraytask
script task
put [12, 14, 15] into ids
append 16 to ids
put {status: "Closed"} into fields
put "High" into the priority of fields
log "Updating " & the number of items in ids & " issues: " & fields
run issue.bulkUpdate(ids = ids, fields = fields)
put sort [3, 1, 2] descending into order
log item 1 of order & " to " & the last of order
if ids contains 14 then log "14 is in the list"
repeat for each k, v in fields
  log k & " = " & v
end repeat
```
