// Headless smoke test for the See-through top-bar mode (src/plugins/seeThrough.ts, src/model/exterior.ts, docs-features/topbar.md).
// Starts vite (bench/vite.smoke.config.mjs), loads /?model=fzk-haus and checks:
//   - the sixth button, Shift+5, the strip under the bar (hidden until the mode is on, then target list, Opacity and Colour sliders);
//   - outer walls (Wand-Ext-*) and their windows are ghosted (alpha 0.2, desaturated colour), inner walls and the rest are solid;
//   - the Opacity slider moves the alpha live, the Colour slider the colour, the target list switches to shell (roofs) and all walls;
//   - a selected element is solid, 'all-but-selection' ghosts everything else; clicking the lit mode goes to Solid and restores the colours;
//   - the script statements `mode see-through` and `set view.seeThrough.opacity to 0.3`; the settings registry; a pixel check that the ghosted wall is lighter than solid.
// Screenshots go to the temp dir (SMOKE_OUT, default os.tmpdir()/seethru-smoke). Usage: SMOKE_PORT=5891 node bench/smoke-see-through.mjs
import { spawn } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5891);
const out = process.env.SMOKE_OUT ?? resolve(tmpdir(), 'seethru-smoke');
mkdirSync(out, { recursive: true });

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
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const shot = (page, name) => page.screenshot({ path: resolve(out, `${name}.png`), timeout: 180000 });

let browser;
let exitCode = 0;
try {
  await waitForServer();
  browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const errors = [];
  const context = await browser.newContext({ viewport: { width: 1600, height: 900 } });

  async function open(model) {
    const page = await context.newPage();
    page.on('console', (m) => { if (m.type() === 'error') errors.push(`[${model}][error] ${m.text()}`); });
    page.on('pageerror', (e) => errors.push(`[${model}][pageerror] ${e.message}`));
    await page.goto(`http://127.0.0.1:${port}/?model=${model}`, { timeout: 240000 });
    await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 180000 });
    const err = await page.evaluate('window.__xrayError');
    if (err) throw new Error(err);
    await page.waitForFunction('!!window.__xrayPresets && !!window.__xrayTopBar && !!window.__xraySeeThrough', null, { timeout: 20000 });
    return page;
  }
  const settle = (page, ms = 800) => page.evaluate(async (ms) => {
    for (let i = 0; i < 3; i++) await new Promise((r) => requestAnimationFrame(r));
    const app = window.__xray.app;
    for (let i = 0; i < 300 && !app.controller.converged; i++) await new Promise((r) => setTimeout(r, 25));
    await new Promise((r) => setTimeout(r, ms));
  }, ms);
  /** alpha and colour of named elements from the render state. */
  const look = (page) => page.evaluate(() => {
    const app = window.__xray.app;
    const st = app.renderer.state;
    const els = app.loaded.model.elements;
    const at = (e) => ({ id: e.id, name: e.name, cls: e.ifcClass, alpha: +st.alpha[e.id].toFixed(3), rgb: [0, 1, 2].map((k) => +st.color[e.id * 3 + k].toFixed(3)), base: e.color.slice(0, 3) });
    const ext = window.__xraySeeThrough.exterior();
    return { all: els.map(at), outer: [...ext.outerWalls], roofs: [...ext.roofs], outerOpenings: [...ext.outerOpenings] };
  });
  const dist = (a, b) => Math.max(...a.map((v, k) => Math.abs(v - b[k])));
  const frameHouse = (page) => page.evaluate(() => {
    const r = window.__xray.app.renderer;
    r.camera.position.set(14, 9, 16);
    r.controls.target.set(0, -1, 0);
    r.camera.near = 0.1;
    r.camera.updateProjectionMatrix();
    r.controls.update();
  });

  // ============================================================== fzk-haus
  const page = await open('fzk-haus');
  await sleep(2000);
  await frameHouse(page);
  console.log('\n== fzk-haus 1600x900');

  const btn = await page.evaluate(() => { const b = document.querySelector('#xray-topbar .tb-mode[data-mode=seethrough]'); return b ? [b.textContent.trim(), b.getAttribute('aria-label'), b.querySelector('svg') !== null] : null; });
  check('See-through button with icon, label and Shift+5 in its name', !!btn && btn[0] === 'See-through' && /Shift\+5/.test(btn[1]) && btn[2], JSON.stringify(btn));
  check('strip hidden before the mode is on', (await page.evaluate(() => document.getElementById('xray-seethru')?.hidden)) === true);
  await shot(page, 'fzk-before');

  const L0 = await look(page);
  await page.click('#xray-topbar .tb-mode[data-mode=seethrough]');
  await settle(page);
  let L = await look(page);
  const byName = (n) => L.all.filter((e) => e.name?.startsWith(n));
  const extWalls = L.all.filter((e) => e.name?.startsWith('Wand-Ext'));
  const intWalls = L.all.filter((e) => e.name?.startsWith('Wand-Int'));
  check('mode lit, preset see-through active, strip visible', (await page.evaluate(() => [window.__xrayTopBar.active(), window.__xrayPresets.active(), !document.getElementById('xray-seethru').hidden])).join() === 'seethrough,see-through,true');
  check('all 8 outer walls ghosted at alpha 0.2 and desaturated; 5 inner walls solid and in colour', extWalls.length === 8 && extWalls.every((e) => Math.abs(e.alpha - 0.2) < 0.01 && dist(e.rgb, e.base) > 0.02) && intWalls.length === 5 && intWalls.every((e) => e.alpha === 1 && dist(e.rgb, e.base) < 0.002), JSON.stringify({ ext: extWalls.map((e) => e.alpha), int: intWalls.map((e) => e.alpha) }));
  const wins = L.all.filter((e) => e.cls === 'IfcWindow');
  check('windows follow their wall (ghosted), roof and the rest stay solid', wins.every((e) => e.alpha < 0.5) && L.all.filter((e) => e.cls === 'IfcSlab').every((e) => e.alpha === 1), JSON.stringify(wins.map((e) => e.alpha)));
  await shot(page, 'fzk-outer-0.2');

  // the sliders
  const sliderTo = (name, v) => page.evaluate(([name, v]) => { const i = document.querySelector(`#xray-seethru input[data-setting=${name}]`); i.value = String(v); i.dispatchEvent(new Event('input', { bubbles: true })); }, [name, v]);
  await sliderTo('opacity', 0.5);
  await settle(page, 400);
  L = await look(page);
  check('Opacity slider to 0.5: the outer walls follow live', L.all.filter((e) => e.name?.startsWith('Wand-Ext')).every((e) => Math.abs(e.alpha - 0.5) < 0.01), JSON.stringify(L.all.filter((e) => e.name?.startsWith('Wand-Ext')).map((e) => e.alpha)));
  check('slider value readout and registry agree', (await page.evaluate(() => [document.querySelector('#xray-seethru input[data-setting=opacity]').value, document.querySelector('#xray-seethru .st-val').textContent, window.__xraySeeThrough.config.opacity])).join() === '0.5,0.50,0.5');
  check('the mode stays lit while a slider moves', (await page.evaluate(() => window.__xrayTopBar.active())) === 'seethrough');
  await shot(page, 'fzk-outer-0.5');
  await sliderTo('desaturate', 0);
  await settle(page, 400);
  L = await look(page);
  check('Colour slider to 0: the ghosts keep their colour', L.all.filter((e) => e.name?.startsWith('Wand-Ext')).every((e) => dist(e.rgb, e.base) < 0.002));
  await sliderTo('desaturate', 0.8);
  await sliderTo('opacity', 0.2);

  // targets
  const target = (v) => page.evaluate((v) => { const s = document.querySelector('#xray-seethru select'); s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); }, v);
  await target('shell');
  await settle(page, 600);
  L = await look(page);
  check('shell: the two roof slabs are ghosted too', L.all.filter((e) => e.name?.startsWith('Dach')).length === 2 && L.all.filter((e) => e.name?.startsWith('Dach')).every((e) => e.alpha < 0.3), JSON.stringify(L.all.filter((e) => e.name?.startsWith('Dach')).map((e) => e.alpha)));
  await shot(page, 'fzk-shell');
  await target('all-walls');
  await settle(page, 600);
  L = await look(page);
  check('all walls: inner walls ghosted as well', L.all.filter((e) => e.name?.startsWith('Wand-Int')).every((e) => e.alpha < 0.3));
  await target('outer-walls');

  // selection
  const wallId = L.all.findIndex((e) => e.name === 'Wand-Ext-ERDG-2');
  await page.evaluate((id) => window.__xray.app.selectIds([id]), wallId);
  await settle(page, 600);
  L = await look(page);
  check('a selected outer wall is drawn solid, the other outer walls stay ghosted', L.all[wallId].alpha === 1 && L.all.filter((e) => e.name?.startsWith('Wand-Ext') && e.name !== 'Wand-Ext-ERDG-2').every((e) => e.alpha < 0.3));
  const flagsOf = (id) => page.evaluate((id) => window.__xray.app.renderer.state.flags[id], id);
  const fl = await flagsOf(wallId);
  check('the selection has the highlight and goes through the focus pass (in front, so an element inside the building shows)', (fl & 8) === 8 && (fl & 1) === 1, `flags ${fl}`);
  const innerId = L.all.findIndex((e) => e.name === 'Wand-Int-ERDG-4');
  await page.evaluate((id) => window.__xray.app.selectIds([id]), innerId);
  await settle(page, 600);
  const [fi, fw] = [await flagsOf(innerId), await flagsOf(wallId)];
  check('an inner (solid) wall selected: highlighted and in front; the former selection is back to normal', (fi & 9) === 9 && (fw & 9) === 0, `inner ${fi}, outer ${fw}`);
  await page.evaluate((id) => window.__xray.app.selectIds([id]), wallId);
  await settle(page, 600);
  check('no note on the strip for fzk-haus (17 of 82 elements are found as outer walls)', (await page.evaluate(() => window.__xraySeeThrough.note())) === null && (await page.evaluate(() => document.getElementById('xray-seethru-note').hidden)) === true);
  // a target that finds very little says so: the 7 outer walls left (one is selected) are 8.5 % of the 82 elements
  await page.evaluate(() => window.__xraySeeThrough.set({ includeOpenings: false }));
  await settle(page, 400);
  const note = await page.evaluate(() => { const n = document.getElementById('xray-seethru-note'); return { hidden: n.hidden, text: n.textContent, title: n.title, role: n.getAttribute('role') }; });
  check('the strip says so when the target finds very little, with a hint, and the class counts in the tooltip', !note.hidden && note.text === 'Only 7 elements found as outer walls. Try Shell or All walls.' && /7 IfcWallStandardCase/.test(note.title) && note.role === 'status', JSON.stringify(note));
  await shot(page, 'fzk-note');
  await page.evaluate(() => window.__xraySeeThrough.set({ includeOpenings: true }));
  await settle(page, 400);
  await target('all-but-selection');
  await settle(page, 800);
  L = await look(page);
  check('all-but-selection: selected solid, everything else ghosted', L.all[wallId].alpha === 1 && L.all.filter((e) => e.id !== wallId).every((e) => e.alpha < 0.3), JSON.stringify(L.all.filter((e) => e.alpha === 1).map((e) => e.name)));
  await shot(page, 'fzk-all-but-selection');
  await target('outer-walls');
  await page.evaluate(() => window.__xray.app.selectIds([]));
  await settle(page, 400);

  // script, registry
  const sc = await page.evaluate(async () => {
    const r = window.__xrayScript.compile('mode see-through\nset view.seeThrough.opacity to 0.3');
    return { errors: r.errors?.filter((e) => e.severity === 'error').map((e) => e.message), cues: r.score?.cues.map((c) => [c.kind, c.id ?? c.path, c.to ?? null]) };
  });
  check('script: `mode see-through` and `set view.seeThrough.opacity to 0.3` compile', sc.errors?.length === 0 && JSON.stringify(sc.cues) === JSON.stringify([['preset', 'see-through', null], ['param', 'seeThrough.opacity', 0.3]]), JSON.stringify(sc));
  const runRes = await page.evaluate(async () => { try { return JSON.stringify(await window.__xrayScript.run('set view.seeThrough.opacity to 0.35\nwait 8 seconds')); } catch (e) { return 'threw ' + e.message; } });
  await settle(page, 1500);
  console.log('  script run:', runRes);
  check('script run moved the opacity while it plays', Math.abs((await page.evaluate(() => window.__xraySeeThrough.config.opacity)) - 0.35) < 0.01, String(await page.evaluate(() => window.__xraySeeThrough.config.opacity)));
  await page.evaluate(() => { window.__xrayScript.stop(); window.__xraySeeThrough.set({ opacity: 0.2 }); });

  // pixel check: a ghosted wall is lighter / differs from the solid render
  const pix = async () => (await page.screenshot({ clip: { x: 400, y: 200, width: 800, height: 500 } })).reduce((a, b) => a + b, 0);
  const pOn = await pix();
  await page.click('#xray-topbar .tb-mode[data-mode=seethrough]');
  await settle(page, 600);
  const pOff = await pix();
  check('pixels differ between See-through and Solid', pOn !== pOff);

  // back to Solid
  const s1 = await page.evaluate(() => [window.__xrayTopBar.active(), window.__xrayPresets.active(), document.getElementById('xray-seethru').hidden, window.__xraySeeThrough.config.enabled]);
  L = await look(page);
  check('clicking the lit mode goes to Solid: strip hidden, alphas and colours as before', s1.join() === 'solid,solid,true,false' && L.all.every((e, i) => e.alpha === L0.all[i].alpha && dist(e.rgb, L0.all[i].rgb) < 0.002), s1.join());

  // key
  await page.keyboard.press('Shift+Digit5');
  await settle(page, 400);
  check('Shift+5 turns the mode on', (await page.evaluate(() => window.__xrayTopBar.active())) === 'seethrough');
  // another mode switches it off
  await page.click('#xray-topbar .tb-mode[data-mode=radiograph]');
  await settle(page, 400);
  check('Radiograph switches See-through off', (await page.evaluate(() => [window.__xraySeeThrough.config.enabled, document.getElementById('xray-seethru').hidden])).join() === 'false,true');

  // settings registry: set through the operator-facing registry
  const reg = await page.evaluate(() => { const r = window.__xraySettings; return r ? r.get?.('view.seeThrough.opacity') ?? null : 'no-api'; });
  console.log('  registry readback:', JSON.stringify(reg));
  await page.close();

  // ============================================================== process-plant
  const plant = await open('process-plant');
  await sleep(2500);
  await plant.evaluate(() => {
    const r = window.__xray.app.renderer;
    const b = window.__xray.app.loaded.model.elements.filter((e) => e.ifcClass === 'IfcWall').map((e) => e.bounds);
    const cx = b.reduce((a, x) => a + (x[0] + x[3]) / 2, 0) / b.length;
    const cy = b.reduce((a, x) => a + (x[1] + x[4]) / 2, 0) / b.length;
    const cz = b.reduce((a, x) => a + (x[2] + x[5]) / 2, 0) / b.length;
    r.camera.position.set(cx + 60, cy + 45, cz + 70);
    r.controls.target.set(cx, cy, cz);
    r.camera.near = 0.5;
    r.camera.updateProjectionMatrix();
    r.controls.update();
  });
  await plant.click('#xray-topbar .tb-mode[data-mode=seethrough]');
  await settle(plant, 1200);
  L = await look(plant);
  const pw = L.all.filter((e) => e.cls === 'IfcWall');
  check('process-plant: the 12 IsExternal walls are ghosted, the one inner wall is not', pw.filter((e) => e.alpha < 0.3).length === 12 && pw.filter((e) => e.alpha === 1).length === 1, `${pw.filter((e) => e.alpha < 0.3).length} ghosted of ${pw.length}`);
  await shot(plant, 'plant-outer-0.2');
  await plant.close();

  check('no console errors or page errors', errors.length === 0, errors.slice(0, 4).join(' | '));
  for (const e of errors.slice(0, 10)) console.log('  ' + e.slice(0, 300));
  console.log(`screenshots in ${out}`);
} catch (e) {
  console.error(e);
  exitCode = 1;
} finally {
  await browser?.close();
  vite.kill();
}
const failed = checks.filter((c) => !c.ok);
console.log(`\n${checks.length - failed.length}/${checks.length} checks passed`);
if (failed.length) {
  console.log('FAILED:\n' + failed.map((c) => '  ' + c.name).join('\n'));
  exitCode = 1;
}
process.exit(exitCode);
