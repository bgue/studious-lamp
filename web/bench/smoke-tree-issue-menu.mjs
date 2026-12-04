// Headless smoke test for the element context menu of the model tree (and the 3D view): right-click a row, New issue > Inspection makes an
// issue anchored to that GlobalId with the element's level; Shift+F10 and the arrow keys do the same; a storey row offers the bulk create;
// Issues on this element filters the list; a right-drag in the 3D view pans without a menu; a long press on a phone viewport opens it.
// Screenshots go to SMOKE_SHOTS (default ./bench-shots-menu). Usage: SMOKE_PORT=5926 node bench/smoke-tree-issue-menu.mjs
import { spawn } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5926);
const shots = resolve(process.env.SMOKE_SHOTS ?? '/tmp/xray-menu-shots');
mkdirSync(shots, { recursive: true });

function loadPlaywright() {
  const candidates = [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright'].filter(Boolean);
  for (const c of candidates) {
    try { return createRequire(import.meta.url)(c); } catch { /* try next */ }
  }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium } = loadPlaywright();

const vite = spawn(resolve(root, 'node_modules/.bin/vite'), ['--host', '127.0.0.1', '--port', String(port), '--strictPort'], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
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
try {
  await waitForServer();
  browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const errors = [];
  const open = async (viewport, extra = {}) => {
    const ctx = await browser.newContext({ viewport, ...extra });
    const page = await ctx.newPage();
    page.on('console', (m) => { if (m.type() === 'error') errors.push(`[${m.type()}] ${m.text()}`); });
    page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));
    await page.goto(`http://127.0.0.1:${port}/?model=fzk-haus`);
    await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000, polling: 500 });
    const err = await page.evaluate('window.__xrayError');
    if (err) { errors.push(`[app] ${err}`); exitCode = 1; }
    await page.locator('.tr.k-storey').first().waitFor({ state: 'attached', timeout: 20000 });
    await page.waitForFunction('!!window.__xrayField', null, { timeout: 20000 });
    return { page, ctx };
  };
  const settle = (page) => page.waitForTimeout(500);
  /** The Issues tab replaces the Model pane of the sidebar; go back to the tree. */
  const toModel = async (page) => { await page.locator('.sb-tab', { hasText: 'Model' }).click(); await page.waitForTimeout(400); };
  /** Pick a door with bounds and a storey; reveal it in the tree; return its facts. */
  const pickDoor = (page, skip = 0) => page.evaluate((skipN) => {
    const a = window.__xray.app;
    const m = a.controller.model;
    const doors = m.elements.filter((e) => e.ifcClass === 'IfcDoor' && e.bounds && e.storey !== null && e.storey !== undefined && m.storeys.some((s) => s.id === e.storey));
    const e = doors[skipN];
    a.selectIds([e.id]);
    return { id: e.id, gid: e.globalId, name: e.name, storey: m.storeys.find((s) => s.id === e.storey).name };
  }, skip);
  const rowFor = (page, name) => page.locator('.tr.k-element', { hasText: name }).first();
  const issueOn = (page, gid, type) => page.evaluate(([g, t]) => {
    const topics = window.__xrayField.host.topics();
    return topics.filter((x) => x.pin?.elementGuid === g && x.topicType === t).map((x) => ({ guid: x.guid, title: x.title, level: x.field?.level?.name, pin: x.pin.position, loc: !!x.field?.location }));
  }, [gid, type]);
  const menuActs = (page) => page.evaluate(() => [...document.querySelectorAll('.xm-menu:not(.xm-sub) > button')].map((b) => b.dataset.act + (b.disabled ? ':disabled' : '')));

  // ------------------------------------------------------------------ desktop: right-click
  let { page } = await open({ width: 1600, height: 900 });
  const door = await pickDoor(page, 0);
  await settle(page);
  const row = rowFor(page, door.name);
  await row.waitFor({ state: 'visible', timeout: 10000 });
  await page.evaluate(() => window.__xray.app.clearSelection());
  await settle(page);
  await row.click({ button: 'right' });
  await page.locator('.xm-menu').first().waitFor({ state: 'visible', timeout: 5000 });
  let acts = await menuActs(page);
  check('right-click opens the menu', acts.length > 0, acts.join(' '));
  check('the menu has role menu and an accessible name', await page.evaluate(() => { const m = document.querySelector('.xm-menu'); return m.getAttribute('role') === 'menu' && !!m.getAttribute('aria-label'); }));
  check('the right-clicked row became the selection', (await page.evaluate(() => window.__xray.app.selection.length)) === 1);
  check('element items are there, Issues on this element is disabled at 0', ['new-form', 'sub:New issue', 'issues-on:disabled', 'select', 'frame', 'isolate', 'hide', 'copy-gid'].every((a) => acts.includes(a)), acts.join(' '));
  check('the heading names the element', (await page.locator('.xm-menu .xm-head').first().textContent()).includes(door.name));
  await page.locator('.xm-menu [data-act="sub:New issue"]').click();
  await page.locator('.xm-sub').waitFor({ state: 'visible', timeout: 3000 });
  const subActs = await page.evaluate(() => [...document.querySelectorAll('.xm-sub > button')].map((b) => b.dataset.act));
  check('the New issue submenu lists the four types', ['RFI', 'Punch', 'Inspection', 'Work order'].every((t) => subActs.includes(`new-type:${t}`)), subActs.join(' '));
  await page.screenshot({ path: `${shots}/ctx-desktop-tree-menu.png` });
  await page.locator('.xm-sub [data-act="new-type:Inspection"]').click();
  await page.waitForFunction(() => window.__xrayIssues?.detail?.kind === 'issue', null, { timeout: 8000 }).catch(() => {});
  let made = await issueOn(page, door.gid, 'Inspection');
  check('an Inspection issue exists anchored to that GlobalId', made.length === 1, JSON.stringify(made));
  check('its level is the element storey', made[0]?.level === door.storey, `${made[0]?.level} vs ${door.storey}`);
  check('its title follows {type}: {tag}', /^Inspection: /.test(made[0]?.title ?? ''), made[0]?.title);
  check('the new issue detail opens', (await page.evaluate(() => window.__xrayIssues.detail?.id)) === made[0]?.guid);
  check('the menu closed', (await page.locator('.xm-menu').count()) === 0);

  // Issues on this element (1)
  await toModel(page);
  await row.click({ button: 'right' });
  await page.locator('.xm-menu').first().waitFor({ state: 'visible', timeout: 5000 });
  acts = await menuActs(page);
  check('Issues on this element is enabled with one issue', acts.includes('issues-on') && !acts.includes('issues-on:disabled'), acts.join(' '));
  check('its label carries the count', (await page.locator('.xm-menu [data-act="issues-on"]').textContent()) === 'Issues on this element (1)');
  await page.locator('.xm-menu [data-act="issues-on"]').click();
  await settle(page);
  const vis = await page.evaluate(() => ({ visible: window.__xrayField.visible(), text: window.__xrayField.filterText, pins: window.__xrayField.pinsShown() }));
  check('the Issues list is filtered to the issue on it', vis.visible.length === 1 && vis.visible[0] === made[0].guid, vis.text);
  check('the pins are filtered too', vis.pins.length === 1);
  await page.evaluate(() => window.__xrayField.clearFilter());

  // ------------------------------------------------------------------ keyboard: Shift+F10, arrows, Escape returns focus
  await toModel(page);
  const door2 = await pickDoor(page, 1);
  await settle(page);
  await page.evaluate(() => window.__xray.app.clearSelection());
  await rowFor(page, door2.name).click();
  await page.waitForFunction((n) => document.querySelector('.tr.k-element.act .lbl')?.textContent === n, door2.name, { timeout: 5000 }).catch(() => {});
  await page.locator('.tv-scroll[aria-label="Model tree"]').focus();
  await page.keyboard.press('Shift+F10');
  await page.locator('.xm-menu').first().waitFor({ state: 'visible', timeout: 5000 });
  check('Shift+F10 opens the menu on the focused row', (await page.locator('.xm-menu .xm-head').first().textContent()).includes(door2.name));
  check('focus moved into the menu', await page.evaluate(() => !!document.activeElement?.closest('.xm-menu')));
  await page.keyboard.press('Escape');
  check('Escape closes the menu', (await page.locator('.xm-menu').count()) === 0);
  check('focus returns to the tree', await page.evaluate(() => document.activeElement?.classList.contains('tv-scroll')));
  await page.keyboard.press('ContextMenu');
  await page.locator('.xm-menu').first().waitFor({ state: 'visible', timeout: 5000 });
  check('the ContextMenu key opens it too', true);
  await page.keyboard.press('ArrowDown'); // New issue
  await page.keyboard.press('ArrowRight'); // opens the submenu
  check('ArrowRight opens the submenu and moves into it', await page.evaluate(() => !!document.activeElement?.closest('.xm-sub')));
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('ArrowDown'); // RFI, Punch, Inspection
  const focused = await page.evaluate(() => document.activeElement?.dataset?.act);
  check('arrows move inside the submenu', focused === 'new-type:Inspection', String(focused));
  await page.keyboard.press('Enter');
  await page.waitForFunction((g) => window.__xrayField.host.topics().some((t) => t.pin?.elementGuid === g && t.topicType === 'Inspection'), door2.gid, { timeout: 8000 }).catch(() => {});
  made = await issueOn(page, door2.gid, 'Inspection');
  check('keyboard: the Inspection issue exists anchored to that GlobalId', made.length === 1 && made[0].level === door2.storey, JSON.stringify(made));

  await toModel(page);
  // "New issue on this element..." opens the quick form prefilled, anchored to the selection
  await page.locator('.tv-scroll[aria-label="Model tree"]').focus();
  await page.locator('.tv-scroll[aria-label="Model tree"]').focus();
  await rowFor(page, door2.name).click({ button: 'right' });
  await page.locator('.xm-menu [data-act="new-form"]').click();
  await page.locator('[data-form="quick"]').waitFor({ state: 'visible', timeout: 5000 });
  const form = await page.evaluate(() => ({ title: document.querySelector('[data-field="fi-title"]')?.value, place: document.querySelector('[data-field="fi-place"]')?.value, type: document.querySelector('[data-field="fi-type"]')?.value }));
  check('the quick form is prefilled with the template title and the element', /^Inspection: /.test(form.title) && form.place === 'selection' && form.type === 'Inspection', JSON.stringify(form));
  await page.locator('[data-act="quick-go"]').click();
  await settle(page);
  check('creating from the form anchors to the element', (await issueOn(page, door2.gid, 'Inspection')).length === 2);

  // ------------------------------------------------------------------ a group row: bulk
  await toModel(page);
  await page.evaluate(() => window.__xray.app.clearSelection());
  await settle(page);
  await page.locator('.tr.k-storey').first().click({ button: 'right' });
  await page.locator('.xm-menu').first().waitFor({ state: 'visible', timeout: 5000 });
  acts = await menuActs(page);
  const eachLabel = await page.locator('.xm-menu [data-act="new-each"]').textContent();
  check('a storey row offers New issue on each of N elements', /^New issue on each of \d+ elements/.test(eachLabel ?? ''), eachLabel);
  check('and Issues in this group', acts.some((a) => a.startsWith('issues-on')), acts.join(' '));
  await page.locator('.xm-menu [data-act="new-each"]').click();
  await page.locator('[data-form="bulk"]').waitFor({ state: 'visible', timeout: 5000 });
  const bulkN = await page.locator('[data-bulk-count]').getAttribute('data-bulk-count');
  check('the bulk form opens with its count and confirm', Number(bulkN) > 1, `count ${bulkN}`);
  await page.evaluate(() => window.__xray.app.clearSelection());

  // ------------------------------------------------------------------ 3D view: right-click without a drag
  const door3 = await pickDoor(page, 2);
  await page.waitForFunction(() => !window.__cinematic?.flying, null, { timeout: 15000 }).catch(() => {});
  await page.waitForTimeout(1500);
  const sp = await page.evaluate((id) => {
    const a = window.__xray.app;
    const b = a.controller.model.elements[id].bounds;
    const p = a.renderer.camera.position.clone().set((b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2).project(a.renderer.camera);
    const r = a.canvas.getBoundingClientRect();
    return { x: r.left + ((p.x + 1) / 2) * r.width, y: r.top + ((1 - p.y) / 2) * r.height };
  }, door3.id);
  await page.mouse.click(sp.x, sp.y, { button: 'right' });
  const opened3d = await page.locator('.xm-menu').first().waitFor({ state: 'visible', timeout: 3000 }).then(() => true, () => false);
  check('right-click on an element in the 3D view opens the menu', opened3d);
  if (opened3d) {
    check('3D menu has the issue items', (await menuActs(page)).includes('new-form'));
    await page.keyboard.press('Escape');
  }
  // the menu above must be gone before the drag, or a slow close reads as a menu opened by the drag
  await page.locator('.xm-menu').first().waitFor({ state: 'detached', timeout: 3000 }).catch(() => {});
  await page.mouse.move(sp.x, sp.y);
  await page.mouse.down({ button: 'right' });
  await page.mouse.move(sp.x + 60, sp.y + 30, { steps: 6 });
  await page.mouse.up({ button: 'right' });
  await page.waitForTimeout(300);
  check('a right-drag (pan) opens no menu', (await page.locator('.xm-menu').count()) === 0);
  await page.close();

  // ------------------------------------------------------------------ phone: long press in the tree
  const phone = await open({ width: 390, height: 844 }, { hasTouch: true, isMobile: true, deviceScaleFactor: 2 });
  page = phone.page;
  await page.evaluate(() => { document.body.classList.remove('sb-collapsed'); });
  const cdp = await phone.ctx.newCDPSession(page);
  const dr = await pickDoor(page, 0);
  await page.waitForTimeout(800);
  const needExpand = (await page.locator('.tr.k-element', { hasText: dr.name }).count()) === 0;
  if (needExpand) await page.keyboard.press('[');
  await page.evaluate(() => window.__xray.app.clearSelection());
  await page.waitForTimeout(600);
  const prow = rowFor(page, dr.name);
  await prow.waitFor({ state: 'visible', timeout: 10000 });
  const box = await prow.boundingBox();
  const tx = box.x + 60;
  const ty = box.y + box.height / 2;
  const touch = (type, pts) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: pts });
  // a short tap does not open the menu
  await touch('touchStart', [{ x: tx, y: ty }]);
  await page.waitForTimeout(120);
  await touch('touchEnd', []);
  await page.waitForTimeout(700);
  check('phone: a short tap opens no menu', (await page.locator('.xm-menu').count()) === 0);
  await page.evaluate(() => window.__xray.app.clearSelection());
  await page.waitForTimeout(400);
  await touch('touchStart', [{ x: tx, y: ty }]);
  await page.waitForTimeout(700);
  await touch('touchEnd', []);
  const pm = await page.locator('.xm-menu').first().waitFor({ state: 'visible', timeout: 3000 }).then(() => true, () => false);
  check('phone: a long press opens the menu', pm);
  if (pm) {
    const geo = await page.evaluate(() => { const r = document.querySelector('.xm-menu').getBoundingClientRect(); const bs = [...document.querySelectorAll('.xm-menu button')]; return { l: r.left, r: r.right, t: r.top, b: r.bottom, vw: innerWidth, vh: innerHeight, minH: Math.min(...bs.map((b) => b.getBoundingClientRect().height)) }; });
    check('phone: the menu fits the screen with finger-sized items', geo.l >= 0 && geo.r <= geo.vw && geo.t >= 0 && geo.b <= geo.vh && geo.minH >= 30, JSON.stringify(geo));
    check('phone: the pressed row is the selection', (await page.evaluate(() => window.__xray.app.selection.length)) === 1);
    await page.locator('.xm-menu [data-act="sub:New issue"]').tap();
    await page.locator('.xm-sub').waitFor({ state: 'visible', timeout: 3000 });
    await page.screenshot({ path: `${shots}/ctx-phone-longpress-menu.png` });
    await page.locator('.xm-sub [data-act="new-type:Inspection"]').tap();
    await page.waitForFunction((g) => window.__xrayField.host.topics().some((t) => t.pin?.elementGuid === g && t.topicType === 'Inspection'), dr.gid, { timeout: 8000 }).catch(() => {});
    const pmade = await issueOn(page, dr.gid, 'Inspection');
    check('phone: New issue > Inspection makes the anchored issue', pmade.length === 1 && pmade[0].level === dr.storey, JSON.stringify(pmade));
  }
  await page.close();

  console.log('console errors:', errors.length ? '\n' + errors.join('\n') : 'none');
  if (errors.length) exitCode = 1;
  if (checks.some((c) => !c.ok)) exitCode = 1;
  console.log(`${checks.filter((c) => c.ok).length}/${checks.length} checks passed`);
} catch (e) {
  console.error(e);
  exitCode = 1;
} finally {
  if (browser) await browser.close();
  vite.kill('SIGTERM');
}
process.exit(exitCode);
