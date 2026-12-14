# Studio: a short main path (simplification)

Status: approved by the owner ("do the simplifications"), 2026-12-14.

## Why

The field page got better when we hid most of it. The studio opens with about 62 visible controls:

- 17 unlabelled icons in the tool rail;
- 5 tabs in the right sidebar;
- 19 buttons around the navigation cube;
- diagnostic counters in the status bar.

Many of them duplicate each other. Examples: the rail's X-ray and Imaging duplicate the top-bar modes, and the rail's Classify duplicates the Classification tab. Others are specialist tools: scans, concrete, WebXR, cleanup, large-model settings.

The main job is to see the model and the issues in 2D and 3D and read them. Navigation and editing come second.

Testing on five real models (`scratchpad/rv/REPORT.md`) showed that the useful path is: open, pick a mode, select or search, section, measure, plan, issues, export.

## Rule

Nothing is removed. Every tool, panel and setting stays reachable by:

- its key;
- its action;
- the search bar (commands and settings);
- a **More tools** list;
- the new setting `ui.showAllTools`.

`ui.showAllTools` defaults to false. True gives back today's layout exactly. It has scope user, lives in the settings registry, and has a row in the search bar ("Show all tools").

## Changes (with `ui.showAllTools` off)

1. **Tool rail.**
   - The rail shows only: Open model, Section, Measure, Plan & split, Penetrations, Photo, then a **More tools** button (`⋯`, label "More tools").
   - More opens a flyout list. Each row shows the tool's icon, its name and its key. The rows are grouped:
     - **Look:** Presets, X-ray, View modes, Imaging.
     - **Check:** Clearance, Cleanup, Classify.
     - **Data:** Scan, Large model, Concrete (keep its experimental dot).
     - **Other:** WebXR.
   - A tool opened from More behaves as it does today: its drawer opens and its rail button shows while the drawer is open. A tool that is active or has state on (X-ray off, a clearance colouring, a scan loaded) is shown on the rail too, so the state is never invisible.
   - The rail gets visible names on hover: the existing tooltip, shown quickly.
2. **Right sidebar.**
   - Visible tabs: **Properties** and **4D**.
   - A `⋯` tab menu at the end holds Classification, Parameters and Script.
   - Choosing one shows that tab until the sidebar is closed or another tab is chosen.
   - Actions and keys that open those tabs still work.
3. **Navigation cluster.**
   - **Section strip.** Shown in full only while a section exists, or after you open it with its toggle. The strip is the plane X/Y/Z, flip, caps, box and clear buttons (7). When idle it collapses to one "Section" button.
   - **Roll and turn arrows.** The four buttons around the cube show on hover or focus of the cube (and always on touch, as today if needed).
   - **Kept as they are:** Home, Ortho, collapse, pointer modes, Walk, and Undo and Redo.
4. **Status bar.**
   - Kept: the model and element count, open issues, the selection and the message.
   - Moved into the `ⓘ` Status details popover: the x-ray tier text, the bucket counts (`F · H · N · far`) and the frame time. "Technical traces next to human messages" stays true, but one click away.
   - When x-ray is off, nothing is shown for it.
5. **Selection you cannot see.**
   - When an element is selected from the tree, the search or an issue, and its box covers less than about 1% of the view, show a small, quiet hint in the status message: "Selected element is small in this view. Press F to frame it."
   - Use the existing frame-selection action and key; check which key it is and say that one. Do not fly the camera automatically.
   - The real-model run found the selection invisible at whole-building scale.

## Not in scope

- Moving features between tabs.
- Changing any operator, action or file format.
- The field page.
- The issue panel.

## Tests

- Unit tests for the visibility rules: which rail tools show, and when a More tool is promoted because it is active.
- Smokes:
  - Update every smoke that clicks a rail button now hidden. Use the action, or open More, or set `ui.showAllTools` at the start of that smoke.
  - Add `bench/smoke-simple-studio.mjs`. It counts the visible controls at start, which must be at most about 35, and checks that:
    - More lists every hidden tool and each opens;
    - `ui.showAllTools` gives back the full rail;
    - the section strip expands and collapses;
    - the status details hold the bucket counts.
