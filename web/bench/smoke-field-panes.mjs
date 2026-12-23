// The panes of the field page and of the viewer, and "Priority 1 first": the sidebars of the viewer drag, keep their width and fold; the field export
// makes the priority 1 issues the tasks (Do now) and the others If time; on the page the list, the issue column and the 3D pane are resized with the
// dividers, the side columns fold, the sizes are kept, and a phone sets the height of the card and the list with the grip.
// Run: SMOKE_PORT=5823 node bench/smoke-field-panes.mjs
import { spawn } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, statSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5823);
const shots = process.env.FPANES_SHOTS ?? join(tmpdir(), 'xray-fp-shots');
mkdirSync(shots, { recursive: true });
const tmp = mkdtempSync(join(tmpdir(), 'xray-fp-smoke-'));
function loadPlaywright() {
  for (const c of [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright', 'playwright']) {
    if (!c) continue;
    try { return createRequire(import.meta.url)(c); } catch { /* next */ }
  }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium, devices } = loadPlaywright();
const vite = spawn(resolve(root, 'node_modules/.bin/vite'), ['--config', 'bench/vite.smoke.config.mjs', '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
let viteLog = '';
vite.stdout.on('data', (d) => (viteLog += d));
vite.stderr.on('data', (d) => (viteLog += d));
async function waitForServer() {
  for (let i = 0; i < 150; i++) { try { const r = await fetch(`http://127.0.0.1:${port}/`); if (r.ok) return; } catch { /* retry */ } await new Promise((r) => setTimeout(r, 200)); }
  throw new Error('vite did not start:\n' + viteLog);
}
let failed = 0;
const check = (name, ok, detail = '') => { console.log(`${ok ? 'ok  ' : 'FAIL'} ${name}${detail ? ` -- ${detail}` : ''}`); if (!ok) failed++; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const SW = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-gl=angle'];


const drag = async (p, sel, dx, dy = 0) => {
  const r = await p.locator(sel).boundingBox();
  const x = r.x + r.width / 2, y = r.y + Math.min(18, r.height / 2);
  await p.mouse.move(x, y); await p.mouse.down();
  await p.mouse.move(x + dx / 2, y + dy / 2, { steps: 4 }); await sleep(300);
  await p.mouse.move(x + dx, y + dy, { steps: 4 }); await p.mouse.up(); await sleep(350);
};
const widthOf = (p, id) => p.evaluate((i) => Math.round(document.getElementById(i).getBoundingClientRect().width), id);
const near = (a, b, t = 3) => Math.abs(a - b) <= t;
let browser;
try {
  await waitForServer();
  browser = await chromium.launch({ args: SW });
  // ---- the viewer: the sidebars, then the export
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 }, acceptDownloads: true });
  const page = await ctx.newPage(); page.setDefaultTimeout(120000);
  const errs = [];
  page.on('pageerror', (e) => errs.push(e.message));
  const ready = () => page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 120000 });
  await page.goto(`http://127.0.0.1:${port}/?model=fzk-haus`); await ready();
  const l0 = await widthOf(page, 'sidebar'), r0 = await widthOf(page, 'dock'), c0 = await widthOf(page, 'stage');
  await drag(page, '#sidebar > .sb-grip', 90);
  await drag(page, '#dock > .sb-grip', -110);
  const l1 = await widthOf(page, 'sidebar'), r1 = await widthOf(page, 'dock'), c1 = await widthOf(page, 'stage');
  check('viewer: both sidebars are dragged wider and the view gives way', near(l1, l0 + 90) && near(r1, r0 + 110) && near(c1, c0 - 200, 5), JSON.stringify({ l0, l1, r0, r1, c0, c1 }));
  await page.click('#sidebar .sb-toggle'); await sleep(350);
  const folded = await widthOf(page, 'sidebar');
  await page.click('#sidebar .sb-toggle'); await sleep(350);
  check('viewer: a dragged sidebar still folds to its rail and comes back at its width', folded < 40 && near(await widthOf(page, 'sidebar'), l1), String(folded));
  await page.reload(); await ready();
  check('viewer: the widths are kept after a reload', near(await widthOf(page, 'sidebar'), l1) && near(await widthOf(page, 'dock'), r1));
  await page.locator('#sidebar > .sb-grip').dblclick(); await sleep(350);
  check('viewer: a double click gives the usual width back', near(await widthOf(page, 'sidebar'), l0));

  await page.evaluate(async () => { for (let i = 0; i < 120; i++) { await window.__xrayMap.setManual({ lat: 49.10043, lon: 8.43654, rotation: 20 }, true); if (window.__xrayMap.georef()) return; await new Promise((r) => setTimeout(r, 250)); } });
  await page.evaluate(() => {
    const m = window.__xray.app.controller.model;
    const els = m.elements.filter((e) => /IfcWall|IfcWindow|IfcDoor/.test(e.ifcClass));
    for (const [k, priority] of ['Low', '1 - Immediate', 'High', 'Critical'].entries()) {
      const e = els[Math.floor((k / 4) * els.length)], b = e.bounds;
      window.__xrayBcf.createTopic({ title: `Item ${k + 1}`, type: 'Punch', priority, status: 'Open', snapshot: false, viewpoint: false, pin: [(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2], pinElement: e.globalId });
    }
  });
  await page.evaluate(() => window.__xrayIssues.open('issues'));
  await page.waitForSelector('.tr.k-issue');
  await page.click('[data-act=fi-export-field-btn]');
  await page.waitForSelector('[data-fx=dialog]');
  await page.selectOption('[data-fx=which]', 'filter');
  check('dialog: "Priority 1 first" is on, under More options, and the first screen says so', (await page.evaluate(() => { const i = document.querySelector('[data-fx=more] [data-fx=priority-first]'); return !!i && i.checked && !i.disabled; })) && /2 priority 1 first, the other 2 if time/.test(await page.textContent('[data-fx=notes]')));
  const dl = page.waitForEvent('download', { timeout: 240000 });
  await page.click('[data-fx=export]');
  const file = join(tmp, 'page.html');
  await (await dl).saveAs(file);
  check('viewer: no page error', errs.length === 0, errs.slice(0, 2).join(' | '));
  await ctx.close();

  const openPage = async (o) => {
    const c = await browser.newContext(o);
    const p = await c.newPage(); p.setDefaultTimeout(20000);
    p.errs = [];
    p.on('pageerror', (e) => p.errs.push(e.message)); p.on('console', (m) => { if (m.type() === 'error') p.errs.push(m.text()); });
    await p.goto(`file://${file}`); await p.waitForFunction('window.XO !== undefined'); await sleep(400);
    return p;
  };
  // ---- a desktop
  {
    const p = await openPage({ viewport: { width: 1400, height: 900 } });
    const rows = await p.evaluate(() => [...document.querySelectorAll('#xo-table tbody tr')].map((r) => { const h = getComputedStyle(r, '::before').content; return [r.classList.contains('xo-task') ? 'task' : 'opp', h === 'none' ? '' : h.replace(/"/g, ''), r.cells[3].textContent]; }));
    check('page: the priority 1 issues are first under Do now, the others once under If time', rows.map((r) => r[0]).join() === 'task,task,opp,opp' && rows.map((r) => r[1]).join() === 'Do now,,If time,' && rows.slice(2).map((r) => r[2]).join() === 'High,Low', JSON.stringify(rows));
    const role = async (i) => { await p.evaluate((k) => window.XO.select(Number(document.querySelectorAll('#xo-table tbody tr')[k].dataset.n)), i); await sleep(150); return p.textContent('#xf-sh-role'); };
    const a = await role(0), b = await role(2);
    check('page: the card says Do now, or If time with the stop and the walk, no times', a === 'Do now' && /^If time \u00b7 Stop 1 \u00b7 <?\d+ m$/.test(b), `${a} / ${b}`);
    await p.screenshot({ path: join(shots, '1-desktop.png') });
    const w = async () => ({ list: await widthOf(p, 'xf-list'), stage: await widthOf(p, 'xf-stage'), card: await widthOf(p, 'xf-sheet') });
    const s0 = await w();
    await drag(p, '#xf-dv-l .xf-dvs', 110); await drag(p, '#xf-dv-r .xf-dvs', 90);
    const s1 = await w();
    check('page: the dividers resize the list and the issue column', near(s1.list, s0.list + 110) && near(s1.card, s0.card - 90) && near(s1.stage, s0.stage - 20), JSON.stringify([s0, s1]));
    const plan0 = await widthOf(p, 'xo-c-plan');
    await drag(p, '#xo-dv1', 80);
    check('page: the divider between the plan and the 3D picture works', near(await widthOf(p, 'xo-c-plan'), plan0 + 80, 6));
    await p.focus('#xf-dv-l .xf-dvs'); await p.keyboard.press('ArrowRight'); await sleep(100);
    check('page: the arrow keys move a divider', near(await widthOf(p, 'xf-list'), s1.list + 16));
    await p.click('#xf-dvb-l'); await p.click('#xf-dvb-r'); await sleep(300);
    const s2 = await w();
    check('page: the chevrons fold both columns and the middle takes the room', s2.list === 0 && s2.card === 0 && s2.stage > 1300 && (await p.getAttribute('#xf-dvb-l', 'aria-expanded')) === 'false', JSON.stringify(s2));
    await p.reload(); await p.waitForFunction('window.XO !== undefined'); await sleep(400);
    check('page: folded columns stay folded after a reload', (await w()).list === 0);
    await p.click('#xf-dvb-l'); await p.click('#xf-dvb-r'); await sleep(300);
    const s3 = await w();
    check('page: they come back at the width they had', near(s3.list, s1.list + 16) && near(s3.card, s1.card), JSON.stringify(s3));
    await drag(p, '#xf-dv-l .xf-dvs', -500);
    check('page: a column dragged shut folds', (await w()).list === 0);
    await p.setViewportSize({ width: 960, height: 700 }); await sleep(300);
    check('page: a narrower window keeps room for the plan and does not scroll sideways', (await w()).stage >= 250 && (await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)));
    check('page: no console error (desktop)', p.errs.length === 0, p.errs.slice(0, 2).join(' | '));
    await p.context().close();
  }
  // ---- a phone held up, then on its side
  {
    const p = await openPage({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
    const h = (id) => p.evaluate((i) => Math.round(document.getElementById(i).getBoundingClientRect().height), id);
    const l = await h('xf-list');
    await drag(p, '#xf-lgrab', 0, -160);
    check('phone: the grip sets the height of the list, and the plan ends where it begins', near(await h('xf-list'), l + 160, 5) && near((await h('xf-stage')) + (await h('xf-list')), 804, 4), `${l} -> ${await h('xf-list')}`);
    await p.evaluate(() => window.XO.select(window.XO.pins[0].n)); await sleep(300);
    const c = await h('xf-sheet');
    await drag(p, '#xf-grab', 0, -140);
    check('phone: the grip sets the height of the card', near(await h('xf-sheet'), c + 140, 5));
    await p.screenshot({ path: join(shots, '2-phone.png') });
    await drag(p, '#xf-grab', 0, 600);
    const strip = await h('xf-sheet');
    await p.locator('#xf-grab').click(); await sleep(250);
    check('phone: dragged down it is a strip, and a tap brings the height back', strip <= 60 && near(await h('xf-sheet'), c + 140, 5), `${strip} -> ${await h('xf-sheet')}`);
    await p.setViewportSize({ width: 844, height: 390 }); await sleep(400);
    const w0 = await widthOf(p, 'xf-sheet');
    await drag(p, '#xf-dv-r .xf-dvs', 60);
    const w1 = await widthOf(p, 'xf-sheet');
    await p.locator('#xf-dvb-r').click(); await sleep(300);
    check('phone on its side: the divider resizes and folds the issue column', near(w1, w0 - 60, 4) && (await widthOf(p, 'xf-sheet')) === 0 && near(await widthOf(p, 'xf-stage'), 844), `${w0} -> ${w1}`);
    check('phone: no console error', p.errs.length === 0, p.errs.slice(0, 2).join(' | '));
    await p.context().close();
  }
} catch (e) {
  console.log('CRASH', e.stack || e); failed++;
} finally {
  try { await browser?.close(); } catch { /* closed */ }
  vite.kill();
}
console.log(failed ? `\n${failed} check(s) FAILED` : '\nall checks passed');
process.exit(failed ? 1 : 0);
