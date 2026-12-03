# Performance and modularity review (web/)

Read-only review at v38 (6394f86). Sizes come from a production `vite build` into a scratch folder and from the checked-in `web/dist-single/xray-viewer.html` (11.95 MB of text). Frame costs were read from the code, not measured in a browser.

## Do now

1. **The single file carries the PDF libraries twice.** (S, low risk)
   - Evidence: `vite.single.config.ts:32` swaps `pdfRuntime` only when the importer path contains `/sheets/`. `src/map4d/scheduleController.ts:16` imports `../sheets/pdfRuntime` from outside that folder, so the default runtime is bundled too. The app module holds pdf.js, pdf-lib and a 1.39 MB base64 pdf.js worker, next to the 0.75 MB gzip copies.
   - Fix: match on the resolved file path, not the importer folder. Make the build fail if `@licstart` appears in the app chunk.
   - Gain: about 2.2 MB off the file (rough: 1.39 MB worker + 0.37 MB pdf.js + 0.43 MB pdf-lib), and one PDF engine at runtime, not two.

2. **Embedded sample models are raw base64.** (S, low risk)
   - Evidence: the four GLBs are 1.83 MB raw and 0.28 MB gzipped; the embed block is 2.94 MB. The IFC sample already goes in gzipped (`inflateEmbedded`).
   - Fix: gzip GLB and sidecar in `build-single-file.mjs`; inflate in `app.ts:189`.
   - Gain: about 2.4 MB.

3. **Every plugin loads at start.** (M, medium risk)
   - Evidence: `plugins/index.ts` imports 50 plugins statically. The entry chunk is 3.69 MB (1.15 MB gzip). Source by folder: classify 1.0 MB, anim 0.57 MB, bcf 0.31 MB, sheets 0.29 MB, pointcloud 0.26 MB, markup 0.23 MB, schedule + map4d 0.43 MB. `ui/helpText.ts` alone is 391 KB and is imported by `ui/help.ts:4` and `plugins/help.ts:30`.
   - Fix: add `load: () => import(...)` to `XrayTool`. `install()` registers only the button, actions and a stub; the drawer loads on first open. Start with helpText, the anim script parser and compiler, classify providers, pointcloud, xr and the 4D tab.
   - Gain: likely 40 to 50% off the entry chunk. No size change for the single file, which inlines everything.
   - Risk: the documented plugin order in `index.ts`, and smokes that call `window.__xray*` right after ready.

4. **Opened models are never released.** (S, low risk)
   - Evidence: `USER_MODELS` (`app.ts:51`) has `set` and `get` but no `delete` anywhere. Each entry keeps its `MergedGeometry`, including `subCache` (`model/merged.ts:55`), a copied geometry plus a BVH per element touched. `bench/RESULTS-large-ifc.md` reports 1.2 to 3 GB resident for one 100k model.
   - Fix: on switch, dispose the previous model's caches; keep only the source bytes or a re-open handle; delete on remove.
   - Gain: a second large model no longer risks running out of memory.

5. **Unbounded pair caches.** (S, low risk)
   - Evidence: `render/geometry.ts:35-36` key `distCache` and `intersectCache` by `"a:b"` strings with no limit; `subCache` has none either.
   - Fix: numeric keys (`a * n + b`) and a size cap with LRU or clear-on-threshold.
   - Gain: bounded heap during clash and penetration runs on 5k+ models; fewer string allocations in Algorithm 1.

## Next

6. **Gzip the single-file app module.** (M) It is 7.30 MB raw and 3.02 MB as gzip + base64. Reuse the Blob-URL import the PDF path already uses. Together with 1 and 2 the file drops from about 12 MB to about 5 MB. Risk: start-up then needs `DecompressionStream`, so keep a plain fallback.

7. **State is polled, not announced.** (M) `undo.ts:297` walks every lil-gui controller (about 280 `.add` calls) every 100 ms. `presets.ts:355` hashes all params each second. `topBar.ts:208`, `section.ts:414`, `imaging.ts:253` and `tools/builtin.ts:51` run `setInterval` at 250 to 500 ms. The sidebar, right sidebar, toolbar and gizmo refresh on frame timers. All of it runs when idle, and the intervals also run in a hidden tab. Fix: one `settingsChanged` event from the lil-gui `onChange` and `onFinishChange` hooks, plus the existing `onStatic`. Gain: near-zero idle CPU and better battery life on phones.

8. **Draw-on-demand check walks the scene every frame.** (S) `renderer.ts:947-1010` traverses all objects and uniforms, then runs `JSON.stringify([imaging, peel, behind])`. `peel.focus` is the full focus id list, so a 5k selection is stringified at 60 Hz. Fix: a version counter in `setPeel`, `setImaging` and `setBehind`; keep the traverse.

9. **Tree refresh forces layout four times a second.** (S) `treeView.ts:405-406` reads `clientHeight` and `scrollTop` and rebuilds the HTML string before comparing. Fix: skip unless a selection, hidden or scroll version changed. The tree is already virtualised, and results tables are capped at 200 to 300 rows (`classify.ts:496`, `identity.ts:371`). The issues list (`issues/ui.ts`) has no cap, so check it with 1,000 topics.

10. **`window.__xray*` globals act as the seam between plugins.** (M) There are 62 distinct globals in 83 production files, with about 115 calls into another feature's global (`cinematic.ts:581-630` into `__xrayFlythrough`, `issues/ui.ts:430` into `__xrayBcf`, `app.ts:239` into `__xray4dSchedule`). They are untyped at the call site, order-dependent, and block finding 3. Fix: a typed `app.services` registry (`provide` and `get`); keep the globals as thin aliases for smokes and scripts.

11. **Plugins import each other.** (M) There are 40 distinct plugin-to-plugin imports, 8 of them into `sidebar` and 5 into `bcf`. Eight non-plugin modules import from `plugins/` (cinematic, section, hoverInfo, bcf). Fix: move the shared pieces (`addSidebarTab`, `collapseSidebar`) to `ui/`, and add a lint rule that forbids `plugins/*` imports outside `plugins/index.ts`.

## Later

12. **God files.** (L) `plugins/classify.ts` 1,949 lines, `classify/service.ts` 1,768, `plugins/classifyReview.ts` 1,618, `bcf/controller.ts` 1,656, `markup/controller.ts` 1,507, `render/renderer.ts` 2,319 (imaging, peel and OIT could be pass modules). Split along the lazy boundaries of finding 3.

13. **One runtime import cycle.** (S) `app.ts` -> `plugins/index` -> `plugins/revision` -> `revision/controller.ts:7` -> `app` (for `USER_MODELS`). Move the model store to `model/userModels.ts`. A custom strongly-connected-components script over value imports found no other cycle; madge was not available offline.

14. **Duplicated download helper.** (S) There are ten private `download()` functions (views, presets, flythrough, classStyles, exportParams, xr, cleanup, sheets, markup, plus `downloadBlob` and `downloadText`), with 24 `createObjectURL` calls against 22 `revokeObjectURL`. Fold them into `tools/download.ts`. CSV and `esc()` are already shared.

15. **Listeners.** (S) There are 101 `window` or `document` `addEventListener` calls against 54 removals. Most belong to install-once plugins and are harmless today. They become leaks once drawers load and unload under finding 3, so make `panel()` cleanup functions mandatory.
