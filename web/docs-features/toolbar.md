# Action panel (toolbar)

A vertical icon strip at the left edge of the canvas (44 px, inside the stage, so it moves with the left sidebar; it starts below the 32 px top bar, see [topbar.md](topbar.md), and from the top when the bar is hidden) with one button per tool, and a drawer beside it for tools that have a panel. Key `t` shows or hides the strip (remembered in localStorage `xray.toolbar`).

## Buttons and drawers

- Tools are sorted by their `order` (then id): Open model (10), X-ray (30), View modes (40), Measure (70), Clearance (80), Penetrations (90), Cleanup (110); other plugins add theirs (BCF, ...). Hover or focus a button for its label and description.
- A button is highlighted when its tool is active (`isActive`): x-ray on, a view mode on, measure open, clearance colouring on.
- A tool with a panel opens a 320 px drawer over the canvas (the penetration schedule asks for 460 px); drag the right edge to resize. Only one drawer is open at a time; click the button again, the close button or press Escape to close it. A tool without a panel (Open model, X-ray) acts on click.
- Escape is handled in the capture phase on the document only while a drawer is open, and not at all while the command palette or the cheat sheet is open. A tool with a pending state (measure with a first point) gets Escape first.

| Tool | Drawer |
| --- | --- |
| BCF, Markup | moved: both live in the sidebar tab `Issues` ([issues.md](issues.md)); the actions `tool.bcf` and `tool.markup` and a boot config naming them still open it |
| Concrete (experimental) | the drawer (360 px) of the concrete sets and the rebar mapping, order 116, just after Classify; `experimental: true` on the tool gives the strip button an amber dot (`data-experimental`), the drawer header an EXPERIMENTAL pill and the action `tool.concrete` the label "Tool: Concrete (experimental)" ([classify.md](classify.md), "Concrete") |
| Classify | moved: the panel is the Classification tab of the right sidebar ([right-sidebar.md](right-sidebar.md), [classify.md](classify.md)); the button, the action `tool.classify`, `__xrayToolbar.open('classify')` and `boot.openTool` open that tab |
| Open model | no drawer: runs the Open model button of the parameter panel |
| X-ray | no drawer: toggles x-ray (same as key `X`), highlighted when on |
| View modes | Behind-only and peelback toggles, front treatment, offset, front alpha, radius, slope, feather (the full set is in the View modes folder) |
| Cleanup | `length unit` (mm, cm, m), rule enables, the floating threshold, the tiny `max size`, the strays `distance factor` and `min gap`, Preview, Hide and Restore, a status line |
| Measure | see measure.md |
| Clearance | see measure.md |
| Penetrations | see penetrations.md |

The Cleanup drawer reads and writes the live rules (`window.__xrayCleanup.rules`, `setRules`) and shares the length unit with the Model cleanup folder (`window.__xrayCleanup.lengthUnit`); every threshold label names its unit.

## Commands and scripting

- `toolbar.toggle` (key `t`): show or hide the strip. `tool.<id>` (no default key): open that tool; they appear in the command palette (Ctrl+Shift+K) and the search bar for the visible tools.
- `window.__xrayToolbar = { open(id), close(), toggle(), tools() }`. `open` returns false for an unknown or hidden id; `tools()` lists the visible ids in order.
- Packaged viewers (`tools/xray-pack`): `window.__xrayBoot.tools` is an ordered list of tool ids to show (anything else is hidden and gets no `tool.<id>` action); `openTool` opens one at start.
- Plugins add tools with `registerTool` (src/tools/registry.ts). `drawerWidth` is an optional field. A tool whose panel lives elsewhere sets `host: { open, close, isOpen }` instead of `panel` (the strip button, `tool.<id>`, `open(id)` and `openTool` call it, and the button shows `open` while `isOpen` is true); classify does this.

## Shared overlay

`src/ui/overlay.ts` provides `getOverlay(app)`: an SVG layer above the canvas inside the stage (pointer events off). `layer(name)` returns a `<g>`; `onUpdate(cb)` runs when the camera, canvas size or data (`invalidate()`) changed; `project(point)` gives CSS pixel coordinates with `visible` (inside the frustum) and `front` (in front of the camera). Penetration markers, measurements and the clearance legend use it.

Reserved rects: `ov.reserved` lists, in canvas pixels, the parts of the view that chrome covers: the edge strips (status bar, top bar, tool strip and open drawer, phone rails), the gizmo box, the legends drawn on the overlay (`[data-legend]` groups and layers named `*legend`) and anything registered with `ov.reserve(key, rect | () => rect)` (null removes it). It is refreshed every frame, and a change re-runs the `onUpdate` callbacks. `ov.place(x, y, w, h, { gap, maxShift })` returns the nearest centre for a `w` x `h` label box that is clear of every reserved rect and inside the view (`moved` tells whether it moved; `null` when no spot is within `maxShift`). Every label on the overlay goes through it the same way: a measure label, a BCF callout or note box moves out with a dashed leader line back to its anchor; a penetration marker under the gizmo or a legend moves beside it with a leader line; a BCF pin whose point is covered is drawn beside the rect with a leader line, or as an edge marker when no spot is near. The pure maths is in `src/ui/reserved.ts` (`freeSpot`, `insetRects`, `underReserved`), tested in `tests/bcf-markup-fixes.test.ts`.

## Sample Projects (Parameters tab)

The Parameters tab of the right sidebar (lil-gui, "X-ray parameters"; [right-sidebar.md](right-sidebar.md)) starts with the **Open model** folder and, right under it, the **Sample Projects** folder. Its
**Model** list has one entry per sample with a readable label: Building (Simple-Scene), FZK-Haus, Plumbing, Process plant, Synthetic 5k,
Debris demo and Procedural. Models that you opened from files follow the samples. Choosing an entry loads it, and the list shows the model on screen.

- The names are the `?model=` values, the keys of saved views, presets, share links and selection sets. They do not change. The labels
  come from `src/samples.ts`. The search bar and the command list do not list the samples.
  A workflow entry (FZK-Haus 4D) is not a model name, but `?model=fzk-haus-4d` is accepted at start: it loads the workflow's model and runs the workflow (`bootTarget` in `src/samples.ts`).
- The single file (`dist-single/xray-viewer.html`) carries building, fzk-haus, plumbing, debris-demo, linear-bridge and process-plant (as its IFC, read by the
  built-in IFC reader). Synthetic 5k is not in it: its entry says "needs the served app or the zip", and choosing it leaves the current model in place.
- Tests: `tests/samples.test.ts` (labels, the names of the `?model=` values, availability, the menu, the embedded IFC).
