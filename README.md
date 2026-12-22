# BIM X-ray viewer: reference implementation

A WebGL viewer for building models that implements the X-ray mode of the report "BIM X-Ray Vision: Technical Implementation
Report". Select a duct, a pipe or any element and the structure that hides it ghosts, in proportion to how much it blocks the
view and how close it is. Everything else stays opaque. The selection and the elements connected to it (a duct run, a system)
form the Focus; slabs, walls, beams and columns are the Context; the Context that crosses or sits near the Focus (Host and
Near) and whatever blocks the line of sight to it are the occluders, and only they change alpha.

Around that core the viewer is a small coordination tool. It opens IFC and glb files straight from disk (no server, no
converter), cuts and sections the model in several ways, measures, schedules penetrations, reads and writes BCF issues, overlays
laser scans, finds debris, and can be packed with a model into one HTML file to send to someone. It is built as a core plus
plugins (see "Development"), so every feature below is a separate module with its own document under `web/docs-features/`.

- **Viewing**
  - X-ray ghosting with edges, per-camera-move sightlines, category tiers, pins and class styles; weighted blended
    order-independent transparency for the ghost pass.
  - View modes: behind-only cut and partial peelback ([view-modes.md](web/docs-features/view-modes.md)).
  - Imaging looks: radiograph and MRI slice, chosen with `Render style` at the top of the X-ray panel ([imaging.md](web/docs-features/imaging.md)).
  - Optional map under the model (satellite or street map, off by default; sends the project location to the tile server when on) ([map.md](web/docs-features/map.md)).
  - Section box and section plane with caps ([section.md](web/docs-features/section.md)).
  - Agent skill `skills/ifc-4d-schedule`: write accepted 4D links into an IFC through an IFC MCP server or IfcOpenShell.
  - Cinematic effects: fly-to, tour, sweep and reveal, exploded storeys, bloom, edge glow, depth grading.
  - Fly-through: keyframes that are saved-view states plus timing (constant speed, holds, ease, fades, captions), edited in a timeline in the Views tab and played by one score player, with a 3D camera-path overlay, deterministic frame-by-frame video export (MP4 or WebM through WebCodecs, 1280 x 720 to 4K, 24 to 60 fps, PNG sequence and real-time recorder as fallbacks, also from the Script tab) and an on-screen HUD that the video includes (captions, element labels, hover card, progress bar, compass, scale bar; one layer drawn into a 2D canvas) ([flythrough.md](web/docs-features/flythrough.md)).
  - 4D playback: the score player plays a 4D plan (`schedule4d` cue: elements appear by schedule date with trade-colour tint, edge glow, critical red, active work as the x-ray focus) with `tint`, `explode`, `collapse`, `focus` and `sectionBox` cues, a settable fade-in time, an "each floor apart" explode around the floor being built, issue pins and drawings hidden while any score plays (and put back after), and the HUD shows the schedule date, % complete, S-curve, current activities, milestones and a legend, also in the exported video ([4d-playback.md](web/docs-features/4d-playback.md)).
  - Animation scripts: a short English-like script (`fly to class IfcPump over 3 seconds`, `hide class IfcSlab fading over 2 seconds`, captions, loops over elements and sets) that animates the camera, settings, visibility and selection, written in the Script tab with live error messages and examples ([animation-script.md](web/docs-features/animation-script.md)).
  - Animation script grammar and coordinator guide: [grammar](web/docs-features/animation-script-grammar.md), [guide](web/docs-features/animation-script-guide.md), [task scripts](web/docs-features/script-tasks.md), [check blocks](web/docs-features/script-checks.md) (rules over elements, results, report, `xray check`).
  - Presets: fifteen named looks, the first nine on keys `1` to `9` ([presets.md](web/docs-features/presets.md)).
  - Top bar: six visualisation modes (Solid, Ghost, Radiograph, Glow, Cutaway, See-through, keys `Shift+0` to `Shift+5`) that apply built-in presets, the Export menu (`Shift+E`) and a host for the search bar ([topbar.md](web/docs-features/topbar.md)).
  - See-through: a fixed ghosting of the outer walls, the shell, all walls or everything but the selection, with opacity and colour sliders ([topbar.md](web/docs-features/topbar.md)).
- **Coordination**
  - Measure (point to point, element to element) and clearance colouring ([measure.md](web/docs-features/measure.md)).
  - Penetration schedule: where MEP passes through hosts and whether there is an opening ([penetrations.md](web/docs-features/penetrations.md)).
  - BCF 2.0, 2.1 and 3.0 issues with viewpoints ([bcf.md](web/docs-features/bcf.md)).
  - Point clouds and as-built deviation ([pointcloud.md](web/docs-features/pointcloud.md)).
  - Model cleanup: find and hide floating, tiny, duplicate or distant debris ([cleanup.md](web/docs-features/cleanup.md)).
  - Classify: label elements by discipline, sub-discipline and CSI MasterFormat division with rules, a signature cache and a decision model (a small zero-shot NLI model in the browser with transformers.js, Decision 3.0 d3-edge in the browser with WebGPU or on a System One endpoint with optional thumbnails of the element, a WebLLM chat or embedding model, or Jev over HTTP), with logit scaling so that the confidence tracks accuracy (a fit on the rules' own labels, with held-out numbers), against a pluggable code-list schema (a Throughline-aligned default; a Throughline `Discipline` list imports and the results export in its shape) ([classify.md](web/docs-features/classify.md)). Six facets sit beside the discipline: Trade, Placement (exterior, interior or on the envelope, and load-bearing), Material, Phase, Orientation (measured from the geometry, with a plausibility check) and ClassRepair (a better IFC class for generic elements), written as `XR_<Facet>.*` properties that the query engine sees (`count where Trade = 'CONC'`) ([classify.md, Facets](web/docs-features/classify.md)).
  - Revision walk: when a second version of a model arrives, compare it with the first, carry the unchanged decisions over and walk only through what changed, with a ghost of the earlier shape, bulk rules, a phone layout, resume after a reload and a CSV report ([revision.md](web/docs-features/revision.md)).
  - 4D mapping: the 4D tab assigns a location, trade and zone to elements (selection, query, storey, selection set), proposes them from storeys, zones, the IFC class and the classifier with a review list, shows coverage and colours the model by attribute, keeps them per model, writes them into the IFC as `Xray_4D` through Save IFC (read back when the file reopens) and exchanges them as a LinkML `LinkDataset` ([4d-mapping.md](web/docs-features/4d-mapping.md)).
  - 4D schedule workflow: the tab runs in three steps under the film bar (1 Map, 2 Link, 3 Film; each shows done, a count or not started, and it starts on the step the state calls for). The same tab opens a Primavera P6 `.xer` (file input or drop), builds the 4D configuration in the UI (activity code, user field or WBS level to location, trade and zone, value table, trade queries) with `.4d.json` import and export, links activities to elements with coverage, ties, unlinked elements, suggestions to accept or reject and the link report, marks activities that the model does not contain as not modelled (no coverage gap; the film names them while they run), sets the film style, plays from a film bar at the top of the tab (Play, date slider, Record, and Open as script, which turns the film with its camera moves into an editable animation script), scrubs by schedule date and records the 4D film, and saves the accepted links into the IFC as `Xray_4D.ActivityIds`; the Sample Projects menu has FZK-Haus 4D (`?model=fzk-haus-4d` opens it too), also in the single file ([4d-schedule.md](web/docs-features/4d-schedule.md)).
  - WebXR, experimental: walk through the model in VR, place it on a table in AR, or lay it at real size over the real building on
    site (field AR) to see the services behind walls ([webxr.md](web/docs-features/webxr.md)).
- **Input and output**
  - Open `.ifc`, `.ifczip` and `.glb` in the browser; large files are handled in a worker ([large-ifc.md](web/docs-features/large-ifc.md)).
  - Selection sets, static or by criteria query ([sets-query.md](web/docs-features/sets-query.md)), class styles, parameter
    export and import, share links.
  - `xray-pack`: model plus viewer in one HTML file ([xray-pack.md](web/docs-features/xray-pack.md)).
  - `xray live`: an interactive interpreter for xrayanim scripts; the viewer and model stay loaded, you type script at a prompt (or pipe it) and take many stills without a reload ([xray-live.md](web/docs-features/xray-live.md)).
  - `xray-4d`: 4D construction animation from a Primavera P6 schedule; `inspect`, `link` (activity to element links, coverage report, IFC 4D write-back with IfcTask), `plan`, `render` (headless mp4/webm), `pack` (kiosk page) and `all` (the weekly CI run) ([xray-4d.md](web/docs-features/xray-4d.md)).
  - One Export menu for every export: model files, looks, pictures and film, issue reports and field pages, data, and a Blender script with settings groups by rule (`view.occluded`, `ifc.Pset.Prop`, ...) or element list, optionally zipped with the IFC ([exports.md](web/docs-features/exports.md)).
  - A single-file viewer, `xray-viewer.html`, that runs from disk.
- **Navigation**
  - Model tree on the left; a right sidebar with the Properties, Classification and Parameters tabs, a bottom sheet on a phone ([right-sidebar.md](web/docs-features/right-sidebar.md)); hover cards with properties ([hover-info.md](web/docs-features/hover-info.md)).
  - Keyboard navigation, cheat sheet, command palette, rebindable keys; Walk mode with double click to drop in (Alt + double click from outside), PageUp / PageDown storey jump and optional collision ([keyboard.md](web/docs-features/keyboard.md)).
  - Search bar in the top bar: elements, commands, presets, views, sets, settings and WHERE queries ([search.md](web/docs-features/search.md)).
  - Action panel (toolbar) with a drawer per tool ([toolbar.md](web/docs-features/toolbar.md)), tooltips on every setting
    ([docs/SETTINGS.md](docs/SETTINGS.md)).

`SPEC.md` is the contract for the model format, the extension points and the rendering design.

## Quick start

**Without installing anything:** open `xray-viewer-v<N>-<date>-<sha>.html` (at the root of the zip; `xray-viewer.html` in the repo) in Chromium, Edge or Chrome by double-click. It
is one file with the app, the sample models (`building`, `fzk-haus`, `plumbing`, `debris-demo`, `linear-bridge`) and the IFC reader inside; it
makes no network requests. Firefox and Safari were not available for testing here.

**From source** (Node 22 and npm):

```sh
cd web
npm install
npm run dev          # http://127.0.0.1:5173/?model=building
```

`?model=` takes `building`, `fzk-haus`, `plumbing`, `process-plant`, `synth5k`, `debris-demo`, `linear-bridge` (Bridge, IFC 4.3) or `procedural`. The panel lists the same
models in the **Sample Projects** folder under **Open model**, with readable names (`src/samples.ts`). An unknown or unloadable value
falls back to the in-memory procedural model and shows a red message at the top. Then: click an element (a duct is a good start),
orbit with the left mouse button, press `X` to switch x-ray on and off, `?` for the key list.

## Opening your own files

Open IFC and glb files from disk without the Python converter and without a server.

- **Open model** (top of the panel, and the first tool of the action panel): **Open IFC or glb file** (multiple files allowed),
  **Cancel load**, and the read-only **Load status**. Or drop files anywhere on the page.
- **Sample Projects** (the folder right under Open model): one list of the sample models with readable names. Choosing one loads
  it; a single file lists only the samples it carries (the others say "needs the served app or the zip").
- Accepted: `.ifc`, `.ifczip`, `.glb`, and `.json` (the `xray-model/1` sidecar of a glb). Several IFC files are **federated** into
  one model with the converter's rules (consecutive ids, storeys merged by name and elevation within 1 cm, an element with the same
  GlobalId, class and bounds is skipped, the same GlobalId with different geometry is renamed `<GlobalId>~<n>`). One glb takes the
  `.json` of the same base name as its sidecar; without one, classes are guessed from node names.
- Wrong input (mixed IFC and glb, several glb, a lone `.json`, unsupported types, empty or corrupt files) gives a one-line message
  in Load status and in the red segment of the status bar; the model on screen stays. Over 100 MB in total the loader warns and carries on.
- The model is named `file:<first file name>` (` +N more` when federated) and is added to the Model picker for the session only.
  Selection sets and class styles are kept per name in `localStorage`.

**How an IFC file is read.** A module Web Worker runs web-ifc (`src/model/ifcRaw.ts`): products are meshed in chunks, relations and
properties are read. With the **direct path** (the default) the worker also merges the geometry into the flat arrays the renderer
draws, computes the crease edges and builds and serialises the BVH, then hands everything over as transferables; the main thread
only wraps them (`MergedGeometry.fromArrays`). A 100,000-element file no longer freezes the page. The glb path (`buildModelData`,
`writeGlb`) is unchanged and is what `xray-pack` and the parity tests use. Without a worker the same code runs on the main thread.
Details and measurements: [large-ifc.md](web/docs-features/large-ifc.md), `web/bench/RESULTS-large-ifc.md`.

Options (folder **Open model**, applied to the next IFC file you open, not stored):

| Option | Values | Effect |
| --- | --- | --- |
| `edges` | `auto` (default), `all`, `none` | Edge lines. `auto` skips them above 50,000 elements (largest extra buffer, slow to draw). |
| `properties` | `common` (default), `none` | `none` skips property reading: faster and smaller, hover cards show no property sets. |
| `Model stats` | read-only | Elements, triangles, buffer megabytes and load seconds of the model on screen. |

`Load status` walks through the stages with counts: `Reading X, 89.6 MB`, `Opening X`, `Meshing 4800 of 100000`, `Reading
relations`, `Merging 52000 of 100000 elements`, `Edges 31000 of 100000 elements` (or `Edges skipped (auto: over 50,000
elements)`), `BVH 45% (1.76 M triangles)`, `Transferring geometry`, `Uploading 100000 elements`, then `Loaded 100000 elements in
23.4 s`. The `Large model` tool shows the same numbers with per-stage timings.

The reader follows the converter (`tools/ifc2glb.py`): it skips `IfcOpeningElement`, `IfcSpace`, `IfcSite`, `IfcBuilding`,
`IfcBuildingStorey`, `IfcAnnotation`, `IfcSpatialZone`, `IfcExternalSpatialElement`, `IfcGrid`, `IfcVirtualElement` and the
`origin` / `geo-reference` proxy cubes; rotates Z up to Y up; shifts the bounds centre to the origin (`originShift`); smooths
normals with a 30 degree crease; assigns storeys by containment with a nearest-storey fallback; derives `hosts` from voids and
fills; resolves ports and systems; and records opening bounds (`relations.openings`) and properties (`props`).
`web/tests/ifc-import-parity.test.ts` compares it with the converter's output: same classes, elements, relations, storeys, material
names, element bounds within 1 cm. Documented differences: colours (web-ifc's surface colour against ifcopenshell's diffuse
colour; unstyled elements take the converter's class colours), tessellation of curved shapes, and the storey of an element inside
an `IfcSpace`.

## Packaging viewers with xray-pack

`xray-pack` wraps a model in the viewer and writes one self-contained `.html` file that opens from `file://` or an email
attachment. You choose the starting parameters, preset, selection, visible tools, camera and kiosk mode.

```sh
cd web
npm run pack -- ../models/AC20-FZK-Haus.ifc -o fzk.html
npm run pack -- Building-Structural.ifc Building-Architecture.ifc Building-Hvac.ifc -o building.html --select class:IfcDuctSegment --kiosk
```

Inputs are `.ifc` / `.ifczip` (federated) or one `.glb`. IFC files are converted in node by the same TypeScript reader the
browser uses. Options (`--params`, `--preset`, `--select`, `--tools`, `--open-tool`, `--kiosk`, `--camera`, `--flythroughs`, `--scripts`, `--autoplay`, `--loop`, `--ifc-reader`,
`--samples`, `--views`, `--open-view`, `--force`, ...), the boot sequence, templates, CI use and limits are in
[web/docs-features/xray-pack.md](web/docs-features/xray-pack.md).

## The action panel and its tools

A vertical icon strip at the left edge of the canvas (key `t` shows or hides it) with a drawer per tool. It opens with six tools and a **More tools** list for the rest; the setting `ui.showAllTools` ("Show all tools") shows all 17. Only one drawer is open
at a time; Escape closes it. The Classify tool has no drawer: its button opens the Classification tab of the right sidebar ([right-sidebar.md](web/docs-features/right-sidebar.md)). Every tool also has a folder in the Parameters tab of the right sidebar, palette commands (Ctrl+Shift+K), search bar entries (`/`) and a
`window.__xray*` scripting object. [toolbar.md](web/docs-features/toolbar.md) describes the strip and the shared overlay.

**Status bar.** A one-line, 22 px bar along the bottom of the canvas, between the strip and the right sidebar (it follows both
when they collapse, and the phone layout): model name and element count, the open issues and the hovered or selected element (`#id class "name"`); x-ray, the bucket counts
focus, host, near and far, and the frame time are in the details. Its tooltip and the `ⓘ`
button (or a click on the model name) show them with the full details (Algorithm 1 and 2 timings, rays, the bucket, occlusion and alpha
of the element) and the credits of the built-in models ("About models"; a single-file bundle lists its embedded models and
says that it needs no server). Messages (loading, errors, imports) appear as a red segment with a dismiss button instead of a
banner over the canvas. The bar keeps the id `xray-overlay` (the message text `xray-message`); `src/ui/statusBar.ts`.

**Edge glow** (Cinematic, `Edge glow` folder). A glowing outline whose `glow scope` is `focus` (default: the focus set), `near`
(focus, host and near buckets) or `all` (every visible element). It follows the selection and the classification. Older
parameter documents with `glowNear: true` load as `near`.
`Subtle pulse` makes the outline breathe slowly (between 60 % and 100 % of its strength, a 2.6 s cycle).

**Focus bloom** (Cinematic, `Focus bloom` folder). The soft halo around the focus (the Glow mode turns it on). Its strength goes
up to 0.175, a quarter of the old default of 0.7, which washed the focus out; a saved view or link with a stronger value is held
at 0.175. `Subtle pulse` makes the halo breathe like the edge glow, in step with it.

**Camera fly-to framing** (Cinematic, `Camera fly-to` folder). How close a fly to the selection, and the Frame selection key, put
the camera: `Framing margin` (default 2.2) times the distance at which the selection just fills the view, and never nearer than
`Closest distance (m)` (default 4 m), so a small part keeps its surroundings in view. The same two values apply to the immediate
fit used when fly-to is off. Whole-model views and Tab keep their own framing.

- **X-ray** (key `X`). Switches the ghosting of occluders on and off. The settings are the report's: buffer, samples, alpha
  range, gamma, smoothing, occluder scope, layer weighting, far mode, tiers, pins and floors (see "Defaults" in `SPEC.md` and
  "Deviations from the report" below).
- **View modes** ([view-modes.md](web/docs-features/view-modes.md)). Behind-only (`b`) cuts the context in front of the focus
  with a plane square to the view; partial peelback (`p`) cuts a window shaped like the focus silhouette. Both decide per
  fragment, so large slabs are split rather than hidden whole.
- **Imaging** ([imaging.md](web/docs-features/imaging.md)). Radiograph and MRI-slice looks with the focus as the glowing
  "bone"; key `m` cycles `standard`, `radiograph`, `mri`. `auto exposure` (default on) fits the radiograph brightness to the
  thickness of the model, so a tall stack of floors stays readable.
- **Map** ([map.md](web/docs-features/map.md)). Optional satellite or street map under the model, placed from
  IfcMapConversion (UTM), IfcSite latitude and longitude, or by hand. Off by default: nothing is requested until you turn it on
  and accept the notice.
- **Section** ([section.md](web/docs-features/section.md)). A section box fitted to the selection or the model with draggable
  face handles, plus a section plane; keys `c`, `Shift+c`, `Alt+c`. BCF clipping planes use the same renderer call. Caps are
  painted on closed solids only.
- **Gizmo** ([gizmo.md](web/docs-features/gizmo.md)). A navigation cube in the bottom-right corner of the stage: click a face,
  edge or corner to look from there, drag to orbit, roll or turn 90 degrees, home, perspective / orthographic. Next to it a
  section strip: planes X / Y / Z through the selection, a box fitted to the selection, flip, caps, clear. The section plane
  gets an arrow (push / pull with a metre readout) and rings (tilt in 15 degree steps, Shift free) on the model. Key `v`
  hides it; on a phone it collapses to a button.
- **Pointer modes** ([pointer-modes.md](web/docs-features/pointer-modes.md)). An Arrow / Hand toggle on the gizmo (keys `r` / `g`):
  Hand drags to orbit, Arrow drags a selection box (left to right picks what is inside, right to left what it touches).
- **Undo** ([undo.md](web/docs-features/undo.md)). `Ctrl+Z` / `Ctrl+Shift+Z` and gizmo buttons step back and forward through camera
  moves, selections and setting changes, this session only.
- **Measure** ([measure.md](web/docs-features/measure.md)). Point to point (with vertex snapping) and element to element
  (minimum surface distance), dimension lines on the model, CSV export.
- **Clearance** ([measure.md](web/docs-features/measure.md)). Colours the context by distance to the focus: clash (red), tight
  (amber), ok (blue ramp).
- **Penetrations** ([penetrations.md](web/docs-features/penetrations.md)). A schedule of where MEP elements pass through slabs,
  walls and beams, with orientation, size and opening status; markers on the model, CSV export, and BCF topics from rows.
- **Views and issues** ([saved-views.md](web/docs-features/saved-views.md), [issues.md](web/docs-features/issues.md)). Two nouns. A **view** is a
  captured moment (camera, section, selection, hides, look) that may carry drawings; a page of a PDF sheet is a view too. The sidebar tab
  `Views` lists every view with the chips `All / With drawings / On sheets / In an issue`, and `Draw on this view` starts a floating toolbar
  (key `K`) with revision clouds (box or freehand), callouts, text boxes, pointers, linked measurements, highlighter strokes and boxes,
  rectangles, ellipses, lines, arrows, polylines, polygons and a pen, in five colours with line weights and fill, undo and redo. A drawing
  is attached to the model in 3D or view-locked. An **issue** is a BCF topic: status, priority, assignee, due date, comments and history,
  filter chips, search, "Other models (n)", and a count `N open issues` in the status bar. It points at views and is made from one:
  `Make issue` on a view (a new issue, or one more view of an issue), or `New issue` in the Issues tab, which captures the current view first.
  Editing the drawings updates the issue. On a phone the Issues tab is a bottom sheet. The top-bar search finds issues and views. Old
  sketches with comments or a status are offered as issues by a banner. Scripting: `window.__xrayViews`, `window.__xrayIssues`.
- **BCF** ([bcf.md](web/docs-features/bcf.md)). Open or drop `.bcf` / `.bcfzip`, apply viewpoints (camera, selection, hides,
  colours, clip planes), create issues with snapshots, comment, export BCF 2.1 or 3.0. Issues are pinned to a 3D point (numbered
  markers on the model); the drawing of a viewpoint (callouts, notes, arrows, linked measurements, shapes) is the drawings of its view, and opening a file
  makes a view of each drawn viewpoint. The drawing lives in a side file `xray-markup.json` per topic folder (the BCF XML still
  validates) and is burned into the exported snapshot.
- **Sheets** ([sheets.md](web/docs-features/sheets.md)). Open or drop a PDF drawing as sheets (one per page) next to the model, in the
  `On sheets` filter of the Views tab. A 2D sheet view covers the 3D area (`Back to model` returns) with pan, wheel and pinch zoom and
  pdf.js pages that sharpen when the zoom settles. Draw on a sheet with the same toolbar (shapes are PDF points and stay put), make an issue
  of it (snapshot of the region, a DocumentReference to the PDF in the BCF 2.1 or 3.0 zip), and `Export marked-up PDF`: a copy of
  the PDF with your drawings as real annotations (cloud, square, circle, line, arrow, ink, free text, callout) on the optional content
  layer `X-ray markups`, re-export replaces them. Annotations already in a PDF come in: ours editable, others read-only. The PDF libraries
  load on first use only. Scripting: `window.__xraySheets`.
- **Markup** ([markup.md](web/docs-features/markup.md)). The drawing engine behind views with drawings: export a landscape A4 or Letter PDF (clean
  view, view with numbered markups, table of drawings, "how to get back" block) that carries the drawings as an embedded JSON file, or the
  JSON alone (`xray-markup-set/1`), at 150, 200 or 300 dpi rendered off screen. `Update view` re-captures a view from the current camera.
  Drop either on the viewer to restore the view and the drawings; unknown GlobalIds and a different model are reported. Scripting:
  `window.__xrayMarkup`.
- **Point cloud** ([pointcloud.md](web/docs-features/pointcloud.md)). Open LAS, E57, PLY, PCD, XYZ or PTS scans, align them (Align by 3 points and Refine (ICP) with oriented point normals, room by room with `align within`, also for phone LiDAR scans), and colour
  the points by deviation from the model (tolerance 2 cm by default). `tools/make_pointcloud.py` makes a sample scan.
- **Cleanup** ([cleanup.md](web/docs-features/cleanup.md)). Rules for floating, tiny, distant, duplicate and degenerate elements
  and class groups; preview, hide and restore without changing the model. Every threshold names its unit; lengths show in mm, cm
  or m (`length unit`) and are stored in metres. The `debris-demo` model has examples of each (below).
- **Classify** ([classify.md](web/docs-features/classify.md)). Labels each element with a discipline, a sub-discipline and (for building
  elements) a MasterFormat division from a schema file. Rules decide clear cases, a signature cache gives one decision to every
  element with the same class, type and key properties, and a decision model answers the rest with typed questions and
  probabilities: the in-browser decision model (a DeBERTa-v3 zero-shot NLI model, WebGPU or WASM, any Hugging Face model id, loaded from a
  CDN at run time and cached by the browser), Decision 3.0 d3-edge (in the browser with onnxruntime-web and WebGPU from a pinned third-party ONNX export after a confirmed 1 GB download, or on a
  System One endpoint that can also get thumbnails of the element), a WebLLM model (chat, embed or hybrid), or Jev (`POST` to a configurable endpoint, pinned model
  `jev-1.13.0`). Logit scaling (**Calibrate on rules**) makes the confidence match how often an answer is right. The shipped schema is the Throughline-aligned default: load your company `Discipline` code list to replace it. Results are written
  as `XR_Classification.*` properties, so `count where discipline = 'MEC'` works. The API keys, the Hugging Face token and the thumbnails stay out of params,
  share links, views and packed pages.
- **WebXR** ([webxr.md](web/docs-features/webxr.md)), experimental. Feature detected; the `WebXR` folder and tool appear only on a
  device that supports VR or AR (or AR Quick Look). VR at real scale from the orbit camera with controller rays, trigger to select,
  squeeze for X-ray, snap turn and walking; AR with a hit-test ring, placement, and the scales `1:1` and `tabletop 1:50`.
  **Field AR** for the building site (Android Chrome with ARCore, Quest 3 / 3S): register the model on the real building by 2 or
  more point pairs (model points picked before or in the session, room points by hit test; yaw and shift solved with gravity
  kept, residuals shown), a WebXR anchor that holds it while you walk, saved sites (persistent anchors on Quest, re-tap 2 points
  elsewhere), cm and degree nudges, the looks `x-ray` / `ghosted` / `full`, a cut around you and at the storey ceiling, tap for
  the element card and its clearance, overlay snapshots that become BCF topics, a phone panel. iPhone and iPad have no WebXR in
  any browser: they get a USDZ export for AR Quick Look (placed on a surface, no registration) and a QR link. Developed and tested
  against the iwer emulator, not on a device.
- **Presets** ([presets.md](web/docs-features/presets.md)). Named looks, user presets, share links.
- **Large model** ([large-ifc.md](web/docs-features/large-ifc.md)). Size, buffers and per-stage timings of the model opened from a file.

Hover cards ([hover-info.md](web/docs-features/hover-info.md)) show name, class, storey, material and a few properties after the
pointer rests 350 ms; the default property filter also matches ArchiCAD's `BaseQuantities.*` keys.

### The debris-demo model

`?model=debris-demo` is a 400-element synthetic building (`python3 tools/synth_model.py -n 400 --debris 24 -o
web/public/models/debris-demo`) with 14 floating bolts and 10 offcuts, a cluster of three touching 12 cm boxes, one stray 300 m
away, two duplicate beams and a zero-thickness wall, all named `Debris ...` and listed in the selection set **Debris**. With the
cleanup defaults the floating, tiny, distant, duplicate and degenerate rules match all of them except the cluster (its boxes touch
each other; set the floating `mode` to `small clusters` to include it) and no structure.

## Selection sets

The **Sets** tab of the sidebar keeps named groups of elements per model ([sets-query.md](web/docs-features/sets-query.md)).
A static set lists elements saved from the selection. A criteria set stores a query and finds its members again on every
model load and every apply:

```sql
class IN ('IfcWall', 'IfcWallStandardCase') AND "Pset_WallCommon.IsExternal" = TRUE AND "BaseQuantities.NetVolume" > 2
```

The language is a SQL `WHERE` subset (`= != < <= > >=`, `LIKE`, `IN`, `BETWEEN`, `IS NULL`, `AND OR NOT`, parentheses) over
one row per element: `class`, `name`, `storey`, `storeyElevation`, `material`, `globalId`, `id`, bounds (`xMin` ... `zMax`,
`sizeX/Y/Z`, `volume`) and every property key in double quotes. Missing values are NULL with SQL three-valued logic; strings
compare without case. It is a small parser in `web/src/query/` (no SQLite), about 20 ms for 100,000 elements.
**New criteria set** opens a row builder (field, operator, value, with suggestions from the model) that writes the query,
next to a raw query box, a live match count with inline errors, and **Preview**. Each set is one line: click the name to
select and frame, **+** to add, **⋯** for Update or Re-evaluate, Rename, Edit criteria, Duplicate and Delete; a filter box
finds a set among many. Right-click a row of the Properties tab of the right sidebar (or its **⋯**) to select all elements with the same
value or the same property, copy the value, or save the equivalent query as a criteria set. Sets are stored by GlobalId
in `localStorage` (`xray.sets.<model>`) and exported as `xray-sets/1` JSON; criteria sets add `kind` and `query` and stay
readable by older versions as static sets.

## Views

The **Views** tab of the sidebar keeps named viewpoints per model and lists them with the views that carry drawings and the pages of PDF sheets, one list with filters ([saved-views.md](web/docs-features/saved-views.md)).
**Save view** (`Ctrl+Shift+S`) stores the camera (with roll, field of view and the orthographic flag), the section box and
plane, the selection, hides, pins and isolate, the exploded state, x-ray, view modes, imaging and the other look settings,
plus a small thumbnail. Click a row to restore it (the camera turns there; elements are matched by GlobalId, and missing ones
are reported in the status bar); `Shift+PageUp` / `Shift+PageDown` step through the views and **Play** shows them as a
slideshow with a dwell time. Each row has **⋯** for Update, Rename, Duplicate, Copy link (`#view=`, one view),
Draw on this view, Make issue and Delete; rows reorder by dragging and a grid toggle shows the thumbnails. Views are stored in `localStorage`
(`xray.views.<model>`), exported and imported as `xray-views/1` JSON, and packed with
`xray-pack ... --views views.json --open-view "Name"`.

## Keyboard

The common bindings (all rebindable; full list in [keyboard.md](web/docs-features/keyboard.md)). Keys are ignored while a text
field has focus. **`?` (or `F1`) opens the full cheat sheet; `Ctrl+Shift+K` opens the command palette and `/` or `Ctrl+K` focuses the search bar** ([search.md](web/docs-features/search.md)). The palette lists every action and
every button of the parameter panel.

| Input | Action |
| --- | --- |
| Left drag, wheel, right or middle drag | Orbit, zoom to the cursor, pan (BIM style; `Shift`+middle drag orbits about the point under the cursor; a double click flies to an element, a middle double click frames all; see [pointer-modes.md](web/docs-features/pointer-modes.md)) |
| Click, Shift+click | Select the element under the cursor (ghosts below 0.3 alpha are click-through); add to the selection |
| Escape | Leave Walk mode, close overlays, then clear the selection |
| `X` | Toggle x-ray |
| `F`, `Home` | Frame the selection (else all); frame all |
| Arrow keys, `Shift`+arrow keys | Orbit; pan |
| `Shift+W` | Walk mode: `W A S D Q E` and the arrows walk, strafe and turn, a drag looks around, double click drops in, `PageUp` / `PageDown` change storey, `Esc` leaves (the `W A S D Q E` keys also fly at all times in the Game navigation style) |
| `+` / `-`, `PageUp` / `PageDown` | Zoom; storey up and down |
| `Tab`, `Shift+Tab` | Next and previous selected element |
| `F6`, `Shift+F6` | Move focus between the 3D view, the left sidebar, the right sidebar and the top bar; in the model tree arrows, `Enter`, `Space` and type-ahead work ([keyboard.md](web/docs-features/keyboard.md#focus-rules)) |
| `Alt+Left`, `Alt+Right` | View history back and forward |
| Numpad `1` `3` `7` `0` `5` | Front, right, top, isometric, perspective or orthographic (`Ctrl` for the opposite side) |
| `Ctrl+A`, `Ctrl+I`, `Alt+S` | Select all visible, invert, same class |
| `H`, `Shift+H`, `Alt+H` | Hide selected, hide everything not selected, unhide all |
| `[`, `]`, `/` | Model tree, right sidebar, tree filter |
| `B`, `P`, `M`, `C` | Behind-only, peelback, imaging cycle, section box |
| `I`, `T`, `V` | Hover info, action panel, view cube and section strip |
| `1` to `9` | Presets |
| `Ctrl+Shift+S`, `Shift+PageUp` / `Shift+PageDown` | Save view; previous and next saved view |

## Presets

Applying a preset sets parameters only; it never changes the model or the selection. Built-in presets reset the sections they
touch first, so switching between them does not stack. Presets that need a focus (`behind-only`, `peelback`, `section-focus`) show
nothing useful with an empty selection.

| Key | Preset | Group | What it does |
| --- | --- | --- | --- |
| 1 | `coordination` | Review | The factory x-ray view: modes, imaging, section, clearance and cinematic extras off. |
| 2 | `hide-blockers` | Review | Occluders fade to nothing (`alphaMin 0`), everything else stays solid. |
| 3 | `behind-only` | Cutaway | Behind-only with `cut + cap`. |
| 4 | `peelback` | Cutaway | Peelback with x-ray outside the window. |
| 5 | `peel-only` | Cutaway | Peelback, everything outside the window solid. |
| 6 | `stacked-floors` | Review | Front-weighted layers (`layerFalloff 0.3`) and a depth grade. |
| 7 | `radiograph` | Imaging | Radiograph style, classic palette. |
| 8 | `mri-scan` | Imaging | MRI style with the scan sweep running. |
| 9 | `section-focus` | Cutaway | Section box fitted to the selection, with caps. |
| - | `presentation` | Presentation | Dressing, bloom, fly-to, reveal and the sweep on. |
| - | `clearance-review` | Review | Clearance colouring with the default bands. |
| - | `plain` | Basic | X-ray off. |

You can save the current settings as your own preset, export and import them (`xray-presets/1`), and share one as a link.
An installation can replace or add presets with `web/public/xray.presets.json`. See [presets.md](web/docs-features/presets.md).

## Settings and tooltips

Every control of the panel has a tooltip with four lines: Intent, Impact, Use and Ref (the section of the report). Hover for
350 ms, or focus a slider with the keyboard. **Impact** is the plain-language effect you will see when you move the control.
[docs/SETTINGS.md](docs/SETTINGS.md) is the same text as a reference table; it is generated from `web/src/ui/helpText.ts` by
`npm run docs`, so edit the source, not the table.

The whole parameter set can be exported as JSON (`xray-params/1`, folder Export / import), imported again, and a small part
(model, classification, sightlines, display, camera, view modes, imaging, section) is carried in a share link.

### Class styles

Per-class base appearance, set at build time and editable at runtime: "steel at most 80 % opaque" is `"Steel": { "alphaMax": 0.8 }`.
The config file is `web/public/xray.config.json` (`xray-config/1`):

```json
{
  "schema": "xray-config/1",
  "classStyles": { "Steel": { "alphaMax": 0.8 }, "IfcColumn": { "floor": 0.5 }, "IfcGrid": { "hidden": true } },
  "materialAliases": { "Steel": ["IfcMember", "IfcBeam:steel", "IfcColumn:steel", "IfcPlate"] }
}
```

| Field | Effect |
| --- | --- |
| `alphaMax` | Caps the element's opacity in every bucket: `alpha = min(alpha, alphaMax)`. Focus elements are exempt unless the style is keyed by their own ifcClass. |
| `alphaMin` | Replaces `sightlines.alphaMin` for the class: the deepest ghosting an occluder of this class reaches. |
| `floor` | Opacity floor (Algorithm 7) for the class. |
| `color` | `[r, g, b]` in 0..1, replaces the base colour. |
| `hidden` | Hides the class. |

Keys are an ifcClass or a material alias. An alias lists what it covers: `IfcMember` matches every element of the class,
`IfcBeam:steel` also needs the material name to contain `steel`. Precedence, lowest first: `xray.config.json`, the `styles` /
`materialAliases` fields of the model sidecar, runtime edits (stored per model in `localStorage` under
`xray.classStyles.<model>`; buttons Reset to config, Export JSON, Import JSON). `ifc2glb.py` and `synth_model.py` bake the config
into a sidecar with `--config`. Code: `src/styles.ts`, `src/plugins/classStyles.ts`, `tests/class-styles.test.ts`.

## Development

Prerequisites: Node 22 and npm (`cd web && npm install`: three 0.187, three-mesh-bvh 0.9, lil-gui 0.21, web-ifc 0.0.78, vite 8,
vitest 5, typescript 5.9). To regenerate models: Python 3.13 with `ifcopenshell` 0.9 and `numpy`. For the benchmark and the smoke
scripts: the preinstalled Playwright Chromium (`/opt/node-tools/node_modules/playwright`, or set `PLAYWRIGHT_MODULE`).

**Convert** (from the repository root). The converted models are checked in under `web/public/models`; each run writes
`<name>.glb` (one node per element) and `<name>.json` (the `xray-model/1` sidecar, see `SPEC.md`):

```sh
python3 tools/ifc2glb.py models/Building-Structural.ifc models/Building-Architecture.ifc models/Building-Hvac.ifc -o web/public/models/building
python3 tools/ifc2glb.py models/Infra-Plumbing.ifc -o web/public/models/plumbing
python3 tools/make_process_plant_ifc.py -o models/Process-Plant.ifc                    # synthetic process unit (seed 1)
python3 tools/ifc2glb.py models/Process-Plant.ifc -o web/public/models/process-plant
python3 tools/synth_model.py -n 5000 -o web/public/models/synth5k                    # synthetic benchmark model
python3 tools/synth_model.py -n 400 --debris 24 -o web/public/models/debris-demo     # cleanup demo
python3 tools/ifc2glb.py models/Linear-Bridge.ifc -o web/public/models/linear-bridge  # IFC 4.3 bridge
python3 tools/ifc2glb.py models/Building-Structural.ifc models/Building-Architecture.ifc models/Building-Hvac.ifc --config web/public/xray.config.json -o web/public/models/building   # --config bakes the class styles and material aliases
python3 tools/make_sample_issue_lists.py                                             # sample issue lists in web/public/samples
python3 tools/validate_glb.py web/public/models/debris-demo                          # independent glb + sidecar check
python3 tools/make_pointcloud.py                                                     # sample scans in web/public/samples
python3 tools/make_pointcloud.py --phone                                             # phone LiDAR style scan of one room
```

`ifc2glb.py --props none|common|all` controls the hover properties (default `common`).

**Run, test, build** (from `web/`):

```sh
npm run dev          # vite dev server, 127.0.0.1:5173
npm run typecheck    # tsc --noEmit
npm test             # vitest run: algorithms, worked example, geometry, renderer maths, every plugin's pure part, IFC import and parity, docs checks
npm run build        # typecheck + production bundle in web/dist
npm run preview      # serve web/dist on 127.0.0.1:4173
npm run docs         # regenerate docs/SETTINGS.md from src/ui/helpText.ts
```

`/demo.html` is the standalone renderer demo without the algorithms. `tests/worked-example.test.ts` reproduces the report's numbers
on synthetic boxes (S1 Host weight 1.0, B1 0.741, W1 0.02, C1 Far, S1 occlusion about 0.75, target alpha about 0.24).

**Benchmark and smoke scripts** (from `web/`; each starts its own vite server; the smoke scripts read the port from `SMOKE_PORT`, `bench.mjs` from `BENCH_PORT`):

```sh
node bench/bench.mjs                  # synth5k and building: Algorithm 1 and 2 times, frame times; writes bench/RESULTS.md
node bench/bench.mjs building --scope=near
node bench/bench-large-ifc.mjs        # large IFC import (see bench/RESULTS-large-ifc.md)
node bench/smoke-open-file.mjs        # file opening, drag and drop, cancel, federation
SMOKE_PORT=5401 node bench/smoke-cleanup.mjs
```

`bench/bench.mjs` selects the first IfcDuctSegment, orbits the camera through 36 positions and records Algorithm 1 and 2 times, rays
per update and frame times. Swiftshader is CPU rasterisation: its frame times are not GPU numbers, while the Algorithm 1 and 2
timings are CPU JavaScript and meaningful. There is one `bench/smoke-*.mjs` per feature (`ls web/bench`).

**The smoke runner** (`bench/run-smokes.mjs`, details in [web/bench/README.md](web/bench/README.md)) runs smokes one after the other on one port
with one vite cache, a time limit each and one summary line each (`name rc=0 pass=63 fail=0 64s`):

```sh
npm run smoke:fast                      # about 12 minutes: start-up, keys, tree, undo, issues, 4D, scripts, help (8 smokes)
npm run smoke:full                      # every bench/smoke-*.mjs and help-smoke.mjs, about 2 to 3 hours
node bench/run-smokes.mjs --tier fast --list     # what would run, without running it
node bench/run-smokes.mjs --only keys,sheets --port 5800 --cache /tmp/vc
```

Run `npm run typecheck` and `npm test` first (they take under a minute); run `smoke:fast` before a release and `smoke:full` after changes
that reach many features. In a git worktree whose `web/node_modules` is a symlink to another checkout the dev server and the smokes allow the
real `node_modules` path (`server.fs.allow` in `web/vite.config.ts` and `bench/vite.smoke.config.mjs`), so PDF smokes work there too.

**Release notes.** `CHANGELOG.md` lists what changed per viewer release; the viewer shows the newest release's lines once, the first time a
browser opens a new version (`web/docs-features/whats-new.md`). A release is built with `RELEASE=1 npm run bundle` and named by
`tools/release_viewer.sh`.

**Single file and zip** (from `web/`):

```sh
npm run bundle                 # typecheck, vite build (vite.single.config.ts), inline everything -> web/dist-single/xray-viewer.html
npm run bundle -- --all        # also embed synth5k (about +9.5 MB)
npm run bundle -- --no-ifc     # without the IFC reader -> web/dist-single/xray-viewer-no-ifc.html
npm run template               # templates for xray-pack in web/dist-single (rebuilt automatically when stale)
npm run zip                    # same as: bash tools/make_zip.sh -> /home/user/xray-ref-dist/xray-ref.zip
```

Each viewer handed out gets a numbered name, `xray-viewer-v<N>-<YYYYMMDD>-<sha>.html`. `bash tools/release_viewer.sh` (from the repo
root, after `npm run bundle`) adds 1 to the number in `tools/viewer-release.txt`, takes the short hash of the source commit, copies
the viewer under that name to `/home/user/xray-ref-dist/viewers/` and refreshes the root `xray-viewer.html`. Commit the counter
file afterwards. To put the same name in the zip: `XRAY_VIEWER_NAME=<that name> bash tools/make_zip.sh`.

**One command for a release.** `bash tools/release.sh v60 --out DIR` runs the steps above in order and leaves three files in `DIR`: the numbered
viewer, `xray-ref-v60-source.zip`, `xray-sample-house-v60.html` and `xray-sample-process-plant-v60.html` (made by `web/tools/make-field-sample.mjs`). Write the release notes under
`## Unreleased` in `CHANGELOG.md` and commit them first. The script refuses a dirty tree (`web/bench/*.png` aside), a number that is not the last
release plus 1 and an empty Unreleased section; then it runs `smoke:fast` (port 5951), renames Unreleased to `## v60 - <date>` (commit
`Changelog: v60`), builds with `RELEASE=1`, names the viewer, commits `Release v60`, makes the zip, reopens `## Unreleased` (commit
`Changelog: reopen Unreleased`) and builds the field sample. It stops at the first failure, and it never pushes: the last lines print the
`git push` command. Options: `--check` (tsc and vitest first), `--no-smoke`, `--no-field-sample`, `--dry-run` (checks and prints the steps,
changes nothing), `--trailer 'Key: value'` (repeatable, or `RELEASE_TRAILERS` with one per line) to end every commit message with those lines; no
author or tool names are built in.

The single file has the app JS and CSS, `xray.config.json`, `xray.presets.json` and the models `building`, `fzk-haus`, `plumbing`
and `debris-demo` inlined (`window.__xrayEmbeddedModels`, `__xrayEmbeddedConfig`, `__xrayEmbeddedPresets`); `synth5k` only with
`--all`. `process-plant` is embedded as its IFC file, gzip-compressed (0.29 MB, `window.__xrayEmbeddedIfc`), and the built-in IFC reader
reads it when you choose it, so the file needs no glb. A sample that the file does not carry shows in the Sample Projects menu as
"needs the served app or the zip". The IFC reader (web-ifc's worker script and wasm, gzip and base64) adds 1.2 MB and is inflated when
the first file is opened. The zip contains the repo without `node_modules`, `dist` and `dist-single`, the single file at its root, and always the
`web/public/models` files. Opened from `file://` the bundle makes no network requests (checked by `node bench/single-file.mjs`);
a plain `web/dist` build cannot be opened by double-click because browsers block module scripts from `file://`.

### Plugin architecture

`src/app.ts` is the core: loader, renderer, `XrayController`, the lil-gui panel and the status bar. Everything else is a plugin
listed in `src/plugins/index.ts` (order matters: hooks run in this order; `help` runs after every panel-building plugin,
`panelDock` last, `boot` at the very end).

- **`AppPlugin` hooks** (all optional): `install(app)` once after the GUI exists and before the first model; `onModel(app)` after every
  model install; `onStatic(app)` after the selection, classification or settings changed (Algorithm 1 has run);
  `onFrame(app, now, dt)` before the frame renders (return true to force a render-state upload); `afterFrame(app, now)`.
- **Action registry** (`src/input/actions.ts`): `registerAction({ id, label, group, keys, run, hold?, repeat?, enabled? })`. The
  keymap, the cheat sheet, the palette and the shortcut editor all read it, so an action gets a key, a cheat sheet row and a palette
  entry for free.
- **Tool registry** (`src/tools/registry.ts`): `registerTool({ id, label, title, icon, order, panel?, toggle?, isActive? })` puts a
  button in the action panel; `panel(container, app)` builds the drawer.
- **Param sections** (`src/ui/params.ts`): `registerParamSection(name, { collect(), apply(value, bad, path), share? })` adds a section to the exported
  `xray-params/1` document; `bad.push(path)` in `apply` reports unusable keys. Presets, `xray-pack --params` and share links use it.

To add a plugin:

1. Create `src/plugins/myThing.ts` exporting `const myThingPlugin: AppPlugin = { name: 'myThing', install(app) { ... } }`; keep the
   logic that needs no DOM in its own module (`src/myThing/`) so it can be tested with vitest.
2. In `install`, add a lil-gui folder (`app.panel.addFolder(...)`) and register a tool (`registerTool`) with a drawer if it needs one.
3. Register actions with `registerAction` and a params section with `registerParamSection` (`share: true` only for small ones).
4. Import the plugin and add it to `PLUGINS` in `src/plugins/index.ts` at the position its hooks need; expose a
   `window.__xrayMyThing` object for scripts and smoke tests.
5. Write `tests/myThing-*.test.ts` for the pure part, a `bench/smoke-myThing.mjs` if it draws, and `web/docs-features/myThing.md`;
   add help text for its controls in `src/ui/helpText.ts` and run `npm run docs`.

## Code map: report algorithms to code

| Report algorithm | File | Function |
| --- | --- | --- |
| 1. Static classification (Focus, Host, Near, Far, proximity weight) | `web/src/algo/classify.ts` | `classify`, `classifyFromFocus`, `connectedRun`, `bufferRadius` |
| 2. Sightlines: sample, ray cast, occlusion, importance, target alpha | `web/src/algo/sightlines.ts` | `collectSamples`, `castSamples`, `sightlines` |
| 2. (L10-11) floors and smoothing, render-state write | `web/src/algo/sightlines.ts` | `smoothAlpha`, `applyRenderState` |
| 3. Coarse-to-fine candidate filtering (AABB, then mesh) | `web/src/algo/classify.ts`, `web/src/render/geometry.ts` | `boxDistance` in `classifyFromFocus`; `BvhGeometryProvider.intersects`, `surfaceDistance` |
| 7. Opacity floors from pins (user, category, project) | `web/src/algo/overrides.ts` | `computeFloors` (viewpoint rules are a hook, `extraFloor`) |
| 8/9. Category tiers and tiered sightlines | `web/src/algo/tiers.ts` | `classifyTiers`, `sightlinesTiered` |
| 10. View mode: behind-only (plane from camera and focus, front treatment) | `web/src/viewModes/maths.ts`, `web/src/render/viewModeGlsl.ts` | `behindFragment` (CPU), `vmEval` (GLSL) |
| 11. View mode: partial peelback (focus mask, jump flood, window `r(z)`) | `web/src/viewModes/maths.ts`, `web/src/render/viewModeGlsl.ts` | `peelFragment` (CPU), `vmEval` and the mask and flood passes (GLSL) |
| 12. Floating element detection (contact graph, main component) | `web/src/cleanup/analysis.ts` | `analyse` (floating rule) |
| 13. Penetration schedule (sweep, intersect, orientation, opening status) | `web/src/penetrations/analysis.ts` | see the file header |
| Geometry queries (ray all-hits, distance, samples) | `web/src/render/geometry.ts` | `BvhGeometryProvider` |
| Update sequence and per-frame easing | `web/src/controller.ts` | `XrayController.reclassify`, `updateSightlines`, `tick` |
| UI, input, debounce, status bar | `web/src/app.ts`, `web/src/ui/statusBar.ts` | `ViewerApp`, `StatusBar` |
| Ghost, focus and edge passes; order-independent transparency | `web/src/render/renderer.ts`, `shaders.ts`, `ghostMath.ts`, `oitMath.ts` | `XrayRenderer` |

The report's algorithms 4 to 6 are not tagged in the code.

### Deviations from the report

1. **Selection always joins Focus, whatever its class.** Algorithm 1 line 1 keeps only selected elements whose class is in
   `focusClasses`, so selecting furniture, a footing or a slab gave an empty Focus. Here every selected element is Focus. The
   ConnectedRun expansion (ports and systems) still applies only to selected elements whose class is in `focusClasses`. Context
   excludes the whole Focus set, so selecting a slab makes the other slabs and walls Context. The tiered variant puts a selected
   element of any class into the top tier.
2. **Far elements that block a sightline ghost.** The report casts rays only against Host + Near, so an exterior wall 3 m from the
   duct between camera and duct never ghosts. With `sightlines.occluderScope = 'all'` (default) every Context element is a ray
   candidate. Host and Near use `target = alphaMax + (alphaMin - alphaMax) * occlusion^gamma * proximityWeight`. Far elements have
   no proximity weight; they get `farWeight` (0.7) and a ceiling of 1: `target = 1 + (alphaMin - 1) * (occlusion^gamma * farWeight)`.
   A Far element that blocks nothing stays opaque; one that blocks the whole focus settles at 0.40 with the defaults. Pins and floors
   apply to Far too. `occluderScope = 'near'` restores the report exactly.
3. **Stacked occluders are weighted by depth order.** The report credits every occluder on a ray with 1 hit, so three slabs over the
   same rays land on the same alpha and composite into a veil. The ray caster returns hits ordered towards the camera; order `k = 0`
   is nearest the camera. `sightlines.layerWeighting` sets the credit: `front` (default) `layerFalloff^k` (0.5: 1, 0.5, 0.25),
   `budget` 1 if `k < layerBudget` (default 2) else 0, `uniform` 1 (the report). A single occluder per ray always has credit 1, so the
   worked example is the same in every mode. With the test fixture (three 250 mm slabs, 300 mm apart) `front` gives occlusions
   1.0 / 0.5 / 0.25 and target alphas 0.15 / 0.36 / 0.50 from the top slab down (`tests/stacked-layers.test.ts`).

## Known limitations

Rendering and picking

- "Focus in front" draws the focus with the depth test off; it is never occluded, including by opaque far elements.
- Ghost blending is order independent only when float colour buffers exist (weighted blended OIT); without them, overlapping ghosts blend in draw order.
- Picking uses the CPU BVH, ignores explode offsets, and treats non-focus elements below 0.3 alpha as click-through; with a view mode on it also skips what the mode removes (approximate for the peel window rim).
- Smoothing is per frame, not per unit time, so convergence depends on frame rate. Swiftshader frame times are CPU rasterisation, not GPU numbers.
- With X-ray off everything is opaque and user hides are not applied. Viewpoint rules of Algorithm 7 (floor underfoot, exterior wall) are not implemented; `occluderScope = 'all'` covers the exterior wall case.
- Caps (behind-only, peel, section) are back faces, not cap polygons: an open mesh shows its back faces in the cap colour, and a ghosted element is cut without a cap.
- Imaging needs float colour buffers (otherwise the style stays `standard`), assumes closed solids, and overlapping elements add up; the peel window is computed at half resolution.
- The section box is axis aligned in the viewer frame and its handles are drawn without depth testing.
- The in-memory distance cache assumes a static model; call `clearCaches()` if geometry changes.

Opening files

- Only what web-ifc can mesh is shown: some `IfcAdvancedBrep`, B-spline, unusual boolean or swept shapes, and IFC4X3 alignment geometry are silently missing; `[ifc-import]` in the console counts products without geometry. Openings web-ifc cannot subtract leave the host solid.
- IFC2X3 and IFC4 are well trodden; IFC4X3 beyond the sample files is untested.
- Memory is about 25 times the file size at 40 MB (file, wasm heap, typed arrays, glb, geometry, BVH); the extraction worker's wasm heap is not returned until it ends. Files of tens of MB are practical, a few hundred MB are not. No streaming, no level of detail.
- Properties are the element's own sets only (no type properties, no bounded, list or table values), at most 24 per element.
- The edge geometry is all or nothing per model. After the early merge the model install is short, but `onModel` hooks of other plugins take about 1 s at 100,000 elements.
- The single-file bundle has no copy of the point cloud worker (it parses on the main thread) and needs `Worker` from a Blob URL and `DecompressionStream`; Firefox and Safari were not tested.
- `localStorage` on `file://` is per browser profile; stored sets and style edits may not survive reloads in some browsers.

Coordination tools

- Cleanup: bounds-based contacts treat a box as solid (turn on `precise contacts` for curved elements); matches are hidden, not deleted.
- Clearance colours whole elements, not regions; the host of the focus always shows as clash. It shares `renderer.state.color` with the cleanup preview and debug colours: switch one off before the other.
- Penetrations: every overlapping MEP and host pair counts, including an element ending inside the host; the schedule is a candidate list. A sidecar without opening bounds reports `unknown` (reconvert, or open the IFC in the browser). At most 500 rows are listed.
- BCF: orthographic cameras are approximated; viewpoint roll, lines, bitmaps and colour alpha are ignored; elements match by GlobalId only; existing topics can change status and gain comments but not other fields; no zip64; pins and annotations reach other tools only as the burned snapshot and the viewpoint selection.
- Point clouds: one cloud at a time; no LAZ (convert with PDAL or LAStools); E57 only with the standard bitPackCodec, without images; auto-align is a coarse bounds-centre match; 3-point alignment and point-to-plane ICP are rigid (uniform scale only for 3 points, on request), so scan drift is not corrected: ICP reports where the fit degrades (3 x 3 plan grid) and `align within` aligns one room at a time; deviation is distance to the nearest surface, measured up to 5 times the tolerance.
- Presets reset and apply settings only; the active mark is a settings comparison and can be cleared by an unrelated animation.

Packaging

- `xray-pack` embeds the model as base64 (4/3 of the glb) and browsers get slow on pages of more than a few tens of MB; one glb per page, IFC and glb cannot be mixed; `--camera` is in the viewer frame; `--preset` and `--open-tool` are skipped with a console warning when the plugin is absent.
- The sample models `building` and `plumbing` have no `IfcRelVoidsElement`, so Host detection uses the geometric fallback; `synth5k` and `debris-demo` have synthetic openings.

## Model sources and licences

- `models/Building-*.ifc` and `models/Infra-*.ifc`: buildingSMART Sample-Test-Files, IFC 4.0.2.1 Simple-Scene set (repository commit
  `80d976a9`, retrieved 2026-10-30).
- `models/AC20-FZK-Haus.ifc`: the KIT FZK-Haus exported from ARCHICAD 20, taken from the IfcOpenShell repository (v0.9.0,
  `docs/ifcopenshell-cpp/models`), whose licence is LGPL-3.0-or-later. The file itself has no licence header; KIT publishes it as a
  freely usable sample, but check upstream before redistributing it outside this reference project. See `models/NOTE.md`.
- `web/public/models/*`: converted from the files above by `tools/ifc2glb.py`; `synth5k` and `debris-demo` are generated by
  `tools/synth_model.py` and `web/public/samples/building-scan.*` and `building-phone-scan.ply` by `tools/make_pointcloud.py` (no external source).
- web-ifc 0.0.78 (MPL-2.0, https://github.com/ThatOpen/engine_web-ifc) reads IFC in the browser. It is used unmodified; the
  single-file viewer and `xray-pack --ifc-reader` embed it and keep the notice in the page. The MPL text is in
  `web/node_modules/web-ifc/LICENSE.md`. `ifcopenshell` (LGPL) stays a build-time tool of the converter.
- three.js, three-mesh-bvh and lil-gui are MIT; versions are pinned in `web/package.json`.
- E57 test fixtures (`web/tests/fixtures/pointcloud/e57-*`): written with pye57 (MIT) / libE57Format (BSL-1.0) by
  `web/tests/fixtures/make_e57_fixtures.py`, both test-time tools only (the viewer's E57 reader is its own code). Two files are copied
  from https://github.com/asmaloney/libE57Format-test-data: `e57-ref-bunny-int32.e57` (libe57.org example data, "Test Data
  License", MIT style) and `e57-las2e57-colour.e57` (LAStools las2e57 output, CC0 1.0).
