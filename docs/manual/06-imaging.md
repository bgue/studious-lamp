# 6. Imaging looks and context

Ghosting works well when you want to see one part through the others. But sometimes the question is different. Where is
the dense part of the building? What does a slice through the middle look like? Where on the earth does this building
stand? And when you present to a client, you want a picture that looks good, not only one that is correct.

This chapter covers three things that change how the model is drawn, without changing what is in it. Two *imaging* looks
borrow from medicine: the radiograph (an x-ray picture) and the MRI slice. A *map* puts a satellite or street picture under
the building. *Cinematic effects* add glow, fog, shadows and camera moves for presentations.

## 6.1 Radiograph and MRI slice

**The idea.** In a radiograph, thick, dense material blocks more of the rays, so it shows brighter. The viewer does the
same. It adds up the thickness of material along each line of sight, weighted by how dense the material is, and turns the
total into brightness. Your selection is the *bone*: drawn bright and glowing. Everything else is *tissue*, a soft picture
of how much material lies there. There are no ghosts. A wall seen edge-on, which is thick along your view, shows bright. A
thin window shows dim.

**Try it.**

1. Open **FZK-Haus**. Click a window.
2. Click **Radiograph** in the top bar (or press `Shift+2`). The picture turns into a black-background x-ray: the house in
   light blue-white, the window as warm white bone with a glow.
3. Orbit. Walls seen along their length shine more than walls seen face-on.
4. Press `M`. The look changes to **MRI**: a thin grey slice through the selection, crisp, and a faint picture of the rest.
5. Open the **Parameters** tab. At the top is a **Render style** list (**Standard**, **Radiograph**, **MRI**) and below
   it an **Imaging** folder. Choose a different `palette`: `classic` (black ground, light blue-white tissue), `negative`
   (white ground, dark ink, deep blue bone) or `fluoro` (dark blue-green ground, green tissue).
6. Press `M` again to go back to **Standard**.

> Picture (imaging-three-looks): the same view of FZK-Haus in Standard, Radiograph (classic) and MRI.

**Controls (folder `Imaging`).**

- `exposure` (1) and `contrast` (1): how bright and how hard the picture is.
- `auto exposure` (on): a tall stack of floors would make every pixel thick and turn the picture flat pale blue. With auto
  exposure, the viewer measures the thickness in the current view, every few frames, and sets the brightness so that a typically
  thick spot (the 90th percentile of the picture) reaches about 80 % brightness. Your `exposure` slider multiplies that. `1` is the automatic
  look and `2` is one doubling brighter. The bone keeps the plain slider value, so it stays bright. Orbiting into a thicker
  stack dims the picture a little.
- `bone glow` (1): strength of the glow around the selection. `tissue edges`: faint outlines over the picture.
- Material counts. The viewer reads the material name of each element and gives it a density: insulation 0.05, plaster and
  gypsum 0.3, timber 0.4, glass 0.6, anything else 0.7, brick and masonry 0.8, concrete 1.0, steel 3.0. Steel therefore
  shows much brighter than concrete of the same thickness. The selection counts as dense whatever its material.

**MRI slice (folder `MRI slice`).** A slab of the model through the selection. Inside the slab you see a crisp cut: solid
elements are cut and painted flat in a grey set by the density of the material, and the selection is white. Outside the
slab you see a faint radiograph. `axis` is `camera` (square to your view, through the selection) or `x`, `y`, `z`
(`y` is vertical). `thickness (m)` is the width of the slab (0.3). `position` runs from 0 to 1 across the selection (the
whole model with no selection). `scan` moves the slab to and fro, with a bright line at its edges. `scan speed` is the
share of a sweep per second (0.25, so a sweep takes 4 s).

**How it works.** The viewer draws every visible element into a hidden picture, adding thickness times density instead of
colour. A front face adds, and a back face subtracts, so the sum along a line is the thickness through closed solids. Then it
turns the sum into brightness with a smooth curve, colours it with the palette, and adds the glow for the bone.

**What still applies.** Hides and isolates, class styles that hide, far mode `hidden`, the section box and plane, and behind-only
and peelback all still work. The ghost settings do not, because there are no ghosts. The panel dims the folders that have no
effect (Tiers mode, Sightlines, Overrides, the ghost controls of Display) and labels them `not used in radiograph`. A note
under **Render style** says so.

**Limits and gotchas.**

- An imaging look shows only while x-ray is on. Press `X` and the normal view returns, with the look kept. Choosing a look
  by hand (`M`, the list or the tool) turns x-ray on. A preset does not: it sets what it names, and `radiograph` sets x-ray on itself.
- It needs float colour buffers in your graphics card. Without them the look stays Standard, and the status line says why.
  Without a float-blend extension the sum is in 16 bit and loses precision far from the camera.
- It assumes closed solids. An open mesh adds nothing, and a flipped one adds a negative thickness. Overlapping elements
  (for example a window that was not cut out of its wall) add up.
- Hover highlight, sweep reveal, depth grading, fog and the dressing's sky are not part of an imaging frame.
- In VR and AR the standard look is drawn instead.

## 6.2 Map under the model

**The idea.** A building is not alone. A satellite picture or a street map under it shows the road, the neighbours and the
north direction, which helps in site meetings. To get it, the viewer must ask a map server for pictures of a place, and that
tells the server where the project is. For this reason the map is off by default, and the viewer asks first.

**Try it.**

1. In the **Parameters** tab, open the **Map** folder.
2. Switch on `show map under model`. A notice reads "Map tiles are fetched from <provider>; this reveals the project's
   location to them." Nothing is requested until you accept.
3. Click **Show the map**. The ground under the model fills with tiles over a moment. The status line under `location` says where the place
   came from: `From IfcMapConversion (EPSG:25832)`, `From IfcSite`, `Manual` or `Unknown`.
4. Choose `provider`: **Esri World Imagery** (satellite), **OpenStreetMap** (street map) or a **custom XYZ template**. The
   viewer asks again for a new provider.
5. Change `opacity` and `radius (m)` (the disc around the model, 150 by default).

**Where the model is.** The viewer looks in this order: a place you set by hand; the map conversion in the IFC file
(`IfcMapConversion` with a projected coordinate system, if it is a UTM zone in WGS 84, ETRS89 or NAD83; other systems
are not supported); the latitude, longitude and true north of the IFC site; otherwise unknown, and nothing is drawn. If it is
unknown or wrong, click **Align manually...**: type `latitude, longitude` (paste from any map) and the bearing of the
model's +Y axis from true north in degrees. Or drag on the ground (hold `Shift` to turn it). **Top view** looks straight
down. **Done** keeps the place and **Cancel** drops it. **Use the model's own place** forgets your manual place.

**How it works.** A flat disc of tiles is drawn 2 cm under the lowest storey, behind the model. The detail of the tiles
follows the camera distance, so a tile pixel is about a screen pixel. Tiles load nearest first and fade in. The map is not
part of the model: you cannot pick it, measure it, or classify it, and the section planes do not cut it. You see it from
above only. From below it is not drawn, so an x-ray view from underneath stays clear.

**Privacy, in short.**

- The map is off at every start. The switch is never stored.
- With the map off, the viewer makes no network request, including the single file.
- The map is in no share link, view, preset or packed page. An API key or custom URL is kept for the visit only and sent only
  to the tile server. The place you set by hand is stored per model, in the browser.
- OpenStreetMap asks for light use only. Do not use it for heavy or bulk viewing.
- The attribution of the provider shows at the bottom right while the map is drawn.

**Limits.** The radiograph and MRI looks draw the model only. A placed PDF sheet (chapter 16) is drawn over the map.

## 6.3 Cinematic effects

**The idea.** These effects change how the picture looks and feels. They do not change the classification or which parts
fade. Use them to present, not to analyse: a haze or a glow can hide the thing you are checking.

All are in the **Cinematic** folder of the **Parameters** tab. Several are on by default. Others are off.

| Effect | What it does | On by default |
| --- | --- | --- |
| **Camera fly-to** | The camera glides to what you select. `Framing margin` (2.2) sets how much room is left. `Closest distance (m)` (4 m) stops it going too near a small part. | Yes |
| **Staggered reveal** | Occluders fade one after another, spreading outward from the focus. | Yes |
| **Sweep reveal** | A bright stripe wipes from the camera through the occluders as they fade. `Mode`: `stagger`, `sweep` or `both`. | Yes |
| **Scene dressing** | A gradient sky, distance fog, key and fill light, an optional ground shadow. | Yes |
| **Depth grading** | Ghosts well in front of the focus are tinted darker and bluer. | Yes |
| **Focus bloom** | A soft halo around the selection only. | No |
| **Edge glow** | A glowing outline. `glow scope`: the focus, the focus with host and near parts, or all. The Glow mode of the top bar uses `focus`. `Occluder edges` (`off`, `faint`, `strong`) draws thin cool silhouette and crease lines (a light tint over dark fills, a dark slate over light ones) on the parts in front of the selection, crisp within a few metres of it and faint far away; `strong` is bolder and about 2 px wide. `Hidden outline` (`dashed`, `dim`, `off`) draws the part of the glowing outline that lies behind such a part dashed (on top of the halo) or at 40 %, as a hidden line in a technical drawing. The halo of that part is dimmed to 60 %, so a selection seen through a wall still stands out. The Glow mode uses `faint` and `dashed`; all other modes keep both off. | No |
| **AO + vignette** | Soft shading in creases, and darker corners. These cost frame rate. | No |
| **Exploded view** | Parts slide apart (5.3). | Off until you click |

`Subtle pulse` makes the halo and the outline breathe slowly, about every 3 seconds, to draw the eye.

**Try it.** Select a duct in the Building model. Switch on **Selective bloom** and **Edge glow**. The duct gets a soft halo
and a bright outline. Or click **Glow** in the top bar, which does both with a good setting. Select another element: the
camera glides, and the walls fade in a ripple. Now apply the preset `presentation` (open the **Presets** tool and choose
it). It switches on scene dressing, bloom, fly-to, reveal and the sweep in one step.

**How it works.** The glow is drawn from a mask of the focus only, so context never glows. The occluder edges reuse the context edge pass (no extra pass). The hidden outline needs one depth-only pass over the occluders; it is skipped when the setting is off. The dashes are laid out in screen pixels along each line, so they stay still when the camera stops and may crawl a little while you orbit. The bloom strength is held at a
maximum of 0.175, because larger values washed the selection out. A link or view that stores a stronger value is held at
that value. Effects that need more graphics work (AO, bloom) lower the frame rate on a weak machine.

**Limits and gotchas.**

- Turn the effects off when you judge a picture. Fog and sky shift colours, bloom softens edges, and AO darkens creases that
  are not there.
- If you do not want the stripe of the sweep reveal, set its `Mode` to `stagger` or switch it off.
- The older **Tour** folder steps through your saved selection sets one by one. For a presentation, build a fly-through
  from views (chapter 22), which has timing, captions and video export.

## 6.4 Take the look to Blender

**Export, Export to Blender...** (the **Export** button at the right of the top bar, or `Shift+E`, then the Look group) makes one Python script that rebuilds the look in Blender. The
script is a plain text file. Run it from Blender's Text Editor (**Run Script**) or paste it there as it is. It needs no add-on, no network and writes
no file, unless you set `RENDER_OUTPUT` at the top. The same export is the operator `view.exportBlender`:
`xray run view.exportBlender --param preset=focus-glow --out look.py model.ifc` (headless, with a 3/4 camera).

**The dialog** asks for the style (a built-in or saved preset, or **Current view**), what goes in (camera, section and cuts, the focus,
context and hidden lists, per-element colours, with a cap on the list length), the Blender side (**IFC open in Bonsai** or **glTF / GLB import**),
the engine (EEVEE or Cycles) and the **Opacities** (see "Export what you see"). **Download .py** saves the file. **Copy to clipboard** copies the text.

**What maps.**

| In the viewer | In Blender |
|---|---|
| Solid, ghost, radiograph, MRI slice, glow, cutaway looks | One material per class and role, named `XRAY_...` |
| Ghost opacity, tint and rim | A Principled blend with a Fresnel rim, blended render method; the opacity of each element comes from its object (below) |
| Radiograph density and palette | Transparent and Emission mix from a thickness estimate |
| Edges, glow outline, hidden outline | Freestyle line sets (they show in a render, not in the viewport) |
| Background and sky | World gradient, which also lights the scene |
| Section box and planes, peel, behind, MRI slab | A shader node group `XRAY_Clip` on the materials |
| Camera | `XRAY_Camera`, Y up changed to Z up, minus the model origin shift for a GLB |
| Ambient occlusion, depth of field, view transform, exposure | The engine's own settings, Standard view transform |
| Bloom and vignette | Compositor Glare and an ellipse mask |
| Resolution, samples, engine | Render settings |
| Colour of each element | `obj.color` (sRGB, as drawn), read by an Object Info node: one material per shader serves every object |
| Opacity of each element | `obj.color` alpha and the custom property `xray.alpha`; solid when it is 1, the ghost material (no shadow) below |
| Focus in front | A second scene `XRAY_FocusScene` with only the focus, film transparent, composited over the picture |
| Focus, context and hidden elements | Collections `XRAY_Focus`, `XRAY_Context`, `XRAY_Other` and hidden flags |
| Settings groups (rule, list or set) | `GROUPS`: a collection per group, `XRAY_GROUP_<name>` node group, object settings (see below) |

**Export what you see.** From the viewer, **Current view** writes, for every element, the colour the renderer draws now (its own IFC or style colour, a
tint, colour by discipline; not the mean of its class) and the opacity of its ghost for the camera as it is, after the easing has settled, with its role
(focus, ghosted, normal, hidden). They travel as a palette of the distinct colours and the elements grouped by colour, opacity (to 0.01) and role, so the
whole process plant is about 220 KB. In Blender each object gets `obj.color = (r, g, b, opacity)`, and one material per shader reads it through an
Object Info node. An element with several material slots (a window: frame and glass) keeps each slot's own colour and transparency, and the shader of
its role is applied on top, so the glass stays transparent; the viewer colour of that element is not used. On the command line there is no live view:
the colours come from the model and the class styles, and Blender works the opacities out.

**Move the camera in Blender.** `STYLE["occluders"]` is `"exported"` (the viewer's opacities; the default for the current view) or `"recompute"` (the
default when there are no exported opacities, and for a preset that is not the current view). To ghost for another view, move the camera in Blender, set
`STYLE["occluders"] = "recompute"` and `SCENE["keep_camera"] = True`, and run the script again. It casts rays (`scene.ray_cast`) from sample points of the
focus objects (vertices, at most `samplesPerObject` per object and `maxSamples` in all) to the camera, counts what each ray crosses, and applies the
viewer's formula: alphaMin, alphaMax, gamma, the occluder scope, the far weight, the layer weighting, the tiers by IFC class, the floors (pins, the column
floor) and the caps. The exported view classification (host, near, far, proximity weight, tier) is used when there is one; without it every element of
a context class counts as host with weight 1 and every other element as far. The Python part of the formula is tested against the viewer's own code
with shared fixtures. On the plant (fire-water pipes behind the pump house wall) Blender's opacities came within 0.06 of the viewer's, and the
wall within 0.01.

**Focus in front.** When the style has "focus in front" (Ghost, Glow and the other x-ray looks), the focus is rendered again alone in the scene
`XRAY_FocusScene` (film transparent, the same camera, light and world) and composited alpha over the main picture in the compositor, so the highlighted
parts show through the ghosts and the solid elements as in the viewer. Edges and the glow outline of the focus are drawn there too. Set
`STYLE["focus_front"] = False` to switch it off. A handler keeps the focus scene's size and samples in step with the main scene when you render.

**What does not map.** The script lists these in its header and prints them when it runs: animated effects (reveal, sweep, fly-to, auto orbit),
distance fog, depth-graded ghosting, and the opacity changing from frame to frame (the script is one still: the opacities are those of the camera at
export, or those it works out for the Blender camera). Per-class `alphaMin` and `alphaMax` apply to the exported opacities but not to "recompute".
Radiograph strength is an estimate, so expect a similar look and not the same pixels.

**How elements are found.** First by GlobalId through the Bonsai API (a model open in Bonsai), then by a custom property (`GlobalId`,
`ifc_globalid` or `globalId`), then by object name (a GLB made with `tools/ifc2glb.py` names each node by its GlobalId). Classes match by IFC class.
The run prints how many were matched and how many of the listed ids were not found. A GLB is placed by the viewer's origin shift, a Bonsai model by IFC
coordinates: pick the matching **Blender side** or the camera and cuts sit in the wrong place.

**Settings groups.** The **Groups** section of the dialog (and the setting `export.blender.groups`, the operator parameter `groups`) lets you give elements
their own Blender settings, by a rule or by a list. A group has a name, a **match**, and the **settings** its elements get; the list is ordered and **the
first group that matches an element takes it**. An element no group matches keeps the look of the export. The built-in list mirrors today's look and changes
nothing in Blender, it only sorts the elements into collections you can switch on and off: **Focus** (`view.focus = true`), **Occluders** (`view.occluded = true`),
**Context** (`view.context = true`) and **Hidden** (`view.hidden = true`), plus **See-through** (`view.seeThrough = true`) in front while that mode is on.

*Match by a rule.* A rule is a few conditions joined with `and` (or all with `or`): `view.occluded = true`, `view.focus = true and ifc.class = IfcWall*`,
`ifc.Pset_WallCommon.IsExternal = true`. Every name has a namespace. **View:** `view.focus`, `view.occluded` (a ghosted occluder for the camera), `view.context`, `view.normal`, `view.hidden`, `view.selected`, `view.tinted`, `view.seeThrough` (ghosted by the See-through mode). **Model:** `model.exterior` (the outside of the building, chapter 4.4). **Issues:** `issue.anchored` (named by an issue). **IFC:** `ifc.class`, `ifc.storey`, `ifc.<Pset>.<Prop>` and `ifc.attr.<Name>` (Name, ObjectType, Tag, Description, PredefinedType). The old bare names (`focus`, `occluded`, `ifcClass`, `Pset.Prop`, ...) are still read and are written back in the namespaced form; groups saved earlier are converted when they load. A wrong name gets a suggestion (`view.ocluded`: did you mean `view.occluded`?);
each is `= true` or `= false`, or just the bare name. `ifc.class = IfcWall*, IfcSlab` takes a list with `*` and `?` wildcards (`!=` leaves them out);
`ifc.storey = "Level 1"` (or `contains`); a property is `Pset.Prop` or just `Prop` with `=`, `!=`, `contains`, `exists` or `missing`. A rule that cannot be read
is shown in red in the dialog with what to write instead, and takes nothing. *Match by a list.* **Add from selection** makes a group of the elements
selected now (their GlobalIds are kept in the group); **Add from set** makes one of a saved set (the Sets tab; the set is read again at every export);
a group can also hold pasted GlobalIds or use `selection` (the selection at export time).

*Settings.* Colour (keep or replace), opacity, desaturate, emission (colour, strength), roughness, metallic, wireframe (viewport wire and a Freestyle
outline), cast shadows, holdout, visible in render, visible in viewport, show in front, the **collection** name (default `XRAY_<group name>`) and an object
**pass index** for compositing masks. Empty means keep. Each row of the dialog shows the match, a few key settings, and a live count of the elements the
group takes, with a warning when a rule matches nothing, when earlier groups took everything, or when it does not parse.

*In Blender.* The script has a readable `GROUPS = [...]` list under `SCENE`, with the rule text as the label of each group, its settings, its collection
and the GlobalIds it takes (the match is resolved in the viewer, so Blender needs no IFC properties). Edit it and run the script again; it replaces its
own groups. Each group is a collection; a group that changes the material has one material and **one shared node group `XRAY_GROUP_<name>`** with the
inputs Opacity, Desaturate, Emission strength and Colour mix (and Colour, Emission colour, Roughness, Metallic), so changing that node group restyles every
object of the group. The groups sit on top of the look: a group's colour, opacity and emission replace what the role gave; an element in a group with no
material settings keeps its material.

*Text form.* One group per line, for scripts and files: `[off] Name: <match> -> setting value, setting value`, where the match is a rule, `list GID, GID`,
`set "Name"` or `selection`. For example `Occluders: view.occluded = true -> opacity 0.2, desaturate 0.8, passIndex 2`. The operator takes it as
`groups` (a JSON list or this text) or `groupsFile` (a path), and scripts as `export view.exportBlender(groups = "Occluders: view.occluded = true -> opacity 0.2")`
(separate groups with `;` or a new line). The list is the setting `export.blender.groups` (settings documents, `set` in scripts, the settings API) and is kept in this browser.

**Collections.** The script makes two kinds of collection, and they are separate. The **role collections** `XRAY_Focus`, `XRAY_Context` and `XRAY_Other` sort every object by how the viewer drew it: an object is in exactly one of them. The **group collections** (`XRAY_<group name>`, or the name you set; one with a role's name gets ` group` added) sort by the settings groups above: an object is in at most one, the first group that took it. So an object can be in a role collection and in one group collection at the same time, by design: with the built-in groups, `XRAY_Occluders` holds the ghosted occluders, which are also in `XRAY_Context`, and `XRAY_Focus group` holds the focus, which is also in `XRAY_Focus`. Switch off a group collection to hide its elements whatever their role.

**Custom properties.** Every object the script styles gets properties you can read in drivers and in Geometry Nodes (Attribute or Object Info): `xray.gid` (the GlobalId), `xray.class` (the IFC class), `xray.role` (`focus`, `occluder`, `context`, `normal` or `hidden`), `xray.group` (the name of the group that took it, or empty) and `xray.alpha` (the exported opacity). The script keeps its own bookkeeping in `xray._orig`; a scene made by an older script (`xray_orig`) is restored and cleaned as before.

**Save the IFC as well.** For a model opened from an IFC the dialog has a **Save the IFC as well** box (on for **IFC open in Bonsai**, off for glTF). Choose the IFC as opened, with the data edits of Save IFC, or the cleaned copy. **Download** then gives one `.zip` with the script and the IFC under the same name; the script header names the IFC file and tells you to open it in Bonsai first. On the command line, `--param ifc=true` writes both files under `--out`. A model that did not come from an IFC has the box disabled with the reason.

**See-through.** With the See-through mode on, the export is faithful to it: the ghosted elements have the mode's opacity and colour loss (the loss is in
the colours, so the ghost shader adds none, as the viewer locks it), the look is called See-through, and the `seeThrough = true` group collects them.
Without a viewer, or for a preset, the same elements are worked out from the mode's settings.

**Run it twice.** The script is idempotent: a second run replaces its own `XRAY_` materials, node groups, collections and world, and puts back the
materials and visibility it changed. Your own objects are not touched. Edit the settings at the top of the file and run again to adjust.

**Versions tested.** Blender 4.2 LTS and 5.3 (the `bpy` module, headless, EEVEE), with `tools/blender_check.py`: exact colours (two pipes of different services, to 1e-3, and their rendered hue), the exported and recomputed opacities against the viewer's, the glass of a two-slot element, focus in front, every look, a second run. Blender 5 moved the compositor to
node groups and renamed the EEVEE engine; the script handles both. Where a version lacks a setting the script prints a note and goes on.

## See also

- Chapter 4: top-bar modes and presets, where Radiograph and Glow are one click.
- Chapter 5: cuts, which work in the radiograph too.
- 6.4: Export to Blender, the look of a preset as a Blender script.
- Chapter 22: fly-throughs for presentations. Appendix G: what the map sends.
