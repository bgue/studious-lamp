// Smoke test of the Look choice of the overhead export on /?model=process-plant with the sample punch list:
//   - the "Look" select restyles the plan in the dialog (dark ground for x-ray and glow, light for ghost);
//   - Export HTML with look glow and look x-ray renders the 3D pictures in that display mode (the preset of the top bar's Glow / Radiograph is
//     applied while the picture is drawn, with the issues' elements selected), and afterwards the user's display mode, settings, selection
//     and camera are exactly as before; the pictures differ between looks;
//   - the exported pages carry the matching SVG (dark card, blur filter for glow), nothing external, and fail on any console error.
// Screenshots (deviceScaleFactor 2) of the exported HTML in ghost, xray and glow: $OVERHEAD_LOOK_SHOTS (default: the temp directory) / look-<look>.png.
// Usage: SMOKE_PORT=5938 node bench/smoke-overhead-look.mjs
import { spawn } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5938);
const shots = process.env.OVERHEAD_LOOK_SHOTS ?? join(tmpdir(), 'xray-overhead-look-shots');
mkdirSync(shots, { recursive: true });
const dl = mkdtempSync(join(tmpdir(), 'xray-overhead-look-'));

function loadPlaywright() {
  const candidates = [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright', 'playwright'].filter(Boolean);
  for (const c of candidates) {
    try { return createRequire(import.meta.url)(c); } catch { /* next */ }
  }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium } = loadPlaywright();

const vite = spawn(resolve(root, 'node_modules/.bin/vite'), ['--config', 'bench/vite.smoke.config.mjs', '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
let viteLog = '';
vite.stdout.on('data', (d) => (viteLog += d));
vite.stderr.on('data', (d) => (viteLog += d));
async function waitForServer() {
  for (let i = 0; i < 150; i++) {
    try { const r = await fetch(`http://127.0.0.1:${port}/`); if (r.ok) return; } catch { /* retry */ }
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error('vite did not start:\n' + viteLog);
}

let failed = false;
function check(name, ok, detail = '') {
  if (!ok) failed = true;
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`);
}
const menuAct = async (page, which, act) => { await page.click(`#issues-panel [data-act=fi-menu-${which}]`); await page.waitForSelector(`.xm-menu [data-act=${act}]:not([disabled])`); await page.click(`.xm-menu [data-act=${act}]`); };

const errors = [];
let browser;
try {
  await waitForServer();
  browser = await chromium.launch({ args: ['--disable-gpu'] });
  const ctx = await browser.newContext({ viewport: { width: 1500, height: 860 }, acceptDownloads: true });
  const page = await ctx.newPage();
  page.setDefaultTimeout(Number(process.env.SMOKE_TIMEOUT ?? 120000));
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));

  await page.goto(`http://127.0.0.1:${port}/?model=process-plant`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
  const err = await page.evaluate('window.__xrayError');
  if (err) throw new Error(`startup failed: ${err}`);

  // ---- the sample punch list
  await page.evaluate(() => window.__xrayIssues.open('issues'));
  await page.waitForSelector('#issues-panel [data-field-bar]');
  const csv = await page.evaluate(async () => (await fetch('/samples/process-plant-punch.csv')).text());
  const imp = page.evaluate((text) => window.__xrayField.importFile({ name: 'process-plant-punch.csv', text }), csv);
  await page.waitForSelector('[data-field-import] [data-import=mapping]');
  await page.evaluate(() => document.querySelector('[data-field-import] [data-act=import-scan]').click());
  await page.waitForSelector('[data-field-import] [data-candidate]', { timeout: 120000 });
  await page.evaluate(() => document.querySelector('[data-field-import] [data-act=import-go]').click());
  const report = await imp;
  check('the sample punch list is imported', report?.counts?.created >= 55, JSON.stringify(report?.counts?.created));
  await page.evaluate(() => window.__xrayField.colour('type'));
  await menuAct(page, 'more', 'fi-overhead');
  await page.waitForSelector('[data-overhead] [data-overhead-map] .xo-pin', { state: 'attached' });
  const bg = () => page.evaluate(() => getComputedStyle(document.querySelector('[data-overhead-map]')).backgroundColor);
  const darkMap = () => page.evaluate(() => document.querySelector('[data-overhead-map]').classList.contains('dk'));

  // ---- the user's state: Radiograph mode, a few elements selected, the camera moved
  await page.evaluate(() => {
    window.__xrayTopBar.apply('radiograph');
    const app = window.__xray.app;
    const ids = window.__xrayField.state.compute().all.filter((t) => t.pin?.elementGuid).slice(0, 3).map((t) => app.controller.model.byGlobalId.get(t.pin.elementGuid.replace(/~\d+$/, ''))).filter((i) => i !== undefined);
    app.selectIds(ids.slice(0, 2));
    const cam = app.renderer.camera;
    cam.position.set(cam.position.x + 7, cam.position.y + 3, cam.position.z - 5);
    app.renderer.controls.update();
    app.renderer.markDirty();
  });
  await page.waitForTimeout(600);
  const stateOf = () => page.evaluate(() => {
    const app = window.__xray.app;
    const c = app.renderer.camera;
    return { mode: window.__xrayTopBar.active(), preset: window.__xrayPresets.active(), sel: [...app.controller.selection].sort((a, b) => a - b).join(','), cam: [c.position.x, c.position.y, c.position.z, c.quaternion.x, c.quaternion.y, c.quaternion.z, c.quaternion.w, c.fov].map((v) => Math.round(v * 1e6) / 1e6).join(','), target: app.renderer.controls.target.toArray().map((v) => Math.round(v * 1e6) / 1e6).join(','), params: JSON.stringify(window.__xrayParams.collect()) };
  });
  const before = await stateOf();
  check('the test state: Radiograph, two elements selected', before.mode === 'radiograph' && before.sel.split(',').filter(Boolean).length === 2, `${before.mode}, sel ${before.sel}`);

  // ---- watch the renders: which preset is on, and how many elements are selected, when a picture is drawn
  await page.evaluate(() => {
    window.__applied = [];
    window.__renders = [];
    const p = window.__xrayPresets;
    const apply = p.apply.bind(p);
    p.apply = (id) => { window.__applied.push(id); return apply(id); };
    const r = window.__xray.renderer;
    const set = r.setOutputSize.bind(r);
    r.setOutputSize = (w, h) => { window.__renders.push({ w, h, preset: p.active(), sel: window.__xray.app.controller.selection.size ?? [...window.__xray.app.controller.selection].length }); return set(w, h); };
  });

  // ---- the plan in the dialog follows the Look select
  await page.selectOption('[data-field=overhead-look]', 'xray');
  await page.waitForFunction(() => document.querySelector('[data-overhead-map]').classList.contains('dk'));
  check('x-ray: the plan in the dialog is on a dark ground', (await darkMap()) && /rgb\(11, 17, 24\)/.test(await bg()), await bg());
  await page.selectOption('[data-field=overhead-look]', 'ghost');
  await page.waitForFunction(() => !document.querySelector('[data-overhead-map]').classList.contains('dk'));
  check('ghost: the plan is light again, anchored shapes are marked', !(await darkMap()) && (await page.evaluate(() => document.querySelectorAll('[data-overhead-map] .xo-f-a').length)) > 0);
  await page.selectOption('[data-field=overhead-look]', 'cutaway');
  await page.waitForFunction(() => window.__xrayField.overhead.view.data()?.look === 'cutaway');
  check('cutaway: the data has a cut height', (await page.evaluate(() => window.__xrayField.overhead.view.data().cutZ)) !== null);
  await page.selectOption('[data-field=overhead-look]', 'glow');
  await page.waitForFunction(() => document.querySelector('[data-overhead-map]').classList.contains('dk'));
  check('glow: pins get the glow filter in the dialog', (await page.evaluate(() => document.querySelectorAll('[data-overhead-map] filter#xo-glp').length)) === 1);

  // ---- export HTML in glow, then x-ray; per issue pictures for the second
  const exportIn = async (look, perIssue) => {
    await page.selectOption('[data-field=overhead-look]', look);
    await page.evaluate((per) => { document.querySelector('[data-overhead-export]').closest('details').open = true; const c = document.querySelector('[data-field=overhead-shots]'); if (c.checked !== per) c.click(); }, perIssue);
    await page.evaluate(() => { window.__applied.length = 0; window.__renders.length = 0; });
    const res = await page.evaluate(async () => {
      const r = await window.__xrayField.overhead.view.exportHtml(false);
      return { text: r.text, report: r.report, applied: [...window.__applied], renders: [...window.__renders] };
    });
    const after = await stateOf();
    return { ...res, after };
  };
  const diffKeys = (a, b) => { const x = JSON.parse(a), y = JSON.parse(b); const out = []; for (const k of new Set([...Object.keys(x), ...Object.keys(y)])) { if (k !== 'exportedAt' && JSON.stringify(x[k]) !== JSON.stringify(y[k])) out.push(`params.${k}: ${JSON.stringify(x[k])?.slice(0, 160)} -> ${JSON.stringify(y[k])?.slice(0, 160)}`); } return out; };
  const results = {};
  for (const [look, preset, per] of [['glow', 'focus-glow', false], ['xray', 'radiograph', true], ['ghost', 'coordination', false]]) {
    const r = await exportIn(look, per);
    results[look] = r;
    check(`${look}: the picture was drawn in the ${preset} preset`, r.applied.includes(preset) && r.renders.length > 0 && r.renders.every((x) => x.preset === preset), JSON.stringify({ applied: r.applied, renders: r.renders.length, presets: [...new Set(r.renders.map((x) => x.preset))] }));
    check(`${look}: the issues' elements were the focus while drawing`, r.renders[0].sel > 0 && r.renders.filter((x) => x.sel > 0).length >= r.renders.length * 0.7, JSON.stringify(r.renders.map((x) => x.sel).slice(0, 5)));
    check(`${look}: mode, settings, selection and camera are restored`, r.after.mode === before.mode && r.after.preset === before.preset && r.after.sel === before.sel && r.after.cam === before.cam && r.after.target === before.target && diffKeys(before.params, r.after.params).length === 0,
      JSON.stringify(['mode', 'preset', 'sel', 'cam', 'target'].filter((k) => r.after[k] !== before[k]).concat(diffKeys(before.params, r.after.params))));
    check(`${look}: the page has the area picture${per ? ' and per-issue pictures' : ''}`, /<img[^>]+src="data:image\//.test(r.text) && (!per || r.report.shots > 5), `${r.report?.areaBytes} B area, ${r.report?.shots} shots`);
    check(`${look}: the page is self-contained and carries the look`, !/(https?:)(?!\/\/www\.w3\.org)/.test(r.text.replace(/xmlns="[^"]*"/g, '')) && r.text.includes(look === 'ghost' ? 'xo-f-a' : '.xo-bg{fill:#0b1118}'), `${(r.text.length / 1024).toFixed(0)} KB`);
  }
  check('glow adds the blur filter to the plan of the page', results.glow.text.includes('feGaussianBlur') && !results.xray.text.includes('feGaussianBlur'));
  const area = (t) => /<img[^>]+src="(data:image\/[^"]+)"/.exec(t)?.[1] ?? '';
  check('the pictures differ between the looks', area(results.glow.text) !== area(results.xray.text) && area(results.xray.text) !== area(results.ghost.text) && area(results.glow.text) !== area(results.ghost.text) && area(results.glow.text) !== '', `glow/xray ${area(results.glow.text) !== area(results.xray.text)}, xray/ghost ${area(results.xray.text) !== area(results.ghost.text)}, glow/ghost ${area(results.glow.text) !== area(results.ghost.text)}`);

  // current: nothing is switched
  const cur = await exportIn('current', false);
  check('current: no preset is applied for the picture, the user\'s mode is used', cur.applied.length === 0 && cur.renders.every((x) => x.preset === before.preset), JSON.stringify({ applied: cur.applied, presets: [...new Set(cur.renders.map((x) => x.preset))] }));

  // ---- screenshots of the exported pages (device scale factor 2)
  const shotCtx = await browser.newContext({ viewport: { width: 1300, height: 900 }, deviceScaleFactor: 2 });
  for (const look of ['ghost', 'xray', 'glow']) {
    const hp = await shotCtx.newPage();
    hp.on('pageerror', (e) => errors.push(`[exported page ${look}] ${e.message}`));
    await hp.setContent(results[look].text);
    await hp.waitForTimeout(300);
    await hp.screenshot({ path: join(shots, `look-${look}.png`), fullPage: false });
    const pins = await hp.evaluate(() => document.querySelectorAll('svg .xo-pin').length);
    check(`${look}: the exported page shows the pins`, pins > 50, String(pins));
    await hp.close();
  }
  console.log(`INFO screenshots in ${shots}`);
  await page.selectOption('[data-field=overhead-look]', 'current');
  check('no console errors', errors.length === 0, errors.slice(0, 3).join(' | '));
} catch (e) {
  failed = true;
  console.log(`FAIL smoke: ${e instanceof Error ? e.stack : e}`);
} finally {
  await browser?.close();
  vite.kill();
}
process.exit(failed ? 1 : 0);
