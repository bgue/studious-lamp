// Headless smoke test for the sticky Add mode (src/input/addMode.ts, plugins/addMode.ts, the top bar button, key Shift+A).
// Desktop: the button and the chip, a plain click toggles, an empty click keeps the selection, Clear keeps the mode, Esc leaves the
// mode before it clears the selection, the palette lists the action, the mode is not in the params or the link. Phone: a tap toggles,
// the chip stays inside the screen and covers neither the gizmo nor the bottom bar.
// Usage: SMOKE_PORT=5895 node bench/smoke-pointer-add.mjs
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5701);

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
const errors = [];
const GL = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
const shot = (page, name, opts = {}) => page.screenshot({ path: resolve(here, name), timeout: 180000, ...opts });

async function open(browser, opts = {}) {
  const ctx = await browser.newContext({ viewport: opts.viewport ?? { width: 1400, height: 800 }, isMobile: !!opts.mobile, hasTouch: !!opts.mobile });
  const page = await ctx.newPage();
  page.on('console', (m) => {
    if (m.type() === 'error') errors.push(`[error] ${m.text()}`);
    if (m.type() === 'warning' && !m.text().startsWith('[help]') && !/GL Driver Message/.test(m.text())) errors.push(`[warning] ${m.text()}`);
    if (m.type() === 'warning' && m.text().startsWith('[help]') && /Gizmo/.test(m.text())) errors.push(`[help] ${m.text()}`);
  });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));
  await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, (route) => route.abort());
  await page.goto(`http://127.0.0.1:${port}/?model=${opts.model ?? 'building'}&cinematic=off`, { timeout: 240000 });
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
  const err = await page.evaluate('window.__xrayError');
  if (err) throw new Error(err);
  await page.waitForTimeout(2200); // the undo plugin treats the first 1.5 s as loading
  return { ctx, page };
}

const sel = (page) => page.evaluate(() => [...window.__xray.app.controller.selection].sort((a, b) => a - b));
const chip = (page) => page.evaluate(() => {
  const c = document.getElementById('xray-add-chip');
  const r = c.getBoundingClientRect();
  return { shown: getComputedStyle(c).display !== 'none', text: c.textContent, rect: [r.left, r.top, r.right, r.bottom], buttons: [...c.querySelectorAll('button')].map((b) => b.textContent) };
});
const addBtn = (page) => page.evaluate(() => { const b = document.querySelector('#xray-topbar .tb-add'); const r = b.getBoundingClientRect(); return { pressed: b.getAttribute('aria-pressed'), visible: r.width > 0 && r.height > 0 && r.right <= innerWidth && r.left >= 0, w: r.width }; });
/** Screen points (client coordinates) over two different elements, and one over empty space. */
const points = (page) => page.evaluate(() => {
  const app = window.__xray.app;
  const r = document.getElementById('c').getBoundingClientRect();
  const found = new Map();
  let empty = null;
  for (let j = 1; j < 24; j++) for (let i = 1; i < 24; i++) {
    const x = r.left + (r.width * i) / 24, y = r.top + 40 + ((r.height - 120) * j) / 24;
    if (document.elementFromPoint(x, y) !== document.getElementById('c')) continue;
    const id = app.renderer.pick(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1);
    if (id === null) { if (!empty) empty = [x, y]; } else if (!found.has(id)) found.set(id, [x, y]);
  }
  const ids = [...found.keys()];
  return { a: ids[0], pa: found.get(ids[0]), b: ids[1], pb: found.get(ids[1]), empty };
});
const press = (page, key) => page.keyboard.press(key);
const inter = (a, b) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];

let browser;
try {
  await waitForServer();
  browser = await chromium.launch({ args: GL });

  // ------------------------------------------------------------ desktop
  const { page } = await open(browser);
  let b = await addBtn(page);
  check('the Add to selection button is in the top bar, off at start', b.pressed === 'false' && b.visible, JSON.stringify(b));
  check('the chip is hidden at start', !(await chip(page)).shown);
  const pt = await points(page);
  check('found two elements and an empty spot to click', pt.a !== undefined && pt.b !== undefined && !!pt.empty, JSON.stringify(pt));
  await page.mouse.click(...pt.pa);
  await page.waitForTimeout(300);
  check('off: a plain click selects one element', JSON.stringify(await sel(page)) === JSON.stringify([pt.a]));
  await page.mouse.click(...pt.pb);
  await page.waitForTimeout(300);
  check('off: the next plain click replaces', JSON.stringify(await sel(page)) === JSON.stringify([pt.b]));
  await page.mouse.click(...pt.empty);
  await page.waitForTimeout(300);
  check('off: an empty click clears', (await sel(page)).length === 0);

  await press(page, 'Shift+a');
  await page.waitForTimeout(200);
  b = await addBtn(page);
  let c = await chip(page);
  check('Shift+A turns Add mode on: button pressed, chip "Add · 0 selected · Clear · Done"', b.pressed === 'true' && c.shown && /^Add · 0 selected/.test(c.text) && c.buttons.join() === 'Clear,Done', JSON.stringify([b, c]));
  await page.mouse.click(...pt.pa);
  await page.waitForTimeout(300);
  await page.mouse.click(...pt.pb);
  await page.waitForTimeout(300);
  check('on: plain clicks add each element', JSON.stringify(await sel(page)) === JSON.stringify([pt.a, pt.b].sort((x, y) => x - y)), JSON.stringify(await sel(page)));
  check('the chip counts them', /Add · 2 selected/.test((await chip(page)).text), (await chip(page)).text);
  await page.mouse.click(...pt.pa);
  await page.waitForTimeout(300);
  check('on: a click on a selected element drops it', JSON.stringify(await sel(page)) === JSON.stringify([pt.b]));
  await page.mouse.click(...pt.empty);
  await page.waitForTimeout(300);
  check('on: an empty click keeps the selection', JSON.stringify(await sel(page)) === JSON.stringify([pt.b]));
  await page.keyboard.down('Shift');
  await page.mouse.click(...pt.pa);
  await page.keyboard.up('Shift');
  await page.waitForTimeout(300);
  check('on: Shift-click still adds', (await sel(page)).length === 2);
  await page.keyboard.down('Control');
  await page.mouse.click(...pt.pa);
  await page.keyboard.up('Control');
  await page.waitForTimeout(300);
  check('on: Ctrl-click still toggles', JSON.stringify(await sel(page)) === JSON.stringify([pt.b]));

  await page.locator('#xray-add-chip .ac-clear').click();
  await page.waitForTimeout(300);
  c = await chip(page);
  check('Clear empties the selection and stays in the mode', (await sel(page)).length === 0 && c.shown && /Add · 0 selected/.test(c.text));
  await page.mouse.click(...pt.pb);
  await page.waitForTimeout(300);
  await press(page, 'Escape');
  await page.waitForTimeout(200);
  c = await chip(page);
  check('Esc leaves Add mode first and keeps the selection', !c.shown && (await addBtn(page)).pressed === 'false' && (await sel(page)).length === 1);
  await press(page, 'Escape');
  await page.waitForTimeout(200);
  check('the next Esc clears the selection', (await sel(page)).length === 0);

  // ---- model tree rows: a plain click toggles in Add mode, a second click removes
  {
    await page.evaluate(() => window.__xray.app.selectIds([]));
    for (let i = 0; i < 8 && (await page.locator('.tr.k-element').count()) < 2; i++) {
      const carets = page.locator('.tr:not(.k-element) [data-act=caret]');
      if ((await carets.count()) === 0) break;
      await carets.nth(Math.min(i, (await carets.count()) - 1)).click();
      await page.waitForTimeout(150);
    }
    const rowsEl = page.locator('.tr.k-element');
    check('tree: two element rows are on screen to click', (await rowsEl.count()) >= 2, String(await rowsEl.count()));
    const idOf = (loc) => loc.evaluate((r) => r.getAttribute('data-key'));
    const kA = await idOf(rowsEl.nth(0)), kB = await idOf(rowsEl.nth(1));
    const rowByKey = (k) => page.locator(`.tr[data-key="${k.replace(/"/g, '\\"')}"]`);
    // off: a plain click on a row replaces
    await rowByKey(kA).click();
    await page.waitForTimeout(250);
    await rowByKey(kB).click();
    await page.waitForTimeout(250);
    check('tree, off: a plain click on a row replaces the selection', (await sel(page)).length === 1 && (await rowByKey(kB).evaluate((r) => r.classList.contains('sel'))));
    await page.evaluate(() => window.__xray.app.selectIds([]));
    await press(page, 'Shift+a');
    await page.waitForTimeout(200);
    check('tree: Shift+A turns Add mode on', (await chip(page)).shown);
    await rowByKey(kA).click();
    await page.waitForTimeout(250);
    check('tree, on: a plain click on a row selects it', (await sel(page)).length === 1 && (await rowByKey(kA).evaluate((r) => r.classList.contains('sel'))), JSON.stringify(await sel(page)));
    await rowByKey(kB).click();
    await page.waitForTimeout(250);
    check('tree, on: a plain click on another row adds it (both rows marked, the chip says 2)', (await sel(page)).length === 2 && (await rowByKey(kA).evaluate((r) => r.classList.contains('sel'))) && (await rowByKey(kB).evaluate((r) => r.classList.contains('sel'))) && /Add · 2 selected/.test((await chip(page)).text), `${JSON.stringify(await sel(page))} ${(await chip(page)).text}`);
    await rowByKey(kA).click();
    await page.waitForTimeout(250);
    check('tree, on: a second click on a selected row removes it', (await sel(page)).length === 1 && !(await rowByKey(kA).evaluate((r) => r.classList.contains('sel'))) && (await rowByKey(kB).evaluate((r) => r.classList.contains('sel'))), JSON.stringify(await sel(page)));
    // the tree has the focus after a click: its Esc hands the focus back to the canvas first (docs-features/keyboard.md), then the usual two steps
    await press(page, 'Escape');
    await page.waitForTimeout(200);
    const focusBack = await page.evaluate(() => document.activeElement?.id === 'c' || document.activeElement === document.body);
    const afterFocus = { chip: (await chip(page)).shown, n: (await sel(page)).length };
    await press(page, 'Escape');
    await page.waitForTimeout(200);
    const afterLeave = { chip: (await chip(page)).shown, n: (await sel(page)).length };
    await press(page, 'Escape');
    await page.waitForTimeout(200);
    check('tree: Esc leaves the tree, then the mode (selection kept), then clears', focusBack && afterFocus.chip && afterFocus.n === 1 && !afterLeave.chip && afterLeave.n === 1 && (await sel(page)).length === 0, JSON.stringify({ focusBack, afterFocus, afterLeave }));
  }

  await page.locator('#xray-topbar .tb-add').click();
  await page.waitForTimeout(200);
  check('the top bar button turns the mode on', (await chip(page)).shown && (await addBtn(page)).pressed === 'true');
  await page.mouse.click(...pt.pa);
  await page.waitForTimeout(300);
  await page.locator('#xray-add-chip .ac-done').click();
  await page.waitForTimeout(200);
  check('Done leaves the mode and keeps the selection', !(await chip(page)).shown && (await sel(page)).length === 1);
  await press(page, 'Shift+a');
  const leak = await page.evaluate(() => /add.?mode|addmode/i.test(JSON.stringify(window.__xrayParams?.collect?.() ?? {}) + location.hash + JSON.stringify({ ...localStorage })));
  check('the mode is not in the params, the share link or the saved settings', leak === false);
  await press(page, 'Shift+a');
  await press(page, 'Control+Shift+k');
  await page.waitForTimeout(300);
  await page.keyboard.type('add to selection');
  await page.waitForTimeout(400);
  const pal = await page.evaluate(() => [...document.querySelectorAll('.kx-palette .kx-item')].map((e) => e.textContent));
  check('the command palette lists the action', pal.some((t) => /Add to selection/.test(t)), JSON.stringify(pal.slice(0, 4)));
  await press(page, 'Escape');
  await press(page, 'Escape');

  // ------------------------------------------------------------ phone
  const { page: phone } = await open(browser, { viewport: { width: 390, height: 844 }, mobile: true });
  const pb = await addBtn(phone);
  check('phone: the Add button is visible and inside the screen', pb.visible && pb.pressed === 'false', JSON.stringify(pb));
  const pp = await points(phone);
  await phone.locator('#xray-topbar .tb-add').tap();
  await phone.waitForTimeout(300);
  await phone.touchscreen.tap(...pp.pa);
  await phone.waitForTimeout(300);
  await phone.touchscreen.tap(...pp.pb);
  await phone.waitForTimeout(300);
  check('phone: two taps select both elements', (await sel(phone)).length === 2, JSON.stringify(await sel(phone)));
  await phone.touchscreen.tap(...pp.empty);
  await phone.waitForTimeout(300);
  check('phone: a tap on empty space keeps them', (await sel(phone)).length === 2);
  const geo = await phone.evaluate(() => {
    const r = (el) => { if (!el) return null; const q = el.getBoundingClientRect(); return [q.left, q.top, q.right, q.bottom]; };
    const g = document.querySelector('#xray-gizmo');
    return { chip: r(document.getElementById('xray-add-chip')), gizmo: r(g), bottom: r(document.getElementById('xray-overlay')), vw: innerWidth, vh: innerHeight };
  });
  check('phone: the chip is inside the screen', geo.chip[0] >= 0 && geo.chip[2] <= geo.vw && geo.chip[1] >= 0 && geo.chip[3] <= geo.vh, JSON.stringify(geo.chip));
  check('phone: the chip covers neither the gizmo nor the bottom bar', (!geo.gizmo || !inter(geo.chip, geo.gizmo)) && (!geo.bottom || !inter(geo.chip, geo.bottom)), JSON.stringify(geo));
  await phone.locator('#xray-add-chip .ac-done').tap();
  await phone.waitForTimeout(200);
  check('phone: Done leaves the mode', !(await chip(phone)).shown);

  if (errors.length) { console.log('\nconsole problems:'); errors.forEach((e) => console.log(' ', e)); failed = true; }
  else console.log('\nno console errors or warnings');
} catch (e) {
  console.error(e);
  failed = true;
} finally {
  await browser?.close();
  vite.kill();
}
process.exit(failed ? 1 : 0);
