# Settings

Generated from the settings registry (`src/settings`). Do not edit by hand: `tests/settings-docs.test.ts` fails when this page is out of date.

Every user-facing setting has one canonical path in lower camelCase, whichever store it lives in: the parameters document (`xray-params/1`), the configuration file, this browser, or a plugin. Read and change them with the operators `settings.get`, `settings.list`, `settings.describe`, `settings.set` and `settings.reset`, share them with `settings.export` and `settings.import` (a file `xray-settings/1`), or in a film with `set <path> to <value>`. The old names (aliases) still work everywhere; a film that uses one gets a warning with the new path.

There are 299 settings, 185 of them can be changed by a film.

## Tree

- `classify` (22)
  - `calibration`
  - `concrete` (1)
  - `facets` (6)
  - `geometry` (3)
  - `images` (5)
  - `minConfidence`
  - `provider`
  - `review` (1)
  - `rulesMode`
  - `schemaUrl`
  - `writePset`
- `clearance` (2)
  - `max`
  - `tight`
- `export` (1)
  - `blender` (1)
- `film` (57)
  - `cinematic` (44)
  - `flythrough` (1)
  - `record` (5)
  - `still` (7)
- `fourd` (30)
  - `gantt` (3)
  - `minimizeGizmo`
  - `split`
  - `style` (25)
- `issues` (11)
  - `bcf` (2)
  - `captions` (2)
  - `field` (1)
  - `fieldExport` (1)
  - `split` (1)
  - `tree` (3)
  - `typeWords`
- `keys` (10)
  - `bindings`
  - `navigation` (9)
- `map` (5)
  - `customAttribution`
  - `enabled`
  - `opacity`
  - `provider`
  - `radius`
- `markup` (5)
  - `fill`
  - `page`
  - `pdfResolution`
  - `viewLocked3d`
  - `weight`
- `measure` (3)
  - `mode`
  - `snap`
  - `units`
- `model` (24)
  - `classStyles`
  - `cleanup` (18)
  - `identity` (1)
  - `materialAliases`
  - `properties` (1)
  - `sourceTree` (1)
  - `units` (1)
- `penetrations` (2)
  - `markers`
  - `scope`
- `pointcloud` (13)
  - `allowScale`
  - `budget`
  - `colorBy`
  - `coordinates`
  - `keepVertical`
  - `matrix`
  - `offset`
  - `pointSize`
  - `rotationDeg`
  - `scope`
  - `sizeAttenuation`
  - `tolerance`
  - `visible`
- `scripts` (2)
  - `task` (2)
- `ui` (15)
  - `dock` (3)
  - `help` (1)
  - `pointerMode`
  - `properties` (1)
  - `showAllTools`
  - `sidebar` (3)
  - `toolbar` (1)
  - `topBar` (1)
  - `views` (2)
  - `whatsNew` (1)
- `view` (92)
  - `display` (3)
  - `edges` (8)
  - `gizmo` (2)
  - `hover` (7)
  - `imaging` (12)
  - `modes` (19)
  - `rendering` (2)
  - `section` (10)
  - `seeThrough` (5)
  - `sightlines` (11)
  - `tiers` (3)
  - `xray` (10)
- `xr` (5)
  - `cutRadius`
  - `fieldView`
  - `pointerRays`
  - `scale`
  - `storeyCut`

## Not settings

Secrets (API keys, tokens, the custom map address), collections (sets, views, presets, fly-throughs, scripts, partitions, issue sets, caches, ledgers), and state of one model (pins, hides, selection, camera) are not in the tree, and never in an exported settings document.

## Storage keys

A setting kept in this browser lives under the key `xray.s.<canonical path>`, as its own JSON text: `xray.s.ui.sidebar.tab` holds `"model"`. One key per setting, not one document, because two tabs that change different settings never overwrite each other, a damaged value costs one setting, and a key in the developer tools reads the same as the path in `settings.get`. Plugins read and write these keys only through `src/settings/stored.ts`; none names a key itself. Secrets (API keys, tokens, the map key and custom address) and collections keep their own keys.

The old keys (`xray.sidebar`, `xray.dock`, `xray.record.options`, `xray.keynav`, `xray.help` ...) are read once. When the new key is missing, the value is read from the old key, written to the new key and taken out of the old one (a key that held an object loses one field per setting and goes with the last). The move runs again without harm, and a value that is already under the new key is never overwritten. The old key of each setting is listed as an alias below, and an old name still works in `settings.get` and `set <path> to <value>`.

## classify

The classifier.

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `classify.calibration` | one of auto\|fitted\|manual\|off | "auto" | user | yes | `config:classify.calibration.mode` | How the confidence is scaled: auto, fitted, manual or off. |
| `classify.minConfidence` | json | null | user |  | `config:classify.minConfidence` | Results below this confidence need review. Null uses the value of the schema. |
| `classify.provider` | one of off\|decision\|d3\|webllm\|jev\|mock | "off" | user | yes | `config:classify.provider` | Which model answers: off, decision, d3, webllm, jev or mock. |
| `classify.rulesMode` | one of final\|off | "final" | user | yes | `config:classify.rulesMode` | Whether the rules answer where certain (final) or are not run (off). |
| `classify.schemaUrl` | text | "" | user | yes |  | The address of a classification schema file. Empty uses the built-in schema. |
| `classify.writePset` | yes/no | true | user | yes | `config:classify.writePset` | Writes the results as properties under the property set of the schema. |

## classify.concrete

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `classify.concrete.enabled` | yes/no | true | user |  | `xray.classify.concrete.on.v1` | Switches the concrete rules on or off. |

## classify.facets

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `classify.facets.classRepair` | yes/no | true | user |  | `xray.classify.facets.on.v1#classRepair` | Switches the Class repair facet on or off. |
| `classify.facets.material` | yes/no | true | user |  | `xray.classify.facets.on.v1#material` | Switches the Material facet on or off. |
| `classify.facets.orientation` | yes/no | true | user |  | `xray.classify.facets.on.v1#orientation` | Switches the Orientation facet on or off. |
| `classify.facets.phase` | yes/no | true | user |  | `xray.classify.facets.on.v1#phase` | Switches the Phase facet on or off. |
| `classify.facets.placement` | yes/no | true | user |  | `xray.classify.facets.on.v1#placement` | Switches the Placement facet on or off. |
| `classify.facets.trade` | yes/no | true | user |  | `xray.classify.facets.on.v1#trade` | Switches the Trade facet on or off. |

## classify.geometry

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `classify.geometry.context` | yes/no | true | user | yes | `classify.geometryContext` `config:classify.geometry.context` | Adds the elements around the element to the SVG. |
| `classify.geometry.text` | one of off\|svg | "off" | user | yes | `classify.geometryText` `config:classify.geometry.text` | Sends the geometry as SVG text in the state. |
| `classify.geometry.vector` | yes/no | false | user | yes | `classify.geometryVector` `config:classify.geometry.vector` | Adds a one-line numeric shape descriptor to the state. |

## classify.images

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `classify.images.margin` | integer 0..200 % | 25 | user | yes, blends | `classify.imageMargin` `config:classify.images.margin` | The margin of the context box, in percent of the largest side. |
| `classify.images.mode` | one of off\|isolated\|context\|both | "off" | user | yes | `classify.images` `config:classify.images.mode` | Which pictures of the element a provider gets. |
| `classify.images.plan` | yes/no | false | user | yes | `classify.imagePlan` `config:classify.images.plan` | Adds a plan view of the element alone to the isolated picture. |
| `classify.images.size` | integer 256..512 px | 384 | user | yes, blends | `classify.imageSize` `config:classify.images.size` | The size of a picture, a multiple of 32. |
| `classify.images.style` | one of render\|vector | "render" | user | yes | `classify.imageStyle` `config:classify.images.style` | Shaded render or a simple line drawing. |

## classify.review

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `classify.review.zoom` | one of close\|surroundings\|room\|storey | "surroundings" | user | yes | `classify.reviewZoom` `config:review.zoom` | How far the review walk frames the element: close, surroundings, room or storey. |

## clearance

The clearance tool.

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `clearance.max` | number 0.05..5 m | 0.5 | session | yes, blends |  | Context farther than this is not colored. |
| `clearance.tight` | number 0.005..0.5 m | 0.05 | session | yes, blends |  | Closer than this is tight. |

## export.blender

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `export.blender.groups` | json | [{"name":"Focus","match":{"kind":"rul... | project |  |  | The Blender export groups: a list of name, match, settings and enabled. The first group that matches an element takes it. |

## film.cinematic

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `film.cinematic.autoOrbit` | yes/no | false | session | yes | `cinematic.autoOrbit` | Turns the camera around the target. |
| `film.cinematic.bloom` | yes/no | false | session | yes | `cinematic.bloom` | Makes the focus glow softly. |
| `film.cinematic.bloomPulse` | yes/no | false | session | yes | `cinematic.bloomPulse` | Lets the bloom pulse slowly. |
| `film.cinematic.bloomRadius` | number 0..1 | 0.45 | session | yes, blends | `cinematic.bloomRadius` | How far the bloom spreads. |
| `film.cinematic.bloomStrength` | number 0..1 | 0.175 | session | yes, blends | `cinematic.bloomStrength` | How strong the bloom is. |
| `film.cinematic.dollyHeight` | number -2..6 m | 0.8 | session | yes, blends | `cinematic.dollyHeight` | The camera height above the run. |
| `film.cinematic.dollySpeed` | number 0.1..10 | 1.5 | session | yes, blends | `cinematic.dollySpeed` | How fast the camera moves along a run. |
| `film.cinematic.dressing` | yes/no | true | session | yes | `cinematic.dressing` | Adds a sky, fog and lights. |
| `film.cinematic.explode.durationMs` | integer 100..3000 ms | 800 | session | yes, blends | `cinematic.explode.durationMs` | How long the explode takes. |
| `film.cinematic.explode.factor` | number 0..3 | 1 | session | yes, blends | `cinematic.explode.factor` | How far parts move outward. |
| `film.cinematic.explode.minPush` | number 0..3 m | 0.5 | session | yes, blends | `cinematic.explode.minPush` | The least a part moves. |
| `film.cinematic.explode.mode` | one of radial\|storeys\|radial+storeys | "radial" | session | yes | `cinematic.explode.mode` | Radial, storeys or both. |
| `film.cinematic.explode.source` | one of auto\|selection\|occluders\|both | "auto" | session | yes | `cinematic.explode.source` | What is pulled apart: auto, selection, occluders or both. |
| `film.cinematic.explode.storeyGap` | number 0..10 m | 3 | session | yes, blends | `cinematic.explode.storeyGap` | The gap between storeys. |
| `film.cinematic.fly.segmentS` | number 0.1.. s | 2.5 | session | yes, blends | `cinematic.fly.segmentS` | The time of each leg of a fly-through. |
| `film.cinematic.flyMs` | integer 200..3000 ms | 900 | session | yes, blends | `cinematic.flyMs` | How long the fly-to takes. |
| `film.cinematic.flyTo` | yes/no | true | session | yes | `cinematic.flyTo` | Flies the camera to what you select. |
| `film.cinematic.fogStrength` | number 0..0.8 | 0.4 | session | yes, blends | `cinematic.fogStrength` | How thick the fog is. |
| `film.cinematic.grade.enabled` | yes/no | true | session | yes | `cinematic.grade.enabled` | Grades colors by depth. |
| `film.cinematic.grade.strength` | number 0..1 | 0.5 | session | yes, blends | `cinematic.grade.strength` | How strong the depth grading is. |
| `film.cinematic.groundShadow` | yes/no | false | session | yes | `cinematic.groundShadow` | Draws a shadow plane under the model. |
| `film.cinematic.orbitSpeed` | number -60..60 deg | 8 | session | yes, blends | `cinematic.orbitSpeed` | Degrees per second; negative turns the other way. |
| `film.cinematic.post.ao` | yes/no | false | session | yes | `post.ao` | Darkens creases for depth. |
| `film.cinematic.post.aoIntensity` | number 0..2 | 1 | session |  |  | How dark the ambient occlusion is. |
| `film.cinematic.post.aoRadius` | number 0.05..3 m | 0.6 | session |  |  | The reach of the ambient occlusion. |
| `film.cinematic.post.dof` | yes/no | false | session |  |  | Blurs what is out of focus while a fly-through plays. |
| `film.cinematic.post.dofAperture` | number 0..1 | 0.5 | session |  |  | How strong the depth of field blur is. |
| `film.cinematic.post.motionBlur` | number 0..0.9 | 0 | session |  |  | How much of the last frame stays while a fly-through plays. |
| `film.cinematic.post.vignette` | yes/no | false | session | yes | `post.vignette` | Darkens the corners. |
| `film.cinematic.post.vignetteDarkness` | number 0..1.5 | 0.7 | session |  |  | How dark the corners get. |
| `film.cinematic.reveal` | yes/no | true | session | yes | `cinematic.reveal` | Reveals ghosts one after the other. |
| `film.cinematic.shadowStrength` | number 0..0.8 | 0.5 | session | yes, blends | `cinematic.shadowStrength` | How dark the ground shadow is. |
| `film.cinematic.sightlines.autoOnSelect` | yes/no | false | session | yes | `cinematic.sightlines.autoOnSelect` | Shows sight rays when you select. |
| `film.cinematic.sightlines.colorByHit` | yes/no | true | session | yes | `cinematic.sightlines.colorByHit` | Colors a ray by what it hits. |
| `film.cinematic.sightlines.durationS` | number 0.2..6 s | 1.5 | session | yes, blends | `cinematic.sightlines.durationS` | How long the rays stay. |
| `film.cinematic.sightlines.max` | integer 10..500 | 200 | session | yes, blends | `cinematic.sightlines.max` | The most rays drawn. |
| `film.cinematic.sightlines.style` | one of lines\|dots\|both | "lines" | session | yes | `cinematic.sightlines.style` | Lines, dots or both. |
| `film.cinematic.sightlines.which` | one of all\|blocked\|unblocked | "all" | session | yes | `cinematic.sightlines.which` | All, blocked or unblocked rays. |
| `film.cinematic.sweep.bandWidth` | number 0.02..0.6 m | 0.15 | session | yes, blends | `cinematic.sweep.bandWidth` | The width of the moving band. |
| `film.cinematic.sweep.durationMs` | integer 200..3000 ms | 1000 | session | yes, blends | `cinematic.sweep.durationMs` | How long the sweep takes. |
| `film.cinematic.sweep.enabled` | yes/no | true | session | yes | `cinematic.sweep.enabled` | Reveals the model with a moving band. |
| `film.cinematic.sweep.mode` | one of stagger\|sweep\|both | "both" | session | yes | `cinematic.sweep.mode` | Stagger, sweep or both. |
| `film.cinematic.tourHold` | number 0.5..15 s | 3 | session | yes, blends | `cinematic.tourHold` | How long the tour stays at each stop. |
| `film.cinematic.tourLoop` | yes/no | false | session | yes | `cinematic.tourLoop` | Starts the tour again when it ends. |

## film.flythrough

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `film.flythrough.panelOpen` | yes/no | true | user |  | `xray.flythrough.ui` | Keeps the fly-through panel open in the Views tab. |

## film.record

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `film.record.format` | one of auto\|mp4\|webm\|png | "auto" | user |  | `xray.record.options#format` | The file format: auto, mp4, webm or png frames. |
| `film.record.fps` | integer 1..120 | 30 | user |  | `xray.record.options#fps` | Frames per second of a recording. |
| `film.record.hud` | yes/no | true | user |  | `xray.record.options#hud` | Draws captions, labels and the progress bar into the frames. |
| `film.record.quality` | one of low\|medium\|high | "medium" | user |  | `xray.record.options#quality` | The video quality: low, medium or high. |
| `film.record.size` | text | "1920x1080" | user |  | `xray.record.options#size` | A listed size such as 1920x1080, window, or any WxH from 16 to 16384. |

## film.still

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `film.still.background` | text | "scene" | user |  | `xray.still.options#background` | A color such as #ffffff, or scene to keep the viewer background. |
| `film.still.format` | one of png\|jpg | "png" | user |  | `xray.still.options#format` | The file format of a still: png or jpg. |
| `film.still.height` | integer 16..16384 px | 1080 | user |  | `xray.still.options#height` | The height of a still in pixels. |
| `film.still.hud` | yes/no | false | user |  | `xray.still.options#hud` | Draws captions and labels into a still. |
| `film.still.scale` | number 0.25..4 | 1 | user |  | `xray.still.options#scale` | A multiple of the size, for a sharper still. |
| `film.still.transparent` | yes/no | false | user |  | `xray.still.options#transparent` | Leaves the background out of a png still. |
| `film.still.width` | integer 16..16384 px | 1920 | user |  | `xray.still.options#width` | The width of a still in pixels. |

## fourd

4D film style and panels.

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `fourd.minimizeGizmo` | yes/no | true | user |  | `xray.4d.minimiseGizmo` `fourd.minimiseGizmo` | Folds the view cube while a film plays. |
| `fourd.split` | json | {} | project |  | `config:fourd.config.split` | How an element that spans several activities is split, as a map. |

## fourd.gantt

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `fourd.gantt.collapsed` | yes/no | false | user |  | `xray.gantt#collapsed` | Folds the Gantt panel to its header. |
| `fourd.gantt.height` | integer 96.. px | 250 | user |  | `xray.gantt#height` | The height of the open panel in pixels. |
| `fourd.gantt.shown` | yes/no | true | user |  | `xray.gantt#shown` | Shows the Gantt panel. |

## fourd.style

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `fourd.style.camera` | one of director\|fixed\|none | "director" | project |  | `config:fourd.config.style.camera` | The director frames the work, the camera stays fixed, or none. |
| `fourd.style.captions` | yes/no | true | project |  | `config:fourd.config.style.captions` | Shows captions in the film. |
| `fourd.style.colors` | json | {} | project |  | `config:fourd.config.style.colours` | Trade colors as a map of trade to #rrggbb. |
| `fourd.style.criticalFloatHours` | json | 0 | project |  | `config:fourd.config.style.criticalFloatHours` | Activities with float at or under this many hours are critical. Null uses the driving path. |
| `fourd.style.daysPerSecond` | json | null | project |  | `config:fourd.config.style.daysPerSecond` | Schedule days per second of film, instead of a fixed length. Null uses the length. |
| `fourd.style.explode` | one of auto\|floor\|off | "auto" | project |  | `config:fourd.config.style.explode` | Pulls the floors apart while they are built: auto, floor or off. |
| `fourd.style.fadeIn` | number 0.. s | 0.6 | project |  | `config:fourd.config.style.fadeIn` | Seconds a built element takes to fade in. |
| `fourd.style.finale` | one of none\|dolly\|orbit | "none" | project |  | `config:fourd.config.style.finale` | The closing shot: none, dolly or orbit. |
| `fourd.style.gantt` | one of off\|strip\|panel | "strip" | project |  | `config:fourd.config.style.gantt` | No Gantt, the strip, or a compact panel. |
| `fourd.style.inactive.desaturate` | number 0..100 % | 0 | project |  | `config:fourd.config.style.desaturateInactive` | How much grayer inactive work is drawn, in percent. |
| `fourd.style.issuesInFilm` | yes/no | false | project |  | `config:fourd.config.style.issuesInFilm` | Shows the issue pins and drawings while the film plays. |
| `fourd.style.labels` | integer 0.. | 3 | project |  | `config:fourd.config.style.labels` | The most activity labels at once. |
| `fourd.style.legend` | one of on\|off | "on" | project |  | `config:fourd.config.style.legend` | The color legend of the film. |
| `fourd.style.length` | number 1.. s | 120 | project |  | `config:fourd.config.style.length` | The length of the film. Fixed pace is the other choice. |
| `fourd.style.milestoneHold` | number 0.. s | 1.5 | project |  | `config:fourd.config.style.milestoneHold` | The least time a milestone stays on screen. |
| `fourd.style.pace` | one of fixed\|warp | "warp" | project |  | `config:fourd.config.style.pace` | Fixed is linear time. Warp gives busy weeks more screen time. |
| `fourd.style.sectionBox` | one of auto\|off | "auto" | project |  | `config:fourd.config.style.sectionBox` | Cuts the model to the work: auto or off. |
| `fourd.style.strip` | one of on\|off | "on" | project |  | `config:fourd.config.style.strip` | The thin schedule band along the bottom. |
| `fourd.style.temporaryWorks.mode` | one of off\|on\|alpha | "on" | project |  | `config:fourd.config.style.temporaryWorks` | Scaffold and formwork: off, on or alpha. |
| `fourd.style.temporaryWorks.opacity` | number 0..100 % | 40 | project |  | `config:fourd.config.style.temporaryWorksOpacity` | How see-through temporary works are in alpha mode, in percent. |
| `fourd.style.unbuilt` | one of hidden\|ghost | "hidden" | project |  | `config:fourd.config.style.unbuilt` | Whether work not yet started is hidden or a faint ghost. |
| `fourd.style.view` | one of planned\|actual\|variance | "planned" | project |  | `config:fourd.config.style.view` | Planned dates, actual dates or the variance between them. |
| `fourd.style.window` | json | {"kind":"all"} | project |  | `config:fourd.config.style.window` | The whole job, a lookahead from a date, or a range, as a map. |
| `fourd.style.xrayFocus` | yes/no | true | project |  | `config:fourd.config.style.xrayFocus` | The active elements are the x-ray focus. |
| `fourd.style.zoneCameras` | json | {} | project |  | `config:fourd.config.style.zoneCameras` | Saved view per storey or zone, as a map of name to view name. |

## issues

Issues and BCF.

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `issues.typeWords` | json | {} | project |  | `config:issues.typeWords` | The word people see for an issue type, as a map: {"Work order": "Task"}. An empty word shows it as plain Issue. The stored type does not change. |

## issues.bcf

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `issues.bcf.author` | text | "" | user | yes | `bcf.author` `xray.bcf.author` | The author written into the issues you create and export. |
| `issues.bcf.exportVersion` | one of 2.1\|3.0 | "2.1" | user | yes | `bcf.exportVersion` `xray.bcf.version` | The BCF version of an export: 2.1 or 3.0. |

## issues.captions

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `issues.captions.on` | yes/no | false | user |  | `xray.issueCaptions#on` | Shows a caption beside each issue in the 3D view and on the plan. |
| `issues.captions.words` | list of text | [] | user |  | `xray.issueCaptions#words` | The parts of an issue shown in its caption, such as number or title. |

## issues.field

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `issues.field.lastTemplate` | json | {} | user |  | `xray.field.lastTemplate` | The last field template used per issue type, as a map. |

## issues.fieldExport

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `issues.fieldExport.choice` | json | {} | user |  | `xray.fieldExport` | The options of the last field export, kept so the dialog opens as you left it. |

## issues.split

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `issues.split.ratio` | number 0.2..0.8 | 0.55 | user |  | `xray.issueSplit.ratio` | The share of the stage the 3D view takes beside the plan. |

## issues.tree

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `issues.tree.assignee` | yes/no | false | user |  | `xray.issuetree.v1#assignee` | Offers the assignee as a level. Names are people, so this is opt-in. |
| `issues.tree.levels` | list of text | ["level","type"] | user |  | `xray.issuetree.v1#levels` | The groups of the issue tree, outermost first. |
| `issues.tree.sort` | one of number\|title\|newest\|status | "number" | user |  | `xray.issuetree.v1#sort` | How issues are ordered inside a group. |

## keys

The keyboard.

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `keys.bindings` | json | {} | user |  | `keymap` `xray.keymap` `config:viewer.keymap` | Your key changes, as a map of action id to a list of key names. |

## keys.navigation

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `keys.navigation.enabled` | yes/no | true | user |  | `xray.keynav#enabled` | Lets the keys move the camera. |
| `keys.navigation.eyeHeight` | number 0.2..5 m | 1.6 | user |  | `xray.keynav#eyeHeight` | The height of the eye above the floor in Walk mode. |
| `keys.navigation.invertVertical` | yes/no | false | user |  | `xray.keynav#invertVertical` | Reverses the vertical look direction. |
| `keys.navigation.moveSpeed` | number 0.01.. | 1 | user |  | `xray.keynav#moveSpeed` | How fast a fly key moves. |
| `keys.navigation.orbitSpeed` | number 1.. deg | 90 | user |  | `xray.keynav#orbitSpeed` | Degrees per second of an orbit key. |
| `keys.navigation.panSpeed` | number 0.01.. | 1 | user |  | `xray.keynav#panSpeed` | How fast a pan key moves. |
| `keys.navigation.smoothMoves` | yes/no | true | user |  | `xray.keynav#smoothMoves` | Eases the start and end of a camera move. |
| `keys.navigation.style` | one of bim\|game | "bim" | user |  | `xray.keynav#style` | bim moves like a BIM app. game lets w a s d fly always. |
| `keys.navigation.walkCollision` | yes/no | false | user |  | `xray.keynav#walkCollision` | Stops short of walls in Walk mode. |

## map

The map under the model.

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `map.customAttribution` | text | "" | session |  |  | The credit shown for a custom provider. |
| `map.enabled` | yes/no | false | session |  |  | Shows the map under the model. It is always off at the start, and is switched on in the Map panel. |
| `map.opacity` | number 0..1 | 1 | session |  |  | How opaque the map is. |
| `map.provider` | text | "esri" | session |  |  | Where the tiles come from, such as esri, or custom. |
| `map.radius` | number 25..1000 m | 150 | session |  |  | The radius of the disc of map around the model. |

## markup

Drawings.

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `markup.fill` | yes/no | false | session | yes |  | Fills new shapes. |
| `markup.page` | one of A4\|Letter | "A4" | session | yes |  | The page size of the drawings PDF. |
| `markup.pdfResolution` | json | 200 | session | yes |  | The resolution of the drawings PDF in dpi: screen, 150, 200 or 300. |
| `markup.viewLocked3d` | one of near view + pin\|pin only\|hidden | "near view + pin" | session | yes |  | Where drawings tied to a view show in 3D. |
| `markup.weight` | integer 1..4 | 2 | session | yes, blends |  | The weight of a new line, from 1 to 4. |

## measure

The measure tool.

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `measure.mode` | one of point to point\|element to element | "point to point" | session | yes |  | Measure between two points or between two elements. |
| `measure.snap` | yes/no | true | session | yes |  | Snaps a picked point to the nearest vertex. |
| `measure.units` | one of m\|mm | "m" | session | yes |  | The unit distances are shown in. |

## model

What is done to the model data.

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `model.classStyles` | json | {} | model |  | `classStyles` `config:viewer.classStyles` | Per class or alias: highest and lowest opacity, floor, color and visibility, as a map. |
| `model.materialAliases` | json | {} | model |  | `materialAliases` `config:viewer.materialAliases` | Names that group IFC classes and materials, as a map of alias to a list. |

## model.cleanup

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `model.cleanup.applyOnLoad` | yes/no | false | model | yes | `cleanup.applyOnLoad` | Runs the cleanup when a model opens. |
| `model.cleanup.classes.accessories` | yes/no | false | model | yes | `cleanup.rules.classes.accessories` `config:cleanup.rules.classes.accessories` | Includes accessories such as fasteners. |
| `model.cleanup.classes.furniture` | yes/no | false | model | yes | `cleanup.rules.classes.furniture` `config:cleanup.rules.classes.furniture` | Includes furniture. |
| `model.cleanup.classes.proxies` | yes/no | false | model | yes | `cleanup.rules.classes.proxies` `config:cleanup.rules.classes.proxies` | Includes building element proxies. |
| `model.cleanup.degenerate.enabled` | yes/no | true | model | yes | `cleanup.rules.degenerate.enabled` `config:cleanup.rules.degenerate.enabled` | Looks for parts with no usable surface. |
| `model.cleanup.duplicates.enabled` | yes/no | true | model | yes | `cleanup.rules.duplicates.enabled` `config:cleanup.rules.duplicates.enabled` | Looks for parts that sit exactly on another. |
| `model.cleanup.floating.contactTolerance` | number 0.. m | 0.01 | model | yes, blends | `cleanup.rules.floating.contactTolerance` `config:cleanup.rules.floating.contactTolerance` | How close two parts must be to count as touching. |
| `model.cleanup.floating.enabled` | yes/no | true | model | yes | `cleanup.rules.floating.enabled` `config:cleanup.rules.floating.enabled` | Looks for small parts that touch nothing. |
| `model.cleanup.floating.metric` | one of largest dimension (m)\|bounds volume (m³)\|mesh volume (m³)\|triangle count | "largest dimension (m)" | model | yes | `cleanup.rules.floating.metric` `config:cleanup.rules.floating.metric` | What the size threshold measures. |
| `model.cleanup.floating.mode` | one of single elements\|small clusters | "single elements" | model | yes | `cleanup.rules.floating.mode` `config:cleanup.rules.floating.mode` | Look at single elements or at small clusters of them. |
| `model.cleanup.floating.precise` | yes/no | false | model | yes | `cleanup.rules.floating.precise` `config:cleanup.rules.floating.precise` | Checks contact on the triangles, not the boxes. Slower. |
| `model.cleanup.floating.threshold` | number 0.. | 0.5 | model | yes, blends | `cleanup.rules.floating.threshold` `config:cleanup.rules.floating.threshold` | Parts smaller than this count as small. |
| `model.cleanup.strays.enabled` | yes/no | true | model | yes | `cleanup.rules.strays.enabled` `config:cleanup.rules.strays.enabled` | Looks for parts far from the rest of the model. |
| `model.cleanup.strays.factor` | number 0.1.. | 6 | model | yes, blends | `cleanup.rules.strays.factor` `config:cleanup.rules.strays.factor` | How many times the typical gap a part must lie away. |
| `model.cleanup.strays.maxSize` | number 0.. m | 0 | model | yes, blends | `cleanup.rules.strays.maxSize` `config:cleanup.rules.strays.maxSize` | Only parts up to this size can be strays. 0 means no limit. |
| `model.cleanup.strays.minGap` | number 0.. m | 0 | model | yes, blends | `cleanup.rules.strays.minGap` `config:cleanup.rules.strays.minGap` | The smallest gap that counts as stray. |
| `model.cleanup.tiny.enabled` | yes/no | true | model | yes | `cleanup.rules.tiny.enabled` `config:cleanup.rules.tiny.enabled` | Looks for parts below a size. |
| `model.cleanup.tiny.maxSize` | number 0.. m | 0.05 | model | yes, blends | `cleanup.rules.tiny.maxSize` `config:cleanup.rules.tiny.maxSize` | Parts with a largest side below this are tiny. |

## model.identity

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `model.identity.resolution` | integer 1..1000 mm | 10 | project | yes, blends | `identity.resolution` `config:identity.resolution` | The cell size of the element id, in whole millimeters. |

## model.properties

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `model.properties.full` | yes/no | true | user |  |  | Reads every property of the IFC file in the background, not only the 24 the model keeps. Turn it off for very large files. It takes effect when a model opens. |

## model.sourceTree

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `model.sourceTree.linkField` | text | "" | user |  |  | The IFC field that holds the upstream id of a source tree node, such as Attr.Tag or Pset_X.Prop. Empty: the tree file names it, else the viewer finds it. It takes effect when a tree is linked. |

## model.units

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `model.units.length` | one of mm\|cm\|m | "m" | user |  | `xray.cleanup.lengthUnit` | The unit the cleanup thresholds are shown in. |

## penetrations

The penetrations tool.

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `penetrations.markers` | yes/no | true | session | yes |  | Draws a marker at each penetration. |
| `penetrations.scope` | one of focus classes\|focus only | "focus classes" | session | yes |  | Analyse the focus classes or only the focus. |

## pointcloud

Point clouds.

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `pointcloud.allowScale` | yes/no | false | session | yes |  | Lets the alignment change the scale. |
| `pointcloud.budget` | integer 1000..50000000 | 3000000 | session | yes, blends |  | The most points drawn. |
| `pointcloud.colorBy` | one of rgb\|intensity\|height\|classification\|deviation | "rgb" | session | yes | `pointcloud.colourBy` | What colors a point. |
| `pointcloud.coordinates` | one of project\|viewer | "project" | session | yes |  | Whether the cloud is in project or viewer coordinates. |
| `pointcloud.keepVertical` | yes/no | true | session | yes |  | Keeps the vertical axis when aligning. |
| `pointcloud.matrix` | json | [1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1] | session | yes |  | The alignment, as 16 numbers. |
| `pointcloud.offset` | vec3 | [0,0,0] | session | yes |  | Moves the cloud by x, y and z. |
| `pointcloud.pointSize` | number 1..10 px | 2 | session | yes, blends |  | The size of a point in pixels. |
| `pointcloud.rotationDeg` | angle -360..360 deg | 0 | session | yes, blends |  | Turns the cloud about the vertical axis. |
| `pointcloud.scope` | one of all elements\|focus only | "all elements" | session | yes |  | Compare with all elements or only the focus. |
| `pointcloud.sizeAttenuation` | yes/no | false | session | yes |  | Makes far points smaller. |
| `pointcloud.tolerance` | number 0.0005..5 m | 0.02 | session | yes, blends |  | The deviation that still counts as a fit. |
| `pointcloud.visible` | yes/no | true | session | yes |  | Shows the point cloud. |

## scripts.task

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `scripts.task.maxSeconds` | integer 1..86400 s | 600 | user |  | `xray.scripts.task.maxSeconds` | The seconds a task script may run before it stops. |
| `scripts.task.maxSteps` | integer 1000..10000000 | 100000 | user |  | `xray.scripts.task.maxSteps` | The statements a task script may run before it stops. Each pass of a loop counts. One loop may run as many passes. |

## ui

The layout of the page.

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `ui.pointerMode` | one of hand\|arrow | "hand" | user |  | `xray.pointerMode` | What a left drag does: hand orbits, arrow draws a selection box. |
| `ui.showAllTools` | yes/no | false | user |  |  | Shows every tool in the tool strip, every right sidebar tab, the whole section strip and the technical status line. Off keeps the short main path. |

## ui.dock

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `ui.dock.collapsed` | yes/no | false | user |  | `xray.dock#collapsed` | Folds the right sidebar. |
| `ui.dock.tab` | text | "properties" | user |  | `xray.dock#tab` | The tab the right sidebar opens on. |
| `ui.dock.width` | integer 0..720 px | 0 | user |  |  | The width you dragged the right sidebar to, for every tab. 0 is the own width of each tab. |

## ui.help

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `ui.help.enabled` | yes/no | true | user |  | `xray.help` | Shows help text when you point at a control. |

## ui.properties

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `ui.properties.listOpen` | yes/no | true | user |  | `xray.propsListOpen` | Keeps the property list of the properties panel open. |

## ui.sidebar

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `ui.sidebar.collapsed` | yes/no | false | user |  | `xray.sidebar#collapsed` | Folds the left sidebar. |
| `ui.sidebar.tab` | text | "model" | user |  | `xray.sidebar#tab` | The tab the left sidebar opens on. |
| `ui.sidebar.width` | integer 0..720 px | 0 | user |  |  | The width you dragged the left sidebar to. 0 is its own width. |

## ui.toolbar

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `ui.toolbar.hidden` | yes/no | false | user |  | `xray.toolbar#hidden` | Hides the tool strip. |

## ui.topBar

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `ui.topBar.visible` | yes/no | true | user | yes | `topBar.visible` `xray.topbar#visible` | Shows the mode bar at the top. |

## ui.views

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `ui.views.dwellMs` | integer 500.. ms | 4000 | user |  | `xray.views.ui#dwell` | How long a view stays when you play the views. |
| `ui.views.grid` | yes/no | false | user |  | `xray.views.ui#grid` | Shows saved views as a grid of pictures. |

## ui.whatsNew

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `ui.whatsNew.seen` | integer 0.. | 0 | user |  | `xray.whatsnew` | The newest release whose notes you have seen. |

## view.display

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `view.display.edgeAlpha` | number 0..1 | 0.8 | session | yes, blends | `display.edgeAlpha` | How strong the drawn edges are. |
| `view.display.ghostDesaturate` | number 0..1 | 0.8 | session | yes, blends | `display.ghostDesaturate` | How much colour a ghost loses. 1 is grey. |
| `view.display.inFront` | yes/no | true | session | yes | `display.inFront` | Draws the focus over what hides it. |

## view.edges

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `view.edges.glow` | yes/no | false | session | yes | `cinematic.edgeGlow` | Makes the edges of the focus glow. |
| `view.edges.glowAdditive` | yes/no | true | session | yes | `cinematic.glowAdditive` | Adds the glow to the picture instead of blending it. |
| `view.edges.glowColor` | colour | "#ff7a1a" | session | yes | `cinematic.glowColor` | The color of the glow. |
| `view.edges.glowPulse` | yes/no | false | session | yes | `cinematic.glowPulse` | Lets the glow pulse slowly. |
| `view.edges.glowScope` | one of focus\|near\|all | "focus" | session | yes | `cinematic.glowScope` | Which elements glow: the focus, the near ones or all. |
| `view.edges.glowStrength` | number 0..2 | 0.45 | session | yes, blends | `cinematic.glowStrength` | How strong the glow is. |
| `view.edges.hiddenOutline` | one of dashed\|dim\|off | "off" | session | yes | `cinematic.hiddenOutline` | How the outline of a hidden element is drawn. |
| `view.edges.occluders` | one of off\|faint\|strong | "off" | session | yes | `cinematic.occEdges` | How visible the edges of occluding elements are. |

## view.gizmo

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `view.gizmo.collapsed` | yes/no | false | user | yes | `gizmo.collapsed` `xray.gizmo#collapsed` | Folds the view cube into its small button. |
| `view.gizmo.visible` | yes/no | true | user | yes | `gizmo.visible` `xray.gizmo#visible` | Shows the view cube and the section strip. |

## view.hover

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `view.hover.allPropsInSidebar` | yes/no | false | session | yes | `hoverInfo.allPropsInSidebar` | Lists every property in the sidebar, not only the filtered ones. |
| `view.hover.delayMs` | integer 0..2000 ms | 350 | session | yes, blends | `hoverInfo.delayMs` | How long the pointer rests before the card shows. |
| `view.hover.highlight` | yes/no | true | session | yes | `hoverInfo.highlight` | Highlights the element under the pointer. |
| `view.hover.maxRows` | integer 0..24 | 6 | session | yes, blends | `hoverInfo.maxRows` | The most property rows on the card. |
| `view.hover.propertyFilter` | text | "Attr.ObjectType, *.IsExternal, *.Loa... | session | yes | `hoverInfo.propertyFilter` | Which properties the card shows, as comma separated patterns. |
| `view.hover.showOnHover` | yes/no | true | session | yes | `hoverInfo.showOnHover` | Shows a card for the element under the pointer. |
| `view.hover.showXrayState` | yes/no | true | session | yes | `hoverInfo.showXrayState` | Adds how the x-ray treats the element. |

## view.imaging

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `view.imaging.autoExposure` | yes/no | true | session | yes | `imaging.autoExposure` | Sets the exposure from the view. |
| `view.imaging.boneGlow` | number 0..3 | 1 | session | yes, blends | `imaging.boneGlow` | How bright dense parts glow. |
| `view.imaging.contrast` | number 0.2..3 | 1 | session | yes, blends | `imaging.contrast` | The contrast of the image. |
| `view.imaging.exposure` | number 0.05..4 | 1 | session | yes, blends | `imaging.exposure` | The brightness of the image. |
| `view.imaging.mri.axis` | one of camera\|x\|y\|z | "camera" | session | yes | `imaging.mri.axis` | The direction the MRI slice faces. |
| `view.imaging.mri.position` | number 0..1 | 0.5 | session | yes, blends | `imaging.mri.position` | Where the slice sits in the model, from 0 to 1. |
| `view.imaging.mri.scan` | yes/no | false | session | yes | `imaging.mri.scan` | Moves the slice through the model by itself. |
| `view.imaging.mri.scanSpeed` | number 0.02..1 | 0.25 | session | yes, blends | `imaging.mri.scanSpeed` | How fast the slice moves. |
| `view.imaging.mri.thickness` | number 0.02..3 m | 0.3 | session | yes, blends | `imaging.mri.thickness` | The thickness of the MRI slice. |
| `view.imaging.palette` | one of classic\|negative\|fluoro | "classic" | session | yes | `imaging.palette` | The color ramp of the radiograph. |
| `view.imaging.style` | one of standard\|radiograph\|mri | "standard" | session | yes | `imaging.style` | Standard, radiograph or MRI. |
| `view.imaging.tissueEdges` | yes/no | true | session | yes | `imaging.tissueEdges` | Draws the edges of light parts. |

## view.modes

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `view.modes.behind.applyTo` | one of all context\|occluders only | "all context" | session | yes | `viewModes.behind.applyTo` | Cut all context or only the occluders. |
| `view.modes.behind.capColor` | vec3 | [0.93,0.78,0.5] | session | yes | `viewModes.behind.capColour` | The color of the cut surface, as red, green and blue from 0 to 1. |
| `view.modes.behind.enabled` | yes/no | false | session | yes | `viewModes.behind.enabled` | Draws only what lies behind the cut plane. |
| `view.modes.behind.frontAlpha` | number 0..1 | 0.12 | session | yes, blends | `viewModes.behind.frontAlpha` | The opacity of the ghosted front. |
| `view.modes.behind.frontTreatment` | one of cut\|ghost\|cut + cap | "cut" | session | yes | `viewModes.behind.frontTreatment` | What happens to what is in front of the plane. |
| `view.modes.behind.keepXrayBehind` | yes/no | false | session | yes | `viewModes.behind.keepXrayBehind` | Keeps the x-ray look for what lies behind the plane. |
| `view.modes.behind.offset` | number -2..3 m | 0.2 | session | yes, blends | `viewModes.behind.offset` | Moves the cut plane from the focus. |
| `view.modes.behind.orientation` | one of camera\|locked\|horizontal | "camera" | session | yes | `viewModes.behind.orientation` | Whether the plane follows the camera, stays locked or lies flat. |
| `view.modes.peel.animate` | yes/no | true | session | yes | `viewModes.peel.animate` | Lets the window grow and shrink smoothly. |
| `view.modes.peel.applyTo` | one of all context\|occluders only | "all context" | session | yes | `viewModes.peel.applyTo` | Peel all context or only the occluders. |
| `view.modes.peel.capColor` | vec3 | [0.93,0.78,0.5] | session | yes | `viewModes.peel.capColour` | The color of the cut surface, as red, green and blue from 0 to 1. |
| `view.modes.peel.depthEps` | number 0.. m | 0.2 | session | yes, blends | `viewModes.peel.depthEps` | How far behind the surface the window still removes. |
| `view.modes.peel.enabled` | yes/no | false | session | yes | `viewModes.peel.enabled` | Removes what is in front of the focus inside a window around it. |
| `view.modes.peel.feather` | number 0..0.5 m | 0.08 | session | yes, blends | `viewModes.peel.feather` | The soft edge of the window. |
| `view.modes.peel.outside` | one of x-ray\|solid | "x-ray" | session | yes | `viewModes.peel.outside` | How the model looks outside the window. |
| `view.modes.peel.radius` | number 0.05..3 m | 0.4 | session | yes, blends | `viewModes.peel.radius` | The radius of the peelback window. |
| `view.modes.peel.rimBand` | yes/no | true | session | yes | `viewModes.peel.rimBand` | Draws a colored band around the window. |
| `view.modes.peel.rimColor` | vec3 | [1,0.55,0.12] | session | yes | `viewModes.peel.rimColour` | The color of the rim band, as red, green and blue from 0 to 1. |
| `view.modes.peel.slope` | number 0..3 | 0.6 | session | yes, blends | `viewModes.peel.slope` | How the window widens with depth. |

## view.rendering

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `view.rendering.depthWeight` | number 0..1 | 1 | session | yes, blends | `rendering.depthWeight` | How much nearer ghosts count for. 1 is paper, 0 is flat. |
| `view.rendering.orderIndependent` | yes/no | true | session | yes | `rendering.orderIndependent` | Blends ghosts without sorting them, so they look the same from every side. |

## view.section

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `view.section.box.enabled` | yes/no | false | session | yes | `section.box.enabled` | Cuts the model to a box. |
| `view.section.box.fit` | one of selection\|model | "selection" | session | yes | `section.box.fit` | What a new box is fitted to: the selection or the model. |
| `view.section.box.margin` | number 0..5 m | 0.5 | session | yes, blends | `section.box.margin` | Space added around what the box is fitted to. |
| `view.section.capColor` | vec3 | [0.93,0.78,0.5] | session | yes | `section.capColor` | The color of the cut surface, as red, green and blue from 0 to 1. |
| `view.section.caps` | yes/no | true | session | yes | `section.caps` | Fills the cut surface. |
| `view.section.plane.axis` | one of x\|y\|z\|camera\|custom | "y" | session | yes | `section.plane.axis` | The axis the plane is normal to. |
| `view.section.plane.enabled` | yes/no | false | session | yes | `section.plane.enabled` | Cuts the model with a plane. |
| `view.section.plane.flip` | yes/no | false | session | yes | `section.plane.flip` | Keeps the other side of the plane. |
| `view.section.plane.offset` | number -50..50 m | 0 | session | yes, blends | `section.plane.offset` | Where the plane sits along its axis. |
| `view.section.showHandles` | yes/no | true | session | yes | `section.showHandles` | Shows the handles that move the box and the plane. |

## view.seeThrough

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `view.seeThrough.desaturate` | number 0..1 | 0.8 | user | yes, blends | `seeThrough.desaturate` | How much colour a ghosted element loses. 1 is grey. |
| `view.seeThrough.enabled` | yes/no | false | user |  | `seeThrough.enabled` | Draws the chosen elements as pale ghosts and the rest as it is. The See-through mode turns it on. |
| `view.seeThrough.includeOpenings` | yes/no | true | user | yes | `seeThrough.includeOpenings` | Ghosts the windows and doors of a ghosted wall with it. |
| `view.seeThrough.opacity` | number 0.05..1 | 0.2 | user | yes, blends | `seeThrough.opacity` | How opaque a ghosted element stays. 1 is solid. |
| `view.seeThrough.target` | one of outer-walls\|shell\|all-walls\|all-but-selection | "outer-walls" | user | yes | `seeThrough.target` | What is ghosted. The outer walls, the whole shell, all walls, or everything but the selection. |

## view.sightlines

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `view.sightlines.alphaMax` | number 0..1 | 0.85 | session | yes, blends | `sightlines.alphaMax` | The opacity of an element in the clear. |
| `view.sightlines.alphaMin` | number 0..1 | 0.15 | session | yes, blends | `sightlines.alphaMin` | The opacity of a fully hidden element. |
| `view.sightlines.farWeight` | number 0..1 | 0.7 | session | yes, blends | `sightlines.farWeight` | How much a far occluder counts against an element. |
| `view.sightlines.gamma` | number 0.1..3 | 0.5 | session | yes, blends | `sightlines.gamma` | The curve from how hidden an element is to its opacity. |
| `view.sightlines.layerBudget` | integer 1..6 | 2 | session | yes, blends | `sightlines.layerBudget` | How many layers of occluders count. |
| `view.sightlines.layerFalloff` | number 0.1..1 | 0.5 | session | yes, blends | `sightlines.layerFalloff` | How fast each further layer counts less. |
| `view.sightlines.layerWeighting` | one of front\|budget\|uniform | "front" | session | yes | `sightlines.layerWeighting` | How layers of occluders add up: front, budget or uniform. |
| `view.sightlines.maxSamples` | integer 10..2000 | 500 | session | yes, blends | `sightlines.maxSamples` | The most rays cast in one run. |
| `view.sightlines.occluderScope` | one of all\|near | "all" | session | yes | `sightlines.occluderScope` | Which elements can hide another: all or only the near ones. |
| `view.sightlines.samplesPerObject` | integer 1..256 | 64 | session | yes, blends | `sightlines.samplesPerObject` | Rays cast to each element to see how much of it is hidden. |
| `view.sightlines.smoothingRate` | number 0.01..1 | 0.2 | session | yes, blends | `sightlines.smoothingRate` | How fast opacity follows a change. |

## view.tiers

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `view.tiers.enabled` | yes/no | false | session | yes | `tiersMode` | Draws the model in tiers of classes instead of by distance to the focus. |
| `view.tiers.farMode` | one of opaque\|hidden | "opaque" | session | yes | `farMode` | How elements far from the focus are drawn: opaque or hidden. |
| `view.tiers.groups` | json | [["IfcDuctSegment","IfcDuctFitting","... | session |  | `tiers` | The classes of each tier, most important first, as a list of lists. |

## view.xray

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `view.xray.bufferBase` | number 0..2 m | 0.3 | session |  | `classification.bufferBase` | The distance around the focus that counts as near. |
| `view.xray.bufferHigh` | number 0..5 m | 1.5 | session |  | `classification.bufferHi` | The largest near distance. |
| `view.xray.bufferLow` | number 0..2 m | 0.3 | session |  | `classification.bufferLo` | The smallest near distance. |
| `view.xray.bufferScale` | number 0..2 | 0.5 | session |  | `classification.bufferScale` | How much the near distance grows with the size of the focus. |
| `view.xray.categoryFloors` | json | {"IfcColumn":0.5} | session |  | `overrides.categoryFloors` | The lowest opacity per IFC class, as a map of class to number. |
| `view.xray.contextClasses` | list of text | ["IfcSlab","IfcWall","IfcWallStandard... | session |  | `classification.ctxClasses` | The IFC classes that are context around the focus. |
| `view.xray.enabled` | yes/no | true | session | yes | `xray` | Shows what is in the way of the focus as ghosts. Off draws the model as it is. |
| `view.xray.focusClasses` | list of text | ["IfcDuctSegment","IfcDuctFitting","I... | session |  | `classification.focusClasses` | The IFC classes that are the focus of the x-ray. |
| `view.xray.pinFloor` | number 0..1 | 0.6 | session |  | `overrides.userPinFloor` | The lowest opacity of an element you pinned. |
| `view.xray.storeyBand` | integer 0..5 | 1 | session |  | `classification.storeyBand` | How many storeys above and below the focus count as near. |

## xr

VR and AR.

| path | type | default | scope | film | aliases | help |
| --- | --- | --- | --- | --- | --- | --- |
| `xr.cutRadius` | number 0.1..200 m | 6 | session | yes, blends |  | How far around you the model is shown in field AR. |
| `xr.fieldView` | one of x-ray\|ghosted\|full | "ghosted" | session | yes |  | How the model looks in field AR. |
| `xr.pointerRays` | yes/no | true | session | yes |  | Shows the controller rays. |
| `xr.scale` | one of 1:1\|tabletop 1:50 | "1:1" | session | yes |  | The scale of the model in AR. |
| `xr.storeyCut` | yes/no | true | session | yes |  | Cuts the model to your storey in field AR. |
