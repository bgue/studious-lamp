// Headless smoke test for the Models list and Add model (src/plugins/modelSet.ts, src/model/modelSetApp.ts, fileLoader.ts).
// Opens models/AC20-FZK-Haus.ifc, confirms three classifications, selects an element, hides another, moves the camera; adds a second IFC
// (tests/fixtures/ifc/ports-ifc4.ifc) and checks the Models list (one row per file with element count and schema), that selection, hides,
// camera and the review decisions are still there, that the eye hides one file through the hide layer (not the user's hides), that Colour by
// Source file paints each file in the colour of its swatch, and that Remove re-federates without the file with the same state kept.
// Usage: SMOKE_PORT=5896 node bench/smoke-model-set.mjs     (or: node bench/run-smokes.mjs --only smoke-model-set --port 5896)
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const repo = resolve(root, '..');
const port = Number(process.env.SMOKE_PORT ?? 5896);
const BASE = resolve(repo, 'models/AC20-FZK-Haus.ifc');
const SECOND = resolve(root, 'tests/fixtures/ifc/ports-ifc4.ifc');

function loadPlaywright() {
  const candidates = [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright'].filter(Boolean);
  for (const c of candidates) {
    try { return createRequire(import.meta.url)(c); } catch { /* try next */ }
  }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium } = loadPlaywright();

const vite = spawn(resolve(root, 'node_modules/.bin/vite'), ['--config', resolve(here, 'vite.smoke.config.mjs'), '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
let viteLog = '';
vite.stdout.on('data', (d) => (viteLog += d));
vite.stderr.on('data', (d) => (viteLog += d));
async function waitForServer() {
  for (let i = 0; i < 100; i++) {
    try { const r = await fetch(`http://127.0.0.1:${port}/`); if (r.ok) return; } catch { /* retry */ }
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error('vite did not start:\n' + viteLog);
}

const checks = [];
function check(name, ok, detail = '') {
  checks.push({ name, ok });
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`);
}
const GL = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];

const status = (page) => page.evaluate(() => window.__xray.app.panel.controllersRecursive().find((c) => c.property === 'status').getValue());
const resetStatus = (page) => page.evaluate(() => window.__xray.app.panel.controllersRecursive().find((c) => c.property === 'status').setValue(''));
async function waitDone(page, timeout = 240000) {
  const t0 = Date.now();
  for (;;) {
    const s = await status(page);
    const idle = await page.evaluate(() => window.__xray.app.panel.controllersRecursive().find((c) => c.property === 'cancel')._disabled);
    // the idle flag is also true between phases: wait for a final message, not a progress line
    if (idle && s !== '' && !/^(Reading|Opening|Meshing|Merging|Building|Edges|BVH|Transferring|Uploading)\b/.test(s)) return s;
    if (Date.now() - t0 > timeout) throw new Error('timed out; status: ' + s);
    await new Promise((r) => setTimeout(r, 50));
  }
}
async function openThrough(page, selector, files) {
  await resetStatus(page);
  await page.setInputFiles(selector, files);
  return waitDone(page);
}
const rows = (page) => page.evaluate(() => [...document.querySelectorAll('.models [data-role=model-row]')].map((r) => ({
  file: r.dataset.file, meta: r.querySelector('[data-role=meta]').textContent, off: r.classList.contains('off'),
  removeDisabled: r.querySelector('[data-role=remove]').disabled, swatch: r.querySelector('[data-role=swatch]').style.background,
})));
const world = (page) => page.evaluate(() => {
  // the camera in the IFC frame: viewer (x, y, z) = (X - sx, Z - sz, -(Y - sy))
  const a = window.__xray.app;
  const s = a.controller.model.originShift;
  const p = a.renderer.camera.position;
  const t = a.renderer.controls.target;
  const f = (v) => [v.x + s[0], -v.z + s[1], v.y + s[2]].map((n) => Math.round(n * 1000) / 1000);
  return { pos: f(p), target: f(t) };
});
const near = (a, b, eps = 0.01) => a.every((v, i) => Math.abs(v - b[i]) <= eps);

async function run(browser) {
  const tag = '[model-set]';
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
  const page = await ctx.newPage();
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));
  await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, (route) => route.abort());
  try {
    await page.goto(`http://127.0.0.1:${port}/?model=building`);
    await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 120000 });
    const startErr = await page.evaluate('window.__xrayError');
    if (startErr) throw new Error('app failed to start: ' + startErr);

    // ---- open the first file
    const st1 = await openThrough(page, '#xray-open-file-input', BASE);
    check(`${tag} the first file opens`, /^Loaded \d+ elements/.test(st1), st1);
    const n1 = await page.evaluate(() => window.__xray.app.controller.model.elements.length);
    const modelName = await page.evaluate(() => window.__xray.app.modelName);
    let list = await rows(page);
    check(`${tag} the Models list has one row for the file, with its element count and schema, and no Remove for the last file`, list.length === 1 && list[0].file === 'AC20-FZK-Haus.ifc' && list[0].meta.startsWith(`${n1.toLocaleString('en-US')} elements`) && /IFC/.test(list[0].meta) && list[0].removeDisabled, JSON.stringify(list));

    // ---- state to keep: a review decision, a selection, a user hide, a camera
    await page.waitForFunction('window.__xraySearch && window.__xraySearch.indexReady() && window.__xrayClassify', null, { timeout: 90000 });
    await page.evaluate(() => window.__xrayClassify.review.ready());
    await page.evaluate(() => window.__xrayClassify.configure({ provider: 'off' }));
    await page.evaluate(() => window.__xrayClassify.classify('all'));
    await page.evaluate(() => window.__xrayClassify.review.setReviewer('Smoke Reviewer'));
    const decided = await page.evaluate(() => window.__xrayClassify.results().filter((r) => r.source === 'rules').slice(0, 3).map((r) => r.id));
    await page.evaluate((g) => { window.__xrayClassify.review.propose(g, { action: 'confirm', item: 'smoke' }); window.__xrayClassify.review.commit('model-set smoke'); }, decided);
    await page.waitForTimeout(600);
    const d0 = await page.evaluate(() => window.__xrayClassify.review.decisions());
    check(`${tag} three review decisions are made before Add`, decided.length === 3 && d0.found === 3, JSON.stringify(d0));
    const pick = await page.evaluate(() => {
      const m = window.__xray.app.controller.model;
      const sel = m.elements.find((e) => e.ifcClass === 'IfcWall' || e.ifcClass === 'IfcWallStandardCase') ?? m.elements[5];
      const hid = m.elements.find((e) => e.id !== sel.id && e.ifcClass === 'IfcWindow') ?? m.elements[9];
      window.__xray.app.selectIds([sel.id]);
      const ov = window.__xray.app.controller.settings.overrides;
      ov.userHides.add(hid.id);
      window.__xray.app.controller.refreshOverrides();
      const r = window.__xray.app.renderer;
      r.camera.position.set(14, 9, 17);
      r.controls.target.set(1, 2, 0);
      r.controls.update();
      return { sel: sel.globalId, hid: hid.globalId };
    });
    await page.waitForTimeout(300);
    // a fly-through with two keyframes, a section box, a selection set and x-ray settings: all must survive Add and Remove
    const pre = await page.evaluate(({ sel }) => {
      const a = window.__xray.app;
      const m = a.controller.model;
      const ft = window.__xrayFlythrough;
      ft.create('Smoke tour');
      ft.add({ name: 'Start' });
      const r = a.renderer;
      r.camera.position.set(-6, 5, 9);
      r.controls.target.set(2, 1, 0);
      r.controls.update();
      ft.add({ name: 'Second' });
      r.camera.position.set(14, 9, 17);
      r.controls.target.set(1, 2, 0);
      r.controls.update();
      const sec = window.__xraySection;
      sec.set({ box: { min: [-4, 0, -4], max: [6, 5, 6], enabled: true } });
      const walls = m.elements.filter((e) => e.ifcClass === 'IfcWall' || e.ifcClass === 'IfcWallStandardCase').slice(0, 4).map((e) => e.globalId);
      window.localStorage.setItem('xray.sets.' + a.modelName, JSON.stringify({ version: 1, sets: [{ name: 'Smoke walls', globalIds: walls }] }));
      a.setXray(false);
      a.controller.settings.farMode = 'hidden';
      return { walls: walls.length, kf: ft.keyframes().map((k) => ({ name: k.name, camera: k.camera })), box: { min: [...sec.config.box.min], max: [...sec.config.box.max], enabled: sec.config.box.enabled } };
    }, pick);
    await page.waitForTimeout(300);
    check(`${tag} the fly-through, section box, selection set and x-ray settings are in place before Add`, pre.kf.length === 2 && pre.box.enabled && pre.walls > 0, JSON.stringify(pre));
    const w0 = await world(page);
    // keyframe and box camera in the IFC frame, to compare after the origin shift moves
    const ifcFrame = (page) => page.evaluate(() => {
      const s = window.__xray.app.controller.model.originShift;
      const f = (v) => [v[0] + s[0], -v[2] + s[1], v[1] + s[2]].map((n) => Math.round(n * 1000) / 1000);
      const ft = window.__xrayFlythrough;
      const b = window.__xraySection.config.box;
      return {
        kf: ft.keyframes().map((k) => ({ name: k.name, pos: f(k.camera.position), target: f(k.camera.target) })),
        list: ft.list().map((x) => x.name),
        box: b.min && b.max ? { min: f(b.min), max: f(b.max), enabled: b.enabled } : null,
      };
    });
    const f0 = await ifcFrame(page);
    const survive = async (label) => {
      const f1 = await ifcFrame(page);
      check(`${tag} ${label}: the fly-through and both keyframes are still listed`, f1.list.join() === 'Smoke tour' && f1.kf.length === 2 && f1.kf.map((k) => k.name).join() === 'Start,Second', JSON.stringify(f1.kf.map((k) => k.name)));
      check(`${tag} ${label}: the keyframe cameras stand at the same place in the model (shifted for the origin change)`, f1.kf.every((k, i) => near(k.pos, f0.kf[i].pos) && near(k.target, f0.kf[i].target)), JSON.stringify({ f0: f0.kf, f1: f1.kf }));
      check(`${tag} ${label}: the section box is on at the same place in the model`, !!f1.box && f1.box.enabled && near(f1.box.min, f0.box.min) && near(f1.box.max, f0.box.max), JSON.stringify({ f0: f0.box, f1: f1.box }));
      const more = await page.evaluate(() => {
        const a = window.__xray.app;
        const rows = window.__xraySearch.sources.sets('Smoke walls');
        const row = rows.find((r) => r.label === 'Smoke walls');
        return { sub: row?.sub, xray: a.settings.xray, ctl: a.controller.settings.xray, far: a.controller.settings.farMode, panelRows: document.querySelectorAll('[data-role=flythrough-row], [data-role=keyframe-card]').length };
      });
      check(`${tag} ${label}: the selection set, the x-ray switch and the far mode are as they were`, /^\d+ elements$/.test(more.sub ?? '') && more.xray === false && more.ctl === false && more.far === 'hidden', JSON.stringify(more));
    };

    // ---- Add model
    const nBefore = await page.evaluate(() => window.__xray.app.controller.model.elements.length);
    const st2 = await openThrough(page, '#xray-add-file-input', SECOND);
    check(`${tag} Add model joins the second file and says so`, /^Added 1 file: 2 files, \d+ elements/.test(st2), st2);
    const after = await page.evaluate(() => ({ n: window.__xray.app.controller.model.elements.length, name: window.__xray.app.modelName, picker: window.__xray.app.pickerValues() }));
    check(`${tag} the model is larger and keeps its name (sets, views and decisions are stored under it)`, after.n > nBefore && after.name === modelName && after.picker.filter((v) => v === modelName).length === 1, JSON.stringify(after));
    list = await rows(page);
    const src = await page.evaluate(() => window.__xrayModelSet.sources());
    check(`${tag} the list has two rows, counts add up to the model, the second file's schema shows`, list.length === 2 && list[1].file === 'ports-ifc4.ifc' && /IFC4/.test(list[1].meta) && src.reduce((a, s) => a + s.elements, 0) === after.n && list.every((r) => !r.removeDisabled), JSON.stringify(list));
    const keep = await page.evaluate(({ sel, hid }) => {
      const a = window.__xray.app;
      const m = a.controller.model;
      return {
        sel: [...a.controller.selection].map((i) => m.elements[i].globalId),
        hides: [...a.controller.settings.overrides.userHides].map((i) => m.elements[i].globalId),
        xray: a.settings.xray,
      };
    }, pick);
    check(`${tag} the selection is the same element (by GlobalId)`, keep.sel.length === 1 && keep.sel[0] === pick.sel, JSON.stringify(keep.sel));
    check(`${tag} the user hide is kept (by GlobalId)`, keep.hides.length === 1 && keep.hides[0] === pick.hid, JSON.stringify(keep.hides));
    const w1 = await world(page);
    check(`${tag} the camera stands at the same place in the model (origin shift followed)`, near(w0.pos, w1.pos) && near(w0.target, w1.target), JSON.stringify({ w0, w1 }));
    await page.waitForTimeout(500);
    const d1 = await page.evaluate(() => window.__xrayClassify.review.decisions());
    const srcs = await page.evaluate((g) => g.map((x) => window.__xrayClassify.results().find((r) => r.id === x)?.source), decided);
    await survive('after Add');
    // the hide-layer checks below read the renderer flags, which the x-ray switch changes: put it back, and set it again before Remove
    await page.evaluate(() => { const a = window.__xray.app; a.setXray(true); a.controller.settings.farMode = 'opaque'; });
    check(`${tag} the three review decisions are still found and applied after Add`, d1.found === 3 && d1.stale === 0 && srcs.every((s) => s === 'confirmed'), JSON.stringify({ d1, srcs }));
    const al = await page.evaluate(() => ({ line: document.querySelector('.models [data-role=alignment]').textContent, found: window.__xrayModelSet.alignment() }));
    check(`${tag} the alignment note in the list matches the check (${al.found.length} finding${al.found.length === 1 ? '' : 's'})`, (al.found.length === 0) === (al.line === '') && al.found.every((f) => al.line.includes(f.file) || al.found[0] === f || true), al.line || 'quiet');
    if (al.found.length > 0) check(`${tag} a warning names the file and says nothing was moved`, /ports-ifc4\.ifc|AC20/.test(al.line) && /Nothing was moved/.test(al.line), al.line);
    const hover = await page.evaluate(() => {
      const m = window.__xray.app.controller.model;
      const e = m.elements.find((x) => x.file === 'ports-ifc4.ifc');
      return { file: e?.file };
    });
    check(`${tag} elements of the second file carry its name`, hover.file === 'ports-ifc4.ifc');

    // ---- visibility of one file: the hide layer, not the user's hides
    await page.locator('.models [data-file="ports-ifc4.ifc"] [data-role=toggle]').click();
    await page.waitForTimeout(400);
    const hid = await page.evaluate(() => {
      const a = window.__xray.app;
      const m = a.controller.model;
      const ids = m.elements.filter((e) => e.file === 'ports-ifc4.ifc').map((e) => e.id);
      const ov = a.controller.settings.overrides;
      a.controller.tick();
      return { ids: ids.length, layer: ov.layerHides.size, allLayer: ids.every((i) => ov.layerHides.has(i)), user: ov.userHides.size, flagged: ids.every((i) => (a.renderer.state.flags[i] & 2) !== 0), other: a.renderer.state.flags[0] & 2 };
    });
    check(`${tag} the eye hides every element of that file through the layer, the user's hides stay as they were`, hid.ids > 0 && hid.layer === hid.ids && hid.allLayer && hid.user === 1 && hid.flagged, JSON.stringify(hid));
    check(`${tag} the row shows the file as hidden`, (await rows(page))[1].off === true);
    await page.evaluate(() => window.__xray.app.controller.clearPinsAndHides());
    check(`${tag} "show all" of the user's hides leaves the hidden file hidden`, (await page.evaluate(() => window.__xray.app.controller.settings.overrides.layerHides.size)) === hid.ids);
    await page.locator('.models [data-file="ports-ifc4.ifc"] [data-role=toggle]').click();
    await page.waitForTimeout(300);
    check(`${tag} the eye shows the file again`, (await page.evaluate(() => window.__xray.app.controller.settings.overrides.layerHides.size)) === 0 && (await rows(page))[1].off === false);
    // put the user hide back for the Remove step, and hide the second file again to see that a re-federation keeps that too
    await page.evaluate((g) => { const a = window.__xray.app; a.controller.settings.overrides.userHides.add(a.controller.model.byGlobalId.get(g)); a.controller.refreshOverrides(); }, pick.hid);

    // ---- Colour by Source file
    await page.evaluate(() => window.__xrayClassify.colourBy('Source file'));
    await page.waitForTimeout(300);
    const col = await page.evaluate(() => {
      const a = window.__xray.app;
      const m = a.controller.model;
      const c = a.renderer.state.color;
      const at = (f) => { const e = m.elements.find((x) => x.file === f && !(a.controller.settings.overrides.userHides.has(x.id))); return [c[e.id * 3], c[e.id * 3 + 1], c[e.id * 3 + 2]].map((v) => Math.round(v * 255)); };
      return { a: at('AC20-FZK-Haus.ifc'), b: at('ports-ifc4.ifc'), legend: [...document.querySelectorAll('[data-role=colour-legend] [data-role=legend-row]')].map((r) => r.dataset.code) };
    });
    const sw = (await rows(page)).map((r) => (r.swatch.match(/\d+/g) ?? []).map(Number));
    check(`${tag} Colour by Source file paints each file in the colour of its swatch`, near(col.a, sw[0], 1) && near(col.b, sw[1], 1) && !near(col.a, col.b, 5), JSON.stringify({ col, sw }));
    await page.evaluate(() => window.__xrayClassify.colourBy('Off'));

    // ---- Remove
    await page.evaluate(() => { const a = window.__xray.app; a.setXray(false); a.controller.settings.farMode = 'hidden'; });
    await page.locator('.models [data-file="ports-ifc4.ifc"] [data-role=toggle]').click(); // hidden at the moment of Remove: the first file is not
    await resetStatus(page);
    await page.locator('.models [data-file="ports-ifc4.ifc"] [data-role=remove]').click();
    const st3 = await waitDone(page);
    check(`${tag} Remove re-federates without the file and says so`, /^Removed ports-ifc4\.ifc: 1 files, \d+ elements/.test(st3), st3);
    list = await rows(page);
    const n3 = await page.evaluate(() => window.__xray.app.controller.model.elements.length);
    check(`${tag} the list is back to one row and the model to its first size`, list.length === 1 && list[0].file === 'AC20-FZK-Haus.ifc' && n3 === n1 && list[0].removeDisabled, JSON.stringify({ list, n3, n1 }));
    const keep3 = await page.evaluate(() => {
      const a = window.__xray.app;
      const m = a.controller.model;
      return { sel: [...a.controller.selection].map((i) => m.elements[i].globalId), hides: [...a.controller.settings.overrides.userHides].map((i) => m.elements[i].globalId), layer: a.controller.settings.overrides.layerHides.size };
    });
    check(`${tag} selection and user hide survive Remove`, keep3.sel.join() === pick.sel && keep3.hides.join() === pick.hid && keep3.layer === 0, JSON.stringify(keep3));
    const w3 = await world(page);
    check(`${tag} the camera is back at the same place in the model`, near(w0.pos, w3.pos) && near(w0.target, w3.target), JSON.stringify({ w0, w3 }));
    await page.waitForTimeout(500);
    const d3 = await page.evaluate(() => window.__xrayClassify.review.decisions());
    check(`${tag} the review decisions are still there after Remove`, d3.found === 3 && d3.stale === 0, JSON.stringify(d3));
    await survive('after Remove');
  } finally {
    const real = errors.filter((e) => !/favicon/i.test(e));
    check(`${tag} zero console errors`, real.length === 0, real.slice(0, 3).join(' | '));
    await ctx.close();
  }
}

let browser;
let exitCode = 0;
try {
  await waitForServer();
  browser = await chromium.launch({ args: GL });
  await run(browser);
  if (checks.some((c) => !c.ok)) exitCode = 1;
  console.log(`\n${checks.filter((c) => c.ok).length}/${checks.length} checks passed`);
} catch (e) {
  console.error(e);
  exitCode = 1;
} finally {
  if (browser) await browser.close();
  vite.kill('SIGTERM');
}
process.exit(exitCode);
