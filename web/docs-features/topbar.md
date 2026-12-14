# Top bar

A thin strip (32 px) along the top of the canvas (`#xray-topbar`, inside `#stage`, so it spans the stage between the model tree and the right sidebar). On the left a segmented control with six visualisation modes; to the right a host element, `#xray-topbar-search`, that takes the rest of the width. The search bar ([search.md](search.md), `src/plugins/awesomeBar.ts`) mounts into it; the top bar itself leaves it empty. Code: `src/ui/topBar.ts` (pure model and DOM), `src/plugins/topBar.ts`. Tests: `tests/topbar.test.ts`. Smoke: `SMOKE_PORT=5708 node bench/smoke-topbar.mjs` (screenshots `bench/topbar-*.png`), `node bench/smoke-see-through.mjs` for See-through. See-through code: `src/model/exterior.ts` (pure exterior detection), `src/model/seeThrough.ts` (pure targets and look), `src/plugins/seeThrough.ts` (state, strip, params section). Tests: `tests/exterior.test.ts`, `tests/see-through.test.ts`.

## The six modes

A mode is a thin wrapper: a click applies a built-in preset through `window.__xrayPresets.apply`, so modes, presets, saved views, the share link and `xray-pack --preset` stay one thing.

| Mode | Key | Preset | What it sets |
| --- | --- | --- | --- |
| Solid | `Shift+0` | `solid` (new) | The neutral baseline and the way back from every other mode: x-ray off, so no sightline or ghost transparency (every element is drawn opaque whatever the x-ray alpha and ghost settings are); imaging standard; view modes (peel, behind) off; bloom, edge glow and auto orbit off. Unlike `plain` it does NOT reset section planes or boxes, or clearance: a cut is not a transparency. Materials that are transparent in the IFC (glass) and class styles with their own `alphaMax` keep that transparency. |
| Ghost | `Shift+1` | `coordination` | The classic sightline x-ray, the factory look and the baseline: x-ray on, sightlines, far mode and display at their defaults, view modes, imaging, section and clearance off, bloom, edge glow and auto orbit off. |
| Radiograph | `Shift+2` | `radiograph` | `imaging.style radiograph`, `palette classic`, bloom and edge glow off: the model as a medical x-ray picture, the selection as bright bone. See [imaging.md](imaging.md). |
| Glow | `Shift+3` | `focus-glow` (new) | `cinematic.edgeGlow` on with `glowScope focus`, plus the selective `bloom`: the selection gets a soft halo and a bright outline; the context stays ghosted. |
| Cutaway | `Shift+4` | `peel-only` | `viewModes.peel` enabled with `outside solid`, `sightlines.alphaMax 1`, bloom and edge glow off, frames the selection: a window shaped like the selection is cut through whatever blocks it and everything else stays solid. |
| See-through | `Shift+5` | `see-through` (new) | `seeThrough` on with its factory settings (target `outer-walls`, opacity 0.2, colour loss 0.8, windows and doors follow), x-ray off, view modes, imaging, bloom, edge glow and auto orbit off. A static ghosting: the target elements are drawn at a fixed low opacity and desaturated, everything else as it is. See below. |

Why `peel-only` for Cutaway. Tried on `fzk-haus`, window 22, from outside: the peel window with solid surroundings shows the selection inside the room with a clean edge, and the model stays readable. Peelback (the same window with ghosted surroundings) leaves the roof timbers as a grid of lines over the window. Behind-only plus peel throws away everything in front of the selection and leaves a floating wedge. A section box fitted to a small selection (`section-focus`) clips the model down to the window and hides the context altogether. A larger selection (a room, a storey) also works with `section-focus`; that preset stays on key `9`.

## See-through

Not the sightline x-ray (that is Ghost): See-through ghosts a fixed set of elements, whatever the camera or the selection do. The set is the setting `view.seeThrough.target`:

| Target | Ghosted |
| --- | --- |
| `outer-walls` (default) | exterior walls, curtain walls included, and the exterior facade pieces (curtain-wall members, plates, parts and proxies, see Exterior detection) |
| `shell` | outer walls and facade pieces, roofs (`IfcRoof`, slabs of type ROOF, the top slab), exterior slabs and exterior coverings: the envelope |
| `all-walls` | every wall, and the exterior facade pieces (the facade is the wall of a building whose skin is not modelled as walls) |
| `all-but-selection` | everything except the selection and the elements that the issues naming a selected element refer to (nothing selected: everything) |

`view.seeThrough.opacity` (0.05 to 1, default 0.2) and `view.seeThrough.desaturate` (0 to 1, default 0.8) set how ghosted; `view.seeThrough.includeOpenings` (default on) makes the windows and doors of a ghosted wall follow it, and `view.seeThrough.enabled` is the switch the mode sets. All five are in the params section `seeThrough` (so saved views, presets, `xray-pack --preset` and the share link carry them), in the settings registry (scope user; `opacity` and `desaturate` blend in a film), and in the operators `settings.get/set`. The scripting language: `mode see-through` (or `seethrough`), `set view.seeThrough.opacity to 0.3`.

- **Strip.** While the mode is on, a strip under the bar (`#xray-seethru`) holds the target list, the two sliders, `Opacity` and `Colour`, and the `Windows and doors` check box. Changes are live. The strip hides when the mode goes off. The highlight of the mode follows `seeThrough.enabled`, so moving a slider (which the presets mark ignores: `seeThrough.target|opacity|desaturate|includeOpenings` are in the hash ignore list) leaves the button lit; a click on the lit button goes to Solid like the others.
- **Rendering.** No new shader. `controller.setSeeThrough(look)` caps the element's alpha (below 0.999 the element is drawn by the ordinary ghost pass, order-independent when `view.rendering.orderIndependent` is on) and bakes the desaturation into the element colour with the cool grey of the ghost shader; while the mode is on the shader's own `ghostDesaturate x transparency` is locked to 0 (renderer `lockGhostDesaturate`), so the Colour slider is the whole desaturation. It works with x-ray on or off, like a class style's `alphaMax`. Hidden elements stay hidden; section planes and boxes cut the ghosts as usual.
- **Little found.** When a target ghosts under 1 % of the model, or under 20 elements that are also under 10 % of it (not for `all-but-selection`), the strip adds a line (`#xray-seethru-note`, `role="status"`) in plain words with a hint, for example "Only 26 elements found as outer walls. Try Shell or All walls." ("Nothing found as ..." for none). Its tooltip has the technical detail: the count and the classes ghosted. The text is set with `textContent`; `__xraySeeThrough.note()` returns `{ text, detail }` or null.
- **Selection.** A selected element is never ghosted, in every target; it is drawn solid with the selection highlight (the yellow tint). With x-ray off nothing is a focus element, so in this mode the controller puts the selection through the focus pass (`FLAG_FOCUS`, drawn in front of everything), which is what shows an element inside the building behind walls that stay solid; before this, such a selection could not be seen at all. Deselecting, or leaving the mode, takes it back to normal.
- **Exterior detection** (`src/model/exterior.ts`, pure, cached per model on its element array; `exteriorOf(model)` or `analyseExterior(elements, { hosts, parts })`): the element's `IsExternal` property wins, both ways (`Pset_WallCommon.IsExternal`, a `*Common` set first). A wall without it is exterior when a long face lies within 0.15 m of the outline of its storey's walls (convex hull; the building's outline when the storey's is much smaller) and the point just outside that face is outside the outline. Roofs: `IfcRoof`, `IfcSlab` of PredefinedType ROOF, else the slab whose top is the top of the building with no slab above it. Slabs: `IsExternal`, else BASESLAB. Coverings: `IsExternal`, else ROOFING or CLADDING. Windows and doors follow their host wall (relations `hosts`), else their own `IsExternal`, else sit inside an exterior wall or facade piece, else lie on the outline like a wall.
  - *Facade pieces.* `IfcMember`, `IfcPlate`, `IfcBuildingElementPart` and `IfcBuildingElementProxy` (curtain-wall frames and glass, cladding, or a facade modelled as proxies: the S_Office model has 1961 proxies and 650 parts and 10 walls). Their own `IsExternal` first. A part with an aggregate parent in the model (IfcRelAggregates, kept as relations `parts`: `[part, parent]`, when both have geometry) follows the parent: the parts of an outer wall are outside, of an inner wall inside, of a roof are roof. Otherwise: the piece is outside when a face lies on the outline (as a wall), or when it lies within 3 m of the outline and a line from the middle of one plan face, at its mid height, leaves the building without meeting an upright wall, column, beam or facade piece (this is what finds the glass of a facade that is recessed behind a wider convex outline: an interior desk next to the glass meets the glass and stays in). They are listed in `outerFacade` (and `facade`, all candidates).
  - *The outline.* Built from the walls (the floor slabs when there are none) and, for the facade pieces, from the pieces too, so a model whose facade is proxies still has an outline. A piece widens the outline only when it is upright (a flat tile, membrane or kerb is not), is joined in plan, within about a metre through other elements, to a wall or slab, and its centre is within 15 m or 0.6 times the diagonal of the walls' outline from it; so a fence across a car park, a survey marker or a lone proxy 190 m off does not stretch it. A wall is judged against the walls-only outline as before and against the wider one, so adding facade pieces never takes an outer wall away.
  - *Limits.* A re-entrant outline (an L or a courtyard) is a convex hull, so a wall facing the courtyard is judged inner unless it has `IsExternal`; a diagonal wall is judged by its box. Furniture, MEP and other classes are never facade. A proxy that lies on the outline is taken for the facade: a site fence or a kerb modelled as proxies right against the building can be ghosted with it. Elements the file gives no geometry for are not seen at all.
- **API.** `window.__xraySeeThrough = { config, set(partial), state(), exterior(), ghostedIds(), note(), strip }`.

## The highlight follows what is applied

The active mode is the one whose preset the presets engine reports as active (`window.__xrayPresets.active()`), polled four times a second:

- Click a mode, press `Shift+0` to `Shift+5`, pick the preset in the drawer, press key `1` or `7`, or restore a saved view taken under a mode preset (the views plugin calls `markActive`): the bar highlights the matching mode (`aria-pressed="true"`).
- The engine compares a hash of the collected parameters once a second (see presets.md, "The active mark"); when any setting differs the mark and the highlight clear, and they come back when the settings return to the mode's state (x-ray off and on again lights Ghost again). The bar does not show "modified".
- Another preset (`hide-blockers`, `mri-scan`, a user preset) highlights nothing.
- At start, when nothing was changed after the first model (no `#p=` link, no boot preset or params), the bar marks `coordination` (via `markActive`), so Ghost is lit for the factory look. The hash for this check ignores `classStyles` and `materialAliases`, which load from `xray.config.json` after the model.
- Clicking a lit mode again (Ghost, Radiograph, Glow, Cutaway, See-through) switches to Solid, so the bar always offers an explicit way back; Solid is then lit. Clicking Solid while it is lit does nothing. Solid keeps section planes, boxes and clearance, so a cut survives the way back; use the `plain` preset (drawer) to reset those too. The Shift+0 key behaves the same.

## Visibility

- Parameter `topBar.visible` (params section `topBar`, default on; not in the share link, not stored in saved views, ignored by the presets hash). Panel folder `Top bar`, control `Show top bar`; key `Shift+t`; `window.__xrayTopBar.setVisible(v)`. The choice is remembered in localStorage `xray.topbar`.
- Hidden in a kiosk page (`xray-pack --kiosk`), with `--no-topbar` (boot `topBar: false`), and while a WebXR session runs. `window.__xrayTopBar.shown()` tells whether it is on screen.

## Layout

- The bar registers its rect with the shared overlay (`ov.reserve('topbar', ...)`), and the overlay counts `#xray-topbar` as a top inset, so measure labels, penetration markers, BCF pins, callouts and legends stay below it.
- The tool strip and its drawer start below the bar (CSS variable `--tb-h`, set on `body` together with the class `tb-on`; `0px` when hidden). The status bar, the gizmo and the right sidebar are unchanged. On a phone (max-width 700 px) the model tree is an overlay and the right sidebar a bottom sheet; their rails start below the bar too.
- The modes in the bar are the same looks as the X-ray and Imaging tools of the tool strip, so those two tools sit in the More tools list ([toolbar.md](toolbar.md)); the setting `ui.showAllTools` puts them back on the strip.
- Between the modes and the search host sit two buttons, `Add` (Add to selection) and `Export` (`Shift+E`, the Export menu, see [exports.md](exports.md)). When the bar is 1000 px wide or less (a container query, so it follows the sidebars, not the window) both keep their place and lose their words: 30 px icons with the label as the accessible name, so the search keeps its width.
- Phone (390 x 844): the six modes become 30 px icon-only buttons (the bar fits at 390 and 360 px); the label stays as the accessible name (`aria-label="Radiograph (Shift+2)"`); the search host shrinks (minimum 60 px) but stays.

## Scripting

`window.__xrayTopBar = { modes(), active(), apply(id), setVisible(v), visible(), shown(), host }`. `apply('radiograph')` does what a click does, including "again switches to Solid". Actions: `topbar.mode.solid`, `topbar.mode.ghost`, `topbar.mode.radiograph`, `topbar.mode.glow`, `topbar.mode.cutaway`, `topbar.mode.seethrough` (group Modes) and `topbar.toggle` (group Panels).

## Plugin order

`topBarPlugin` is the first plugin: it creates the bar and the search host before the other plugins install (the search plugin mounts into the host), and its first `onModel` records the factory settings hash before any other plugin changes the state.

## Limits

- Applying a mode is one undo step: the undo stack records a preset as one "N settings" entry ([undo.md](undo.md)), Solid included.
- The highlight is as precise as the presets engine's mark: a setting that changes by itself (a running animation that writes into a section) clears it.
- A user preset that duplicates a mode preset does not light the mode (the match is by preset id). A `public/xray.presets.json` entry that replaces a built-in id (for instance `radiograph`) changes what the mode does, because the mode applies whatever that id is.
- Hidden during XR is checked by polling `window.__xrayXr.manager.active`; a session started by another path that does not set it keeps the bar.
