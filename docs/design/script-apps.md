# Script apps: an event loop for small interactive tools

Status: draft for the owner's review, 2026-12-15. Part 1 is built (`try` / `catch` / `throw`, `is`, `is empty`, `is a number`, `is one of`, `the count of elements where`; see web/docs-features/animation-script.md), except `report.write`, which is still to do. Part 2 is not built yet.

Part 1b (objects, relations and check blocks for model validation) is its own spec: `script-objects-checks.md`.

## Why

Scripts today run once, from top to bottom. A film becomes a Score; a task runs live, one statement at a time, and ends. That covers tours, stills and batch jobs. It does not cover the small tools people want while looking at a model, for example:

- click a door and get its fire rating, with a button that makes an issue;
- press `n` to step through the doors that fail a check;
- keep a panel that counts the walls without a type as you hide storeys.

HyperCard made this kind of tool easy. Handlers wait for messages, a message travels from the object that was clicked up to the stack, and the first handler that cares answers it. We already have the handlers, the dialogs, the operators and the queries. What is missing is listed below.

## Summary

| Piece | What it adds |
|---|---|
| `try` / `catch` / `throw` | Error handling inside a script. Needed for apps and useful for every task. Part 1. |
| `script app` | A script that stays running and answers events until it is stopped. |
| Events | click, select, hover, key, camera stopped, every N seconds, view shown, issue opened, model loaded. |
| One queue | One event is handled at a time, in order, like HyperCard. |
| Message path | element, then its set or class, then its storey, then the current view, then the model, then the script. |
| Panel | A small panel the script fills with text, buttons, fields and a list, drawn as plain text. |
| Policy | Off by default. Reading and viewing are free; changing and exporting ask; no network. |

## Part 1: errors inside a script

### Today

- `on error continue` and `stop on error` decide what happens when an **operator** is refused (`run ...`). After `on error continue`, `the error` holds the refusal.
- Any other run-time error ends the script: a bad number, an unknown element, a list index out of range.
- A property that an element does not have reads as empty (`""`). A misspelt property set name gets a warning at check time.

### Proposed

```xrayanim
try
  run issues.createOn(where = "GlobalId = '" & the globalid of it & "'", title = "No fire rating")
catch problem
  log "Could not make the issue: " & the message of problem
end try
```

- `try ... catch [name] ... end try`. The `catch` part runs when any run-time error happens in the `try` part, including a refused operator, whatever `on error` says.
- `name` (optional) holds a record: `message`, `code` (the stable code from the error catalogue, for example `op.refused`), `line`, and `op` when an operator refused. `the error` holds the same record inside `catch`.
- `throw "text"` raises an error with code `script.thrown`. `throw` with no text inside `catch` raises the same error again.
- `finally` is left out. Code after `end try` runs in both cases, which is enough for scripts of this size.
- Syntax errors and the checks done before the script runs (`--check`) are not caught. They stop the script before it starts, as now.
- The statement limit and Stop (Ctrl-C) are not catchable. A script cannot keep itself alive.
- Film mode: loops are unrolled when the film is compiled, so a `try` is decided then. The same rules apply to the errors that the compiler finds while unrolling.

Size: the parser, one AST node, the task runner, the compiler and the error catalogue. About 250 lines with tests.

### Small additions for checks

Validation scripts already work: loop over a class, read a property, compare, then log, tint, select, make issues or save a set. A real run (`xray live`, schependomlaan.ifc, 2026-12-15) checked `Pset_WallCommon.IsExternal` on 231 walls in a few seconds. It also hit three snags that a checker meets at once:

- `is` is not a comparison: `if v is empty then` is a syntax error. Only `=`, `<>`, `contains`, `begins with`, `ends with`, `is in` work.
- `if property "X" of it is ... then` cannot be written: after `of it` the parser expects `then`.
- A property that is there reads as its type (yes/no, a number), one that is missing reads as `""`. So `if v = empty` is a type error ("A yes/no value cannot be compared with text") exactly when the property is there. The workaround is `if (v & "") = "" then`.

These make checks shorter and fix the snags:

- `is` and `is not` as comparisons (`=` and `<>`), with `if property "X" of it is ...` parsed.
- `is empty` and `is not empty`, true for a missing property whatever type the property has when it is there. `is a number`, `is one of "A","B","C"`.
- `the count of elements where <query>` in task mode, so a check does not need a loop.
- `report.write(name, rows, format = csv | json)`, an export operator. It writes a table of the rows a script collected. It asks first, like every export.

The IFC data checks in IDS files are a separate subject. A script can do the same checks by hand today; reading IDS files directly would be its own design.

## Part 2: script apps

### The header and the lifecycle

```xrayanim
script app "Door check"
global failing

on open
  put the globalids of elements where class = IfcDoor and Pset_DoorCommon.FireRating is empty into failing
  put "Doors without a fire rating: " & the number of items of failing into field "Count"
end open

on click
  if the class of it is "IfcDoor" then
    answer "Fire rating: " & property "Pset_DoorCommon.FireRating" of it with "OK", "Make issue"
    if it is "Make issue" then run issues.createOn(where = "GlobalId = '" & the globalid of it & "'", title = "Check door " & the name of it)
  else
    pass click
  end if
end click

on key "n"
  go to next element of failing
end key

on close
  look clear
end close
```

- `script app "Name"` is the first line, next to the existing `script task` header. An app script is a task script: everything allowed in a task is allowed in a handler. Timeline statements (`together`, `schedule`, `at`) are refused, as in tasks.
- Lines outside handlers run once at start, then `on open` runs. After that, the app waits for events.
- Only one app runs at a time. Starting another stops the first, after a confirmation.
- The app stops when the user presses Stop (in the script panel or the status chip), when the model is closed, when a handler runs `stop app`, or when the app breaks a limit. `on close` runs when the app is stopped, except after a limit was broken.
- A status chip shows the app's name and a Stop button while it runs. It is the only new item on screen when there is no panel.
- `global` names survive between events. Nothing survives a stop. An app that wants to keep data writes it with an operator (a set, an issue, a report).

### Events

| Event | `it` is | Notes |
|---|---|---|
| `on click` | the element clicked, or empty | Clicking empty space sends the event with `it` empty. |
| `on select` | the selection (a list of GlobalIds) | Sent once after any change of the selection, from any source. |
| `on hover` | the element under the pointer | Coalesced: sent after the pointer rests for 250 ms, not on every move. Off unless the app has an `on hover` handler. |
| `on key "n"` | the key | Only plain keys and `shift`, `alt`, `ctrl` combinations that the viewer does not already use. An app cannot take Escape, the search keys or Stop. |
| `on camera stopped` | the camera (a record) | Sent 300 ms after the camera stops moving. There is no event for each frame. |
| `on every 5 seconds` | nothing | At least 1 second. Paused while the page is hidden. |
| `on view shown` | the view's name | A saved view (shot) was shown. |
| `on issue opened` | the issue's number | |
| `on model loaded` | the model's name | Also after Add model; the app keeps running. |
| `on mouseUp of button "Next"` | the button's name | Panel buttons, see Panel. |
| `on open`, `on close` | nothing | Start and stop of the app. |

When an event has no handler, nothing is listened to for it. An app with only `on click` installs one click listener.

### One queue

- Events go into one queue. One handler runs at a time and runs to its end before the next event is taken. A handler is never interrupted by another.
- While a handler waits for the user (`ask`, `answer`, `confirm`), no other handler runs. The events that arrive meanwhile wait in the queue.
- Coalescing: a new `hover`, `camera stopped` or `select` event replaces one of the same kind that is still in the queue.
- The queue holds at most 32 events. When it is full, the oldest event that can be coalesced is dropped; otherwise the new event is dropped, and the app's log says so.

### The message path

HyperCard sends a message from the button to the card, the background and the stack. Ours:

1. the **element** (`on click of element "2O2Fr$t4X7Zf8NOew3FLOH"`);
2. its **set** (`on click of set "Fire doors"`), then its **class** (`on click of class IfcDoor`);
3. its **storey** (`on click of storey "Level 2"`);
4. the **current view** (`on click of view "Entrance"`): only while that view is shown;
5. the **model** (`on click of model`);
6. the **script** (`on click`, no target).

- The first handler on the path runs. Other handlers for the same event do not run unless the handler says `pass click`, which sends the event on to the next level.
- An element in two sets tries the sets in the order of the Sets panel.
- All handlers live in the one app script. The "of ..." part is where the handler listens; nothing is stored on the elements or the views. This keeps the script in one readable place and keeps the model untouched.

How our nouns map to HyperCard's:

| HyperCard | Ours |
|---|---|
| Card | View (shot). `go to next view`, `go to view "Entrance"`. |
| Card with data | Issue: a view with a record. `go to issue 12`. |
| Button | Element. |
| Field | A property in a property set: `property "Pset_WallCommon.FireRating" of it`. |
| Background | A set, a class or a storey: behaviour shared by many elements. |
| Stack | The model (or federation). |

New navigation statements: `go to view "Name"`, `go to next view`, `go to previous view`, `go to issue N`, `go to element "GlobalId"` (select it and fly to it), and `go to next element of <list>` (keeps a position in the list).

### Panel

A small panel at the right edge of the canvas, above the status bar. It appears only when the script declares it.

```xrayanim
panel "Door check"
  field "Count"
  button "Next"
  button "Make issue"
  list "Failing"
end panel
```

- Parts: `field` (one line of text, read-only), `text` (an input the user types in), `button`, `list` (clickable lines), `separator`. At most 12 parts.
- `put <value> into field "Count"`, `put <list> into list "Failing"`, `the text of text "Note"`, `the selected line of list "Failing"`.
- Events: `on mouseUp of button "Next"`, `on choose of list "Failing"` (`it` is the line), `on change of text "Note"`.
- Everything is set with `textContent`. No HTML, no styles, no pictures, no links. The layout is a fixed column with the viewer's own styles.
- On a phone the panel becomes a sheet at the bottom, like the other phone sheets, and it starts folded.
- The panel is not saved with views or exports. It is drawn only while the app runs.

### Where app scripts live, and the policy

- App scripts are saved scripts, like tasks and films today, in the script panel's list. They can be exported and imported as `.xrayanim` files.
- **Studio:** an app runs only when the user starts it. Nothing runs when a model opens.
- **Packed pages** (`packModel`) and **field pages**: apps are not included in this first version. A later version could include them with a "This page contains an app: Run / Don't run" bar, off by default.
- **What an app may do without asking:** read and view operators (`read`, `view` in `ops list`), the panel, dialogs, `look`, `tint`, `select`, `go to`, `log`.
- **What asks:** `write` operators ask once per app run ("Door check wants to change issues and sets. Allow for this run?"). `export` operators ask every time, as now. `destructive` operators are refused inside apps.
- **Never:** network, the JS bridge (it exists only in the local `xray live` REPL), storage outside the operators, the agent bridge token.
- These are the agent bridge's rules (read/view free, write asks, export confirms). One policy for agents, tasks and apps.

### Limits

| Limit | Value | When it is broken |
|---|---|---|
| Statements per handler | 20,000 | The handler stops with an error, the app keeps running. |
| Time per handler, not counting dialogs | 2 s | The same. |
| Errors in a row | 5 | The app stops, with the last error in the log. |
| Timers | at least 1 s, at most 4 per app | Refused when the script is checked. |
| Queue | 32 events | See One queue. |

### Headless, CLI and tests

- `send "click" to element "<GlobalId>"` (HyperTalk's `send`): sends an event to the app as if the user had done it. It works in task mode too, so an app can be tested without a mouse.
- `xray live --app door-check.xrayanim model.ifc`: starts the app in headless Chromium. `.send click <GlobalId>` sends an event; `.panel` prints the panel as text. Piped stdin works, so an app can be tested from a script file.
- `script_run` over MCP accepts app scripts only with the "Allow app" consent; `script_status` reports the queue and the last handler.

## Build plan

| Step | Content | Size (lines, with tests) |
|---|---|---|
| 1 | `try`/`catch`/`throw`, `is` / `is not`, `is empty`, `is a number`, `is one of`, `the count of elements where` | 400 |
| 2 | `script app` header, lifecycle, status chip, Stop, `on open`/`on close`, `stop app` | 300 |
| 3 | Event sources and the queue: click, select, key, camera stopped, every, view shown, issue opened, model loaded, hover | 450 |
| 4 | Message path with `of element/set/class/storey/view/model`, `pass` | 250 |
| 5 | `go to` statements | 150 |
| 6 | Panel (desktop and phone sheet) | 400 |
| 7 | Policy prompts, limits, `send`, `xray live --app`, `report.write` | 300 |
| 8 | Docs: `docs-features/script-apps.md`, a manual chapter, `animation-script.md` links, CHANGELOG | |

About 2,250 lines. Step 1 is useful on its own and can ship first.

Tests: unit tests for the parser and the queue (coalescing, order, limits, the message path), and a smoke `bench/smoke-script-app.mjs` (not in `smoke:fast`). The smoke starts the door-check app on the sample model, clicks a door, presses `n`, uses the panel, checks that a write operator asks once, and checks that Stop removes every listener.

## Open questions for the owner

1. Should apps be allowed in packed pages and field pages later, behind a "Run" bar? This spec leaves them out of the first version.
2. Is the panel position right (right edge of the canvas), or should it be a tab of the right sidebar?
3. Should apps be able to keep their own small data between runs (a key-value store per app), or only through sets, issues and reports as proposed?
