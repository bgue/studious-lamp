# Settings reference

This file is generated from `web/src/ui/helpText.ts` by `npm run docs`. Do not edit it by hand.
The same texts appear as hover tooltips in the viewer: hover over a setting for 350 ms, or focus a slider with the keyboard.

Each setting has four texts. **Impact** is the plain-language effect: what you see or feel change in the viewer when you move or use the control, in everyday words and without the jargon of the report. The other columns are the technical wording. **Intent** says what the setting does, **Use** says how and when to change it, and **Ref** names the section of the report. The tooltip shows the lines in this order: Intent, Impact, Use, Ref.

Switch the tooltips off with `window.__xrayHelp.disable()` or `settings.set ui.help.enabled false`.

## Contents

- [Glossary](#glossary)
- [X-ray](#x-ray)
- [Classification (Alg 1)](#classification-alg-1)
- [Sightlines (Alg 2)](#sightlines-alg-2)
- [Display](#display)
- [Overrides (Alg 7)](#overrides-alg-7)
- [Open model](#open-model)
- [Sample Projects](#sample-projects)
- [Class styles](#class-styles)
- [Classes](#classes)
- [Class styles/*](#class-styles)
- [Cinematic](#cinematic)
- [Camera fly-to](#camera-fly-to)
- [Scene dressing](#scene-dressing)
- [Focus bloom](#focus-bloom)
- [Edge glow](#edge-glow)
- [Sweep reveal](#sweep-reveal)
- [Depth-graded ghosting](#depth-graded-ghosting)
- [Sightlines](#sightlines)
- [AO + vignette (extra GPU cost)](#ao-vignette-extra-gpu-cost)
- [Exploded view (picking stays unexploded)](#exploded-view-picking-stays-unexploded)
- [Fly-through](#fly-through)
- [Turntable](#turntable)
- [Dolly along run](#dolly-along-run)
- [Tour](#tour)
- [Rendering](#rendering)
- [Export / import](#export-import)
- [Right sidebar](#right-sidebar)
- [Sidebar](#sidebar)
- [View modes](#view-modes)
- [Behind only](#behind-only)
- [Peelback](#peelback)
- [Model cleanup](#model-cleanup)
- [Floating](#floating)
- [Tiny](#tiny)
- [Distant strays](#distant-strays)
- [Duplicates](#duplicates)
- [Degenerate](#degenerate)
- [Model cleanup/Classes](#model-cleanupclasses)
- [Hover info](#hover-info)
- [Presets](#presets)
- [Layout](#layout)
- [Top bar](#top-bar)
- [Penetrations](#penetrations)
- [Measure](#measure)
- [Clearance](#clearance)
- [Issues](#issues)
- [Drawings](#drawings)
- [Sidebar/Issues tab](#sidebarissues-tab)
- [Issues panel](#issues-panel)
- [Issues panel/Tree](#issues-paneltree)
- [Issues panel/Agent proposals](#issues-panelagent-proposals)
- [Right sidebar/Issue details](#right-sidebarissue-details)
- [Tool strip/Plan & split](#tool-stripplan-split)
- [Plan & split drawer](#plan-split-drawer)
- [Plan & split drawer/Plan only](#plan-split-drawerplan-only)
- [Plan & split drawer/Split with 3D](#plan-split-drawersplit-with-3d)
- [Plan & split drawer/Close the plan](#plan-split-drawerclose-the-plan)
- [Issues panel/Phone sheet](#issues-panelphone-sheet)
- [Drawing toolbar](#drawing-toolbar)
- [Issues panel/Clear everything](#issues-panelclear-everything)
- [Sheet view](#sheet-view)
- [Sheet view/Back to model](#sheet-viewback-to-model)
- [Sheet view/Fit](#sheet-viewfit)
- [Sheet view/Drawings](#sheet-viewdrawings)
- [Sheet view/Draw](#sheet-viewdraw)
- [Sheet view/Raise as issue](#sheet-viewraise-as-issue)
- [Sheet view/Drawing toolbar](#sheet-viewdrawing-toolbar)
- [Sheet view/Place in model](#sheet-viewplace-in-model)
- [Sheet view/Model overlay](#sheet-viewmodel-overlay)
- [Sheet view/Overlay opacity](#sheet-viewoverlay-opacity)
- [Place in model](#place-in-model)
- [Sheets/3D opacity](#sheets3d-opacity)
- [Issues panel/View switch](#issues-panelview-switch)
- [Issues panel/Export report](#issues-panelexport-report)
- [Issues panel/Raise issues from results](#issues-panelraise-issues-from-results)
- [Drawing toolbar/View switch](#drawing-toolbarview-switch)
- [Status bar/Open issues](#status-baropen-issues)
- [Keyboard](#keyboard)
- [Map](#map)
- [Imaging](#imaging)
- [MRI slice](#mri-slice)
- [Section](#section)
- [Gizmo](#gizmo)
- [Point cloud](#point-cloud)
- [WebXR](#webxr)
- [Tool strip](#tool-strip)
- [Tool drawer](#tool-drawer)
- [New issue dialog](#new-issue-dialog)
- [Command palette](#command-palette)
- [Shortcut sheet](#shortcut-sheet)
- [Shortcut editor](#shortcut-editor)
- [Presets drawer](#presets-drawer)
- [View modes drawer](#view-modes-drawer)
- [Measure drawer](#measure-drawer)
- [Clearance drawer](#clearance-drawer)
- [Penetrations drawer](#penetrations-drawer)
- [Large model drawer](#large-model-drawer)
- [Cleanup drawer](#cleanup-drawer)
- [Imaging drawer](#imaging-drawer)
- [Section drawer](#section-drawer)
- [Scan drawer](#scan-drawer)
- [WebXR drawer](#webxr-drawer)
- [Classify drawer](#classify-drawer)
- [Configuratio](#configuratio)
- [Configuration](#configuration)
- [Views panel](#views-panel)
- [Simplif](#simplif)
- [Decimate mes](#decimate-mes)
- [Small detail](#small-detail)
- [Hidden interio](#hidden-interio)
- [Instance](#instance)
- [Weld and clea](#weld-and-clea)
- [Simplify](#simplify)
- [Decimate mesh](#decimate-mesh)
- [Small details](#small-details)
- [Hidden interior](#hidden-interior)
- [Instances](#instances)
- [Weld and clean](#weld-and-clean)
- [Search bar](#search-bar)
- [Release notes](#release-notes)
- [Status ba](#status-ba)
- [Status bar](#status-bar)
- [Review walk](#review-walk)
- [4D tab](#4d-tab)
- [Save IFC](#save-ifc)
- [Revision banner](#revision-banner)
- [Revision walk](#revision-walk)
- [Agent chi](#agent-chi)
- [Agent chip](#agent-chip)
- [Script tab](#script-tab)
- [Record dialog](#record-dialog)
- [Concrete drawe](#concrete-drawe)
- [Concrete too](#concrete-too)
- [Concrete tool](#concrete-tool)
- [Concrete drawer](#concrete-drawer)

## Glossary

The texts use these terms with one meaning each.

| Term | Meaning |
| --- | --- |
| alpha | The opacity of an object. The value 1 is solid and the value 0 is invisible. |
| occluder | A context object that is host or near. Only occluders change alpha. |
| sightline | A straight line from a sample point on a focus object to the camera. |
| focus | The objects of interest, such as the selected duct run. The viewer draws focus objects solid and in front. |
| context | The objects that can ghost, such as slabs, walls, beams and columns on nearby storeys. |
| host | A context object that intersects or contains a focus object. |
| near | A context object that is inside the buffer of a focus object and is not a host. |
| far | A context object that is neither host nor near. The report never ghosts a far object. |
| buffer | The distance around a focus object inside which a context object counts as near. |
| ghost | To draw an object with an alpha below 1, so that the focus shows through it. A ghost is an object drawn this way. |
| edge pass | A drawing step that adds outlines at the sharp edges of objects. |
| bloom | A soft glow around the bright parts of the image. The viewer applies it to the focus only. |
| depth of field | A blur of the image parts that are far from the focal distance of the camera. |
| order-independent transparency | A method that blends transparent surfaces without sorting them. The viewer uses weighted blended transparency. |
| storey | A level of the building. An object belongs to at most 1 storey. |
| tier | The rank of an object category. An object of a higher tier ghosts the objects of a lower tier. |
| pin | A rule that keeps the alpha of an object at or above a floor. |
| floor | The lowest alpha that an object may have. A pin, a class style or a hide sets it. |
| explode | To move objects apart, so that objects behind others become visible. |
| sweep | A plane that moves from the camera side through the occluders and reveals the focus behind them. |
| keyframe | A saved view with the time to travel there and the time to stay. A fly-through connects keyframes. |
| bucket | The result class of an object after classification. The buckets are focus, host, near and far. |
| class | The IFC type of an object, such as IfcSlab or IfcDuctSegment. |
| sample | A point on the surface of a focus object. Each sample casts 1 ray to the camera. |
| layer | The position of an occluder along a ray. Layer 0 is the occluder nearest the camera. |
| occlusion | The fraction of the rays that an occluder blocks. The value is between 0 and 1. |
| importance | The product of occlusion, raised to gamma, and the proximity weight. It sets how far the alpha falls. |
| proximity weight | A number from 0 to 1 that falls with the distance of a near object from the focus. A host has weight 1. |
| ambient occlusion | A shading effect that darkens creases and contact areas. |
| vignette | A darkening of the image towards its corners. |
| motion blur | A blend of successive frames that smears fast camera moves. |
| fly-through | A camera move along a smooth path through the keyframes. |
| turntable | A slow orbit of the camera around the model. |
| dolly | A camera move along the run of the focus objects. |
| peel | A cut that removes the context in front of the focus inside a window. The window follows the outline of the focus. |
| cap | A flat hatched face that closes the cut of a solid, so that the cut shows as a section. |
| section box | A box that clips the model per pixel on all 6 sides. Only the content inside the box stays visible. |
| section plane | A single plane that clips the model per pixel on 1 side. |
| penetration | A place where an MEP element passes through a structural host such as a slab or a wall. |
| clearance | The shortest distance between the surface of a context element and the focus. |
| deviation | The distance from a point of a point cloud to the nearest model surface. |
| preset | A named set of viewer settings. A preset changes many settings in 1 step and never changes the model. |
| palette | A named set of colours for an imaging style. It sets the ground, the tone of the material and the glow. |
| radiograph | An imaging style that draws the context by accumulated material thickness through an attenuation curve. The focus is bright and glows. |
| slab slice | A thin slab through the focus in the MRI style. The slab draws grey and crisp and the surroundings draw faint. |
| viewpoint | A saved camera pose with selected, hidden and coloured elements and clip planes. An issue stores it as a view. |

## Writing rules

Intent and Use follow ASD-STE100 Simplified Technical English, extended with the glossary above.

- One instruction per sentence. At most 20 words per sentence.
- Active voice and present tense. The Use line is in the imperative mood.
- No sentence starts with a gerund. No parentheses, no "e.g." and no "etc.".
- Numbers as digits. A unit follows the number after a space.
- The Ref line starts with `Report:` and names the section and, where it exists, the algorithm line.

Impact follows the same sentence rules and adds these:

- Everyday words at a grade 6 to 8 reading level. It says what you see or feel change on screen.
- A slider: what happens at each end. A switch: what happens on and off. A list: what each choice looks like.
- It uses none of the glossary terms, none of the words of the setting name or folder title, and none of the technical words that the test lists.

## X-ray

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: X-ray* | The panel holds every setting of the X-ray viewer. Each folder groups the settings of a stage. | This panel changes how the building looks on screen. Open a folder to find the controls for one part of the picture. | Open a folder to see its settings. Hover over a setting for 350 ms to read its help. | Report: Purpose |
| X-ray (X) | The switch turns the X-ray mode on or off. In the off state every object keeps alpha 1. | Turn it on and walls and slabs in the way fade so you can see inside. Turn it off and everything looks solid. | Turn the switch off to compare with the plain model. Press the X key for the same action. | Report: Purpose |
| Tiers mode | The switch ranks the object categories in tiers. A tier ghosts only the objects of a lower tier that block it. | On: slabs and walls fade the most, beams and columns fade less, and the selected item stays solid. Off: every blocking part follows one fade rule. | Turn the switch on when several kinds of object compete for the view. Turn it off for a plain focus and context view. | Report: Appendix D, Algorithms 8 and 9 |
| Pin selected | The button pins the selected objects. A pinned object keeps its alpha at or above the user pin floor. | The items you picked stay fairly solid, even behind walls and slabs. Other parts keep fading as before. | Select the objects first. Click the button to keep them clear behind ghosts. | Report: Appendix C, pin sources |
| Hide selected | The button hides the selected objects. A hidden object is not drawn and does not block any sightline. | The items you picked vanish from the picture, and they no longer block the view of what lies behind. | Select the objects that are in the way. Click the button to remove them from the view. | Report: Appendix C, Algorithm 7 |
| Clear pins/hides | The button removes all user pins and all user hides. The class styles stay in force. | Parts you protected or removed come back to normal. The picture returns to the automatic look. | Click the button to return to the automatic result. | Report: Appendix C, pin sources |
| Frame all (F) | The button moves the camera so that the whole model is in view. | The picture zooms and turns until the whole building fits on screen. | Click the button when you lose the model. Press the F key for the same action. | Report: Onboarding checklist |
| Render style | The list sets the look of the X-ray view. The value standard uses ghosts. The values radiograph and mri use the imaging frame. | The first choice shows the building with see-through walls. One choice shows a medical picture of dense parts. The last shows a thin grey slice. | Select radiograph to see the model like a medical image. The imaging controls open below the list. Dimmed settings do not apply. | Report: Appendix G, Imaging and sectioning |

## Classification (Alg 1)

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Classification (Alg 1)* | The folder holds the settings of the static classification. The classification sorts each context object into host, near or far. | These controls pick which walls and slabs fade around the selected item. Change one and the faded group grows or shrinks. | Change a value here to move objects between the buckets. The camera does not affect these settings. | Report: Algorithm 1, lines 1 to 11 |
| bufferBase (m) | The slider sets the base buffer in metres. A context object inside the buffer of a focus object is near. | Move the slider right and more walls and slabs close to the selected item start to fade. Move it left and fewer fade. | Increase the value to make more objects near. Decrease the value to keep the ghosting close to the focus. | Report: Algorithm 1, line 4 |
| bufferScale | The slider sets how much the buffer grows with the cross section of a focus object. The buffer equals the base plus the scale times the cross section. | Move the slider right and thick pipes and ducts pull more walls and slabs into the fade zone. At 0 every item reaches the same distance. | Increase the value to give thick ducts a wider buffer. Set the value to 0 to use the base buffer for all objects. | Report: Algorithm 1, line 4 |
| bufferLo (m) | The slider sets the smallest buffer in metres. The buffer never falls below this value. | Move the slider right and even thin pipes make walls and slabs close to them fade. Move it left and thin pipes affect fewer parts. | Increase the value to stop thin pipes from getting a tiny buffer. Keep the value below the high limit. | Report: Parameters and defaults |
| bufferHi (m) | The slider sets the largest buffer in metres. The buffer never rises above this value. | Move the slider left and big ducts affect fewer walls and slabs. Move it right and they reach out to more of the building. | Decrease the value to stop large ducts from ghosting distant structure. Increase the value to include more structure around large ducts. | Report: Parameters and defaults |
| storeyBand | The slider sets how many storeys above and below the focus storey count as context. Objects on other storeys are not context. | At 0 only walls and slabs on the same level as the selected item can fade. Higher values add levels above and below. | Set the value to 0 to use the storey of the focus only. Increase the value to include the storeys above and below. | Report: Algorithm 1, line 2 |

## Sightlines (Alg 2)

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Sightlines (Alg 2)* | The folder holds the settings of the sightline test. The test runs after each camera move and sets the target alpha of each occluder. | These controls set how much the walls and slabs in the way fade out. They also set how fast the fade happens. | Change a value here to make the ghosting stronger, weaker or faster. | Report: Algorithm 2, lines 1 to 12 |
| samplesPerObject | The slider sets how many sample points the test takes on each focus object. Each sample casts 1 ray to the camera. | Move the slider right and the fade looks steadier but updates more slowly. Move it left and it updates faster but can flicker. | Increase the value to get a smoother occlusion result. Decrease the value to run the test faster. | Report: Algorithm 2, line 1 |
| maxSamples | The slider sets the upper limit of sample points for all focus objects together. The limit keeps the test fast for a large focus. | Move the slider left and big selections update faster, but the fade may flicker. Move it right and the fade stays steady. | Decrease the value if the frame rate falls during orbit. Increase the value if the ghosting flickers on a large run. | Report: Algorithm 2, line 1 |
| alphaMin | The slider sets the lowest alpha that an occluder reaches. An occluder with full importance gets this alpha. | Move the slider left and the walls and slabs in the way fade almost to nothing. Move it right and they stay more solid. | Decrease the value to make blocking objects more transparent. Increase the value to keep them more solid. | Report: Algorithm 2, line 9 |
| alphaMax | The slider sets the highest alpha of an occluder. An occluder that blocks nothing gets this alpha. | Move the slider right and parts that block nothing look fully solid. Move it left and they look slightly faded. | Increase the value to keep the context solid when it does not block. Decrease the value to ghost all occluders a little. | Report: Algorithm 2, line 9 |
| gamma | The slider sets the exponent that shapes importance from occlusion. Importance equals occlusion to the power gamma times the proximity weight. | Move the slider left and a part that blocks only a little still fades a lot. Move it right and only big blockers fade. | Decrease the value below 1 to ghost an occluder that blocks only a few rays. Increase the value above 1 to ghost only strong blockers. | Report: Algorithm 2, line 8 |
| occluder scope | The list sets which context objects take part in the ray test. The value near tests host and near objects. The value all tests far objects too. | Choose all and a distant wall that blocks the view fades too. The other choice fades only parts close to the selected item. | Select near to follow the report. Select all to ghost a far object that blocks the view. | Report: Limitations and extensions, Far occluders note |
| far weight | The slider sets the proximity weight of a far occluder when the scope is all. A far object has no proximity weight of its own. | Move the slider right and distant walls that block the view fade more. At 0 they stay fully solid. It works only when the list above says all. | Increase the value to ghost far blockers more. Set the value to 0 to keep far objects solid. | Report: Limitations and extensions, Far occluders note |
| smoothingRate | The slider sets the fraction of the alpha change that the viewer applies on each step. The value 1 turns the smoothing off. | Move the slider left and walls and slabs fade slowly and calmly. Move it right and they follow the camera at once. | Decrease the value to make alpha changes slow and calm. Increase the value to make the ghosts follow the camera at once. | Report: Algorithm 2, line 11 |
| layer weighting | The list sets how stacked occluders on a ray share the credit. Front gives the occluder nearest the camera the most transparency, with a falloff per layer. | Choose front and the slab closest to the camera fades most while slabs below it stay firmer. Choose budget and only the top few slabs fade. Choose uniform and every slab in a stack fades the same. | Select front to see through a stack of slabs from the nearest slab. Select budget to ghost only the first layers. Select uniform to give all layers equal credit. | Report: Algorithm 2, lines 2 to 5 |
| layer falloff | The slider sets the credit factor for each layer behind the nearest layer. It acts under front weighting. The value 0.5 gives credits 1, 0.5 and 0.25. | Move the slider left and only the top slab of a stack fades while lower slabs stay firm. Move it right and lower slabs fade almost as much. It works only when the list above says front. | Decrease the value to ghost mainly the nearest layer. Increase the value to ghost deeper layers almost as much. | Report: Algorithm 2, lines 2 to 5 |
| layer budget | The slider sets how many layers per ray ghost under budget weighting. Deeper layers get no credit. | Set it to 1 and only the top slab of a stack fades. Move it right and more slabs below fade too. It does nothing while the list two rows up says front or uniform. | Set the value to 1 to ghost only the nearest layer. Increase the value to open the view through more layers. | Report: Algorithm 2, lines 2 to 5 |

## Display

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Display* | The folder holds the settings that only change how the viewer draws. They do not change the classification. | These controls change the outlines and colours of faded parts. They also decide whether distant parts stay in the picture. | Change a value here to adjust outlines, ghost colour and the far objects. | Report: Rendering in Bonsai/Blender |
| edgeAlpha | The slider sets the alpha of the outlines drawn by the edge pass. An outline is never fainter than its object. | Move the slider right and the outlines of faded walls and slabs get darker and easier to see. At 0 they fade along with their parts. | Increase the value to see the outlines of ghosts clearly. Set the value to 0 to remove the outlines of ghosts. | Report: Appendix B, WebGL |
| ghost desaturate | The slider sets how much colour a ghost loses. The value 1 draws ghosts in grey. | Move the slider right and faded parts turn grey, so the selected item stands out. Move it left and they keep their own colours. | Increase the value to separate the ghosts from the focus by colour. Decrease the value to keep the material colours. | Report: Rendering in Bonsai/Blender |
| focus in front | The switch draws the focus objects on top of all other objects. The focus then stays visible behind solid structure. | Turn it on and the selected item always shows, even behind a solid wall. Turn it off and solid walls can hide it. | Turn the switch on to see the focus through any wall. Turn it off to let solid objects hide the focus. | Report: Appendix B, WebGL |
| far mode | The list sets how the far objects draw. The value opaque draws them normally. The value hidden removes them. | Choose opaque and distant walls and slabs stay in the picture. Choose hidden and they disappear. | Select hidden to see only the focus and its occluders. Select opaque to see the full model. | Report: Algorithm 1, line 5 |
| debug colour by bucket | The switch paints each object with the colour of its bucket. Focus, host, near and far each have 1 colour. | On: parts that the selected item crosses turn red, close ones turn orange and distant ones turn grey. Off: normal materials return. | Turn the switch on to check the classification. Turn it off before you judge the final look. | Report: Terminology |

## Overrides (Alg 7)

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Overrides (Alg 7)* | The folder holds the settings of the opacity floors. A floor stops an object from ghosting below a given alpha. | This folder sets how strongly protected parts resist fading. A higher value keeps them easier to see. | Change the pin floor here. Use the buttons of the X-ray folder to pin or hide objects. | Report: Appendix C, Algorithm 7 |
| user pin floor | The slider sets the lowest alpha of a pinned object. A pinned object never ghosts below this value. | Move the slider right and protected parts stay more solid behind walls. At 0 they can fade out completely. | Increase the value to keep pinned objects clearer. Set the value to 0 to let pinned objects fade fully. | Report: Appendix C, pin sources |

## Open model

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Open model* | The folder holds the controls that open a model file from your own computer. The viewer reads the file in the browser. No data leaves your computer. | These controls let you look at your own building file. Your file stays on your computer and goes nowhere else. | Click Open IFC or glb file to choose a file. Drop files on the viewer for the same action. | Report: Appendix B, WebGL |
| Open IFC or glb file | The button opens a file picker for your own model files. The viewer reads the files in the browser and sends nothing out. You can also drop files on the viewer. | Click and a window lets you pick a building from your computer. You can also drag it onto the picture. | Click the button. Choose a model file from your computer. Read the status line for the result. | Report: Appendix B, WebGL |
| Add IFC model... | The button adds IFC files to the open model. The viewer reads the open files again together with the new files and joins them into a single model. | Click and a window lets you pick more building files. They join the one you see, and your view, selection and hidden parts stay. | Click the button. Choose IFC files. Read the status line for the result and for any warning about a misplaced file. | Report: Appendix B, WebGL |
| Cancel load | The button stops a load in progress. The viewer keeps the current model. | Click while a new building is coming in and it stops. The building you see now stays on screen. | Click the button when a load takes too long or you chose the wrong file. | Report: Appendix B, WebGL |
| Load status | The field shows the progress of a load, then the result or an error. You cannot edit it. | The text shows progress while a building comes in. It then says whether it worked or what went wrong. | Read the field after you choose a file. Read the error text if the model does not appear. | Report: Appendix B, WebGL |
| Save IFC | The button opens a dialog that saves a copy of the open IFC file. The copy holds the classification, the review state and the cleanup marks. | Click and a dialog lists the files to write. Your original bytes stay as they are and one block of new data goes in before the end. | Click the button. Leave the reviewer box off to keep names out of the file. Press Save IFC in the dialog. | Report: Appendix B, WebGL |
| edges | The list sets whether the loader builds edge lines for an IFC file. The value auto skips edge lines above 50,000 elements. | Choose none, or auto on a big building, and the file loads faster. The sharp outlines then go missing. Choose all to keep every outline. | Select auto for most files. Select none for a huge file. Select all to force edge lines. The choice applies to the next IFC file that you open. | Report: Appendix K, Packaging, point clouds and large models |
| properties | The list sets whether the loader reads the properties of each element from an IFC file. The value none skips property extraction for speed. | Choose none and a big file loads faster. The info card and the side list then have no facts to show. Choose common to keep them. | Select common to keep the usual facts. Select none for the fastest load. The choice applies to the next IFC file that you open. | Report: Appendix L, Hover info and properties |
| Model stats | The read-only field shows the size of the last model. It lists the elements, the triangles and the load time. | A short text of numbers tells you how big the building is and how long it took to load. | Read the line after a load. Open the Large model tool for all figures. | Report: Appendix K, Packaging, point clouds and large models |

## Sample Projects

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Sample Projects* | The folder lists the example models that come with the viewer. Each example has a readable name. | Each chosen entry replaces the scene on screen. Saved views and share links still open the model they name. | Open the Model list in the folder. Choose an entry and wait until the loading message disappears. | Report: Onboarding checklist |
| Model | The list selects the example model to load. Models that you opened from files are listed after the examples. | The viewer replaces the current scene with the chosen one. An entry marked as needing the served app or the zip stays out of this file. | Select a model name from the list. Wait until the loading message disappears. | Report: Onboarding checklist |

## Class styles

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Class styles* | The folder holds the styles of the object classes. A style sets alpha limits, a floor, a hide flag and a colour for a class. | This folder lets you set the look of each kind of building part, such as walls or slabs. Changes show at once. | Open the Classes folder to edit a class. Use the buttons to reset, export or import all styles. | Report: Appendix C, pin sources |
| Reset to config | The button discards your edits of the class styles. The styles return to the config file and the model sidecar. | Click and every change you made to the look of parts vanishes. Each kind of part returns to the look its files give it. | Click the button to undo all class edits at once. | Report: Appendix C, pin sources |
| Export JSON | The button saves the effective class styles as the file xray.config.json. | Click and your browser saves a small file with the looks you set for each kind of part. You can send the file to other people. | Click the button to share the styles with a colleague. Put the file in the public folder to make it the default. | Report: Onboarding checklist |
| Import JSON | The button loads class styles from a JSON file. The loaded styles replace your earlier edits. | Click, pick a look file, and the parts change to match it. Your earlier changes are gone. | Click the button. Select a file. Check the result in the Classes folder. | Report: Onboarding checklist |

## Classes

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Classes* | The folder lists 1 sub folder for each class in the model. The number after a class name is its object count. | This folder lists every kind of building part in the model. Open one to restyle all parts of that kind. | Open the sub folder of a class to change its style. | Report: Appendix C, pin sources |

## Class styles/*

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Class styles/** | The folder sets the style of the class *class*. The style applies to every object of that class. | Every part of the kind *class* changes together. Open the folder to change how they fade, show or look. | Open the folder to change the class. Click Reset this class to remove your edits. | Report: Appendix D, category priority |
| alpha max | The slider sets the highest alpha of objects of the class *class*. These objects never draw above this alpha. | Move the slider left and every part of this kind looks a little faded, even when nothing blocks the view. At 1 they look normal. | Decrease the value to keep the class a little transparent at all times. Set the value to 1 for the normal look. | Report: Appendix D, category priority |
| alpha min | The slider sets the lowest alpha that the sightline test gives to objects of the class *class*. | Move the slider right and parts of this kind fade less when they block the view. Move it left and they can fade almost away. | Increase the value to protect the class from strong ghosting. Decrease the value to let the class fade more. | Report: Algorithm 2, line 9 |
| floor | The slider sets the floor of objects of the class *class*. The alpha of these objects never falls below the floor. | Move the slider right and parts of this kind stay more solid, even when they block the view. At 0 they can fade away fully. | Increase the value to keep the class visible. Set the value to 0 to remove the floor. | Report: Appendix C, pin sources |
| hidden | The switch hides all objects of the class *class*. Hidden objects are not drawn and do not block sightlines. | Turn it on and every part of this kind disappears from the picture. The things behind them show clearly. | Turn the switch on to remove a class that is in the way. | Report: Appendix C, Algorithm 7 |
| color | The colour box sets the base colour of objects of the class *class*. | Pick a shade and every part of this kind takes that shade at once. | Click the box. Pick a strong colour to find a class quickly. | Report: Rendering in Bonsai/Blender |
| Reset this class | The button removes all your edits of the class *class*. The class returns to the config and sidecar values. | Click and the changes you made to that kind of part vanish. Its sliders return to their start values. | Click the button to undo the changes of this class only. | Report: Appendix C, pin sources |

## Cinematic

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Cinematic* | The folder holds optional visual effects and camera moves. The effects do not change the classification or the alpha of any object. | This folder adds film-style looks and camera moves. None of them change which parts fade. | Open a sub folder to change an effect. Turn effects off to gain frame rate. | Report: Limitations and extensions |

## Camera fly-to

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Camera fly-to* | The folder controls the camera move that follows a new selection. | These controls decide whether the view glides toward each item you select. When off, the view stays where it is. | Turn the move on to keep the focus in view. Turn it off to move the camera by hand. | Report: Limitations and extensions |
| Fly to selection | The switch moves the camera to the focus when you select an object. The move is smooth. | On: the view glides toward each new item you pick. Off: the view stays where it is. | Turn the switch on to keep the selection in view. Turn it off to keep the camera where it is. | Report: Limitations and extensions |
| Duration (ms) | The slider sets the time of a camera fly-to in milliseconds. | Move the slider right and the glide to a new item takes longer and looks calmer. Move it left and it feels quick. | Increase the value for a slow and calm move. Decrease the value for a fast move. | Report: Limitations and extensions |
| Framing margin | The slider sets how much room a fly to the selection leaves around it. At 1 the item just fills the view. | Move the slider right and the view stops further back, with more of the surroundings around the item. | Increase the value when the camera ends up too close. Decrease the value for a tight view of the item. | Report: Limitations and extensions |
| Closest distance (m) | The slider sets the nearest the camera stops to a small item after a fly to the selection, in metres. | A small part such as a valve keeps the room around it in view instead of filling the screen. | Increase the value when small items still end up too close. Set it to 0 to let only the margin decide. | Report: Limitations and extensions |
| Fly to focus now | The button moves the camera to the focus objects at once. | Click and the view glides back to the selected item. Use it after you drift away. | Click the button after you orbit away from the focus. | Report: Limitations and extensions |
| Staggered reveal | The switch delays the fade of each occluder by its distance from the focus. The transparency spreads outward from the focus. | On: walls and slabs fade one after another, spreading outward from the selected item. Off: they all fade together. | Turn the switch on to show the ghosting as a ripple. Turn it off to ghost all occluders at the same time. | Report: Limitations and extensions |

## Scene dressing

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Scene dressing* | The folder controls the sky, the fog, the lights and the ground shadow. They improve the look and do not change the result. | These controls add a sky colour, haze and soft shading to the picture. Turn them off for plain flat colours. | Turn the dressing off to see plain colours. Reduce the fog if distant objects look washed out. | Report: Limitations and extensions |
| Sky, fog, lights | The switch adds a gradient sky, distance fog and a key and fill light. | On: a soft backdrop, thin haze and gentle shading appear. Off: the background turns plain and the shading goes flat. | Turn the switch on for a pleasant still image. Turn it off to see the plain colours. | Report: Limitations and extensions |
| Fog strength | The slider sets how strongly distance fog fades far objects into the sky. | Move the slider right and distant parts melt into a pale haze. Move it left and every part keeps its full colour. | Increase the value to push distant structure back. Decrease the value if the model looks washed out. | Report: Limitations and extensions |
| Ground shadow plane (+1 draw) | The switch adds a soft shadow plane under the model. It costs 1 extra draw call. | On: a soft dark patch appears under the building, so it looks like it rests on something. Off: it looks like it floats. | Turn the switch on to anchor the model to the ground. Turn it off to save a draw call. | Report: Appendix B, WebGL |
| Shadow strength | The slider sets the darkness of the ground shadow. | Move the slider right and the dark patch under the building gets darker. Move it left and it almost vanishes. | Increase the value for a clear shadow. Decrease the value for a faint shadow. | Report: Limitations and extensions |

## Focus bloom

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Focus bloom* | The folder controls the glow around the focus objects. Context objects never glow. | These controls add a soft glow around the item you picked. Walls and slabs never glow. | Turn the bloom on to find the focus quickly in a busy model. | Report: Limitations and extensions |
| Selective bloom | The switch adds a bloom around the focus objects only. Context objects do not glow. | On: a soft glow surrounds the item you picked, so it jumps out of a busy picture. Off: it looks plain. | Turn the switch on to find the focus in a busy view. | Report: Limitations and extensions |
| Strength | The slider sets the brightness of the bloom. | Move the slider right and the glow around the selected item gets brighter. The right end is a soft halo that keeps the colour. | Increase the value for a stronger halo. Decrease the value for a faint halo. | Report: Limitations and extensions |
| Subtle pulse | The box makes the halo around the selection breathe slowly. | The glow eases between a little over half and full strength about every 3 seconds. It draws the eye without flashing. | Tick it for a presentation or a screen left running. Clear it for a still picture. | Report: Limitations and extensions |
| Radius | The slider sets how far the bloom spreads. | Move the slider right and the glow spreads wider and softer. Move it left and it hugs the item tightly. | Increase the value for a wide, soft glow. Decrease the value for a tight glow. | Report: Limitations and extensions |

## Edge glow

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Edge glow* | The folder controls a glowing outline. The glow scope sets which objects get the outline. | These controls draw a bright line around the item you picked, and on request around the parts close to it. | Turn the glow on. Select focus for the selection only. Select near or all for more objects. | Report: Terminology, focus |
| Edge glow | The switch adds a glowing outline to the objects of the glow scope. The default scope is the focus. | On: a bright line shows around the item you picked. Off: it looks normal. | Turn the switch on to find the selection quickly in a busy model. | Report: Terminology, focus |
| glow scope | The list sets which objects glow. The value focus glows the focus. The value near adds the host and near objects. The value all glows every visible object. | Choose the first and only the item you picked gets a bright line. The middle choice adds the walls and slabs close to it. The last choice lines every part. | Select focus for a clear view. Select near to see the penetrations. Select all for a line drawing of the model. | Report: Terminology, host |
| Additive | The switch adds the glow colour to the image instead of replacing the colour below. | On: the line adds light to what lies behind it, so it shines on dark parts. Off: it looks flat and solid. | Turn the switch on for a bright glow on dark ghosts. Turn it off for a flat outline. | Report: Appendix B, WebGL |
| Occluder edges | The list adds thin lines to the objects in front of the selection. The value faint draws light lines. The value strong draws bold lines. | The walls and slabs in front keep their faint fill and gain a thin cool grey line. The line is sharp next to the selection and fades away from it. | Select faint with the edge glow for a calm picture. Select strong to count the layers in front. Select off for ghosts without lines. | Report: Terminology, host |
| Hidden outline | The list sets how the glowing outline looks where an object in front hides it. The value dashed draws a dashed line. The value dim draws a weak line. | Where a wall covers the bright line, you see dashes or a weak line instead of a full one. This is the broken line of a technical drawing. | Select dashed to show that the part lies behind a wall. Select dim for a quieter look. Select off for a full line everywhere. | Report: Terminology, focus |
| Strength | The slider sets the brightness of the edge glow. | Move the slider right and the bright line gets bolder and brighter. Move it left and it almost disappears. | Increase the value to make the outline stand out. Decrease the value for a quiet outline. | Report: Limitations and extensions |
| Subtle pulse | The box makes the bright outline breathe slowly. | The outline eases between a little over half and full strength about every 3 seconds, in step with the halo. | Tick it to draw the eye to the outline. Clear it for a still outline. | Report: Limitations and extensions |
| Colour | The colour box sets the colour of the edge glow. | Pick a shade for the bright line. A shade unlike the selected item makes it stand out. | Click the box. Pick a colour that differs from the focus colour. | Report: Limitations and extensions |

## Sweep reveal

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Sweep reveal* | The folder controls the reveal in which a sweep plane moves from the camera through the occluders. | These controls shape the quick wipe that opens a clear view when walls and slabs fade. | Turn the reveal on to show the focus with a clear start. Turn it off to ghost at once. | Report: Limitations and extensions |
| Sweep reveal | The switch starts a sweep when the ghosting changes. The sweep moves from the camera through the occluders. | On: when walls and slabs fade, a bright stripe wipes from the camera toward the selected item. Off: they fade at once. | Turn the switch on to show the focus with a clear start. Turn it off to ghost at once. | Report: Limitations and extensions |
| Mode | The list selects the reveal style. The value stagger delays each occluder. The value sweep moves a plane. The value both uses sweep and stagger. | Stagger makes parts fade one by one, spreading outward. The second choice wipes a bright stripe across the picture. Both does the two together. | Select sweep for a clean plane. Select stagger for a ripple from the focus. Select both for the full effect. | Report: Limitations and extensions |
| Duration (ms) | The slider sets the time of the sweep in milliseconds. | Move the slider right and the wipe takes longer and looks slower. Move it left and it ends in a blink. | Increase the value for a slow reveal. Decrease the value for a quick reveal. | Report: Limitations and extensions |
| Band width (m) | The slider sets the width of the bright band at the sweep plane in metres. | Move the slider right and the bright stripe gets thicker and easier to spot. Move it left and it shrinks to a thin line. | Increase the value for a wide band that is easy to see. Decrease the value for a thin line. | Report: Limitations and extensions |

## Depth-graded ghosting

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Depth-graded ghosting* | The folder controls the tint of the ghosts by depth. A ghost far in front of the focus looks cooler and darker. | These controls tint faded parts darker and bluer when they lie well in front of the selected item. | Turn the grading on to read the depth order of the ghosts. | Report: Limitations and extensions |
| Depth grading | The switch tints the ghosts by their depth in front of the focus. Far ghosts look cooler and darker. | On: faded parts that sit well in front of the selected item look darker and bluer. Off: all faded parts share one tint. | Turn the switch on to read the depth order of the ghosts. | Report: Limitations and extensions |
| Strength | The slider sets the largest mix of the cool dark tone into a ghost. | Move the slider right and the dark blue tint on faded parts gets heavier. Move it left and the tint is hard to see. | Increase the value to grade the depth strongly. Decrease the value for a subtle grade. | Report: Limitations and extensions |

## Sightlines

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Sightlines* | The folder controls the drawing of the sightlines of the focus. The viewer draws them for a short time and fades them out. | These controls draw thin lines from the selected item to the camera for a moment. The lines show what blocks the view. | Click Show sightlines to check which rays an occluder blocks. | Report: Algorithm 2, lines 2 to 5 |
| Show sightlines | The button draws the sample rays from the focus to the camera for a short time. | Click and thin lines run from the selected item to the camera, then vanish. Orange lines hit something and blue lines have a free view. | Click the button to see which occluders block the focus. Orbit first to choose the view. | Report: Algorithm 2, lines 2 to 5 |
| On selection | The switch draws the sightlines each time you select an object. | On: the thin lines appear each time you pick an item. Off: they appear only when you click the button. | Turn the switch on to inspect every selection. Turn it off for a clean view. | Report: Algorithm 2, lines 2 to 5 |
| Style | The list selects how the rays draw. The value lines draws segments. The value dots draws hit points. The value both draws lines and dots. | Choose lines for long thin strokes. Choose dots for small spots where each line meets a wall or slab. Choose both to see the two together. | Select lines to follow the paths. Select dots to see where the rays hit. | Report: Algorithm 2, lines 2 to 5 |
| Which rays | The list selects which rays draw. The value blocked draws rays that hit an occluder. The value unblocked draws the free rays. | Choose blocked to see only the lines that hit a wall or slab. Choose unblocked to see the lines with a free view. Choose all to see both. | Select blocked to find the cause of ghosting. Select unblocked to see the free view. | Report: Algorithm 2, line 7 |
| Colour by hit | The switch colours each ray by its result. Blocked rays and free rays get different colours. | On: lines that touch a wall or slab turn orange and free lines turn blue. Off: every line looks the same pale shade. | Turn the switch on to separate blocked rays from free rays at a glance. | Report: Algorithm 2, line 7 |
| Max rays | The slider sets the largest number of rays to draw. | Move the slider right and more lines show, so the picture gets busier. Move it left and only a few lines show. | Decrease the value to keep the picture clear. Increase the value to show more samples. | Report: Algorithm 2, line 1 |
| Fade (s) | The slider sets the time in seconds before the drawn rays fade out. | Move the slider right and the lines stay on screen longer. Move it left and they vanish quickly. | Increase the value to study the rays longer. Decrease the value to clear the view sooner. | Report: Limitations and extensions |

## AO + vignette (extra GPU cost)

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: AO + vignette (extra GPU cost)* | The folder controls ambient occlusion and the vignette. Both effects cost GPU time. | These controls add soft shading in corners and darker picture corners. They look richer but can make the picture update slower. | Turn the effects on for still images. Turn them off for a high frame rate. | Report: Appendix B, WebGL |
| AO (GTAO, half res) | The switch adds ambient occlusion at half resolution. It darkens creases and contact areas. | On: soft dark shading appears in corners and where parts meet, which gives the picture a richer look. Off: surfaces look flat but update faster. | Turn the switch on for still images with more depth. Turn it off for a high frame rate. | Report: Appendix B, WebGL |
| AO radius (m) | The slider sets the reach of the ambient occlusion in metres. | Move the slider right and the dark shading spreads over wider gaps. Move it left and it stays in tight corners. | Increase the value to shade larger gaps. Decrease the value to shade only tight corners. | Report: Appendix B, WebGL |
| AO intensity | The slider sets the strength of the ambient occlusion shading. | Move the slider right and the dark shading in corners gets deeper. Move it left and the shading is hard to notice. | Increase the value for dark creases. Decrease the value for a light touch. | Report: Appendix B, WebGL |
| Vignette | The switch darkens the image towards its corners. | On: the picture corners turn darker, which draws the eye to the middle. Off: the whole picture looks even. | Turn the switch on to draw the eye to the centre. Turn it off for an even image. | Report: Limitations and extensions |
| Vignette darkness | The slider sets how dark the corners become. | Move the slider right and the picture corners get very dark. Move it left and they stay light. | Increase the value for strong corners. Decrease the value for a faint effect. | Report: Limitations and extensions |

## Exploded view (picking stays unexploded)

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Exploded view (picking stays unexploded)* | The folder controls the exploded view. The view moves objects apart so that the focus shows. A click selects objects at their original positions. | These controls pull parts of the building apart. That opens a clear path to the item you want to see. | Click Explode to move the objects. Select the mode and the distances first. | Report: Limitations and extensions |
| Explode | The button moves the objects apart with an animation. The same button moves them back. | Click and parts of the building slide apart, so hidden parts come into sight. Click again and they slide back. | Select an object first. Click the button to open a path to the focus. | Report: Limitations and extensions |
| explode | The list selects which objects move. The value auto picks the selection or its occluders. The value both moves the selection and its occluders. | Choose which parts slide apart. Auto lets the program decide. The other choices move your chosen items, the parts in their way, or both. | Select occluders to clear the view of a single object. Select selection to move the selected group apart. | Report: Limitations and extensions |
| Mode | The list selects the way the objects move. The value radial moves them away from the centre. The value storeys separates the storeys. | Radial pushes parts outward from the middle like a burst. The second choice lifts each level of the building apart. The third does both. | Select radial for a classic exploded view. Select storeys to lift each storey apart. Select radial+storeys for both. | Report: Terminology, storey |
| Radial factor | The slider sets the distance of the radial move as a multiple of the distance from the centre. | Move the slider right and parts slide much further out. Move it left and the picture looks compact. | Increase the value to push the objects far apart. Decrease the value for a compact view. | Report: Limitations and extensions |
| Storey gap (m) | The slider sets the vertical gap in metres between neighbouring storeys. | Move the slider right and the levels of the building lift further apart. Move it left and they sit close together. | Increase the value to see each storey alone. Decrease the value to keep the storeys close. | Report: Terminology, storey |
| Min push (m) | The slider sets the smallest radial move in metres. An object that is near the centre moves at least this far. | Move the slider right and parts that sit very close to the middle still slide out clearly. At 0 they may barely move. | Increase the value to clear objects that sit close to the focus. Set the value to 0 to turn it off. | Report: Limitations and extensions |
| Duration (ms) | The slider sets the time of the explode move in milliseconds. | Move the slider right and the parts take longer to slide apart or back. Move it left and they snap into place. | Increase the value for a slow move. Decrease the value for a fast move. | Report: Limitations and extensions |

## Fly-through

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Fly-through* | The folder holds the playback effects of the fly-through. The keyframes live in the Views tab. | The trip itself is built in the left sidebar. These controls only add camera effects while it runs. | Open the Views tab to build the keyframes. Click Play to run it and Record to save a video. | Report: Limitations and extensions |
| Play / stop | The button starts or stops the fly-through along a smooth path through the keyframes. | Click and the camera glides along the saved views like a film. Click again and the film ends. | Click the button to play. Click it again to stop. | Report: Limitations and extensions |
| Record (webm download) | The button plays the fly-through and records it as a webm video that the browser downloads. | Click and the trip runs on its own while the viewer films it. Your browser then saves the video. | Add the keyframes first. Click the button. Wait until the download starts. | Report: Limitations and extensions |
| Depth of field (playback) | The switch adds depth of field during playback. The parts away from the focal distance blur. | On: during the trip the main item stays crisp while the rest of the picture turns soft. Off: everything stays sharp. | Turn the switch on for a film look. Turn it off for a sharp image and a high frame rate. | Report: Appendix B, WebGL |
| Aperture | The slider sets the strength of the depth of field blur. | Move the slider right and more of the picture around the main item turns soft. Move it left and more stays sharp. | Increase the value for a shallow focus. Decrease the value for a deep focus. | Report: Appendix B, WebGL |
| Motion blur (playback) | The slider sets how much of the previous frame mixes into the next frame during playback. Fast camera moves look smooth. | Move the slider right and fast camera moves leave soft trails and look smoother during the trip. At 0 every picture stays crisp. | Increase the value for recorded video. Set the value to 0 to see crisp frames. | Report: Appendix B, WebGL |
| Open the Views tab | The button opens the Views tab, where you build and edit the fly-through. | Click and the left sidebar shows the trip builder with its stops and timing. | Click the button. Find the Fly-through section. | Report: Onboarding checklist |

## Turntable

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Turntable* | The folder controls the turntable. The camera orbits the model at a constant speed. | These controls spin the picture slowly around the building so you see every side. It pauses while you use the mouse. | Turn the auto-orbit on to show the model from all sides. | Report: Limitations and extensions |
| Auto-orbit | The switch turns the camera around the model at a constant speed. It stops when you touch the view. | On: the picture spins slowly around the building so you see every side. Off: it stays where you leave it. | Turn the switch on to show the model from all sides. | Report: Limitations and extensions |
| Speed (deg/s) | The slider sets the orbit speed in degrees per second. A negative value turns the other way. | Move the slider right and the spin gets faster. Values below zero spin the other way. | Increase the value for a fast orbit. Use a negative value to reverse the direction. | Report: Limitations and extensions |

## Dolly along run

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Dolly along run* | The folder controls the dolly. The camera follows the run of the focus objects. | These controls glide the camera beside the selected pipe or duct, from one end to the other. | Select a duct or pipe run. Click Play dolly to start the move. | Report: Limitations and extensions |
| Play dolly | The button moves the camera along the run of the focus objects. The same button pauses the move. | Click and the camera glides beside the selected pipe or duct, from end to end. Click again and it holds still. | Select a duct or pipe run first. Click the button to start. Click it again to pause. | Report: Limitations and extensions |
| Speed (m/s) | The slider sets the speed of the dolly in metres per second. | Move the slider right and the camera glides faster. Move it left and you have time to study every fitting. | Increase the value for a fast move. Decrease the value to inspect fittings. | Report: Limitations and extensions |
| Height offset (m) | The slider sets the height of the camera above the run in metres. | Move the slider right and the camera rises above the pipe and looks down on it. Below zero it travels under the pipe. | Increase the value to look down on the run. Set the value to 0 to travel at the level of the run. | Report: Limitations and extensions |
| Progress | The slider shows and sets the position of the camera along the run. The value 0 is the start and the value 1 is the end. | The slider shows how much of its path the camera has covered. Drag it to slide the camera back and forth by hand. | Drag the slider to scrub along the run. The drag pauses the dolly. | Report: Limitations and extensions |

## Tour

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Tour* | The folder controls the tour. The tour selects the saved selection sets in turn. | These controls visit your saved groups one by one. The picture glides to each group and stays a few seconds. | Save 2 or more selection sets in the sidebar. Click Play tour to start. | Report: Onboarding checklist |
| Play tour | The button selects the saved selection sets in turn and flies to each. The same button stops the tour. | Click and the picture visits your saved groups one by one, staying a few seconds on each. Click again and it ends. | Save 2 or more selection sets first. Click the button to start. Click it again to stop. | Report: Onboarding checklist |
| Hold (s) | The slider sets the time in seconds that the tour stays on each selection set. | Move the slider right and the picture stays longer on each saved group. Move it left and the visits go quickly. | Increase the value to give viewers time to read the view. Decrease the value for a short tour. | Report: Onboarding checklist |
| Loop | The switch restarts the tour after the last selection set. | On: after the last saved group, the visits start again from the first. Off: they end after the last. | Turn the switch on for a continuous show. Turn it off to stop at the end. | Report: Onboarding checklist |

## Rendering

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Rendering* | The folder holds the settings of the transparency method used for the ghosts. | These controls change how overlapping see-through walls and slabs mix their colours. Cleaner mixing can make the picture slower. | Turn on order-independent transparency if overlapping ghosts show the wrong blend order. | Report: Appendix E, McGuire and Bavoil 2013 |
| order-independent ghosts | The switch draws the ghosts with weighted blended order-independent transparency. The method removes sorting errors where ghosts overlap. | On: overlapping see-through walls and slabs mix cleanly, whichever one is in front. Off: the colours at overlaps may look wrong. | Turn the switch on when overlapping ghosts show a wrong blend order. Turn it off to save GPU time. | Report: Appendix E, McGuire and Bavoil 2013 |
| depth weight | The list sets the blend weight of a ghost fragment. The value paper lets a nearer ghost count more. The value flat uses the alpha only. | Choose paper and the closer see-through part wins more of the colour. Choose flat and distant ones show through more evenly. | Select paper to follow McGuire and Bavoil 2013. Select flat if distant ghosts look too faint. | Report: Appendix E, McGuire and Bavoil 2013 |
| OIT antialiasing | The switch smooths the edges of ghosts that the transparency method draws. It uses 4 samples per pixel. | On: the outlines of see-through parts look smooth instead of jagged. Off: they may show small stair steps but the picture updates faster. | Turn the switch on for clean ghost edges. Turn it off to save GPU memory and time. | Report: Appendix B, WebGL |
| float buffers | The field shows whether the GPU supports the float colour buffers that the transparency method needs. You cannot edit it. | The text tells you whether your graphics card can mix overlapping see-through parts cleanly. If it says no, the first switch in this folder stays unavailable. | Read the field if the order-independent switch is disabled. Use a newer browser or GPU to enable it. | Report: Appendix B, WebGL |

## Export / import

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Export / import* | The folder holds the actions that save, share and restore all settings of the viewer as JSON. | These buttons save your settings to a file or bring them back. They also let you share your view with other people. | Export the settings before an experiment. Import the file later to return to the same state. | Report: Onboarding checklist |
| Export JSON | The button downloads all settings of the viewer as a JSON file. The file holds the classification, the sightlines, the styles and the effects. | Click and your browser saves a small file with all your settings. Keep it to restore this look later. | Click the button to keep a setup or to share it. Name the file after the project. | Report: Onboarding checklist |
| Copy JSON | The button copies all settings of the viewer to the clipboard as JSON text. | Click and your settings go onto the clipboard as text. Paste them into a message or a note. | Click the button. Paste the text into a message or a file. | Report: Onboarding checklist |
| Import JSON | The button loads settings from a JSON file. The viewer applies the values and reports any value it cannot use. | Click, pick a settings file, and the viewer takes on those settings. It tells you about any value it cannot use. | Click the button. Select a file that you exported before. | Report: Onboarding checklist |
| Copy share URL | The button copies a link that carries the main settings and the camera. The link opens the same view. | Click and a web link goes onto the clipboard. A friend who opens it with the same building sees your picture. | Click the button. Send the link to a colleague who uses the same model. | Report: Onboarding checklist |
| Export Python dict | The button downloads the settings as a Python dictionary. A script in Bonsai or Blender can read it. | Click and your browser saves a text file of your settings for Blender users. They can read it in a script. | Click the button when you port a setup to the Blender implementation. | Report: Rendering in Bonsai/Blender |
| Reset to defaults | The button sets all settings back to the defaults of the report. It clears your pins, hides and class edits. | Click and every slider and switch returns to its starting value. Your protected and removed parts and style changes vanish too. | Click the button to start again from a known state. Export your settings first. | Report: Parameters and defaults |

## Right sidebar

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Right sidebar* | The right sidebar holds the properties, the classification and the parameters. It folds into a narrow rail. | The side area shows the details of the picked part and the settings. A folded strip gives the picture more room. | Pick a tab. Fold the sidebar to gain view area. On a phone it opens from the bottom. | Report: Onboarding checklist |
| Collapse toggle | The button folds the right sidebar into a narrow rail and opens it again. The 3D view uses the freed width. | Click and the side area shrinks to a thin strip, so the picture gets wider. Click again and it opens. | Click the button to gain view area. Press the ] key for the same action. | Report: Onboarding checklist |
| More tabs | The button opens a list of the other tabs. The list holds Classification, Parameters and Script. | Click to open a page that is not in the row. The chosen page stays in the row until you choose another one. | Click the button. Choose a tab. Press Escape to close the list. | Report: Onboarding checklist |
| Properties tab | The tab shows the properties of the selected part: its class, name, storey, material and property sets. With an issue selected it shows the issue instead; a line above swaps them. | Click a part and the facts about it appear here. Click an issue and its fields, comments and views appear. Use the menu of a value to select all parts with the same value. | Click the tab. Select a part in the view or tree. Or pick an issue in the list or on a pin. | Report: Onboarding checklist |
| Classification tab | The tab holds the classifier. It shows the result for the selected part and has the settings and the review walk. | Click a part and see its discipline and division here. Accept the answer or change it, and walk through all answers. | Click the tab. Select 1 part. Click Accept, Change or Unsure. | Report: Limitations and extensions, classification |
| Parameters tab | The tab holds the X-ray parameters. Each folder groups the settings of a feature. | Move a slider here and the picture changes at once. Click a folder title to open or close it. | Click the tab. Open a folder and change a setting. | Report: Onboarding checklist |
| 4D tab | The tab holds the 4D mapping tool. It gives each part a location, a trade and a zone. | You can link a schedule to the model by place and by work type. The parts keep their labels in the model file. | Click the tab. Pick a value and click Selection to label the selected parts. | Report: Limitations and extensions, 4D mapping |
| Script tab | The tab holds the editor for animation scripts. A script moves the camera and changes the view in order. | Type short lines of plain English and the model moves by itself. You see the camera fly and parts fade. | Click the tab. Type a script or pick an example. Click Run. | Report: Onboarding checklist |

## Sidebar

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Sidebar* | The sidebar shows the model tree, the selection sets, the saved views and the issues. | The left side lists the parts of the building and your saved groups. Pick a part to see it light up. | Click an item to select it. Use the eye icon to hide it. | Report: Onboarding checklist |
| Collapse toggle | The button folds the sidebar into a narrow rail and opens it again. The 3D view uses the freed width. | Click and the left side shrinks to a thin strip, so the picture gets wider. Click again and it opens. | Click the button to gain view area. Press the [ key for the same action. | Report: Onboarding checklist |
| Model tab | The tab shows the model tree. The tree groups objects by storey and by class. | Click and the left side lists the parts of the building, grouped by level and kind. | Click the tab to browse the model. Open a group to see its objects. | Report: Onboarding checklist |
| Add model | The button adds IFC files to the open model. The files join the model and each file gets a row in the list. | Click and a window lets you pick more building files. They appear in the picture next to the ones you already see. | Click the button. Choose IFC files. You can also hold Shift when you drop files on the viewer. | Report: Appendix B, WebGL |
| Source visibility | The button hides or shows all objects of a source file. It does not change your own hides. | Click and every part that came from this file disappears from the picture. Click again and the parts return. | Click the button to look at the other files alone. Click it again to show the file. | Report: Appendix C, pin sources |
| Source swatch | The swatch shows the colour of the file in the colour by source file mode. A click turns that mode on or off. | Click and each file gets its own colour, so you can tell which part came from which file. Click again for the first look. | Click a swatch to colour the model by file. Click it again to see the model colours. | Report: Limitations and extensions, classification |
| Models menu | The menu holds actions for all the open files together. You can save the diary of your session or replay a saved diary. | Export saves your steps on these files, in order. Replay applies a saved diary to the files you have open. | Click the dots, then choose Export ledger or Replay ledger. | Report: Limitations and extensions, classification |
| Remove model | The button removes a source file from the open model. The viewer reads the other files again together. | Click and the parts of this file leave the picture. Your view, selection and hidden parts stay for the parts that remain. | Click the button next to a file. Add the file again to bring it back. The last file has no button. | Report: Appendix B, WebGL |
| Sets tab | The tab shows the saved selection sets of this model. | Click and the left side shows your saved groups of parts. You can reuse a group in one click. | Click the tab to save, apply, export or import selection sets. | Report: Onboarding checklist |
| Filter box | The box filters the model tree by name, GlobalId or class. The count shows the matching objects. | Type a few letters and the list shrinks to the parts that match. A small number tells you how many match. | Type part of a name to find an object. Press Escape to clear the filter. | Report: Onboarding checklist |
| Eye icon | The icon hides or shows the object or the group of its row. A hidden object is also a user hide. | Click and the part, or the whole group, disappears from the picture. Click again and it returns. | Click the icon to hide a row. Click it again to show the row. | Report: Appendix C, pin sources |
| Bucket dot | The dot shows the bucket of the object after classification. The buckets are focus, host, near and far. | The small mark tells you why a part looks the way it does. Blue means picked, red means crossed, amber means close and grey means distant. | Read the dot to see why an object ghosts. Select a duct to see the dots change. | Report: Terminology |
| Model tree | The model tree takes the arrow keys when it has focus. A ring marks the active row. | Press the arrow keys and a ring moves down the list. Press Enter and the part under the ring turns blue. | Press F6 to reach the tree. Press Up and Down to move, Right and Left to open and close, Enter to select. Type a letter to jump. | Report: Onboarding checklist |
| Expand arrow | The arrow opens or closes a group in the model tree. | Click and the group opens to show the parts inside it. Click again and it closes. | Click the arrow to show the objects of the group. | Report: Onboarding checklist |
| Set name box | The box holds the name for a new selection set. | Type a label for a new saved group here. The label shows in the list after you save. | Type a name. Press Enter to store the set. | Report: Onboarding checklist |
| Save selection | The button stores the current selection as a new set with the typed name. | Click and the viewer stores the parts you picked as a named group. The group appears in the list below. | Select the objects. Type a name. Click the button to save. | Report: Onboarding checklist |
| Export sets | The button downloads the selection sets of this model as a JSON file. | Click and your browser saves a small file with all your saved groups. Keep it as a backup or send it to a colleague. | Click the button to back up the sets or to share them. | Report: Onboarding checklist |
| Import sets | The button loads selection sets from a JSON file. A set with the same name is replaced. | Click, pick a file of saved groups, and they join your list. The new group takes the place of an old one with the same name. | Click the button. Select a file. | Report: Onboarding checklist |
| Apply set | The button replaces the selection with the objects of the set and frames them. | Click and the parts of that group become your picked items, and the picture moves to show them. | Click the button to jump to a saved view of the model. | Report: Onboarding checklist |
| Add set | The button adds the objects of the set to the current selection. | Click and the parts of that group join the items you already picked. The picked area grows. | Click the button to build a larger focus from several sets. | Report: Onboarding checklist |
| Update set | The button replaces the objects of the set with the current selection. | Click and the group now holds the parts you picked at this moment. Its old parts drop out. | Select the new objects. Click the button to overwrite the set. | Report: Onboarding checklist |
| Rename set | The button changes the name of the set. | Click, type a new label, and press Enter. The group keeps its parts and gets the new label. | Click the button. Type a new name. Press Enter. | Report: Onboarding checklist |
| Delete set | The button removes the set from the list. The objects stay in the model. | Click and the group disappears from the list. The parts stay in the building. | Click the button only when you no longer need the set. | Report: Onboarding checklist |
| Copy GlobalId | The button copies the GlobalId of the first selected object to the clipboard. | Click and the unique code of the picked part goes onto the clipboard. Paste it into another program to find the same part. | Select an object. Click the button and paste the id into your BIM tool. | Report: Onboarding checklist |
| New criteria set | The button opens an editor for a criteria set. A criteria set holds rules, and the viewer finds the matching objects. | Click and a small form opens. You describe the parts you want, such as outside walls, and the list fills itself. | Click the button. Add conditions or type a query. Click Save set. | Report: Onboarding checklist |
| Set filter box | The box shows only the selection sets whose name or query contains the typed text. | Type a few letters and the long list shrinks to the groups that match. Clear the text to see every group again. | Type part of a name. Press the Down arrow key to move into the list. Press Escape to clear the text. | Report: Onboarding checklist |
| Set menu | The button opens the actions of the set: update, rename, edit criteria, duplicate and delete. | Click and a short list of choices drops down for this saved group. Pick a choice to change or copy the group. | Click the button or press Enter. Use the arrow keys to move. Press Escape to close. | Report: Onboarding checklist |
| Criteria badge | The funnel icon marks a criteria set. The viewer finds its objects again from its query on each model load and each apply. | This group keeps itself up to date. When the building changes, the group picks up the new matching parts. | Hover the icon to read the query. Open the set menu to edit the query. | Report: Onboarding checklist |
| Re-evaluate set | The menu item runs the query of the criteria set again and stores the objects that match now. | Click and the group checks the building again. Parts that now fit join it, and parts that no longer fit leave it. | Click the item after a change to the model or to its properties. | Report: Onboarding checklist |
| Edit criteria | The menu item opens the criteria editor with the query and the name of the set. | Click and the form opens with the rules of this group. Change a rule and the count updates as you type. | Click the item. Change the conditions or the query. Click Save changes. | Report: Onboarding checklist |
| Duplicate set | The menu item adds a copy of the set below it, with the word copy after the name. | Click and a twin of this group appears under it. You can change the twin and keep the first group intact. | Click the item before you change a set, to keep the old version. | Report: Onboarding checklist |
| Criteria set name | The box holds the name of the criteria set. | Type a label here. The label shows in the list of saved groups after you save. | Type a short name that says what the rules find. | Report: Onboarding checklist |
| Match all or any | The list sets how the conditions combine. The value all needs every condition. The value any needs at least 1 condition. | Choose all and a part must meet every rule. Choose the second choice and a part needs to meet only a single rule. | Select all to narrow the result. Select any to widen it. | Report: Onboarding checklist |
| Add condition | The button adds an empty condition row to the builder. | Click and a new blank rule appears. Fill it in to narrow or widen the result. | Click the button. Pick a field, an operator and a value. | Report: Onboarding checklist |
| Condition field | The box names the attribute or the property that the condition tests. The list offers the columns of this model. | Start to type and a list suggests what the parts of this building carry, such as a fire rating. | Type part of a name. Select a column from the list. | Report: Onboarding checklist |
| Condition operator | The list sets the comparison of the condition. LIKE matches a pattern, IN matches a list and IS NULL matches a missing value. | Pick equal to keep exact matches, or a pattern choice to find names that start or end with some text. | Select = for an exact value. Select LIKE and type % as a wildcard. | Report: Onboarding checklist |
| Condition value | The box holds the value that the condition compares with. The list suggests the values found in this model, most frequent first. | Start to type and the box suggests the entries that the parts really have, the common ones at the top. | Type or select a value. Separate the items of an IN list with commas. | Report: Onboarding checklist |
| Query box | The box holds the query text in a subset of SQL. The builder rows write this text, and you can edit it directly. | Power users can type the rules by hand here. A red message points at the exact spot of a typing mistake. | Type conditions with AND, OR and NOT. Put property names in double quotes. Press Ctrl+Enter to save. | Report: Onboarding checklist |
| Preview matches | The button selects and frames the objects that match the query, without a save. | Click and the parts that fit the rules light up, so you can check them before you keep the group. | Click the button to check the result. Change the rules if needed. | Report: Onboarding checklist |
| Save criteria set | The button stores the criteria set with its name and query. The set list shows it with a funnel icon. | Click and the group joins your list. It keeps its rules, so it stays current when the building changes. | Enter a name. Fix any error. Click the button. | Report: Onboarding checklist |
| Property menu | The button opens actions for this row: select by value or by presence, copy the value, save a criteria set. | Click, or right-click the row, to pick every part with the same entry, such as all outside walls. | Click the button or right-click a row. Pick an action. | Report: Onboarding checklist |
| Views tab | The tab lists the views of this model. A view keeps the camera, the cuts, the modes and the selection. It can carry drawings. | Click and the left side lists your bookmarked camera angles with their cuts and looks. One click brings a shot back. | Click the tab to save, restore, draw on, share or reorder views. | Report: Onboarding checklist |
| View name box | The box holds the name for the next saved view. An empty box gives the names View 1, View 2 and so on. | Type a label for the next bookmark here. Leave it empty and the app numbers the bookmarks for you. | Type a name. Press Enter to save the view. | Report: Onboarding checklist |
| Save view | The button stores the current state as a new view. The view keeps the camera, the cuts, the modes, the selection and the hides. | Click and the app keeps this camera angle, the cuts and the look as a bookmark with a small picture. | Set up the camera, the cuts and the modes. Click the button or press Ctrl+Shift+S. | Report: Onboarding checklist |
| Play views | The button steps through the saved views in list order. Each view stays on screen for the dwell time. | Click and the camera glides from one bookmark to the next, like a slide show. Press Escape to stop. | Click the button to present the views. Click it again, press Escape or click the model to stop. | Report: Onboarding checklist |
| View dwell time | The list sets how long each view stays on screen while the views play. | Pick a short value for a quick tour or a long value to talk about each bookmark. | Select a number of seconds before you start to play. | Report: Onboarding checklist |
| View grid toggle | The button switches the list between 1 line per view and a grid of thumbnails. | Click and the list turns into small pictures, so you can spot a shot at a glance. Click again for the short rows. | Click the button on a phone or when the names alone do not help. | Report: Onboarding checklist |
| Export views | The button downloads the saved views of this model as a JSON file with thumbnails. | Click and your browser stores a small file with all your bookmarks. Send it to a colleague or keep it as a backup. | Click the button to back up or share the views. | Report: Onboarding checklist |
| Import views | The button adds views from a JSON file. A view with the same id replaces the older copy. | Pick a file from a colleague and their bookmarks join your list. Your own bookmarks stay. | Click the button and select a views file. | Report: Onboarding checklist |
| View filter box | The box filters the list of views by name, note or issue title. | Type a few letters and the list shrinks to the bookmarks that match. A small number tells you how many match. | Type part of a name. Press Escape to clear the box. | Report: Onboarding checklist |
| Restore view | The name restores the view. The camera moves smoothly to the stored pose and the stored state comes back. | Click and the camera glides back to the stored angle. The cuts, the look and the picked parts return too. | Click a name to go back to the view. Press Shift+PageUp or Shift+PageDown to step through the views. | Report: Onboarding checklist |
| View menu | The menu holds the commands for 1 view: update, draw, make issue, details, rename, duplicate, copy link and delete. | Click and a short list of extra commands opens for this bookmark. | Click the button. Select a command. | Report: Onboarding checklist |
| View drag handle | The handle moves a view to a new place in the list. The play order follows the list. | Grab the dots and pull the row up or down to change the order of the slide show. | Drag the handle to a new place. Press Alt+ArrowUp or Alt+ArrowDown on a row for the same move. | Report: Onboarding checklist |
| Update view | The command replaces the stored state of the view with the current state. The name stays. | Click and the bookmark takes on the camera angle and look you have now, with a fresh picture. | Adjust the camera or the cuts. Then click the command. | Report: Onboarding checklist |
| Rename view | The command changes the name of the view. | Click and you can type a new label for the bookmark. Press Enter to keep it. | Type the new name. Press Enter to accept or Escape to cancel. | Report: Onboarding checklist |
| Edit shot | The command opens a form for the shot: name, camera angles, caption, tags and the still it makes. | Click and a form opens. The camera moves as you type an angle, and Cancel puts it back. | Change azimuth, elevation, roll, distance or lens. Click Save to keep the shot. | Report: Onboarding checklist |
| Take still | The command saves a picture of the shot as a PNG or JPEG file. | Click and a form asks for the size, the format and the background. The picture downloads as a file. | Set the width and the height. Click Take still. | Report: Onboarding checklist |
| Duplicate view | The command makes a copy of the view below it. | Click and a second bookmark appears right under this one. Change the copy and keep the original. | Click the command, then update the copy. | Report: Onboarding checklist |
| Copy view link | The command copies a link that opens the viewer in this view. The link holds the view itself, not the thumbnail. | Click and a web address lands on your clipboard. A colleague who opens it sees the same camera angle and look. | Click the command. Paste the link into a chat or an email. | Report: Onboarding checklist |
| View chips | The chips filter the list. The choices are All, With drawings, On sheets and In an issue. | Click a label and the list shows only the items of that kind. The number tells how many there are. | Click a chip. Click All to see every view. | Report: Appendix J, Coordination tools |
| Draw on view | The command shows the drawing toolbar on this view. A view without drawings gets a drawing layer first. | Click and the picture comes back and a small bar of marker tools appears over it. | Click the command. Pick a tool and drag on the picture. | Report: Appendix J, Coordination tools |
| Make issue | The command makes an issue of this view, or adds the view to an issue. The issue points at the view. | Click and a form offers a new task or an existing one. The task then shows this picture. | Click the command. Choose New issue or Add to, then press Make issue. | Report: Appendix J, Coordination tools |
| Open issue of view | The command opens the issue that holds this view. | Click and the left side shows the task with its status and its comments. | Click the command. | Report: Appendix J, Coordination tools |
| View details | The command opens the detail of the view. The detail holds the note, the exports and the list of drawings. | Click and the list gives way to a page with the note, the files you can save and the marks. | Click the command. Click Views at the top to come back. | Report: Appendix J, Coordination tools |
| Fly-through section | The section holds the keyframe timeline of the Views tab. Open it to build, edit and play a camera trip. | Click the title to open or close the film tools. With the tools showing, a dashed line in the 3D scene marks the camera route. | Click the title to open the section. Add keyframes, then click Play. | Report: Onboarding checklist |
| Fly-through list | The list picks the active fly-through. A model can hold several named fly-throughs. | Pick another name and the strip below shows that trip instead. Each trip keeps its own stops and timing. | Select a name from the list. Click New to add a trip. | Report: Onboarding checklist |
| Fly-through new | The button creates an empty fly-through and makes it active. | Click and you get a blank trip with a fresh name. Your other trips stay as they are. | Click the button. Then add keyframes to the empty trip. | Report: Onboarding checklist |
| Fly-through menu | The menu holds the commands for the active fly-through: rename, duplicate, export, import and delete. | Click and a short list of extra commands opens for the current trip. | Click the button. Select a command. | Report: Onboarding checklist |
| Fly-through play | The button plays the active fly-through from the start. The camera, settings and visibility follow the keyframes. | Click and the camera glides from view to view like a film. The scene returns to its old look when the film ends. | Click the button. Press Space to pause. Press Escape to stop. | Report: Onboarding checklist |
| Fly-through pause | The button pauses the playing fly-through and resumes it. The Space key does the same. | Click and the film freezes on the current frame. Click again and it carries on. | Click the button during playback. Click it again to resume. | Report: Onboarding checklist |
| Fly-through stop | The button stops the fly-through. The camera, selection, hides and settings return to their state before the start. | Click and the film ends at once. The view looks as it did before you started the film. | Click the button or press Escape. | Report: Onboarding checklist |
| Fly-through play from | The button plays the fly-through from the selected keyframe instead of the start. | Click and the film starts at the stop you picked. Earlier stops do not show. | Click a card. Click the button. | Report: Onboarding checklist |
| Fly-through record | The button opens the settings for a video of the fly-through. The viewer then plays it picture by picture into a file. | A dialog asks for size, frame rate and kind of file. The browser then saves the video. | Add keyframes first. Click the button. Pick the settings and confirm. | Report: Onboarding checklist |
| Fly-through timeline | The bar shows the running time. Ticks mark the keyframes and a line marks the playhead. | The bar maps the whole film. Click or drag on it to jump to that moment. | Click or drag on the bar. Press ArrowLeft or ArrowRight to step by 1 s. | Report: Onboarding checklist |
| Fly-through add keyframe | The button adds the current view as a keyframe at the end. The keyframe keeps the camera, cuts, modes, selection and hides. | Click and the screen you see now becomes a new stop on the trip, with a small picture. | Set up the camera and the look. Click the button. | Report: Onboarding checklist |
| Fly-through add saved view | The list adds a saved view as a keyframe at the end of the fly-through. | Pick a bookmark and it joins the trip as the last stop. | Select a saved view from the list. | Report: Onboarding checklist |
| Fly-through from views | The button replaces the keyframes with 1 keyframe for each saved view, in list order. | Click and your bookmarks become the stops of the trip. The old stops go. | Save some views first. Click the button. | Report: Onboarding checklist |
| Fly-through from sets | The button replaces the keyframes with 1 keyframe for each selection set. Each keyframe frames its set. | Click and every saved group of parts becomes a stop. The camera looks at that group. | Save selection sets in the Sets tab first. Click the button. | Report: Onboarding checklist |
| Fly-through timing | The list chooses how the travel time is set. Constant speed follows the path length. Seconds per move gives each move the same time. | Constant speed keeps a steady pace on long and short moves. Equal seconds make every move last the same. | Select Constant speed for even motion. Select Seconds per move to set each move yourself. | Report: Onboarding checklist |
| Fly-through speed | The box sets the speed in metres per second, or the seconds per move, depending on the timing choice. | A high number makes the camera move quickly. A low number makes it drift slowly. | Type a number. Press Enter. | Report: Onboarding checklist |
| Fly-through look at selection | The switch keeps the camera pointed at the selected elements of each keyframe instead of the saved target. | On, the camera keeps its eyes on the chosen parts while it moves. Off, it follows the saved angle. | Tick the box when each keyframe selects parts that the camera must follow. | Report: Onboarding checklist |
| Fly-through loop | The switch repeats the fly-through until you stop it. | On, the film starts over by itself when it ends. Off, it stops at the last stop. | Tick the box for a show that runs on a screen. Press Escape to stop. | Report: Onboarding checklist |
| Fly-through issues and drawings | The box keeps issue pins and drawings on screen while the fly-through plays. | Off, the view stays clean of markers and sketches. On, they stay in view. | Tick the box when the pins and sketches belong in the show. | Report: Onboarding checklist |
| Fly-through keyframe card | The card shows 1 keyframe with its picture, name, travel time and hold. Click it to select it and move the camera there. | Click a picture and the camera jumps to that stop. The editor below shows its settings. | Click a card. Press Delete to remove it. Press Alt+ArrowLeft or Alt+ArrowRight to move it. | Report: Onboarding checklist |
| Fly-through keyframe handle | The handle moves a keyframe to a new place in the order. The film follows the order. | Grab the dots and drag the card left or right to change the order of the stops. | Drag the handle to a new place. Use the arrow buttons on the card for the same move. | Report: Onboarding checklist |
| Fly-through move earlier | The button moves the keyframe 1 place earlier in the order. | Click and the stop trades places with its left neighbour. | Click the button. Use it on touch screens or with the keyboard. | Report: Onboarding checklist |
| Fly-through move later | The button moves the keyframe 1 place later in the order. | Click and the stop trades places with its right neighbour. | Click the button. Use it on touch screens or with the keyboard. | Report: Onboarding checklist |
| Fly-through keyframe name | The box holds the name of the keyframe. The name shows on its card and in the timeline. | Type a label for the stop. It shows under the picture on the card. | Type a name. Press Enter. | Report: Onboarding checklist |
| Fly-through go to | The button moves the camera to the keyframe and restores its settings, hides and selection. | Click and the screen jumps to what that stop shows. | Select a card. Click the button to check the stop. | Report: Onboarding checklist |
| Fly-through update | The button replaces the keyframe with the current view. The name and the timing stay. | Click and the stop takes on what you see now, with a fresh picture. | Adjust the camera or the cuts. Click the button. | Report: Onboarding checklist |
| Fly-through insert | The button adds the current view as a new keyframe right after the selected keyframe. | Click and a new stop appears next to this card, showing your current screen. | Set up the view. Click the button. | Report: Onboarding checklist |
| Fly-through delete keyframe | The button deletes the selected keyframe. | Click and the stop vanishes from the trip. The camera path closes the gap. | Select a card. Click the button. | Report: Onboarding checklist |
| Fly-through travel | The box sets the seconds that the camera takes to arrive at the keyframe. An empty box uses the timing choice. | A big number makes the move slow and calm. Leave it empty for the automatic pace. | Type seconds to override the automatic time. Clear the box to go back. | Report: Onboarding checklist |
| Fly-through hold | The box sets the seconds that the camera stays at the keyframe before it moves on. | A bigger number gives viewers longer to look at this stop. Zero keeps the camera moving. | Type seconds. Use a caption to explain the stop. | Report: Onboarding checklist |
| Fly-through ease | The switch eases the camera in and out when the keyframe is a stop. The first, the last and any held keyframe are stops. | On, the camera slows smoothly before a pause and starts gently after it. Off, it halts and starts abruptly. | Tick the box for smooth stops. Clear it for a sharp cut. | Report: Onboarding checklist |
| Fly-through fade | The switch fades the elements that appear or disappear between the previous keyframe and this keyframe. | On, hidden parts melt into view and removed parts melt away on the way. Off, they pop in and out. | Tick the box to fade. Clear it to switch at once. | Report: Onboarding checklist |
| Fly-through fade length | The box sets the length of the fade as a percent of the travel. The fade ends on arrival. | A small number gives a quick change at the end. A large number spreads it over the whole move. | Type a number from 5 to 100. | Report: Onboarding checklist |
| Fly-through switch | The list sets when a discrete change happens in a move: at the start, middle or end. | Pick when yes-or-no changes happen on the way: at the start, the middle or the end. Smooth values keep sliding. | Select At end so a change arrives with the camera. | Report: Onboarding checklist |
| Fly-through caption title | The box holds a short title that shows over the view while the film stays on this keyframe. | The words appear in a bar at the bottom of the screen when the camera arrives. | Type a title. Leave it empty for none. | Report: Onboarding checklist |
| Fly-through caption text | The box holds the caption text that shows under the title. Captions stay in the fly-through file and nowhere else. | A line of explanation appears under the title for viewers. Share links never carry it. | Type a short note. Keep it brief. | Report: Onboarding checklist |
| Fly-through progress bar | The switch draws a thin bar at the bottom of the view during playback. It has a mark for each chapter and the time. | On, a line fills from left to right as the film runs. Off, the bottom edge stays clear. | Tick the box for a film that people watch. Clear it for a clean recording. | Report: Onboarding checklist |
| Fly-through compass | The switch draws a north arrow in the top right corner during playback. It follows the true north of the model. | On, a small dial shows which way is north as the camera turns. Off, no dial shows. | Tick the box when viewers must know the site direction. | Report: Onboarding checklist |
| Fly-through scale bar | The switch draws a length bar at the bottom left during playback. The bar spans a round number of metres at the centre of the view. | On, a short rule with a distance appears and changes as the camera moves in or out. Off, no rule shows. | Tick the box when viewers must judge sizes. | Report: Onboarding checklist |
| Fly-through label size | The box sets the text height of the element tags in pixels. The value must be from 9 to 28. | A higher value makes the tags bigger and easier to read on a phone. A lower value makes them smaller and fit more tags. | Type 16 or more for a small screen. | Report: Onboarding checklist |
| Fly-through caption position | The list sets where captions show on the view: at the bottom or at the top. | Bottom puts the text by the lower edge, like a film. Top moves it up and frees the lower part. | Choose Top when the model fills the lower part of the view. | Report: Onboarding checklist |
| Fly-through schedule date | The switch shows the date, the week and the percent complete at the top left while a 4D plan plays. The date also replaces the clock on the progress bar. | On, a panel names the day the film has reached. Off, the film shows plain video time. | Tick the box for a film that shows the building by calendar. Clear it for a clean picture. | Report: Onboarding checklist |
| Fly-through S-curve | The switch draws a small chart at the top right while a 4D plan plays. It plots planned progress and actual progress over the whole job. | On, a line rises as work completes, with a marker for the day in the film. Off, no chart shows. | Tick the box to compare the plan with the real work. Clear it when the chart crowds the view. | Report: Onboarding checklist |
| Fly-through activities | The switch lists the 5 jobs with the most parts in progress while a 4D plan plays. Each row has a colour square for its trade. | On, a short list at the top left names the work under way. Off, the list stays out of the picture. | Tick the box when viewers must know what is being built now. Clear it for a cleaner film. | Report: Onboarding checklist |
| Fly-through milestones | The switch shows a banner when the 4D plan reaches a key date. The banner stays for the hold time of the plan. | On, a title appears at the top when a big stage ends. Off, the film runs on without titles. | Tick the box for client films. Clear it when other captions say the same. | Report: Onboarding checklist |
| Fly-through legend | The switch draws a key at the bottom left while a 4D plan plays. It names the trade colours and marks critical, behind and ahead work. | On, small colour squares explain what each tint and outline means. Off, the colours stand alone. | Tick the box when viewers do not know the colours. Clear it to keep the corner free. | Report: Onboarding checklist |
| Fly-through label selection | The switch adds a tag to each selected element while the film stays on this keyframe. A keyframe needs a selection first. | On, a small box with text points at every chosen part. Off, the parts show no text. | Select the parts. Press Update. Tick the box. | Report: Onboarding checklist |
| Fly-through label fields | The box lists the facts that each tag shows, separated by commas. The names are name, class, storey, material, globalid and type. | Each fact adds a line to the tag. An empty box shows the usual three facts. | Type a property key such as Pset_WallCommon.FireRating to show that value. | Report: Onboarding checklist |
| Fly-through hover card | The switch shows the info card of the first selected element while the film stays on this keyframe. | On, an info box with a line to the part shows by itself. Off, it stays away. | Tick the box to explain a single part in detail. | Report: Onboarding checklist |
| Fly-through rename | The command changes the name of the fly-through. | Click and a box asks for a new label for the trip. | Click the command. Type a name. | Report: Onboarding checklist |
| Fly-through duplicate | The command copies the fly-through with all keyframes. | Click and a twin of the trip appears. Edit the twin and keep the original. | Click the command. Then edit the copy. | Report: Onboarding checklist |
| Fly-through export | The command downloads the fly-through as a JSON file, with captions and pictures. | Click and your browser saves a file with this trip. Send it to a colleague or keep it as a backup. | Click the command. Keep the file private if the captions are private. | Report: Onboarding checklist |
| Fly-through import | The command adds the fly-throughs of a JSON file to this model. | Pick a file and its trips join your list. Your own trips stay. | Click the command and select a file. | Report: Onboarding checklist |
| Fly-through delete | The command deletes the active fly-through and all its keyframes. | Click twice and the whole trip is gone from this model. | Click the command. Click again to confirm. | Report: Onboarding checklist |
| Delete view | The command removes the view from the list. The command asks for a second click. | Click twice and the bookmark disappears from the list for good. | Click the command 2 times to remove the view. | Report: Onboarding checklist |
| Model tree view | The button shows the usual model tree. The tree follows the storeys and the classes of the file. | The left side lists the building in the order of the file, level by level. | Click the button to see the file order. Click By classification to leave it. | Report: Limitations and extensions, classification |
| By classification view | The button shows a tree that the classifier builds. The groups come from the answers about each element. | The left side regroups the same parts by work stage, trade, place or material. Parts with no answer wait in a Not classified group. | Click the button after a run. Pick a grouping below it. | Report: Limitations and extensions, classification |
| Source tree view | The button shows the tree of the upstream model, as Revit or Navisworks has it. It appears when you drop a source tree file. | The left side lists files, levels, categories, families and types. The extra containers of the export stay out of it. | Click the button after you drop a tree file. A click on a row selects its elements. A double click frames them. | Report: Limitations and extensions, source tree |
| Group by | The button shows the order of steps that shapes the tree, as a path such as Phase, Trade, IFC class. | A panel opens with ready choices and the list of steps. The tree changes at once and your choice stays. | Click the button, or press Enter or the Down arrow on it. Press Escape to close the panel. | Report: Limitations and extensions, classification |
| Group by preset | The chips pick a ready grouping for the tree. Each grouping has up to 4 levels. | The tree reorders at once. Construction follows the job, Ownership follows who designs it, Envelope follows the weather skin. | Click a chip, or use the arrow keys. No chip is lit when you changed the levels by hand. | Report: Limitations and extensions, classification |
| Group level | Each row is a single level of the tree, from the top down. A level can be phase, discipline, trade, place, material, direction, storey or class. | The tree rearranges at that step. Parts without an answer move to a Not classified row. | Use the arrow buttons, or Alt with the Up and Down keys, to move a level. Use the cross, or Delete, to remove it. You can also drag the handle. | Report: Limitations and extensions, classification |
| Add level | The button adds a step at the bottom of the list. The menu offers the fields not used yet. | The tree gets another step. It stops at 4 steps, and the button goes away. | Click the button and pick a field. | Report: Limitations and extensions, classification |
| UniFormat mapping | The buttons load or reset the table that maps elements to UniFormat II codes. The table is a JSON file. | The Standard grouping follows your own rules instead of the shipped ones. | Click Mapping and choose a file. Click Reset to return to the shipped table. | Report: Limitations and extensions, classification |
| Review share | The amber number shows how many elements of the group need a second look, as a share of the group. | A group with a high number holds many doubtful parts. Open it to find them. | Read the number. Open the group and check its parts. | Report: Limitations and extensions, classification |
| Save as set | The small button saves the group as a criteria set. The set keeps the query of the group. | A named list of parts appears in the second tab. It finds the same parts again later. | Hover a row and click the button. Confirm the name in the editor. | Report: Limitations and extensions, classification |

## View modes

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: View modes* | The folder holds the 2 cutaway views, behind only and peelback. Both cut the context per pixel and never cut the focus. | These controls cut holes in whatever hides the selected item. You can use one cut at a time or both together. | Select an object first. Open a sub folder to change a cut. | Report: Appendix F, View modes |

## Behind only

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Behind only* | The folder controls the behind-only view. A plane across the line of sight removes or fades the context in front of the focus. | These controls take away the walls and slabs between you and the selected item. What lies past it stays solid. | Select an object. Turn the view on. Change the offset to keep more or less solid context around the focus. | Report: Appendix F, View modes |
| enabled | The switch turns the behind-only view on or off. It needs a selected object. Press the B key for the same action. | On: the walls and slabs in the way vanish or fade, so you see past them. Off: nothing is cut. | Select an object. Turn the switch on to see what lies past it. | Report: Appendix F, View modes |
| front treatment | The list sets what happens to the context in front of the cut plane. The value cut removes it. The value ghost fades it. The value cut + cap removes it and paints flat caps. | Choose cut and the blockers vanish. Choose the second and they turn faint but stay. Choose the third and solid parts look sliced open with a hatched face. | Select cut for a clean picture of the back. Select ghost to keep a faint sense of place. Select cut + cap to see solids as sections. Press Shift+B to cycle. | Report: Appendix F, View modes |
| offset (m) | The slider moves the cut plane toward the camera by this distance in metres. A negative value cuts into the focus. | Move the slider right and a thicker shell of walls and slabs stays around the selected item. Move it left and the cut gets closer, then goes inside the item. | Increase the value to keep more solid context around the focus. Decrease the value to cut closer. Use a negative value to cut into the focus. | Report: Appendix F, View modes |
| front alpha | The slider sets the alpha of the context in front of the plane for the ghost treatment. | Move the slider left and the parts in the way turn almost invisible. Move it right and they stay solid. It acts on the faint choice alone. | Increase the value to keep the blockers more visible. Decrease the value to fade them more. | Report: Appendix F, View modes |
| orientation | The list sets the direction of the cut plane. The value camera follows the view. The value locked freezes the plane. The value horizontal cuts a plan. | Choose camera and the cut turns as you orbit. Choose locked and it stays put while you orbit. Choose horizontal and it slices flat from above, like a plan drawing. | Select camera to cut along your line of sight. Select locked to freeze the plane. Select horizontal for a plan cut. | Report: Appendix F, View modes |
| apply to | The list sets which context objects the cut affects. The value all context cuts every context object. The value occluders only cuts the occluders. | Choose the first and every wall and slab in the way gets cut. Choose the second and just the parts that really block the selected item get cut. | Select all context for a clean picture. Select occluders only to keep the rest of the building intact. | Report: Appendix F, View modes |
| keep x-ray behind | The switch keeps the sightline alpha of the context behind the plane. When it is off, that context draws fully solid. | On: parts past the cut still fade where they block the view. Off: everything past the cut turns solid. | Turn the switch on to keep the x-ray look behind the plane. Turn it off to get solid structure behind the focus. | Report: Appendix F, View modes |
| cap colour | The colour picker sets the colour of the flat caps in the cut + cap treatment. | Pick a shade and the hatched faces that close the cut change to it. | Choose a colour that stands out from your model colours. | Report: Appendix F, View modes |

## Peelback

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Peelback* | The folder controls the peelback. A peel cuts a window through the context in front of the focus. The window follows the outline of the focus. | These controls cut a hole in the walls and slabs in front of the selected item. The rest of each wall stays in place. | Select an object. Turn the peelback on. Change the radius to make the window larger or smaller. | Report: Appendix F, View modes |
| enabled | The switch turns the peelback on or off. It needs a selected object. Press the P key for the same action. | On: a window opens in the walls and slabs in front of the selected item. Off: nothing is cut. | Select an object. Turn the switch on to open a window to it. | Report: Appendix F, View modes |
| radius (m) | The slider sets the radius of the peel window at the depth of the focus, in metres. | Move the slider right and the hole around the selected item grows. Move it left and the hole shrinks to a thin outline. | Increase the value to see more of the surroundings. Decrease the value to keep more of the walls. Press Alt+= or Alt+- to change it by 25 percent. | Report: Appendix F, View modes |
| slope | The slider sets how much the window radius grows for each metre between the surface and the focus. | Move the slider right and the hole widens toward you, like a cone. At 0 the hole keeps the same width. | Increase the value for a wide opening at the surface. Set the value to 0 for a straight tunnel. | Report: Appendix F, View modes |
| feather (m) | The slider sets the width of the soft edge of the window, in metres. | Move the slider right and the hole gets a soft, fading border. At 0 the border is sharp. | Increase the value for a smooth edge. Decrease the value for a crisp edge. | Report: Appendix F, View modes |
| rim band | The switch draws a band of the accent colour on the surface at the edge of the window. | On: a coloured ring marks the border of the hole. Off: the border has no mark. | Turn the switch on to find the window quickly. Turn it off for a clean look. | Report: Appendix F, View modes |
| rim colour | The colour picker sets the colour of the rim band. | Pick a shade and the ring around the hole changes to it. | Choose a colour that stands out from your model colours. | Report: Appendix F, View modes |
| cap colour | The colour picker sets the colour of the flat caps on the revealed back faces inside the window. | Pick a shade and the flat faces inside the cut change to it. | Choose a colour that stands out from your model colours. | Report: Appendix F, View modes |
| outside | The list sets how the context outside the window looks. The value x-ray keeps the x-ray result. The value solid draws it fully solid. | Choose the first and the rest of the building keeps fading around the hole. Choose solid and everything around the hole looks solid. | Select x-ray to combine the peel with the fading. Select solid to see the peel alone. | Report: Appendix F, View modes |
| apply to | The list sets which context objects the peel affects. The value all context affects every context object. The value occluders only affects the occluders. | Choose the first and every wall and slab in front gets a hole. Choose the second and just the parts that really block the selected item get one. | Select all context for a clean window. Select occluders only to keep the rest of the building intact. | Report: Appendix F, View modes |
| animate | The switch grows the window radius from 0 over 500 ms when the peel starts or when the selection changes. | On: the hole grows smoothly each time. Off: the hole appears at once. | Turn the switch on for a smooth reveal. Turn it off for screenshots. | Report: Appendix F, View modes |

## Model cleanup

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Model cleanup* | The folder finds debris in the model and hides it. The hide is reversible and the viewer does not change the model file. | These controls find stray bits, such as loose pieces and tiny parts, and tuck them out of sight. You can bring them back. | Set the rules. Click Preview matches to check them. Click Hide matches to hide them. | Report: Appendix H, Model cleanup |
| Preview matches | The button tints the matches magenta. The viewer frames them when fewer than 50 elements match. | Click and the pieces that the rules found turn pink, so you can check them before you hide them. | Set the rules first. Click the button. Use Select matches when a match hides inside a wall. | Report: Appendix H, Model cleanup |
| Hide matches | The button hides the matches and records which ids it hid. The model file does not change. | The found pieces vanish from the picture. No part gets deleted. | Click Preview matches first. Click the button to hide the matches. | Report: Appendix H, Model cleanup |
| Restore cleanup | The button shows again only the elements that the cleanup hid. Elements that you hid yourself stay hidden. | The pieces that this tool hid come back. Parts that you hid by hand stay out of sight. | Click the button to undo the hide of the matches. | Report: Appendix H, Model cleanup |
| Select matches | The button selects all matches, so that you can find them in the sidebar and frame them. | Click and the found pieces light up as your picked group, even those that sit inside walls. | Click the button when a match hides inside another object. | Report: Appendix H, Model cleanup |
| Export report | The button downloads a JSON file with the ids, GlobalIds, classes, names and reasons of the matches. | Click and a file of the found pieces, with the reason for each, lands in your downloads. | Click the button to share the list with other people. | Report: Appendix H, Model cleanup |
| Cleanup status | The read-only field shows the result of the last cleanup step. | A short text tells you how many pieces the rules found or hid. | Read the line after each step. | Report: Appendix H, Model cleanup |
| apply on load | The switch runs the cleanup rules and hides the matches each time a model loads. | On: the debris is gone as soon as a building appears. Off: you decide when to hide it. | Turn the switch on for models that always need the same clean up. | Report: Appendix H, Model cleanup |
| Save cleaned model | The button shows a summary and writes the cleaned model as a glb file. Removed elements are left out and simplified elements use their new meshes. | Click and a short list of changes appears. Then you download a lighter copy of the building. | Review the numbers. Click Save glb. Click Open the saved file to check it. | Report: Appendix H, Model cleanup |
| Save cleaned copy... | The button opens a dialog that saves a copy of the open IFC file without the elements that cleanup hid. Relations are repaired and unused geometry is swept out. | Click and a report says what goes, what stays and why. Your original file stays as it is. A wall with a door that stays, and an assembly with parts that stay, remain and get a mark. | Run cleanup and Hide matches first. Read the report. Press Save cleaned copy. The file is named like the original with .cleaned.ifc. | Report: Appendix H, Model cleanup |
| length unit | The list sets the unit of every length limit of the cleanup. The choices are mm, cm and m. The rules keep metres. | Choose mm and the sizes and gaps show in millimetres. Choose m and they show in metres. The result stays the same. | Select mm for small parts such as fasteners. Select m for distances across the site. | Report: Appendix H, Model cleanup |

## Floating

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Floating* | The folder holds the rule for floating elements. A floating element does not touch the main structure and is smaller than the limit. | This rule finds small pieces that hang in the air away from the rest of the building. | Turn the rule on. Choose how to measure size. Set the limit. Click Preview matches. | Report: Appendix H, Model cleanup |
| enabled | The switch turns the floating rule on or off. | On: small loose pieces count as debris. Off: this rule finds nothing. | Turn the switch on to find pieces that hang away from the building. | Report: Appendix H, Model cleanup |
| size metric | The list sets how the rule measures size. The choices are largest dimension, bounds volume, mesh volume and triangle count. | Each choice changes what small means. Length judges the longest side. Volume judges the space a part fills. Triangle count judges the detail. | Select largest dimension for most models. Select a volume for thin, long parts. Select triangle count for mesh detail. | Report: Appendix H, Model cleanup |
| threshold | The slider sets the size limit of the floating rule. A part below the limit matches. The unit follows the size metric and the length unit. | Move the slider right and bigger loose pieces count as debris. Move it left and only the tiny ones count. | Increase the value to catch larger pieces. Decrease the value to keep more of the model. | Report: Appendix H, Model cleanup |
| mode | The list sets what the rule matches. The value single elements matches elements with no contact. The value small clusters matches whole small groups. | Choose the first and only pieces that touch nothing match. Choose clusters and whole small groups of touching pieces match. | Select single elements for lone pieces. Select small clusters for small groups of pieces. | Report: Appendix H, Model cleanup |
| contact tolerance (m) | The slider sets the largest gap at which 2 elements still count as touching. The length unit list sets the unit. | Move the slider right and pieces with a small gap between them count as joined. At 0 they must touch exactly. | Increase the value if the model has small gaps between parts. Decrease the value for exact contact. | Report: Appendix H, Model cleanup |
| precise contacts | The switch checks the real mesh distance and not only the bounding boxes of 2 elements. | On: a part that sits close to a curved wall counts as loose if it does not truly touch it. Off: the box around the wall counts as touching. | Turn the switch on if curved or diagonal parts hide debris. Turn it off for speed. | Report: Appendix H, Model cleanup |

## Tiny

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Tiny* | The folder holds the rule for tiny elements. An element is tiny when its largest side is below the limit. | This rule finds very small parts, such as screws or specks, that you can hardly see. | Turn the rule on. Set the largest side. Pick mm, cm or m in the length unit list. | Report: Appendix H, Model cleanup |
| enabled | The switch turns the tiny rule on or off. | On: very small parts count as debris. Off: this rule finds nothing. | Turn the switch on to find specks and small fasteners. | Report: Appendix H, Model cleanup |
| max size (m) | The slider sets the largest side that a tiny element may have. The length unit list sets the unit. | Move the slider right and bigger bits count as debris. Move it left and only specks count. | Increase the value to match more small parts. The default is 0.05 m, which is 50 mm. | Report: Appendix H, Model cleanup |

## Distant strays

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Distant strays* | The folder holds the rule for distant strays. A stray lies much further from the model centre than the rest of the model. | This rule finds objects that sit way off from the building, such as markers left at the wrong place. | Turn the rule on. Increase the factor or the min gap if the rule matches too many objects. | Report: Appendix H, Model cleanup |
| enabled | The switch turns the distant strays rule on or off. | On: objects that sit way off from the building count as debris. Off: this rule finds nothing. | Turn the switch on to find markers and objects at the origin. | Report: Appendix H, Model cleanup |
| distance factor | The slider sets the factor k. A bounds centre further than k times the robust radius from the median centre matches. | Move the slider right and an object must sit much further out to count as lost. Move it left and more objects count. | Increase the value to match fewer objects. The default is 6. | Report: Appendix H, Model cleanup |
| min gap (m) | The field sets the smallest distance between a stray and the box of the main model. The value 0 turns the limit off. | Raise the value and only objects well outside the building count as lost. At 0 the factor alone decides. | Set the value to a distance that you trust, such as 50 m. Keep 0 to use the factor only. | Report: Appendix H, Model cleanup |
| max size (m) | The field sets the largest side that a stray may have. A larger object never matches. The value 0 accepts any object. | Set a small value and only little markers out on their own count as lost. At 0 big lost parts count too. | Set the value to keep large misplaced parts, such as a site model, out of the matches. | Report: Appendix H, Model cleanup |

## Duplicates

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Duplicates* | The folder holds the rule for duplicate elements. Duplicates have the same class, the same triangle count and the same bounds. | This rule finds copies that lie on top of each other and flicker when you look at them. | Turn the rule on to hide the extra copies. Check the preview before you hide. | Report: Appendix H, Model cleanup |
| enabled | The switch turns the duplicate rule on or off. The lowest id stays and the others match. | On: extra copies on the same spot count as debris, and the first copy stays. Off: this rule finds nothing. | Turn the switch on to remove flicker from copies that lie on top of each other. | Report: Appendix H, Model cleanup |

## Degenerate

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Degenerate* | The folder holds the rule for degenerate elements. A degenerate element has no triangles, a broken bound or a class that is not physical. | This rule finds empty or broken parts that draw nothing useful, plus labels and grid lines that slipped in. | Turn the rule on. Keep it on for most models. | Report: Appendix H, Model cleanup |
| enabled | The switch turns the degenerate rule on or off. | On: empty or broken parts count as debris. Off: this rule finds nothing. | Turn the switch on to find parts that draw nothing useful. | Report: Appendix H, Model cleanup |

## Model cleanup/Classes

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Model cleanup/Classes* | The folder holds quick switches for whole groups of classes. Each switch matches every element of the listed classes. | These switches remove whole kinds of parts at once, such as furniture or screws. | Turn a switch on to match that group. Click Preview matches to check the result. | Report: Appendix H, Model cleanup |
| proxies | The switch matches every IfcBuildingElementProxy element. | On: generic parts with no clear kind count as debris. Off: they stay. | Turn the switch on if the model holds many unnamed generic parts. | Report: Appendix H, Model cleanup |
| furniture | The switch matches every IfcFurnishingElement, IfcFurniture and IfcSystemFurnitureElement element. | On: tables, chairs and other room fittings count as debris. Off: they stay. | Turn the switch on to remove furniture from a services review. | Report: Appendix H, Model cleanup |
| accessories and fasteners | The switch matches every IfcDiscreteAccessory, IfcFastener and IfcMechanicalFastener element. | On: small bolts, clips and fittings count as debris. Off: they stay. | Turn the switch on to remove small hardware from the picture. | Report: Appendix H, Model cleanup |

## Hover info

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Hover info* | The folder controls the info card that follows the pointer. The card names the element and lists some of its properties. | These controls decide when a small card with facts appears next to the mouse, and what it tells you. | Rest the pointer on an element. Hold Alt to freeze the card. Press the I key to switch the card on or off. | Report: Appendix L, Hover info and properties |
| show on hover | The switch turns the hover card on or off. Press the I key for the same action. | On: a small card with facts appears when the mouse rests on a part. Off: no card appears. | Turn the switch off if the card gets in your way. | Report: Appendix L, Hover info and properties |
| delay (ms) | The slider sets the rest time in milliseconds before the card appears. | Move the slider right and you wait longer for the card. At 0 it appears at once. | Increase the value if the card appears too often. The default is 350 ms. | Report: Appendix L, Hover info and properties |
| max rows | The slider sets the number of property rows on the card, from 0 to 24. | Move the slider right and the card lists more facts. At 0 it shows the name only. | Increase the value to read more facts. Decrease the value for a small card. | Report: Appendix L, Hover info and properties |
| show x-ray state | The switch adds a footer line with the bucket and the alpha of the element. The line shows only while x-ray is on. | On: the card also tells you how much the part fades and why. Off: the card leaves that line out. | Turn the switch on to learn why a part looks faded. | Report: Appendix L, Hover info and properties |
| highlight | The switch outlines the hovered element while the card shows. | On: the part under the mouse gets a bright outline. Off: it looks as usual. | Turn the switch on to see which part the card describes. | Report: Appendix L, Hover info and properties |
| property filter | The text box lists patterns, in priority order, that choose the rows of the card. Patterns match the whole key and ignore case. The default list covers object type, external flag, load bearing, fire rating and reference. It also covers length, width, height and net volume in quantity sets. The set name must start with Qto or end with Quantities. | Type the names of the facts that you care about and the card shows those first. A star stands for any text. | Separate patterns with commas. Use * for any run of characters. If no pattern matches an element, the card shows its first rows. | Report: Appendix L, Hover info and properties |
| all properties in sidebar | The switch lists every property of the first selected element in the sidebar, and not only the filtered ones. | On: the side list shows all the facts of the picked part. Off: it shows the short list. | Turn the switch on to read every fact. Turn it off to read the short list. | Report: Appendix L, Hover info and properties |

## Presets

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Presets* | The folder holds the preset controls. A preset is a named look that sets many settings in 1 step. | These controls switch the whole picture to a ready-made look with one click. You can also save your own looks. | Choose a name. Click Apply preset. Press a key from 1 to 9 for the same action. | Report: Appendix I, Presets and keyboard |
| preset | The list selects the preset to apply. The built-in presets come first and your own presets follow. | Pick a name from the list. The picture stays the same until you click the Apply button. | Select a name. Click Apply preset. | Report: Appendix I, Presets and keyboard |
| Apply preset | The button applies the chosen preset. The model, the selection and the camera stay as they are. | Click and many settings jump to the chosen look in one step. The building and your camera stay put. | Select a preset first. Click the button. Press a key from 1 to 9 for the first 9 presets. | Report: Appendix I, Presets and keyboard |
| Save current as preset | The button opens the Presets tool with a form. The form stores the current settings under a name. | Click and a form lets you name the picture that you set up. You can return to it with one click. | Set up the picture. Click the button. Type a name. Tick the sections to store. | Report: Appendix I, Presets and keyboard |
| Export presets | The button downloads your own presets as a JSON file. The built-in presets are not in the file. | Click and your saved looks go into a file that you can keep or send to a colleague. | Save at least 1 preset first. Click the button. | Report: Appendix I, Presets and keyboard |
| Import presets | The button adds presets from a JSON file. Imported presets always become your own presets. | Click and pick a file of looks. They join your list. | Click the button. Choose a file from a colleague. Read the status line for problems. | Report: Appendix I, Presets and keyboard |
| Preset status | The read-only field names the active preset, or the settings that a preset skipped. | A short text tells you which look is on now. It also lists parts that did not apply. | Read the line after you apply a preset. | Report: Appendix I, Presets and keyboard |

## Layout

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Layout* | The folder holds the setting that decides how many tools the page shows at the start. | This setting keeps the first screen short or shows every tool at once. The picture itself does not change. | Open the folder. Use the switch to show the short list or the full list. | Report: Appendix I, Presets and keyboard |
| Show all tools | The switch shows every tool, every right tab and the full set of cutting controls. The setting is ui.showAllTools. | Off: a short list of functions is on the left edge and the rest wait behind a menu. On: the full list is there. | Turn the switch on to get the full list back. Use the search box and type show all. | Report: Appendix I, Presets and keyboard |

## Top bar

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Top bar* | The folder holds the setting of the thin strip at the top of the view. The strip holds 5 mode buttons and the search box. | This setting shows or hides the thin strip above the picture. The picture itself does not change. | Open the folder. Use the switch to show or hide the strip. | Report: Appendix I, Presets and keyboard |
| Show top bar | The switch shows or hides the top bar. The setting is topBar.visible in the parameter document. | On: a thin strip with the mode buttons and the search box sits above the picture. Off: the picture uses the full height. | Turn the switch off for a clean picture. Press Shift+T for the same action. | Report: Appendix I, Presets and keyboard |
| Export | The button opens the Export menu. The menu lists every export of the viewer in groups. | A list drops down below the button. Each line names one file or picture you can save and says what it holds. | Click the button. Choose a line. Press Shift+E for the same action. A grey line says why it cannot run now. | Report: Appendix I, Presets and keyboard |
| Add to selection | The button turns Add mode on or off. In Add mode a click picks or drops an element. | On: each click on a part flips that part and keeps the parts you already picked. A click on empty space changes nothing. Off: a click picks only the part you click. | Click the button. Click the parts you want. Press Shift+A for the same action. Press Esc to leave the mode. | Report: Appendix I, Presets and keyboard |
| Solid | The button applies the Solid preset. Every element is drawn opaque. X-ray, view modes, imaging, glow and auto orbit turn off. Section cuts and clearance stay. | The whole model shows with no see-through parts, except real glass. A cut you made stays cut. | Click the button. Press Shift+0 for the same action. A second click does nothing. | Report: Purpose |
| Ghost | The button applies the Coordination preset. This is the classic X-ray view. The objects that block the selection fade. | The walls and slabs in front of the selected item turn see-through. The selected item stays solid and clear. | Select an object. Click the button. Click it again to switch to Solid. Press Shift+1 for the same action. | Report: Purpose |
| Radiograph | The button applies the Radiograph preset. The picture looks like a medical X-ray image of the model. | The picture turns dark with blue and white tones. Dense parts glow and thin parts fade. The selected item shines like a bone. | Select an object. Click the button. Click it again to switch to Solid. Press Shift+2 for the same action. | Report: Appendix G, Imaging and sectioning |
| Glow | The button applies the Focus glow preset. It turns on the bloom and the edge glow for the focus. | The selected item gets a soft halo and a bright outline. You find it fast, even in a large model. | Select an object. Click the button. Click it again to switch to Solid. Press Shift+3 for the same action. | Report: Terminology, focus |
| Cutaway | The button applies the Peel only preset. It cuts a window through the objects that block the view of the selection. | A round hole opens in the walls and the roof in front of the selected item. The rest of the building stays solid. | Select an object. Click the button. Click it again to switch to Solid. Press Shift+4 for the same action. | Report: Appendix F, View modes |
| See-through | The button applies the See-through preset. It draws the outer walls, with their windows and doors, as pale ghosts. | The walls turn pale and grey, and the rooms behind them show. The inner parts stay solid. A strip below the buttons sets what to fade and how much. | Click the button. Pick what to fade and drag the sliders. Click the button again to switch to Solid. Press Shift+5 for the same action. | Report: Appendix F, View modes |

## Penetrations

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Penetrations* | The folder controls the penetration schedule. A penetration is a place where an MEP element passes through a structural host. | These controls list where pipes and ducts go through slabs and walls, and tell you if a cut-out is ready. | Click Analyse penetrations. Choose the scope. Click Export penetrations CSV to save the list. | Report: Appendix J, Coordination tools |
| Analyse penetrations | The button runs the analysis. It finds where MEP elements cross structural hosts and sets the opening status of each crossing. | Click and the viewer builds a list of places where pipes and ducts go through slabs and walls. Round dots mark them on the model. | Click the button after you change the scope or the model. Open the Penetrations tool to read the list. | Report: Appendix J, Coordination tools |
| Export penetrations CSV | The button downloads the filtered rows as a CSV file. | Click and the list that you see goes into a spreadsheet file. | Click Analyse penetrations first. Filter the rows in the drawer. Click the button. | Report: Appendix J, Coordination tools |
| scope | The list sets which MEP elements the analysis tests. The value focus classes tests all MEP elements. The value focus only tests the focus set. | Choose the first and every pipe and duct in the building gets checked. Choose the second and only the picked run gets checked. | Select focus classes for a full schedule. Select focus only to check a single run. | Report: Appendix J, Coordination tools |
| markers | The switch draws a coloured marker at each listed crossing. | On: coloured dots sit on the building at each crossing. Off: the dots disappear. | Turn the switch off if the dots hide your view. | Report: Appendix J, Coordination tools |
| Penetration status | The read-only field shows the counts by opening status and the time of the analysis. | A short text counts the crossings with a cut-out, without one and not known. | Read the line after each analysis. | Report: Appendix J, Coordination tools |

## Measure

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Measure* | The folder controls the measure tool. The tool shows the distance between 2 points or between 2 elements. | These controls let you click on the building and read a length in metres or millimetres. | Open the Measure tool in the action panel. Click 2 points on the model. | Report: Appendix J, Coordination tools |
| mode | The list sets what the tool measures. The value point to point measures between 2 surface points. The value element to element measures the shortest gap between 2 elements. | Choose the first and you click 2 spots on surfaces. Choose the second and you click 2 parts to read their closest gap. | Select point to point for a length. Select element to element for a gap between 2 parts. | Report: Appendix J, Coordination tools |
| units | The list sets the unit of the labels. The value m shows metres with 3 decimals. The value mm shows whole millimetres. | Choose metres and a length reads like 2.345. Choose millimetres and it reads like 2345. | Select mm for detail work. Select m for room sizes. | Report: Appendix J, Coordination tools |
| snap to vertices | The switch moves a click to the nearest vertex of the hit triangle when the vertex lies within 12 px. | On: your click jumps to the closest corner of the surface if one lies close. Off: the click lands exactly where you point. | Turn the switch on to measure from corner to corner. Turn it off to measure at any spot. | Report: Appendix J, Coordination tools |
| Clear measurements | The button deletes all dimension lines from the model. | Click and every dimension line disappears from the model. | Export the measurements first if you need them. Click the button to start again. | Report: Appendix J, Coordination tools |

## Clearance

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Clearance* | The folder controls the clearance colouring. The colouring shows the clearance of each context element to the focus. | These controls paint walls and slabs red, amber or blue by how close they sit to the selected item. | Select an object. Turn the colouring on. Set the limits for tight and ok. | Report: Appendix J, Coordination tools |
| enabled | The switch turns the clearance colouring on or off. The colouring needs a selected object. | On: walls and slabs turn red, amber or blue by how close they sit to the selected item. Off: the normal colours return. | Select an object. Turn the switch on. Read the legend at the bottom right. | Report: Appendix J, Coordination tools |
| tight (m) | The slider sets the distance in metres below which a context element counts as tight. | Move the slider right and more parts count as too close and show amber. Move it left and fewer do. | Increase the value to find narrow gaps early. The default is 0.05 m. | Report: Appendix J, Coordination tools |
| max range (m) | The slider sets the range in metres up to which the colouring reaches. Elements beyond the range keep their colour. | Move the slider right and parts that sit further away get a colour too. Move it left and only close parts get one. | Decrease the value to speed up the check. The default is 0.5 m. | Report: Appendix J, Coordination tools |
| Clearance status | The read-only field shows the number of elements in each band and the compute time. | A short text counts the red, amber and blue parts and says how long the check took. | Read the line after each change. | Report: Appendix J, Coordination tools |

## Issues

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Issues* | The folder controls issues and their BCF files. An issue stores a title, comments and the views that show it. | These controls read, write and share notes with other people in the project team. | Click Open BCF to read a file. Click New issue to note a new issue. | Report: Appendix J, Coordination tools |
| Open BCF | The button opens a file picker for a BCF file. You can also drop a file on the page. | Click and pick a file of notes from your computer. Its notes appear in the list. | Click the button. Choose a .bcf or .bcfzip file. | Report: Appendix J, Coordination tools |
| New issue | The button asks for a title and details. It then stores an issue with a snapshot and a view of the current camera. | Click and fill in a short form. The app saves a note that remembers what you see now. | Frame the issue in the picture. Click the button. Fill in the form. | Report: Appendix J, Coordination tools |
| Export BCF 2.1 | The button downloads every issue as a BCF 2.1 file. | Click and all notes go into one file that most programs can read. | Select this version for the widest support. | Report: Appendix J, Coordination tools |
| Export BCF 3.0 | The button downloads every issue as a BCF 3.0 file. | Click and all notes go into one file in the newer layout. | Select this version when all partners read BCF 3.0. | Report: Appendix J, Coordination tools |
| Clear viewpoint | The button undoes what the viewpoint changed. It shows the elements that BCF hid and removes its colours and clip planes. | Click and the parts that a note hid come back with their normal colours and no cuts. Your camera stays. | Click the button after you review an issue. | Report: Appendix J, Coordination tools |
| BCF status | The read-only field shows what the last BCF step did, such as what applied and what it skipped. | A short text tells you what the last step did and what it had to skip. | Read the line after you apply a viewpoint. | Report: Appendix J, Coordination tools |

## Drawings

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Drawings* | The folder controls the drawings on views. A view with drawings holds clouds, notes, highlights and shapes. | These controls save a view, open a shared file and write a PDF for your team. | Click Draw on this view in the Views tab. Pick a tool to draw. | Report: Appendix J, Coordination tools |
| New drawings from view | The button saves the current view as a view with drawings. | Click and the camera, cuts and look go into storage. You can add marks at once. | Frame the view. Click the button. | Report: Appendix J, Coordination tools |
| Open drawings file | The button opens a file picker for a drawings PDF or JSON file. You can also drop a file on the page. | Click and the picture and the notes of the shared document come back. | Click the button. Choose the file. | Report: Appendix J, Coordination tools |
| Export drawings PDF | The button downloads a PDF of all views with drawings. The PDF shows the clean view, the view with drawings and a table of comments. | Click and you get a page file to print or to send. It also carries the data to restore the notes. | Click the button after you finish the drawings. | Report: Appendix J, Coordination tools |
| Export drawings JSON | The button downloads all views with drawings as a JSON file. | Click and you get a small file. Drop it on the viewer to restore the view and the notes. | Click the button. Send the file with the model name. | Report: Appendix J, Coordination tools |
| Drawings page size | The list sets the page size of the PDF. Both sizes are landscape. | The choice changes the paper of the next PDF. | Select A4 or Letter. | Report: Appendix J, Coordination tools |
| View-locked drawings in 3D | The list sets how a drawing that is not attached to the model shows in 3D. It has 3 choices: near view and pin, pin only, hidden. | A shape that only fits the angle where you made it shows in full there. Away from that angle it fades and leaves a small flag. | Select near view and pin. Select pin only to see pins at all times. Select hidden to hide them. | Report: Appendix J, Coordination tools |
| Drawings status | The read-only field shows the last message of the drawing tools. | A short text tells you what the tool did or why it did not. | Read the line after each action. | Report: Appendix J, Coordination tools |
| Drawings PDF resolution (dpi) | The list sets the picture quality of the PDF in dots per inch. Screen uses the pixels of your window. | A higher number gives sharper pages and a bigger file. | Select 200 for most prints. Select 300 for fine detail. | Report: Appendix J, Coordination tools |

## Sidebar/Issues tab

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Sidebar/Issues tab* | The tab lists the issues of this model. An issue points at the views that show the problem. | Click and the left side shows what your team must fix, with the pictures that show where. | Click the tab. Click an issue to open it and bring its view back. | Report: Appendix J, Coordination tools |

## Issues panel

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Issues panel* | The panel holds the issue list and the detail of the chosen issue. The detail lists the views of the issue. | This column shows what is wrong, who owns it and where it sits. | Search, filter, or open a group. Click an issue to show its pin. Double click it, or press Enter, to read it. | Report: Appendix J, Coordination tools |

## Issues panel/Tree

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Issues panel/Tree* | The list is a tree, like the model tree. Groups follow the Group by levels, Level then Type by default. Each group shows a count and an eye for its pins. | You find the work of one place or one kind without scrolling the rest. Close a group and its rows leave the list. | Use the arrow keys, Home and End. Space opens or closes a group. Ctrl or Shift click picks several issues. Right-click for the row menu. | Report: Appendix J, Coordination tools |

## Issues panel/Agent proposals

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Issues panel/Agent proposals* | The segment lists issues the agent suggested. They stay outside the project until you accept them. | Suggestions stay out of your exported files and your task list until you say yes. | Click a row to see its view. Click Accept to keep it as a Draft, or Discard to drop it. | Report: Appendix J, Coordination tools |

## Right sidebar/Issue details

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Right sidebar/Issue details* | The Properties tab holds the details of the chosen issue. The list on the left stays open for you to move between issues. | You read and edit one problem report beside the list, which stays in view on the other side. | Click an issue in the list, on the plan or in the 3D view to show it here. Click Show element in the line above to see the selected part instead. | Report: Appendix J, Coordination tools |

## Tool strip/Plan & split

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Tool strip/Plan & split* | The button opens the plan of the issue pins as seen from above. You can put the plan beside the 3D view. | Click and a small panel offers the map alone, the map beside the 3D view, or closing the map. | Click the button. Pick Plan only or Split with 3D. | Report: Appendix J, Coordination tools |

## Plan & split drawer

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Plan & split drawer* | The panel opens or closes the plan of the issue pins. It also splits the view into plan and 3D. | The map covers the picture or sits beside it. Markers show in both views. | Click Plan only or Split with 3D. Click Close the plan to go back to the 3D view. | Report: Appendix J, Coordination tools |

## Plan & split drawer/Plan only

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Plan & split drawer/Plan only* | The button opens the overhead view of the issue pins over the 3D view. | A flat map of the site covers the picture. Numbered markers show where the problems are. | Click the button. Drag to move the map. Use the wheel to zoom. | Report: Appendix J, Coordination tools |

## Plan & split drawer/Split with 3D

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Plan & split drawer/Split with 3D* | The button puts the overhead view beside the live 3D view. Both views show the same issue pins. | The screen shows a flat map on one side and the model on the other. A click on a marker shows it in both. | Click the button. Drag the divider to change the share of each view. | Report: Appendix J, Coordination tools |

## Plan & split drawer/Close the plan

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Plan & split drawer/Close the plan* | The button closes the overhead view and the divided screen. | The flat map goes away and the model fills the picture again. | Click the button. | Report: Appendix J, Coordination tools |

## Issues panel/Phone sheet

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Issues panel/Phone sheet* | On a small screen the list and the detail rise from the bottom edge of the view. | The list leaves the top of the picture free. It steps aside while you draw. | Tap the cross to close the sheet. Tap Issues in the status bar to open it again. | Report: Appendix J, Coordination tools |

## Drawing toolbar

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Drawing toolbar* | The bar floats over the view while you draw on it. It holds the tools, the colours, the line weights and Done. | This bar lets you mark a view with clouds, arrows, text and pen lines. It goes away when you press Done. | Pick a tool. Drag on the view. Press Done when the drawing is ready. | Report: Appendix J, Coordination tools |

## Issues panel/Clear everything

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Issues panel/Clear everything* | The button deletes the drawings and the issues of the open model, and the copy this browser keeps. Saved views and sheet drawings stay. | Click twice and your marks and your team tasks for this building are gone for good. Other buildings keep theirs. | Click the button. Click again within 8 seconds to confirm. | Report: Appendix J, Coordination tools |

## Sheet view

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Sheet view* | The area shows 1 page of a PDF drawing in place of the 3D picture. The model stays loaded under it. | This area shows the paper drawing, so that you can mark it for your team. | Drag to move the page. Scroll or pinch to zoom. Press Back to model to return. | Report: Appendix J, Coordination tools |

## Sheet view/Back to model

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Sheet view/Back to model* | The button closes the page and shows the 3D model again. | Click and the paper drawing goes away. The building picture returns as you left it. | Click the button. | Report: Appendix J, Coordination tools |

## Sheet view/Fit

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Sheet view/Fit* | The button scales the page so that the whole page shows in the window. | Click and the whole drawing shows at once, centred in the area. | Click the button after you zoom in too far. | Report: Appendix J, Coordination tools |

## Sheet view/Drawings

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Sheet view/Drawings* | The list picks the drawings that you edit. Read-only drawings cannot change. | Pick one and your marks go into it. Pick the last choice to start a new one. | Pick drawings from the list. | Report: Appendix J, Coordination tools |

## Sheet view/Draw

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Sheet view/Draw* | The button shows the drawing tools and lets you draw on the page. | Click and a bar of tools appears. Your marks stay when the bar goes. | Click the button. Pick a tool. Drag on the page. | Report: Appendix J, Coordination tools |

## Sheet view/Raise as issue

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Sheet view/Raise as issue* | The button makes an issue of the view you draw on. The issue gets a snapshot of the sheet region and the PDF. When the view already has an issue, the button opens that issue. | Click and your marks on the drawing go to your team as a task that they can follow. | Pick drawings from the list. Click the button. | Report: Appendix J, Coordination tools |

## Sheet view/Drawing toolbar

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Sheet view/Drawing toolbar* | The bar holds the tools, the colours and the line weights for the page. It has no tool that needs the 3D model. | Mark the page with clouds, arrows and text. The bar goes away when you press Done. | Pick a tool. Drag on the page. Press Done to finish. | Report: Appendix J, Coordination tools |

## Sheet view/Place in model

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Sheet view/Place in model* | The button opens a view with the sheet on the left and the plan of a storey on the right. You pick 2 points on the sheet and the same 2 in the model. | The drawing gets its spot in the building. Your marks then stick to the walls under them. | Click the button. Choose the storey. Click point A on the sheet, then A in the model, then B and B. Click Accept. | Report: Appendix J, Coordination tools |

## Sheet view/Model overlay

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Sheet view/Model overlay* | The toggle draws the model as thin lines over the sheet. The lines are the plan cut about 1.2 m above the storey. | You see the walls of the building on top of the drawing. If they match the drawing, the fit is right. | Click the toggle. Move the slider to fade the lines. A misfit number shows when you pick 3 or more points. | Report: Appendix J, Coordination tools |

## Sheet view/Overlay opacity

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Sheet view/Overlay opacity* | The slider sets how strong the model lines look over the sheet. | Slide left and the lines fade, so the drawing shows through. Slide right and they get stronger. | Move the slider. | Report: Appendix J, Coordination tools |

## Place in model

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Place in model* | The view fits a sheet to the model. The left side shows the sheet. The right side shows the plan of the chosen storey. A phone shows the 2 sides in turn. | The fit shows at once as the building lines over the drawing. Accept keeps it. Redo starts the points again. Cancel changes nothing. | Choose the storey. Click point A on the sheet and the same point in the model, then B. A third point gives a better fit. Or type the drawing scale and give the rotation. | Report: Appendix J, Coordination tools |

## Sheets/3D opacity

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Sheets/3D opacity* | The slider sets how see-through the placed sheets look in the 3D view. | Slide left and the drawing fades, so the building shows through. Slide right and the drawing gets stronger. | Move the slider after you turn on Show in 3D for a sheet. | Report: Appendix J, Coordination tools |

## Issues panel/View switch

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Issues panel/View switch* | The control shows a view in 3D, in plan or in section. It appears when a drawing sits on a part of the model. | Click Plan and the picture turns to a cut from above. Click Section for a cut from the side. Click 3D to go back. | Click 3D, Plan or Section. Your own cut returns when you click 3D. | Report: Appendix J, Coordination tools |

## Issues panel/Export report

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Issues panel/Export report* | The block makes a PDF or a CSV file of the issues in the list. The list follows the chips and the search. | The PDF opens with the counts, then gives each item its own page. The CSV has one row for each item. | Open the block. Pick the page size. Click PDF report or CSV. | Report: Appendix J, Coordination tools |

## Issues panel/Raise issues from results

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Issues panel/Raise issues from results* | The block turns each result of the check into an issue. Each issue frames both elements and holds drawings tied to them. | A second run adds only the new finds. A find that vanishes gets a note, and you can close it. | Run the check. Click Raise issues from results. Click Close to close the issues that are gone. | Report: Appendix J, Coordination tools |

## Drawing toolbar/View switch

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Drawing toolbar/View switch* | The control shows the view in 3D, in plan or in section while you draw. It appears when a drawing sits on a part of the model. | Click Plan and the picture shows a cut from above, with your marks on the same part. Click Section for a cut from the side. | Click 3D, Plan or Section. Draw on any of them. | Report: Appendix J, Coordination tools |

## Status bar/Open issues

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Status bar/Open issues* | The button counts the open issues of this model. An issue is open until it is resolved or closed. | Click and the left side lists the problems that still need work. | Click the button. | Report: Appendix J, Coordination tools |

## Keyboard

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Keyboard* | The folder controls keyboard navigation and the shortcut tools. Keys move the camera and run actions. | These controls set how fast the keys move the picture, and open the lists of all keys. | Change a speed here. Click Shortcuts to see every key. | Report: Appendix I, Presets and keyboard |
| Next region | The action moves keyboard focus to the next region. The regions are the 3D view, the left sidebar, the right sidebar and the top bar. | Press the key and a coloured frame jumps on to another part of the window. Then the arrow keys work there. | Press F6 to move forward. Press Escape in a list to go back to the 3D view. | Report: Onboarding checklist |
| Previous region | The action moves keyboard focus to the previous region. The order is the reverse of the next region action. | Press the key and a coloured frame jumps back to the earlier part of the window. | Press Shift and F6 to move backward. | Report: Onboarding checklist |
| keyboard navigation | The switch turns the camera keys on or off. | On: the arrow keys move the camera. Off: those keys do nothing. W A S D work in Walk mode. | Turn the switch off if you type in other tools. | Report: Appendix I, Presets and keyboard |
| orbit speed (deg/s) | The slider sets the orbit speed of the arrow keys in degrees per second. | Move the slider right and the arrow keys spin the picture faster. Move it left and they spin it slower. | Hold Ctrl for slow moves. Increase the value for fast turns. | Report: Appendix I, Presets and keyboard |
| pan speed | The slider sets the pan speed of the Shift and arrow keys as a factor. | Move the slider right and the picture slides faster when you hold the keys. | Increase the value for big models. Decrease the value for fine work. | Report: Appendix I, Presets and keyboard |
| move speed | The slider sets the speed factor of the keys W A S D Q E in Walk mode. | Drag the slider right and the camera goes faster when you hold a key. | Increase the value for large buildings. Decrease the value for small rooms. | Report: Appendix I, Presets and keyboard |
| invert vertical | The switch reverses the direction of the vertical keys. | On: the up and down arrow keys swap their direction. Off: they act in the usual way. | Turn the switch on if the up key feels wrong. | Report: Appendix I, Presets and keyboard |
| navigation style | The list picks how the mouse and the keys move the camera. BIM is the default. Game is the older style. | BIM: the wheel zooms to the cursor, the middle button pans, and W A S D wait for Walk mode. Game: W A S D always fly and the middle button zooms. | Choose Game if you like to fly with W A S D at all times. | Report: Appendix I, Presets and keyboard |
| eye height (m) | The slider sets how high the eye is above the floor in Walk mode, in metres. | Double click a spot in Walk mode and you stand there at this level. PageUp and PageDown keep it on the next level up or down. | Use 1.6 for a standing adult. Use a lower value to see the room as a child or a wheelchair user does. | Report: Appendix I, Presets and keyboard |
| Walk collision | The switch makes walls stop you in Walk mode. It is off by default. | On: W A S D and the arrows stop 0.3 m short of a wall and slide along it. Doors, hidden parts and faded parts do not block. Q and E ignore it. | Turn the switch on to walk through the rooms without passing through the walls. | Report: Appendix I, Presets and keyboard |
| smooth moves | The switch eases jumps to a stored view, such as front or top. When it is off, the camera jumps at once. | On: the picture glides when you jump to a new angle. Off: it jumps at once. | Turn the switch off for instant views. | Report: Appendix I, Presets and keyboard |
| Shortcuts (?) | The button opens the list of all shortcuts. Press the ? key for the same action. | Click and a list of every key and its job appears. | Click the button. Type in the search box to find a key. | Report: Appendix I, Presets and keyboard |
| Edit shortcuts | The button opens the editor for shortcuts. The editor sets, adds and removes keys for each action. | Click and you can give any action a new key. Red cells warn you of a clash. | Click the button. Click a key cell. Press the new keys. | Report: Appendix I, Presets and keyboard |
| Command palette (Ctrl+Shift+K) | The button opens the command palette. The palette searches actions and settings by name. | Click and a search box lets you find any action or setting by typing a few letters. | Click the button or press Ctrl+Shift+K. Type a name. Press Enter. | Report: Appendix I, Presets and keyboard |
| Reset shortcuts | The button restores the default shortcuts. | Click and all your own key changes go away. The standard keys return. | Click the button if a changed key causes trouble. | Report: Appendix I, Presets and keyboard |

## Map

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Map* | The folder controls the optional picture of the ground under the building. The picture comes from a tile server on the internet. | A satellite photo or street plan appears on the ground below the building. It starts off. | Read the notice first. Turn the picture on only when you accept that the server learns the site place. | Report: Appendix J, Coordination tools |
| show map under model | The switch turns the ground picture on or off. The picture starts off and the first use shows a notice. | Tick the box and a photo of the site lies below the building. Untick it and the photo goes. | Tick the box. Read the notice and accept it. Untick the box to stop all requests. | Report: Appendix J, Coordination tools |
| provider | The list chooses the tile server. The choices are Esri satellite, OpenStreetMap and your own server. | Esri gives a photo from the air. The street choice gives a plan of roads. Your own server gives what it holds. | Choose a server. Accept the notice for that server. Read the credit line at the corner. | Report: Appendix J, Coordination tools |
| URL template | The field holds the address pattern of your own tile server. It needs the parts z, x and y in braces. | A wrong address leaves the ground empty. A right one fills the ground with the pictures of your server. | Paste the address pattern. Add key in braces when the server needs a secret code. | Report: Appendix J, Coordination tools |
| API key | The field holds the secret code of your tile server. The viewer keeps it for this tab only. | The code never appears in links, saved looks or shared files. A missing code leaves the ground empty. | Paste the code. Leave the field empty when the server needs none. | Report: Appendix J, Coordination tools |
| attribution | The field holds the credit text for your own tile server. The viewer shows it at the corner. | The credit line at the bottom corner of the picture changes to the words you type. | Type the credit that your server asks for. Keep it short. | Report: Appendix J, Coordination tools |
| opacity | The slider sets how solid the ground picture looks. The value 1 is solid and the value 0 is gone. | At the right end the photo is strong. At the left end the ground shows the plain background. | Move the slider left to see the ground more faintly. Move it right for a clear photo. | Report: Appendix J, Coordination tools |
| radius (m) | The slider sets the size of the round ground picture around the building. The unit is metres. | A small value gives a small round patch. A large value gives a wide patch and loads more pictures. | Start at 150. Raise it to see the nearby streets. Lower it to load less. | Report: Appendix J, Coordination tools |
| location | The line tells where the place of the building comes from. It shows file data, site data, hand input or unknown. | The line says why the photo lies where it does. Unknown means no photo appears. | Read the line. Use Align manually when it says unknown or when the photo is in the wrong spot. | Report: Appendix J, Coordination tools |
| Align manually… | The button opens a small card for the place and the turn of the building on the earth. | A card appears. You type the place or drag the photo until the building stands on its real spot. | Press the button. Type the latitude and longitude. Drag on the ground to fine tune. Press Done. | Report: Appendix J, Coordination tools |
| Use the model’s own place | The button forgets the hand input and goes back to the place that the file gives. | The photo jumps back to where the file says the building stands, or goes if the file says nothing. | Press the button when your hand input was wrong. | Report: Appendix J, Coordination tools |

## Imaging

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Imaging* | The folder controls the imaging styles. A style draws the model as a radiograph or as an MRI slab slice. | These controls turn the building picture into a scan, like a hospital photo or a thin slice of a body. | Choose a style. Change the exposure and the contrast until the picture looks right. | Report: Appendix G, Imaging and sectioning |
| style | The list sets the imaging style. The value standard is the normal renderer. The value radiograph draws the context by material thickness. The value mri draws a grey slab slice. | Each choice redraws the whole picture. The first is the normal picture. One looks like a hospital photo of dense parts. The last shows a thin grey cut through the selected item. | Select a style. Select an object to see the bright focus. Press the M key to cycle the styles. | Report: Appendix G, Imaging and sectioning |
| palette | The list sets the palette of the imaging styles. A palette sets the ground, the tone of the material and the glow. | Each choice changes the colours of the scan. One has a dark ground with bright parts. Another has a light ground. | Select classic for a dark ground. Select negative for a light ground. Select fluoro for a green screen look. | Report: Appendix G, Imaging and sectioning |
| auto exposure | The switch sets the exposure by itself. The viewer measures the thickness of the context and fits the brightness to the model. | On: tall or thick buildings stay readable, because the picture adapts to how much material each view crosses. Off: the brightness stays fixed. | Leave the switch on for most models. Turn it off to set the brightness only with the exposure slider. | Report: Appendix G, Imaging and sectioning |
| exposure | The slider sets the exposure. It scales the accumulated thickness before the attenuation curve. With the automatic exposure on, it multiplies the automatic value. | Move the slider right and the whole scan gets brighter. Move it left and it gets darker. | Increase the value for thin buildings. Decrease the value for dense models. | Report: Appendix G, Imaging and sectioning |
| contrast | The slider sets the steepness of the attenuation curve. | Move the slider right and thick and thin parts differ more. Move it left and the scan looks flat. | Increase the value to separate dense parts. Decrease the value for a soft picture. | Report: Appendix G, Imaging and sectioning |
| bone glow | The slider sets the strength of the glow around the focus. The focus draws bright in both styles. | Move the slider right and the selected item shines more. At 0 it has no halo. | Increase the value to find the focus quickly. Decrease the value for a plain look. | Report: Appendix G, Imaging and sectioning |
| tissue edges | The switch draws the edge lines of the context in the imaging styles. | On: the outlines of walls and slabs show clearly in the grey picture. Off: they melt into the grey. | Turn the switch on to read the shape of the context. Turn it off for a smooth scan look. | Report: Appendix G, Imaging and sectioning |

## MRI slice

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: MRI slice* | The folder controls the MRI slab slice. The slab draws grey and crisp. The surroundings draw faint. | These controls pick a thin grey cut through the selected item and fade the rest. The cut can move by itself. | Choose the axis and the thickness. Move the position. Turn the scan on to sweep the slab. | Report: Appendix G, Imaging and sectioning |
| axis | The list sets the axis across which the slab slice moves. The value camera uses the line of sight. | Choose another entry and the grey cut turns to face another side of the building. | Select camera to slice along your line of sight. Select x, y or z for a fixed direction. | Report: Appendix G, Imaging and sectioning |
| thickness (m) | The slider sets the thickness of the slab slice in metres. | Move the slider right and the grey cut gets thicker and shows more of the building. Move it left and the cut gets thin. | Increase the value to show more material. Decrease the value for a crisp slice. | Report: Appendix G, Imaging and sectioning |
| position | The slider sets the position of the slab slice along the axis. The range is 0 to 1 across the focus. | Move the slider and the grey cut slides through the selected item from one end to the other. | Move the value to look at each part of the focus. | Report: Appendix G, Imaging and sectioning |
| scan | The switch moves the slab slice along the axis by itself. When it is off, the slab stays at the chosen position. | On: the grey cut travels through the building on its own, like a hospital machine. Off: it stays where you put it. | Turn the switch on to review the whole focus. Turn it off to stop at a single position. | Report: Appendix G, Imaging and sectioning |
| scan speed | The slider sets the speed of the moving slab slice, as a fraction of the sweep per second. | Move the slider right and the cut travels faster. Move it left and it travels slower. | Decrease the value to study details. Increase the value for a quick pass. | Report: Appendix G, Imaging and sectioning |

## Section

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Section* | The folder controls the section box and the section plane. Both clip every pass per pixel and draw flat hatched caps. | These controls cut the building open with a block of space or a flat cut. Then you see the inside. | Turn the box or the plane on. Fit the box to the selection. Drag the handles to adjust it. | Report: Appendix G, Imaging and sectioning |
| box | The switch turns the section box on or off. The box clips every pass per pixel and draws flat hatched caps. Press the C key for the same action. | On: everything outside a block of space is cut away and the inside shows as a clean slice. Off: the whole building returns. | Click Fit box to selection first. Turn the switch on. Drag the handles to resize the box. | Report: Appendix G, Imaging and sectioning |
| Fit box to selection | The button sizes the section box to the bounds of the selected objects plus the margin. It also turns the box on. | Click and the cut block shrinks to wrap the picked parts with a little room around them. | Select objects first. Click the button. Press Shift+C for the same action. | Report: Appendix G, Imaging and sectioning |
| Fit box to model | The button sizes the section box to the bounds of the whole model plus the margin. It also turns the box on. | Click and the cut block grows to wrap the whole building. | Click the button to start from the full model. Drag the handles to cut in. | Report: Appendix G, Imaging and sectioning |
| margin (m) | The slider sets the extra space in metres that a fit adds on all sides of the bounds. | Move the slider right and the cut block gets roomier around the parts. At 0 it hugs them. | Increase the value to keep a margin of context. Click a fit button to apply the change. | Report: Appendix G, Imaging and sectioning |
| plane | The switch turns the section plane on or off. The plane clips 1 side of the model. Press Alt+C for the same action. | On: everything on one side of a flat cut disappears. Off: the whole building returns. | Choose the axis. Turn the switch on. Move the offset. | Report: Appendix G, Imaging and sectioning |
| axis | The list sets the axis across which the section plane stands. The choices are x, y, z and camera. | Choose another entry and the flat cut turns to face another side of the building. | Select y for a plan cut. Select x or z for an elevation. Select camera to cut across your line of sight. | Report: Appendix G, Imaging and sectioning |
| offset (m) | The slider moves the section plane along the axis, in metres from the fitted centre. | Move the slider and the flat cut slides through the building. More of the building disappears or returns. | Move the value until the plane shows the part that you need. | Report: Appendix G, Imaging and sectioning |
| flip | The switch reverses the side of the section plane that stays visible. | On: the other half of the building stays. Off: the first half stays. | Turn the switch on to look at the opposite side of the cut. | Report: Appendix G, Imaging and sectioning |
| caps | The switch draws flat hatched caps where the section box or the section plane cuts a solid. | On: cut solids show a flat hatched face, like an architect drawing. Off: you look into the hollow parts. | Turn the switch on for a clear section. Turn it off to see the inside of the shells. | Report: Appendix G, Imaging and sectioning |
| cap colour | The colour picker sets the colour of the hatched caps. | Pick a shade and the flat faces on the cut change to it. | Choose a colour that stands out from your model colours. | Report: Appendix G, Imaging and sectioning |
| show handles | The switch shows the box outline and the handles that you drag to move the box faces. | On: small round grips appear that you can drag. Off: the grips go away and the cut stays fixed. | Turn the switch off for screenshots. | Report: Appendix G, Imaging and sectioning |
| Clear section | The button turns off the section box and the section plane. | Click and every cut goes away and the whole building returns. | Click the button to start again. | Report: Appendix G, Imaging and sectioning |

## Gizmo

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Gizmo* | The folder controls the view cube and the section strip in the lower right corner of the 3D view. | Untick the box and the little block with its buttons leaves the picture. Tick it and it comes back. | Press the V key to show or hide the tools. Click the minus button to fold them into 1 button. | Report: Appendix I, Presets and keyboard |
| show | The switch shows or hides the view cube and the section strip. The V key does the same. | On: a small block with labelled sides sits in the lower right corner. Off: the corner stays empty. | Turn the switch off for clean screenshots. Press V to turn it on again. | Report: Appendix I, Presets and keyboard |
| View cube | The cube turns with the camera. A click on a face, an edge or a corner moves the camera to look from that side. | Click the side marked Top and the camera swings above the building. Drag the block to spin the picture. | Click a face for a straight look and an edge or a corner for an angled look. Drag to orbit. Press Alt+7 for top, Alt+1 for front and Alt+3 for right. | Report: Appendix I, Presets and keyboard |
| Roll clockwise | The button turns the camera 90 degrees about the line of sight. The picture turns clockwise on the screen. | Click and the whole picture tips a quarter turn to the right, like a page that you rotate. | Click the button to read a plan from another side. Click a face of the cube to undo the tilt. | Report: Appendix I, Presets and keyboard |
| Roll counter-clockwise | The button turns the camera 90 degrees about the line of sight. The picture turns counter-clockwise on the screen. | Click and the whole picture tips a quarter turn to the left, like a page that you rotate. | Click the button to read a plan from another side. Click a face of the cube to undo the tilt. | Report: Appendix I, Presets and keyboard |
| Turn left | The button moves the camera 90 degrees around the vertical axis through the target, to the left. | Click and you walk a quarter of the way around the building, so you see the next side. | Click the button 4 times to go once around the model. | Report: Appendix I, Presets and keyboard |
| Turn right | The button moves the camera 90 degrees around the vertical axis through the target, to the right. | Click and you walk a quarter of the way around the building the other way, to the next side. | Click the button 4 times to go once around the model. | Report: Appendix I, Presets and keyboard |
| Home | The button frames the whole model from the default corner. The camera moves there in a smooth arc. | Click and the full building comes back into the picture, seen from above at an angle. | Click the button when you lose your way. Press the Home key to frame all without the arc. | Report: Appendix I, Presets and keyboard |
| Projection | The button switches between the perspective camera and an orthographic approximation with a 2 degree field of view. | On: lines that run in parallel stay parallel, like on a drawing board. Off: distant parts look smaller. | Click the button for plans and elevations. Press Alt+5 or Numpad 5 for the same action. | Report: Appendix I, Presets and keyboard |
| Collapse | The button folds the view cube and the section strip into 1 small button. | Click and the corner tools shrink to a single square, so you see more of the building. | Click the small square to open the tools again. Press V to hide them completely. | Report: Appendix I, Presets and keyboard |
| Open gizmo | The button opens the view cube and the section strip again. | Click and the labelled block and its buttons come back in the corner. | Click the button to reach the cube and the cut tools. | Report: Appendix I, Presets and keyboard |
| Select mode | The button sets the arrow mode. A click picks 1 element and a drag draws a box. A box dragged to the right picks what lies inside it. A box dragged to the left picks all that it touches. | Drag over the building and a frame appears. Parts inside the frame light up as your pick. | Press R for this mode. Hold Shift to add to your pick. Hold Ctrl to toggle. Press Esc to cancel a box. | Report: Appendix I, Presets and keyboard |
| Move mode | The button sets the hand mode. A drag moves the camera and a click still picks 1 element. This is the default. | Drag over the picture and the building turns under your hand. Click a part and it lights up. | Press G for this mode. Drag to orbit. Drag with the right or middle button to pan. Roll the wheel to zoom to the cursor. | Report: Appendix I, Presets and keyboard |
| Walk mode | The button turns Walk mode on or off. In Walk mode you move through the model like a person. | On: a chip shows at the top. W and S go forward and back, A and D step sideways, Q and E change the eye height. A drag looks around. | Press Shift and W for this mode. Press Esc to leave. Hold Shift to go 3 times faster. | Report: Appendix I, Presets and keyboard |
| Undo | The button takes back the last camera move, pick or setting change. The tip names the step. | Click and the picture goes back to how it looked before your last change. | Click the button after a wrong zoom or a wrong pick. Press Ctrl+Z for the same step. | Report: Appendix I, Presets and keyboard |
| Redo | The button brings back the step that the last undo took away. The tip names the step. | Click and the change that you just took back returns to the picture. | Click the button after an undo that went too far. Press Ctrl+Shift+Z or Ctrl+Y for the same step. | Report: Appendix I, Presets and keyboard |
| Plane X | The button adds a section plane square to the x axis through the centre of the selection or the model. | Click and the building splits from side to side, so you look inside it. Click again and the cut goes away. | Click the button for a cut across the model. Drag the arrow on the model to move the cut. | Report: Appendix G, Imaging and sectioning |
| Plane Y | The button adds a horizontal section plane through the centre of the selection or the model. The cut is a plan. | Click and the upper part of the building goes away, so you look down into the rooms from above. | Select a storey or a room first. Press Alt+C to turn the cut on or off. | Report: Appendix G, Imaging and sectioning |
| Plane Z | The button adds a section plane square to the z axis through the centre of the selection or the model. | Click and the building splits from front to back, so you look inside it. Click again and the cut goes away. | Click the button for a cut along the length. Drag a ring on the model to tilt the cut. | Report: Appendix G, Imaging and sectioning |
| Section button | The button opens the section tools beside the cube. The tools fold back to this button when no section is on. | Click and the controls for cutting planes, the cutting box, the flip and the clear command appear. | Click the button. Choose a plane or the box. Press C for the box without the button. | Report: Appendix G, Imaging and sectioning |
| Fold section tools | The button folds the section tools back to a single button. It stays dim while a section is on. | Click and the block of cutting controls shrinks, so the corner of the view is calmer. | Click the button when you are done with the section tools. | Report: Appendix G, Imaging and sectioning |
| Section box | The button fits a section box to the selection, else to the model, and turns it on. | Click and only the chosen parts and a little space around them stay in the picture. | Select the parts first. Drag the round handles on the model to resize. Press Shift+C for the same fit and C to toggle. | Report: Appendix G, Imaging and sectioning |
| Flip plane | The button keeps the other side of the section plane. | Click and the half that you saw goes away and the hidden half comes back. | Click the button to look at the cut from the other side. | Report: Appendix G, Imaging and sectioning |
| Caps | The switch draws flat hatched caps where a cut goes through a closed solid. | On: cut walls look solid with a striped face. Off: you look into hollow shells. | Turn the switch off to see inside thin parts. Turn it on for a clear drawing. | Report: Appendix G, Imaging and sectioning |
| Clear section | The button turns off the section box and the section plane and removes every clip plane. | Click and every cut goes away and the whole building returns. | Click the button to start again. | Report: Appendix G, Imaging and sectioning |

## Point cloud

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Point cloud* | The folder controls point clouds. The viewer loads PLY, PCD, XYZ, PTS and LAS files and aligns them to the model. | These controls show scan dots from a site survey next to the building and check them against it. | Click Open point cloud. Align the cloud to the model. Click Compute deviation to see the errors. | Report: Appendix K, Packaging, point clouds and large models |
| Open point cloud | The button opens a file picker for a point cloud file. The viewer reads PLY, PCD, XYZ, PTS and LAS files in the browser. | Click and pick a scan file from your computer. Its dots appear next to the building. | Click the button. Choose a file. You can also drop the file on the viewer. | Report: Appendix K, Packaging, point clouds and large models |
| visible | The switch shows or hides the point cloud. | On: the scan dots show. Off: they disappear but stay loaded. | Turn the switch off to compare the building alone. | Report: Appendix K, Packaging, point clouds and large models |
| point size | The slider sets the size of each point in pixels. | Move the slider right and the dots get bigger and fill the gaps. Move it left and they get finer. | Increase the value for sparse scans. Decrease the value for dense scans. | Report: Appendix K, Packaging, point clouds and large models |
| colour by | The list sets how the points get colour: rgb, intensity, height, classification or deviation from the model surface. | Each choice paints the dots in a new way. The ways are true shade, brightness, height, surface kind and error. | Select rgb for the scanner colours. Select deviation after you click Compute deviation. | Report: Appendix K, Packaging, point clouds and large models |
| point budget | The slider sets the largest number of points that the viewer keeps. A larger cloud is decimated to this number. | Move the slider right and the scan looks denser but may update slower. Move it left and the picture stays quick but thin. | Decrease the value if the frame rate falls. Increase the value for detail. The new value applies when you release the slider. | Report: Appendix K, Packaging, point clouds and large models |
| coordinates | The list sets the coordinate system in which the viewer reads the points. The value project uses the IFC project frame. The value viewer uses the viewer frame. | Choose another entry and the scan can jump to a different place next to the building. | Select project for a scan in site coordinates. Select viewer for a scan already in the viewer frame. | Report: Appendix K, Packaging, point clouds and large models |
| Auto-align to model | The button matches the bounds centres of the cloud and the model. It then tries 0, 90, 180 and 270 degrees about the vertical axis. | Click and the scan slides and turns to sit on the building. | Click the button after you load a scan. Fine tune with the offsets and the rotation. | Report: Appendix K, Packaging, point clouds and large models |
| offset x | The field moves the point cloud along the x axis of the viewer, in metres. | Type a number and the whole scan shifts sideways through the building. | Enter a value in metres. Use it to fine tune the fit. | Report: Appendix K, Packaging, point clouds and large models |
| offset y | The field moves the point cloud along the y axis of the viewer, in metres. The y axis points up. | Type a number and the whole scan rises or sinks next to the building. | Enter a value in metres. Use it to match the level of the scan. | Report: Appendix K, Packaging, point clouds and large models |
| offset z | The field moves the point cloud along the z axis of the viewer, in metres. | Type a number and the whole scan shifts forward or back through the building. | Enter a value in metres. Use it to fine tune the fit. | Report: Appendix K, Packaging, point clouds and large models |
| rotation (deg) | The slider turns the point cloud about the vertical axis, in degrees. | Move the slider and the scan turns in place. Use it when the scan sits at a wrong angle. | Click Auto-align to model first. Then change the value in small steps. | Report: Appendix K, Packaging, point clouds and large models |
| keep vertical | The switch limits 3-point alignment and ICP to a turn about the vertical axis and a move. The cloud stays upright. | On: the scan only slides and spins flat, so it never tips over. Off: it may also tilt. | Keep the switch on for phone and tripod scans. Turn it off only for a scan that leans. | Report: Appendix K, Packaging, point clouds and large models |
| allow scale | The switch lets 3-point alignment also change the size of the cloud by 1 uniform factor. The default is off. | On: the scan may grow or shrink to fit the picked spots. Off: its size stays true. | Leave the switch off for phone and laser scans in metres. Turn it on for a model of unknown size. | Report: Appendix K, Packaging, point clouds and large models |
| align within | The list sets the part of the cloud that 3-point alignment and ICP use. The value whole cloud uses all points. The value section box uses the points in the active section box. The value selection uses the bounds of the selected elements plus 0.5 m. | Pick a room and the scan fits that room closely, even when the rest of a long scan bends. | Put a section box around 1 room, or select its walls and slab. Choose the value. Pick pairs in that room and click Refine. Do the same for each room. | Report: Appendix K, Packaging, point clouds and large models |
| Align by 3 points | The button starts a guided mode. Click a point on the cloud and then the same point on the model, 3 times or more. | You click matching spots on the scan and on the building, and the scan jumps into place. | Click the button. Pick corners that are far apart. Press Escape to undo a pending pick, then to cancel. | Report: Appendix K, Packaging, point clouds and large models |
| Refine (ICP) | The button fits the cloud to the model surfaces with point-to-plane ICP. It matches each point only with a surface that faces the same way. It reverts if the fit gets worse. | Click and the scan settles onto the walls and slabs to the last millimetre or two. | Align roughly first with Auto-align to model or Align by 3 points. Click the button. Read the status line and the grid of 9 plan regions below the button. A red cell shows where the scan bends. | Report: Appendix K, Packaging, point clouds and large models |
| Undo alignment | The button restores the transform from before the last alignment step: Auto-align, 3-point alignment, ICP or reset. | Click and the scan jumps back to where it sat before your last fix. | Click the button after a step that made the fit worse. | Report: Appendix K, Packaging, point clouds and large models |
| Reset alignment | The button sets the offsets and the rotation to 0 and removes the registration matrix. | Click and the scan returns to the spot and angle it had in the file. | Click the button to start the alignment again from the file coordinates. | Report: Appendix K, Packaging, point clouds and large models |
| Compute deviation | The button measures the deviation of each point from the model surface. Green is within the tolerance, amber up to twice, red beyond. | Click and the dots turn green where the building matches. They turn amber where it is a little off and red where it is way off. | Align the cloud first. Click the button. Wait for the result line. | Report: Appendix K, Packaging, point clouds and large models |
| tolerance (m) | The field sets the tolerance in metres. A point within it is green. A point up to twice it is amber. A point beyond is red. | Type a larger number and more dots count as good. Type a smaller number and the check gets strict. | Set the tolerance of your project. Click Compute deviation again after a change. | Report: Appendix K, Packaging, point clouds and large models |
| deviation scope | The list sets which model elements the deviation test compares the points with. The value all elements uses the whole model. The value focus only uses the focus set. | Choose the first and the scan gets checked against the whole building. Choose the second and just against the picked parts, which runs faster. | Select all elements for a full check. Select focus only to check 1 system. | Report: Appendix K, Packaging, point clouds and large models |
| Remove point cloud | The button removes the point cloud from the viewer and frees its memory. | Click and the scan dots disappear. The building stays. | Click the button before you load another scan. | Report: Appendix K, Packaging, point clouds and large models |
| Point cloud status | The read-only field shows the file name, the point count and the state of the last step. | A short text tells you what you have loaded and how the work is going. | Read the line after each step. | Report: Appendix K, Packaging, point clouds and large models |

## WebXR

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: WebXR* | The folder controls the experimental WebXR mode. It starts a virtual reality or an augmented reality session on a headset or a phone. | These controls put you inside the building with a headset, or place a small copy on a real table. | Click Enter VR or Enter AR. The buttons show only when the device supports the mode. | Report: Appendix M, WebXR |
| Enter VR | The button starts an immersive virtual reality session at real scale. The camera starts at the position of the orbit camera. | Click and the building surrounds you in the headset, at its real size, from the spot where you stood. | Put on the headset. Click the button. Point a controller at an object and pull the trigger to select it. Use the thumbsticks to turn and walk. | Report: Appendix M, WebXR |
| Enter AR | The button starts an augmented reality session. A ring on a real surface shows where the viewer places the model. | Click and the building appears in your room, seen through the camera of your phone or headset. | Point the device at a table or at the floor. Tap to place the model. Choose the size first. | Report: Appendix M, WebXR |
| AR scale | The list sets the size of the model in augmented reality. The value 1:1 is real size. The value tabletop 1:50 shrinks the model 50 times. | Choose 1:1 and the building stands life size around you. Choose the other entry and it sits on your table like a small model. | Select 1:1 to walk through the building. Select tabletop 1:50 to look at it from above. | Report: Appendix M, WebXR |
| XR status | The read-only text shows the state of the WebXR session and the drawing steps that the session leaves out. | A short line tells you if the device is ready and which looks stay off inside the headset. | Read the line if the picture in the headset looks plainer than on the screen. | Report: Appendix M, WebXR |
| pointer rays | The switch shows a line from each controller or hand. The line ends where it meets an object. | On: a coloured line shows where you aim, and it turns yellow on an object. Off: you aim without a line. | Turn the switch on to see where you aim. Turn it off for a clear view of the model. | Report: Appendix M, WebXR |
| Enter field AR | The button starts an augmented reality session at real size for use on the building site. Point pairs line up the model with the real building. | Tap and the pipes and ducts appear in place behind the real walls and ceilings around you. | Pick 2 or more model points first. Click the button on site. Tap the same points in the room, in the same order. | Report: Appendix M, WebXR |
| field look | The list sets how much of the model the field session shows. X-ray shows only the services, ghosted adds faint structure, full shows everything. | Pick the first entry to see only pipes and ducts. Pick the middle entry for faint walls too. Pick the last for the whole building. | Select ghosted on site. Select x-ray when walls hide too much. Select full to check the registration against the real walls. | Report: Appendix M, WebXR |
| Pick model points | The button starts and stops point picking in the normal view. Each click on the model adds 1 point for the field registration. | Click a few corners on the screen now, then tap the same spots on site to line up the building. | Click the button. Click 2 or more wall corners, column centres or marks far apart. Click the button again to stop. | Report: Appendix M, WebXR |
| Clear model points | The button removes the model points picked for the field registration. | Click to forget the corners you chose, so you can choose new ones. | Click the button before you pick a new set of points. | Report: Appendix M, WebXR |
| cut radius (m) | The slider sets the half size of the section box around you in a field session, in metres. The value 0 switches it off. | A small value hides what lies more than a few metres away, so the view stays clear. | Set 4 to 8 metres indoors. Set 0 to see the whole storey. | Report: Appendix M, WebXR |
| storey cut | The switch cuts the model at the ceiling of the storey where you stand and 1 m below its floor. | On: the levels above and below you vanish, so only the services around your room remain. | Turn the switch on in a building with several levels. Turn it off to look up a shaft. | Report: Appendix M, WebXR |
| restore saved site | The switch makes a field session start from the newest saved registration of this model. | On: the building lines up again by itself on a headset with anchors, or after 2 taps on a phone. | Turn the switch on when you come back to the same building. Turn it off to register from scratch. | Report: Appendix M, WebXR |
| snapshots to BCF | The switch turns each field snapshot into an issue when the session ends. | On: every picture you take on site becomes an issue with your position, ready to send. | Turn the switch on to report site issues. Turn it off to keep the pictures in this page only. | Report: Appendix M, WebXR |
| Export site | The button saves the registration of this model on site as a file. | Click to keep the alignment as a file that a colleague or another device can load. | Click the button after a good registration. Send the file to the next person on site. | Report: Appendix M, WebXR |
| Import site | The button loads a registration file. The next field session starts from it. | Click to reuse an alignment that someone made earlier on the same building. | Click the button and choose the file. Then start the field session. | Report: Appendix M, WebXR |
| Download notes | The button saves the snapshots of the last field session as a file, with the position of each. | Click to keep the pictures from site with the place where you stood for each one. | Click the button after the session. Attach the file to your report. | Report: Appendix M, WebXR |
| Open in AR Quick Look | The button exports the model as you see it to a USDZ file. AR Quick Look on iPhone and iPad opens it. | Tap and the building stands on a table or the ground in front of you. It does not match the site. | Tap the button on an iPhone or iPad. Tap a surface to place the model. | Report: Appendix M, WebXR |
| Download USDZ | The button exports the model as you see it to a USDZ file for AR Quick Look. | Click to get a file that an iPhone or iPad shows on a table in front of you. | Click the button. Open the file on an iPhone or iPad. | Report: Appendix M, WebXR |
| Share link as QR | The button shows a code with the address of this view. A phone camera opens it. | Point a phone at the square and the same view opens there, ready for the site. | Click the button. Scan the code with the phone or headset that goes to site. | Report: Appendix M, WebXR |

## Tool strip

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Tool strip* | The strip holds 1 button for each tool of the action panel. A button opens the drawer of its tool or switches the tool. | This column of icons holds the extra helpers. Click an icon to open its panel or to switch the helper on. | Click a button to open its drawer. Press the T key to show or hide the strip. | Report: Onboarding checklist |
| More tools | The button opens a list of the other tools. The list has the groups Look, Check, Data and Other. | Click to see the less used functions in groups. A function that you switch on stays at the left edge while it is on. | Click the button. Choose a tool. Press Escape to close the list. | Report: Appendix I, Presets and keyboard |
| Presets | The button opens the drawer of the Presets tool. The drawer lists the built-in presets and your own presets. | Click to see ready-made looks for the whole picture. One click on a card switches to that look. | Click the button to open the drawer. Press a key from 1 to 9 to apply a preset at once. | Report: Appendix I, Presets and keyboard |
| Photo | The button opens a list of issues. You pick the issue that gets a new photo, or you start a new issue. | Click to take a picture or choose one from your device. The picture goes on the issue you pick. | Click the button. Pick the camera or the gallery. Pick an issue. Draw on the picture if you want. Press Done. | Report: Appendix I, Presets and keyboard |
| Open model | The button opens the file picker for an IFC or glb file. The tool has no drawer. | Click and a window asks you for a building file from your computer. | Click the button. Choose a file. You can also drop files on the viewer. | Report: Appendix K, Packaging, point clouds and large models |
| X-ray | The button turns the x-ray on or off. The tool has no drawer. The button shows blue while x-ray is on. | Click and the walls and slabs in the way fade, or they turn solid again. | Click the button or press the X key. | Report: Purpose |
| View modes | The button opens the drawer of the View modes tool. The drawer holds the main controls of behind only and peelback. | Click to open quick controls that cut holes in what hides the selected item. | Select an object. Click the button. Turn a cut on. | Report: Appendix F, View modes |
| Measure | The button opens the drawer of the Measure tool. Clicks on the canvas then measure distances. | Click to turn the mouse into a ruler. Click on the building to read a length. | Click the button. Click 2 points on the model. | Report: Appendix J, Coordination tools |
| Clearance | The button opens the drawer of the Clearance tool. The button shows blue while the colouring is on. | Click to open the closeness check. It paints parts red, amber or blue by their distance to the selected item. | Select an object. Click the button. Turn the colouring on. | Report: Appendix J, Coordination tools |
| Penetrations | The button opens the drawer of the Penetrations tool. The drawer holds the penetration schedule. | Click to open the list of places where pipes and ducts go through slabs and walls. | Click the button. Click Analyse. Click a row to fly to the crossing. | Report: Appendix J, Coordination tools |
| Large model | The button opens the drawer of the Large model tool. The drawer shows the size, the buffers and the stage timings of the last model. | Click to see how big the building is and which load step took the longest. | Open a file first. Click the button. Read the figures. | Report: Appendix K, Packaging, point clouds and large models |
| Cleanup | The button opens the drawer of the Cleanup tool. The drawer finds and hides floating or tiny debris. | Click to open helpers that find and hide stray bits of the building. | Click the button. Turn rules on. Click Preview. | Report: Appendix H, Model cleanup |
| Imaging | The button opens the drawer of the Imaging tool. The button shows blue while a style other than standard is on. The M key cycles the styles. | Click to open the scan looks that turn the picture into a hospital style photo or slice. | Select an object. Click the button. Choose a style. | Report: Appendix G, Imaging and sectioning |
| Section | The button opens the drawer of the Section tool. The button shows blue while the box or the plane is on. | Click to open helpers that cut the building open with a block or a flat cut. | Click the button. Click Fit to selection. Drag the handles. | Report: Appendix G, Imaging and sectioning |
| Scan | The button opens the drawer of the point cloud tool. The drawer opens a scan and checks it against the model. | Click to open helpers that bring in dots from a site survey and check them against the building. | Click the button. Click Open point cloud. Click Compute deviation. | Report: Appendix K, Packaging, point clouds and large models |
| WebXR | The button opens the drawer of the WebXR tool. The button shows blue while a session runs. It shows only on a device that supports virtual or augmented reality, or AR Quick Look. | Click to open the buttons that start a session on a headset or a phone. | Click the button. Click Enter VR or Enter AR. | Report: Appendix M, WebXR |
| Classify | The button opens the drawer of the Classify tool. The tool labels elements by discipline, sub-discipline and MasterFormat division. | Click to open the panel that tags each part with its trade. | Click the button. Choose a provider. Click Classify selection. | Report: Limitations and extensions, classification |
| Concrete | The button opens the experimental Concrete tool: the concrete sets of the elements and the rebar mapping round trip. | Click and the panel opens beside the picture. The model stays as it is until you press a run button. | Click the button. Turn on Work out concrete sets, then run. | Report: Limitations and extensions, classification |

## Tool drawer

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Tool drawer* | The drawer shows the settings and the results of the open tool. Only 1 drawer is open at a time. | This panel slides out next to the icons and shows the controls of the helper you chose. | Drag the right edge to change the width. Press Escape to close the drawer. | Report: Onboarding checklist |
| Close button | The button closes the drawer. The tool keeps its settings. Press Escape for the same action. | Click and the side panel slides away and gives the picture more room. | Click the button when you finish with the tool. | Report: Onboarding checklist |
| Resize edge | The edge changes the width of the drawer when you drag it. The viewer keeps the width for later drawers. | Drag it and the side panel gets wider or narrower. A wide panel shows long tables better. | Drag the edge left or right. | Report: Onboarding checklist |

## New issue dialog

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: New issue dialog* | The dialog collects the title, type, status, priority, labels and assignee of a new issue. | This window asks a few short questions and then saves a note that remembers what you see now. | Fill in the title. Click Create issue to store the issue with a snapshot. | Report: Appendix J, Coordination tools |
| Field | The field holds a detail of the new issue, such as the title, description, type, status or priority. | Type a short text or pick from the list. These details travel with the note. | Fill in the title at least. | Report: Appendix J, Coordination tools |
| Create issue | The button stores the issue with a snapshot and a view of the current camera. | Click and the note joins the list, with a small picture of what you see now. | Fill in the title. Click the button. | Report: Appendix J, Coordination tools |
| Cancel | The button closes the dialog and stores nothing. | Click and the window goes away. No note gets made. | Click the button to stop. | Report: Appendix J, Coordination tools |

## Command palette

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Command palette* | The palette is a search list of every action and setting. Press Ctrl+Shift+K to open it. | This search box finds any action or setting by name, so you do not need to remember keys. | Type a few letters. Press Enter to run the chosen row. Press Escape to close the list. | Report: Appendix I, Presets and keyboard |
| Search box | The text box filters the list of actions and settings while you type. | Type a few letters and the list shrinks to the actions that match. | Type a word. Press the Down key to choose a row. Press Enter to run it. | Report: Appendix I, Presets and keyboard |
| Result row | The row names an action or setting with its path and keys. A click runs the action. | Click an item and the viewer does the job at once, with no hunt through panels. | Click the row or press Enter on it. | Report: Appendix I, Presets and keyboard |

## Shortcut sheet

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Shortcut sheet* | The sheet lists every shortcut by group. Press the ? key to open it. | This list shows which key does what, so you can learn the keys quickly. | Type in the search box to filter the list. Click Edit shortcuts to change a key. | Report: Appendix I, Presets and keyboard |
| Search box | The text box filters the shortcut list while you type. | Type a word and only the keys that match stay on the list. | Type the name of an action. | Report: Appendix I, Presets and keyboard |
| Edit shortcuts | The button closes the sheet and opens the shortcut editor. | Click and you can change any key to suit your own habits. | Click the button to change a key. | Report: Appendix I, Presets and keyboard |
| Close | The button closes the shortcut sheet. Escape does the same. | Click and the list goes away and you can work on the picture again. | Click the button or press Escape. | Report: Appendix I, Presets and keyboard |
| Shortcut row | The row names an action with the keys that run it. | Each entry tells you the job and the keys for it, so you can learn them. | Read the keys. Press them in the viewer. | Report: Appendix I, Presets and keyboard |

## Shortcut editor

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Shortcut editor* | The editor sets, adds and removes the keys of each action. Red cells mark keys that 2 actions share. | This window lets you give any action your own key. A red cell warns you of a clash. | Click a key cell. Press the new keys. Press Backspace to remove the key. | Report: Appendix I, Presets and keyboard |
| Filter box | The text box filters the list of actions while you type. | Type a word and only the matching actions stay on the list. | Type the name of an action. | Report: Appendix I, Presets and keyboard |
| Export JSON | The button downloads your changed shortcuts as a JSON file. | Click and your key changes go into a file that you can keep or share. | Click the button to back up your keys. | Report: Appendix I, Presets and keyboard |
| Import JSON | The button reads shortcuts from a JSON file and applies them. | Click and pick a file of keys. Your keys change to match it. | Click the button. Choose a file from a colleague. | Report: Appendix I, Presets and keyboard |
| Reset all | The button restores the default shortcuts for every action. | Click and every key change that you made goes away. | Click the button if the keys become confusing. | Report: Appendix I, Presets and keyboard |
| Close | The button closes the shortcut editor. Escape does the same. | Click and the window goes away. Your key changes stay. | Click the button or press Escape. | Report: Appendix I, Presets and keyboard |
| Reset row | The button restores the default keys of 1 action. | Click and the keys of this action go back to their standard form. | Click the button next to an action that you changed. | Report: Appendix I, Presets and keyboard |
| Key cell | The cell shows 1 key of an action. A click starts the capture of a new key. | Click it, then press the combination you want. The old one gives way to the new one. | Click the cell. Press the new keys. Press Backspace to remove the key. Press Escape to cancel. | Report: Appendix I, Presets and keyboard |
| Add key cell | The cell adds another key to an action. A click starts the capture of the key. | Click it, then press the combination you want. The action then answers to one more. | Click the cell. Press the new keys. | Report: Appendix I, Presets and keyboard |

## Presets drawer

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Presets drawer* | The heading names the Presets drawer. The drawer lists the built-in presets and your own presets as cards. | This panel shows ready-made looks as cards. One click on a card switches the whole picture. | Click Apply on a card. Click Save current as preset to keep your own look. | Report: Appendix I, Presets and keyboard |
| Apply | The button applies the preset of its card. The model, the selection and the camera stay as they are. | Click and the picture switches to the look of this card in one step. | Click the button on a card. Read the status line for skipped settings. | Report: Appendix I, Presets and keyboard |
| Edit | The button opens the name and description of your own preset for editing. Built-in presets have no Edit button. | Click and two text boxes let you rename the look and change its note. | Click the button. Change the text. Click Save. | Report: Appendix I, Presets and keyboard |
| Delete | The button deletes your own preset. Built-in presets have no Delete button. | Click and the card disappears from the list. The look is gone for good. | Click Export first if you want a copy. Click the button to delete. | Report: Appendix I, Presets and keyboard |
| Share | The button copies a link that applies your own preset. The link holds the preset in its address. | Click and you get a link that you can send. A colleague who opens it sees your look. | Click the button. Paste the link in a message. Send it only to people that you trust. | Report: Appendix I, Presets and keyboard |
| Duplicate | The button makes a copy of the preset as your own preset. It works for built-in presets too. | Click and a new card appears that you can change. The original stays unchanged. | Click the button. Click Edit on the copy to rename it. | Report: Appendix I, Presets and keyboard |
| Save | The button stores the form. A new preset keeps the ticked sections of the current settings. An edit keeps the new name and description. | Click and your look joins your own group of looks. A name must be there first. | Type a name. Tick at least 1 section. Click the button. | Report: Appendix I, Presets and keyboard |
| Cancel | The button closes the form and stores nothing. | Click and the form goes away. Your list stays unchanged. | Click the button to stop. | Report: Appendix I, Presets and keyboard |
| Name box | The text box holds the name of the preset. | Type a short title. It shows on the card and in the list of looks. | Type a name that tells the purpose of the look. | Report: Appendix I, Presets and keyboard |
| Description box | The text box holds a short description of the preset in 1 sentence. | Type a short note. It shows under the name on the card. | Write 1 sentence that says what the look shows. | Report: Appendix I, Presets and keyboard |
| Section tick | The tick adds a group of settings to the new preset. Only ticked groups are stored. | Mark the parts of the picture that the look must change. Leave the others alone. | Tick the sections to store. Leave the rest unticked. | Report: Appendix I, Presets and keyboard |
| Preset card | The card shows 1 preset with its name, key, description and buttons. | Each panel is a ready-made look. The coloured one marks the look that is on now. | Read the description. Click Apply to use the look. | Report: Appendix I, Presets and keyboard |
| Key badge | The badge shows the number key that applies the preset. Only the first 9 presets have a key. | The small number tells you which button on the keyboard jumps to this look. | Press the key in the viewer. | Report: Appendix I, Presets and keyboard |
| Active badge | The badge marks the preset that is active. The mark clears when you change any setting afterwards. | The word tells you that the picture still matches this look. | Look for the badge to learn which look is on. | Report: Appendix I, Presets and keyboard |
| Skipped list | The text lists the settings that the preset could not apply in this build or model. | The note tells you which parts of the look did not switch on. The rest worked. | Read the list. Ignore it if the skipped parts do not matter to you. | Report: Appendix I, Presets and keyboard |
| Review (heading) | The heading names the group Review. Its presets set up the x-ray view for model checks. | These looks help you check services against the building structure. | Open a card of this group to apply it. | Report: Appendix I, Presets and keyboard |
| Cutaway (heading) | The heading names the group Cutaway. Its presets turn on the behind-only view, the peelback or the section box. | These looks cut the building open to show the selected item. | Select an object. Click Apply on a card of this group. | Report: Appendix I, Presets and keyboard |
| Imaging (heading) | The heading names the group Imaging. Its presets turn on the radiograph or the MRI style. | These looks turn the picture into a scan. | Select an object. Click Apply on a card of this group. | Report: Appendix I, Presets and keyboard |
| Presentation (heading) | The heading names the group Presentation. Its presets turn on effects for a polished picture. | These looks add glow, sky and smooth camera moves for showing the model to others. | Click Apply on a card of this group before you present. | Report: Appendix I, Presets and keyboard |
| Basic (heading) | The heading names the group Basic. Its presets return the viewer to a plain state. | These looks give you the normal building picture without any effect. | Click Apply on a card of this group to start again. | Report: Appendix I, Presets and keyboard |
| My presets (heading) | The heading names the group My presets. It lists the presets that you saved or imported. | These looks are yours. You can rename, delete and share them. | Save a preset to fill this group. | Report: Appendix I, Presets and keyboard |
| Preset group (heading) | The heading names a group of presets that an installation added. | These looks come from your team or your installation. | Open a card of this group to apply it. | Report: Appendix I, Presets and keyboard |
| Save current as preset (heading) | The heading names the form that stores the current settings as a new preset. | This form turns the picture that you set up into a look that you can reuse. | Fill in the name. Tick the sections. Click Save. | Report: Appendix I, Presets and keyboard |
| Status line | The text line shows the result of the last preset action. | A short text tells you what just happened, such as saved, applied or skipped. | Read the line after each action. | Report: Appendix I, Presets and keyboard |
| Export | The button downloads your own presets as a JSON file. The built-in presets are not in the file. | Click and your saved looks go into a file that you can keep or send to a colleague. | Save at least 1 preset first. Click the button. | Report: Appendix I, Presets and keyboard |
| Import | The button adds presets from a JSON file. Imported presets always become your own presets. | Click and pick a file of looks. They join your list. | Click the button. Choose a file from a colleague. Read the status line for problems. | Report: Appendix I, Presets and keyboard |

## View modes drawer

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: View modes drawer* | The heading names the View modes drawer. The drawer holds the main controls of behind only and peelback. | This panel holds the quick controls that cut holes in what hides the selected item. | Select an object. Turn a cut on. Change the sliders until the view is clear. | Report: Appendix F, View modes |
| Behind only (heading) | The heading names the group of the behind-only view controls. | The controls below remove what stands between you and the selected item. | Turn the view on. Change the offset and the front treatment. | Report: Appendix F, View modes |
| Partial peelback (heading) | The heading names the group of the peelback controls. | The controls below cut a hole around the selected item and keep the rest of the walls. | Turn the peelback on. Change the radius and the feather. | Report: Appendix F, View modes |
| Behind-only view (B) | The switch turns the behind-only view on or off. It needs a selected object. Press the B key for the same action. | On: the walls and slabs in the way vanish or fade, so you see past them. Off: nothing is cut. | Select an object. Turn the switch on to see what lies past it. | Report: Appendix F, View modes |
| Peelback (P) | The switch turns the peelback on or off. It needs a selected object. Press the P key for the same action. | On: a window opens in the walls and slabs in front of the selected item. Off: nothing is cut. | Select an object. Turn the switch on to open a window to it. | Report: Appendix F, View modes |

## Measure drawer

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Measure drawer* | The heading names the Measure drawer. Clicks on the canvas measure while the drawer is open. | This panel turns the mouse into a ruler. Dimension lines stay on the model after you close it. | Choose a mode. Click 2 points or 2 elements. Press Escape to cancel a pending point. | Report: Appendix J, Coordination tools |
| Export CSV | The button downloads the measurements as a CSV file in IFC world coordinates. | Click and your lengths go into a spreadsheet file. | Click the button after you finish measuring. | Report: Appendix J, Coordination tools |
| Measurement row | The row shows 1 measurement with its label and length. | Each item is a length that you took. The same dimension shows on the model. | Read the length. Click the cross to delete the row. | Report: Appendix J, Coordination tools |
| Delete measurement | The button deletes 1 measurement. | Click and that length disappears from the list and from the model. | Click the cross on the row. | Report: Appendix J, Coordination tools |
| Status line | The text line says what to click next, or shows the last distance. | A short text guides you through the next click and shows the last length. | Read the line while you measure. | Report: Appendix J, Coordination tools |
| Snap to vertices (12 px) | The switch moves a click to the nearest vertex of the hit triangle when the vertex lies within 12 px. | On: your click jumps to the closest corner of the surface if one lies close. Off: the click lands exactly where you point. | Turn the switch on to measure from corner to corner. Turn it off to measure at any spot. | Report: Appendix J, Coordination tools |
| Clear | The button deletes all dimension lines from the model. | Click and every dimension line disappears from the model. | Export the measurements first if you need them. Click the button to start again. | Report: Appendix J, Coordination tools |

## Clearance drawer

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Clearance drawer* | The heading names the Clearance drawer. The drawer sets the bands and shows the counts per band. | This panel paints nearby walls and slabs by how close they sit to the selected item. | Select an object. Turn the colouring on. Read the counts in the status line. | Report: Appendix J, Coordination tools |
| Issues (heading) | The heading starts the block that turns the clearance results into issues. | You get a record per result with both elements, a view on the pair and marks tied to them. | Run the check first, then use the buttons below. | Report: Appendix J, Coordination tools |
| Raise issues from results | The button makes an issue of each clearance result. Results already raised are skipped. | New records appear in the panel at the left. A second run adds only the new finds. | Run the check. Click the button. Confirm when it asks about many results. | Report: Appendix J, Coordination tools |
| Close not found | The button closes the issues that the latest run no longer reports. The number says how many. | Their status changes, and they stay in the list with their history. | Run the check again after a fix. Click the button to close what is gone. | Report: Appendix J, Coordination tools |
| Stop | The button stops raising issues after the current result. | You keep every record made up to now. The remaining results wait for the next run. | Click it while a long run is busy. Raise again later to add the rest. | Report: Appendix J, Coordination tools |
| Bands (heading) | The heading names the group of the 2 band limits, tight and max range. | The sliders below set when a part counts as too close and how wide the check reaches. | Change the limits to fit your clash rules. | Report: Appendix J, Coordination tools |
| Recompute | The button recomputes the clearance for the current focus. It turns the colouring on when it is off. | Click and the colours update for the item you picked now. | Select a new object. Click the button. | Report: Appendix J, Coordination tools |
| Status line | The text line shows the number of elements in each band and the compute time. | A short text counts the red, amber and blue parts and says how long the check took. | Read the line after each change. | Report: Appendix J, Coordination tools |
| Show clearance of the context to the focus | The switch turns the clearance colouring on or off. The colouring needs a selected object. | On: walls and slabs turn red, amber or blue by how close they sit to the selected item. Off: the normal colours return. | Select an object. Turn the switch on. Read the legend at the bottom right. | Report: Appendix J, Coordination tools |

## Penetrations drawer

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Penetrations drawer* | The heading names the Penetrations drawer. The drawer holds the penetration schedule with filters and a sortable table. | This panel lists where pipes and ducts go through slabs and walls, with a cut-out check for each. | Click Analyse. Filter the rows with the chips. Click a row to fly to the crossing. | Report: Appendix J, Coordination tools |
| Issues (heading) | The heading starts the block that turns the penetration results into issues. | You get a record per result with both elements, a view on the pair and marks tied to them. | Run the check first, then use the buttons below. | Report: Appendix J, Coordination tools |
| Raise issues from results | The button makes an issue of each penetration result. Results already raised are skipped. | New records appear in the panel at the left. A second run adds only the new finds. | Run the check. Click the button. Confirm when it asks about many results. | Report: Appendix J, Coordination tools |
| Close not found | The button closes the issues that the latest run no longer reports. The number says how many. | Their status changes, and they stay in the list with their history. | Run the check again after a fix. Click the button to close what is gone. | Report: Appendix J, Coordination tools |
| Stop | The button stops raising issues after the current result. | You keep every record made up to now. The remaining results wait for the next run. | Click it while a long run is busy. Raise again later to add the rest. | Report: Appendix J, Coordination tools |
| Status (heading) | The heading names the status filter. The chips below filter the rows by opening status. | The chips below let you keep only the crossings with a cut-out, without one or not known. | Click a chip to filter. Click it again to clear the filter. | Report: Appendix J, Coordination tools |
| Storey (heading) | The heading names the storey filter. The chips below filter the rows by the storey of the host. | The chips below let you look at one level of the building at a time. | Click a chip to filter. Click it again to clear the filter. | Report: Appendix J, Coordination tools |
| Host class (heading) | The heading names the host class filter. The chips below filter the rows by the class of the host. | The chips below let you look at slabs, walls or beams one kind at a time. | Click a chip to filter. Click it again to clear the filter. | Report: Appendix J, Coordination tools |
| Chip: no opening | The chip filters the rows to penetrations where the host has opening data but no opening at the place. The number is the count. | Click and the list keeps the crossings that have no cut-out. The number tells you how many there are. | Click the chip to find missing openings. Click again to clear. | Report: Appendix J, Coordination tools |
| Chip: opening | The chip filters the rows to penetrations where an opening contains the place. The number is the count. | Click and the list keeps the crossings that have a cut-out. The number tells you how many there are. | Click the chip to check the planned openings. Click again to clear. | Report: Appendix J, Coordination tools |
| Chip: unknown | The chip filters the rows to penetrations of a model with no opening data. The number is the count. | Click and the list keeps the crossings that no data can judge. The number tells you how many there are. | Click the chip to see which rows need a better source file. Click again to clear. | Report: Appendix J, Coordination tools |
| Chip: Storey | The chip filters the rows to the penetrations of 1 storey. | Click and the list keeps the crossings of that level only. | Click the chip to filter. Click again to clear. | Report: Appendix J, Coordination tools |
| Chip: Host class | The chip filters the rows to the penetrations of 1 host class. | Click and the list keeps the crossings of that kind of structure only. | Click the chip to filter. Click again to clear. | Report: Appendix J, Coordination tools |
| Column: # | The column header sorts the table by the penetration number. | Click and the rows line up by their running number. | Click the header. Click it again to reverse the order. | Report: Appendix J, Coordination tools |
| Column: Element | The column header sorts the table by the MEP element. | Click and the rows line up by the name of the pipe or duct. | Click the header. Click it again to reverse the order. | Report: Appendix J, Coordination tools |
| Column: Host | The column header sorts the table by the structural host. | Click and the rows line up by the name of the slab or wall. | Click the header. Click it again to reverse the order. | Report: Appendix J, Coordination tools |
| Column: Storey | The column header sorts the table by the storey of the host. | Click and the rows line up by level. | Click the header. Click it again to reverse the order. | Report: Appendix J, Coordination tools |
| Column: Size | The column header sorts the table by the 2 smaller extents of the MEP bounds in mm. The size is approximate for inclined runs. | Click and the rows line up from small crossings to large ones. | Click the header. Click it again to reverse the order. | Report: Appendix J, Coordination tools |
| Column: Thk | The column header sorts the table by the thickness of the host, which is its smallest extent in mm. | Click and the rows line up from thin walls to thick slabs. | Click the header. Click it again to reverse the order. | Report: Appendix J, Coordination tools |
| Column: Status | The column header sorts the table by the opening status: opening, no opening or unknown. | Click and the rows with the same cut-out result group together. | Click the header. Click it again to reverse the order. | Report: Appendix J, Coordination tools |
| Column: Gap | The column header sorts the table by the clearance between the MEP section and the opening, in mm. A negative gap means that the opening is too small. | Click and the rows line up from the tightest fit to the loosest fit. | Click the header. Click it again to reverse the order. | Report: Appendix J, Coordination tools |
| Table row | The row shows 1 penetration. A click selects the MEP element and flies the camera to the crossing. | Click here and the picture glides to that crossing and a pulse marks it. | Click the row. Hold Ctrl or Shift to select more rows. | Report: Appendix J, Coordination tools |
| Schedule table | The table lists the filtered penetrations. It shows the first 500 rows. Export the rest. | This list tells you where each pipe or duct crosses a slab or wall, and whether a cut-out waits there. | Sort with the headers. Filter with the chips. Click a row to fly to it. | Report: Appendix J, Coordination tools |
| Status line | The text line shows the counts by opening status, the numbers of MEP elements and hosts, and the analysis time. | A short text counts the crossings with a cut-out, without one and not known. | Read the line after each analysis. | Report: Appendix J, Coordination tools |
| Analyse | The button runs the analysis. It finds where MEP elements cross structural hosts and sets the opening status of each crossing. | Click and the viewer builds a list of places where pipes and ducts go through slabs and walls. Round dots mark them on the model. | Click the button after you change the scope or the model. Open the Penetrations tool to read the list. | Report: Appendix J, Coordination tools |
| Export CSV | The button downloads the filtered rows as a CSV file. | Click and the list that you see goes into a spreadsheet file. | Click Analyse penetrations first. Filter the rows in the drawer. Click the button. | Report: Appendix J, Coordination tools |
| Markers on the model | The switch draws a coloured marker at each listed crossing. | On: coloured dots sit on the building at each crossing. Off: the dots disappear. | Turn the switch off if the dots hide your view. | Report: Appendix J, Coordination tools |

## Large model drawer

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Large model drawer* | The heading names the Large model drawer. The drawer shows the size, the buffers and the stage timings of the last model. | This panel tells you how big the building is and which load step took the most time. | Read the figures after a load. Change edges and properties in the Open model folder. | Report: Appendix K, Packaging, point clouds and large models |
| Model (heading) | The heading names the table with the size of the model. | The table below counts the parts and triangles and shows memory use and load time. | Read the figures after a load. | Report: Appendix K, Packaging, point clouds and large models |
| Table: Model | The table lists the name and the counts of elements, triangles and vertices. It also lists buffers, BVH state and load time. | The figures tell you how heavy the building is for your computer. | Compare the figures with another file to see which file is heavy. | Report: Appendix K, Packaging, point clouds and large models |
| Stages of the last load (heading) | The heading names the table with the timing of each stage of the last file load. | The table below shows which step took the most time. | Read the times after you open an IFC file. | Report: Appendix K, Packaging, point clouds and large models |
| Table: Stages of the last load | The table lists each stage of the last file load with its time. | The times tell you which step to speed up first, for example by turning edges or properties off. | Read the longest time first. | Report: Appendix K, Packaging, point clouds and large models |

## Cleanup drawer

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Cleanup drawer* | The heading names the Cleanup drawer. The drawer holds the rule switches and the actions of the cleanup. | This panel finds stray bits of the building and lets you hide them and bring them back. | Turn rules on. Click Preview. Click Hide to hide the matches. Click Restore to undo. | Report: Appendix H, Model cleanup |
| Rules (heading) | The heading names the group of the cleanup rules. | The switches below pick which kinds of debris the tool looks for. | Turn on the rules that you need. | Report: Appendix H, Model cleanup |
| Actions (heading) | The heading names the group of the cleanup actions. | The buttons below show, hide or bring back the debris that the rules found. | Click Preview first. Click Hide when the preview looks right. | Report: Appendix H, Model cleanup |
| Floating elements | The switch turns the floating rule on or off. | On: small loose pieces count as debris. Off: this rule finds nothing. | Turn the switch on to find pieces that hang away from the building. | Report: Appendix H, Model cleanup |
| Tiny elements | The switch turns the tiny rule on or off. | On: very small parts count as debris. Off: this rule finds nothing. | Turn the switch on to find specks and small fasteners. | Report: Appendix H, Model cleanup |
| Distant strays | The switch turns the distant strays rule on or off. | On: objects that sit way off from the building count as debris. Off: this rule finds nothing. | Turn the switch on to find markers and objects at the origin. | Report: Appendix H, Model cleanup |
| Duplicates | The switch turns the duplicate rule on or off. The lowest id stays and the others match. | On: extra copies on the same spot count as debris, and the first copy stays. Off: this rule finds nothing. | Turn the switch on to remove flicker from copies that lie on top of each other. | Report: Appendix H, Model cleanup |
| Degenerate | The switch turns the degenerate rule on or off. | On: empty or broken parts count as debris. Off: this rule finds nothing. | Turn the switch on to find parts that draw nothing useful. | Report: Appendix H, Model cleanup |
| Preview | The button tints the matches magenta. The viewer frames them when fewer than 50 elements match. | Click and the pieces that the rules found turn pink, so you can check them before you hide them. | Set the rules first. Click the button. Use Select matches when a match hides inside a wall. | Report: Appendix H, Model cleanup |
| Hide | The button hides the matches and records which ids it hid. The model file does not change. | The found pieces vanish from the picture. No part gets deleted. | Click Preview matches first. Click the button to hide the matches. | Report: Appendix H, Model cleanup |
| Restore | The button shows again only the elements that the cleanup hid. Elements that you hid yourself stay hidden. | The pieces that this tool hid come back. Parts that you hid by hand stay out of sight. | Click the button to undo the hide of the matches. | Report: Appendix H, Model cleanup |
| Status line | The read-only field shows the result of the last cleanup step. | A short text tells you how many pieces the rules found or hid. | Read the line after each step. | Report: Appendix H, Model cleanup |

## Imaging drawer

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Imaging drawer* | The heading names the Imaging drawer. The drawer holds the imaging style, the palette and the MRI slab controls. | This panel turns the picture into a scan look and tunes how bright and how sharp it is. | Choose a style. Select an object. Change the sliders. Press the M key to cycle the styles. | Report: Appendix G, Imaging and sectioning |
| Style (heading) | The heading names the group of the imaging style controls. | The controls below pick the scan look and tune its brightness and glow. | Choose a style. Change the sliders. | Report: Appendix G, Imaging and sectioning |
| MRI slice (heading) | The heading names the group of the MRI slab slice controls. | The controls below place and move the thin grey cut. | Choose the axis. Change the position and the thickness. | Report: Appendix G, Imaging and sectioning |
| Standard view | The button sets the imaging style to standard. The normal renderer returns. | Click and the scan look goes away and the normal picture returns. | Click the button to leave the scan look. | Report: Appendix G, Imaging and sectioning |
| Status line | The text line shows the state of the imaging path or the reason why imaging is not available. | A short text tells you if the scan look works on your computer. | Read the line if the picture does not change. | Report: Appendix G, Imaging and sectioning |

## Section drawer

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Section drawer* | The heading names the Section drawer. The drawer holds the section box, the section plane and the caps. | This panel cuts the building open with a block or a flat cut and shows the inside. | Click Fit to selection. Drag the handles on the model. Click Clear section to remove the cuts. | Report: Appendix G, Imaging and sectioning |
| Section box (heading) | The heading names the group of the section box controls. | The controls below cut the building to a block of space. | Click Fit to selection. Drag the handles on the model. | Report: Appendix G, Imaging and sectioning |
| Section plane (heading) | The heading names the group of the section plane controls. | The controls below cut the building with one flat cut. | Choose the axis. Move the offset. | Report: Appendix G, Imaging and sectioning |
| Caps (heading) | The heading names the group of the cap controls. | The controls below decide how the cut faces of solids look. | Turn the caps on. Choose their colour. | Report: Appendix G, Imaging and sectioning |
| min x | The field shows and sets 1 corner coordinate of the section box, in metres. The 6 fields follow the handles. | Type a number and that side of the cut block moves to it. The fields also follow your drags. | Type a value in metres. Press Enter. The box turns on. | Report: Appendix G, Imaging and sectioning |
| Status line | The text line shows the state of the section clipping or the reason why it is not available. | A short text tells you if the cuts work on your computer. | Read the line if the picture does not change. | Report: Appendix G, Imaging and sectioning |
| Fit to selection | The button sizes the section box to the bounds of the selected objects plus the margin. It also turns the box on. | Click and the cut block shrinks to wrap the picked parts with a little room around them. | Select objects first. Click the button. Press Shift+C for the same action. | Report: Appendix G, Imaging and sectioning |
| Fit to model | The button sizes the section box to the bounds of the whole model plus the margin. It also turns the box on. | Click and the cut block grows to wrap the whole building. | Click the button to start from the full model. Drag the handles to cut in. | Report: Appendix G, Imaging and sectioning |
| min y | The field shows and sets 1 corner coordinate of the section box, in metres. The 6 fields follow the handles. | Type a number and that side of the cut block moves to it. The fields also follow your drags. | Type a value in metres. Press Enter. The box turns on. | Report: Appendix G, Imaging and sectioning |
| min z | The field shows and sets 1 corner coordinate of the section box, in metres. The 6 fields follow the handles. | Type a number and that side of the cut block moves to it. The fields also follow your drags. | Type a value in metres. Press Enter. The box turns on. | Report: Appendix G, Imaging and sectioning |
| max x | The field shows and sets 1 corner coordinate of the section box, in metres. The 6 fields follow the handles. | Type a number and that side of the cut block moves to it. The fields also follow your drags. | Type a value in metres. Press Enter. The box turns on. | Report: Appendix G, Imaging and sectioning |
| max y | The field shows and sets 1 corner coordinate of the section box, in metres. The 6 fields follow the handles. | Type a number and that side of the cut block moves to it. The fields also follow your drags. | Type a value in metres. Press Enter. The box turns on. | Report: Appendix G, Imaging and sectioning |
| max z | The field shows and sets 1 corner coordinate of the section box, in metres. The 6 fields follow the handles. | Type a number and that side of the cut block moves to it. The fields also follow your drags. | Type a value in metres. Press Enter. The box turns on. | Report: Appendix G, Imaging and sectioning |

## Scan drawer

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Scan drawer* | The heading names the Scan drawer. The drawer opens a point cloud, aligns it and checks it against the model. | This panel brings in dots of the real site and shows where the building differs from the plan. | Click Open point cloud. Align the cloud. Click Compute deviation. | Report: Appendix K, Packaging, point clouds and large models |
| Undo last | The button removes the last picked point of the 3-point alignment. | Click and the most recent marker disappears, so you can pick that spot again. | Click the button after a wrong click. | Report: Appendix K, Packaging, point clouds and large models |
| Cancel | The button ends the 3-point alignment without a change to the cloud. The Escape key does the same. | Click and all markers go away while the dots stay where they are. | Click the button to stop the picks. | Report: Appendix K, Packaging, point clouds and large models |
| Apply alignment | The button moves the cloud with the transform that the picked pairs give. It needs 3 pairs or more. | Click and the dots jump onto the building at the matching spots. | Check the residuals in the list. Click the button. Then click Refine for a fine fit. | Report: Appendix K, Packaging, point clouds and large models |
| Stop ICP | The button stops the running ICP. The alignment does not change. | Click and the fitting work halts while the dots stay where they are. | Click the button if the fit takes too long. | Report: Appendix K, Packaging, point clouds and large models |
| size attenuation | The switch makes points nearer to the camera look larger than points far away. | On: the dots grow as you move closer, like real objects. Off: all dots keep the same width on screen. | Turn the switch off if far dots vanish. Turn it on for a natural look. | Report: Appendix K, Packaging, point clouds and large models |
| Apply budget | The button decimates the cloud again to the point budget. The cut uses a uniform random sample. | Click and the dots get fewer or more to match the slider, which can speed up the picture. | Set the point budget. Click the button. | Report: Appendix K, Packaging, point clouds and large models |
| Deviation result | The text shows the share within tolerance, the mean and 95th percentile deviation, and the unrelated points. | These lines tell you how well the dots fit the building in plain numbers. | Read the result after Compute deviation. | Report: Appendix K, Packaging, point clouds and large models |
| Display (heading) | The heading names the group of the display controls of the point cloud. | The controls below change how the dots look. | Change the size and the colour mode. | Report: Appendix K, Packaging, point clouds and large models |
| Alignment (heading) | The heading names the group of the alignment controls of the point cloud. | The controls below move and turn the dots until they sit on the building. | Click Auto-align to model. Fine tune with the offsets. | Report: Appendix K, Packaging, point clouds and large models |
| Deviation from model (heading) | The heading names the group of the deviation controls. | The controls below check how well the dots match the building. | Set the tolerance. Click Compute deviation. | Report: Appendix K, Packaging, point clouds and large models |
| Status line | The text line shows the file name, the point count and the state of the last step. | A short text tells you what you have loaded and how the work is going. | Read the line after each step. | Report: Appendix K, Packaging, point clouds and large models |

## WebXR drawer

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: WebXR drawer* | The heading names the WebXR drawer. The drawer holds the buttons that start and end a session. | This panel puts you inside the building with a headset, or on a real table with a phone. | Click Enter VR or Enter AR. Click Leave XR session to return to the screen. | Report: Appendix M, WebXR |
| Leave XR session | The button ends the running session. The normal picture and the orbit camera return. | Click and you come back to the screen, with the view you had before the headset. | Click the button to end the session. | Report: Appendix M, WebXR |
| Field AR on site (heading) | The heading names the field section. The section lines up the model with the real building on site. | This part puts the plan over the real rooms, so you see what lies behind walls and ceilings. | Pick model points. Click Enter field AR on site. Follow the steps on the screen. | Report: Appendix M, WebXR |
| iPhone and iPad (heading) | The heading names the section for devices without WebXR augmented reality. | Apple handsets and tablets cannot run the live overlay, so this part gives them a model to place instead. | Click Open in AR Quick Look on the device. Click Share link as QR to open this view elsewhere. | Report: Appendix M, WebXR |
| Status line | The text line shows the state of the session and the looks that the session leaves out. | A short text tells you if the headset works and what is missing from the picture there. | Read the line if the picture in the headset looks plainer than on the screen. | Report: Appendix M, WebXR |

## Classify drawer

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| *Folder: Classify drawer* | The heading names the Classify drawer. The drawer sets how the viewer labels each element by discipline and division. | This panel puts a trade and a work section on every part of the building. | Choose a provider. Click Classify selection or Classify all. Check the table. | Report: Limitations and extensions, classification |
| Colour (heading) | The heading starts the block that tints the model by the classification. | The controls below pick what the tint shows. A legend lists the values. | Choose a value in the list. | Report: Limitations and extensions, classification |
| Column: Code | The column gives the codes of the row together: discipline, sub-discipline and MasterFormat division, such as STR·BRC·05. | It shows the answer for the part in a short form. | Hover over the cell to read the full names. | Report: Limitations and extensions, classification |
| Settings… | The button jumps to the groups at the bottom of the tab. | The groups hold the provider, the schema, the run options, the facets, the calibration and the data. | Click the button. Open a group to change it. | Report: Limitations and extensions, classification |
| Export… | The button opens a menu with every export and import of the classification. | The menu saves the results and the review, and loads a review log, a review package or a ledger. | Click the button. Choose an item. | Report: Limitations and extensions, classification |
| Override… | The button opens the form that sets the codes of the selected element by hand. | Your choice replaces the answer of the rules and the language model for this part. | Select an element. Click the button. Choose the codes and click Apply override. | Report: Limitations and extensions, classification |
| Provider (heading) | The heading starts the section for the decision provider. | The block below picks who answers the questions about each part. | Read the block. Choose a provider in the list. | Report: Limitations and extensions, classification |
| Schema (heading) | The heading starts the section for the code lists. | The block below shows the lists of codes that every answer must use. | Read the block. Load your own file when you have it. | Report: Limitations and extensions, classification |
| Trade | Switches the facet that tells who builds the element. | On: each element gets a work package such as concrete or plumbing. Off: the element gets no such answer. | Tick or untick the box, then classify. | Report: Limitations and extensions, classification |
| Placement | Switches the facet that tells where an element sits and whether it carries load. | On: the viewer marks each element as outside, inside or on the weather skin. Off: the element gets no such answer. | Tick or untick the box, then classify. | Report: Limitations and extensions, classification |
| Material | Switches the facet that tells what an element is mainly made of. | On: each element gets a main substance such as concrete or timber. Off: the element gets no such answer. | Tick or untick the box, then classify. | Report: Limitations and extensions, classification |
| Phase | Switches the facet that tells when in the job an element is built. | On: each element gets a stage such as frame or fit-out. Off: the element gets no such answer. | Tick or untick the box, then classify. | Report: Limitations and extensions, classification |
| Orientation | Switches the facet that tells which way an element points, measured from its shape. | On: the viewer flags a wall lying flat or a door upside down. Off: the element gets no such answer. | Tick or untick the box, then classify. | Report: Limitations and extensions, classification |
| Class repair (suggestions) | Switches the facet that suggests a better class for generic elements. | On: the viewer offers a better name for a generic element and changes nothing in the model. Off: the viewer offers nothing. | Tick or untick the box, then classify. | Report: Limitations and extensions, classification |
| Concrete | Switches the concrete sets: role, mark, method, strength, cover, reinforcement intent and measured geometry of concrete elements. | On: each poured element gets a volume, a formwork area, a role and a stable mark. Off: it gets none of these. | Tick or untick the box, then classify. Exposure classes are only suggestions and always need review. | Report: Limitations and extensions, classification |
| Element id resolution (mm) | Sets the cell size in millimetres of the spatial id that each concrete part gets. | A smaller size splits parts that sit close together. A small move then gives a part a new id. Every id changes when you change the size. | Type a whole number from 1 to 1000. Keep 10 unless a tool needs another size. | Report: Limitations and extensions, classification |
| Export for rebar mapping… | Writes the IFC with an id on each concrete part. A sidecar file lists every id with its exact box. | The detailing tool gets parts it can tell apart. Your own file stays as it is, and one block goes in at the end. No data leaves your computer. | Click the button. Read the checks in the dialog, confirm any problem, then press Export. | Report: Limitations and extensions, classification |
| Import rebar mapping… | Reads the rebar details that the other tool returned, from an IFC or a CSV. Shows how much of the model they cover. | Each part shows as done, missing, changed since the export, in conflict or unknown. You can pick these parts in the model and colour them. | Click the button, pick the returned file and read the counts in the panel. | Report: Limitations and extensions, classification |
| Re-run facets: selection | Works out the facets of the selected elements without running the discipline again. | The viewer fills in the extra answers for the selected elements and shows them in the panel. | Click the button. | Report: Limitations and extensions, classification |
| Re-run facets: all | Works out the facets of every element without running the discipline again. | The viewer fills in the extra answers for every element and shows them in the panel. | Click the button. | Report: Limitations and extensions, classification |
| Run (heading) | The heading starts the section that runs the classification. | The block below starts and stops the work and tells you how many calls it needs. | Read the estimate. Click a button to start. | Report: Limitations and extensions, classification |
| Results (heading) | The heading starts the section for the result table. | The block below lists what each part got and lets you correct it. | Filter the table. Click a row to select the part. | Report: Limitations and extensions, classification |
| EPD (heading) | The heading starts the section for Environmental Product Declarations. | It shows the product declaration of the selected part and where the link comes from. | Link an EPD by material, by a named set, or to 1 part. | Report: Limitations and extensions, classification |
| Add EPD… | Adds an EPD to the library of this model. | The form takes the declaration id, the programme, the unit and the web link. | Click it, fill in the form, then link the EPD by material or set. | Report: Limitations and extensions, classification |
| Import… | Reads EPD entries from a JSON or CSV file into the library of this model. | Entries with the same id replace the ones already there. | Click it and choose a file. | Report: Limitations and extensions, classification |
| Link selection as a set | Links the chosen EPD to the parts you picked, under the name you typed. | Those parts then use this declaration before the one of their material. | Select parts, type a name, choose an EPD, then click it. | Report: Limitations and extensions, classification |
| Review (heading) | The section holds the review walk and the review log. | You confirm or correct labels here, and the choices become part of a record. | Click Review walk to start. Use the log buttons to share your work. | Report: Limitations and extensions, classification |
| Review walk | The button opens a panel that visits the classified elements in a logical order. You confirm, correct or skip each element. The panel can also visit the facet answers that need a check. | Your choices wait as pending changes. A commit writes them to the log, and they then count as the result. A skip is not a change. The Skipped count lets you revisit those elements. | Click the button after a run. Press Enter to confirm and N to skip. Press 1 to 9 to take a numbered candidate. Press F to frame the part and Z to change the zoom. Tick Unsure, or press the question mark, when you only guess. Click Commit when you are done. Press Q to close the walk. | Report: Limitations and extensions, classification |
| Export review log | The button saves every commit of this model as a review log file. | You get a file that records who confirmed what and when. It holds the names of the people. | Click the button to back up your work or to hand it to a colleague. | Report: Limitations and extensions, classification |
| Review zoom | The list sets how far the walk frames the part in view. Close shows the part alone. With surroundings shows what it is fixed to. Room and Storey show more. | With Close, the part fills the screen. With the other choices, you see more of the space around it. | Choose With surroundings to see what a small fitting is fixed to. Press Z in the walk to change the choice. | Report: Limitations and extensions, classification |
| Export manifest | The button saves a summary of the classification and of the review as a manifest file. It can also write a short Markdown summary. | You get a small file with counts and a table of corrections. It holds no keys and, by default, no names. | Click the button and choose the format. Tick a box only when you want the list of corrections or the names of the reviewers. | Report: Limitations and extensions, classification |
| Export ledger | The button saves a diary of what was done to the open files, in order. It can hold the whole session or only the classification steps. | You get a file that lets someone repeat your session on the same files. It holds no keys and, by default, no names. | Click the button and choose the scope. Tick the box for names only when you want them in the file. | Report: Limitations and extensions, classification |
| Replay ledger | The button reads a diary file and applies its settings, runs and decisions to the open files. | The model takes the same results and decisions as the diary. A report lists what it applied, what it skipped and why. | Click the button and choose a diary file. When a file has changed, answer the question about a revision. | Report: Limitations and extensions, classification |
| Import review log | The button replays the commits of a review log file for this model. | New commits join the record and become results. The tool skips commits that it holds already. It refuses a file of another model. | Click the button and choose a file that you exported from the same model. | Report: Limitations and extensions, classification |
| Open review package… | The button loads a file from xray-classify, a .xrc.json file, and shows its results as proposals. | Each result waits for your decision. The viewer refuses a file from another model. | Click the button and choose the file. Then start the review walk. | Report: Limitations and extensions, classification |
| Export decisions | The button saves what you confirmed or corrected as a .xrd.json file for xray-classify. | The file lists your choices only. It never holds reviewer names. The tool that made the file can apply your choices. | Click the button after the review walk, then save the file. | Report: Limitations and extensions, classification |
| Calibrate on confirmed | The button fits a temperature for each question. It uses the labels that you committed in the review walk as truth. | Changes that you flag as unsure are guesses, so the fit leaves them out. The message counts the labels it uses and the unsure ones it skips. The model runs once for each kind of part. | Commit at least 8 kinds of part in the review walk first. Then click the button. | Report: Limitations and extensions, classification |
| Output (heading) | The heading starts the section for the output. | The block below shows the labels in the picture and saves them to files. | Turn on the colours. Export the table when the check is done. | Report: Limitations and extensions, classification |
| Provider | The list chooses who decides. Off uses the rules and the stored decisions only. Decision model runs a small model in the browser. Decision 3.0 d3-edge runs in the browser or on a server. Browser chat model runs a chat model on your graphics card. Jev calls a web service. Mock gives test answers. | With Off, only the clear cases get a label. With a local model or the web service, unclear cases get a label too. | Choose Decision model to stay offline with the best local choice. Choose Jev for the best answers. Choose Off to use rules only. | Report: Limitations and extensions, classification |
| Endpoint | The box holds the web address that receives the questions. A same-origin path to your own proxy works too. | It points the viewer at the service that answers. A wrong address makes every try fail with a message. | Keep the default for the vendor service. Type a path such as /api/jev to use a proxy. | Report: Limitations and extensions, classification |
| Model id | The box holds the version that the service must use. A pinned version gives repeatable answers. The word latest moves to new versions. | A fixed version name keeps the answers the same from day to day. The name latest can change them without notice. | Keep jev-1.13.0. Use typesafe-jev-1.13.0 on the DigitalOcean host. | Report: Limitations and extensions, classification |
| Requests at once | The number sets how many questions go out at the same time. | A higher number finishes sooner. A lower number is gentler to a service that limits calls. | Keep 4. Lower the number when the service says that you call too often. | Report: Limitations and extensions, classification |
| State size cap (bytes) | The number limits how much element data goes into each question. The viewer drops detail until the data fits. | A low limit makes each question cheaper but hides detail. A high limit gives the answer more to read. | Keep 4000. Raise it only when elements have many long properties. | Report: Limitations and extensions, classification |
| Timeout (ms) | The number sets how long the viewer waits for an answer, in milliseconds. | A low number gives up early on a slow service. A high number waits longer before it reports an error. | Keep 30000. Raise it for a slow connection. | Report: Limitations and extensions, classification |
| API key | The box takes the secret key of the service. The viewer keeps it in this tab and sends it only to the endpoint. | Paste the secret once. The box empties afterwards and the page only says that a secret exists. | Paste the key. Click Save key. Leave the box empty when you use a proxy. | Report: Limitations and extensions, classification |
| Remember on this device | The switch keeps the key in the local storage of the browser instead of the tab only. | On: the key stays after you close the browser. Anyone who uses the same browser can read it. Off: the key vanishes when the tab closes. | Keep it off on a shared computer. Turn it on only on your own computer. | Report: Limitations and extensions, classification |
| Save key | The button keeps the typed key. The box then empties. | The page remembers that a secret exists. You do not see it again. | Type the key in the box. Click the button. | Report: Limitations and extensions, classification |
| Forget key | The button removes the key from the tab and from the local storage. | The browser loses the secret. You must paste it again before the next call. | Click the button before you leave a shared computer. | Report: Limitations and extensions, classification |
| Browser model | The list chooses the chat model that runs in the browser. The text under the list gives the download and the memory size. | A smaller choice loads faster and needs less memory. A larger choice answers better. | Choose Qwen3 0.6B to start. Choose a larger model when answers are weak. | Report: Limitations and extensions, classification |
| Test connection | The button sends a small yes or no question to the chosen provider. It shows the answer and the model id. | You learn at once whether the address, the secret and the network work, before you start a long run. | Click the button. Read the line below it. | Report: Limitations and extensions, classification |
| Decision model | The list chooses a small zero-shot model from Hugging Face. The text under the list gives the download size of each data type. | A smaller choice loads faster and uses less memory. A larger choice labels unclear parts better. | Choose the default to start. Choose the base size when answers are weak. Choose the last entry to type any id. | Report: Limitations and extensions, classification |
| Decision mode | The list chooses how the decision model picks a code. NLI lets a zero-shot model read each option as a sentence. Embed compares the part with a short description of each code. | Embed is about as fast and finds the sub-discipline more often on the test set. Its download is larger. | Keep NLI to start. Choose Embed when the sub-discipline answers are weak. | Report: Limitations and extensions, classification |
| Decision embedding model | The list chooses the embedding model that Embed mode uses. The text under the list gives its download size. | The first choice gives the best answers on the test set. The others are smaller and much faster but less accurate. | Choose EmbeddingGemma for quality. Choose Bekko on a slow machine. | Report: Limitations and extensions, classification |
| Decision embedding temperature | The number sets how sharply Embed mode turns similarities into confidences. A lower number gives more confident answers. | Confidence decides what goes to review. Too low a number sends fewer parts to review; too high a number sends more. | Keep the default. Raise it when too few uncertain parts reach the review walk. | Report: Limitations and extensions, classification |
| Hugging Face model id | The box holds the id of a model on Hugging Face, written as owner and name. The viewer checks the id before it downloads anything. | A wrong id gives a plain message at once. A right id downloads the files the first time and reuses them later. | Type owner/name. Press Enter. Click Test model to check it. | Report: Limitations and extensions, classification |
| Device | The list chooses where the model runs. Auto uses the graphics card when the browser supports it. WASM runs on the processor. | The graphics card gives answers much faster. The processor works everywhere but takes more seconds for each part. | Keep Auto. Choose WASM to test the slow path. Choose WebGPU to force the card. | Report: Limitations and extensions, classification |
| Data type | The list chooses how exact the stored numbers of the model are. Auto picks q8 on the processor and fp16 on the graphics card. | Smaller numbers download faster and run faster but can lose a little accuracy. Larger numbers are slower and more exact. | Keep Auto. Choose fp32 when answers look wrong. Choose q8 to save time. | Report: Limitations and extensions, classification |
| Hugging Face token | The box takes an access token for private or gated models. The viewer keeps it in this tab and sends it only to the Hugging Face address. | Paste the secret once. The box empties afterwards and the page only says that a secret exists. | Paste the token. Click Save token. Leave the box empty for public models. | Report: Limitations and extensions, classification |
| Remember token on this device | The switch keeps the token in the local storage of the browser instead of the tab only. | On: the secret stays after you close the browser. Anyone who uses the same browser can read it. Off: the secret vanishes when the tab closes. | Keep it off on a shared computer. Turn it on only on your own computer. | Report: Limitations and extensions, classification |
| Save token | The button keeps the typed token. The box then empties. | The page remembers that a secret exists. You do not see it again. | Type the token in the box. Click the button. | Report: Limitations and extensions, classification |
| Forget token | The button removes the token from the tab and from the local storage. | The browser loses the secret. You must paste it again before the next private download. | Click the button before you leave a shared computer. | Report: Limitations and extensions, classification |
| Test model | The button loads the model and runs a small question. It reports the time, the device, the data type and the size. | You learn at once whether the files download and which hardware answers, before you start a long run. | Click the button. Read the line below it. Wait for the first download. | Report: Limitations and extensions, classification |
| Clear model cache | The button deletes the downloaded model files from the cache of the browser. | The space comes back. The next run downloads the files again. | Click the button to free disk space. Click Test model to download again. | Report: Limitations and extensions, classification |
| Hugging Face endpoint | The box holds the web address that serves the model files. Use another address for a mirror or your own proxy. | A wrong address makes every download fail with a message. A mirror can still work when the main site does not answer. | Keep the default. Type the address of your mirror when the main site does not answer. | Report: Limitations and extensions, classification |
| Discipline hypothesis | The box holds the sentence that the model tests for each discipline. The braces mark where the name of the option goes. | A clearer sentence can give better answers. A wrong sentence gives worse answers. | Keep the default. Keep the braces in your text exactly once. | Report: Limitations and extensions, classification |
| Sub-discipline hypothesis | The box holds the sentence that the model tests for each sub-discipline. The braces mark where the name of the option goes. | A clearer sentence can give better answers. A wrong sentence gives worse answers. | Keep the default. Keep the braces in your text exactly once. | Report: Limitations and extensions, classification |
| Division hypothesis | The box holds the sentence that the model tests for each MasterFormat division. The braces mark where the name of the option goes. | A clearer sentence can give better answers. A wrong sentence gives worse answers. | Keep the default. Keep the braces in your text exactly once. | Report: Limitations and extensions, classification |
| Building hypothesis | The box holds the statement that tests whether a part belongs to a building. The braces mark where the text of the question goes. | A clearer statement sorts the parts better. A wrong statement mixes them up. | Keep the default. Keep the braces in your text exactly once. | Report: Limitations and extensions, classification |
| Reset hypotheses | The button restores the default sentences for all questions. | Your edits go away and the tested wording returns. | Click the button after an edit that made answers worse. | Report: Limitations and extensions, classification |
| Mode | The list chooses how the chat model works. Chat answers with a single letter. Embed scores every option by similarity. Hybrid embeds first and asks the chat model only for close calls. | Embed gives a score for every option and loads less. Chat can name a single letter only. Hybrid mixes both and needs the most memory. | Choose Chat to keep the old way. Choose Hybrid for the best local answers. | Report: Limitations and extensions, classification |
| Embedding model | The list chooses the model that turns text into numbers for the similarity score. Larger models need more memory. | A larger choice matches text better and loads slower. | Keep the small default. Choose the larger model when options look mixed up. | Report: Limitations and extensions, classification |
| Embedding temperature | The number sets how sharp the scores are after the similarity step. A low number favours the best option strongly. | A low number gives high confidence to the winner. A high number spreads confidence over many options. | Keep 0.05. Lower it when too many results need review. | Report: Limitations and extensions, classification |
| Hybrid margin | The number sets the gap between the best 2 options. Below the gap the chat model decides. | A higher number asks the chat model more often and costs more time. A lower number trusts the similarity score more. | Keep 0.15. Raise it when close calls go wrong. | Report: Limitations and extensions, classification |
| Custom model URL | The box holds the Hugging Face address of your own compiled chat model. Fill the library address too. | The viewer then uses your own files instead of the list. A wrong address makes the load fail with a message. | Leave the box empty to use the list. Fill both boxes to use your own files. | Report: Limitations and extensions, classification |
| Custom library URL | The box holds the address of the compiled WebGPU library of your chat model. The library runs as code in this page. | A trusted file works like the ones in the list. An unknown file can run harmful code. | Use a library only from a source that you trust. Fill the model address too. | Report: Limitations and extensions, classification |
| Import Throughline list | The button loads a Throughline Discipline code list from a JSON file of its entries. The list becomes the schema. | The labels switch to the codes of your company standards. Old results go away because the codes changed. | Click the button. Choose your export. Read the notes under the buttons. | Report: Limitations and extensions, classification |
| Export Throughline JSON | The button saves the results in the shape of a Throughline code list. Each part gets a discipline code. The sub-discipline and the division go in the attributes. | Your results go to the company system with codes it knows. The file lists codes that your company lacks. | Run the classification first. Click the button. Load the file into Throughline. | Report: Limitations and extensions, classification |
| Load schema file | The button loads your own list of codes from a JSON file. The file must have the schema xray-classification-schema/1. | The labels switch to your own codes and names. Old results go away because the codes changed. | Click the button. Choose your file. Read the message under the button when the file is wrong. | Report: Limitations and extensions, classification |
| Use built-in schema | The button goes back to the Throughline-aligned default list of codes. | The labels return to the default codes of the viewer. Your own list stays on disk. | Click the button to leave your own codes. | Report: Limitations and extensions, classification |
| Minimum confidence | The number sets the lowest confidence that needs no review. The schema gives the first value. | A higher number marks more parts for a second look. A lower number trusts more answers. | Keep 0.6. Raise it for a strict check. | Report: Limitations and extensions, classification |
| Write properties to the model | The switch writes each result as properties of the element, under the property set name of the schema. | On: search, queries and sums can use the labels. Off: the labels stay in the table only. | Keep it on to search by discipline. Turn it off to keep the elements clean. | Report: Limitations and extensions, classification |
| Rules and model | The list chooses how the fixed rules and the answering service work together. A certain rule can decide a part completely. Otherwise every part goes to the service. | The first choice answers clear parts at once. The service labels only the rest. The other choice sends every part out. | Keep Rules where certain. Choose the service for everything to test it on its own. | Report: Limitations and extensions, classification |
| Classify selection | The button labels the selected elements. | Only the parts that you picked get a trade, and the table fills with them. | Select elements. Click the button. | Report: Limitations and extensions, classification |
| Classify all | The button labels every element of the model. | Every part of the building gets a trade. A big building can need many calls. | Read the estimate above the button. Click the button. | Report: Limitations and extensions, classification |
| Stop | The button stops the run after the calls that are in flight. | The work ends soon and finished parts keep their labels. | Click the button to end a long run. | Report: Limitations and extensions, classification |
| Chip: Results | The chips filter the table. Low confidence shows results below the minimum. Needs review shows marked results. | The table shrinks to the parts that need your eyes. | Click a chip to filter. Click it again to remove the filter. | Report: Limitations and extensions, classification |
| Schedule table | The table lists a row for each result. The columns show the codes, the confidence, the 2 likeliest disciplines and the source. | You see what each part got and how sure the answer is. A click on a row picks the part. | Click a row to select the element. Click the pencil to correct it. | Report: Limitations and extensions, classification |
| Column: Element | The column gives the name of the element. | It tells you which part the row is about. | Read the name. Click the row to find the part. | Report: Limitations and extensions, classification |
| Column: Disc. | The column gives the discipline code, such as MEC or STR. | It shows the trade that owns the part. | Hover over the code to read its full name. | Report: Limitations and extensions, classification |
| Column: Sub | The column gives the sub-discipline code. | It narrows the trade down to a kind of work. | Hover over the code to read its full name. | Report: Limitations and extensions, classification |
| Column: Div. | The column gives the MasterFormat division number. | It shows the part of the building contract that covers the part. An empty cell means no division. | Hover over the number to read the division title. | Report: Limitations and extensions, classification |
| Column: Conf. | The column gives the lowest confidence of the answers for the row. | A low number means that the answer is unsure. Amber means that the row needs review. | Look at amber rows first. | Report: Limitations and extensions, classification |
| Column: Top 2 | The column gives the 2 most likely disciplines with their probabilities. | Two close numbers mean that the choice is hard. | Compare the 2 numbers. Correct the row when the second code is right. | Report: Limitations and extensions, classification |
| Column: Source | The column tells where the answer came from. The source is rules, cache, model or manual. | It shows whether a fixed rule, a stored decision, a language model or a person made the answer. | Hover over the cell to read the model id or the rule reason. | Report: Limitations and extensions, classification |
| Column: Edit | The column holds a pencil button for each row. | The pencil opens a small form for that part. | Click the pencil to correct a row. | Report: Limitations and extensions, classification |
| Override discipline | The list sets the discipline of an element by hand. | Your choice replaces the answer of the rules and the language model for this part. | Choose a discipline. Click Apply override. | Report: Limitations and extensions, classification |
| Override sub-discipline | The list sets the sub-discipline by hand. It offers the sub-codes of the chosen discipline. | Your choice narrows the trade down for this part only. | Choose a discipline first. Then choose a sub-discipline. | Report: Limitations and extensions, classification |
| Override division | The list sets the MasterFormat division by hand. | Your choice puts the part in a section of the building contract. | Choose a division or none. Click Apply override. | Report: Limitations and extensions, classification |
| Apply override | The button keeps your codes for the element. The source becomes manual and wins over every other source. | The part keeps your answer after every new run. | Choose the codes. Click the button. | Report: Limitations and extensions, classification |
| Remove override | The button deletes the manual result of the element. | Your correction goes away. The part waits for the next run. | Click the button to take back a correction. | Report: Limitations and extensions, classification |
| Cancel | The button closes the form without a change. | No change happens and the form disappears. | Click the button to leave the form. | Report: Limitations and extensions, classification |
| Colour by | The list tints each element by an answer of the classifier, or by its source file. The legend lists the colours and counts. | The picture shows each answer as a hue, so the trades or the places stand out at a glance. Off brings back the first look. | Pick Trade or another answer after a run. Pick Source file to tell the files of a joined model apart. Pick Off to see the model colours. | Report: Limitations and extensions, classification |
| Confidence shading | The switch washes out the elements that need review. It works with any Colour by choice. | Doubtful parts look pale and grey while sure parts keep a strong colour. Weak areas show at a glance. | Turn it on after a run. Turn it off to see full colours. | Report: Limitations and extensions, classification |
| Legend row | The row stands for a colour of the legend. It shows the count and the share that needs review. | Click and only those parts stay in the picture. Click again and everything returns. | Click the row to show only its parts. Click Hide to remove them. Click +set to save them. | Report: Limitations and extensions, classification |
| Select needs review | The button selects every element that is marked for review. | The uncertain parts light up in the picture, so you can look at them in turn. | Click the button. Step through the parts with the keyboard. | Report: Limitations and extensions, classification |
| Save needs-review set | The button opens the set editor with a query for the elements that need review. The set updates when you reopen it. | You get a named list of the uncertain parts in the side tab, ready to reuse. | Click the button. Confirm the name in the editor. | Report: Limitations and extensions, classification |
| Export CSV | The button saves the results as a CSV file with a row for each element. | You get a sheet that opens in a spreadsheet program, with the codes and the 2 best answers. | Click the button. Open the file in your spreadsheet program. | Report: Limitations and extensions, classification |
| Export JSON | The button saves the results and the run statistics as a JSON file. | You get a file with every probability for other programs to read. | Click the button. Read the file in your own scripts. | Report: Limitations and extensions, classification |
| Clear results | The button removes the results and the properties that the tool wrote. Manual results stay. | The labels vanish from search and from the table. Your own corrections stay. | Click the button before a new run with other settings. | Report: Limitations and extensions, classification |
| Clear cache | The button deletes the stored decisions of this model. | The next run asks the provider again for every group of similar parts. | Click the button after you change the provider. | Report: Limitations and extensions, classification |
| Pictures (heading) | The heading starts the section for the pictures of the element. A model that reads images gets them with the question. | The block below sets what the model sees besides the text, and shows the same images for the selected part. | Read the block. Turn the pictures on only for a model that reads images. | Report: Limitations and extensions, classification |
| Shape (heading) | The heading starts the section for the shape of the part as text. The model reads it as drawing code or as a short text of numbers. | The block below sets what form data goes into the request, and shows the same data for the selected part. | Read the block. Turn on the numbers for any provider. Turn on the drawing code for Jev or d3-edge. | Report: Limitations and extensions, classification |
| Send shape as vector (SVG) | The switch adds the shape of the part to the request as SVG markup. SVG is a plain drawing format in metres. | On: the model reads plan and side outlines of the part. This costs extra tokens for every question. Only Jev and d3-edge read it. | Keep it off for the fastest run. Turn it on for parts that look alike by name. | Report: Limitations and extensions, classification |
| Send shape as numbers (one line) | The switch adds a short text of numbers to the request. It gives the box sides, the volume, the direction and the height above the storey. | On: every provider reads the text, also the small local models. It costs about 50 tokens. New text gives new answers, not saved answers. | Turn it on when names and properties do not tell a bar from a slab. | Report: Limitations and extensions, classification |
| Add the element in its bounding box | The switch adds the part inside its own box, with the outlines of nearby parts cut at the box. | On: the model sees the neighbours by type and tag, but never their answers. It reads more tokens. Off: it reads the part alone. | Turn it on when the place of a part tells what it is. Keep it off for a small request. | Report: Limitations and extensions, classification |
| Calibration (heading) | The heading starts the section for the scaling of the confidence. The scaling has a separate temperature for each question. | The block below makes the confidence match how often the answers are right, so good answers need no review. | Read the block. Click Calibrate on rules when the model is new to you. | Report: Limitations and extensions, classification |
| Backend | The list chooses where d3-edge runs. In the browser uses WebGPU and downloads the model. Endpoint calls a server that has a Jev style API. | The browser choice works offline after the download. It reads pictures only with an export that has a vision graph. The server choice can send pictures. | Choose Endpoint when you run vllm-sr serve. Choose In the browser to stay offline. | Report: Limitations and extensions, classification |
| Run on | The list chooses the device for d3-edge in the browser. Auto needs WebGPU with 16-bit floats. WASM runs on the processor and needs a lot of memory. | Auto refuses to start when the graphics card cannot take the model. WASM starts but is very slow. | Keep Auto. Choose WASM only to test on a computer with no usable graphics card. | Report: Limitations and extensions, classification |
| Model repository | The box holds a Hugging Face repository of ONNX files, or the web address of a folder with them. The viewer checks the manifest first. | A wrong name makes the check fail with a message. No large file arrives until the check is good. | Keep warsang/d3-edge-web for text. Type the address of your own export folder to read pictures too. | Report: Limitations and extensions, classification |
| Revision | The box holds the commit of the repository. A commit hash pins the files, so the answers stay repeatable. For a folder address it is only a label. | A fixed commit keeps the files the same from day to day. A branch name can bring new files without notice. | Keep the pinned hash. Type a new hash only after you check the new files. Change the label when you export again to the same folder. | Report: Limitations and extensions, classification |
| File address | The box holds the web address that serves the model files. Use another address for a mirror or your own proxy. | A bad link makes every download fail with a message. A mirror can work when the main site does not answer. | Keep the default. Type the address of your mirror when the main site does not answer. | Report: Limitations and extensions, classification |
| Download model | The button confirms the download of the model files. The text above it gives the size. | The files come to this device once and stay in the browser. The browser fetches nothing before you click. | Read the size. Click the button to download and test. Click Cancel to keep the disk free. | Report: Limitations and extensions, classification |
| Images | The list chooses the pictures. The element alone, the element in its bounding box with nearby parts in grey, or both. | With Off the model reads text only. With both it gets the element alone first, then the element in its surroundings. | Choose Both pictures when the text is thin. Keep Off for the fastest run. | Report: Limitations and extensions, classification |
| Picture style | The list chooses how the pictures are drawn. Render is shaded. Line drawing is black lines on white, with no shading. | Lines alone make a small file and show the outline of the shape. Soft light shows the surface and the colour of the part. | Keep Render to start. Try Line drawing when the shape of the part matters more than its surface. | Report: Limitations and extensions, classification |
| Add a plan view | The switch adds a second picture of the element alone, seen from above. | On: the request grows by one picture and the model sees the footprint of the part. Off: the model gets the axonometric picture only. | Turn it on for flat parts such as slabs. Keep it off for the fastest run. | Report: Limitations and extensions, classification |
| Box margin (%) | The number sets how far the box around the element grows, in percent of its longest side. The box never grows less than 0.5 m. | A larger number shows more of the surroundings. A smaller number shows only the parts that touch the element. | Keep 25. Raise it to show more of the room around a small part. | Report: Limitations and extensions, classification |
| Image size | The number sets the width and height of each picture in pixels, from 256 to 512 in steps of 32. | A larger picture shows more detail. A smaller picture is faster and cheaper to send. | Keep 384. Raise it for small parts. Lower it for a slow link. | Report: Limitations and extensions, classification |
| Send images to Jev | The switch lets the viewer send the pictures to a Jev endpoint. The feature is untested, because Jev is not known to read images. | On: each request grows by the size of the pictures. Off: the endpoint gets text only, as before. | Keep it off. Turn it on only for a server that reads images. | Report: Limitations and extensions, classification |
| Calibration | The list chooses the scaling of the confidence. Auto uses numbers shipped for the model. Fitted uses numbers from your model. Manual uses your numbers. Off keeps the raw answer. | Without scaling, most answers look unsure and wait for review. With scaling, the confidence follows how often the answers are right. | Keep Auto. Click Calibrate on rules to switch to Fitted. Choose Off to compare. | Report: Limitations and extensions, classification |
| Temperature: discipline | The number scales the confidence of the discipline answer. A number below 1 sharpens it. A number above 1 flattens it. | The chosen label never changes. Only the shown confidence and the review flag change. | Type a number from 0.05 to 50. Check the table after the change. | Report: Limitations and extensions, classification |
| Temperature: sub-discipline | The number scales the confidence of the sub-discipline answer. A number below 1 sharpens it. A number above 1 flattens it. | The chosen label never changes. Only the shown confidence and the review flag change. | Type a number from 0.05 to 50. Check the table after the change. | Report: Limitations and extensions, classification |
| Temperature: division | The number scales the confidence of the MasterFormat division answer. A number below 1 sharpens it. A number above 1 flattens it. | The chosen label never changes. Only the shown confidence and the review flag change. | Type a number from 0.05 to 50. Check the table after the change. | Report: Limitations and extensions, classification |
| Temperature: building | The number scales the confidence of the yes or no answer about the building. A number below 1 sharpens it. A number above 1 flattens it. | The answer never flips at 0.5. Only the distance from 0.5 changes. | Type a number from 0.05 to 50. Check the table after the change. | Report: Limitations and extensions, classification |
| Calibrate on rules | The button fits a temperature for each question. It uses the parts that the rules label with confidence as proxy labels. | The model runs once for each kind of part. Afterwards the table shows the numbers before and after for a held-out share. | Click the button on a model with many parts that the rules know. Read the table. A rule can be wrong. | Report: Limitations and extensions, classification |
| Forget fit | The button deletes the fitted temperatures of the chosen model from this browser. | The list then falls back to the shipped numbers. Stored answers stay. | Click the button before you fit again on other data. | Report: Limitations and extensions, classification |
| Status line | The line shows the last message, such as the number of results and calls. | It tells you what happened and whether something failed. | Read the line after each run. | Report: Limitations and extensions, classification |
| Answer mode | The list chooses what happens when the file and our other sources disagree. The file holds its own values, its material and the labels that its author added. | The first choice keeps the label of earlier versions. The second lets every source vote and takes the label with the most support. A strong disagreement needs review. Both choices mark the difference on the part. | Keep the first choice for repeatable results. Choose the second to let the labels of the author weigh in, then open the list of differences. | Report: Limitations and extensions, classification |
| IFC property conflicts | The button lists where the file holds a value or a label that differs from our label. | You get a table by question, with both values, the kind of part and a count. A click on a row selects those parts. The saved list holds only identifiers and values of the model. | Click the button after a run. Click a row to select the parts. Click Save CSV to share the list. | Report: Limitations and extensions, classification |

## Configuratio

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
|  | The folder loads, saves and resets the settings of the viewer as a single file in JSON or YAML. | These buttons bring a whole set of settings in from a file. They also write yours out for other people. | Save the settings before a check round. Load the file on each machine to get the same results. | Report: Onboarding checklist |

## Configuration

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| Status | The line shows the name, the version and the short hash of the loaded file. It adds the word modified after a change. | You see which file the settings came from, and a note when you changed something since then. | Read the line before a check round. Compare the short hash with the hash of your team. | Report: Onboarding checklist |
| Load configuration… | The button reads a settings file, or several files that refer to each other, and applies every section it knows. | Pick one or more files and the viewer changes to the settings in them. A window lists what it left out. | Pick the main file together with the files it refers to. Read the list of skipped parts. | Report: Onboarding checklist |
| Load folder… | The button reads every settings file in a folder, so that references between the files resolve. | Pick a directory and the viewer takes the settings from the files inside it. A window lists what it left out. | Pick the directory that holds the main file and the files it refers to. | Report: Onboarding checklist |
| Save configuration… | The button writes the settings to a file. It never writes keys, tokens or reviewer names. | A small window lets you tick what to keep. Your browser then downloads a text file that you can share. | Tick only the sections that others need. Tick the single file box when the file must travel alone. | Report: Onboarding checklist |
| Reset to defaults | The button puts the settings that a configuration holds back to their defaults. It forgets the loaded file. | Every setting returns to the value it had at the start. The note about the loaded file clears. | Click the button to leave a loaded setup. Save your settings first. | Report: Parameters and defaults |
| Restore last loaded | The button loads again the file that this browser kept from your last load. | The viewer takes back the settings of the file you used before. The button does little when no file exists. | Click the button after you reopen the page. Check the status line afterwards. | Report: Onboarding checklist |

## Views panel

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| Drawings | The area below the list holds the detail of a view with drawings, the sheet pages and the file button. | This part shows the note, the exports and the marks of the item you picked. | Click a view with drawings in the list. Read or change it here. | Report: Appendix J, Coordination tools |

## Simplif

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
|  | The folder holds tools that make the model lighter. Each tool previews its change before it applies it. | These tools shrink the model. You see the numbers first, and you can undo every step. | Preview a tool, read the counts, then click Apply. Click Save cleaned model to write the result. | Report: Appendix H, Model cleanup |

## Decimate mes

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
|  | The folder reduces the triangles of each element. It keeps the outline and the sharp edges. | This tool makes curved parts coarser so the file gets smaller. Flat parts and corners stay as they are. | Set a target ratio or a max error. Click Preview, then Apply. | Report: Appendix H, Model cleanup |

## Small detail

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
|  | The folder removes elements below a size or volume limit, and optionally loose pieces inside larger elements. | This tool takes away tiny parts such as bolts and screws that add size but little to the picture. | Set the limits and the class filter. Click Preview, then Apply. | Report: Appendix H, Model cleanup |

## Hidden interio

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
|  | The folder finds elements that nothing outside can see. It shoots lines from many points on each element and keeps any element with a single open line. | This tool finds parts sealed deep inside others, such as a pipe inside a solid wall. | Click Preview and check the tint. Click Apply to remove the tinted elements. | Report: Appendix H, Model cleanup |

## Instance

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
|  | The folder finds repeats of a shape. The saved file stores the shape once and places it many times. | This tool makes the file smaller when the model has many identical parts, such as columns or chairs. | Click Preview to see the savings. Click Apply to stage the repeats. | Report: Appendix H, Model cleanup |

## Weld and clea

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
|  | The folder joins vertices that lie on the same spot and drops empty or doubled triangles. | This tool tidies the mesh of each element. The picture stays the same and the file shrinks a little. | Set the weld distance. Click Preview, then Apply. | Report: Appendix H, Model cleanup |

## Simplify

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| Simplify status | The read-only field shows the result of the last simplification step and what is staged for the saved file. | A short text tells you what changed and how much lighter the model got. | Read the line after each step. | Report: Appendix H, Model cleanup |
| Cancel run | The button stops a preview that is still running. The model stays as it was. | Click and a long job stops at the next small break. | Click the button when a preview takes too long. | Report: Appendix H, Model cleanup |
| Undo simplification | The button drops every staged change of the simplify tools and shows the removed elements again. | Click and the model returns to the state before you applied the tools. | Click the button to start the simplify steps again. | Report: Appendix H, Model cleanup |
| strip property data | The switch leaves the element names and properties out of the saved glb. The GlobalId and the class stay. | On: the file is smaller and hover cards show less. Off: hover cards keep the full details. | Turn the switch on when the file must be as small as possible. | Report: Appendix H, Model cleanup |

## Decimate mesh

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| mode | The list picks how far each element is reduced. The choices are target ratio and max error. | One choice cuts a fixed share of the triangles. The other cuts as much as a fixed shape change allows. | Select target ratio for a clear size goal. Select max error to protect fine shapes. | Report: Appendix H, Model cleanup |
| target ratio | The slider sets the share of triangles that each element keeps. The value 0.5 keeps half. | Move the slider left and parts get coarse and light. Move it right and they keep more detail. | Start at 0.5. Click Preview and check the counts. | Report: Appendix H, Model cleanup |
| max error (m) | The slider sets how far the new surface may move from the old surface. The length unit list sets the unit. | Move the slider right and parts may change shape more for a lighter file. At 0 nothing changes. | Select 10 mm for most buildings. Click Preview and check the counts. | Report: Appendix H, Model cleanup |
| skip below (triangles) | The slider sets the smallest element that the tool touches. An element below the value stays as it is. | Move the slider right and more simple parts stay untouched. Move it left and every part gets reduced. | Increase the value to leave boxes and simple parts alone. | Report: Appendix H, Model cleanup |
| sharp edge angle | The slider sets the bend at which an edge counts as sharp. The tool keeps sharp edges and outlines in place. | Move the slider left and more outlines stay fixed, so parts look crisp. Move it right and more outlines can soften. | Keep 30 degrees for most models. Decrease the value to protect rounded corners. | Report: Appendix H, Model cleanup |
| Preview | The button runs the decimation on all elements without changing them, then tints the elements that would change. | Click and the pink parts show what gets coarser. The counts show the saving. | Set the options first. Click the button and read the status line. | Report: Appendix H, Model cleanup |
| Apply | The button stages the previewed reduction for the saved file. | Click and the file you save gets the lighter shapes. Your picture stays as it is. | Click Preview first. Click the button when the counts look right. | Report: Appendix H, Model cleanup |

## Small details

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| max size (m) | The slider sets the largest side that a small detail may have. The length unit list sets the unit. | Move the slider right and bigger bits count as debris. Move it left and only specks do. | Increase the value to remove more bolts and fittings. The default is 50 mm. | Report: Appendix H, Model cleanup |
| max volume (m³) | The slider sets the box volume below which an element counts as a small detail. The value 0 switches the test off. | Move the slider right and bulkier bits count as debris. At 0 only the size limit counts. | Set a volume for parts that are short but thick. Keep 0 for the size limit only. | Report: Appendix H, Model cleanup |
| class filter | The list limits the tool to certain classes. The choices are any class and fasteners and accessories. | One choice looks at every part. The other looks only at bolts, screws and add-ons. | Select fasteners and accessories to keep other small parts safe. | Report: Appendix H, Model cleanup |
| cut loose pieces | The switch also cuts separate pieces smaller than the size limit out of larger elements. | On: stray bits inside a part vanish, and the part stays. Off: only whole parts can go. | Turn the switch on for parts that hold bolts as part of their mesh. | Report: Appendix H, Model cleanup |
| Preview | The button finds the small details without changing the model and tints them. | Click and the pink parts show what goes. | Set the limits first. Click the button and read the status line. | Report: Appendix H, Model cleanup |
| Apply | The button hides the small details and removes them from the saved file. | Click and the tiny parts vanish from the picture and from the file you save. | Click Preview first. Click Restore cleanup to bring them back. | Report: Appendix H, Model cleanup |

## Hidden interior

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| rays per point | The slider sets how many directions the tool tries from each point. More directions find more openings. | Move the slider right and the check gets stricter and slower. Move it left and it gets quick and rough. | Keep 16 for a first try. Increase the value before you apply a large removal. | Report: Appendix H, Model cleanup |
| points per element | The slider sets how many points on each element the tool tries. | Move the slider right and the check looks at more spots of each part, so fewer parts count as sealed. | Keep 6 for a first try. Increase the value for large or odd shapes. | Report: Appendix H, Model cleanup |
| Preview | The button finds elements that no line from outside reaches and tints them. Windows do not block a line. | Click and the pink parts show what sits sealed inside others. | Click the button and check the tint. Use Select matches when a part hides inside a wall. | Report: Appendix H, Model cleanup |
| Apply | The button hides the enclosed elements and removes them from the saved file. | Click and the sealed parts vanish from the picture and from the file you save. | Click Preview first. Click Restore cleanup to bring them back. | Report: Appendix H, Model cleanup |

## Instances

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| Preview | The button finds elements with identical shape and colour, even when they are moved or turned. It shows the saving. | Click and the pink parts are repeats. The counts show how much lighter the file gets. | Click the button and read the status line. | Report: Appendix H, Model cleanup |
| Apply | The button stages the repeats as instances for the saved file. Every element keeps its own node and its GlobalId. | Click and the saved file stores each shape once. Your picture stays as it is. | Click Preview first. Apply the other tools before you save. | Report: Appendix H, Model cleanup |

## Weld and clean

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| weld distance (m) | The slider sets the distance below which a pair of vertices join to a single vertex. The length unit list sets the unit. | Move the slider right and more points merge, which makes the file smaller. At 0 only exact matches join. | Keep 0.1 mm for most models. Increase the value for rough meshes. | Report: Appendix H, Model cleanup |
| drop degenerate | The switch drops triangles that have no area or that use the same vertex twice. | On: broken slivers are cut from the mesh. Off: they stay in the file. | Keep the switch on for most models. | Report: Appendix H, Model cleanup |
| drop duplicate faces | The switch drops a triangle that repeats another triangle on the same spot. A single copy stays. | On: doubled triangles stop flickering and the file gets smaller. Off: doubled triangles stay. | Keep the switch on for most models. | Report: Appendix H, Model cleanup |
| Preview | The button tidies every element in a trial run and tints the ones that would change. | Click and the pink parts show where the mesh has loose or doubled pieces. | Set the weld distance first. Click the button and read the status line. | Report: Appendix H, Model cleanup |
| Apply | The button stages the tidy meshes for the saved file. | Click and the file you save gets the tidied shapes. Your picture stays as it is. | Click Preview first. Click the button when the counts look right. | Report: Appendix H, Model cleanup |

## Search bar

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| Search box | The text box finds objects, commands, presets, saved views, sets and settings. It also runs a WHERE query and quantity sums. | Type a few letters and a ranked list opens below. A query shows how many objects match. A sum shows a total. | Press the slash key or Ctrl+K. Type a name, a class or a setting. Start with where to run a query. Start with count or sum for a total. Press Enter to act. | Report: Appendix I, Presets and keyboard |
| Quantity card | The card shows the short answer of a count or sum from the search box. The console holds the details. | A small see-through note appears under the top box with the total. It fades by itself after a few seconds. | Read the total. Keep the pointer on the card to keep it. Click the card to copy the text. Press Escape to close it. | Report: Appendix I, Presets and keyboard |
| Search button | The button opens the text box on a small screen. The box then fills the width. | Tap it and a field for typing opens across the full top edge. | Tap the magnifier icon. Type a word. | Report: Appendix I, Presets and keyboard |
| Result row | The row names a match. A click acts on it, and Shift adds an object to the selection. | Click an item and the viewer does the job at once. An object under the pointer lights up in the picture. | Click the row or press Enter on it. Hold Shift to add an object to the selection. | Report: Appendix I, Presets and keyboard |

## Release notes

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| Card | The card lists what is new in this version of the viewer. It shows once, at the first start of a new version. | A small box appears in the corner of the picture and tells you about the new things you can do. | Read the lines. Press Escape or click Dismiss to close the card. | Report: Onboarding checklist |
| Dismiss | The button closes the card of new features. Escape does the same. | Click and the small box goes away. It stays away until the next version. | Click the button or press Escape. | Report: Onboarding checklist |
| Show all changes | The link opens a window with the lines of every version, newest first. | Click and a window lists what each earlier version brought, with its date. | Click the link. Scroll the list. Press Escape to close it. | Report: Onboarding checklist |
| Changes list | The list names each version with its date and the changes it brought. | This part lets you look back at what each version added, from the newest to the oldest. | Scroll the list with the wheel or the arrow keys. | Report: Onboarding checklist |
| Close | The button closes the window with the list of changes. Escape does the same. | Click and the window goes away, and you can work on the picture again. | Click the button or press Escape. | Report: Onboarding checklist |

## Status ba

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
|  | The bar shows the model, the x-ray state, the bucket counts, the element under the pointer and the frame time. | This thin line at the bottom tells you what you look at and how fast the picture draws. Red text is a message. | Rest the pointer on the line for all details. Click the info button or the model name for the model credits. | Report: Onboarding checklist |

## Status bar

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| Model name | The segment names the model and counts its elements. A click opens the details and the credits of the models. | It tells you which building you look at and how many parts it has. Click it to see where it comes from. | Click the segment to read the credits of the built-in models. | Report: Onboarding checklist |
| Details button | The button opens a panel with the timings of Algorithm 1 and 2, the ray count and the model credits. | Click it and a small box opens with every number and the source of each demo building. | Click the button to open the box. Click it again or outside the box to close it. | Report: Algorithm 2 |
| Dismiss button | The button removes the red message from the bar. | Click the cross and the red text goes away. The rest stays as it is. | Click the cross after you read the message. | Report: Onboarding checklist |

## Review walk

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| By element | The choice shows a card for each part. A single table holds every question about it: the class, the facets and the concrete sets. | You check a part once and see which answers are sure. A part counts as verified when no answer is left in doubt. | Choose By element in the Show list. Press Enter to take the answers and the arrows to move between questions. | Report: Limitations and extensions, classification |
| Card row | The line holds a question about the part, with its answer, confidence, source and the sources that said so. | Answers in doubt stand out and automatic ones fade. A click or the arrow keys pick the line you work on. | Click a line. Then press 1 to confirm it, 2 to 9 to take a candidate or E to pick by hand. | Report: Limitations and extensions, classification |
| Accept card | The button takes every answer in doubt, and each you changed, as pending changes. The class is always taken. | You get one pending entry per part. Automatic answers stay untouched unless you changed them. Undo takes the whole entry back. | Click the button or press Enter. Then click Commit in the footer to write the changes to the log. | Report: Limitations and extensions, classification |
| Accept like this | The button takes the answers for every part with the same signature and the same answers in every line. | You settle a whole group in one step. Each part keeps its own pending entry, so you can undo one at a time. | Check the answers on screen first. Then click the button or press A. | Report: Limitations and extensions, classification |

## 4D tab

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| Section Values | The section lists the known locations, trades and zones. | You edit the names and colours that you can give to parts. | Open the section. Pick an attribute. Edit the list. | Report: Limitations and extensions, 4D mapping |
| Section Assign | The section gives a chosen value to parts. | Parts get their label from the selection, a query, a level or a set. | Type a value. Pick the parts. Click the button for that choice. | Report: Limitations and extensions, 4D mapping |
| Section Suggest | The section proposes labels with a confidence and reasons. | You review ready-made answers instead of typing every label. | Press Suggest. Read the reasons. Accept the ones that fit. | Report: Limitations and extensions, 4D mapping |
| Section Coverage | The section counts the parts with and without each label. | You see what is still missing and colour the model by label. | Open the section. Click Select without to find the gaps. | Report: Limitations and extensions, 4D mapping |
| Section Import and Export | The section moves labels to a file and back. | You hand labels to a database or another team and take them back. | Export to hand the labels over. Import to bring labels back. | Report: Limitations and extensions, 4D mapping |
| Attribute | The buttons pick which label you work on: location, trade or zone. | The lists and the buttons below change to match your pick. | Click Location, Trade or Zone. | Report: Limitations and extensions, 4D mapping |
| New value | The box takes the name of a new value for the chosen attribute. | The name you type becomes a choice in all the lists. | Type a name. Press Enter or click Add. | Report: Limitations and extensions, 4D mapping |
| Add value | The button adds the name in the box to the list. | The name appears as a choice to give to parts. | Type a name in the box. Click the button. | Report: Limitations and extensions, 4D mapping |
| Seed from model | The button reads storey names, zone groups and classifier trades from the model and lists them. | The lists fill with names that the building already holds. | Click the button after you open a model or run the classifier. | Report: Limitations and extensions, 4D mapping |
| Value to assign | The box holds the value that the buttons below give to parts. | Each button below uses this text as the label. | Type a name or pick a listed name. | Report: Limitations and extensions, 4D mapping |
| Assign to selection | The button gives the value to all selected parts. | The chosen parts take the label at once. | Select parts in the view. Type a value. Click the button. | Report: Limitations and extensions, 4D mapping |
| Clear from selection | The button removes the label of the chosen attribute from the selected parts. | The parts lose that label and show up as missing in the counts. | Select parts. Click the button. | Report: Limitations and extensions, 4D mapping |
| Query text | The box takes a criteria query that picks parts, such as class = IfcSlab. | The count beside the box shows how many parts match. They glow orange in the view. | Type a criteria query. Check the count and the orange parts. | Report: Limitations and extensions, 4D mapping |
| Assign to query | The button gives the value to every part that the query picks. | All matching parts take the label in a single step. | Type a value and a query. Click the button. | Report: Limitations and extensions, 4D mapping |
| Storey | The list picks a storey of the model. | The parts of that level glow in the view. | Pick a storey name. | Report: Limitations and extensions, 4D mapping |
| Assign to storey | The button gives the value to every part of the picked storey. | All parts on that level take the label together. | Pick a storey. Type a value. Click the button. | Report: Limitations and extensions, 4D mapping |
| Location from every storey | The button sets the location of each part to the name of its storey. | Each part gets its level name as its place in a single click. | Click the button for a quick start. | Report: Limitations and extensions, 4D mapping |
| Selection set | The list picks a saved selection set. | The parts of that group glow in the view. | Pick a set by name. | Report: Limitations and extensions, 4D mapping |
| Assign to set | The button gives the value to every part of the picked set. | All parts of that group take the label together. | Pick a set. Type a value. Click the button. | Report: Limitations and extensions, 4D mapping |
| Suggest | The button builds proposals for location, zone and trade. It uses the storey, the zone group, the class and the classifier. | A list of ready answers appears with a score and the reasons for each. | Click the button. Review the list below. | Report: Limitations and extensions, 4D mapping |
| Confidence limit | The box sets the lowest confidence that Accept all above takes. | Higher numbers accept fewer answers and keep more for your own check. | Type a number from 0 to 1. | Report: Limitations and extensions, 4D mapping |
| Accept all above | The button accepts every open proposal at or above the confidence limit. | Many labels become final in a single click. The rest stay open. | Set the limit. Click the button. Check the rest by hand. | Report: Limitations and extensions, 4D mapping |
| Proposal | The row shows a proposed label, its confidence and the reasons. | The matching part lights up in the view so you can judge the answer. | Click the row to look at the part. | Report: Limitations and extensions, 4D mapping |
| Accept proposal | The button accepts the proposal and makes it final. | The label counts in the totals and goes into the saved file. | Read the reasons. Click the button. | Report: Limitations and extensions, 4D mapping |
| Reject proposal | The button rejects the proposal. | The answer leaves the list and the part stays without that label. | Click the button when the reasons do not fit. | Report: Limitations and extensions, 4D mapping |
| Show more | The button shows more proposals in the list. | The list grows by another 100 rows. | Click the button. | Report: Limitations and extensions, 4D mapping |
| Class trade table | The table maps an IFC class to a trade. A class and material pair such as IfcBeam:steel wins over the bare class. | Edits here change the work type that the next run proposes. | Open the list. Change a trade. Press Suggest again. | Report: Limitations and extensions, 4D mapping |
| Class name | The box holds the class of the row, or a class and a material text. | Parts of that kind follow the row. | Type a class such as IfcWall. Press Enter. | Report: Limitations and extensions, 4D mapping |
| Class trade | The list picks the trade for the class of the row. | Parts of that kind get this work type in the next proposals. | Pick a trade. | Report: Limitations and extensions, 4D mapping |
| Delete class row | The button removes the row from the table. | Parts of that kind get no work type from the list. | Click the button. | Report: Limitations and extensions, 4D mapping |
| New class | The box takes a class name for a new row. | The rule covers more kinds of parts once you add it. | Type a class such as IfcRoof, or IfcWall:concrete. | Report: Limitations and extensions, 4D mapping |
| Add class row | The button adds a row with the class in the box. | The next proposals follow the new rule. | Type a class. Click the button. Pick its trade. | Report: Limitations and extensions, 4D mapping |
| Colour by | The list colours the model by location, trade or zone. Parts without a label turn grey. | You see gaps and groups at a glance. The normal look returns when you leave. | Pick an attribute. Look for grey parts. | Report: Limitations and extensions, 4D mapping |
| Select unassigned | The button selects all parts that have no accepted label of this attribute. | You can fix the gaps with the buttons in the section Assign. | Click the button. Then give the selected parts a value. | Report: Limitations and extensions, 4D mapping |
| Export assignments | The button writes the labels to a LinkML file. The file holds no reviewer names. | You get a file that a database or another team can read. | Click the button. Keep the file. | Report: Limitations and extensions, 4D mapping |
| Import assignments | The button reads a LinkML file and merges its labels. Newer accepted labels win. | Labels from a database or another team join yours. | Click the button. Pick the file. | Report: Limitations and extensions, 4D mapping |
| Reset assignments | The button removes all labels and values of this model from this browser. | The 4D labels of the model go back to empty. Saved files stay as they are. | Click the button and confirm. | Report: Limitations and extensions, 4D mapping |
| Value colour | The swatch sets the colour of the value in the view. | Parts with that label show this tint when the view uses labels. | Click the swatch. Pick a tint. | Report: Limitations and extensions, 4D mapping |
| Value name | The box shows the name of the value. Edit it to rename the value everywhere. | Parts that carry the old wording switch to the new wording. | Click the box. Type a name. Press Enter. | Report: Limitations and extensions, 4D mapping |
| Delete value | The button removes an unused value from the list. | The name leaves the choices. A name in use cannot go. | Click the button. First clear the label from its parts if the button is grey. | Report: Limitations and extensions, 4D mapping |
| Use value | The button copies the name into the box Value to assign. | The next button below acts on this name. | Click the button, then click a button for the parts. | Report: Limitations and extensions, 4D mapping |
| Save with 4D | The box adds the property set Xray_4D to the saved IFC file. It holds the values and the task codes of accepted links. | Other tools and the schedule link read the labels from the file. Off: the file gets no labels. | Tick the box when you have accepted labels. | Report: Limitations and extensions, 4D mapping |
| Section Schedule | The section loads a schedule file and shows what it holds. It reads P6, Microsoft Project XML and CSV tables. | You see the project, the date of the last update and the number of activities. A file saved with 4D can bring its own plan. A baseline gives the variance view its reference. | Open the section. Click Open schedule. Pick a file. Click Baseline to add an earlier version. | Report: Limitations and extensions, 4D schedule |
| Section Configure | The section tells the viewer how the schedule names the place and the work type of an activity. | The viewer then matches activities to parts of the model by those names. | Pick a source for each attribute. Then map the values. | Report: Limitations and extensions, 4D schedule |
| Section Link | The section matches activities to model parts and shows how well that worked. | You see what share of parts and activities got a match, and what is left over. | Press Link schedule. Check the numbers. Decide on the suggestions. | Report: Limitations and extensions, 4D schedule |
| Section Style | The section sets how the 4D film looks and moves. | Your choices change which parts show, how fast time runs and what the camera does. | Open the section. Change an option. Press Play to see it. | Report: Limitations and extensions, 4D schedule |
| Section Play | The section plays the 4D film, moves to a date and records a video. | Parts appear on screen as work starts, and the date runs along the bar. | Press Play. Drag the date bar to jump in time. | Report: Limitations and extensions, 4D schedule |
| Open schedule | The button opens a schedule file: a P6 export, a Microsoft Project XML or a CSV table. | The viewer finds the format from the content, reads the file and lists the project and its counts below. | Click the button. Pick the file. You can also drop the file on the viewer. | Report: Limitations and extensions, 4D schedule |
| Use the schedule in the model | The button reads the work schedule that the IFC file of the model holds. | A file saved with 4D by this viewer or by another tool carries its tasks, dates and links. You need no separate file. | Click the button. It shows only when the model holds a schedule. | Report: Limitations and extensions, 4D schedule |
| Open baseline | The button opens an earlier version of the schedule as the baseline. | The variance view compares the schedule against it. The viewer pairs activities by their ID. Any of the three formats works. | Open the schedule first. Click Baseline. Pick the file. Then choose the variance view in the Style section. | Report: Limitations and extensions, 4D schedule |
| Clear baseline | The button removes the baseline. | The variance view then compares against the target dates of the schedule. | Click the button. It shows only while a baseline is set. | Report: Limitations and extensions, 4D schedule |
| Schedule project | The list names the projects that the file holds. | The viewer reads only the entry you pick and skips the others. | Pick the entry that matches this model. Click Use project. | Report: Limitations and extensions, 4D schedule |
| Use project | The button reads the picked project of the file. | The summary below fills in at once with the chosen entry. | Pick an entry in the list. Click the button. | Report: Limitations and extensions, 4D schedule |
| Schedule source | The list names the activity code, user field or level of the work breakdown that gives the value. | The viewer reads this entry from every activity to match it with parts. | Pick the entry that holds the place, the work type or the zone. Pick Not used to turn it off. | Report: Limitations and extensions, 4D schedule |
| Value table attribute | The switch chooses which table of names is shown. | The rows below change to list what the schedule says for that kind. | Click Location, Trade or Zone. | Report: Limitations and extensions, 4D schedule |
| Model value | The box gives the model name that matches a schedule name. | Activities with the schedule text look for parts that carry the text you type. | Type a name or pick a name from the list. Leave the box empty to use the same text. | Report: Limitations and extensions, 4D schedule |
| Trade query | The box holds a criteria query that picks the parts of a trade. | The number beside it counts the matching parts, and the parts light up while you edit. | Type a query such as class = 'IfcSlab'. Watch the count. | Report: Limitations and extensions, 4D schedule |
| Existing query | The box holds a query for parts that stand before the job starts. | Parts that match show from the first day, and no activity builds them. | Type a query. Leave the box empty if the job builds every part. | Report: Limitations and extensions, 4D schedule |
| Save configuration | The button keeps the setup in this browser for this model. | The same choices come back when you open the model again. | Click the button after you change the setup. | Report: Limitations and extensions, 4D schedule |
| Export configuration | The button writes the setup to a .4d.json file. | You get a small file that you can share or keep as a backup. | Click the button. Save the file. | Report: Limitations and extensions, 4D schedule |
| Import configuration | The button reads a .4d.json file and replaces the setup. | The sources, tables, queries and style change to those of the file. | Click the button. Pick a .4d.json file. | Report: Limitations and extensions, 4D schedule |
| Link schedule | The button matches the activities to model parts with the names you set. | The numbers below show how many parts and activities found a partner. | Click the button after you set the sources. Click again after each change. | Report: Limitations and extensions, 4D schedule |
| Select unlinked | The button selects the parts that no accepted link builds. | The unmatched parts light up in the model, so you can see where they sit. | Click the button. Then give the selected parts a location or a trade. | Report: Limitations and extensions, 4D schedule |
| Select group | The button selects the parts of a single entry in the list of unmatched parts. | The parts show in the model, so you can judge what they need. | Click the button beside an entry. | Report: Limitations and extensions, 4D schedule |
| Accept link | The button accepts a suggested link between an activity and parts. | The parts then appear in the film at the dates of that activity. | Check the reasons. Click the button when they fit. | Report: Limitations and extensions, 4D schedule |
| Reject link | The button rejects a suggested match. | The activity stays without parts, and the viewer stops suggesting that match. | Click the button when the reasons do not fit. | Report: Limitations and extensions, 4D schedule |
| Reopen link | The button takes back a decision on a link. | The suggestion returns to the list so you can decide again. | Open Decided links. Click the button. | Report: Limitations and extensions, 4D schedule |
| Link row | The row shows an activity, the number of parts and the reasons for the match. | A click selects its parts, so you can check them in the model. | Click the row. | Report: Limitations and extensions, 4D schedule |
| Open report | The button opens the link report in a new window. | You read the coverage, the gaps and the checks on a page that you can print. | Click the button. Allow pop-ups when the browser asks. | Report: Limitations and extensions, 4D schedule |
| Export links | The button writes the links to a LinkML file. | The file keeps your decisions and works with other tools. | Click the button. Save the file. | Report: Limitations and extensions, 4D schedule |
| Import links | The button reads a LinkML file with links. | The matches and the decisions in the file replace those on screen. | Click the button. Pick the file. | Report: Limitations and extensions, 4D schedule |
| Style view | The list picks the dates that the film follows: planned, actual or variance. | The film shows the plan, the work done to date, or the gap between them. | Pick Planned for a plan film. Pick Variance to see late and early work. | Report: Limitations and extensions, 4D schedule |
| Style unbuilt | The list sets how parts look before their work starts. | Hidden parts are absent from the picture. Faint parts show as pale shapes. | Pick Hidden for a clean film. Pick Faint ghost to keep the shape of the building visible. | Report: Limitations and extensions, 4D schedule |
| Style window | The list sets which part of the job the film covers. | A shorter span gives a closer look at the coming weeks. | Pick The whole job, Look ahead or Date range. | Report: Limitations and extensions, 4D schedule |
| Style weeks | The box sets how many weeks the look ahead covers. | A small number shows the days just ahead. A large number covers more of the job. | Type a number of weeks. The count starts on the data date. | Report: Limitations and extensions, 4D schedule |
| Style range from | The box sets the first day of the date range. | The film starts on this day, and parts built before it show as done. | Pick a date. | Report: Limitations and extensions, 4D schedule |
| Style range to | The box sets the last day of the date range. | The film ends on this day, and later work stays out of the picture. | Pick a date. | Report: Limitations and extensions, 4D schedule |
| Style pace mode | The list chooses how the length of the film is set. | You can fix the total time, or fix how many days run by each second. | Pick Length in seconds for a fixed film. Pick Days per second for a steady speed. | Report: Limitations and extensions, 4D schedule |
| Style pace value | The box holds the film length in seconds, or the days that pass each second. | A larger length slows the film. A larger day count speeds it up. | Type a number. | Report: Limitations and extensions, 4D schedule |
| Style pace | The list sets how time runs: fixed or warp. | Fixed time runs at one speed. Warp gives busy weeks more screen time. | Pick Warp for a lively film. Pick Fixed for a steady speed. | Report: Limitations and extensions, 4D schedule |
| Style camera | The list sets the camera: director, fixed or none. | The director moves to the work. Fixed keeps the view that you have now. | Pick Fixed to keep your own view. Pick Director to follow the work. | Report: Limitations and extensions, 4D schedule |
| Style explode | The list lets the film spread storeys apart. | Auto spreads levels when work sits on many levels. The other choice spreads levels around the level that is going up. Off keeps a still building. | Pick Each floor apart to see every floor on its own. Pick Off for a still building. | Report: Limitations and extensions, 4D schedule |
| Style finale | The list adds a closing shot after the last work. | The first choice glides toward the finished building, then circles it a quarter turn under a caption. The second only circles. None ends the film at the last work. | Pick Dolly in, then orbit for a closing shot. The director camera must be on. | Report: Limitations and extensions, 4D schedule |
| Style zone camera | The list picks a saved view for a level. | When all the work in view lies on this level, the view glides to the saved one. Automatic lets the film frame the work. | Pick a view from the Views tab. Leave Automatic to let the director choose. | Report: Limitations and extensions, 4D schedule |
| Style fade in | The box sets how many seconds a new part takes to appear. | A longer time lets new parts melt into view. Zero makes them show at once. | Type a number of seconds. Tick Auto to let the film choose. | Report: Limitations and extensions, 4D schedule |
| Style fade auto | The box lets the film choose how long a new part takes to appear. | New parts come in quickly, in about a tenth of their work time. | Tick the box for the usual time. Clear it to type your own time. | Report: Limitations and extensions, 4D schedule |
| Style issues in film | The box keeps issue pins and drawings on screen while the film plays. | Off, the picture stays clean of markers and sketches. On, they stay in view. | Tick the box when the pins and sketches belong in the show. | Report: Limitations and extensions, 4D schedule |
| Section Site progress | The section records what is built on site. | The film, the variance view and the S-curve then use the records over the P6 schedule. | Select elements or pick an activity. Mark them. Press Play. | Report: Limitations and extensions, 4D schedule |
| Site progress apply | The box lays the site records over the P6 schedule. | On, the plan uses the field dates and figures. Off, the plan shows the P6 schedule alone. | Tick the box to see site progress. Clear it to compare. | Report: Limitations and extensions, 4D schedule |
| Site progress target | The list says what the marking goes to. | The first entry is the elements selected in 3D. The others are activities. | Pick the activity, or keep the first entry and select in 3D. | Report: Limitations and extensions, 4D schedule |
| Site progress date | The date says when the work stood so. | Records from before the schedule status day already count in the schedule. The panel lists them and does not apply them. | Leave today, or pick the day of the visit. | Report: Limitations and extensions, 4D schedule |
| Site progress percent | The box holds how far the work is, 0 to 100. | The button below it uses the figure. The other buttons ignore it. | Type a number. Press Set percent. | Report: Limitations and extensions, 4D schedule |
| Site progress note | The box holds a short note for the record. | The text goes into the saved file. | Type a few words, or leave it empty. | Report: Limitations and extensions, 4D schedule |
| Site progress by | The box holds who recorded the work. | The name goes into the saved file when you fill it. Empty, the file holds no name. | Fill it only when the team agrees to carry names. | Report: Limitations and extensions, 4D schedule |
| Site progress started | The button marks the work as started. | The activity gets its first actual day. The roll-up counts it as 0 percent. | Select or pick, then press Started. | Report: Limitations and extensions, 4D schedule |
| Site progress installed | The button marks the work as installed. | The element counts as 100 percent. An activity with every element in place is complete. | Select or pick, then press Installed. | Report: Limitations and extensions, 4D schedule |
| Site progress set percent | The button marks the work as a percent complete. | The activity shows that figure. For elements it shows the mean. | Type a percent. Press Set percent. | Report: Limitations and extensions, 4D schedule |
| Site progress not started | The button records that the work has not started. | The tool keeps and lists the record. It does not change the plan. | Use it to note a checked, empty area. | Report: Limitations and extensions, 4D schedule |
| Site progress undo | The button takes back the last marking. | All records made together go. Earlier ones stay. | Press Undo last after a wrong mark. | Report: Limitations and extensions, 4D schedule |
| Site progress remove all | The button deletes every site progress record. | The plan returns to the P6 schedule alone. | Press Remove all and confirm. | Report: Limitations and extensions, 4D schedule |
| Site progress save file | The button saves the records as a progress file. | It holds codes, states, dates and notes. It holds no position. | Press Save .progress.json. Send the file on. | Report: Limitations and extensions, 4D schedule |
| Site progress open file | The button reads progress files from the field page or a colleague. | The records join yours. The tool keeps a repeated record once. | Press Open .progress.json, or drop the file on the section. | Report: Limitations and extensions, 4D schedule |
| Site progress remove | The button deletes a record. | The plan is built again without it. | Press Remove next to the record. | Report: Limitations and extensions, 4D schedule |
| Section Temporary works | The section lists rules for scaffold, falsework and formwork in the film. | Each rule builds scaffold, props or panels around the parts, then takes them down. | Open the section. Add a rule. Press Play to watch it. | Report: Limitations and extensions, 4D schedule |
| Temporary works show | The box shows or hides the temporary works in the film. | Off, scaffold, props and panels stay out of the picture. The permanent parts do not change. | Tick the box to see temporary works. Clear it for a clean model. | Report: Limitations and extensions, 4D schedule |
| Temporary works add | The button adds a rule for scaffold, falsework or formwork. | The new rule starts with a query and standard times. The film builds it at once. | Pick a kind. Press Add rule. Then edit the query and the times. | Report: Limitations and extensions, 4D schedule |
| Temporary works remove | The button deletes a temporary works rule. | Its scaffold, props or panels vanish from the film. | Press Remove next to the rule you no longer need. | Report: Limitations and extensions, 4D schedule |
| Temporary works kind | The list sets what the rule builds: scaffold, falsework or formwork. | The choice decides the shape of the pieces and their colour. | Pick a kind from the list. | Report: Limitations and extensions, 4D schedule |
| Temporary works name | The box names the rule in captions and labels. | A short label shows in captions and in the labels of the pieces. | Type a short name. Leave it empty for the kind. | Report: Limitations and extensions, 4D schedule |
| Temporary works for | The box holds a query for the permanent parts the rule serves. | Every part that matches gets scaffold, props or panels, grouped by level and by activity. | Type a query, such as class = IfcWall and IsExternal = TRUE. | Report: Limitations and extensions, 4D schedule |
| Temporary works erect | The boxes say when the temporary works go up. | Scaffold and props appear bottom-up before the served parts start, or during an activity you name. | Type days before the work and days to build. Or type an activity code. | Report: Limitations and extensions, 4D schedule |
| Temporary works strike | The boxes say when the temporary works come down. | They fade out after the served parts finish, or after an activity you name. | Type days after the work and days to strike. Or type an activity code. | Report: Limitations and extensions, 4D schedule |
| Temporary works size | The box sets a size in metres for the temporary works. | Lift height, bay length, prop spacing and panel thickness change the pieces and their count. | Type a size in metres. Leave it empty for the default. | Report: Limitations and extensions, 4D schedule |
| Style xray | The box makes the active work the x-ray focus of the film. | Walls in front of active work turn faint, so you see the work inside. | Tick the box to see work behind walls. | Report: Limitations and extensions, 4D schedule |
| Style section box | The list lets the film cut the building open around the active work. | The film cuts away the rest of a level when work sits inside it. | Pick Auto to let the film cut. Pick Off to keep the whole building. | Report: Limitations and extensions, 4D schedule |
| Style labels | The box sets how many activity labels the film shows at once. | More text names more of the work but fills the picture. | Type 0 for none. Type a number up to 12. | Report: Limitations and extensions, 4D schedule |
| Style critical | The box sets the float in hours at or under which an activity counts as critical. | Work with little float glows red in the film. A higher limit marks more work. | Type 0 to mark work with no spare time. | Report: Limitations and extensions, 4D schedule |
| Style critical only | The box marks only the activities on the driving path as critical. | The film ignores float, so fewer activities glow red. | Tick the box when the schedule marks the driving path. | Report: Limitations and extensions, 4D schedule |
| Style captions | The box shows captions for milestones and phases in the film. | Short texts appear on screen when the film reaches a milestone. | Tick the box to show captions. | Report: Limitations and extensions, 4D schedule |
| Style legend | The box shows the colour key in the film, as a narrow list down the right edge. | A small panel names each trade colour and what active, built and critical parts look like. When there is not room, it ends with +N more. | Tick the box to show the key. Clear it for a clean picture. | Report: Limitations and extensions, 4D schedule |
| Style inactive | The slider sets how grey the built work is drawn while the film plays. | Built work, and work not yet active, loses this many percent of its colour while other work is active. The active work keeps its colour and glow. 0 leaves the colours alone. | Drag the slider. A film that plays changes at once. | Report: Limitations and extensions, 4D schedule |
| Style temporary works | The list sets how scaffold, falsework and formwork look in the film. | Off leaves them out, On draws them as designed, See-through draws them faintly at the strength below. | Pick a choice. A film that plays changes at once. | Report: Limitations and extensions, 4D schedule |
| Style temporary works opacity | The slider sets how solid the temporary works look when they are see-through. | 0 is invisible and 100 is solid. | Drag the slider. It shows when See-through is picked. | Report: Limitations and extensions, 4D schedule |
| Style fold cube | The box folds the view cube and the section strip away while the film plays or records. | They return to their old state when the film stops. A recorded video never shows them. | Clear the box to keep them open during a film. | Report: Limitations and extensions, 4D schedule |
| Film look | The Look part of the film bar holds quick controls for the picture while the film plays. | Inactive greys the built work. Temporary works turn the scaffold, falsework and formwork off, on or see-through. | Open it and drag a slider. The film keeps playing. | Report: Limitations and extensions, 4D schedule |
| Look inactive | The slider sets how grey the built work is drawn while the film plays. | Built work, and work not yet active, loses this many percent of its colour while other work is active. The active work keeps its colour. | Drag the slider. The film changes at once. | Report: Limitations and extensions, 4D schedule |
| Look temporary works | The list sets how scaffold, falsework and formwork look in the film. | Off leaves them out, On draws them as designed, See-through draws them faintly at the strength next to it. | Pick a choice. The film changes at once. | Report: Limitations and extensions, 4D schedule |
| Look temporary works opacity | The slider sets how solid the temporary works look when they are see-through. | 0 is invisible and 100 is solid. | Drag the slider. It shows when See-through is picked. | Report: Limitations and extensions, 4D schedule |
| Style strip | The box shows a thin chart of the job along the bottom of the film. | Bars show when each trade works, and a marker moves along as the date advances. | Tick the box to show the chart. Clear it for a clean picture. | Report: Limitations and extensions, 4D schedule |
| Style gantt | The list sets what the film draws along the bottom: nothing, the thin strip, or a Gantt panel. | The panel shows rows for the running activities. A line marks the date as the film plays. | Pick Gantt panel for rows with names. A script can open and fold it with gantt expand and gantt collapse. | Report: Limitations and extensions, 4D schedule |
| Gantt button | The button opens the Gantt chart of the schedule along the bottom of the 3D view. | Bars show the activities by WBS, with the baseline, the progress and the film date. A click on a bar selects its parts in 3D. | Click the button. Press Shift+G to fold the chart to its header bar and open it again. | Report: Limitations and extensions, 4D schedule |
| Gantt chart | The chart lists the activities of the 4D schedule by WBS, with a bar for each. | The date line follows the film. Parts you select in 3D light up their rows. A click on the date scale moves the film to that day. | Click a bar to select its parts. Click the header bar, or press Shift+G, to fold it. Drag its top edge to resize it. | Report: Limitations and extensions, 4D schedule |
| Storyboard PDF | The button saves a PDF with still pictures of the film at set dates. | You get pages of small pictures with dates, running work and a colour key, ready to print. | Click the button. Wait for the pictures. Open the file that downloads. | Report: Limitations and extensions, 4D schedule |
| Style hold | The box sets how long the film waits at each milestone, in seconds. | A longer wait gives viewers time to read the caption. | Type 0 for no wait. | Report: Limitations and extensions, 4D schedule |
| Style split | The list sets how an activity spreads over its parts when the trade has no own rule. | Parts of one activity appear one after another instead of all at once. | Pick a sweep to build along an axis. Pick All at once to show every part together. | Report: Limitations and extensions, 4D schedule |
| Style trade colour | The colour tints the parts of this trade while their activity runs. | Active work shows in this hue, so you can tell crews apart. | Click the swatch. Pick a hue. | Report: Limitations and extensions, 4D schedule |
| Play film | The button starts the 4D film from the beginning. | Parts appear and fade as their work starts and ends, with the date on screen. | Click the button. Press Space to pause. | Report: Limitations and extensions, 4D schedule |
| Pause film | The button pauses the film, or resumes it. | Time stops on the date shown, and you can orbit the building. | Click the button. | Report: Limitations and extensions, 4D schedule |
| Stop film | The button stops the film and puts the view back. | The model returns to its normal look. | Click the button. | Report: Limitations and extensions, 4D schedule |
| Record film | The button opens the video export dialog for the film. | You pick size and quality, and the viewer saves a video file frame by frame. | Click the button. Choose the options. Click Record in the dialog. | Report: Limitations and extensions, 4D schedule |
| Scrub date | The bar moves the film to a date of the job. | The model shows what stands on that day. | Drag the bar. The date shows beside it. | Report: Limitations and extensions, 4D schedule |
| Film bar | The bar at the top holds the controls of the 4D film: play, date bar, record and Open as script. | It stays in view while the rest of the page scrolls. Without a schedule, or without a link, it says what is missing. | Use the buttons of the bar. Open a schedule and link it first if the bar asks for that. | Report: Limitations and extensions, 4D schedule |
| Open film as script | The button turns the 4D film into an animation script and opens it in the Script tab. | The text holds the schedule line and the camera moves of the director, and you can edit it. A run plays the same show. | Click the button. Edit the text if you like. Press Run in the Script tab. Press Save to keep it. | Report: Limitations and extensions, 4D schedule |
| Save IFC with links | The button opens Save IFC with the 4D box ticked, so the task codes go into the file. | A new model file carries the matches, so other tools can read them. | Click the button. Check the options. Save the file. | Report: Limitations and extensions, 4D schedule |
| Decided links | The entry lists the suggestions that you accepted or rejected. | You can review your earlier choices and take one back. | Open the entry. Click Reopen beside a choice to decide again. | Report: Limitations and extensions, 4D schedule |
| Unlinked activities | The entry lists the activities that have no parts yet. | These tasks stay out of the film until you give them parts. | Open the entry. Read the names. Fix the sources or the queries. | Report: Limitations and extensions, 4D schedule |
| Step bar | The bar splits the 4D tab into 3 parts: Map, Link and Film. | Only the sections of the current part show. The film controls above stay in view. Each part shows a check, a count that needs you, or not started. | Click a step, or move between the steps with the arrow keys and press Enter. | Report: Limitations and extensions, 4D schedule |
| Step Map | The step gives the elements a location, a trade and a zone by hand or by suggestion. | It holds Values, Assign, Suggest and Coverage. You can skip it when the schedule matches by level and element type. | Click the step. Assign values, then accept or reject the suggestions. | Report: Limitations and extensions, 4D mapping |
| Step Link | The step opens the schedule and links its activities to the elements. | It holds the schedule, its settings and the matching. There you find your earlier choices and the tasks that have no parts. | Click the step. Open the schedule file, check Configure and press Link schedule. | Report: Limitations and extensions, 4D schedule |
| Step Film | The step sets the look of the film and keeps the work. | It holds the look, the save into the model file and the file exchange. The playback runs from the controls at the top. | Click the step. Set the style, then press Play in the bar. | Report: Limitations and extensions, 4D schedule |
| Not in the model | The entry lists the activities that you marked as not in the model. | They build things the file does not hold, such as earthworks. They count as no hole in the coverage, and the playback names them while they run. | Open the entry. Click Back to list beside an activity to make it a gap again. | Report: Limitations and extensions, 4D schedule |
| Mark not modelled | The button marks a single activity as not in the model. | The activity leaves the list of open work. The choice stays with the settings and travels in the exported settings file. | Click the button beside an activity that builds something the model does not contain. | Report: Limitations and extensions, 4D schedule |
| Mark all not modelled | The button marks every listed activity without a suggestion as not in the model. | The activities leave the list of gaps. Activities with a suggestion stay, so you decide those first. | Click the button when the rest of the list is work that the model does not contain. | Report: Limitations and extensions, 4D schedule |
| Back to the gap list | The button takes the mark not in the model off an activity. | The activity shows in the open work again until it has parts. | Click the button beside the activity. | Report: Limitations and extensions, 4D schedule |

## Save IFC

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| Include classification facets | The box adds the facet property sets to the saved IFC file: XR_Trade, XR_Placement, XR_Material, XR_Phase, XR_Orientation and XR_ClassRepair. | Other tools read who builds each element, where it sits, its material and its direction. Off: the file gets none of these sets. | Run Classify with facets on, then tick the box. | Report: Limitations and extensions, classification |
| Include element ids | The box adds the property set XR_Identity to each concrete part. It holds a spatial id, the box and a shape key. | Other tools can name each part by its place. A part that moves gets a new name. Off: the file carries no such name. | Classify with the Concrete switch on, then tick the box. | Report: Limitations and extensions, classification |

## Revision banner

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| Review changes | The button compares this model with the earlier model and opens the revision walk. | Decisions from the earlier model come over only now. The walk then lists what differs. | Click the button when the banner names the right earlier model. | Report: Limitations and extensions, revision walk |
| Not a revision | The button hides the banner for this pair of models. | No decision comes over and no list is built. The hint stays away until you reload the page. | Click the button when the models have nothing to do with each other. | Report: Limitations and extensions, revision walk |
| Compare with | The button lets you pick any stored earlier model. | You can pair models that the page did not guess as a pair. | Click the button. Choose the earlier model from the list. | Report: Limitations and extensions, revision walk |
| Compare with an IFC file | The button reads an IFC file without showing it and compares it with this model. | It holds no decisions. You get the differences and the report only. | Click the button and choose the earlier file. | Report: Limitations and extensions, revision walk |
| Resume | The button reopens a revision review that you left unfinished. | Your decisions, skips and place in the list come back. You continue where you stopped. | Click the button when the banner shows the count of decided changes. | Report: Limitations and extensions, revision walk |
| Dismiss | The button hides the banner and leaves the saved review as it is. | The review stays stored in this browser. Open the walk from the command list to get it back. | Click the button when you do not want to continue now. | Report: Limitations and extensions, revision walk |
| OK | The button closes the message. | The message goes away and nothing else changes. | Click the button after you read the message. | Report: Limitations and extensions, revision walk |
| Cancel | The button closes the choice of the earlier model. | No model joins a pair. The hint goes back to what it showed before. | Click the button to leave the choice. | Report: Limitations and extensions, revision walk |

## Revision walk

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| Accept | The button accepts the change shown and goes to the next change. | The change waits for a commit. The earlier decision stays unless the new proposal is the default. | Press Enter or click the button when the change is right. | Report: Limitations and extensions, revision walk |
| Reject | The button says that the change is wrong and goes to the next change. | The report gets a row with the verdict. No issue opens by itself, and the earlier decision is not written. | Press R or click the button. Click Raise issue afterwards when someone must act. | Report: Limitations and extensions, revision walk |
| Skip | The button leaves the change undecided and goes on. | The change stays open and the review keeps it. You can come back to it after a reload. | Press N or click the button when you cannot decide now. | Report: Limitations and extensions, revision walk |
| Unsure | The tick marks your next decision as a guess. | The decision shows as a guess in the report and keeps its need for a second look. | Tick the box, or press the question mark, before you accept or reject. | Report: Limitations and extensions, revision walk |
| Other | The button accepts with the classification that Enter did not take. | You take the earlier decision or the new proposal, whichever Enter did not take. | Press 2 or click the button when the default is not what you want. | Report: Limitations and extensions, revision walk |
| Edit | The button opens the codes so that you choose them by hand. | Your codes replace both proposals for this element. They wait for a commit. | Press E, choose the codes, then press Enter. | Report: Limitations and extensions, revision walk |
| Ghost | The button switches what the view shows of the earlier shape. | You see the old shape in red with the new one, the new one alone, or the old one alone. | Press G to step through the 3 views. | Report: Limitations and extensions, revision walk |
| Bulk | The button opens rules that accept many alike changes at once. | Each rule shows how many changes it takes. One undo takes a whole rule back. | Press B. Point at a rule to see its elements. Click Apply. | Report: Limitations and extensions, revision walk |
| More | The button opens the rules, the filters and the report. | Phone screens use this button in place of the keys. | Tap the button to reach the lists that the keys open. | Report: Limitations and extensions, revision walk |
| Raise issue | The button opens an issue for the rejected element. | The new entry holds the element ids and a view. The team sees it in the list of open work. | Click the button after a reject when the team must hear about it. | Report: Limitations and extensions, revision walk |
| Apply rule | The button accepts every undecided change that the rule takes. | The decisions count as one step. You can still change any of them later. | Check the count and the highlighted elements first. Then click the button. | Report: Limitations and extensions, revision walk |
| Commit | The button writes your accepted changes to the review log. | Accepted decisions become results. Matched elements bring their earlier decisions along. | Enter your name once. Click the button when you finish a stretch. | Report: Limitations and extensions, revision walk |
| Export report | The button saves a table of every change and a short summary. | You get two files with the verdict, the person and the time for each change. | Click the button when the walk is done, or any time before. | Report: Limitations and extensions, revision walk |

## Agent chi

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
|  | The chip shows that an AI agent is connected to this viewer. It shows the last line that the agent said. | You see a small box at the top right. It tells you what the helper does while it moves the view. | Watch the caption. Click Stop at any time to end the agent run. | Report: Onboarding checklist |

## Agent chip

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| Stop | The button ends the run of the agent. The view stays where it is. | The moves end at once and the helper has to ask again. You keep the view that you see. | Click the button to take over. You can also click or scroll in the 3D view. | Report: Onboarding checklist |
| Allow screenshots | The switch lets the agent take a picture of the 3D view. The picture goes to the AI provider of the agent. | When the switch is off, the helper gets no picture. When it is on, the helper can see what you see. | Turn the switch on only for a model that you may share. The switch is off after each reload. | Report: Onboarding checklist |
| Allow destructive operators | The switch lets the agent run actions that remove or replace stored data, or that save a file. | When the switch is off, the helper cannot do these and has to ask you. Actions that only look or move the view need no switch. | Turn the switch on only for a task that you have asked for. The switch is off after each reload. | Report: Onboarding checklist |

## Script tab

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| Run | The button compiles the script and plays it from the first line. | The model starts to move as the lines say. The line that plays lights up. | Click the button after you fix all errors. Click it again to start over. A script that starts with script task reads Run task and works through its lines now. | Report: Onboarding checklist |
| Pause | The button holds the playing script at the current time. It becomes Resume. | Camera moves and fades freeze where they are. Click again and they go on. | Click the button during play. Click Resume to go on. | Report: Onboarding checklist |
| Stop | The button ends playback and returns the view to its first state. | Moves and fades end at once. The camera and the hidden parts return to their first state. | Click the button to end the play early. A running task stops after its current line. | Report: Onboarding checklist |
| Name | The box names the script. A saved script keeps this name. | Pick a short title and you find the text again in the list. | Type a title. Click Save. | Report: Onboarding checklist |
| Save | The button stores the script in this browser under the name in the box. Each model has its own list. | The text stays after you reload the page. Another model shows its own list. | Type a title. Click the button. | Report: Onboarding checklist |
| Delete | The button removes the stored script that has the name in the box. | The title leaves the list. The text stays in the editor until you change it. | Click the button. Click again to confirm. | Report: Onboarding checklist |
| Saved scripts | The list shows the scripts that you stored for this model. | Pick a title and its text loads into the editor. | Open the list. Choose a title. | Report: Onboarding checklist |
| Examples | The button opens a menu of ready scripts to learn from. | Pick a title and the editor fills with a working text that you can change. | Click the button. Choose an example. Click Run. | Report: Onboarding checklist |
| Example | The item loads a ready script into the editor. | The editor fills with a working text. Your own text goes away, so store it first. | Click the item. Change the text if you like. | Report: Onboarding checklist |
| Export | The button downloads the script as a text file with the xrayanim ending. | You get a small file to keep, to send, or to open in another browser. | Click the button. Keep the file. | Report: Onboarding checklist |
| Import | The button reads a text file with the xrayanim ending into the editor. | The text of the file replaces what you see in the editor. | Click the button. Choose a file. | Report: Onboarding checklist |
| Editor | The area holds the lines of the script. Each line is 1 statement. | Colours show which words do what. A red mark shows a line that has a problem. | Click in the area. Type 1 statement on each line. Press Ctrl and Enter to play. | Report: Onboarding checklist |
| Problems | The list shows each error and each warning of the script with its line and column. | Each row says what is wrong and how to fix it. A click takes you to the spot. Open Details under a row for the technical part: the grammar rule and the words that fit. | Click a row. Fix the marked text. Copy details copies every problem with its technical part, for a bug report or an agent. | Report: Onboarding checklist |
| Parameters | The form shows the values that the script lets you change. Each param line of the script adds a field. | The run uses the values you type. They stay in this browser and are not in a share link. | Change a value. Click Run. | Report: Onboarding checklist |
| Checks | The list has a line for each rule of the last run. It counts passed, failed, warning, not checked and error. | A click on a rule name selects its failed elements. A click on the failed count tints them red; click again to take the tint off. | Run a task script with a check block. Click a rule name, or the failed count. | Report: Onboarding checklist |
| Reference | The section lists every statement with a short example. | You see the words that you can type. A button adds an example to the editor. | Open the section. Click Insert example. | Report: Onboarding checklist |
| Record | The button compiles the script and opens the settings for a video of it. | A dialog asks for the video size and kind of file. The viewer then plays the text picture by picture into a file. | Fix all errors first. Click the button. Pick the settings and confirm. | Report: Onboarding checklist |

## Record dialog

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| Size | The list sets the width and the height of the video in pixels. The window choice uses the current view. | A larger video shows finer detail and makes a bigger file. It also takes longer to make. | Pick a smaller video for a quick test. Pick Full HD for a normal film. | Report: Onboarding checklist |
| Frame rate | The list sets how many pictures make 1 second of video. | More pictures per second make moves look smoother. The work takes longer and the file grows. | Pick 30 for most films. Pick 24 for a film look or 60 for very smooth moves. | Report: Onboarding checklist |
| Quality | The list sets how much data each second of video may use. | A small file shows some blur in fast moves. The top choice keeps edges sharp and makes a large file. | Pick Balanced first. Pick High quality for a film that you show on a big screen. | Report: Onboarding checklist |
| Format | The list sets the kind of file. Automatic picks MP4 when the browser can make it and WebM otherwise. | MP4 plays almost everywhere. WebM plays in browsers and many players. The picture choice gives a zip of still images. | Keep Automatic unless a program needs a certain kind. Pick the picture choice to edit the frames elsewhere. | Report: Onboarding checklist |
| Include HUD | The switch puts the captions, labels and the progress bar into the video. | On, the video shows the same text as the screen. Off, the video shows the model alone. | Switch it off when you add your own text in a video editor. | Report: Onboarding checklist |
| File name | The box sets the name of the downloaded file. The browser adds the ending. | The download folder shows the text that you typed. Unusual marks change to dashes. | Type a short name. Leave the box empty to use the name of the film. | Report: Onboarding checklist |
| Time frames | The button draws 4 test pictures at the chosen settings and measures the time. | You see how long the whole video takes on this computer before you commit to it. | Click the button. Pick smaller settings when the time is too long. | Report: Onboarding checklist |
| Cancel | The button closes the dialog and starts nothing. | The view stays as it is and the browser saves no file. | Click the button or press Escape. | Report: Onboarding checklist |
| Record | The button starts the work with the chosen settings. The browser then saves the file. | The viewer stops answering to the mouse and the keys. A bar shows how much work remains. | Check the settings. Click the button. Wait for the download. | Report: Onboarding checklist |
| Cancel recording | The button stops the work before it ends and throws the pictures away. | The bar goes away and the view returns to the state before the start. The browser saves no file. | Click the button or press Escape. | Report: Onboarding checklist |

## Concrete drawe

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
|  | The heading of the experimental Concrete tool. | The panel holds the switch, the run buttons and the id export. Results may change in later versions. | Turn on Work out concrete sets, run, then use the export and import buttons. | Report: Limitations and extensions, classification |

## Concrete too

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
|  | The folder holds the experimental concrete controls: the switch, the run buttons and the rebar mapping. | The controls fill in role, method and geometry of poured parts and swap ids with a rebar detailing program. | Open the tool from the strip. Turn on the switch, then press a run button. | Report: Limitations and extensions, classification |

## Concrete tool

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| Work out concrete sets | Switches the concrete sets: role, mark, method, strength, cover, reinforcement intent and measured geometry of concrete elements. | On: each poured part gets a volume, a formwork area, a role and a stable mark after a run. Off: it gets none and the old values leave the model. | Tick or untick the box, then press Run. Exposure classes are only suggestions and always need review. | Report: Limitations and extensions, classification |
| Run: selection | Works out the concrete sets of the selected elements. | The viewer fills in role, method and geometry for the chosen parts and shows them below. | Select elements in the model, then click the button. | Report: Limitations and extensions, classification |
| Run: all | Works out the concrete sets of every element. | The viewer fills in role, method and geometry for every part and writes them to the model. | Click the button. | Report: Limitations and extensions, classification |
| Concrete element ids | The group holds the element ids of the concrete parts and the rebar mapping. | Each poured part gets a stable mark. You send the parts out and read the rebar details back. | Run the concrete sets first, then export. | Report: Limitations and extensions, classification |
| Select unmapped | Selects the concrete parts that have no rebar detail yet. | The model selection becomes those parts. | Click the button after an import. | Report: Limitations and extensions, classification |
| Select stale | Selects the parts whose rebar detail was matched to an older shape. | The model selection becomes those parts. Their details need a check. | Click the button after an import. | Report: Limitations and extensions, classification |
| Select conflicts | Selects the parts that got rival rebar details. | The model selection becomes those parts. | Click the button after an import. | Report: Limitations and extensions, classification |
| Colour by mapping status | Colours the parts by their rebar mapping status. | On: each part gets a tint for done, missing, changed or in conflict. Off: the usual tints come back. | Tick the box after an import. | Report: Limitations and extensions, classification |
| Mark selected as intentionally none | Marks the selected unmapped parts as parts that need no rebar. | These parts no longer count as missing. The reason you type stays with them. | Select unmapped parts in the model, type a reason and click the button. | Report: Limitations and extensions, classification |
| Export for rebar mapping… | Writes the IFC with an id on each concrete part. A sidecar file lists every id with its exact box. | The detailing program gets parts it can tell apart. Your own file stays as it is, and one block goes in at the end. No data leaves your computer. | Click the button. Read the checks in the dialog, confirm any problem, then press Export. | Report: Limitations and extensions, classification |
| Import rebar mapping… | Reads the rebar details that the other program returned, from an IFC or a CSV. Shows how much of the model they cover. | Each part shows as done, missing, changed since the export, in conflict or unknown. You can pick these parts in the model and tint them. | Click the button, pick the returned file and read the counts in the panel. | Report: Limitations and extensions, classification |
| Element id resolution (mm) | Sets the cell size in millimetres of the spatial id that each concrete part gets. | A smaller size splits parts that sit close together. A small move then gives a part a new id. Every id changes when you change the size. | Type a whole number from 1 to 1000. Keep 10 unless a tool needs another size. | Report: Limitations and extensions, classification |

## Concrete drawer

| Setting | Intent | Impact | Use | Ref |
| --- | --- | --- | --- | --- |
| Selected element (heading) | The heading starts the concrete sets of the selected element. | The rows below show role, method, spec and geometry of one part. | Click a single part in the model. | Report: Limitations and extensions, classification |
| Coverage (heading) | The heading starts the coverage of the last rebar import. | The chips and the table count the parts with a detail, without one, changed or in conflict. | Import a rebar mapping to fill it. | Report: Limitations and extensions, classification |
| Status line | The line tells how many concrete parts the last run found and how many need review. | The text changes after each run. A tooltip lists any errors. | Read the line after a run. | Report: Limitations and extensions, classification |
