// Headless smoke test for the short main path of the studio (docs/design/studio-simplify.md, docs-features/toolbar.md):
//   * the number of visible controls at the start (62 before the change) and by area;
//   * the tool strip: six tools and More; More lists the other eleven by group, each opens, a tool that is on joins the strip;
//   * ui.showAllTools gives the old layout back (17 tools, 5 tabs, the full section strip, the technical status bar);
//   * the section strip folds to one button and opens by its button, by a section and by the toggle;
//   * the roll and turn arrows show on hover or focus of the cube;
//   * the details popover holds x-ray, the buckets and the frame time; the bar does not;
//   * the quiet hint for a selection that is too small to see, with the frame key;
//   * the phone layout (390 x 844): the same rules, the More list inside the screen, no sideways scroll;
//   * the search bar finds "Show all tools".
// Usage: SMOKE_PORT=5991 node bench/smoke-simple-studio.mjs
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5991);

function loadPlaywright() {
  const candidates = [
    process.env.PLAYWRIGHT_MODULE,
    resolve(root, 'node_modules/playwright'),
    '/opt/node-tools/node_modules/playwright',
    '/opt/node22/lib/node_modules/playwright',
  ].filter(Boolean);
  for (const c of candidates) {
    try { return createRequire(import.meta.url)(c); } catch { /* try next */ }
  }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium } = loadPlaywright();

const vite = spawn(resolve(root, 'node_modules/.bin/vite'), ['--config', resolve(here, 'vite.smoke.config.mjs'), '--host', '127.0.0.1', '--port', String(port), '--strictPort'], {
  cwd: root, stdio: ['ignore', 'pipe', 'pipe'],
});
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

let browser;
let exitCode = 0;
const errors = [];

async function openPage(viewport, tag) {
  const context = await browser.newContext({ viewport, deviceScaleFactor: 1 });
  const page = await context.newPage();
  page.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') errors.push(`[${tag} ${m.type()}] ${m.text()}`); });
  page.on('pageerror', (e) => errors.push(`[${tag} pageerror] ${e.message}`));
  await page.goto(`http://127.0.0.1:${port}/?model=building`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 120000 });
  const err = await page.evaluate('window.__xrayError');
  if (err) { errors.push(`[${tag} app] ${err}`); exitCode = 1; }
  await page.waitForFunction('window.__xrayToolbar && window.__xrayRightSidebar && window.__xrayGizmo && window.__xraySearch && window.__xraySearch.indexReady()', null, { timeout: 60000 });
  await page.waitForTimeout(1200);
  return { context, page };
}

/** Visible controls by area, counted the way the design note counts them. */
const inventory = (page) => page.evaluate(() => {
  const vis = (e) => {
    const r = e.getBoundingClientRect();
    const cs = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none';
  };
  const zoneOf = (e) => (e.closest('#xray-toolbar') ? 'rail' : e.closest('#xray-gizmo') ? 'gizmo' : e.closest('#dock') ? 'right' : e.closest('#xray-overlay') ? 'status' : e.closest('#sidebar') ? 'left' : e.closest('#xray-topbar') ? 'top' : 'other');
  const out = { total: 0 };
  for (const e of document.querySelectorAll('button,[role=tab],select,input')) {
    if (!vis(e)) continue;
    const z = zoneOf(e);
    out[z] = (out[z] ?? 0) + 1;
    out.total++;
  }
  return out;
});

const railIds = (page) => page.evaluate(() => [...document.querySelectorAll('#xray-toolbar .xt-btn-tool[data-tool]')].filter((b) => b.getClientRects().length > 0).map((b) => b.dataset.tool));
const tabsShown = (page) => page.evaluate(() => [...document.querySelectorAll('#dock .dk-tab')].filter((b) => !b.hidden).map((b) => b.dataset.tab));
const openMore = async (page) => {
  if (!(await page.locator('[data-role=more-pop]').isVisible())) await page.locator('[data-role=more-tools]').click();
  await page.locator('[data-role=more-pop]').waitFor({ state: 'visible' });
};
const setAll = (page, on) => page.evaluate(async (v) => (await import('/src/ui/studioMode.ts')).setShowAllTools(v), on);

const MAIN = ['open', 'section', 'measure', 'plan', 'penetrations', 'photo'];
const MORE = { Look: ['presets', 'xray', 'viewModes', 'imaging'], Check: ['clearance', 'cleanup', 'classify'], Data: ['pointcloud', 'largeModel', 'concrete'], Other: ['xr'] };
const LABELS = { presets: 'Presets', xray: 'X-ray', viewModes: 'View modes', imaging: 'Imaging', clearance: 'Clearance', cleanup: 'Cleanup', classify: 'Classify', pointcloud: 'Scan', largeModel: 'Large model', concrete: 'Concrete', xr: 'WebXR' };

try {
  await waitForServer();
  browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });

  // ---------------------------------------------------------------- desktop
  const { context, page } = await openPage({ width: 1600, height: 900 }, 'desktop');
  const inv = await inventory(page);
  console.log('visible controls:', JSON.stringify(inv));
  check('the studio opens with at most 40 visible controls (62 before)', inv.total <= 40, JSON.stringify(inv));
  check('the strip has 6 tools and More: 7 buttons', inv.rail === 7, String(inv.rail));
  check('the gizmo has 9 controls: Section, home, projection, collapse, pointer 2, walk, undo, redo', inv.gizmo === 9, String(inv.gizmo));
  check('the right sidebar has the fold button, 2 tabs, the tab menu and Copy GlobalId: 5 controls', inv.right === 5, String(inv.right));
  check('the status bar has the issue count and the details button', inv.status === 2, String(inv.status));

  // the tool strip
  check('the strip shows Open model, Section, Measure, Plan & split, Penetrations and Photo, in that order', JSON.stringify(await railIds(page)) === JSON.stringify(MAIN), JSON.stringify(await railIds(page)));
  check('the last button is More tools', (await page.locator('#xray-toolbar button').last().getAttribute('aria-label')) === 'More tools');
  check('the strip names every tool through the API (17 tools, 6 on the strip)', (await page.evaluate(() => window.__xrayToolbar.tools().length)) === 17 && (await page.evaluate(() => window.__xrayToolbar.rail().length)) === 6);
  await openMore(page);
  const groups = await page.evaluate(() => {
    const out = {};
    let g = '';
    for (const n of document.querySelectorAll('[data-role=more-pop] > *')) {
      if (n.classList.contains('xt-more-h')) { g = n.textContent; out[g] = []; } else out[g].push({ id: n.dataset.moreTool, label: n.querySelector('.nm')?.textContent, key: n.querySelector('.ky')?.textContent ?? '', icon: !!n.querySelector('.ic svg'), exp: !!n.querySelector('[data-experimental]') });
    }
    return out;
  });
  check('More lists the other 11 tools in the groups Look, Check, Data and Other', JSON.stringify(Object.fromEntries(Object.entries(groups).map(([k, v]) => [k, v.map((r) => r.id)]))) === JSON.stringify(MORE), JSON.stringify(groups));
  check('each row has an icon and the tool name', Object.values(groups).flat().every((r) => r.icon && r.label === LABELS[r.id]));
  const keyOf = (id) => Object.values(groups).flat().find((r) => r.id === id)?.key;
  check('the rows show the keys: X-ray X, View modes B, Imaging M', keyOf('xray') === 'X' && keyOf('viewModes') === 'B' && keyOf('imaging') === 'M', `${keyOf('xray')} ${keyOf('viewModes')} ${keyOf('imaging')}`);
  check('Concrete keeps its experimental dot', groups.Data.find((r) => r.id === 'concrete').exp === true);
  const pop = await page.evaluate(() => { const r = document.querySelector('[data-role=more-pop]').getBoundingClientRect(); return { l: r.left, t: r.top, b: r.bottom, r: r.right, vh: innerHeight, vw: innerWidth }; });
  check('the flyout sits beside the strip and inside the screen', pop.l >= 40 && pop.t >= 0 && pop.b <= pop.vh && pop.r <= pop.vw, JSON.stringify(pop));
  await page.keyboard.press('Escape');
  check('Escape closes the More list', !(await page.locator('[data-role=more-pop]').isVisible()));

  // each More tool opens, shows on the strip while open, and goes back when closed
  for (const [group, ids] of Object.entries(MORE)) {
    for (const id of ids) {
      await openMore(page);
      await page.locator(`[data-more-tool=${id}]`).click();
      await page.waitForTimeout(350);
      let opened;
      if (id === 'xray') opened = (await page.evaluate(() => window.__xray.app.settings.xray)) === false;
      else if (id === 'classify') opened = (await page.evaluate(() => window.__xrayRightSidebar.state().tab)) === 'classification';
      else opened = (await page.locator('.xt-drawer:not(.hidden)').count()) === 1 && (await page.locator('.xt-drawer:not(.hidden) .xt-title').textContent()) === LABELS[id];
      const onRail = (await railIds(page)).includes(id);
      check(`${group}: ${LABELS[id]} opens from More and shows on the strip`, opened && onRail, `opened ${opened}, on strip ${onRail}`);
      // close it again
      if (id === 'xray') await page.keyboard.press('x');
      else if (id === 'classify') await page.evaluate(() => { window.__xrayRightSidebar.open('properties'); });
      else await page.keyboard.press('Escape');
      await page.waitForTimeout(700);
      const still = (await railIds(page)).includes(id);
      check(`${LABELS[id]} leaves the strip when closed`, !still, JSON.stringify(await railIds(page)));
    }
  }
  check('the strip is back to the six tools and More', JSON.stringify(await railIds(page)) === JSON.stringify(MAIN));
  // an active tool stays visible: x-ray off by its key
  await page.keyboard.press('x');
  await page.waitForTimeout(700);
  check('x-ray off puts X-ray on the strip, so the state is not invisible', (await railIds(page)).includes('xray'), JSON.stringify(await railIds(page)));
  const status1 = await page.evaluate(() => document.getElementById('xray-overlay').innerText.replace(/\s+/g, ' '));
  check('and the status bar says nothing about x-ray', !/x-ray/i.test(status1), status1);
  await page.keyboard.press('x');
  await page.waitForTimeout(700);
  check('x-ray on again takes it off the strip', !(await railIds(page)).includes('xray'));
  // a tool by action still works
  await page.keyboard.press('Control+Shift+k');
  await page.waitForSelector('.kx-palette');
  await page.keyboard.type('Tool: Cleanup');
  await page.waitForTimeout(300);
  await page.keyboard.press('Enter');
  await page.waitForTimeout(400);
  check('the action tool.cleanup opens the Cleanup drawer, which shows on the strip', (await page.locator('.xt-drawer:not(.hidden) .xt-title').textContent()) === 'Cleanup' && (await railIds(page)).includes('cleanup'));
  await page.keyboard.press('Escape');
  await page.waitForTimeout(500);

  // right sidebar
  check('the right sidebar shows Properties and 4D, and a tab menu', JSON.stringify(await tabsShown(page)) === '["properties","4d"]' && (await page.locator('#dock [data-role=tab-menu]').isVisible()), JSON.stringify(await tabsShown(page)));
  await page.evaluate(() => window.__xrayToolbar.open('classify'));
  await page.waitForTimeout(300);
  check('the action that opens Classification still works and the tab shows', (await page.evaluate(() => window.__xrayRightSidebar.state().tab)) === 'classification' && (await tabsShown(page)).includes('classification'));
  await page.evaluate(() => window.__xrayRightSidebar.open('properties'));

  // the section strip
  const secVisible = () => page.evaluate(() => [...document.querySelectorAll('#xray-gizmo .xg-sec .xg-btn')].filter((b) => b.getClientRects().length > 0 && getComputedStyle(b).visibility !== 'hidden').length);
  check('the section strip is one button while no section exists', (await secVisible()) === 0 && (await page.locator('#xray-gizmo .xg-secidle').isVisible()) && (await page.locator('#xray-gizmo .xg-secidle').textContent()).trim() === 'Section');
  await page.locator('#xray-gizmo .xg-secidle').click();
  const open1 = await secVisible();
  check('its button opens the strip: planes X Y Z, flip, caps, box, clear and the fold button', open1 === 8, String(open1));
  await page.locator('#xray-gizmo .xg-sechide').click();
  check('the fold button collapses it again', (await secVisible()) === 0 && (await page.locator('#xray-gizmo .xg-secidle').isVisible()));
  await page.keyboard.press('Alt+c');
  await page.waitForTimeout(800);
  check('a section plane opens the strip by itself', (await secVisible()) === 8 && (await page.locator('#xray-gizmo .xg-sechide').isDisabled()));
  await page.locator('#xray-gizmo .xg-btn[aria-label="Clear the section"]').click();
  await page.waitForTimeout(800);
  check('clearing the section folds the strip again', (await secVisible()) === 0);

  // the arrows
  const arrows = () => page.evaluate(() => [...document.querySelectorAll('#xray-gizmo .xg-arrow')].map((b) => getComputedStyle(b).visibility));
  await page.mouse.move(600, 400);
  await page.waitForTimeout(300);
  check('the four roll and turn arrows are hidden until the pointer is on the cube', JSON.stringify(await arrows()) === JSON.stringify(['hidden', 'hidden', 'hidden', 'hidden']), JSON.stringify(await arrows()));
  await page.hover('#xray-gizmo .xg-cube');
  await page.waitForTimeout(400);
  check('they show while the pointer is on the cube', (await arrows()).every((v) => v === 'visible'), JSON.stringify(await arrows()));
  const q0 = await page.evaluate(() => window.__xray.app.renderer.camera.quaternion.toArray().join());
  await page.locator('#xray-gizmo .xg-rcw').click();
  await page.waitForTimeout(1500);
  check('a shown arrow still rolls the view', (await page.evaluate(() => window.__xray.app.renderer.camera.quaternion.toArray().join())) !== q0);
  await page.mouse.move(1000, 20);
  await page.waitForTimeout(500);

  // the status bar and its details
  const bar = await page.evaluate(() => document.getElementById('xray-overlay').innerText.replace(/\s+/g, ' '));
  check('the bar shows the model, the issues and the selection, not the counters', /building · 26 el/.test(bar) && /open issues/.test(bar) && /nothing selected/.test(bar) && !/F \d+ · H|far \d|ms|x-ray/.test(bar), bar);
  await page.locator('button[aria-label="Status details"]').click();
  const live = await page.locator('[data-role=status-live]').textContent();
  check('the details hold the x-ray state, the bucket counts and the frame time', /^x-ray on · F \d+ · H \d+ · N \d+ · far \d+ · [\d.]+ ms$/.test(live), live);
  check('and the technical lines are still there', /focus \d+\s+host \d+\s+near \d+\s+far \d+/.test(await page.locator('#xray-status-pop pre').textContent()));
  await page.evaluate(() => window.__xray.app.status.toggle(false));

  // a selection that is too small to see
  const small = await page.evaluate(() => {
    const a = window.__xray.app;
    const els = a.controller.model.elements;
    let best = -1, bv = Infinity;
    els.forEach((e, i) => { const v = (e.bounds[3] - e.bounds[0]) * (e.bounds[4] - e.bounds[1]) * (e.bounds[5] - e.bounds[2]); if (v > 0 && v < bv) { bv = v; best = i; } });
    a.selectIds([best]);
    return best;
  });
  await page.waitForTimeout(900);
  const hint = await page.evaluate(() => window.__xray.app.status.hintText);
  check('a small element chosen from outside the view gets the quiet hint with the frame key', hint === 'Selected element is small in this view. Press F to frame it.', `#${small}: ${hint}`);
  const camBefore = await page.evaluate(() => window.__xray.app.renderer.camera.position.toArray().join());
  await page.waitForTimeout(600);
  check('the hint does not move the camera', (await page.evaluate(() => window.__xray.app.renderer.camera.position.toArray().join())) === camBefore);
  await page.keyboard.press('f');
  await page.waitForTimeout(600);
  check('the frame key clears the hint', (await page.evaluate(() => window.__xray.app.status.hintText)) === '');
  await page.evaluate(() => { const a = window.__xray.app; a.selectIds(a.controller.model.elements.map((_, i) => i).slice(0, 26)); });
  await page.waitForTimeout(800);
  check('a selection that fills the view gets no hint', (await page.evaluate(() => window.__xray.app.status.hintText)) === '');
  await page.evaluate(() => window.__xray.app.clearSelection());

  // the search bar finds the setting
  await page.keyboard.press('/');
  await page.locator('.ab-input').fill('');
  await page.keyboard.type('show all tools');
  await page.waitForTimeout(500);
  const rows = await page.evaluate(() => [...document.querySelectorAll('.ab-opt')].map((o) => o.textContent));
  check('the search bar has a row "Show all tools"', rows.some((r) => /Show all tools/.test(r)), JSON.stringify(rows.slice(0, 4)));
  await page.keyboard.press('Escape');

  // ui.showAllTools gives today's layout back
  await setAll(page, true);
  await page.waitForTimeout(800);
  const rail17 = await railIds(page);
  check('ui.showAllTools: the strip has all 17 tools and no More button', rail17.length === 17 && (await page.locator('[data-role=more-tools]').count()) === 0, String(rail17.length));
  check('ui.showAllTools: the right sidebar shows 5 tabs and no menu', JSON.stringify(await tabsShown(page)) === '["properties","classification","parameters","script","4d"]' && !(await page.locator('#dock [data-role=tab-menu]').isVisible()));
  const invAll = await inventory(page);
  console.log('visible controls with ui.showAllTools:', JSON.stringify(invAll));
  check('ui.showAllTools: 19 gizmo controls, the full section strip and the arrows', invAll.gizmo === 19, String(invAll.gizmo));
  check('ui.showAllTools: the status bar shows x-ray, the counters and the frame time again', /x-ray on\s+F \d+ · H \d+ · N \d+ · far \d+/.test(await page.evaluate(() => document.getElementById('xray-overlay').innerText.replace(/\s+/g, ' '))));
  check('ui.showAllTools: the setting reads back through the settings API', (await page.evaluate(async () => (await import('/src/settings/registry.ts')).settingsRegistry.get('ui.showAllTools') !== undefined)) === true);
  await setAll(page, false);
  await page.waitForTimeout(800);
  check('and off again gives the short path back', JSON.stringify(await railIds(page)) === JSON.stringify(MAIN) && (await secVisible()) === 0);
  await context.close();

  // ---------------------------------------------------------------- phone
  const ph = await openPage({ width: 390, height: 844 }, 'phone');
  const pinv = await inventory(ph.page);
  console.log('phone visible controls:', JSON.stringify(pinv));
  check('phone: the strip has 6 tools and More', pinv.rail === 7 && JSON.stringify(await railIds(ph.page)) === JSON.stringify(MAIN), JSON.stringify(pinv));
  await openMore(ph.page);
  const pp = await ph.page.evaluate(() => { const r = document.querySelector('[data-role=more-pop]').getBoundingClientRect(); const rows = document.querySelectorAll('.xt-more-row').length; return { l: r.left, t: r.top, b: r.bottom, r: r.right, vw: innerWidth, vh: innerHeight, rows, sx: document.documentElement.scrollWidth }; });
  check('phone: the More list shows all 11 rows inside the screen', pp.rows === 11 && pp.l >= 0 && pp.r <= pp.vw && pp.t >= 0 && pp.b <= pp.vh, JSON.stringify(pp));
  check('phone: no sideways scroll', pp.sx <= pp.vw, JSON.stringify(pp));
  await ph.page.locator('[data-more-tool=clearance]').click();
  await ph.page.waitForTimeout(400);
  check('phone: a tool from More opens its drawer and shows on the strip', (await ph.page.locator('.xt-drawer:not(.hidden)').count()) === 1 && (await railIds(ph.page)).includes('clearance'));
  await ph.page.keyboard.press('Escape');
  await ph.page.waitForTimeout(500);
  // the right sheet
  await ph.page.evaluate(() => window.__xrayRightSidebar.open('properties'));
  await ph.page.waitForTimeout(400);
  check('phone: the sheet has Properties and 4D and the tab menu', JSON.stringify(await tabsShown(ph.page)) === '["properties","4d"]' && (await ph.page.locator('#dock [data-role=tab-menu]').isVisible()));
  await ph.page.locator('#dock [data-role=tab-menu]').click();
  const menuR = await ph.page.evaluate(() => { const r = document.querySelector('[data-role=tab-menu-list]').getBoundingClientRect(); return { l: r.left, r: r.right, vw: innerWidth }; });
  check('phone: the tab menu lies inside the screen', menuR.l >= 0 && menuR.r <= menuR.vw, JSON.stringify(menuR));
  await ph.page.keyboard.press('Escape');
  await ph.context.close();

  const real = errors.filter((e) => !/favicon|No available adapters|GL Driver Message/i.test(e));
  console.log('console errors/warnings:', real.length ? '\n' + real.join('\n') : 'none');
  check('no console errors', real.length === 0, real.slice(0, 2).join(' | '));
  if (checks.some((c) => !c.ok)) exitCode = 1;
} catch (e) {
  console.error(e);
  exitCode = 1;
} finally {
  if (browser) await browser.close();
  vite.kill('SIGTERM');
}
console.log(`${checks.filter((c) => c.ok).length}/${checks.length} checks passed`);
process.exit(exitCode);
