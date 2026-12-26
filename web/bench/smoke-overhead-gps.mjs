// Smoke test of the GPS page of the overhead HTML export, on /?model=fzk-haus (IfcSite latitude and longitude, set by hand here) and
// /?model=process-plant (IfcMapConversion UTM 14N and IfcSite, a fictional place) and /?model=linear-bridge (no location until one is set by hand):
//   - the export dialog: GPS is enabled on Process-Plant; disabled with the reason on Linear-Bridge, enabled once a map location is set by hand;
//     the exported file has the transform, each issue's place and the CSP, and no basemap option exists;
//   - the exported file is opened with a mocked geolocation (context.setGeolocation, grantPermissions): the dot and its accuracy circle, the
//     distance and bearing to a pin ("N.N m NE") checked against the haversine of the issues' embedded places, live updates when the
//     position moves, Next nearest open issue (twice), a heading cone from a deviceorientationabsolute event, the accuracy warning
//     (> 25 m), the far message (> 500 m), calibration with one pin (the dot lands on the pin; kept after a reload; reset), two pins;
//   - a walk of several fixes: the course arrow on the dot points the way walked, the trail grows (30 at most), the turn hint to a selected
//     issue is relative to the walking direction and updates, pins merge into count bubbles when zoomed out (the selected one stays out) and
//     split again when zoomed in, a tap on a bubble zooms in, Heading up turns the map by the course while pins stay upright;
//   - denied permission and a page that is not a secure context give their messages;
//   - privacy: every request of the page is recorded: only the file itself, none carries the position, no console error (a CSP violation);
//   - Nearby (the page and the viewer's plan): with a simulated fix the anchor is "me"; the count reads "N within 25 m" and the radius chips
//     change it; Next three times selects the issues in distance order with "k of N" and "18 m NE"; the wrap; the arrow keys, [ ] and a swipe;
//     "Near this" re-anchors on the shown issue (sorted by distance from it) and "Near me" goes back; the shown issue stays selected while the
//     fix moves; the device position is nowhere in storage or in an attribute of the DOM; a 360 px phone: no sideways scroll, every button
//     at least 44 px, the Prev and Next bar at the bottom of the screen;
//   - screenshots: gps-desktop.png, gps-phone.png, gps-calibrated.png, gps-nearby-phone.png, gps-nearby-desktop.png, gps-nearby-phone-expanded.png, gps-nearby-anchor.png, viewer-nearby.png in $GPS_SHOTS (default: the temp folder, xray-gps-shots).
// Usage: SMOKE_PORT=5935 node bench/smoke-overhead-gps.mjs
import { spawn } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { gear, nbOption } from './overheadGear.mjs';
import { geoOf } from './pageData.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5935);
// screenshots go to the temp folder unless GPS_SHOTS names one, so a run adds no file to bench/
const shots = process.env.GPS_SHOTS ?? join(tmpdir(), 'xray-gps-shots');
mkdirSync(shots, { recursive: true });
mkdirSync(shots, { recursive: true });
const tmp = mkdtempSync(join(tmpdir(), 'xray-gps-smoke-'));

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
/** The field page keeps the secondary controls (locate, follow, compass, heading up, Fit, Nearby, About) in the tools behind the ⋯ button: open it once. */
async function tools(pg) {
  if ((await pg.locator('#xf-dots').count()) && !(await pg.locator('#xf-tools').isVisible())) await pg.click('#xf-dots');
}
/** Page.click, fill, press and check on a control that lives in the tools open them first, and any other click closes them (the panel can cover it). */
function toolsAware(pg) {
  const wrap = (name) => {
    const orig = pg[name].bind(pg);
    pg[name] = async (sel, ...rest) => {
      // "You are here" is not shown in the tools of the field page (its Locate row does the same, with three states): the page's own button is clicked as it is
      if (sel === '#xo-gps-btn' && (await pg.locator('#xf-loc').count())) {
        if (name === 'click') { await closeTools(pg); return pg.evaluate(() => document.getElementById('xo-gps-btn').click()); }
        if (name === 'waitForSelector') return orig(sel, { state: 'attached' });
      }
      if (typeof sel === 'string' && sel !== '#xf-dots' && (await pg.locator('#xf-dots').count())) {
        const inTools = await pg.evaluate((q) => { const e = document.querySelector(q); return !!(e && e.closest('#xf-tools')); }, sel).catch(() => false);
        if (inTools) await tools(pg);
        else await closeTools(pg);
      }
      return orig(sel, ...rest);
    };
  };
  for (const n of ['click', 'fill', 'press', 'check', 'waitForSelector']) wrap(n);
  return pg;
}
async function closeTools(pg) {
  await pg.evaluate(() => { const t = document.getElementById('xf-tools'); if (t && !t.hidden) document.getElementById('xf-dots').click(); });
}
/** The calibration and the old Next button sit behind "About this file" (itself in the tools): open it, click, close it again. */
async function inAbout(pg, sel) {
  const has = (await pg.locator('#xf-about-btn').count()) > 0;
  const opened = has && !(await pg.locator(sel).isVisible());
  if (opened) { await tools(pg); await pg.click('#xf-about-btn'); }
  await pg.click(sel);
  if (opened && (await pg.locator(sel).isVisible())) { await tools(pg); await pg.click('#xf-about-btn'); }
}
/** The exported page keeps the Nearby options (chips, Near this/me, the Near # field) in a collapsed group: open it, act, close it. */
async function npo(np, how, sel, val) {
  const was = await np.evaluate(() => document.getElementById('xo-nb').classList.contains('open'));
  if (!was) await np.click('#xo-nb-opts');
  if (how === 'fill') await np.fill(sel, val); else await np.click(sel);
  if (!was && await np.evaluate(() => document.getElementById('xo-nb').classList.contains('open'))) await np.click('#xo-nb-opts');
}

function check(name, ok, detail = '') {
  if (!ok) failed = true;
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`);
}
const errors = [];
const watch = (page, tag) => {
  page.on('console', (m) => { if (m.type() === 'error') errors.push(`[${tag}] ${m.text()}`); });
  page.on('pageerror', (e) => errors.push(`[${tag} pageerror] ${e.message}`));
};
const hav = (a, b, c, d) => {
  const r = Math.PI / 180, p = (c - a) * r, q = (d - b) * r;
  const h = Math.sin(p / 2) ** 2 + Math.cos(a * r) * Math.cos(c * r) * Math.sin(q / 2) ** 2;
  return 2 * 6371008.8 * Math.asin(Math.sqrt(h));
};
const brgDeg = (a, b, c, d) => { const r = Math.PI / 180, p1 = a * r, p2 = c * r, dl = (d - b) * r; return ((Math.atan2(Math.sin(dl) * Math.cos(p2), Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl)) / r) + 360) % 360; };
const mPerDegLat = 111195;
const mPerDegLon = (lat) => 111195 * Math.cos((lat * Math.PI) / 180);

let browser;
try {
  await waitForServer();
  browser = await chromium.launch({ args: ['--disable-gpu'] });

  // ------------------------------------------------------------ the viewer on FZK-Haus: the export dialog and the file
  const vctx = await browser.newContext({ viewport: { width: 1400, height: 860 }, acceptDownloads: true });
  const vp = await vctx.newPage();
  vp.setDefaultTimeout(Number(process.env.SMOKE_TIMEOUT ?? 120000));
  watch(vp, 'viewer');
  await vp.goto(`http://127.0.0.1:${port}/?model=fzk-haus`);
  await vp.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
  const err = await vp.evaluate('window.__xrayError');
  if (err) throw new Error(`startup failed: ${err}`);
  // the packed sample sidecar has no IfcSite block (the converter does not write one; the IFC read in the browser or by the CLI does), so
  // the location of FZK-Haus (IfcSite 49 06' 01.6" N, 8 26' 11.5" E) is set by hand, with a 20 degree turn to exercise the rotation
  const geo0 = await vp.evaluate(() => { const g = window.__xrayMap.georef(); return g ? g.source : null; });
  // (the map controller can still be starting when the model is ready: set it again until it takes)
  await vp.evaluate(async () => { for (let i = 0; i < 120; i++) { await window.__xrayMap.setManual({ lat: 49.10043, lon: 8.43654, rotation: 20 }, true); if (window.__xrayMap.georef()) return; await new Promise((r) => setTimeout(r, 250)); } });
  const geo = await vp.evaluate(() => { const g = window.__xrayMap.georef(); return g ? { lat: g.lat, lon: g.lon, source: g.source, rotation: g.rotation } : null; });
  check('FZK-Haus gets a location set by hand (the sidecar has none)', geo0 === null && !!geo && geo.source === 'manual' && Math.abs(geo.lat - 49.1) < 0.1 && geo.rotation === 20, JSON.stringify([geo0, geo]));

  // six pins on the footprint of the house (IFC frame, from the element bounds), two of them closed
  const made = await vp.evaluate(async () => {
    const m = window.__xray.app.controller.model;
    const els = m.elements.filter((e) => /IfcWall|IfcSlab|IfcWindow|IfcDoor|IfcRoof/.test(e.ifcClass)).slice(0, 400);
    const xs = els.map((e) => (e.bounds[0] + e.bounds[3]) / 2), zs = els.map((e) => (e.bounds[2] + e.bounds[5]) / 2);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), z0 = Math.min(...zs), z1 = Math.max(...zs);
    const spots = [[0.1, 0.1], [0.9, 0.15], [0.85, 0.9], [0.15, 0.85], [0.5, 0.5], [0.5, 0.05]];
    const out = [];
    let i = 0;
    for (const [fx, fz] of spots) {
      i++;
      const t = window.__xrayBcf.createTopic({ title: `Check ${i}`, type: i % 2 ? 'Punch' : 'RFI', status: i === 3 || i === 6 ? 'Closed' : 'Open', snapshot: false, viewpoint: false, pin: [x0 + fx * (x1 - x0), 0.5, z0 + fz * (z1 - z0)] });
      out.push(t.guid);
    }
    return { n: out.length, span: [x1 - x0, z1 - z0] };
  });
  check('six pinned issues on the house', made.n === 6 && made.span[0] > 5, JSON.stringify(made));
  await vp.evaluate(() => window.__xrayIssues.open('issues'));
  await vp.evaluate(async () => { await window.__xrayField.overhead.open({}); });
  await vp.waitForSelector('[data-overhead] [data-overhead-map] .xo-pin', { state: 'attached' });
  // the plan reads the location when it draws: wait until it has it (the map controller can hand it over a moment after setManual)
  await vp.waitForFunction(() => !!window.__xrayField.overhead.view.data()?.geo, null, { timeout: 20000 }).catch(async () => { console.log('DIAG', JSON.stringify(await vp.evaluate(() => ({ g: !!window.__xrayMap.georef(), geo: window.__xrayField.overhead.view.data()?.geo ?? null, st: window.__xrayMap.state().status })))); });
  await gear(vp);
  await vp.click('[data-overhead] details:has([data-overhead-gps]) summary');
  const dlg = await vp.evaluate(() => ({
    gps: !document.querySelector('[data-field=overhead-gps]').disabled, base: !!document.querySelector('[data-field=overhead-basemap]'),
    note: document.querySelector('[data-overhead-geonote]').textContent,
  }));
  check('the dialog enables GPS for a located model, says where the place comes from (Manual) and has no basemap option', dlg.gps && !dlg.base && /Manual/.test(dlg.note), dlg.note.slice(0, 120));
  check('the dialog says the device position stays in the page and that the file makes no network request', /stays in the page/.test(dlg.note) && /no network request/.test(dlg.note));
  await vp.check('[data-field=overhead-gps]');
  await vp.screenshot({ path: join(shots, 'gps-dialog.png') });
  const exp = await vp.evaluate(async () => { const r = await window.__xrayField.overhead.view.exportFile('html', false); return r ? { name: r.name, text: r.text } : null; });
  check('Export HTML gives the live map page', !!exp && /xo-geo/.test(exp.text) && /fzk|FZK/i.test(exp.name) && /"georef"/.test(exp.text), exp?.name);
  const file = join(tmp, exp.name);
  writeFileSync(file, exp.text);
  // the gear's "Nearby starts near issue #" sets nearPin: that export opens in Nearby on that anchor
  await vp.fill('[data-field=overhead-nearpin]', '4');
  await vp.dispatchEvent('[data-field=overhead-nearpin]', 'change');
  const expNP = await vp.evaluate(async () => { const r = await window.__xrayField.overhead.view.exportFile('html', false); return r ? { text: r.text, np: window.__xrayField.overhead.view.state.nearPin } : null; });
  await vp.fill('[data-field=overhead-nearpin]', '');
  await vp.dispatchEvent('[data-field=overhead-nearpin]', 'change');
  const expNone = await vp.evaluate(async () => (await window.__xrayField.overhead.view.exportFile('html', false)).text);
  check('the gear sets nearPin: the export carries it (and an empty field takes it out)', expNP?.np === 4 && /"np":4/.test(expNP.text) && !/"np":/.test(expNone), String(expNP?.np));
  const fileNP = join(tmp, 'nearpin-' + exp.name);
  writeFileSync(fileNP, expNP.text);
  const plain = await vp.evaluate(async () => (await window.__xrayField.overhead.view.exportFile('html', false)).text);
  check('the file allows no host and has no tile control', !/https:\/\/(tile|server)\./.test(plain.replace(/<a [^>]*>/g, '')) && !/id="xo-tiles-on"/.test(plain) && /default-src 'none'/.test(plain));

  // ---- Nearby in the viewer's plan: the anchor is the shown issue (the viewer has no device position)
  {
    const vd = await vp.evaluate(() => { const d = window.__xrayField.overhead.view.data(); return { rot: d.northDeg, sc: d.geo ? d.geo.scale : 1, pins: d.pins.map((p) => ({ n: p.n, x: p.x, y: p.y, guid: p.guid })) }; });
    const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y) * vd.sc;
    const anchor = vd.pins[0];
    const order = vd.pins.filter((p) => p.n !== anchor.n).map((p) => ({ n: p.n, d: dist(anchor, p) })).sort((a, b) => a.d - b.d || a.n - b.n);
    await vp.evaluate((g) => window.__xrayField.overhead.view.setSelected(g, false), anchor.guid);
    await vp.click('[data-act=overhead-nearby]');
    const nbv = () => vp.evaluate(() => ({
      mode: document.querySelector('[data-overhead-nearby]').dataset.mode, hidden: document.querySelector('[data-overhead-nearby]').hidden,
      count: document.querySelector('[data-overhead-nearby] .xo-nbc').textContent, pos: document.querySelector('[data-overhead-nearby] .xo-nbi b').textContent,
      dir: document.querySelector('[data-overhead-nearby] .xo-nbi span:last-child').textContent, anchor: document.querySelector('[data-overhead-nearby] .xo-nba').textContent,
      sel: Number(document.querySelector('.xo-pin.sel')?.dataset.n), r: document.querySelector('[data-overhead-nearby] .xo-chips [aria-pressed=true]')?.dataset.r,
      chips: [...document.querySelectorAll('[data-overhead-nearby] .xo-chips button')].map((b) => b.dataset.r).join(','),
    }));
    const n0 = await nbv();
    const within = (r) => order.filter((x) => x.d <= r).length;
    check('viewer: Nearby opens anchored on the shown issue, radius chips 10, 25, 50, 100 with 25 on', !n0.hidden && n0.mode === 'this' && /^Near #\d+ /.test(n0.anchor) && n0.chips === '10,25,50,100' && n0.r === '25', JSON.stringify(n0));
    check('viewer: the count reads "N within 25 m" and matches the plan distances', n0.count === `${within(25)} within 25 m`, `${n0.count} vs ${within(25)}`);
    await nbOption(vp, '[data-overhead-nearby] .xo-chips button[data-r="100"]');
    const n100 = await nbv();
    check('viewer: the radius chips change the count', n100.count === `${within(100)} within 100 m` && n100.r === '100', `${n100.count} vs ${within(100)}`);
    const seen = [];
    for (let k = 0; k < 3; k++) { await vp.click('[data-act=overhead-nb-next]'); seen.push(await nbv()); }
    const want3 = order.slice(0, 3).map((x) => x.n);
    check('viewer: Next three times selects the issues in distance order with "k of N"', JSON.stringify(seen.map((x) => x.sel)) === JSON.stringify(want3) && seen.map((x) => x.pos).join('|') === `1 of ${order.length}|2 of ${order.length}|3 of ${order.length}`, `${seen.map((x) => x.sel)} vs ${want3}`);
    const tab = await vp.evaluate(() => ({ title: document.querySelector('[data-issue-title]')?.textContent ?? '', head: document.querySelector('[data-overhead-nearby] .xo-nba').textContent, dock: !!document.querySelector('[data-field-detail]') }));
    check('viewer: the Issues tab detail shows the flipped issue while the anchor label stays "Near #' + anchor.n + '"', tab.title.includes('Check ' + seen[2].sel) && new RegExp(`^Near #${anchor.n} `).test(tab.head) && tab.dock, JSON.stringify(tab));
    const dm = /^(\d+) m ([NESW]{1,2})$/.exec(seen[2].dir);
    check('viewer: distance and compass direction from the anchor ("18 m NE")', !!dm && Math.abs(Number(dm[1]) - order[2].d) <= 0.51, `${seen[2].dir} vs ${order[2].d.toFixed(1)}`);
    for (let k = 0; k < order.length - 3; k++) await vp.click('[data-act=overhead-nb-next]');
    await vp.click('[data-act=overhead-nb-next]');
    const wrapped = await nbv();
    check('viewer: Next past the last wraps to the first, Prev from the first to the last', wrapped.pos === `1 of ${order.length}` && wrapped.sel === order[0].n && (await (async () => { await vp.click('[data-act=overhead-nb-prev]'); return (await nbv()).sel === order[order.length - 1].n; })()));
    await vp.keyboard.press('ArrowRight');
    const afterKey = await nbv();
    await vp.keyboard.press('[');
    const afterBracket = await nbv();
    check('viewer: the arrow keys and [ ] flip too', afterKey.sel === order[0].n && afterBracket.sel === order[order.length - 1].n, `${afterKey.sel} ${afterBracket.sel}`);
    await vp.evaluate(() => { const b = document.querySelector('[data-overhead-nearby]'); const r = b.getBoundingClientRect(); const ev = (t, x) => new PointerEvent(t, { pointerType: 'touch', pointerId: 7, clientX: x, clientY: r.top + 20, bubbles: true }); b.dispatchEvent(ev('pointerdown', r.left + 200)); b.dispatchEvent(ev('pointerup', r.left + 100)); });
    check('viewer: a swipe left is Next', (await nbv()).sel === order[0].n);
    // Near this: the shown issue becomes the anchor
    await nbOption(vp, '[data-act=overhead-nb-this]');
    const a2 = await nbv();
    const anchor2 = vd.pins.find((p) => p.n === a2.sel);
    const order2 = vd.pins.filter((p) => p.n !== anchor2.n).map((p) => ({ n: p.n, d: dist(anchor2, p) })).sort((a, b) => a.d - b.d || a.n - b.n);
    await vp.click('[data-act=overhead-nb-next]');
    check('viewer: Near this re-anchors on the shown issue and the list is sorted from it', new RegExp(`^Near #${anchor2.n} `).test(a2.anchor) && (await nbv()).sel === order2[0].n, `${a2.anchor}`);
    await nbOption(vp, '[data-overhead-nearby] .xo-chips button[data-r="10"]');
    const n10 = await nbv();
    check('viewer: the radius changes the list (10 m)', n10.count === `${order2.filter((x) => x.d <= 10).length} within 10 m`, n10.count);
    await nbOption(vp, '[data-overhead-nearby] .xo-chips button[data-r="100"]');
    await vp.click('[data-act=overhead-nb-next]');
    await vp.screenshot({ path: join(shots, 'viewer-nearby.png') });
    await vp.setViewportSize({ width: 360, height: 740 });
    await vp.waitForTimeout(300);
    const vph = await vp.evaluate(() => { const b = document.querySelector('[data-overhead-nearby]'); const bs = [...b.querySelectorAll('button')].filter((x) => x.getBoundingClientRect().width > 0).map((x) => { const r = x.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height), Math.round(r.right)]; }); return { box: Math.round(b.getBoundingClientRect().right), w: innerWidth, small: bs.filter((x) => x[0] < 44 || x[1] < 44).length, over: bs.filter((x) => x[2] > innerWidth).length, sw: b.scrollWidth, cw: b.clientWidth }; });
    check('viewer: Nearby fits 360 px: buttons at least 44 px, nothing past the edge', vph.small === 0 && vph.over === 0 && vph.box <= vph.w && vph.sw <= vph.cw + 1, JSON.stringify(vph));
    await vp.setViewportSize({ width: 1400, height: 860 });
    await vp.waitForTimeout(300);
    await vp.click('[data-act=overhead-fit]');
    // anchoring a pin directly: long-press, right-click, the Near # field; the pin need not be selected, and the anchor stays while flipping
    {
      await vp.evaluate(() => window.__xrayField.overhead.view.setSelected(null, false));
      const lab = () => vp.evaluate(() => document.querySelector('[data-overhead-nearby] .xo-nba').textContent);
      const centreOfPin = (n) => vp.evaluate((n) => { const e = document.querySelector(`[data-overhead] .xo-pin[data-n="${n}"]`); if (!e || e.classList.contains('cl')) return null; const r = e.getBoundingClientRect(); const m = document.querySelector('[data-overhead-map]').getBoundingClientRect(); return r.width > 0 && r.x > m.x && r.right < m.right && r.y > m.y && r.bottom < m.bottom ? { x: r.x + r.width / 2, y: r.y + r.height / 2 } : null; }, n);
      const vis = [];
      for (const p of vd.pins) { const c = await centreOfPin(p.n); if (c) vis.push({ n: p.n, c }); }
      check('viewer: at least three pins are clickable on the plan (for the anchoring tests)', vis.length >= 3, String(vis.length));
      const ringOf = () => vp.evaluate(() => !!document.querySelector('.xo-nbg circle[r="26"]'));
      const sels = () => vp.evaluate(() => document.querySelectorAll('.xo-pin.sel').length);
      const [pA, pB, pC] = vis;
      // long press
      await vp.mouse.move(pA.c.x, pA.c.y);
      await vp.mouse.down();
      await vp.waitForTimeout(750);
      await vp.mouse.up();
      const menu = await vp.evaluate(() => { const m = document.querySelector('[data-overhead-nb-menu]'); return { hidden: m.hidden, text: m.textContent }; });
      check('viewer: a long press on a pin offers "Work near #n title"', !menu.hidden && menu.text.startsWith(`Work near #${pA.n} `), JSON.stringify(menu));
      check('viewer: the long press did not select the pin', (await sels()) === 0);
      await vp.click('[data-act=overhead-nb-menu-go]');
      check('viewer: Work near this anchors on the pressed pin without selecting it first; the anchor has its own ring and the label names it', new RegExp(`^Near #${pA.n} \\S`).test(await lab()) && (await ringOf()), await lab());
      const ordA = vd.pins.filter((p) => p.n !== pA.n).map((p) => ({ n: p.n, d: dist(vd.pins.find((q) => q.n === pA.n), p) })).sort((a, b) => a.d - b.d || a.n - b.n);
      await nbOption(vp, '[data-overhead-nearby] .xo-chips button[data-r="100"]');
      await vp.click('[data-act=overhead-nb-next]');
      await vp.click('[data-act=overhead-nb-next]');
      check('viewer: flipping from the chosen anchor keeps it ("Near #' + pA.n + '") and walks its list', new RegExp(`^Near #${pA.n} `).test(await lab()) && (await nbv()).sel === ordA[1]?.n, `${await lab()} ${(await nbv()).sel} vs ${ordA[1]?.n}`);
      // right-click
      await vp.click('[data-act=overhead-fit]');
      const cB = await centreOfPin(pB.n);
      await vp.mouse.click(cB.x, cB.y, { button: 'right' });
      const menu2 = await vp.evaluate(() => { const m = document.querySelector('[data-overhead-nb-menu]'); return { hidden: m.hidden, text: m.textContent }; });
      check('viewer: right-click on a pin offers the same menu', !menu2.hidden && menu2.text.startsWith(`Work near #${pB.n} `), JSON.stringify(menu2));
      await vp.keyboard.press('Escape');
      check('viewer: Escape closes the menu and the anchor is unchanged', (await vp.evaluate(() => document.querySelector('[data-overhead-nb-menu]').hidden)) && new RegExp(`^Near #${pA.n} `).test(await lab()));
      await vp.mouse.click(cB.x, cB.y, { button: 'right' });
      await vp.click('[data-act=overhead-nb-menu-go]');
      check('viewer: choosing it re-anchors on the right-clicked pin', new RegExp(`^Near #${pB.n} `).test(await lab()), await lab());
      // the number field
      await vp.fill('[data-field=overhead-nb-pin]', String(pC.n));
      await vp.press('[data-field=overhead-nb-pin]', 'Enter');
      check('viewer: the Near # field anchors on that pin number', new RegExp(`^Near #${pC.n} `).test(await lab()), await lab());
      await vp.fill('[data-field=overhead-nb-pin]', '999');
      await vp.press('[data-field=overhead-nb-pin]', 'Enter');
      check('viewer: an unknown number leaves the anchor and says so', new RegExp(`^Near #${pC.n} `).test(await lab()) && /no issue #999/i.test(await vp.evaluate(() => document.querySelector('[data-overhead] .xo-status, [data-overhead-status]')?.textContent ?? document.body.textContent)));
      // the Issues tab's "Work near this": opens the plan in Nearby on the issue the detail shows
      await vp.click('[data-act=overhead-nearby]');
      await vp.evaluate(() => window.__xrayField.overhead.view.close());
      const shown = await vp.evaluate(() => document.querySelector('[data-issue-title]')?.textContent ?? '');
      const sn = /Check (\d+)/.exec(shown)?.[1];
      await vp.click('[data-act=fi-near-this]');
      await vp.waitForSelector('[data-overhead-nearby]:not([hidden])');
      check('viewer: "Work near this" in the issue details opens the plan in Nearby anchored on that issue', !!sn && new RegExp(`^Near #${sn} `).test(await lab()), `${shown} ${await lab()}`);
      await vp.click('[data-act=overhead-nb-next]');
      check('viewer: and it stays the anchor while flipping', !!sn && new RegExp(`^Near #${sn} `).test(await lab()));
    }
    await vp.click('[data-act=overhead-nearby]');
    check('viewer: Nearby turns off', (await nbv()).hidden === true);
  }
  // ------------------------------------------------------------ field progress: the export with the 4D plan, then the page offline
  const plan0 = await vp.evaluate(async () => {
    const sc = window.__xray4dSchedule;
    const [xer, cfg] = await Promise.all([fetch('/samples/fzk-haus.xer').then((r) => r.arrayBuffer()), fetch('/samples/fzk-haus.4d.json').then((r) => r.text())]);
    sc.load(new Uint8Array(xer), 'fzk-haus.xer');
    sc.loadConfig(cfg);
    sc.link();
    const p = sc.plan();
    return 'error' in p ? { error: p.error } : { n: p.elements.length };
  });
  check('the viewer has a 4D plan to take activities from', !!plan0.n, JSON.stringify(plan0));
  const noProg = await vp.evaluate(async () => (await window.__xrayField.overhead.view.exportHtml(false)).text);
  check('without the option the page has no Site progress block', !/id="xo-prog"/.test(noProg) && !/xo-prog-data/.test(noProg));
  await gear(vp);
  await vp.check('[data-field=overhead-progress]');
  const progExp = await vp.evaluate(async () => { const r = await window.__xrayField.overhead.view.exportHtml(false); return { name: r.name, text: r.text }; });
  check('with the option the page has the block, the data and the CSP still allows nothing', /id="xo-prog"/.test(progExp.text) && /id="xo-prog-data"/.test(progExp.text) && /default-src 'none'/.test(progExp.text));
  const PD = JSON.parse(/id="xo-prog-data"[^>]*>([\s\S]*?)<\/script>/.exec(progExp.text)[1]);
  check('the page data holds activities and the nearest ones per pin, and no device position', (PD.acts ?? PD.a ?? []).length > 3 && !/"(lat|lon|latitude|longitude)"/.test(JSON.stringify(PD).replace(/"xo-geo"/g, '')) , Object.keys(PD).join());
  const progFile = join(tmp, 'progress-' + progExp.name);
  writeFileSync(progFile, progExp.text);
  const preqs = [];
  const pctx0 = await browser.newContext({ viewport: { width: 1100, height: 1000 }, acceptDownloads: true });
  const pg = toolsAware(await pctx0.newPage());
  watch(pg, 'progress');
  pg.on('request', (r) => { if (!r.url().startsWith('data:')) preqs.push(r.url()); });
  await pg.goto(pathToFileURL(progFile).href);
  check('the file shows the Site progress block', (await pg.locator('#xo-prog').count()) === 1 && (await pg.locator('#xp-save').isDisabled()));
  // select a pin: the table page or the live page both set .xo-pin.sel
  await pg.locator('#xo-p1').evaluate((e) => e.scrollIntoView({ block: 'center' }));
  const pb = await pg.locator('#xo-p1').boundingBox();
  await pg.mouse.click(pb.x + pb.width / 2, pb.y + pb.height / 2);
  await pg.waitForFunction(() => document.querySelectorAll('#xp-near button').length > 0, null, { timeout: 5000 });
  const nearBtns = await pg.locator('#xp-near button').count();
  check('selecting a pin lists the nearest activities to mark (up to 6)', nearBtns >= 1 && nearBtns <= 6, String(nearBtns));
  // the progress block lives behind "About this file" in the field shell
  const openAbout = async () => { if ((await pg.locator('#xf-about-btn').count()) && !(await pg.locator('#xp-save').isVisible())) { await tools(pg); await pg.click('#xf-about-btn'); } };
  await openAbout();
  const code0 = await pg.locator('#xp-near button').first().getAttribute('data-c');
  await pg.locator('#xp-near button').first().click();
  await pg.fill('#xp-note', 'rebar done');
  await pg.click('button[data-s=installed]');
  const listed = await pg.locator('#xp-list li').count();
  check('Installed adds a mark to the list and enables saving', listed === 1 && !(await pg.locator('#xp-save').isDisabled()) && (await pg.textContent('#xp-list')).includes(code0), (await pg.textContent('#xp-list')).slice(0, 80));
  await pg.reload();
  check('the mark is kept by the page after a reload (localStorage)', (await pg.locator('#xp-list li').count()) === 1);
  await openAbout();
  const [dl] = await Promise.all([pg.waitForEvent('download'), pg.click('#xp-save')]);
  const dlPath = join(tmp, 'dl.progress.json');
  await dl.saveAs(dlPath);
  const dtext = readFileSync(dlPath, 'utf8');
  const dj = JSON.parse(dtext);
  check('Save gives a .progress.json under the page CSP: xray-progress/1, the mark, the note, no position', /\.progress\.json$/.test(dl.suggestedFilename()) && dj.schema === 'xray-progress/1' && dj.records.length === 1 && dj.records[0].target.id === code0 && dj.records[0].state === 'installed' && dj.records[0].note === 'rebar done' && !/"(lat|lon|latitude|longitude|gps|position|accuracy)"/i.test(dtext), dl.suggestedFilename() + ' ' + dtext.slice(0, 160));
  check('the page made no request but the file itself', preqs.every((u) => u.startsWith('file:')), preqs.join(' ').slice(0, 200));
  await pg.screenshot({ path: join(shots, 'progress-page.png'), fullPage: false });
  await pctx0.close();
  check('no page errors from the progress page', errors.filter((e) => e.startsWith('[progress')).length === 0, errors.filter((e) => e.startsWith('[progress')).slice(0, 2).join(' | '));

  await vctx.close();

  const G = geoOf(exp.text);
  const pinsOpen = G.pins.filter((p) => p.o);
  const P = (n) => G.pins.find((p) => p.n === n);
  check('the file embeds the transform and every issue\'s place', G.T.lat > 49 && G.T.rot === 20 && G.north === 20 && G.pins.length === 6 && G.pins.every((p) => typeof p.lat === 'number'), `${G.T.lat.toFixed(5)}, ${G.T.lon.toFixed(5)}`);
  const lat0 = G.pins[0].lat, lon0 = G.pins[0].lon;
  const at = (n, dEast = 0, dNorth = 0) => ({ latitude: P(n).lat + dNorth / mPerDegLat, longitude: P(n).lon + dEast / mPerDegLon(P(n).lat), accuracy: 6 });

  // ------------------------------------------------------------ the exported file, with a mocked position
  const requests = [];
  const open = async (opts = {}) => {
    const ctx = await browser.newContext({ viewport: opts.viewport ?? { width: 1100, height: 900 }, ...(opts.mobile ? { hasTouch: true, isMobile: true, deviceScaleFactor: 2 } : opts.dsf ? { deviceScaleFactor: opts.dsf } : {}), geolocation: opts.geo ?? at(1, 4, 3), permissions: opts.deny ? [] : ['geolocation', 'accelerometer', 'gyroscope', 'magnetometer'] });
    const page = toolsAware(await ctx.newPage());
    watch(page, opts.tag ?? 'file');
    page.on('request', (r) => { if (!r.url().startsWith('data:')) requests.push(r.url()); });
    if (opts.insecure) {
      await page.addInitScript(() => Object.defineProperty(window, 'isSecureContext', { value: false }));
      await page.route('http://site.test/plan.html', (route) => route.fulfill({ status: 200, contentType: 'text/html', body: exp.text }));
      await page.goto('http://site.test/plan.html');
    } else await page.goto(pathToFileURL(opts.file ?? file).href + (opts.read ? '' : '#update'));
    return { ctx, page };
  };
  const me = (page) => page.evaluate(() => { const g = document.getElementById('xo-me'); return g ? { x: Number(g.dataset.x), y: -Number(g.dataset.y), acc: Number(g.dataset.acc), cone: !!g.querySelector('path') } : null; });
  const msgs = (page) => page.evaluate(() => [...document.querySelectorAll('#xo-gps-msg li')].map((l) => l.textContent));
  const go = (page) => page.evaluate(() => document.getElementById('xo-nav-go').textContent);
  const tapPin = async (page, n) => {
    await closeTools(page);
    await page.locator(`#xo-p${n}`).evaluate((e) => e.scrollIntoView({ block: 'center' }));
    const b = await page.locator(`#xo-p${n}`).boundingBox();
    await page.mouse.click(b.x + b.width / 2, b.y + b.height / 2);
  };

  const { ctx, page } = await open({ tag: 'desktop' });
  check('the file starts with the plan and no position', (await page.locator('.xo-pin').count()) + (await page.locator('.xo-cluster').count()) > 0 && !(await me(page)));
  await page.click('#xo-gps-btn');
  await page.waitForSelector('#xo-dot');
  const m1 = await me(page);
  const wantPlan = await page.evaluate(([la, lo]) => XG.llToPlan((g => ({ lat: g.lat, lon: g.lon, rot: g.rotation, sc: g.scale, sx: g.shift[0], sy: g.shift[1] }))(XP.page.frame.georef), la, lo), [at(1, 4, 3).latitude, at(1, 4, 3).longitude]);
  check('the dot is where the position is on the plan, with its accuracy circle', Math.hypot(m1.x - wantPlan[0], m1.y - wantPlan[1]) < 0.01 && m1.acc === 6 && (await page.locator('#xo-acc').count()) === 1, JSON.stringify(m1));
  check('the dot is close to pin 1 (5 m)', Math.hypot(m1.x - P(1).x, m1.y - P(1).y) < 8);

  // distance and bearing to pin 2
  await tapPin(page, 2);
  const here = at(1, 4, 3);
  const wantD = hav(here.latitude, here.longitude, P(2).lat, P(2).lon);
  const t1 = await go(page);
  const dm = /^(\d+(?:\.\d)?) (m|km) ([NESW]{1,2}) \((\d+)°\)$/.exec(t1);
  check('selecting a pin shows distance and bearing from you', !!dm && Math.abs((dm[2] === 'km' ? 1000 : 1) * Number(dm[1]) - wantD) < 1.5, `${t1} vs ${wantD.toFixed(1)} m`);
  check('an arrow is drawn on the plan from you to it', (await page.locator('#xo-arrow').count()) === 1);
  check('the table row shows the same distance', (await page.textContent('#xo-r2 td.xg-d')) === t1.replace(/ \(\d+°\)$/, ''), await page.textContent('#xo-r2 td.xg-d'));
  // live: move 30 m towards pin 2's north-east and the distance changes
  await ctx.setGeolocation(at(1, 34, 33));
  await page.waitForFunction((old) => document.getElementById('xo-nav-go').textContent !== old, t1);
  const t2 = await go(page);
  const there = at(1, 34, 33);
  const wantD2 = hav(there.latitude, there.longitude, P(2).lat, P(2).lon);
  const dm2 = /^(\d+(?:\.\d)?) (m|km)/.exec(t2);
  check('the distance follows the device as it moves', !!dm2 && Math.abs(Number(dm2[1]) - wantD2) < 1.5 && t2 !== t1, `${t1} -> ${t2} vs ${wantD2.toFixed(1)}`);
  await ctx.setGeolocation(at(1, 4, 3));
  await page.waitForFunction((v) => document.getElementById('xo-nav-go').textContent === v, t1);

  // the direction funnel: which way the phone faces, green on the selected issue, wider with a poor compass, right when held sideways
  {
    const funnel = () => page.evaluate(() => {
      const g = document.getElementById('xo-funnel'), t = document.getElementById('xo-nav-turn');
      if (!g) return null;
      const m = g.querySelector('path').getScreenCTM(), l = document.getElementById('xo-arrow'), a = (x) => ((x % 360) + 360) % 360;
      // degrees on the screen, clockwise from up: the funnel, and the red line to the issue
      return { deg: a(Math.atan2(m.b, m.a) * 180 / Math.PI), line: l ? a(Math.atan2(l.x2.baseVal.value - l.x1.baseVal.value, -(l.y2.baseVal.value - l.y1.baseVal.value)) * 180 / Math.PI) : null, green: g.dataset.in === 'true', half: Number(g.dataset.half), text: t.firstChild?.textContent ?? '', src: t.dataset.src };
    });
    const face = async (h, more = {}) => { await page.evaluate(([x, m]) => { const e = new Event('deviceorientation'); Object.assign(e, { webkitCompassHeading: x, webkitCompassAccuracy: 10 }, m); window.dispatchEvent(e); }, [h, more]); await page.waitForTimeout(700); await page.evaluate(([x, m]) => { const e = new Event('deviceorientation'); Object.assign(e, { webkitCompassHeading: x, webkitCompassAccuracy: 10 }, m); window.dispatchEvent(e); }, [h, more]); await page.waitForTimeout(300); return funnel(); };
    const to = Number(/\((\d+)\D/.exec(await go(page))[1]);
    check('the distance reads like 13.2 m SE', /^\d+\.\d m (N|NE|E|SE|S|SW|W|NW) \(\d+°\)$/.test(await go(page)), await go(page));
    const on = await face(to), off = await face((to + 90) % 360), back = await face((to + 180) % 360);
    const gap = (a, b) => Math.abs(((a - b) % 360 + 540) % 360 - 180);
    check('facing the issue, the funnel lies on the red line and is green', on.green && gap(on.deg, on.line) < 1.5 && on.text === 'In the funnel: ahead of you' && on.src === 'facing', JSON.stringify(on));
    check('facing elsewhere it is not, and says what to do', !off.green && !back.green && gap(off.deg, off.line) > 88 && /Turn until the funnel is on the red line/.test(off.text), JSON.stringify([off, back]));
    const poor = await face((to + 30) % 360, { webkitCompassAccuracy: 40 }), none = await face((to + 30) % 360, { webkitCompassAccuracy: -1, webkitCompassHeading: 5 });
    check('a poor compass makes it wider; a reading that is no reading changes nothing', on.half === 18 && poor.half === 40 && poor.green && none.half === 40 && gap(none.deg, poor.deg) < 0.1, JSON.stringify([poor, none]));
    await page.evaluate(() => Object.defineProperty(screen, 'orientation', { configurable: true, value: { angle: 90 } }));
    const side = await face((to + 270) % 360);
    check('held sideways it still points the right way', side.green && gap(side.deg, side.line) < 1.5, JSON.stringify(side));
    await page.evaluate(() => { delete screen.orientation; });
    await page.evaluate(() => document.getElementById('xo-map').scrollIntoView());
    await face((to + 60) % 360); await page.screenshot({ path: join(shots, 'gps-funnel-off.png') });
    await face(to); await page.screenshot({ path: join(shots, 'gps-funnel-on.png') });
    // 60 readings a second must not redraw everything 60 times
    const many = await page.evaluate(async () => { let n = 0; const o = new MutationObserver(() => { n++; }); o.observe(document.getElementById('xo-table'), { childList: true, subtree: true, characterData: true }); const t = performance.now(); while (performance.now() - t < 1000) { const e = new Event('deviceorientation'); e.webkitCompassHeading = 100 + Math.random() * 4; window.dispatchEvent(e); await new Promise((r) => setTimeout(r, 8)); } o.disconnect(); return n; });
    check('a stream of readings changes the texts at most five times a second', many <= 7, String(many));
  }

  // next nearest open issue: the nearest to the position, then the next one
  const rank = pinsOpen.map((p) => ({ n: p.n, d: hav(here.latitude, here.longitude, p.lat, p.lon) })).sort((a, b) => a.d - b.d).map((x) => x.n);
  await page.click('#xo-r2'); // deselect pin 2: the nearest is then the nearest to the position
  check('a second tap on the row deselects', (await page.locator('.xo-pin.sel').count()) === 0);
  await page.click('#xf-next');
  const sel1 = await page.evaluate(() => Number(document.querySelector('.xo-pin.sel')?.dataset.n));
  await page.click('#xf-next');
  const sel2 = await page.evaluate(() => Number(document.querySelector('.xo-pin.sel')?.dataset.n));
  check('Next nearest open issue: the nearest open one first, then the next', sel1 === rank[0] && sel2 === rank[1] && !pinsOpen.every((p) => p.n !== sel1) && ![3, 6].includes(sel1) && ![3, 6].includes(sel2), `${rank.join(',')} got ${sel1}, ${sel2}`);

  // directions links
  const dir = await page.evaluate(() => ({ row: document.querySelector('#xo-r2 a.xg-dir').getAttribute('href'), nav: document.getElementById('xo-nav-dir').getAttribute('href') }));
  check('Directions links carry the issue\'s place (Google Maps web on desktop) and not the position', /google\.com\/maps\/dir\/\?api=1&destination=49\.\d+,8\.\d+/.test(dir.row) && dir.row.includes(`${P(2).lat.toFixed(5)}`) && !dir.row.includes(String(here.latitude).slice(0, 8)), dir.row);

  // accuracy and far
  await ctx.setGeolocation({ ...at(1, 4, 3), accuracy: 60 });
  await page.waitForFunction(() => /off by 60 m/.test(document.getElementById('xo-gps-msg').textContent));
  check('weak GPS is told', (await msgs(page)).some((t) => /^Weak GPS/.test(t)));
  await ctx.setGeolocation({ latitude: P(1).lat + 0.02, longitude: P(1).lon, accuracy: 8 });
  await page.waitForFunction(() => /km from the site/.test(document.getElementById('xo-gps-msg').textContent));
  const far = (await msgs(page)).find((t) => /km from the site/.test(t));
  check('far outside the plan: "you are N km from the site", no dot', /^You are 2\.\d km from the site/.test(far) && !(await me(page)), far.slice(0, 60));
  const t3 = await go(page);
  check('distance and direction still work from far away', /^2\.\d km [NESW]+ \(\d+°\)$/.test(t3), t3);
  await ctx.setGeolocation(at(1, 4, 3));
  await page.waitForSelector('#xo-dot');
  check('back on site the messages clear', !(await msgs(page)).some((t) => /km from the site|Weak GPS/.test(t)));

  // calibration: the GPS is 20 m east of where we really stand (at pin 1); stand at pin 1
  await ctx.setGeolocation(at(1, 20, 0));
  await page.waitForFunction((x) => Math.abs(Number(document.getElementById('xo-me')?.dataset.x) - x) > 10, P(1).x).catch(() => undefined);
  await tapPin(page, 1);
  const before = await me(page);
  check('before calibrating the dot is off the pin by about 20 m', Math.hypot(before.x - P(1).x, before.y - P(1).y) > 15, JSON.stringify(before));
  await inAbout(page, '#xo-here');
  const after = await me(page);
  check('"I\'m at this pin" puts the dot on the pin', Math.hypot(after.x - P(1).x, after.y - P(1).y) < 0.05, JSON.stringify(after));
  const calNow = () => page.evaluate(() => { const e = document.getElementById('xo-cal'); return { t: e.textContent, d: e.dataset.cal.split(' ').map(Number) }; });
  const calTxt = await calNow();
  check('the correction is told in plain words, and can be undone', calTxt.t === 'The dot is corrected at 1 pin.' && calTxt.d[0] === 1 && Math.hypot(calTxt.d[1], calTxt.d[2]) > 15 && calTxt.d[3] === 0 && !(await page.locator('#xo-calreset').isDisabled()), JSON.stringify(calTxt));
  // a second pin: stand at pin 4 while the plan is also turned by 12 degrees against the ground
  const raw1 = await page.evaluate(([la, lo]) => XG.llToPlan((g => ({ lat: g.lat, lon: g.lon, rot: g.rotation, sc: g.scale, sx: g.shift[0], sy: g.shift[1] }))(XP.page.frame.georef), la, lo), [at(1, 20, 0).latitude, at(1, 20, 0).longitude]);
  const ang = (12 * Math.PI) / 180;
  const dx4 = P(4).x - P(1).x, dy4 = P(4).y - P(1).y;
  const r4 = [raw1[0] + dx4 * Math.cos(ang) - dy4 * Math.sin(ang), raw1[1] + dx4 * Math.sin(ang) + dy4 * Math.cos(ang)];
  const ll4 = await page.evaluate(([x, y]) => XG.planToLL((g => ({ lat: g.lat, lon: g.lon, rot: g.rotation, sc: g.scale, sx: g.shift[0], sy: g.shift[1] }))(XP.page.frame.georef), x, y), r4);
  const prevX = (await me(page)).x;
  await ctx.setGeolocation({ latitude: ll4[0], longitude: ll4[1], accuracy: 5 });
  await page.waitForFunction((x) => Math.abs(Number(document.getElementById('xo-me').dataset.x) - x) > 1, prevX);
  await tapPin(page, 4);
  await inAbout(page, '#xo-here');
  const cal2 = await calNow();
  const m4 = await me(page);
  check('two pins also fix the rotation', cal2.t === 'The dot is corrected at 2 pins.' && Math.abs(cal2.d[3]) > 5 && Math.hypot(m4.x - P(4).x, m4.y - P(4).y) < 0.05, JSON.stringify(cal2));
  await page.screenshot({ path: join(shots, 'gps-calibrated.png') });
  // reload: the calibration is kept for this file, then reset
  await ctx.setGeolocation(at(1, 20, 0));
  await page.reload();
  await page.waitForSelector('#xo-gps-btn');
  check('the calibration is kept in the page for the session (localStorage)', (await calNow()).d[0] === 2);
  await inAbout(page, '#xo-calreset');
  check('Undo the correction clears it', /^Is the dot in the wrong place/.test((await calNow()).t) && (await page.locator('#xo-calreset').isDisabled()));
  const stored = await page.evaluate(() => Object.keys(localStorage).filter((k) => k.startsWith('xo-cal:')).length);
  check('and removes what was stored', stored === 0, String(stored));

  // screenshot desktop with a selection
  await page.click('#xo-gps-btn');
  await page.waitForSelector('#xo-dot');
  await tapPin(page, 2);
  await page.screenshot({ path: join(shots, 'gps-desktop.png') });
  // follow me
  await page.click('#xo-follow');
  check('Follow me is on', (await page.getAttribute('#xo-follow', 'aria-pressed')) === 'true');
  const c0 = await me(page);
  await ctx.setGeolocation(at(1, 12, 9));
  await page.waitForFunction((x) => Math.abs(Number(document.getElementById('xo-me').dataset.x) - x) > 1, c0.x);
  const vbc = await page.evaluate(() => { const v = document.getElementById('xo-live').getAttribute('viewBox').split(' ').map(Number); const g = document.getElementById('xo-me'); return [v[0] + v[2] / 2 - Number(g.dataset.x), v[1] + v[3] / 2 - Number(g.dataset.y), v[2]]; });
  check('Follow me keeps the dot in the middle', Math.abs(vbc[0]) < 0.5 && Math.abs(vbc[1]) < 0.5 && vbc[2] < 120, JSON.stringify(vbc));
  await ctx.close();

  // ------------------------------------------------------------ a walk: course, trail, funnel, clusters, Heading up
  {
    const w = await open({ tag: 'walk', geo: at(1, 0, 0), viewport: { width: 1100, height: 900 } });
    const wp = w.page;
    const course = () => wp.evaluate(() => { const g = document.getElementById('xo-me'); return g && g.dataset.course !== undefined ? Number(g.dataset.course) : null; });
    const trailN = () => wp.evaluate(() => Number(document.getElementById('xo-trail')?.dataset.n ?? 0));
    const turn = () => wp.evaluate(() => { const t = document.getElementById('xo-nav-turn'); return { text: t.firstChild?.textContent ?? '', in: t.dataset.in === 'true', green: document.getElementById('xo-funnel')?.dataset.in === 'true', how: t.dataset.src ?? '' }; });
    await wp.click('#xo-gps-btn');
    await wp.waitForSelector('#xo-dot');
    check('one fix gives a dot and no course arrow yet', (await course()) === null && (await wp.locator('#xo-course').count()) === 0);
    // a walk east, five fixes 5 m apart (accuracy 3 m), with jitter of 1 m in between that must not turn the course
    const path = [];
    for (let k = 1; k <= 5; k++) path.push(at(1, 5 * k, 0));
    for (const f of path) {
      await w.ctx.setGeolocation({ ...f, accuracy: 3 });
      await wp.waitForTimeout(250);
      await w.ctx.setGeolocation({ latitude: f.latitude + 1 / mPerDegLat, longitude: f.longitude, accuracy: 3 });
      await wp.waitForTimeout(150);
    }
    const c1 = await course();
    check('the course arrow points the way walked (east, jitter ignored)', c1 !== null && Math.abs(c1 - 90) < 6 && (await wp.locator('#xo-course').count()) === 1, String(c1));
    const tn = await trailN();
    check('the trail holds the positions walked (5 to 30), in memory only', tn >= 5 && tn <= 30 && !(await wp.evaluate(() => JSON.stringify(Object.assign({}, localStorage)))).includes('trail'), String(tn));
    // select pin 2 and check the funnel against the bearing from the last fix
    await tapPin(wp, 2);
    await wp.waitForSelector('#xo-p2.sel');
    const last = path[path.length - 1];
    const brg = (a, b, c, d) => { const r = Math.PI / 180, p1 = a * r, p2 = c * r, dl = (d - b) * r; return ((Math.atan2(Math.sin(dl) * Math.cos(p2), Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl)) / r) + 360) % 360; };
    const want = ((brg(last.latitude + 1 / mPerDegLat, last.longitude, P(2).lat, P(2).lon) - c1 + 540) % 360) - 180;
    const t1 = await turn();
    check('without a compass the funnel opens the way you walk', t1.how === 'walking' && t1.in === Math.abs(want) <= 25 && t1.green === t1.in, `${JSON.stringify(t1)} wanted ${want.toFixed(0)}`);
    // walk on toward the pin: the text changes as the position moves
    const before = (await go(wp));
    await w.ctx.setGeolocation({ ...at(2, 0, -8), accuracy: 3 });
    await wp.waitForFunction((v) => document.getElementById('xo-nav-go').textContent !== v, before);
    await wp.waitForTimeout(200);
    const t2 = await turn();
    const say = await go(wp);
    check('the distance updates live, and the text agrees with the funnel', say !== before && t2.in === t2.green && (t2.in ? /^In the funnel/ : /^Turn until/).test(t2.text), `${before} -> ${say}, ${JSON.stringify(t2)}`);
    await w.ctx.setGeolocation({ ...at(2, 0, -2), accuracy: 3 });
    await wp.waitForFunction((v) => document.getElementById('xo-nav-go').textContent !== v, say);
    check('next to the issue it says to look around', /^Close by: look around/.test((await turn()).text), JSON.stringify(await turn()));
    await wp.screenshot({ path: join(shots, 'gps-walk.png') });

    // clusters: zoom out and the pins merge, zoom in and they split; the selected pin is never inside one
    await wp.click('#xo-r4 td:nth-child(5)');
    await wp.waitForTimeout(600);
    const wheel = (dy, n) => wp.evaluate(([d, k]) => { const m = document.getElementById('xo-map'), r = m.getBoundingClientRect(); for (let i = 0; i < k; i++) m.dispatchEvent(new WheelEvent('wheel', { deltaY: d, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2, bubbles: true, cancelable: true })); }, [dy, n]);
    await wp.evaluate(() => document.getElementById('xo-map').scrollIntoView());
    const state = () => wp.evaluate(() => ({
      clusters: [...document.querySelectorAll('.xo-cluster')].map((c) => c.dataset.ns.split(',').map(Number)),
      hidden: [...document.querySelectorAll('.xo-pin.cl')].map((p) => Number(p.dataset.n)),
      shown: [...document.querySelectorAll('.xo-pin:not(.cl)')].map((p) => Number(p.dataset.n)),
      sel: Number(document.querySelector('.xo-pin.sel')?.dataset.n),
    }));
    await wheel(300, 14);
    const out = await state();
    check('zoomed out: pins merge into count bubbles', out.clusters.length >= 1 && out.hidden.length >= 2, JSON.stringify(out));
    check('every pin is in a bubble or shown, once; the selected pin is shown and in no bubble', out.hidden.length + out.shown.length === 6 && out.clusters.flat().length === out.hidden.length && out.shown.includes(out.sel) && !out.clusters.flat().includes(out.sel) && (await wp.locator('.xo-pins > .xo-pin').last().getAttribute('data-n')) === String(out.sel), JSON.stringify(out));
    check('the table keeps every issue as a row (per issue, not per bubble)', (await wp.locator('#xo-table tbody tr').count()) === 6);
    await wp.screenshot({ path: join(shots, 'gps-clusters.png') });
    // deselect (the selected pin is drawn over the bubble at this zoom), then the pin joins the bubble
    await wp.evaluate(() => document.querySelector('#xo-r4 td').click());
    check('deselected, the pin joins the bubble: six in one', (await state()).clusters.flat().length === 6);
    const bubble = await wp.locator('.xo-cluster').first().boundingBox();
    const s0 = await wp.evaluate(() => document.getElementById('xo-live').getAttribute('viewBox').split(' ')[2]);
    await wp.mouse.click(bubble.x + bubble.width / 2, bubble.y + bubble.height / 2);
    const s1 = await wp.evaluate(() => document.getElementById('xo-live').getAttribute('viewBox').split(' ')[2]);
    check('a tap on a bubble zooms in to its issues', Number(s1) < Number(s0) * 0.7, `${s0} -> ${s1}`);
    await wheel(-300, 25);
    const inn = await state();
    check('zoomed in: the bubbles split into pins', inn.clusters.length === 0 && inn.hidden.length === 0, JSON.stringify(inn));

    // Heading up: no compass here, so the map turns by the walking direction; pins and labels stay upright
    await wp.click('#xo-fit');
    await wp.click('#xo-hup');
    const north = await wp.evaluate(() => XP.page.frame.georef.rotation);
    const rot = await wp.evaluate(() => Number(document.getElementById('xo-map').dataset.rot));
    const c2 = await course();
    const wantRot = (((north - c2) % 360) + 540) % 360 - 180;
    check('Heading up turns the map by the walking direction (no compass)', (await wp.getAttribute('#xo-hup', 'aria-pressed')) === 'true' && Math.abs(rot - wantRot) < 3, `rot ${rot} want ${wantRot} course ${c2}`);
    const angles = await wp.evaluate(() => {
      const ang = (el) => { const m = el.getScreenCTM(); return Math.round((Math.atan2(m.b, m.a) * 180) / Math.PI * 10) / 10; };
      return { map: ang(document.getElementById('xo-rot')), pin: ang(document.querySelector('.xo-pin .xo-u')), rose: ang(document.getElementById('xo-rose')), arrow: ang(document.getElementById('xo-course')) };
    });
    check('the plan is turned, the pins stay upright', Math.abs(angles.map - rot) < 0.6 && Math.abs(angles.pin) < 0.6, JSON.stringify(angles));
    check('with Heading up the course arrow points up the screen', Math.abs(((angles.arrow + 540) % 360) - 180) < 4 || Math.abs(angles.arrow) < 4, JSON.stringify(angles));
    await wp.screenshot({ path: join(shots, 'gps-headingup.png') });
    // a compass reading takes over, and the rose shows the way the device faces
    await wp.evaluate(() => window.dispatchEvent(new DeviceOrientationEvent('deviceorientationabsolute', { alpha: 0, beta: 0, gamma: 0, absolute: true })));
    await wp.waitForTimeout(100);
    check('a compass reading shows the facing wedge on the rose', (await wp.getAttribute('#xo-face', 'visibility')) === 'visible');
    await wp.click('#xo-hup');
    check('turning Heading up off returns to north up', Number(await wp.getAttribute('#xo-map', 'data-rot')) === 0);
    await w.ctx.close();
  }


  // ------------------------------------------------------------ Nearby on the page: the anchor, the radius, flipping, live updates, privacy, the phone
  {
    const fix0 = at(1, 3.7, 2.3); // not on a pin: a Directions link holds the place of a pin, never the fix
    const llOf = (n) => ({ lat: P(n).lat, lon: P(n).lon });
    const fromFix = (f) => G.pins.map((p) => ({ n: p.n, d: hav(f.latitude, f.longitude, p.lat, p.lon), b: brgDeg(f.latitude, f.longitude, p.lat, p.lon) })).sort((a, b) => a.d - b.d || a.n - b.n);
    const fromPin = (a) => G.pins.filter((p) => p.n !== a).map((p) => ({ n: p.n, d: hav(P(a).lat, P(a).lon, p.lat, p.lon), b: brgDeg(P(a).lat, P(a).lon, p.lat, p.lon) })).sort((x, y) => x.d - y.d || x.n - y.n);
    const w = await open({ tag: 'nearby', geo: fix0, viewport: { width: 1280, height: 900 } });
    const np = w.page;
    const st = () => np.evaluate(() => ({
      hidden: document.getElementById('xo-nb').hidden, mode: document.getElementById('xo-nb').dataset.mode, count: document.getElementById('xo-nb-count').textContent,
      pos: document.getElementById('xo-nb-pos').textContent, dir: document.getElementById('xo-nb-dir').textContent, anchor: document.getElementById('xo-nb-anchor').textContent,
      sel: Number(document.querySelector('.xo-pin.sel')?.dataset.n), r: document.querySelector('.xg-chip[aria-pressed=true]')?.dataset.r,
      chips: [...document.querySelectorAll('.xg-chip')].map((b) => b.dataset.r).join(','), ring: Number(document.getElementById('xo-ring')?.dataset.n ?? 0),
      circle: !!document.getElementById('xo-nbr'), same: document.getElementById('xo-nb-same').disabled, meOn: document.getElementById('xo-nb-me').getAttribute('aria-pressed'),
      thisOn: document.getElementById('xo-nb-this').getAttribute('aria-pressed'), turn: document.getElementById('xo-nb-turn').textContent,
    }));
    await np.click('#xo-nb-btn');
    const noFix = await st();
    check('Nearby without a fix and no issue shown: it says what to do, Prev and Next are off', !noFix.hidden && noFix.mode === '' && /Select an issue, or press You are here/.test(noFix.anchor) && (await np.locator('#xo-nb-next').isDisabled()), JSON.stringify(noFix));
    await np.click('#xo-gps-btn');
    await np.waitForSelector('#xo-dot');
    await np.waitForFunction(() => document.getElementById('xo-nb').dataset.mode === 'me');
    const me0 = await st();
    const near = fromFix(fix0);
    const within = (r) => near.filter((x) => x.d <= r).length;
    check('with a fix the anchor is "me": it is shown, Near me is on, the chips are 10, 25, 50, 100 and 25 is on', me0.mode === 'me' && me0.meOn === 'true' && me0.thisOn === 'false' && /Near you/.test(me0.anchor) && me0.chips === '10,25,50,100' && me0.r === '25' && me0.circle, JSON.stringify(me0));
    check('the count reads "N within 25 m" and matches the haversine distances', me0.count === `${within(25)} within 25 m`, `${me0.count} vs ${within(25)}: ${near.map((x) => x.n + ':' + x.d.toFixed(1))}`);
    check('same level is off and disabled for the device anchor', me0.same === true);
    await npo(np, 'click', '.xg-chip[data-r="10"]');
    const c10 = await st();
    await npo(np, 'click', '.xg-chip[data-r="100"]');
    const c100 = await st();
    check('the radius chips change the count (10 m, 100 m)', c10.count === `${within(10)} within 10 m` && c100.count === `${within(100)} within 100 m` && c100.r === '100', `${c10.count} / ${c100.count}`);
    // flip three times: distance order
    const flips = [];
    for (let k = 0; k < 3; k++) { await np.click('#xo-nb-next'); flips.push(await st()); }
    const want = near.filter((x) => x.d <= 100).slice(0, 3);
    check('Next three times selects the issues in distance order', JSON.stringify(flips.map((f) => f.sel)) === JSON.stringify(want.map((x) => x.n)), `${flips.map((f) => f.sel)} vs ${want.map((x) => x.n)}`);
    check('"k of N" is shown', flips.map((f) => f.pos).join('|') === [1, 2, 3].map((k) => `${k} of ${within(100)}`).join('|'), flips.map((f) => f.pos).join('|'));
    const dm = /^(\d+\.\d) m ([NESW]{1,2})$/.exec(flips[2].dir);
    check('distance and compass direction from the anchor ("18.0 m NE")', !!dm && Math.abs(Number(dm[1]) - want[2].d) <= 1.6 && dm[2] === ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'][Math.round(want[2].b / 45) % 8], `${flips[2].dir} vs ${want[2].d.toFixed(1)} m ${want[2].b.toFixed(0)}`);
    check('the selected pin is ringed', flips[2].ring === flips[2].sel, String(flips[2].ring));
    const wv = await np.evaluate(() => { const v = document.getElementById('xo-live').getAttribute('viewBox').split(' ').map(Number); return v; });
    const pinPlan = P(flips[2].sel);
    check('the map is centred on the shown issue', Math.abs(wv[0] + wv[2] / 2 - pinPlan.x) < 0.01 && Math.abs(wv[1] + wv[3] / 2 + pinPlan.y) < 0.01, JSON.stringify(wv));
    // the wrap
    const N = within(100);
    for (let k = 3; k < N; k++) await np.click('#xo-nb-next');
    const last = await st();
    await np.click('#xo-nb-next');
    const wrapped = await st();
    check('Next after the last wraps to the first', last.pos === `${N} of ${N}` && wrapped.pos === `1 of ${N}`, `${last.pos} -> ${wrapped.pos}`);
    await np.click('#xo-nb-prev');
    check('Prev from the first wraps to the last', (await st()).pos === `${N} of ${N}`);
    // keys and swipe
    await np.keyboard.press('ArrowRight');
    const k1 = await st();
    await np.keyboard.press(']');
    const k2 = await st();
    await np.keyboard.press('ArrowLeft');
    const k3 = await st();
    await np.keyboard.press('[');
    const k4 = await st();
    check('arrow keys and [ ] flip, once per press', [k1.pos, k2.pos, k3.pos, k4.pos].join('|') === [`1 of ${N}`, `${Math.min(2, N)} of ${N}`, `1 of ${N}`, `${N} of ${N}`].join('|'), [k1.pos, k2.pos, k3.pos, k4.pos].join('|'));
    const swipe = (dx) => np.evaluate((d) => { const b = document.getElementById('xo-nb'); const r = b.getBoundingClientRect(); const ev = (t, x) => new PointerEvent(t, { pointerType: 'touch', pointerId: 9, clientX: x, clientY: r.top + 30, bubbles: true }); b.dispatchEvent(ev('pointerdown', r.left + 200)); b.dispatchEvent(ev('pointerup', r.left + 200 + d)); }, dx);
    await swipe(-120);
    const s1 = await st();
    await swipe(120);
    const s2 = await st();
    await swipe(30);
    const s3 = await st();
    check('a swipe left is Next, a swipe right is Prev, a short one does nothing', s1.pos === `1 of ${N}` && s2.pos === `${N} of ${N}` && s3.pos === s2.pos, [s1.pos, s2.pos, s3.pos].join('|'));
    // live: the fix moves a little (under 3 m): the shown issue stays selected and the order is kept; then far: still selected
    const shown = (await st()).sel;
    await w.ctx.setGeolocation({ ...fix0, latitude: fix0.latitude + 1 / mPerDegLat });
    await np.waitForTimeout(400);
    const lv1 = await st();
    await w.ctx.setGeolocation({ ...fix0, latitude: fix0.latitude + 6 / mPerDegLat, longitude: fix0.longitude + 5 / mPerDegLon(fix0.latitude) });
    await np.waitForTimeout(400);
    const lv2 = await st();
    check('walking keeps the shown issue selected', lv1.sel === shown && lv2.sel === shown, `${shown} ${lv1.sel} ${lv2.sel}`);
    check('the count follows the walk', lv2.count === `${fromFix({ ...fix0, latitude: fix0.latitude + 6 / mPerDegLat, longitude: fix0.longitude + 5 / mPerDegLon(fix0.latitude) }).filter((x) => x.d <= 100).length} within 100 m`, lv2.count);
    await w.ctx.setGeolocation(fix0);
    await np.waitForTimeout(300);
    // Near this: the shown issue is the anchor; Near me goes back
    const showing = (await st()).sel;
    await npo(np, 'click', '#xo-nb-this');
    const t0 = await st();
    const ord = fromPin(showing);
    check('Near this: the anchor is the shown issue, named in the anchor line, with its radius circle', t0.mode === 'this' && t0.thisOn === 'true' && new RegExp(`^Near #${showing} `).test(t0.anchor) && t0.circle, JSON.stringify(t0));
    check('Near this: the count is from the issue (plan distances)', t0.count === `${ord.filter((x) => x.d <= 100).length} within 100 m`, `${t0.count} vs ${ord.filter((x) => x.d <= 100).length}`);
    await np.click('#xo-nb-next');
    const t1 = await st();
    check('Near this: Next goes to the nearest other issue; its direction is from the anchor issue', t1.sel === ord[0].n && /^\d+ m [NESW]{1,2}$/.test(t1.dir) && Math.abs(Number(/^(\d+)/.exec(t1.dir)[1]) - ord[0].d) <= 1.6, `${t1.sel} ${t1.dir} vs ${ord[0].n} ${ord[0].d.toFixed(1)}`);
    const walked = [];
    for (let k = 0; k < ord.length + 1; k++) { await np.click('#xo-nb-next'); walked.push((await st()).sel); }
    check('Near this: the anchor issue is not in its own list', walked.length > 1 && !walked.includes(showing), JSON.stringify(walked));
    await npo(np, 'click', '.xg-chip[data-r="10"]');
    const t2 = await st();
    check('Near this: the radius changes the list', t2.count === `${ord.filter((x) => x.d <= 10).length} within 10 m`, t2.count);
    check('same level is disabled when the issue has no level', t2.same === true);
    await npo(np, 'click', '#xo-nb-me');
    const back = await st();
    check('Near me switches back to the device', back.mode === 'me' && back.meOn === 'true', JSON.stringify(back));
    // the privacy: the device position is in no storage and in no attribute or text of the DOM
    const leak = await np.evaluate(([la, lo]) => {
      const keys = [la.toFixed(5), lo.toFixed(5), la.toFixed(6), lo.toFixed(6)];
      const hay = [];
      for (const st of [localStorage, sessionStorage]) for (let i = 0; i < st.length; i++) hay.push(['storage', st.key(i), st.getItem(st.key(i))]);
      for (const e of document.querySelectorAll('*')) { if (e.tagName === 'SCRIPT') continue; for (const a of e.attributes) hay.push(['attr', a.name, a.value]); }
      hay.push(['text', 'body', document.body.innerText], ['url', 'url', location.href], ['title', 'title', document.title]);
      return hay.filter((h) => keys.some((k) => String(h[2]).includes(k) || String(h[1]).includes(k))).map((h) => h.slice(0, 2).join(':'));
    }, [fix0.latitude, fix0.longitude]);
    const nbStore = await np.evaluate(() => [...Object.keys(localStorage), ...Object.keys(sessionStorage)].filter((k) => !/^xo-(cal|layout)/.test(k)));
    const keys5 = [fix0.latitude.toFixed(5), fix0.longitude.toFixed(5)];
    check('privacy: (the check can see a leak: the fix is not a pin\'s place)', G.pins.every((p) => !keys5.some((k) => String(p.lat).includes(k) || String(p.lon).includes(k))));
    check('privacy: the device position is in no storage, URL, attribute or text; Nearby stores nothing', leak.length === 0 && nbStore.length === 0, JSON.stringify([leak, nbStore]));
    await np.screenshot({ path: join(shots, 'gps-nearby-desktop.png') });
    await w.ctx.close();
  }

  // ------------------------------------------------------------ Nearby on the page: the anchor chosen directly (nearPin, long-press, right-click, the number)
  {
    const fix0 = at(1, 3.7, 2.3);
    const fromPin = (a) => G.pins.filter((p) => p.n !== a).map((p) => ({ n: p.n, d: hav(P(a).lat, P(a).lon, p.lat, p.lon) })).sort((x, y) => x.d - y.d || x.n - y.n);
    const w = await open({ tag: 'nearpin', file: fileNP, geo: fix0, viewport: { width: 1280, height: 900 } });
    const np = w.page;
    const lab = () => np.evaluate(() => document.getElementById('xo-nb-anchor').textContent);
    const info = () => np.evaluate(() => ({ hidden: document.getElementById('xo-nb').hidden, mode: document.getElementById('xo-nb').dataset.mode, sel: Number(document.querySelector('.xo-pin.sel')?.dataset.n), rings: document.querySelectorAll('#xo-nbring circle, .xo-nbanchor circle').length, ring26: !!document.querySelector('circle[r="26"]'), anchor: document.getElementById('xo-nb-anchor').textContent, pos: document.getElementById('xo-nb-pos').textContent }));
    await np.waitForTimeout(300);
    const i0 = await info();
    check('nearPin: the page starts in Nearby on that anchor ("Near #4 title") with its own ring, nothing selected', !i0.hidden && i0.mode === 'this' && /^Near #4 \S/.test(i0.anchor) && i0.ring26 && !i0.sel, JSON.stringify(i0));
    await np.click('#xo-nb-next');
    await np.click('#xo-nb-next');
    const i2 = await info();
    const want = fromPin(4);
    check('nearPin: flipping walks the list from the anchor and the anchor stays "Near #4"', /^Near #4 /.test(i2.anchor) && i2.pos.startsWith('2 of') && i2.sel === want[1]?.n, JSON.stringify([i2, want.slice(0, 3)]));
    const press = async (n, hold, button) => {
      await np.evaluate(() => document.getElementById('xo-fit').click()); // the list column narrows the plan: fit it so the pin is in view
      await np.locator(`#xo-p${n}`).evaluate((e) => e.scrollIntoView({ block: 'center' }));
      const b = await np.locator(`#xo-p${n}`).boundingBox();
      await np.mouse.move(b.x + b.width / 2, b.y + b.height / 2);
      if (button === 'right') { await np.mouse.click(b.x + b.width / 2, b.y + b.height / 2, { button: 'right' }); return; }
      await np.mouse.down();
      await np.waitForTimeout(hold);
      await np.mouse.up();
    };
    const menu = () => np.evaluate(() => { const m = document.getElementById('xo-nb-menu'); return { hidden: m.hidden, text: document.getElementById('xo-nb-menu-go').textContent }; });
    const before = (await info()).sel;
    await press(2, 750);
    const m1 = await menu();
    check('page: a long press on a pin offers "Work near #2 title" and does not select it', !m1.hidden && m1.text.startsWith('Work near #2 ') && (await info()).sel === before, JSON.stringify([m1, before]));
    await np.click('#xo-nb-menu-go');
    check('page: Work near this anchors on the pressed pin; the label names it; the anchor stays while flipping', /^Near #2 \S/.test(await lab()) && (await np.evaluate(() => document.getElementById('xo-nb').dataset.mode)) === 'this', await lab());
    await np.click('#xo-nb-next');
    check('page: the anchor stays "Near #2" after a flip', /^Near #2 /.test(await lab()));
    await press(3, 0, 'right');
    const m2 = await menu();
    check('page: right-click on a pin offers the menu', !m2.hidden && m2.text.startsWith('Work near #3 '), JSON.stringify(m2));
    await np.keyboard.press('Escape');
    check('page: Escape closes the menu, the anchor is unchanged', (await menu()).hidden && /^Near #2 /.test(await lab()));
    await press(3, 0, 'right');
    await np.click('#xo-nb-menu-go');
    check('page: choosing it anchors on #3', /^Near #3 /.test(await lab()), await lab());
    await npo(np, 'fill', '#xo-nb-pin', '5');
    await np.press('#xo-nb-pin', 'Enter');
    check('page: the Near # field anchors on that number', /^Near #5 /.test(await lab()), await lab());
    await np.click('#xo-nb-next');
    await np.click('#xo-nb-prev');
    check('page: and the anchor stays "Near #5" while flipping', /^Near #5 /.test(await lab()));
    await npo(np, 'fill', '#xo-nb-pin', '99');
    await np.press('#xo-nb-pin', 'Enter');
    check('page: an unknown number leaves the anchor and says so', /^Near #5 /.test(await lab()) && /no issue #99/i.test(await np.evaluate(() => document.body.textContent)));
    const store = await np.evaluate(() => JSON.stringify([Object.keys(localStorage).map((k) => localStorage.getItem(k)), location.href]));
    const k5 = [fix0.latitude.toFixed(5), fix0.longitude.toFixed(5)];
    check('privacy: anchoring by pin puts no device position in storage or the URL', !k5.some((k) => store.includes(k)), store.slice(0, 120));
    await np.screenshot({ path: join(shots, 'gps-nearby-anchor.png') });
    await w.ctx.close();
  }

  // ------------------------------------------------------------ the phone (WP4 shell, WP5 one Next bar): iPhone 13 portrait and landscape
  const fxAfter = process.env.FX_AFTER || shots;
  const farAway = { latitude: P(1).lat - 72, longitude: P(1).lon, accuracy: 8 }; // about 8,000 km south of the pins
  const audit = (pg) => pg.evaluate(() => {
    const vis = (e) => { const r = e.getBoundingClientRect(), c = getComputedStyle(e); return r.width > 0 && r.height > 0 && c.visibility !== 'hidden' && c.display !== 'none' && r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth; };
    const tap = [...document.querySelectorAll('button, a[href], input:not([type=hidden]), select, summary, textarea, [role=button], [role=menuitem], #xo-table tbody tr')].filter(vis)
      .map((e) => { const r = e.getBoundingClientRect(); return { id: e.id || e.className || e.tagName, w: Math.round(r.width), h: Math.round(r.height) }; }).filter((x) => x.w < 44 || x.h < 44);
    const txt = [];
    for (const e of document.body.querySelectorAll('*')) {
      if (e.closest('svg, script, style, template') || !vis(e)) continue;
      if (![...e.childNodes].some((n) => n.nodeType === 3 && n.nodeValue.trim())) continue;
      const f = parseFloat(getComputedStyle(e).fontSize);
      if (f < 12) txt.push({ id: e.id || e.className || e.tagName, f, t: e.textContent.trim().slice(0, 20) });
    }
    return { tap, txt, sh: document.documentElement.scrollHeight, ih: innerHeight, sw: document.documentElement.scrollWidth, iw: innerWidth };
  });
  const pairs = (pg) => pg.evaluate(() => {
    const vis = (e) => { const r = e.getBoundingClientRect(), c = getComputedStyle(e); return r.width > 0 && r.height > 0 && c.visibility !== 'hidden' && c.display !== 'none'; };
    const bs = [...document.querySelectorAll('button')].filter(vis).map((b) => b.textContent.replace(/[^A-Za-z]/g, ''));
    return { prev: bs.filter((t) => /^Prev(ious)?$/.test(t)).length, next: bs.filter((t) => /^Next(nearest.*)?$/.test(t)).length };
  });
  const rect = (pg, sel) => pg.evaluate((q) => { const e = document.querySelector(q); if (!e) return null; const r = e.getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height, b: r.bottom }; }, sel);
  const selNow = (pg) => pg.evaluate(() => { const e = document.querySelector('.xo-pin.sel'); return e ? Number(e.dataset.n) : null; });
  {
    // portrait, GPS on, a warning showing (the fix is 60 m wide)
    const ph = await open({ mobile: true, viewport: { width: 390, height: 844 }, tag: 'phone', geo: { ...at(1, 3.7, 2.3), accuracy: 60 } });
    const pp = ph.page;
    await pp.waitForSelector('#xf-next');
    // no fix yet: Next walks every issue in level and number order
    const walk = [];
    for (let k = 0; k < G.pins.length + 1; k++) { await pp.click('#xf-next'); walk.push(await selNow(pp)); }
    const wantOrder = await pp.evaluate(() => [...window.XO.pins].sort((a, b) => (a.lv || '￿').localeCompare(b.lv || '￿', undefined, { numeric: true }) || a.n - b.n).map((p) => p.n));
    check('phone, no position: Next walks all issues in level and number order, then wraps', JSON.stringify(walk.slice(0, -1)) === JSON.stringify(wantOrder) && walk.at(-1) === wantOrder[0], `${walk.join(',')} want ${wantOrder.join(',')}`);
    await pp.click('#xf-loc');
    await pp.waitForSelector('#xo-dot');
    await pp.waitForFunction(() => document.querySelectorAll('#xo-gps-msg li').length > 0);
    if (await pp.locator('#xf-sh-x').isVisible()) await pp.click('#xf-sh-x');
    const warn = await pp.evaluate(() => { const li = document.querySelector('#xo-gps-msg li'); if (!li) return null; const r = li.getBoundingClientRect(); return { t: li.textContent.slice(0, 60), shown: r.height > 0 && r.bottom > 0 }; });
    const mp = await rect(pp, '#xo-map');
    const a0 = await audit(pp);
    check('phone portrait, GPS on and a warning showing: the plan top is at 48 px or less and fills 60% of the screen (the list card and the Next bar of Update mode have the rest)', !!warn?.shown && mp.y <= 48 && mp.h >= 0.6 * 844, JSON.stringify([warn, mp.y, Math.round(mp.h)]));
    check('phone portrait: the page does not scroll (scrollHeight equals innerHeight, no sideways scroll)', a0.sh === a0.ih && a0.sw <= a0.iw, JSON.stringify([a0.sh, a0.ih, a0.sw, a0.iw]));
    check('phone portrait: no tappable element under 44 px and no text under 12 px', a0.tap.length === 0 && a0.txt.length === 0, JSON.stringify([a0.tap.slice(0, 4), a0.txt.slice(0, 4)]));
    check('phone portrait: exactly one pair of Prev and Next', JSON.stringify(await pairs(pp)) === '{"prev":1,"next":1}', JSON.stringify(await pairs(pp)));
    await pp.screenshot({ path: join(fxAfter, 'phone-portrait.png') });
    // select one: the sheet opens, the plan keeps its place, the same audit holds
    await pp.evaluate(() => window.XO.select(2));
    await pp.waitForTimeout(400);
    const a1 = await audit(pp);
    const mp1 = await rect(pp, '#xo-map');
    check('phone portrait with an issue selected: no page scroll, no small target, no small text, one Prev and Next', a1.sh === a1.ih && a1.tap.length === 0 && a1.txt.length === 0 && JSON.stringify(await pairs(pp)) === '{"prev":1,"next":1}' && mp1.y <= 48, JSON.stringify([a1.sh, a1.ih, a1.tap.slice(0, 4), a1.txt.slice(0, 4), mp1.y]));
    await pp.screenshot({ path: join(fxAfter, 'phone-portrait-selected.png') });
    // the bar at the bottom says when the issue is ahead: this is what a crew sees on a phone
    const b2 = await pp.evaluate(() => window.XO.info(2).b);
    const face = (h) => pp.evaluate((x) => { const e = new Event('deviceorientation'); e.webkitCompassHeading = x; e.webkitCompassAccuracy = 15; window.dispatchEvent(e); }, h);
    await face(b2); await pp.waitForTimeout(400);
    const s1 = await pp.locator('#xf-nav-sub').textContent();
    await pp.screenshot({ path: join(fxAfter, 'phone-portrait-funnel.png') });
    const both = await pp.evaluate(() => {
      const r = (id) => document.getElementById(id).getBoundingClientRect(), m = r('xo-map'), msg = r('xo-gps-msg'), top = Math.max(m.top, msg.height ? msg.bottom : 0), mid = (x) => [x.left + x.width / 2, x.top + x.height / 2];
      return { top, m: [m.left, m.right, m.bottom], dot: mid(r('xo-dot')), pin: mid(r('xo-p2')), funnel: r('xo-funnel').height };
    });
    check('phone: with an issue selected, the dot with its funnel and the issue are both in the free part of the plan', [both.dot, both.pin].every(([x, y]) => x > both.m[0] + 20 && x < both.m[1] - 20 && y > both.top + 20 && y < both.m[2] - 20) && both.funnel > 40, JSON.stringify(both));
    await face((b2 + 180) % 360); await pp.waitForTimeout(700); await face((b2 + 180) % 360); await pp.waitForTimeout(400);
    const s2 = await pp.locator('#xf-nav-sub').textContent();
    check('phone: the bar at the bottom says the distance, the direction and whether it is ahead', /^\d+(\.\d)? (m|km) [NESW]+ · ahead$/.test(s1) && s1.replace(' · ahead', '') === s2, `${s1} | ${s2}`);
    // the list (the at-rest card) and About
    await pp.evaluate(() => window.XO.clear());
    await pp.waitForTimeout(300);
    const a2 = await audit(pp);
    check('phone portrait, the list open: no small target, no small text, no page scroll', a2.tap.length === 0 && a2.txt.length === 0 && a2.sh === a2.ih, JSON.stringify([a2.tap.slice(0, 4), a2.txt.slice(0, 4), a2.sh, a2.ih]));
    await pp.screenshot({ path: join(fxAfter, 'phone-portrait-list.png') });
    await pp.click('#xf-dots');
    await pp.click('#xf-about-btn');
    const a3 = await audit(pp);
    check('phone portrait, About open: no small target, no small text, no page scroll', a3.tap.length === 0 && a3.txt.length === 0 && a3.sh === a3.ih, JSON.stringify([a3.tap.slice(0, 4), a3.txt.slice(0, 4), a3.sh, a3.ih]));
    await pp.screenshot({ path: join(fxAfter, 'phone-portrait-about.png') });
    await ph.ctx.close();
  }
  {
    // with a position: Next goes to the nearest open issue first, then the next nearest
    const ph = await open({ mobile: true, viewport: { width: 390, height: 844 }, tag: 'phone-near', geo: at(1, 3.7, 2.3) });
    const pp = ph.page;
    await pp.click('#xf-loc');
    await pp.waitForSelector('#xo-dot');
    const here = at(1, 3.7, 2.3);
    const rankNear = pinsOpen.map((p) => ({ n: p.n, d: hav(here.latitude, here.longitude, p.lat, p.lon) })).sort((x, y) => x.d - y.d).map((x) => x.n);
    await pp.waitForFunction(() => /Nearest: #\d+/.test(document.getElementById('xf-nav-main').textContent));
    await pp.click('#xf-next');
    const s1 = await selNow(pp);
    await pp.click('#xf-next');
    const s2 = await selNow(pp);
    check('phone with a position: Next selects the nearest open issue, then the next nearest', s1 === rankNear[0] && s2 === rankNear[1], `${rankNear.join(',')} got ${s1}, ${s2}`);
    await ph.ctx.close();
  }
  {
    // 8,000 km away: the bar never dead-ends; it names the nearest issue and how far, and Next selects it
    const ph = await open({ mobile: true, viewport: { width: 390, height: 844 }, tag: 'phone-far', geo: farAway });
    const pp = ph.page;
    await pp.click('#xf-loc');
    await pp.waitForSelector('#xo-dot', { state: 'attached' }).catch(() => undefined);
    await pp.waitForFunction(() => /Nearest: #\d+/.test(document.getElementById('xf-nav-main')?.textContent ?? ''), null, { timeout: 8000 }).catch(() => undefined);
    const bar = await pp.evaluate(() => ({ main: document.getElementById('xf-nav-main').textContent, sub: document.getElementById('xf-nav-sub').textContent }));
    const rankFar = pinsOpen.map((p) => ({ n: p.n, d: hav(farAway.latitude, farAway.longitude, p.lat, p.lon) })).sort((x, y) => x.d - y.d);
    const m = /^Nearest: #(\d+)$/.exec(bar.main), km = /^(\d[\d,]*) km$/.exec(bar.sub);
    check('phone, a fix 8,000 km away: the bar reads "Nearest: #n" with the distance in km', !!m && Number(m[1]) === rankFar[0].n && !!km && Math.abs(Number(km[1].replace(/,/g, '')) - rankFar[0].d / 1000) < 60 && Number(km[1].replace(/,/g, '')) > 7000, JSON.stringify([bar, rankFar[0].n, Math.round(rankFar[0].d / 1000)]));
    await pp.click('#xf-next');
    check('phone, a fix 8,000 km away: Next selects the nearest issue', (await selNow(pp)) === rankFar[0].n, String(await selNow(pp)));
    await ph.ctx.close();
  }
  {
    // landscape: the plan keeps at least 45% of the width, with no scroll
    const ph = await open({ mobile: true, viewport: { width: 844, height: 390 }, tag: 'phone-land', geo: { ...at(1, 3.7, 2.3), accuracy: 60 } });
    const pp = ph.page;
    await pp.click('#xf-loc');
    await pp.waitForSelector('#xo-dot');
    const al = await audit(pp);
    const ml = await rect(pp, '#xo-map');
    check('phone landscape: the plan is at least 45% of the width, no page scroll', ml.w >= 0.45 * 844 && ml.x >= 0 && ml.x + ml.w <= 844 && al.sh === al.ih && al.sw <= al.iw, JSON.stringify([Math.round(ml.x), Math.round(ml.w), al.sh, al.ih]));
    check('phone landscape: no small target, no small text, one Prev and Next', al.tap.length === 0 && al.txt.length === 0 && JSON.stringify(await pairs(pp)) === '{"prev":1,"next":1}', JSON.stringify([al.tap.slice(0, 4), al.txt.slice(0, 4), await pairs(pp)]));
    await pp.screenshot({ path: join(fxAfter, 'phone-landscape.png') });
    await pp.evaluate(() => window.XO.select(2));
    await pp.waitForTimeout(400);
    const ml2 = await rect(pp, '#xo-map');
    const al2 = await audit(pp);
    check('phone landscape with an issue selected: the plan stays at least 45% of the width, no page scroll, no small target', ml2.w >= 0.45 * 844 && al2.sh === al2.ih && al2.tap.length === 0 && al2.txt.length === 0, JSON.stringify([Math.round(ml2.w), al2.sh, al2.ih, al2.tap.slice(0, 3), al2.txt.slice(0, 3)]));
    await pp.screenshot({ path: join(fxAfter, 'phone-landscape-selected.png') });
    await ph.ctx.close();
  }
  {
    // desktop: the same shell with the old toolbar and the properties column
    const dk = await open({ viewport: { width: 1400, height: 900 }, dsf: 2, tag: 'desktop-shell' });
    await dk.page.waitForSelector('#xf-next');
    await dk.page.evaluate(() => window.XO.select(2));
    await dk.page.waitForTimeout(400);
    await dk.page.screenshot({ path: join(fxAfter, 'desktop.png') });
    await dk.ctx.close();
  }

  // ------------------------------------------------------------ denied, not secure, privacy
  const den = await open({ deny: true, tag: 'denied' });
  await den.page.evaluate(() => document.getElementById('xo-gps-btn').click());
  await den.page.waitForFunction(() => /Location is off/.test(document.getElementById('xo-gps-msg').textContent));
  check('permission denied gives a clear message and the button is back', (await den.page.textContent('#xo-gps-btn')) === 'You are here' && /Allow it for this page/.test((await msgs(den.page)).join(' ')), (await msgs(den.page)).join(' | ').slice(0, 140));
  await den.ctx.close();

  const ins = await open({ insecure: true, tag: 'insecure' });
  await ins.page.click('#xo-gps-btn');
  const insMsg = (await msgs(ins.page)).join(' | ');
  check('a page that is not a secure context says so', /Location does not work here\. Ask the office for a link/.test(insMsg) && (await me(ins.page)) === null, insMsg.slice(0, 140));
  await ins.ctx.close();

  // the privacy ledger: every request of every page above
  const urls = requests.filter((u) => !u.startsWith('file:'));
  check('the only request is the file itself: no tiles, nothing else', urls.every((u) => /site\.test\/plan\.html/.test(u)), `${urls.length} requests`);
  const leak = requests.filter((u) => /49\.\d{3,}|8\.\d{3,}|latitude|longitude|lat=|lon=/i.test(decodeURIComponent(u)));
  check('no request carries the position', leak.length === 0, leak.slice(0, 2).join(' | '));

  check('no console errors (a CSP violation would be one)', errors.length === 0, errors.slice(0, 3).join(' | '));

  // ------------------------------------------------------------ Process-Plant: located (IfcMapConversion, IfcSite)
  {
    const lctx = await browser.newContext({ viewport: { width: 1400, height: 860 } });
    const lp = await lctx.newPage();
    lp.setDefaultTimeout(Number(process.env.SMOKE_TIMEOUT ?? 120000));
    const lerr = [];
    lp.on('pageerror', (e) => lerr.push(e.message));
    await lp.goto(`http://127.0.0.1:${port}/?model=process-plant`);
    await lp.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
    const loc = await lp.evaluate(() => { const m = window.__xray.app.loaded.model; return { n: m.elements.length, mc: m.mapConversion, sg: m.siteGeo }; });
    check('Process-Plant: 2,957 elements, UTM 14N map conversion turned 12 degrees, site at 34.206 N 101.903 W',
      loc.n === 2957 && loc.mc?.crs?.epsg === 32614 && Math.abs(loc.mc.xAxisOrdinate - Math.sin(Math.PI / 15)) < 1e-6 && Math.abs(loc.sg.lat - 34.206) < 1e-6 && Math.abs(loc.sg.lon + 101.9028) < 1e-6, JSON.stringify(loc.mc));
    await lp.evaluate(() => window.__xray.app.controller.model && window.__xrayIssues.open('issues'));
    await lp.evaluate(() => {
      const m = window.__xray.app.controller.model;
      const e = m.elements.find((x) => /IfcPump/.test(x.ifcClass)) ?? m.elements[0];
      window.__xrayBcf.createTopic({ title: 'Plant check', snapshot: false, viewpoint: false, pin: [(e.bounds[0] + e.bounds[3]) / 2, 0.5, (e.bounds[2] + e.bounds[5]) / 2] });
    });
    await lp.evaluate(async () => { await window.__xrayField.overhead.open({}); });
    await gear(lp);
    await lp.click('[data-overhead] details:has([data-overhead-gps]) summary');
    const ldlg = await lp.evaluate(() => ({ gps: document.querySelector('[data-field=overhead-gps]').disabled, note: document.querySelector('[data-overhead-geonote]').textContent }));
    check('Process-Plant: GPS is enabled (the sample has a location)', !ldlg.gps && !/no location on Earth/.test(ldlg.note), ldlg.note.slice(0, 100));
    await lctx.close();
    check('no page errors on Process-Plant', lerr.length === 0, lerr.slice(0, 2).join(' | '));
  }

  // ------------------------------------------------------------ Linear-Bridge: no location, then one set by hand
  const pctx = await browser.newContext({ viewport: { width: 1400, height: 860 } });
  const pp = await pctx.newPage();
  pp.setDefaultTimeout(Number(process.env.SMOKE_TIMEOUT ?? 120000));
  const pperr = [];
  pp.on('pageerror', (e) => pperr.push(e.message));
  await pp.goto(`http://127.0.0.1:${port}/?model=linear-bridge`);
  await pp.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
  await pp.evaluate(() => window.__xray.app.controller.model && window.__xrayIssues.open('issues'));
  await pp.evaluate(() => {
    const m = window.__xray.app.controller.model;
    const e = m.elements.find((x) => /IfcSlab|IfcBeam|IfcMember/.test(x.ifcClass)) ?? m.elements[0];
    window.__xrayBcf.createTopic({ title: 'Plant check', snapshot: false, viewpoint: false, pin: [(e.bounds[0] + e.bounds[3]) / 2, 0.5, (e.bounds[2] + e.bounds[5]) / 2] });
  });
  await pp.evaluate(async () => { await window.__xrayField.overhead.open({}); });
  await gear(pp);
  await pp.click('[data-overhead] details:has([data-overhead-gps]) summary');
  const pdlg = await pp.evaluate(() => ({ gps: document.querySelector('[data-field=overhead-gps]').disabled, note: document.querySelector('[data-overhead-geonote]').textContent }));
  check('Linear-Bridge: GPS is disabled with the reason and where to set a location', pdlg.gps && /no location on Earth/.test(pdlg.note) && /Settings > Map > Align manually/.test(pdlg.note), pdlg.note.slice(0, 100));
  await pp.evaluate(async () => { await window.__xrayMap.setManual({ lat: 51.5, lon: -0.12, rotation: 30 }, false); });
  await pp.evaluate(async () => { await window.__xrayField.overhead.open({ gps: true }); });
  const pdlg2 = await pp.evaluate(() => ({ gps: document.querySelector('[data-field=overhead-gps]').disabled, note: document.querySelector('[data-overhead-geonote]').textContent }));
  check('after setting a map location by hand it is enabled and say Manual', !pdlg2.gps && /Manual/.test(pdlg2.note), pdlg2.note.slice(0, 100));
  const ptext = await pp.evaluate(async () => (await window.__xrayField.overhead.view.exportFile('html', false)).text);
  const PG = geoOf(ptext);
  check('the manual location is what the file embeds (rotation too)', Math.abs(PG.T.lat - 51.5) < 1e-6 && Math.abs(PG.T.lon + 0.12) < 1e-6 && PG.T.rot === 30 && PG.north === 30, JSON.stringify(PG.T));
  await pctx.close();
  check('no page errors in the viewer (Linear-Bridge)', pperr.length === 0, pperr.slice(0, 2).join(' | '));
} catch (e) {
  failed = true;
  console.log(`FAIL smoke: ${e instanceof Error ? e.stack : e}`);
} finally {
  await browser?.close();
  vite.kill();
}
process.exit(failed ? 1 : 0);
