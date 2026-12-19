# Issues

An **issue** (a BCF topic) is something your team must fix: status, priority, assignee, due date, comments and a history. It points at one or more **views**, its viewpoints. An issue is made **from a view**: `Make issue` on a view in the Views tab, or `New issue` in the Issues tab, which captures the current view first. BCF is only the exchange format.

A view is a captured moment (camera, section, selection, hides, look) that may carry drawings; a page of a PDF sheet is a view too. The Views tab lists them all: [saved-views.md](saved-views.md). The drawing engine (clouds, arrows, text, callouts, shapes and pen, attached to the model in 3D or view-locked) is in [markup.md](markup.md). The model and the mapping from the older sketches are in `docs/design/views-and-issues.md`.

Where: the sidebar tab **Issues** (after Model, Sets and Views) lists issues only. The drawing toolbar floats over the view while drawings are edited; the status bar says `N open issues`; the top-bar search finds issues, and views in its own section. Scripting: `window.__xrayIssues` (panel, links, search, migration), `window.__xrayBcf` (issues as BCF data), `window.__xrayViews` (views, `drawOn`, `makeIssue`), `window.__xrayMarkup` (the drawing layer). Code: `src/issues/` (`link.ts`, `search.ts` and `derivedViews.ts` pure, `controller.ts`, `derivedSwitch.ts`, `viewSwitchUi.ts`, `ui.ts`), `src/plugins/issues.ts`, `src/markup/toolbar.ts`, and for the list of views `src/views/unified.ts`. See [bcf.md](bcf.md) for the file formats.

## The panel

`New issue` (captures the current view, saves it in the Views list, then opens the topic dialog), `Open BCF`, a search box, the chips `All / Open / Closed` (with counts), and the list of the loaded model's issues with status, priority, number of views, comments and assignee. Issues made on another model are not listed, counted, reported or exported (they stay in storage and come back when that model is open; [markup.md](markup.md), "Which model an item belongs to"). Clicking an issue applies the first view of the issue the BCF way (camera, selection, hides, colours, clip planes; `Clear` undoes it); the drawings of the applied view are drawn next to the active view (`MarkupController.companion`), so applying a viewpoint from a script or a link shows its drawings too; On a wide screen its detail shows in the Properties tab of the right sidebar (`src/ui/propsPanel.ts` decides between the issue and the selected element: an issue picked on purpose shows, a new element selection brings the element back, the header line has `Show element` / `Show issue`; `window.__xrayIssues.detailInProps`); on a phone it opens in the same column and `‹ Issues` goes back.

The issue detail (Properties tab): snapshot with the drawings burned in, status and priority lists, assignee, due date, **the views of the issue** (one row per viewpoint with a thumbnail: `Apply`, `Clear`, `Edit drawings`, `Open in Views`, and the `3D · Plan · Section` switch where it exists; `Edit drawings` on a viewpoint without a drawing layer makes one, linked to the issue), `Add current view` (saves the current view into the issue), `Place pin` / `Remove pin`, a collapsed `Linked elements (n)` group (each element with its property rows and `Select`), the comments with `Add comment`, the history (created, each comment, last change), and `Export BCF 2.1` / `Export BCF 3.0` / `Delete issue`.

The other side of the link is in the Views tab: a view that is in an issue shows the tag `Issue` in its row and, in its detail, `In issue: <title>` with `Open issue`. See [saved-views.md](saved-views.md).

Phone (up to 700 px wide): the sidebar collapses and the Issues panel is a **bottom sheet** (like the classification review walk). It steps aside while drawings are edited and comes back on `Done`; the cross closes it, `N open issues` in the status bar opens it.

## Issue on an element (context menu)

Right-click an element row of the model tree or the By classification tree, or an element in the 3D view, to open the element menu
(a right-drag still pans). On a phone press and hold a tree row for half a second; with the keyboard use the ContextMenu key or
Shift+F10 on the focused row, arrows to move, Right to open the New issue submenu, Escape to close (focus returns to the row).
Items: New issue on this element... (the quick form, filled in and anchored), New issue > type (made at once at the element centre,
with its level and location, then opened), Issues on this element (N) (filters the list and the pins; off at 0), then Select, Frame,
Isolate, Hide, Copy GlobalId and Copy tag. A group row (storey, class, system, classification group) offers New issue on each of N
elements... (the bulk form and its confirm) and Issues in this group (N). With several rows selected the menu acts on the selection.
The menu is `ui/elementMenu.ts` over the pure `ui/treeMenuModel.ts`; the creation is the operator `issues.createOn` (`globalIds`, `type`,
`title`), which also runs headless: `xray run issues.createOn --param globalIds=<GlobalId> --param type=Inspection model.ifc --out out.bcf`.
The Issues-on filter is the existing query `element.globalId IN (...)`. Smoke: `bench/smoke-tree-issue-menu.mjs`.

## Plan and Section views

A view whose drawings are **tied to a 3D construct** has a switch `3D · Plan · Section`. A drawing is tied when its attachment is `surface`, `elements`, `measurement`, `penetration`, `region` or `point` ([markup.md](markup.md), "Attachments"). View-locked drawings (`none`) and foreign `lines` do not tie a view, so a view with only those has no switch. The same control sits in the issue detail (under the row of each tied view), in the view detail and in the drawing toolbar (when the active view is tied). On a phone it fits 360 px.

- **3D**: the view's own camera, no clip planes of the switch. It also puts back the section you had.
- **Plan**: an orthographic camera looking straight down, north up. One horizontal cut at the storey level + 1.2 m. A target that lies wholly above that cut (ceiling MEP) is cut 0.3 m above its top. A short target (up to 1.5 m) that the cut would pass through is cut 0.05 m above its top, so it shows whole. Taller targets (walls, columns) are cut at 1.2 m like a plan drawing. The storey is the one of the target element; without storeys it is the highest level at or below the target centre, else the target base. The view frames the target at 4 times its larger side, at least 6 m across.
- **Section**: an orthographic vertical cut through the target centroid. The cut is perpendicular to the horizontal part of the surface normal when that is clearly horizontal (within 30 degrees of the horizontal plane; the view looks into the surface), else perpendicular to the longer horizontal side of the target (the view looks along it, from the side of the authored camera). A back plane `max(2 m, 2 x the target depth)` behind the cut keeps the depth short. The view frames the target at 3 times its larger across or height, at least 5 m.

What the target is: the stroke of a surface or element drawing on the model as it lies now, the end points of a measurement, the overlap of a penetration's pipe and host (else both), the region box, the anchor of a text box. With a drawing selected, the live views use that drawing; otherwise the union of the tied drawings. Everything is derived from the data: nothing is stored on the view.

Plan and Section use the pseudo-orthographic projection of the viewer (2 degree field of view, the camera moved back, as the `P` key does) and `renderer.setClipPlanes` with caps, the way a BCF viewpoint applies its planes. The attached drawings follow, because an attachment projects in any camera. A section you had (the section tool's box or plane, or the planes of an applied BCF viewpoint) is remembered when you leave 3D for the first time and put back when you press 3D. Planes that someone sets after the switch (you move the section tool) stay. Leaving the orthographic projection by hand (`P`, a saved view) ends the switch as the control shows it. The view switch is one camera move in the global undo stack (the camera watch records it); the clip planes are not on that stack. Pure derivation: `src/issues/derivedViews.ts`; viewer side: `src/issues/derivedSwitch.ts`; control: `src/issues/viewSwitchUi.ts`. Scripting: `__xrayIssues.viewMode(id)`, `setViewMode(id, mode)`, `viewSwitchAvailable(id)`, `derivedView(id, 'plan' | 'section')`.

**BCF export.** Every export (and so every issue raised from a tied view and exported) also writes the Plan and the Section of each tied view as two more viewpoints of the topic, right after the view's viewpoint: an `OrthogonalCamera` with `ViewToWorldScale` (metres of visible height) and `AspectRatio` (3.0), `ClippingPlanes` (`Direction` points into the cut-away half), and the Selection, Visibility, Coloring and 3D `Lines` of the source viewpoint. They have no snapshot. Other BCF tools read them as ordinary orthographic viewpoints with clipping planes. They are made at export from the current view, not stored in the session, so an edited view always exports fresh views. The side file marks each one: `"derived": { "kind": "plan" | "section", "sketch": "<sketch id>", "of": "<viewpoint guid>" }`. Opening the file makes the view of the source viewpoint only: a derived viewpoint is a view of that view and never gets a view (`sketchFromViewpoint` refuses it). The issue detail lists it as `Plan (derived)` or `Section (derived)` with `Apply` and `Clear`. Exporting again replaces the derived viewpoints (their guids stay) and never doubles them; derived viewpoints of a file whose source has no tied view here are written back as they are.

## The drawing toolbar

A small floating bar, shown only while a view or an issue's viewpoint is edited (`window.__xrayMarkup.editing`; `Edit drawings`, `Draw on this view` or choosing a tool in a script start it, `Done` ends it). It has all the tools of the markup tool (select, cloud, cloud draw, callout, text, pointer, marker, highlight box, rectangle, ellipse, line, arrow, polyline, polygon, pen), the colours, the line weights, `Fill`, the text of the next callout, `Undo` and `Redo` of the view's markup history, `Finish` for a polyline in progress and `Done`. When the active view is tied to a 3D construct the bar has one more row: `3D · Plan · Section` (see "Plan and Section views"). It sits bottom centre inside the edge chrome and moves aside or up where another reserved rect is (the gizmo, legends), through the shared overlay reserve API (`ov.reserve('markup-float', ...)`, `toolbarSpot` in `src/markup/toolbar.ts`); it never covers the gizmo or the top bar, and wraps to fit 390 px.

The global undo stack skips while the toolbar is active (`markupHasKeys` in `src/plugins/undo.ts` checks `editing`). Pointer modes Arrow and Hand keep working: a drawing tool takes the left button, other buttons still orbit and pan. Keys while editing: `Ctrl+Z`, `Ctrl+Shift+Z`, `Delete`, `Escape` (cancel the drawing, then back to select, then deselect).

## Kept between visits

3D views, issues and the links between them are saved in **IndexedDB** (database `xray-work`, `src/work/`) and come back when the same model loads. One record per model, keyed the way `markup/scope.ts` groups items (`identityKey`: name, element count, GlobalId hash), so a view made on one model is never restored on another. A record holds the 3D views, the issues (BCF topics with their viewpoints, comments and pins), the snapshot images (as bytes, in the same record) and the viewpoint-to-view links (`sketchId`). The PDFs an issue refers to are saved as metadata only; their bytes stay in the sheets store and are found again by SHA-256. Sheet views are kept by the sheets store, as before.

- Saves follow changes after a quiet moment (800 ms), skip writes that change nothing, and run once more when the page is hidden. Nothing is written before the saved items of the loaded model have been read back, so a reload cannot wipe them.
- On a model load the plugin (`src/plugins/work.ts`, after Sheets) puts back the views and issues of that model: sets first, then topics, so the links are whole. A status line says how many came back.
- `Clear all drawings and issues for this model` (bottom of the Issues tab and of the drawings part of the Views tab, two clicks, the second names the counts) removes the drawings of the 3D views and the issues of the loaded model from the session and from the saved copy. Items of other models and sheet views stay. Opening a BCF file without merge still replaces the issues of the session, and the saved copy follows.
- None of it is in URL parameters, share links, saved views, presets or packed pages, and nothing is in localStorage (`tests/work-store.test.ts` scans the code, as `sheets-store.test.ts` does). Without IndexedDB (a private window) nothing is kept and the session works as before.
- Scripting: `window.__xrayWork` = `{ save(), restored(), counts(), clear(), wipe(), persistent, status }`.

## Make issue, and how the link works

`Make issue` (row menu and detail of a view in the Views tab, with the chooser `New issue` / `Add to: <issue>`; `window.__xrayViews.makeIssue(id, { topic? })`; `window.__xrayIssues.raise(setId, { topic? })`, or `window.__xrayMarkup.toBcf(setId)`): the view is restored, the issue is made from the title and note (status `Open`), the viewpoint captures the camera, selection, hides, colours, clip planes and a snapshot, and the viewpoint gets `sketchId`; the view gets `issue: { topic, viewpoint }`. With `topic` the view is added to that issue as one more viewpoint.

- **One view, at most one issue.** Raising a view that already belongs to an issue is refused (`linkSketch` in `src/issues/link.ts`); open that issue instead.
- **Not a copy.** The viewpoint's drawing (`annotations`) is a projection of the view, rebuilt by `syncViewpoint` after every view change and again before every export. Shape points are fractions of the view camera and the viewpoint's snapshot camera is set to that same camera, so they copy over without projecting; clouds are closed, ellipses become polygons and arrows get a head. Elements that the drawing points at join the viewpoint selection (other BCF tools highlight them), as before.
- **Editing updates the issue.** Draw, move, delete, retype, undo or change an attachment: the issue's drawing follows, and `composeSnapshot` and the BCF export burn and serialise the current drawing. `Update view` on a view captures the issue viewpoint again from the same live view. While a viewpoint belongs to a view the BCF overlay draws no annotations of it (the markup view draws the view), so nothing is drawn twice.
- **Removing a view that belongs to an issue asks first** (a confirmation box in the panel, `removeSketch(id)` returns `confirm` until called with `confirmed`). The issue keeps the camera view and loses that drawing. Deleting an issue leaves its views as loose views.
- Links are repaired when topics change (`reconcileLinks`): the viewpoint's `sketchId` is the truth, `set.issue` the mirror.

## Export report (PDF and CSV)

The issues list has a collapsed block `Export report` (`src/issues/reportUi.ts`) with a **page size** (A4 or Letter, portrait) and **Plan/Section images** (both on by default) and two buttons. The report is of the list as it is filtered now: the status chip (All, Open, Closed), the search and the loaded model (issues of other models are left out). The cover says which filter it was made with. Scripts: `window.__xrayIssueReport = { pdf({ page?, planSection?, download? }), csv({ download? }), model(), options, setOptions }`.

**PDF** (`PDF report (n)`; built with the hand-written writer `src/markup/pdf.ts`, which gained links to a page and bookmarks; no dependency):

- **Cover** (page 1, and the pages after it when the list is long): model name, project name, date and author, the filter, counts (total, open, closed and a bar per status) and a table of the issues (number, title, status, priority, assignee, due date, page). Each row is a link to the issue's page.
- **One page per issue**, with a link back to the cover and bookmarks for the cover and each issue: title, status, priority, type, assignee, due date, labels, created and last changed (with the authors), the description, the **views** (the snapshot with its drawings burned in, as the detail shows it; for a sheet issue the sheet name, its PDF and page and the **region image**), the **target elements** (name, IFC class, GlobalId; the first 24, then a count), and the **comments with their author names and dates**. An issue with a long thread continues on further pages ("continued"), so "one page" holds for the usual issue only. The footer says `Page n of N`.
- **Plan and Section**: for an issue whose view is tied to the model (the same condition as the 3D, Plan, Section switch; sheet issues have none) a small Plan and Section sit beside the snapshot. They are rendered on the live canvas through `DerivedViewSwitch` (`src/issues/derivedSwitch.ts`, `reportRender.ts`): the issue viewpoint is applied, the switch is put on Plan and on Section and the canvas is read in the same task. A still copy of the canvas is laid over it for the whole run, so the view does not flicker, and the camera, section planes, hides and look you had are put back at the end (`window.__xrayViews` capture and restore). With the option off, no view is switched at all.
- Pictures are re-encoded as RGB JPEG (snapshots up to 1100 px, Plan and Section up to 640 px) and embedded once each.

**CSV** (`CSV (n)`): **one file, one row per issue, with a `Comments` column** (every comment as `author (date): text`, one per line inside the cell) and a `Comment count`. A second file of comments would have to be joined by hand to be of use, and a spreadsheet opens one file as it is. Columns: Number, GUID, Title, Status, Priority, Type, Assigned to, Due date, Labels, Created, Created by, Modified, Modified by, Description, Comment count, Comments, Elements (names), GlobalIds, Sheet, Sheet page, Raised from. RFC 4180 quoting, CRLF, UTF-8 with a byte order mark so a spreadsheet reads the umlauts; text that starts with `=`, `+`, `-` or `@` gets a leading apostrophe (the formula guard of `src/tools/csv.ts`).

The comments carry author names because the person exports the file on purpose. File names: `xray-issues-<model>-<yyyymmdd-hhmm>.pdf` and `.csv`.

## Issues from checks (penetrations and clearance)

Both drawers have an `Issues` block with **Raise issues from results** (`src/issues/clashUi.ts`; the logic is in `src/issues/clash.ts` (pure) and `src/issues/clashRaise.ts`). Each result becomes an issue:

- **Title**: `Penetration: Duct-12 through Wall-3`, or `Clearance 120 mm < 300 mm: Pipe-4 / Beam-9` (the distance and the `tight (m)` limit of the run). Type `Clash`, labels `clash` and `penetration` or `clearance`, priority from the severity (penetration: no opening or an opening too small is High, unknown is Normal, a fitting opening is Low; clearance: touching is High).
- **Components**: both GlobalIds are the selection of the viewpoint. The camera frames the pair (for a long pipe beside a long beam: where they are close, `pairRegion`), with a pin and a snapshot.
- **A view tied to the pair**: a rectangle around the region on the viewpoint's view, with the attachment kind `penetration` (the MEP element and the host) for penetrations and `measurement` (a link with both GlobalIds and the distance) for clearance. It is tied, so the issue gets the 3D, Plan, Section switch and a Plan and Section in the report.
- **Which rows**: penetrations: the selected rows, else the filtered rows of the table; clearance: every clashing or tight pair of the last run (the clearance colouring must be on, with a focus).

**No doubles.** An issue is found again by **the check type plus the sorted GlobalId pair** (`clashKey`), stored on the topic as `clash` in the BCF side file (`xray-markup.json`, optional field `clash: { check, key, a, b, missing? }`), so it survives a BCF export and open. Raising after a re-run raises only the results without an issue. The block shows the counts: **new / already raised / not found in the latest run**.

**Results that no longer occur** are never deleted. An issue of the same check whose pair the latest run does not report (and that the run could have found: the pair must have been in the MEP set and the hosts it analysed, or in the focus and context it looked at; another focus or scope says nothing about it) gets one comment, `Not found in latest run`, and `clash.missing`. `Close n not found` sets the status of those that are still open to Closed. A pair that comes back gets `Found again in the latest run`.

**Batch limit.** Above **200** new results the block asks first: `Raise top 200 by severity` (penetrations: no opening, then an opening too small, then unknown, then a fitting opening, larger sizes first; clearance: the smallest distance first), `Raise all n`, or Cancel. The work runs one issue at a time with a frame between them, shows `Raising issues d / n` and has a `Stop` button, and the issues panel does not jump into the detail of each new issue (`IssuesController.batch`). Scripts: `window.__xrayClash = { config: { maxBatch }, preview(check), raise(check, { limit? }), close(check) }`; `preview` returns `{ fresh, already, resolved }`.

## BCF import

Opening a BCF file keeps working as before (2.0, 2.1, 3.0; the side file, Lines and Components). Every viewpoint with annotations and a camera that can carry shapes becomes a **view linked to its issue** (`sketchFromViewpoint`): the markups are made from the annotations (callout, note, arrow, measurement callout, rectangle, freehand line as pen), numbered in order, the view camera is the snapshot camera, the view holds only that camera, and restoring the view applies the BCF viewpoint (`fromViewpoint`). A viewpoint whose drawing cannot become markup (a foreign line set without a shape) keeps its drawing as it is, drawn by the BCF overlay, and gets no view. The same happens to annotations added through `window.__xrayBcf.addAnnotation` and `addShape` on a viewpoint that has none yet; on a viewpoint that already is a view these calls (and `updateAnnotation`, `removeAnnotation`) go through the view (`BcfController.linked`), so a script never loses an annotation to the next projection. Until the view changes, the drawing of an imported viewpoint stays exactly as the file had it (no relabelling). The session link (`sketchId`, `issue`) is not written to the BCF file; the file stores the derived annotations in the side file, so re-opening an export makes the views again.

## Migration of old markup sets

Old sets kept review data on their markups: a comment thread, a resolved status, an assignee, a due date. Views have none of these any more, and nothing is lost:

- Sets with comments or a non-default status show a banner in the Views tab: **"N views have comments or a status. Make issues of them?"** (singular: "1 view has comments or a status. Make an issue of it?"). `Yes, make issues` converts each set into an issue that links to the view (`migrateLegacy`): title of the view, the note (or a generated line) as description, status `Open` when any markup was open and `Resolved` otherwise, the first assignee, the earliest due date, and every comment as an issue comment (`"<markup number>. <text>"`, original author and date, oldest first). The comments and status are then removed from the view. `Not now` hides the banner for the session.
- Until converted, the legacy comments and status stay in the data and show read-only on the view ("Earlier comments and status") and in search.
- Opening an old markup JSON (or a PDF that carries one) works as before and shows the same banner.
- `window.__xrayMarkup.comment` and the status, assignee and due fields of `update` and `add` no longer change a view (`comment` returns false); the data of old documents is still read and written.

## Related issues

In an issue's detail, **Find related...** asks for the types (any, or one or more), the relation (on the same level, in the same
unit, part or cell, within N metres, within N metres in plan) and the reference (filled with this issue: its external id when
unique, else `#pin number`). **Show related** writes the query into the filter, for example
`type = 'Inspection' AND sameLevel('ABC-123')`, and goes to the list. The list, the pins and **Save as set** all use that
query. While a distance relation is in the filter the list shows a **Distance** at the right of each row, nearest first, the
reference issue is marked in amber, and a translucent sphere (3D) or disc (plan) of the radius is drawn around the reference
pin; **Clear filter** removes all of it. The language is in [sets-query.md](sets-query.md#issue-queries-relations); the
top-bar phrase in [search.md](search.md); the operator is `issues.related` (`xray run issues.related --param ref=ABC-123
--param relation=level --param types=Inspection model.ifc --bcf issues.bcf`). Design: `docs/design/issue-relations.md`.

## Overhead view

**Plan & split > Plan only** in the tool strip (key `O`) (also the palette action `issues.overhead`, and the operator below) opens a plan seen from above over
the 3D stage: north up, the model seen from above (each element as its outline, in its colour), optional grid axes and the outlines and names of the units and
cells of the partitions, a scale bar and a north arrow (turned to the site's true north when the file states it). The pins are numbered
and coloured by the active colour rule, with a legend; hidden pins stay hidden. Drag pans, the wheel or a pinch zooms, double-click fits.

- **Region.** Whole model, a level (the elements of its height band: a slab belongs to the level it is the floor of, a wall or machine to
  the level it stands on), a partition cell (unit, part or cell; its members, its location entry, or its box), the section box, or a
  rectangle: **Select area** (or Shift-drag) draws one on top of the region. Issues without a pin are not on a plan; the title block and
  status count them.
- **Apply current filter** (on by default): the Issues filter, the pin rules and the hidden legend entries decide which pins show. Off:
  every issue in the region, coloured by the same rule.
- **The plan is the model from above** (`overheadHull.ts`, `overheadShapes.ts`, `overheadFootprints.ts` for the classes): the vertices of
  each element are projected onto the plan and their convex hull is simplified to at most 24 points (smallest-area point first): cylinders
  become discs, rotated pipes thin strips. The viewer takes the vertices from the merged geometry (`hullsOfMesh`), the command line keeps
  the arrays web-ifc read (`keepVertices` in `ops/headlessContext.ts`) and makes the hulls on first use; a source without a mesh draws
  the bounds rectangle. Each shape is filled with the element's colour, lightened by its top elevation (16 bands, the 2nd to 98th percentile
  of the tops) with a darker thin outline, and painted band by band from low to high, by top inside a band. Slabs and paving whose top is
  within 0.4 m of grade (the 10th percentile of the bottoms of what stands on the ground) are drawn at 55 % over a very light fill and
  without an outline. Shapes of one colour (5 bits a channel) and band share one `<path>`. Under a pixel is left out, equal outlines are
  drawn once (the highest top wins), over the cap (6,000 shapes) the smallest go first, and over 14 points a shape on average the outlines
  are simplified further. The export says what it did. Pins sit on a pale ring so that they read over the plan.
- **Real models** (`cleanup/mainBody.ts`, `overheadRegion.ts`, `overheadContext.ts`, `overheadLabels.ts`, `modelTitle.ts`; `tests/issues-overhead-real.test.ts`):
  - **Main body.** One distant stray (a Revit origin marker 190 m from a school) no longer makes the building a speck. `mainBody` mirrors the stray rule of
    Cleanup (centre further than 6 times the median distance from the median centre) and leaves a candidate out only when it is alone: a group of 12 or more
    elements that lie together (a detached annex, a fence line) stays in, and nothing is trimmed when more than 5 % of the elements are candidates. The studio's
    Home framing (`renderer.frameAll`, `MergedGeometry.mainBounds`) fits the main body while the zoom range and the far plane still reach the whole model; the plan
    rectangle of a whole-model, level or cell region (and so its area picture and poster) is the main body's. A rectangle or section box you set is taken as drawn.
  - **A bare cutaway plan.** When the drawn walls and slabs of a cutaway level cover under half of the footprint, or a pin lies outside them (a model of
    proxies, parts and members), the other building elements (proxies, parts, members, plates, columns, beams, curtain walls, walls, slabs) go under the plan as
    one group of light outlines (`xo-f-ctx`, no fill); furniture, pipes and ducts never do. The footnote says so. With a plan per level the page opens on the level
    with most issues (`levelFirst`), not the lowest.
  - **Labels.** In a whole-model plan a unit or cell is never labelled with an element name (a colon, or a wall, floor or roof family such as "Basic Wall:YV 21.1:409"),
    the cells of one storey only are kept (the storey with most issues, else the lowest at or above grade; a cell that spans several storeys stays), and a label that
    would collide with another label or with the scale bar at phone size is dropped while its outline stays (in a crowded plan, over 12 outlines, the outlines left without a label go too).
  - **Level of a pin.** An issue with no level of its own is told by the storey its pin height falls in (`levelAt`; the page keeps it as `ls`), so the title tag and the interactive 3D's level buttons (one row along the top of the picture, scrolling sideways) have names; Nearby's same-level still compares only a level the issue has. With issues on
    several levels the title cell of each row starts with a small tag of its level.
  - **Names.** The model name in titles and file names has no `file:` prefix and no extension (`displayModelName`).
- **Export SVG**: one standalone file with embedded styles and a title block (model, region, filter text, date, counts per type, legend),
  `<model>-issues-<region>.svg`. **Export HTML**: that SVG plus a sortable table (number, type, status, priority, title, level and
  location, the properties picked under **Table columns**); hovering a row marks its pin, clicking a pin scrolls to its row; one file,
  a few lines of inline script, nothing loaded from outside. No private properties (a template marks them; person properties are private
  unless it says otherwise), no description, comments, authors or labels; the assignee column only when the assignee opt-in of the
  Issues panel is on. A filter that names a private property is not printed.
- **Phone**: the bar wraps, buttons are 36 px, pinch and drag pan and zoom the plan, the export buttons stay in view.
- **GPS page in the HTML** (opt-in under **GPS page (HTML)**; `overheadGps.ts`, `overheadGpsPage.ts`). Needs a location for the model:
  IfcMapConversion in a UTM system, IfcSite latitude/longitude with TrueNorth, or one set by hand (Settings > Map > Align manually...).
  Without one the option is disabled and the dialog says why and where to set it. With **GPS** the file embeds the transform (plan
  metres <-> latitude/longitude, the same local frame as the 3D map layer) and each issue's place, and becomes a live map page (pan,
  pinch, wheel, fit; pins keep their pixel size). There is no basemap: no satellite or street tiles (removed; the plan is the model).
  - **You are here**: `watchPosition` with high accuracy; a dot with its accuracy circle; **Follow me** keeps the dot centred. Messages for:
    no location service, permission denied, a page that is not a secure context (http; `file://` is tried), accuracy worse than 25 m, and
    a position more than 500 m outside the plan ("You are 2.2 km from the site": no dot, but distance and Directions work).
  - **Course and trail**: `XG.courseStep` works on east/north metres from the fixes: a fix within max(2.5 m, accuracy radius) of the last
    accepted one is jitter and ignored; an accepted step is smoothed as a unit vector (0.55 old, 0.45 new), so the course does not jump and
    turns the short way past north. A solid arrow on the dot shows it (dimmed after 8 s without a step); a trail of the last 30 positions
    (1.5 m apart at least) is drawn behind the dot. Both live in page variables only: never stored, never sent.
  - **Compass**: a rose on the map, a dial turned to true north (the model's georeference) with a wedge for the device heading
    (`webkitCompassHeading` on iOS after the permission tap on **Compass** or the rose, `deviceorientationabsolute` elsewhere). No sensor:
    the rose shows north only, with a notice on touch devices. **Heading up** (off by default) rotates the plan about the view centre by
    `upRotation(heading, north)`, eased; the heading is the compass, else the walking course; pins, labels, bubbles and the dot are
    counter-rotated (`--ur`) so they stay upright; panning, pinching and hit tests undo the rotation.
  - **Navigate**: select a pin or a row for "38 m, NE (47°)" and an arrow on the plan, updated as you move, and a **turn hint** from
    `XG.angDiff` and `XG.turnText`: the signed angle (wrapping at 0/360) from the reference heading to the bearing of the pin; within 15° "Straight ahead",
    beyond 150° "Behind you", else "Turn N° left/right" (to 5°). The reference is the walking course while a step happened in the last 8 s, else the
    compass ("the way you face"), else the last course. A Distance column in the table; **Next nearest open issue** (open = not resolved,
    closed, done...; press again for the next one); **Directions** per row and for the selection: `geo:` on Android, maps.apple.com on iOS,
    Google Maps web elsewhere, with the issue's place only, opened by a tap.
  - **Pin clusters**: `XG.cluster` greedily merges pins within 24 px of one another (grid hash, so linear time) into a bubble with the count and
    a pie by colour (majority first, three colours and the rest). Pins at one point always merge. Tap a bubble: zoom in to its members, or a
    list of its issues when they share a point. The selected pin is excluded and drawn on top; the table and Next nearest stay per issue.
    The viewer's plan and the 3D pins group the same way (see Pin groups below).
  - **Calibrate**: stand at a pin, select it, **I'm at this pin**: the plan's place is shifted by the offset; at a second pin 5 m or more
    away the rotation is fixed too. Shown in metres, **Reset calibration** clears it; kept in `localStorage` of that file (try/catch) only.
  - **Privacy**: no tracking, no analytics, **no network request**. The file carries a Content-Security-Policy `default-src 'none'`,
    `connect-src 'none'`, `img-src data:`: nothing is loaded from outside, and the page has no tiles, images, fonts or scripts of its own to
    load. The only `http(s)` text in it is the SVG namespace and the maps-app links of Directions, which open only when tapped
    (`tests/issues-overhead-map.test.ts`). Position, course and trail are kept in memory; only the calibration offset is stored.
  - Browser notes: iOS Safari needs https and a tap for the compass; Chrome treats `file://` as secure but Safari and some Android
    file viewers do not give a location to a file (host it over https or use the browser's own file open); Firefox asks each time.
- **Pin groups, in the plan and in 3D** (`pinCluster.ts`; `XG.cluster` in `overheadGps.ts` is the same algorithm as plain JavaScript and
  `tests/issues-split.test.ts` runs both on one input). Pins within 15 px of one another on the plan, and 28 px on the 3D view, merge into a count bubble
  split by colour as a pie (majority first, three colours and the rest); the selected pin is never in a group and is drawn on top. Zoomed out
  there are groups, zoomed in they split. A tap on a bubble zooms the plan in to its members, or lists the issues when they share a point (a
  list of `#number title` rows); in 3D it frames the members, or lists them. Only the numbered SVG pins group (below about 200 issues,
  `pinDisplay.ts`); the points layer above is left alone. `BcfController.pinHide` takes the grouped pins out of the markers; the bubbles are
  the `pin-groups` layer of the shared overlay (`pinOverlay3d.ts`).
- **HTML with 3D pictures** (viewer only; the command line has no renderer, says so and writes the page without them).
  **HTML options** (next to **GPS page (HTML)**) holds: **3D picture of the area** (on by default), its **Camera** (a 3/4 view framed on the region,
  or the current view), **Also a 3D shot per issue** (off by default), and the size estimate. The area picture is ONE render of the region in the
  display mode you have (1280 x 800, WebP, JPEG where WebP cannot be written), shown beside the plan (stacked on a phone) with the pins as an
  SVG over it: their positions are projected when the file is made, so the numbers and colours are those of the plan, stay crisp, and
  hovering or selecting a pin on the plan or a row of the table highlights the same number in the picture (and the reverse: click a pin in
  the picture). With **Also a 3D shot per issue** each placed issue gets a picture at 960 x 600 (WebP, quality 0.74) from its viewpoint when it has one, else framed on
  the anchored element or the pin (`framingBox`: a small element as it is, a huge one or none as a box around the pin); its own number and the pins
  within 40 m are numbered on it. Selecting a pin or a row swaps the area picture for that issue's shot; **Back to the area** returns; **Previous**
  and **Next** walk the table in the order it is sorted. The file has no size limit and the pictures are never stepped down: the dialog shows the
  estimate first and the status line the real sizes. GPS mode works alongside (the live map page gets the same picture pane). The pictures are the
  model with pin numbers: no property values and no names, and they are `data:` images under the page's Content-Security-Policy. Code:
  `overheadShots.ts` (picture settings, estimates), `overheadShotsUi.ts` (rendering, viewer), `overheadShotsPage.ts` (the page).

## Split screen: the plan beside the 3D view

**Split with 3D** in the overhead bar, **Plan & split > Split with 3D** in the tool strip, the palette action `issues.split` and the operator
`issues.split {on, ratio}` (effect view; palette and script) dock the overhead plan beside the live 3D view: left and right on a desktop, top and bottom
on a phone or a window 700 px wide or less. A draggable divider (also the arrow keys when it has focus, double-click for 55 %) sets the ratio, 20 to 80 %;
the ratio is remembered per browser (`localStorage`, in try/catch: without storage it is the default). Escape and the Close button give the normal layout
back. Code: `splitMath.ts` (layout state, camera glyph, framing, look from here, centring: no DOM, tested), `splitUi.ts` (the controller),
`overheadUi.ts` (the plan side: `dock`, `setSelected`, `setHover`, `setCamera`), `pinOverlay3d.ts` (the 3D side), wired in `plugins/fieldIssues.ts`.

- **One selection.** The pins show in both panes with the same numbers, colours, filter and pin rules. Selecting a pin in the plan, in 3D or in
  the Issues list highlights it in both (a ring that pulses). In 3D the camera flies to the topic's viewpoint when it has one, else frames the
  anchored element (or, when that is huge, a box around the pin) or the pin point at a sensible distance (`frameIssue`). The plan puts the pin in
  the middle without changing its zoom, unless the pin was outside the view, when it widens just enough to keep the old middle in sight
  (`centreOn`). Hovering a pin in one pane marks it in the other.
- **The camera on the plan.** A glyph with a view cone (the horizontal field of view) at the eye of the 3D camera, pointing the way it looks
  (a camera looking straight down takes the heading from the screen's up), updated live as you orbit.
- **Look from here.** Alt-click (Ctrl or Cmd-click) on the plan, or press **Look from here** and click: the 3D camera goes to that plan point, 1.6 m
  above the floor of the selected issue (its level when known, else 1 m under the pin), looking at the issue.
- **Panes.** The renderer resizes to the 3D pane; picking, the hover card and the section tool work in it; the view cube and the pin legend move
  into the 3D pane. On a narrow pane the plan's bar shows only the region, Split, Look from here, Fit and Close.

- **Operator** `issues.overhead {region, filter, format, props, gps}` (effect export; palette, cli, mcp; the pictures are only made in the viewer's dialog): `region` is `model`,
  `level:<name>`, `cell:<scheme>/<key>` or `box`; `format` `svg` or `html`. Headless (`xray run issues.overhead --param region=level:Grade
  --param format=html model.ifc --issues x.bcfzip --out plan.html`) the outlines come from the vertices web-ifc read, every issue of
  the BCF is used (there is no filter state) and colours are by type; `box` needs the viewer. `gps` (boolean) is for `format=html` and
  needs a located model: on the command line FZK-Haus (IfcSite) and Process-Plant (IfcMapConversion, IfcSite) work (`xray run issues.overhead
  --param format=html --param gps=true --issues x.bcfzip --out plan.html models/Process-Plant.ifc`). The `basemap` parameter is gone. With `gps` the page has a Nearby mode (flip through the issues within a radius of you or of an issue, nearest first, wrapping, by buttons, swipe or keys); `nearby` (metres, 5 to 500, default 25) is the radius it starts with, also `--nearby` on the command line and a job key. `nearPin` (a pin number, also `--near-pin` and a job key) starts the page in Nearby locked on that issue; on the page a long-press or right-click on a pin ("Work near this") or the Near # field does the same, and the Issue tab has a What's nearby button. Nearby needs no GPS: a selected pin's panel (viewer or any exported page with the panel) offers What's nearby, lists the five nearest by plan distance, and re-anchors only on Re-centre here.

### What is new since the last pack

`issues.overheadBatch` always writes `issues-state.json` (format `xray-issues-state/1`: key, number, title, type, status, a 16-hex hash and the page files of each
issue; sorted by key, so two runs on the same input differ only in `made`; in the viewer it is in the zip). The key is `<source>:<externalId>` (lower case; the dedupe key
of `importPlan.ts`, so a list imported again with new GUIDs still matches), else `guid:<guid>`. The hash (`pinHash` in `overheadSince.ts`, plain JavaScript, no crypto) is made of what
the page shows: title, type, status, priority, level, place, assignee (only with the people opt-in), the property cells, x and y to 0.1 m and the links when the panel shows them. The file holds nothing
the pages leave out (`tests/issues-since.test.ts` checks a private property and a person property). The `since` parameter of `issues.overhead` and `issues.overheadBatch`
(`--since FILE|DIR`) compares each page with such a file: `new`, `changed` (with the old status for "was Open") and, per page file, `gone`. The page gets a solid or dashed ring on the pin
(`overheadSincePage.ts`), a Since column, the line `Since <date>: n new · n changed · n no longer listed`, a "New and changed only" checkbox (a class on `body`, pure CSS) and the
list of the issues no longer listed; `changedOnly` (`--changed-only`) drops the others from the page. Without `since` the pages are byte for byte as before. The viewer's export dialog does not
offer the comparison yet (the operator in the palette does, with a file picker for `since`).

### Issue rounds from a script

The animation script (`animation-script-grammar.md` section 3.3) can walk an inspector round the issues: `repeat for each issue`, `walk to issue`,
`fly to issue`, `examine issue`, `set status of issue` and `complete issue`. The score cues are `issueWalk`, `issueFly`, `issueExamine` and `issueStatus`
(`anim/score.ts`); `anim/viewerHost.ts` runs them against `issues/walkSim.ts`, the one state the panes draw from (the walker and its trail, the issue examined,
the simulated statuses and the counter). `walkHost.ts` is the viewer part (camera follow, selection ring, the counter on the stage), `overheadUi.ts` draws the
marker, the trail and the recoloured, ticked pins on the plan (`setWalk`, `setSim`), `pinOverlay3d.ts` the marker, trail and ticks in 3D, and the pin colours
come through `syncPins` in `plugins/fieldIssues.ts`. The statuses are never written: `SimStatuses.end()` forgets them when the score ends or is stopped.
The maths (order of a round, walk time, trail fade, counter) is in `walkMath.ts` (tests: `tests/issue-walk.test.ts`; smoke: `bench/smoke-issue-walk.mjs`).
`window.__xrayField.walk` offers `issueSource()`, `look()` and `state()` to scripts and tests.

## Photos

An issue can carry photos, added in one flow from a phone or a desktop: capture, mark up, add.

**Where.** A **Photo** button is in the issue details (the Properties tab of the right sidebar) and in the quick create form of the field panel (**Start from a photo**: the issue is made after the picture). The camera button of the toolbar asks **Add a photo to which issue**: the selected issue first, then the nearest, **New issue** last. On a phone **Photo** opens the camera (`<input type=file accept="image/*" capture="environment">`) and **From gallery** a plain picker; on a desktop it is a file picker, a drop onto the issue or a paste. Several photos can come at once.

**On import** (`src/photos/process.ts`, `browser.ts`, `exif.ts`): the picture is decoded with `createImageBitmap` (the Exif orientation is honoured), scaled to at most **2048 px** on the long side, re-encoded as JPEG (about 0.82) and given a **320 px** thumbnail. Before that the Exif is read: the time (DateTimeOriginal with OffsetTimeOriginal, else the GPS time), the position (latitude, longitude, altitude) and the direction the camera pointed (GPSImgDirection). They are **kept as the photo's own metadata** (`takenAt`, `lat`, `lon`, `alt`, `heading` on its record) and written back into the re-encoded JPEG as a **minimal Exif block**: Orientation = 1 and those tags only, so the file stays self-describing when it leaves in a BCF or a download. Everything else is dropped because it can identify a person or a device: Artist, Copyright, owner names, body and lens serial numbers, maker notes, software, the Exif thumbnail, XMP and IPTC; the original bytes are never kept. The thumbnail carries no metadata. This is the position of the picture; it is separate from the live device position of the GPS page, which never leaves that page. When the camera wrote a position and the model has a map location, the sheet offers **Place the pin where the photo was taken** (off by default). The viewer shows the time and a **Located** badge (the position is its tooltip); an issue's photos are listed in the order they were taken. There is no worker: `createImageBitmap` decodes off the main thread and the encode is a canvas call.

**Markup** (`editor.ts`): a full-screen editor with arrow, circle, freehand, text, colours, undo, pinch-zoom and big targets, closed with **Done** or **Skip**. The marks are a **vector layer** over the photo (fractions of the picture), so the original stays intact and the markup can be edited again from the viewer. Thumbnails, the report and the exports use the flattened picture.

**Storage** (`store.ts`): the pictures are Blobs in IndexedDB (`xray-photos`), beside the issue store; the issue holds only a small record (`BcfTopic.photos`: id, caption, taken-at, size, markup). A delete is a tombstone, so **Undo** (the toast, the strip button, the own-undo list) brings it back; tombstones are purged when the store opens. The strip shows the storage used and warns from 80% of the quota. Pictures never go into params, share links, saved views, presets or packed pages.

**Show.** A thumbnail strip in the issue details (Properties tab); the full-screen viewer (swipe, pinch-zoom, caption, markup toggle, **Edit markup**, delete); the first photo's thumbnail on the pin hover card; the photos, flattened and captioned (with the time and coordinates), in the Issue PDF report.

**BCF** (`bcf/photoBcf.ts`): each photo is a flattened JPEG DocumentReference with the file in the zip, and an `xray-markup.json` sidecar entry (`photos[]`) with the record, the markup and, when there is markup, the unmarked picture as an extra file, so the vector markup round-trips. The position and time go wherever the photo goes: the record in the side file and the Exif block of the JPEG in the zip. On import the sidecar photos come back by file name; image DocumentReferences and extra viewpoint snapshots from other tools become photos (re-encoded without Exif).

**Exported pages.** The `photos` parameter of `issues.overhead` and `issues.overheadBatch` (default **false**; the gear Export checkbox, `--photos` on the command line, `photos` in a job) puts the flattened photos of each issue in the panel's **Picture** group as thumbnails; a tap opens a larger view. They are embedded as JPEG data of at most 1024 px, each with its time and, when it has one, its position (in the page data and in the JPEG's minimal Exif block). With it off nothing of a photo is read or embedded. On the command line only pictures of 1024 px or less are embedded (no decoder runs there).

**Operators.** `issues.photoAdd` (issue number, file or base64 data, caption, markup), `issues.photoList`, `issues.photoRemove` (undo: own). On the command line they change the issues of `--issues FILE.bcfzip` and write `issues.bcfzip` under `--out`; `photoAdd` accepts only a JPEG that is upright, at most 2048 px, keeps its time and position and rewrites the Exif block at byte level without the rest; anything else is refused with the reason (the viewer converts it).

Tests: `tests/photos-exif.test.ts`, `photos-store.test.ts`, `photos-bcf.test.ts`, `photos-export.test.ts`; smoke: `bench/smoke-issue-photos.mjs` (phone viewport).

## Search and status bar

The top-bar search has a section **Issues** ([search.md](search.md)): title, description and comment text, every word must match, a title hit ranks above a description hit above a comment hit; the row says which field matched. Enter opens the issue and brings its view back. Views have their own section **Views** (name, note, issue title). `searchIssues` in `src/issues/search.ts` is pure.

The status bar shows `N open issues` (issues of the loaded model whose status is not resolved, closed, done, solved, completed, rejected, cancelled, fixed or verified; `isOpenStatus`). Clicking it opens the Issues tab with the `Open` chip.

## Keys, commands and ids

`K` (action `markup.toggle`) opens the Views tab on the filter `With drawings`. `tool.markup` and `tool.bcf` are kept as aliases (Views tab on `With drawings`, Issues tab); `markup.new`, `markup.open`, `markup.pdf`, `markup.json`, `bcf.open`, `bcf.create`, `bcf.export`, `bcf.clear` work as before (the ones that used to need a drawer open the tab first). New: `issues.open`, `issues.sketches` (the Views tab on `With drawings`), `issues.edit` (toolbar for the active view), `issues.done`. A packaged page whose boot config says `openTool: "bcf"` or `"markup"` (or lists them in `tools`) opens the tab.

## File formats

Additive only. The markup document stays `xray-markup-set/1`: a set may carry `note`, `issue` (`{ topic, viewpoint }`) and `fromViewpoint`; older readers ignore them and old documents read as before (comments, status, assignee, due keep reading and writing). The BCF side file gained the optional per-viewpoint `derived` marker (above); older readers ignore it. The PDF report and its attached JSON are unchanged (the table still lists legacy status and comments of a set that has them). Names, e-mail addresses and pictures of people stay out of params, share links, saved views, presets and packed pages (the leak test); the author text of views and issues lives in the markup JSON and the BCF file only, as before. The side file also gained an optional topic field `clash` (`{ check, key, a, b, missing? }`: the check result an issue was raised from, see "Issues from checks"); a topic with only a `clash` still gets a side file.

## Tests

Unit: `tests/views-unified.test.ts` (the merged list of saved views and drawing layers, the filters, issue membership, legacy sketches, the link in the stored document, the two entry points), `tests/work-store.test.ts` (round trip, per-model isolation, restore, debounce, clear all, nothing in the places that travel), `tests/issues-report.test.ts` (the report model, the CSV escaping, the PDF re-read with pdf-lib: page count, link annotations, outline, pictures, authors), `tests/issues-clash.test.ts` (the dedup key, the merge plan, top N by severity, the pair region, the penetration and clearance results, the side file), `tests/issues-link.test.ts` (linking, projection of the drawing, BCF import into views, migration, formats), `tests/issues-search.test.ts`, `tests/issues-derived-views.test.ts` (plan cut height, framing, section direction and depth, the target of each attachment, derived viewpoints in the export, the side file marker, no drawing layer for a derived viewpoint, no doubling). Smokes (one at a time): `bench/smoke-issues.mjs` (tabs, the Views list, Draw on this view, Make issue, the link both ways, status bar, search, banner, phone; screenshots `bench/issues-panel.png`, `issues-sketch-toolbar.png`, `issues-phone.png`, `views-drawings.png`), `bench/smoke-derived-views.mjs` (the switch in the toolbar and the issue detail, Plan, Section and 3D with the clip planes, a user section kept, export 2.1 and 3.0 with derived viewpoints, open again, phone at 360 px), and `smoke-markup.mjs`, `smoke-bcf.mjs`, `smoke-bcf-markup.mjs`, `smoke-markup-attach.mjs`, `smoke-markup-scope.mjs`, `smoke-issue-report.mjs`, `smoke-issue-clash.mjs`.
