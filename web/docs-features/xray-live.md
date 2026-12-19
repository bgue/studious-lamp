# xray live

`xray live` is an interpreter for xrayanim scripts at the command line. It starts the viewer once, loads your model, and gives you a prompt. You type
script; each complete chunk is compiled and run against the live viewer, so the model is not read again for every picture. It is for taking many
stills (plan, elevation, 3D at any angle, with looks and settings) without a script file per shot. Needs Playwright with Chromium, like `xray film`.

```
node web/tools/xray.mjs live [model.ifc ...] [--out DIR] [--show] [--size WxH] [--viewer FILE|URL]
                             [--issues FILE] [--plan FILE] [--cloud FILE] [--earlier FILE] [--use-dir DIR]
                             [--tree FILE.tree.json ...]
```

- `--out DIR` is where pictures and exports go (default `./xray-out`). Nothing else is written, apart from the history file `~/.xray_history`.
- `--show` opens a visible Chromium window and plays at real speed, so you can watch. Without it the browser is headless and everything jumps to its end.
- `--size WxH` is the size of pictures that give none in film mode and for `.shot` (default 1600x1000).
- `--viewer`, `--issues`, `--plan`, `--cloud`, `--earlier` and `--use-dir` are the options of `xray film` ([animation-script-ext-film.md](animation-script-ext-film.md)); the viewer is a current `dist-single` build, else a dev server that is stopped when you leave.
- `--tree FILE` (repeatable) links a source tree to the model, so scripts can read `node "..."`; a `.tree.json` among the model files, or in `.open`, does the same ([source-tree.md](source-tree.md)).
- No network is used beyond what `xray film` does (a local file or a local dev server).

## A session

```
$ node web/tools/xray.mjs live models/AC20-FZK-Haus.ifc --out out
xray live: AC20-FZK-Haus.ifc, 82 elements, out out. .help for commands
xray> mode solid
xray> repeat with a from 0 to 315 by 45
...>   camera azimuth a elevation 25 fov 30 distance 30 m
...>   export picture(name = "orbit-" & a, width = 960, height = 600)
...> end repeat
saved out/orbit-0.png 960x600
saved out/orbit-45.png 960x600
...
xray> mode solidd
chunk:error 1:6 [value.type] `solidd` is not a mode. (Did you mean `solid`? The modes are ghost, solid, ...)
xray> .shot corner 800x500
saved out/corner.png 800x500
xray> .quit
```

### Many shots from one model load

```xrayanim
mode solid
repeat with a from 0 to 315 by 45
  camera azimuth a elevation 25 fov 30 distance 30 m
  export picture(name = "orbit-" & a, width = 960, height = 600)
end repeat
repeat for each storey in storeys
  section box around where storey = the name of it
  camera top fov 2 fit model
  export picture(name = "plan-" & the name of it, width = 960, height = 600)
end repeat
```

Type it, paste it, or pipe it: `node web/tools/xray.mjs live model.ifc --out out < shots.xrayanim`.

## Chunks and the prompt

A line that opens a block (`repeat`, `if ... then`, `on`, `function`, `together`) goes on at the `...> ` prompt until the block closes. The compiler decides
(an open block is the diagnostic `block.unclosed-*`); if the compiler cannot be asked, the keyword depth is used. A blank line at `...> ` does nothing.
Ctrl-C at `...> ` drops the pending block. While a chunk runs, Ctrl-C stops it and returns to the prompt. A second Ctrl-C at an empty prompt, Ctrl-D or `.quit` leaves.

Diagnostics are printed as `xray film --check` prints them (`chunk:error 3:5 [code] message (hint)`), with line and column counted from the start of the chunk.
`.verbose on` adds the technical block of each. Errors never end a session at a terminal.

History is kept in `~/.xray_history` (the newest 1000 lines; `XRAY_HISTFILE` names another file). Tab completes dot commands, the words of the language and file names.

## Two modes

- **task (default).** Each chunk runs as a task (see [script-tasks.md](script-tasks.md)): statement by statement against the live viewer. `run model.info into info`, `the result`,
  `if` and `repeat` see what earlier operators did. The camera, mode, look, section and selection statements, `export picture(...)` and `run`/`export` of operators work. A statement
  of the timeline (`together`, `schedule`, `at ...`) is refused; use film mode. A camera move or `wait` jumps to its end (headless) unless `.realtime on` or `--show`.
  A picture with `width`/`height` is that size; one without is the size of the viewer's canvas. `ask`, `answer` and `confirm` use their defaults (there is nobody to ask); a destructive operator is refused.
- **film** (`.mode film`). The chunk is compiled to a score like a script for `xray film`: `together`, `at`, `schedule`, subtitles and chapters work, and `if`/`repeat` decide before anything plays.
  The pictures are taken by the same code as `xray film --stills-only` (default size from `--size`); then the viewer is left in the state the script leaves. Operator results are not available.

A chunk that starts with the line `script task` runs as a task in either mode.

## What stays between chunks

- **The viewer:** the camera, mode, selection, section box, hides and looks, settings and the issues that were loaded.
- **The prelude:** `on` and `function` definitions, `use` lines and `param` lines of chunks that compiled without errors are put before every later chunk. Defining a name again replaces it. `.reset` clears the prelude (the viewer is left as it is). Warnings in the prelude are not shown again.
- **Names are kept (task mode):** a name a task chunk puts a value in (`put 0 into n`, `run ... into x`, a loop variable) is there in the next chunk, with its value as it was: a number, text, a list or a record. The names stay in the page (`CompileOptions.vars`), so nothing is converted. `.vars` lists them and `.reset` forgets them. In film mode a chunk can read the kept names, but what it puts does not carry over (a film is compiled, not run). `.set name = <JavaScript expression>` still makes a `param` line, for a value computed in JavaScript.
- A handler defined at the prompt gets no "never called" warning: a later line calls it.

Two pictures with one name in one chunk become `name.png` and `name-2.png`; in different chunks the later one replaces the earlier file.

## Exports

`export picture(...)` writes `DIR/<name>.png` (or `.jpg`) at once and prints `saved out/plan.png 1600x1000`. Any other file a script or `.op` hands out (an `export` operator) is saved
into DIR under the name the operator gives it, and printed as `saved <path> <bytes> bytes`. `xray film`'s video, subtitles, chapters and `film.json` have no counterpart: use `xray film` for a film.
`log` statements print to the screen.

## Dot commands

| Command | What it does |
|---|---|
| `.help` | the list |
| `.load FILE` | run a `.xrayanim` file as one chunk |
| `.check FILE`, `.check on`, `.check off` | compile a file and print the diagnostics; `on`: chunks are only compiled |
| `.open FILE...` | load another model set (a different file) |
| `.shot [name] [WxH]` | a still of the current view; default name `shot-N` |
| `.camera` | print the camera (`camera.get`) |
| `.ops [text]` | list the operators |
| `.op ID k=v ...` | run one operator through the page's runner, like `run ID(k = v)`; values are JSON when they parse |
| `.out DIR` | change the folder for pictures and exports |
| `.mode task|film` | the execution model |
| `.verbose on|off` | diagnostic details, whole results, timing |
| `.realtime on|off` | play at the script's speed (default on with `--show`) |
| `.reset` | clear the prelude and the kept names |
| `.vars` | list the kept names and their values |
| `.js EXPR`, `.js` ... `.end`, `.jsfile FILE` | JavaScript in the viewer page (below) |
| `.set name = EXPR` | a `param` for later chunks, from a JavaScript expression (text, number or true/false) |
| `.quit`, `.exit`, Ctrl-D | leave |

## JavaScript in the page

For work the language cannot express. `.js` runs in the viewer page as the body of an async function. A single expression is returned; otherwise use `return`. In scope:

- `app` the viewer app (`window.__xray.app`), `x` (`window.__xray`), `script` (`window.__xrayScript`);
- `ops.run(id, params)` runs an operator through the page's runner and returns `{ ok, summary, value }` or `{ ok: false, error }`; `ops.list(text)` lists them;
- `out(name, data)` writes a file into DIR (text, an object as JSON, bytes, or a `data:` URL) and returns its path;
- `last` the result of the previous `.js`.

The result is printed as compact JSON (cut at 600 characters; `.verbose on` shows all). A thrown error prints with its stack and the session goes on. `.js` alone starts a block (prompt `js> `) that ends with a line `.end`.
This is your own page on your own machine; the viewer's script modules have no `eval`.

```
xray> .js app.loaded.model.elements.filter(e => e.ifcClass.startsWith('IfcWall')).length
```

Read the bounds of the elements of a query the language lacks, and write them out:

```
xray> .js
const r = await ops.run('select.where', { criteria: "class = 'IfcSlab'" });
const m = app.loaded.model;
await out('slabs.json', { summary: r.summary, count: m.elements.filter(e => e.ifcClass === 'IfcSlab').length });
.end
```

Loop over computed camera positions and take pictures (`.shot`-like, from JavaScript):

```
xray> .js
for (let a = 0; a < 360; a += 60) {
  await script.runTask(`script task\ncamera azimuth ${a} elevation 30 fov 30 distance 40 m\nexport picture(name = "ring-${a}", width = 800, height = 500)`, { noDialogs: true, fast: true });
}
.end
```

Dump the ids of the elements of a class:

```
xray> .js await out('wall-ids.json', app.loaded.model.elements.filter(e => e.ifcClass.startsWith('IfcWall')).map(e => e.globalId))
```

`.set` feeds a result into a script:

```
xray> .set storeyName = (await ops.run('model.info', {})).value.storeys[1].name
xray> section box around where storey = storeyName
```

`.jsfile FILE` runs a file the same way (its text is the function body).

## Piped input and exit codes

With input that is not a terminal there are no prompts; chunks run as they complete and the session ends at the end of input. A block still open at the end is compiled so its error shows.

| Code | Meaning |
|---|---|
| 0 | done |
| 1 | bad input (usage, unreadable file) |
| 2 | a chunk had compile errors (the other chunks still ran and their pictures are written) |
| 3 | a run failed (a task stopped on an error, a refused operator, a `.js` that threw); wins over 2 |
| 5 | Chromium is missing |

At a terminal the exit code is 0. Ctrl-C on piped input stops the run and closes the browser. The browser (and a dev server it started) are closed when the session ends.
