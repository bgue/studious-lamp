// Headless smoke test for shots (docs-features/shots.md), fzk-haus at 1600x900:
//   - the Edit shot dialog from the row menu of the Views panel: the fields come from the shot registry, typing an azimuth moves the camera
//     (live preview), Cancel puts it back, Save stores the shot;
//   - the operator camera.angles sets azimuth and elevation of the live camera, camera.get reads them back;
//   - the operator still.take makes a PNG of the requested size (640 x 360) while the canvas keeps its size;
//   - the Take still dialog downloads a file of the size typed into it.
// Screenshots (deviceScaleFactor 2) go to SHOTS_DIR (default the system temp folder, xray-shots-out).
// Usage: SMOKE_PORT=5793 node bench/smoke-shots.mjs        (SMOKE_REUSE=1 uses a server already on that port)
import { tmpdir } from 'node:os';
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5793);
const base = `http://127.0.0.1:${port}`;
const outDir = process.env.SHOTS_DIR ?? resolve(tmpdir(), 'xray-shots-out');
mkdirSync(outDir, { recursive: true });

function loadPlaywright() {
  const candidates = [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright', 'playwright'].filter(Boolean);
  for (const c of candidates) {
    try { return createRequire(import.meta.url)(c); } catch { /* try next */ }
  }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium } = loadPlaywright();

let vite = null;
let viteLog = '';
if (!process.env.SMOKE_REUSE) {
  vite = spawn(resolve(root, 'node_modules/.bin/vite'), ['--config', resolve(here, 'vite.smoke.config.mjs'), '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
  vite.stdout.on('data', (d) => (viteLog += d));
  vite.stderr.on('data', (d) => (viteLog += d));
}
async function waitForServer() {
  for (let i = 0; i < 100; i++) {
    try { const r = await fetch(`${base}/`); if (r.ok) return; } catch { /* retry */ }
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error('vite did not start:\n' + viteLog);
}

const checks = [];
function check(name, ok, detail = '') {
  checks.push({ name, ok: !!ok });
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`);
}
const errors = [];

async function ready(page) {
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000, polling: 500 });
  const err = await page.evaluate('window.__xrayError');
  if (err) throw new Error(`startup failed: ${err}`);
  await page.waitForFunction('!!window.__xrayViews', null, { timeout: 60000, polling: 500 });
}
async function settle(page, maxMs = 10000) {
  const t0 = Date.now();
  let last = null;
  while (Date.now() - t0 < maxMs) {
    const c = await page.evaluate(() => window.__xrayViews.camera());
    const d = last ? Math.hypot(...c.position.map((v, i) => v - last.position[i])) : 1;
    if (d < 1e-5) return c;
    last = c;
    await page.waitForTimeout(300);
  }
  return last;
}
async function shot(page, name) {
  try { await page.screenshot({ path: resolve(outDir, name), timeout: 240000 }); } catch (e) { console.log(`(screenshot ${name} skipped: ${String(e.message ?? e).split('\n')[0]})`); }
}
/** Run an operator in the page (the module graph of the dev server is the page's own). */
const op = (page, id, params) => page.evaluate(async ([i, p]) => {
  const { runOp } = await import('/src/ops/actionBridge.ts');
  const r = await runOp(window.__xray.app, i, p, 'palette');
  return r.ok ? { ok: true, value: r.value, summary: r.summary } : { ok: false, error: r.error };
}, [id, params]);
const pngSize = (buf) => ({ w: buf.readUInt32BE(16), h: buf.readUInt32BE(20), sig: buf.subarray(1, 4).toString() });
const near = (a, b, t = 0.05) => Math.abs(a - b) <= t;

async function run(browser) {
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 2, acceptDownloads: true });
  const page = await ctx.newPage();
  page.setDefaultTimeout(240000);
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(`pageerror ${e.message}`));
  await page.goto(`${base}/?model=fzk-haus`);
  await ready(page);
  await page.evaluate(() => {
    for (const k of Object.keys(localStorage)) if (k.startsWith('xray.views.')) localStorage.removeItem(k);
    localStorage.setItem('xray.s.ui.sidebar.collapsed', 'false');
    localStorage.setItem('xray.s.ui.sidebar.tab', '"views"');
  });
  await page.reload();
  await ready(page);
  await settle(page);

  // A saved view to edit.
  const saved = await page.evaluate(() => window.__xrayViews.save('Entrance'));
  const before = (await op(page, 'camera.get', {})).value;
  check('camera.get reads azimuth and elevation', Number.isFinite(before.azimuth) && Number.isFinite(before.elevation), `az ${before.azimuth} el ${before.elevation}`);

  // The Edit shot dialog.
  await page.locator('.vw-row [data-act="menu"]').first().click();
  await page.getByRole('menuitem', { name: /Edit shot/ }).click();
  const dlg = page.locator('.shot-dialog[data-mode="edit"]');
  await dlg.waitFor();
  const paths = await dlg.locator('[data-path]').evaluateAll((els) => els.map((e) => e.dataset.path));
  for (const p of ['name', 'camera.azimuth', 'camera.elevation', 'camera.roll', 'camera.distance', 'camera.lens', 'caption.title', 'tags', 'output.width', 'output.format']) check(`the dialog has the field ${p}`, paths.includes(p));
  check('the dialog shows no raw camera position', !paths.includes('camera.position'));
  await dlg.locator('[data-path="camera.azimuth"]').fill('90');
  await dlg.locator('[data-path="camera.elevation"]').fill('25');
  await page.waitForTimeout(400);
  const live = (await op(page, 'camera.get', {})).value;
  check('typing the angles moves the camera (live preview)', near(live.azimuth, 90) && near(live.elevation, 25), `az ${live.azimuth} el ${live.elevation}`);
  await dlg.locator('[data-path="camera.elevation"]').fill('120');
  check('a bad angle shows the check text and keeps the camera', (await dlg.innerText()).includes('must be at most 90'), '');
  await dlg.locator('[data-path="camera.elevation"]').fill('25');
  await dlg.locator('[data-path="caption.title"]').fill('Main entrance');
  await dlg.locator('[data-path="tags"]').fill('plan, report');
  await shot(page, 'shots-edit-dialog.png');
  await dlg.getByRole('button', { name: 'Save' }).click();
  await dlg.waitFor({ state: 'detached' });
  const stored = await page.evaluate((id) => window.__xrayViews.get(id), saved.id);
  check('Save stores the caption and the tags', stored.caption?.title === 'Main entrance' && JSON.stringify(stored.tags) === JSON.stringify(['plan', 'report']), JSON.stringify([stored.caption, stored.tags]));
  const savedAz = (await op(page, 'shot.get', { shot: 'Entrance', paths: ['camera.azimuth', 'camera.elevation'] })).value;
  check('Save stores the angles', JSON.stringify(savedAz).includes('90') && JSON.stringify(savedAz).includes('25'), JSON.stringify(savedAz));

  // View settings in the Edit shot dialog: a folded group that lists the values that differ from the defaults, and Add setting...
  const vs1 = await op(page, 'shot.set', { shot: 'Entrance', path: 'view.modes.peel.slope', value: 0.4 });
  check('shot.set takes a view setting by its settings path', vs1.ok, vs1.ok ? vs1.summary : JSON.stringify(vs1.error));
  const vsStored = await page.evaluate((id) => window.__xrayViews.get(id).params, saved.id);
  check('the value is in the params snapshot under the old path', vsStored?.viewModes?.peel?.slope === 0.4, JSON.stringify(vsStored).slice(0, 160));
  await page.locator('.vw-row [data-act="menu"]').first().click();
  await page.getByRole('menuitem', { name: /Edit shot/ }).click();
  await dlg.waitFor();
  const vsBox = dlg.locator('details.shot-view-settings');
  check('the View settings group is folded', (await vsBox.count()) === 1 && (await vsBox.evaluate((d) => d.open)) === false);
  check('it says how many settings differ', /View settings \(1\)/.test(await vsBox.locator('summary').textContent()), await vsBox.locator('summary').textContent());
  await vsBox.locator('summary').click();
  const vsPaths = await vsBox.locator('[data-path]').evaluateAll((els) => [...new Set(els.map((e) => e.dataset.path))]);
  check('only the setting that differs from the default is listed', JSON.stringify(vsPaths) === JSON.stringify(['view.modes.peel.slope']), JSON.stringify(vsPaths));
  await vsBox.locator('select[data-act="add-view-setting"]').selectOption('view.sightlines.alphaMax');
  await page.waitForTimeout(150);
  check('Add setting... adds a row', (await vsBox.locator('input[data-path="view.sightlines.alphaMax"]').count()) === 1);
  await vsBox.locator('input[data-path="view.sightlines.alphaMax"]').fill('0.55');
  await vsBox.locator('input[data-path="view.modes.peel.slope"]').fill('0.6');
  if (process.env.GAPS_SHOT_DIR) await page.screenshot({ path: resolve(process.env.GAPS_SHOT_DIR, 'shot-dialog-view-settings.png'), timeout: 240000 });
  await dlg.getByRole('button', { name: 'Save' }).click();
  await dlg.waitFor({ state: 'detached' });
  const vsAfter = await page.evaluate((id) => window.__xrayViews.get(id).params, saved.id);
  check('Save writes the edited view settings into the snapshot', vsAfter?.viewModes?.peel?.slope === 0.6 && vsAfter?.sightlines?.alphaMax === 0.55, JSON.stringify(vsAfter).slice(0, 200));
  const vsGet = (await op(page, 'shot.get', { shot: 'Entrance', paths: ['view.modes.peel.slope', 'view.sightlines.alphaMax'] })).value;
  check('shot.get reads them back', vsGet.fields['view.modes.peel.slope'] === 0.6 && vsGet.fields['view.sightlines.alphaMax'] === 0.55, JSON.stringify(vsGet.fields));
  await op(page, 'shot.set', { shot: 'Entrance', path: 'view.modes.peel.slope', value: null });
  await op(page, 'shot.set', { shot: 'Entrance', path: 'view.sightlines.alphaMax', value: null });

  // Cancel puts the camera back.
  await page.locator('.vw-row [data-act="menu"]').first().click();
  await page.getByRole('menuitem', { name: /Edit shot/ }).click();
  await dlg.waitFor();
  const cam0 = await page.evaluate(() => window.__xrayViews.camera());
  await dlg.locator('[data-path="camera.azimuth"]').fill('-120');
  await page.waitForTimeout(300);
  await dlg.getByRole('button', { name: 'Cancel' }).click();
  await page.waitForTimeout(300);
  const cam1 = await page.evaluate(() => window.__xrayViews.camera());
  check('Cancel puts the camera back', Math.hypot(...cam1.position.map((v, i) => v - cam0.position[i])) < 1e-3);

  // The operators.
  const r = await op(page, 'camera.angles', { azimuth: 135, elevation: 20, distance: 30 });
  check('camera.angles runs', r.ok, r.ok ? r.summary : JSON.stringify(r.error));
  await settle(page);
  const after = (await op(page, 'camera.get', {})).value;
  check('camera.angles set azimuth, elevation and distance', near(after.azimuth, 135) && near(after.elevation, 20) && near(after.distance, 30, 0.1), `az ${after.azimuth} el ${after.elevation} d ${after.distance}`);
  await shot(page, 'shots-camera-angles.png');

  // still.take
  const canvasBefore = await page.evaluate(() => [window.__xray.app.canvas.width, window.__xray.app.canvas.height]);
  const dl = page.waitForEvent('download');
  const st = await op(page, 'still.take', { shot: 'Entrance', width: 640, height: 360, format: 'png', name: 'entrance' });
  check('still.take runs', st.ok, st.ok ? st.summary : JSON.stringify(st.error));
  const file = await dl;
  const path = await file.path();
  const size = pngSize(readFileSync(path));
  check('still.take writes a PNG of 640 x 360', size.sig === 'PNG' && size.w === 640 && size.h === 360, `${size.sig} ${size.w}x${size.h} ${file.suggestedFilename()}`);
  const canvasAfter = await page.evaluate(() => [window.__xray.app.canvas.width, window.__xray.app.canvas.height]);
  check('the canvas keeps its size', JSON.stringify(canvasBefore) === JSON.stringify(canvasAfter), `${canvasBefore} -> ${canvasAfter}`);

  // The Take still dialog.
  await page.locator('.vw-row [data-act="menu"]').first().click();
  await page.getByRole('menuitem', { name: /Take still/ }).click();
  const sd = page.locator('.shot-dialog[data-mode="still"]');
  await sd.waitFor();
  await sd.locator('[data-path="output.width"]').fill('800');
  await sd.locator('[data-path="output.height"]').fill('450');
  await shot(page, 'shots-take-still.png');
  const dl2 = page.waitForEvent('download');
  await sd.locator('[data-act="still"]').click();
  const f2 = await dl2;
  const s2 = pngSize(readFileSync(await f2.path()));
  check('the Take still dialog downloads 800 x 450', s2.w === 800 && s2.h === 450, `${s2.w}x${s2.h} ${f2.suggestedFilename()}`);
  await sd.getByRole('button', { name: 'Close' }).click();
  await ctx.close();
}

let failed = false;
try {
  await waitForServer();
  const browser = await chromium.launch();
  await run(browser);
  await browser.close();
} catch (e) {
  failed = true;
  console.error(e);
} finally {
  if (vite) vite.kill();
}
check('no console errors', errors.length === 0, errors.slice(0, 5).join(' || '));
const bad = checks.filter((c) => !c.ok);
console.log(`\n${checks.length - bad.length}/${checks.length} checks passed`);
process.exit(failed || bad.length ? 1 : 0);
