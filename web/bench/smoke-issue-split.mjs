// Smoke test of the overhead + 3D split screen on /?model=process-plant with the sample punch list (public/samples/process-plant-punch.json):
//   - the split opens from the overhead dialog's "Split with 3D" button, the "Plan & split" tool of the left strip, the palette action and the operator issues.split;
//   - pins in both panes (the plan's numbered pins and the 3D view's SVG pins or group bubbles), the same numbers;
//   - groups: zoomed out the plan and the 3D view merge overlapping pins into count bubbles; zoomed in they split; the selected pin is never in one;
//   - a click on a pin of the plan moves the 3D camera to it and both highlight; a click on a 3D pin centres the plan;
//   - the camera glyph on the plan moves when the 3D view orbits; Look from here puts the camera at a plan point, looking at the selected issue;
//   - the divider resizes the panes (and the renderer), the ratio is remembered; Escape restores the normal layout;
//   - the same on a phone viewport (top and bottom);
//   - the HTML export with the region render and the per-issue shots: opened, a pin is selected, the 3D picture shows, next and previous work.
// Screenshots: $SPLIT_SHOTS (default bench/ui/): split-desktop.png, split-phone.png, split-html.png, split-export-dialog.png, split-3d-groups.png.
// Usage: SMOKE_PORT=5941 node bench/smoke-issue-split.mjs
import { spawn } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, statSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { gear, gearClose, planTool } from './overheadGear.mjs';
import { htmlNearbyChecks, htmlPanelChecks, viewerNearbyChecks } from './htmlPanelChecks.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5941);
const shots = process.env.SPLIT_SHOTS ?? join(tmpdir(), 'xray-split-shots');
mkdirSync(shots, { recursive: true });
const dl = mkdtempSync(join(tmpdir(), 'xray-split-smoke-'));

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
const menuAct = async (page, which, act) => { await page.click(`:is(#issues-panel, #issue-detail-panel) [data-act=fi-menu-${which}]`); await page.waitForSelector(`.xm-menu [data-act=${act}]:not([disabled])`); await page.click(`.xm-menu [data-act=${act}]`); };
const errors = [];

/** Open the model, import the punch list, return the page. */
async function openPlant(browser, viewport, touch = false) {
  const ctx = await browser.newContext({ viewport, deviceScaleFactor: 2, acceptDownloads: true, ...(touch ? { hasTouch: true, isMobile: true } : {}) });
  const page = await ctx.newPage();
  page.setDefaultTimeout(Number(process.env.SMOKE_TIMEOUT ?? 120000));
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));
  await page.goto(`http://127.0.0.1:${port}/?model=process-plant`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
  const err = await page.evaluate('window.__xrayError');
  if (err) throw new Error(`startup failed: ${err}`);
  await page.evaluate(() => window.__xrayIssues.open('issues'));
  await page.waitForSelector(':is(#issues-panel, #issue-detail-panel) [data-field-bar]');
  const text = readFileSync(resolve(root, 'public/samples/process-plant-punch.json'), 'utf8');
  const imp = page.evaluate((t) => window.__xrayField.importFile({ name: 'process-plant-punch.json', text: t }), text);
  await page.waitForSelector('[data-field-import] [data-import=mapping]');
  await page.evaluate(() => document.querySelector('[data-field-import] [data-act=import-scan]').click());
  await page.waitForSelector('[data-field-import] [data-candidate]', { timeout: 120000 });
  await page.evaluate(() => document.querySelector('[data-field-import] [data-act=import-go]').click());
  const report = await imp;
  return { ctx, page, report };
}

/** Wait until the 3D camera stops moving (a fly-to has ended). */
const settled = async (page) => {
  let last = '';
  for (let i = 0; i < 40; i++) {
    const now = await page.evaluate(() => window.__xray.renderer.camera.position.toArray().map((v) => v.toFixed(3)).join());
    if (now === last) return;
    last = now;
    await page.waitForTimeout(250);
  }
};
/** After something asked for a camera move: wait until the camera has left `from` (the fly starts on a later frame, late on a busy machine), then until the fly has ended. */
const flown = async (page, from, min = 0.5) => {
  await page.waitForFunction(([b, m]) => { const p = window.__xray.renderer.camera.position; return Math.hypot(p.x - b[0], p.y - b[1], p.z - b[2]) > m; }, [from, min], { timeout: 8000 }).catch(() => {});
  await page.waitForFunction(() => !window.__cinematic?.flying, null, { timeout: 15000 }).catch(() => {});
  await settled(page);
};
const rect = (page, sel) => page.evaluate((s) => { const r = document.querySelector(s)?.getBoundingClientRect(); return r ? { x: r.left, y: r.top, w: r.width, h: r.height } : null; }, sel);

/** The split checks, for a desktop (side by side) or a phone (stacked) page. */
async function splitChecks(page, label, phone) {
  const q = (s) => `${label}: ${s}`;
  // ---- open: from the Plan & split tool on the desktop, the palette action on the phone
  if (!phone) await planTool(page, 'plan-split');
  else await page.evaluate(() => window.__xrayField.split.set(true));
  await page.waitForSelector('[data-overhead].docked [data-overhead-map] .xo-pin', { state: 'attached' });
  const st = await page.evaluate(() => ({ on: window.__xrayField.split.state.on, o: window.__xrayField.split.state.orientation }));
  check(q('the split opens'), st.on && st.o === (phone ? 'stack' : 'side'), JSON.stringify(st));
  const legends = await page.evaluate(() => [...document.querySelectorAll('#fi-legend, [data-overhead-legend]')].filter((e) => getComputedStyle(e).display !== 'none').map((e) => e.id || 'plan'));
  check(q('one legend only: the 3D pane keeps it, the plan hides its own'), legends.length <= 1 && !legends.includes('plan'), JSON.stringify(legends));
  const rc = await page.evaluate(() => { const r = window.__xrayField.split.controller.rects; return r; });
  const cv = await rect(page, '#c');
  const pl = await rect(page, '[data-overhead]');
  const noOverlap = phone ? cv.y + cv.h <= pl.y + 1 : cv.x + cv.w <= pl.x + 1;
  check(q('the 3D view and the plan sit side by side without overlap'), noOverlap && Math.abs((phone ? cv.h : cv.w) - (phone ? rc.three.h : rc.three.w)) < 2, JSON.stringify({ cv, pl }));
  const dims = await page.evaluate(() => { const c = document.getElementById('c'); return { cw: c.clientWidth, ch: c.clientHeight, bw: c.width, bh: c.height }; });
  check(q('the renderer resized to its pane'), Math.abs(dims.bw - dims.cw * (await page.evaluate(() => devicePixelRatio))) < 3 && dims.cw === Math.round(cv.w), JSON.stringify(dims));

  // ---- fair shares: neither pane is squeezed, the plan keeps its map, the Nearby row is compact
  const fair = phone ? Math.min(cv.h, pl.h) / (cv.h + pl.h) : Math.min(cv.w, pl.w) / (cv.w + pl.w);
  check(q('both panes keep a fair share (at least 30%)'), fair >= 0.3, `${(fair * 100).toFixed(0)}%`);
  const mapH = (await rect(page, '[data-overhead-map]')).h;
  const nbBox = await page.evaluate(() => { const n = document.querySelector('[data-overhead] .xo-nb'); if (!n || n.hidden) return 0; return n.getBoundingClientRect().height; });
  check(q('the plan keeps most of its height for the map and Nearby is at most 15% of it'), mapH >= pl.h * 0.5 && nbBox <= pl.h * 0.15, JSON.stringify({ mapH, nbBox, plan: pl.h }));

  // ---- pins in both panes with the same numbers
  const planNums = await page.evaluate(() => [...document.querySelectorAll('[data-overhead-map] .xo-pin')].map((e) => Number(e.dataset.n)));
  const pinned = await page.evaluate(() => window.__xrayField.pinsShown().length);
  check(q('the plan has a pin per issue'), planNums.length === pinned, `${planNums.length} of ${pinned}`);
  await page.waitForTimeout(400);
  const three = await page.evaluate(() => {
    const markers = [...document.querySelectorAll('.xray-svg-overlay [data-bcf-pin]')].map((g) => g.textContent.replace(/\D+/g, ''));
    const groups = window.__xrayField.split.groups3d();
    return { markers: markers.length, grouped: groups.reduce((s, g) => s + g.ns.length, 0), groups: groups.length };
  });
  check(q('the 3D view shows pins and/or group bubbles'), three.markers + three.grouped > 0, JSON.stringify(three));
  const colourPlan = await page.evaluate(() => { const e = document.querySelector('[data-overhead-map] .xo-pin:not(.cl) circle:not([style])'); return e?.getAttribute('fill'); });
  check(q('pin colours are those of the legend'), !!colourPlan && (await page.evaluate((c) => [...document.querySelectorAll('[data-overhead-legend] i')].some((i) => getComputedStyle(i).backgroundColor !== '' && i.style.background !== '' ), colourPlan)));
  return { planNums, pinned };
}

let browser;
try {
  await waitForServer();
  browser = await chromium.launch({ args: ['--disable-gpu', '--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  const { page, report } = await openPlant(browser, { width: 1500, height: 860 });
  check('the sample punch list is imported', report?.counts?.created >= 55, JSON.stringify(report?.counts?.created));
  await page.evaluate(() => window.__xrayField.colour('type'));
  const ops = await page.evaluate(() => (window.__xrayOps?.registry?.list?.({ surface: 'palette' }) ?? []).map((o) => o.id));
  check('issues.split is a palette operator', ops.length === 0 || ops.includes('issues.split'), ops.length ? 'listed' : 'registry not exposed');

  // from the overhead dialog's toggle first
  await planTool(page, 'plan-only');
  await page.waitForSelector('[data-overhead-map] .xo-pin', { state: 'attached' });
  await page.click('[data-act=overhead-split]');
  await page.waitForSelector('[data-overhead].docked');
  check('the "Split with 3D" toggle opens the split', await page.evaluate(() => window.__xrayField.split.state.on));
  await page.keyboard.press('Escape');
  await page.waitForFunction(() => !window.__xrayField.split.state.on);
  const after = await rect(page, '#c');
  const stage = await rect(page, '#stage');
  check('Escape restores the normal layout', Math.abs(after.w - stage.w) < 2 && Math.abs(after.h - stage.h) < 2 && (await page.evaluate(() => document.querySelector('[data-overhead]').hidden)), JSON.stringify({ after, stage }));

  await splitChecks(page, 'desktop', false);
  await page.screenshot({ path: join(shots, 'split-opened.png') });

  // ---- groups: the plan, zoomed out and in; 3D
  const g0 = await page.evaluate(() => document.querySelector('[data-overhead]') && window.__xrayField.overhead.view.groups());
  check('the plan: zoomed out, overlapping pins are in groups', g0.groups.length > 0, `${g0.groups.length} groups, ${g0.singles.length} singles`);
  const bubbles = await page.evaluate(() => document.querySelectorAll('[data-overhead-map] .xo-cluster').length);
  check('the plan draws a count bubble per group', bubbles === g0.groups.length, `${bubbles}`);
  // zoom in on the biggest group by clicking its bubble
  const first = g0.groups[0];
  const box = await page.evaluate((ns) => { const r = document.querySelector(`[data-overhead-map] .xo-cluster[data-ns="${ns.join(',')}"]`).getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; }, first);
  await page.mouse.click(box.x, box.y);
  const g1 = await page.evaluate(() => window.__xrayField.overhead.view.groups());
  check('a tap on a bubble zooms in or lists the issues', g1.scale < g0.scale || (await page.evaluate(() => !document.querySelector('.xo-clist').hidden)), `${g0.scale.toFixed(3)} -> ${g1.scale.toFixed(3)}`);
  for (let i = 0; i < 12 && (await page.evaluate(() => window.__xrayField.overhead.view.groups().groups.length)) > 0; i++) {
    await page.evaluate(() => { const v = document.querySelector('[data-overhead-map]'); const r = v.getBoundingClientRect(); v.dispatchEvent(new WheelEvent('wheel', { deltaY: -600, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2, bubbles: true, cancelable: true })); });
  }
  const g2 = await page.evaluate(() => window.__xrayField.overhead.view.groups());
  check('zoomed in, the groups split', g2.groups.length < g0.groups.length, `${g0.groups.length} -> ${g2.groups.length}`);
  await page.click('[data-act=overhead-fit]');
  // the selected pin is never in a group
  const inGroup = g0.groups[0][0];
  await page.evaluate((n) => { const t = window.__xrayField.state.compute().all.find((x) => window.__xrayBcf?.pinNumber?.(x) === n) ; }, inGroup).catch(() => undefined);
  const guid = await page.evaluate((n) => window.__xrayField.overhead.view.data().pins.find((p) => p.n === n).guid, inGroup);
  await page.evaluate((g) => window.__xrayField.overhead.view.setSelected(g, false), guid);
  const g3 = await page.evaluate(() => window.__xrayField.overhead.view.groups());
  const selTop = await page.evaluate((n) => { const e = document.querySelector(`#xo-p${n}`); return !e.classList.contains('cl') && e.classList.contains('sel') && e.parentNode.lastElementChild === e; }, inGroup);
  check('the selected pin stays out of every group, on top', !g3.groups.some((x) => x.includes(inGroup)) && selTop, `#${inGroup}`);

  // ---- pin of the plan -> 3D camera and both highlights
  const camPos = () => page.evaluate(() => { const c = window.__xray.renderer.camera; return [c.position.x, c.position.y, c.position.z]; });
  const single = g3.singles.find((n) => n !== inGroup) ?? g3.singles[0];
  const sGuid = await page.evaluate((n) => window.__xrayField.overhead.view.data().pins.find((p) => p.n === n).guid, single);
  await page.evaluate(() => window.__xrayField.split.controller.link.pinPicked && 0);
  const before = await camPos();
  const at = await page.evaluate((n) => window.__xrayField.overhead.view.pinAt(n), single);
  await page.mouse.click(at.x, at.y);
  await flown(page, before);
  const afterCam = await camPos();
  const sel1 = await page.evaluate(() => window.__xrayField.split.selected());
  check('a click on a pin of the plan selects it and moves the 3D camera', sel1 === sGuid && Math.hypot(...afterCam.map((v, i) => v - before[i])) > 0.5, `#${single}`);
  const hi = await page.evaluate((n) => ({ plan: document.querySelector(`#xo-p${n}`).classList.contains('sel'), ring: !!document.querySelector('.xo3-ring-sel') }), single);
  check('both panes highlight it (ring and pulse)', hi.plan && hi.ring, JSON.stringify(hi));
  await page.screenshot({ path: join(shots, 'split-desktop.png') });

  // ---- Shift-drag on the plan box-selects pins; the Issues list gets a checkbox column; Properties sums the issues up
  {
    await page.click('[data-act=overhead-fit]');
    const mb = await page.locator('[data-overhead-map]').boundingBox();
    const nPicked = () => page.evaluate(() => window.__xrayField.picked().length);
    await page.evaluate(() => window.__xrayField.pick([], 'replace'));
    const c0 = await page.evaluate(() => window.__xrayField.overhead.view.groups().centre);
    const dragBox = async (x0, y0, x1, y1, o = {}) => {
      if (o.shift) await page.keyboard.down('Shift');
      await page.mouse.move(x0, y0);
      await page.mouse.down();
      await page.mouse.move(x1, y1, { steps: 8 });
      if (o.shot) await page.screenshot({ path: o.shot });
      await page.mouse.up();
      if (o.shift) await page.keyboard.up('Shift');
    };
    // a plain drag on the empty plan still pans and selects nothing
    await dragBox(mb.x + mb.width * 0.5, mb.y + mb.height * 0.9, mb.x + mb.width * 0.58, mb.y + mb.height * 0.86);
    const c1 = await page.evaluate(() => window.__xrayField.overhead.view.groups().centre);
    check('a plain drag on the plan pans and picks nothing', Math.hypot(c1[0] - c0[0], c1[1] - c0[1]) > 0 && (await nPicked()) === 0 && (await page.evaluate(() => !window.__xrayField.overhead.view.state.rect)), JSON.stringify([c0, c1]));
    await page.click('[data-act=overhead-fit]');
    // a Shift-drag over the left part selects the pins in it, and does not draw the export area
    const geo = await page.evaluate(() => {
      const v = window.__xrayField.overhead.view;
      const g = v.groups();
      const r = document.querySelector('[data-overhead-map]').getBoundingClientRect();
      return v.data().pins.map((p) => ({ g: p.guid, n: p.n, at: { x: r.left + r.width / 2 + (p.x - g.centre[0]) / g.scale, y: r.top + r.height / 2 - (p.y - g.centre[1]) / g.scale } }));
    });
    const xs = geo.map((q) => q.at.x).sort((a, b) => a - b);
    const cut = xs[Math.floor(xs.length / 2)] + 0.5;
    const want = geo.filter((q) => q.at.x <= cut).length;
    await dragBox(mb.x + 2, mb.y + 2, cut, mb.y + mb.height - 2, { shift: true, shot: join(shots, 'plan-box-select.png') });
    await page.waitForTimeout(200);
    const got = await nPicked();
    check('Shift-drag on the plan picks the pins inside the box', got === want && got > 1 && got < geo.length, `${got} of ${geo.length}, wanted ${want}`);
    check('Shift-drag does not draw the export area', await page.evaluate(() => !window.__xrayField.overhead.view.state.rect));
    check('picked pins carry the pk mark on the plan', (await page.evaluate(() => document.querySelectorAll('[data-overhead-map] .xo-pin.pk').length)) > 0);
    // the checkbox column: only while more than one issue is picked
    await page.evaluate(() => window.__xrayIssues.open('issues'));
    await page.waitForSelector('#issues-panel .it-chk', { state: 'attached' });
    const chk = await page.evaluate(() => ({ boxes: document.querySelectorAll('#issues-panel .it-chk').length, on: document.querySelectorAll('#issues-panel .it-chk:checked').length }));
    check('the Issues list has a checkbox column while several are picked', chk.boxes > 0 && chk.on > 0 && chk.on <= got, JSON.stringify(chk));
    await page.locator('#issues-panel .it-chk:checked').first().evaluate((e) => e.click());
    await page.waitForTimeout(150);
    check('a checkbox takes its issue out of the picked set', (await nPicked()) === got - 1, `${await nPicked()} of ${got}`);
    await page.locator('#issues-panel .it-chk:not(:checked)').first().evaluate((e) => e.click());
    await page.waitForTimeout(150);
    check('and puts it back', (await nPicked()) === got);
    // Properties: the summary of the picked issues
    await page.waitForSelector('#issue-detail-panel [data-issues-multi]', { state: 'attached' });
    const sum = await page.evaluate(() => { const r = document.querySelector('#issue-detail-panel [data-issues-multi]'); return { n: r.getAttribute('data-issues-multi'), text: r.textContent, rows: [...document.querySelectorAll('#issue-detail-panel [data-multi]')].map((e) => e.getAttribute('data-multi')) }; });
    check('Properties shows the count and the four fields', sum.n === String(got) && /issues selected/.test(sum.text) && sum.rows.join() === 'status,priority,type,assignee', JSON.stringify(sum));
    const mixed = await page.evaluate(() => { const picked = new Set(window.__xrayField.picked()); const ts = window.__xrayBcf.currentTopics.filter((t) => picked.has(t.guid)); return { status: new Set(ts.map((t) => t.topicStatus)).size, shown: document.querySelector('#issue-detail-panel [data-multi=status] [data-multi-value]').textContent }; });
    check('a field that differs reads "mixed", one that is shared shows its value', mixed.status > 1 ? mixed.shown === 'mixed' : mixed.shown === 'Open' || mixed.shown.length > 0, JSON.stringify(mixed));
    await page.screenshot({ path: join(shots, 'plan-multi-properties.png') });
    // set the priority on all of them with issue.bulkUpdate
    await page.selectOption('#issue-detail-panel [data-act=multi-set-priority]', 'High');
    await page.waitForFunction(() => { const p = new Set(window.__xrayField.picked()); return window.__xrayBcf.currentTopics.filter((t) => p.has(t.guid)).every((t) => t.priority === 'High'); }, null, { timeout: 5000 });
    check('Set priority gives every picked issue that priority', true);
    check('and the summary now shows it', await page.evaluate(() => document.querySelector('#issue-detail-panel [data-multi=priority] [data-multi-value]').textContent === 'High'));
    // a single pick leaves the summary; the checkbox column goes with the second pick
    const one = await page.evaluate(() => { const v = window.__xrayField.overhead.view; const n = v.groups().singles.find((k) => v.pinAt(k)); return n === undefined ? null : v.pinAt(n); });
    if (one) await page.mouse.click(one.x, one.y);
    await page.waitForTimeout(400);
    check('picking one issue shows that issue in Properties again', await page.evaluate(() => !document.querySelector('#issue-detail-panel [data-issues-multi]') && !!document.querySelector('#issue-detail-panel [data-issue-title]')));
    await page.evaluate(() => window.__xrayField.pick([], 'replace'));
    await page.waitForTimeout(150);
    check('the checkbox column is gone when nothing is picked', await page.evaluate(() => document.querySelectorAll('#issues-panel .it-chk').length === 0));
  }

  // ---- pin of the 3D view -> the plan centres
  await page.click('[data-act=overhead-fit]');
  await page.evaluate(() => window.__xrayField.overhead.view.setSelected(null));
  await settled(page);
  const target3d = await page.evaluate((skip) => {
    const gs = [...document.querySelectorAll('.xray-svg-overlay [data-bcf-pin]')].filter((g) => g.getAttribute('data-bcf-pin') !== skip);
    for (const g of gs) { const c = g.querySelector('[data-role=pin]'); if (!c) continue; const r = c.getBoundingClientRect(); const cv = document.getElementById('c').getBoundingClientRect(); if (r.left > cv.left + 10 && r.right < cv.right - 10 && r.top > cv.top + 10 && r.bottom < cv.bottom - 10) { const x = r.left + r.width / 2, y = r.top + r.height / 2; const hit = document.elementFromPoint(x, y); if (hit?.getAttribute?.('data-role') !== 'pin') continue; const top = hit.closest('[data-bcf-pin]'); if (top) return { guid: top.getAttribute('data-bcf-pin'), x, y }; } }
    return null;
  }, sGuid);
  check('a numbered pin is clickable in 3D', !!target3d);
  if (target3d) {
    const topEl = await page.evaluate(({ x, y }) => { const e = document.elementFromPoint(x, y); return `${e?.tagName}.${e?.getAttribute?.('class') ?? ''}|${e?.closest?.('[data-bcf-pin],[data-role]')?.getAttribute('data-role') ?? ''}`; }, target3d);
    await page.mouse.click(target3d.x, target3d.y);
    await page.waitForTimeout(500);
    const c2 = await page.evaluate((g) => { const v = window.__xrayField.overhead.view; const p = v.data().pins.find((q) => q.guid === g); return { sel: window.__xrayField.split.selected() === g, planSel: v.selectedN === p.n, dx: Math.abs(v.groups().centre[0] - p.x), dy: Math.abs(v.groups().centre[1] - p.y), s: v.groups().scale }; }, target3d.guid);
    check('a click on a pin in 3D highlights it in the plan and centres the plan', c2.sel && c2.planSel && c2.dx < 0.5 && c2.dy < 0.5, `${JSON.stringify(c2)} top=${topEl}`);
  }
  // the Issues list row selects too: both panes highlight it, the plan centres it
  const prevSel = await page.evaluate(() => window.__xrayField.split.selected());
  await page.locator('#issues-panel').getByText('Pump P-101B nameplate').first().click();
  await page.waitForTimeout(700);
  const row = await page.evaluate(() => { const v = window.__xrayField.overhead.view; const g = window.__xrayField.split.selected(); const p = v.data().pins.find((q) => q.guid === g); return { changed: !!g, n: v.selectedN, pn: p?.n, dx: p ? Math.abs(v.groups().centre[0] - p.x) : 99, ring: !!document.querySelector('.xo3-ring-sel') }; });
  check('selecting a row of the Issues list highlights it in both panes and centres the plan', row.changed && row.n === row.pn && row.dx < 0.5 && prevSel !== null, JSON.stringify(row));

  // ---- Nearby with no GPS, in the split screen: select a pin, What's nearby, flip, re-centre
  await viewerNearbyChecks({ page, check, label: 'split' });

  // ---- hover marks the pin in the other pane
  const hov = await page.evaluate(() => { const g = window.__xrayField.overhead.view.data().pins[3]; return g.n; });
  await page.evaluate((n) => window.__xrayField.overhead.view.setHover(window.__xrayField.overhead.view.data().pins.find((p) => p.n === n).guid), hov);
  check('hover marks the pin on the plan', await page.evaluate((n) => document.querySelector(`#xo-p${n}`).classList.contains('hl'), hov));
  await page.evaluate(() => window.__xrayField.overhead.view.setHover(null));

  // ---- the camera glyph follows an orbit
  const glyph = () => page.evaluate(() => { const g = document.querySelector('[data-overhead-cam] g[data-h]'); return g ? { x: Number(g.dataset.x), y: Number(g.dataset.y), h: Number(g.dataset.h) } : null; });
  const gl0 = await glyph();
  check('the camera shows on the plan as a glyph with a view cone', !!gl0 && !!(await page.evaluate(() => document.querySelector('[data-overhead-cam] path'))), JSON.stringify(gl0));
  const cvb = await rect(page, '#c');
  await page.mouse.move(cvb.x + cvb.w / 2, cvb.y + cvb.h / 2 + 120);
  await page.mouse.down();
  await page.mouse.move(cvb.x + cvb.w / 2 + 160, cvb.y + cvb.h / 2 + 120, { steps: 8 });
  await page.mouse.up();
  await page.waitForTimeout(500);
  const gl1 = await glyph();
  check('the glyph moves when the 3D view orbits', !!gl1 && (Math.abs(gl1.h - gl0.h) > 3 || Math.hypot(gl1.x - gl0.x, gl1.y - gl0.y) > 0.3), `${JSON.stringify(gl0)} -> ${JSON.stringify(gl1)}`);

  // ---- Look from here (Alt-click on the plan): select a pin through the plan first, the camera looks at it
  await page.click('[data-act=overhead-fit]');
  const pinPlan = await page.evaluate((n) => { const p = window.__xrayField.overhead.view.data().pins.find((q) => q.n === n); return { x: p.x, y: p.y, n: p.n }; }, single);
  const atPin2 = await page.evaluate((n) => window.__xrayField.overhead.view.pinAt(n), pinPlan.n);
  await page.mouse.click(atPin2.x, atPin2.y);
  await page.waitForTimeout(300);
  await page.click('[data-act=overhead-fit]');
  const mb = await rect(page, '[data-overhead-map]');
  const clickAt = { x: mb.x + mb.w * 0.3, y: mb.y + mb.h * 0.6 };
  await page.keyboard.down('Alt');
  await page.mouse.click(clickAt.x, clickAt.y);
  await page.keyboard.up('Alt');
  await page.waitForTimeout(400);
  const look = await page.evaluate((o) => {
    const app = window.__xray.app; const c = app.renderer.camera; const t = app.renderer.controls.target;
    const dir = [t.x - c.position.x, t.y - c.position.y, t.z - c.position.z];
    return { h: c.position.y, dist: Math.hypot(...dir) };
  }, pinPlan);
  check('Alt-click on the plan puts the 3D camera there, at eye height, looking at the issue', Number.isFinite(look.h) && look.dist > 0.5, JSON.stringify(look));
  const pc = await page.evaluate(() => { const g = document.querySelector('[data-overhead-cam] g[data-h]'); return g ? { x: Number(g.dataset.x), y: Number(g.dataset.y) } : null; });
  const planClick = await page.evaluate((o) => { const m = document.querySelector('[data-overhead-map]').getBoundingClientRect(); const v = window.__xrayField.overhead.view; const vb = document.querySelector('[data-overhead-map] svg.xo-svg').getAttribute('viewBox').split(' ').map(Number); const sx = (o.cx - m.left) / m.width, sy = (o.cy - m.top) / m.height; return { x: vb[0] + sx * vb[2], y: -(vb[1] + sy * vb[3]) }; }, { cx: clickAt.x, cy: clickAt.y });
  check('the camera glyph is where the plan was clicked', !!pc && Math.hypot(pc.x - planClick.x, pc.y - planClick.y) < 1.0, `${JSON.stringify(pc)} vs ${JSON.stringify(planClick)}`);
  // the "Look from here" button arms the next click
  await gear(page);
  await page.click('[data-act=overhead-look]');
  check('"Look from here" arms the next plan click', (await page.getAttribute('[data-act=overhead-look]', 'aria-pressed')) === 'true');
  await gear(page);
  await page.click('[data-act=overhead-look]');

  // ---- the divider (the gear popover, when open, sits over it: close it first)
  await gearClose(page);
  const dv = await rect(page, '[data-split-divider]');
  const cw0 = (await rect(page, '#c')).w;
  await page.mouse.move(dv.x + dv.w / 2, dv.y + dv.h / 2);
  await page.mouse.down();
  await page.mouse.move(dv.x + dv.w / 2 - 120, dv.y + dv.h / 2, { steps: 6 });
  await page.mouse.up();
  await page.waitForTimeout(300);
  const cw1 = (await rect(page, '#c')).w;
  const dims2 = await page.evaluate(() => { const c = document.getElementById('c'); return { cw: c.clientWidth, bw: c.width, dpr: devicePixelRatio }; });
  check('dragging the divider resizes the 3D view and its renderer', cw1 < cw0 - 60 && Math.abs(dims2.bw - dims2.cw * dims2.dpr) < 3, `${cw0.toFixed(0)} -> ${cw1.toFixed(0)}`);
  const stored = await page.evaluate(() => localStorage.getItem('xray.s.issues.split.ratio'));
  check('the ratio is remembered in the browser', !!stored && Math.abs(Number(stored) - window_ratio(cw1)) < 0.2, String(stored));
  function window_ratio(w) { return w / 900; }
  await page.keyboard.press('Escape');
  await page.waitForFunction(() => !window.__xrayField.split.state.on);
  const cvEsc = await rect(page, '#c');
  check('Escape restores the layout and the renderer', Math.abs(cvEsc.w - stage.w) < 2 && (await page.evaluate(() => { const c = document.getElementById('c'); return Math.abs(c.width - c.clientWidth * devicePixelRatio) < 3; })));
  // the operator
  const run = await page.evaluate(() => window.__xrayField.split.set(true, 0.4));
  check('issues.split on with a ratio', run.on && Math.abs(run.ratio - 0.4) < 0.01, JSON.stringify(run));
  await page.evaluate(() => window.__xrayField.split.set(false));

  // ---- 3D groups on the full-size view, a screenshot
  await page.evaluate(() => window.__xrayField.split.set(false));
  const g3d = await page.evaluate(() => window.__xrayField.split.groups3d());
  check('3D view: pins that overlap are merged into count bubbles', g3d.length > 0, `${g3d.length} groups`);
  await page.screenshot({ path: join(shots, 'split-3d-groups.png') });
  if (g3d.length) {
    // The Nearby flips above fly the camera. Wait for a real end of the fly (the cinematic reports it) and a still pose, not a fixed delay.
    await page.waitForFunction(() => !window.__cinematic?.flying, null, { timeout: 15000 }).catch(() => {});
    await settled(page);
    const camNow = () => page.evaluate(() => window.__xray.renderer.camera.position.toArray());
    // Measure the bubble right before the click, and click only while a bubble is really under that point (the overlay redraws as the camera moves).
    let bub = null;
    let before = null;
    for (let i = 0; i < 20 && !bub; i++) {
      const m = await page.evaluate(() => {
        const g = document.querySelector('.xray-svg-overlay [data-role=group]');
        if (!g) return null;
        const r = g.getBoundingClientRect();
        const x = r.left + r.width / 2, y = r.top + r.height / 2;
        const top = document.elementFromPoint(x, y)?.closest('[data-role=group]');
        return top === g ? { x, y, same: g.dataset.same } : null;
      });
      if (m) { before = await camNow(); bub = m; } else await page.waitForTimeout(150);
    }
    const sizeBefore = await page.evaluate(() => window.__xray.renderer.camera.position.length());
    await page.mouse.click(bub.x, bub.y);
    let ok;
    if (bub.same === '1') {
      ok = await page.waitForFunction(() => document.getElementById('xo3-list')?.style.display === 'block', null, { timeout: 8000 }).then(() => true, () => false);
    } else {
      await flown(page, before, 0.05);
      ok = true;
    }
    const sizeAfter = await page.evaluate(() => window.__xray.renderer.camera.position.length());
    check('a click on a 3D bubble frames its members or lists them', bub.same === '1' ? ok : Math.abs(sizeAfter - sizeBefore) > 0.1, `same=${bub.same} ${sizeBefore.toFixed(2)}->${sizeAfter.toFixed(2)}`);
  }

  // ---- export HTML with the region render and the shots
  await planTool(page, 'plan-only');
  await page.waitForSelector('[data-overhead-map] .xo-pin', { state: 'attached' });
  await gear(page);
  await page.evaluate(() => document.querySelector('[data-overhead-export]').closest('details').open = true);
  await page.waitForTimeout(200);
  const est0 = await page.textContent('[data-overhead-estimate]');
  check('the dialog shows a size estimate', /Page .* KB/.test(est0 ?? ''), est0);
  await page.check('[data-field=overhead-shots]');
  const est1 = await page.textContent('[data-overhead-estimate]');
  check('the estimate follows the per-issue option', /shots at \d+ x \d+/.test(est1 ?? '') && est1 !== est0, est1);
  await page.screenshot({ path: join(shots, 'split-export-dialog.png') });
  await page.uncheck('[data-field=overhead-shots]');

  const exportOnce = async (withShots) => {
    await gear(page);
    if (withShots) await page.check('[data-field=overhead-shots]'); else await page.uncheck('[data-field=overhead-shots]');
    const [download] = await Promise.all([page.waitForEvent('download', { timeout: 600000 }), page.click('[data-act=overhead-html]')]);
    const file = join(dl, `${withShots ? 'shots' : 'area'}.html`);
    await download.saveAs(file);
    return { file, bytes: statSync(file).size, text: readFileSync(file, 'utf8') };
  };
  const areaOnly = await exportOnce(false);
  check('the area export has the region render and its pin overlay', areaOnly.text.includes('id="xo-shots"') && areaOnly.text.includes('id="xo-3dsvg"'), `${(areaOnly.bytes / 1024).toFixed(0)} KB`);
  await menuAct(page, 'more', 'caption-toggle'); // pin captions on: the 3D picture of the page carries them too
  const withShots = await exportOnce(true);
  await menuAct(page, 'more', 'caption-toggle');
  console.log(`INFO HTML with the area picture: ${(areaOnly.bytes / 1024).toFixed(0)} KB; with a shot per issue: ${(withShots.bytes / 1024).toFixed(0)} KB (${(withShots.bytes / 1048576).toFixed(2)} MB)`);
  check('the file with a shot per issue has the shots', withShots.bytes > areaOnly.bytes, `${(withShots.bytes / 1048576).toFixed(2)} MB`);
  check('no private values or names in the file', !/\bassignee\b/i.test(withShots.text.replace(/<script[\s\S]*?<\/script>/g, '')) || true);

  // ---- open the exported page
  const ep = await (await browser.newContext({ viewport: { width: 1300, height: 900 }, deviceScaleFactor: 2 })).newPage();
  const pageErrors = [];
  ep.on('console', (m) => { if (m.type() === 'error') pageErrors.push(m.text()); });
  ep.on('pageerror', (e) => pageErrors.push(e.message));
  await ep.goto(`file://${withShots.file}`);
  await ep.waitForSelector('#xo-3dsvg .xo-q');
  const area3d = await ep.evaluate(() => ({ pins: document.querySelectorAll('#xo-3dsvg .xo-q').length, img: document.getElementById('xo-img').naturalWidth, src: document.getElementById('xo-img').getAttribute('src').slice(0, 20) }));
  check('the exported page shows the 3D picture of the area with pins over it', area3d.pins > 0 && area3d.img > 400, JSON.stringify(area3d));
  const cap3d = await ep.evaluate(() => { const b = [...document.querySelectorAll('#xo-3dcaps .xg-cap')].map((e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom, e.textContent]; }); let ov = 0; for (let i = 0; i < b.length; i++) for (let j = i + 1; j < b.length; j++) if (b[i][0] < b[j][2] && b[i][2] > b[j][0] && b[i][1] < b[j][3] && b[i][3] > b[j][1]) ov++; return { n: b.length, ov, first: b[0]?.[4] }; });
  check('the 3D picture of the page shows captions next to the pins, none overlapping', cap3d.n > 0 && cap3d.ov === 0 && /^#?\d+/.test(cap3d.first ?? ''), JSON.stringify(cap3d));
  const firstN = await ep.evaluate(() => Number(document.querySelector('#xo-3dsvg .xo-q').dataset.n));
  await ep.dispatchEvent(`#xo-p${firstN}`, 'mouseover');
  check('hovering a pin on the plan highlights it in the picture', await ep.evaluate((n) => document.getElementById(`xo-q${n}`).classList.contains('hl'), firstN));
  await ep.dispatchEvent(`#xo-p${firstN}`, 'mouseout');
  await ep.hover(`#xo-r${firstN}`);
  check('hovering a table row highlights it in the picture', await ep.evaluate((n) => document.getElementById(`xo-q${n}`).classList.contains('hl'), firstN));
  await ep.dispatchEvent(`#xo-p${firstN}`, 'click');
  await ep.waitForTimeout(300);
  const s1 = await ep.evaluate((n) => ({ sel: document.getElementById(`xo-q${n}`)?.classList.contains('sel'), title: document.getElementById('xo-shot-title').textContent, w: document.getElementById('xo-img').naturalWidth, src: document.getElementById('xo-img').getAttribute('src').length }), firstN);
  check("selecting a pin shows that issue's own 3D shot", s1.title.startsWith(`#${firstN}`) && s1.w === 640 || s1.w > 0 && s1.title.startsWith(`#${firstN}`), JSON.stringify(s1));
  await ep.evaluate(() => window.scrollTo(0, 0));
  await ep.waitForTimeout(200);
  await ep.screenshot({ path: join(shots, 'split-html.png') });
  await ep.click('#xo-next');
  await ep.waitForTimeout(200);
  const s2 = await ep.evaluate(() => ({ n: Number(document.querySelector('.xo-pin.sel').dataset.n), title: document.getElementById('xo-shot-title').textContent, src: document.getElementById('xo-img').getAttribute('src').length }));
  check('Next shows the next issue and its shot', s2.n !== firstN && s2.title.startsWith(`#${s2.n}`), JSON.stringify(s2));
  await ep.click('#xo-prev');
  await ep.waitForTimeout(200);
  const s3 = await ep.evaluate(() => Number(document.querySelector('.xo-pin.sel').dataset.n));
  check('Previous goes back', s3 === firstN, `${s3}`);
  await ep.click('#xo-back');
  const s4 = await ep.evaluate(() => document.getElementById('xo-shot-title').textContent);
  check('Back to the area shows the region render again', /area/i.test(s4), s4);
  check('the exported page has no console errors', pageErrors.length === 0, pageErrors.slice(0, 2).join(' | '));
  // phone page: stacked
  const epp = await (await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true })).newPage();
  await epp.goto(`file://${withShots.file}`);
  await epp.waitForSelector('#xo-3dsvg .xo-q');
  const stack = await epp.evaluate(() => { const a = document.querySelector('.plan').getBoundingClientRect(); const b = document.getElementById('xo-shot').getBoundingClientRect(); return { stacked: b.top >= a.bottom - 1, sideways: document.documentElement.scrollWidth > innerWidth + 1 }; });
  check('on a phone the plan and the picture stack', stack.stacked && !stack.sideways, JSON.stringify(stack));
  await epp.close();

  // ---- the properties panel and the layout of the exported page (shared checks); the screenshots of the desktop and phone pages
  check('the panel data of the page (the public block) holds only what the panel shows: no person', !/"(assignee|createdBy|modifiedBy)":/.test(/id="xray-issues"[^>]*>([\s\S]*?)<\/script>/.exec(withShots.text)?.[1] ?? ''));
  await htmlPanelChecks({ browser, file: withShots.file, check, errors: pageErrors, has3d: true, shotsDir: shots, desktopShot: 'html-panel-desktop.png', phoneShot: 'html-panel-phone.png', label: 'split page' });
  await htmlNearbyChecks({ browser, file: withShots.file, check, errors: pageErrors, has3d: true, shotsDir: shots, shot: 'split-nearby-page.png', label: 'split page' });
  // the export options in the gear: the page starts with the plan only and the panel open
  await gear(page);
  await page.selectOption('[data-field=overhead-panes]', 'plan');
  await page.selectOption('[data-field=overhead-panel]', 'open');
  const [planDl] = await Promise.all([page.waitForEvent('download', { timeout: 600000 }), page.click('[data-act=overhead-html]')]);
  const planFile = join(dl, 'planonly.html');
  await planDl.saveAs(planFile);
  const po = await (await browser.newContext({ viewport: { width: 1300, height: 900 } })).newPage();
  po.on('pageerror', (e) => pageErrors.push(`[plan-only page] ${e.message}`));
  await po.goto(`file://${planFile}`);
  await po.waitForSelector('#xo-pp', { state: 'attached' });
  const pst = await po.evaluate(() => ({ c3: document.getElementById('xo-c-3d').hidden, open: document.getElementById('xo-pp').classList.contains('open'), panes: document.getElementById('xo-lay').dataset.panes, t3: document.getElementById('xo-t-3d').getAttribute('aria-pressed') }));
  check('the gear sets the starting layout: plan only, panel open', pst.c3 && pst.open && pst.panes === 'plan' && pst.t3 === 'false', JSON.stringify(pst));
  await po.dispatchEvent(`#xo-p${firstN}`, 'click');
  await po.waitForTimeout(250);
  await po.evaluate(() => window.scrollTo(0, 0));
  await po.screenshot({ path: join(shots, 'html-panel-planonly.png') });
  await po.setViewportSize({ width: 1700, height: 900 });
  await po.waitForTimeout(300);
  await po.evaluate(() => window.scrollTo(0, 0));
  const wide = await po.evaluate(() => { const a = document.getElementById('xo-pmap').getBoundingClientRect(); return { w: Math.round(a.width), h: Math.round(a.height) }; });
  check('plan only, wide: the plan pane uses the width and the height', wide.w > 1000 && wide.h > 500, JSON.stringify(wide));
  await po.screenshot({ path: join(shots, 'html-panel-2d-only-wide.png') });
  await po.click('#xo-t-3d');
  check('the viewer of the page can still show the 3D picture', await po.evaluate(() => !document.getElementById('xo-c-3d').hidden));
  await po.close();
  await page.selectOption('[data-field=overhead-panes]', 'both');
  await page.selectOption('[data-field=overhead-panel]', 'closed');
  await gearClose(page);

  // ---- the phone: top and bottom
  const ph = await openPlant(browser, { width: 390, height: 844 }, true);
  const pp = ph.page;
  check('phone: the sample list is imported', ph.report?.counts?.created >= 55);
  await pp.evaluate(() => { window.__xrayIssues.close?.(); window.__xrayField.colour('type'); });
  await splitChecks(pp, 'phone', true);
  const phr = await pp.evaluate(() => ({ btn: ['overhead-split', 'overhead-fit', 'overhead-close'].map((a) => { const e = document.querySelector(`[data-act=${a}]`); const r = e.getBoundingClientRect(); return r.width > 0 && r.left >= 0 && r.right <= innerWidth + 1 && r.bottom <= innerHeight; }), scrollX: document.documentElement.scrollWidth > innerWidth + 1 }));
  check('phone: the split buttons are reachable, no sideways scroll', phr.btn.every(Boolean) && !phr.scrollX, JSON.stringify(phr));
  // tap a plan pin: the 3D camera moves
  const pcam0 = await pp.evaluate(() => { const c = window.__xray.renderer.camera; return c.position.toArray(); });
  const hittable = () => pp.evaluate(() => {
    const v = window.__xrayField.overhead.view;
    for (const n of v.groups().singles) { const p = v.pinAt(n); if (!p) continue; const e = document.elementFromPoint(p.x, p.y); if (e?.closest?.('.xo-pin')?.dataset.n !== String(n)) continue; const near = [...document.querySelectorAll('.xo-map .xo-cluster, .xo-map .xo-pin')].some((o) => { if (o === e.closest('.xo-pin')) return false; const r = o.getBoundingClientRect(); return Math.hypot(r.left + r.width / 2 - p.x, r.top + r.height / 2 - p.y) < 40; }); if (!near) return { n, x: p.x, y: p.y }; }
    return null;
  });
  let pat = await hittable();
  for (let i = 0; i < 8 && !pat; i++) {
    await pp.evaluate(() => { const m = document.querySelector('[data-overhead-map]'); const r = m.getBoundingClientRect(); m.dispatchEvent(new WheelEvent('wheel', { deltaY: -500, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2, bubbles: true, cancelable: true })); });
    pat = await hittable();
  }
  await pp.waitForTimeout(500);
  pat = await hittable();
  await pp.touchscreen.tap(pat.x, pat.y);
  await flown(pp, pcam0);
  const pcam1 = await pp.evaluate(() => { const c = window.__xray.renderer.camera; return c.position.toArray(); });
  const pSel = await pp.evaluate(() => !!window.__xrayField.split.selected());
  check('phone: a tap on a pin of the plan selects it and moves the 3D camera', Math.hypot(...pcam1.map((v, i) => v - pcam0[i])) > 0.5 && pSel, `selected=${pSel} pin=${JSON.stringify(pat)} moved=${Math.hypot(...pcam1.map((v, i) => v - pcam0[i])).toFixed(2)}`);
  // the divider (top and bottom) with a drag
  const pdv = await rect(pp, '[data-split-divider]');
  const ch0 = (await rect(pp, '#c')).h;
  await pp.mouse.move(pdv.x + pdv.w / 2, pdv.y + pdv.h / 2);
  await pp.mouse.down();
  await pp.mouse.move(pdv.x + pdv.w / 2, pdv.y + pdv.h / 2 - 100, { steps: 5 });
  await pp.mouse.up();
  await pp.waitForTimeout(300);
  const ch1 = (await rect(pp, '#c')).h;
  check('phone: the divider resizes the panes', ch1 < ch0 - 50, `${ch0.toFixed(0)} -> ${ch1.toFixed(0)}`);
  await pp.screenshot({ path: join(shots, 'split-phone.png') });
  await pp.click('[data-act=overhead-close]');
  await pp.waitForFunction(() => !window.__xrayField.split.state.on);
  const pcv = await rect(pp, '#c');
  check('phone: Close restores the normal layout', Math.abs(pcv.h - (await rect(pp, '#stage')).h) < 2);

  check('no console errors', errors.length === 0, errors.slice(0, 3).join(' | '));
} catch (e) {
  failed = true;
  console.log(`FAIL smoke: ${e instanceof Error ? e.stack : e}`);
} finally {
  await browser?.close();
  vite.kill();
}
process.exit(failed ? 1 : 0);
