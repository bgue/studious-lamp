// Smoke test of the GPS page of the overhead HTML export, on /?model=fzk-haus (IfcSite latitude and longitude, set by hand here) and
// /?model=process-plant (IfcMapConversion UTM 14N and IfcSite, a fictional place) and /?model=linear-bridge (no location until one is set by hand):
//   - the export dialog: GPS is enabled on Process-Plant; disabled with the reason on Linear-Bridge, enabled once a map location is set by hand;
//     the exported file has the transform, each issue's place and the CSP, and no basemap option exists;
//   - the exported file is opened with a mocked geolocation (context.setGeolocation, grantPermissions): the dot and its accuracy circle, the
//     distance and bearing to a pin ("N m, NE") checked against the haversine of the issues' embedded places, live updates when the
//     position moves, Next nearest open issue (twice), a heading cone from a deviceorientationabsolute event, the accuracy warning
//     (> 25 m), the far message (> 500 m), calibration with one pin (the dot lands on the pin; kept after a reload; reset), two pins;
//   - a walk of several fixes: the course arrow on the dot points the way walked, the trail grows (30 at most), the turn hint to a selected
//     issue is relative to the walking direction and updates, pins merge into count bubbles when zoomed out (the selected one stays out) and
//     split again when zoomed in, a tap on a bubble zooms in, Heading up turns the map by the course while pins stay upright;
//   - denied permission and a page that is not a secure context give their messages;
//   - privacy: every request of the page is recorded: only the file itself, none carries the position, no console error (a CSP violation);
//   - screenshots: gps-desktop.png, gps-phone.png, gps-calibrated.png in $GPS_SHOTS.
// Usage: SMOKE_PORT=5935 node bench/smoke-overhead-gps.mjs
import { spawn } from 'node:child_process';
import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { gear } from './overheadGear.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5935);
const shots = process.env.GPS_SHOTS ?? here;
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
  await vp.evaluate(async () => { await window.__xrayMap.setManual({ lat: 49.10043, lon: 8.43654, rotation: 20 }, false); });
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
  const exp = await vp.evaluate(() => { const r = window.__xrayField.overhead.view.exportFile('html', false); return r ? { name: r.name, text: r.text } : null; });
  check('Export HTML gives the live map page', !!exp && /xo-geo/.test(exp.text) && /fzk|FZK/i.test(exp.name) && /<b>Location<\/b>Manual/.test(exp.text), exp?.name);
  const file = join(tmp, exp.name);
  writeFileSync(file, exp.text);
  const plain = await vp.evaluate(() => window.__xrayField.overhead.view.exportFile('html', false).text);
  check('the file allows no host and has no tile control', !/https:\/\/(tile|server)\./.test(plain.replace(/<a [^>]*>/g, '')) && !/id="xo-tiles-on"/.test(plain) && /default-src 'none'/.test(plain));
  await vctx.close();

  const G = JSON.parse(/id="xo-geo">([\s\S]*?)<\/script>/.exec(exp.text)[1]);
  const pinsOpen = G.pins.filter((p) => p.o);
  const P = (n) => G.pins.find((p) => p.n === n);
  check('the file embeds the transform and every issue\'s place', G.T.lat > 49 && G.T.rot === 20 && G.north === 20 && G.pins.length === 6 && G.pins.every((p) => typeof p.lat === 'number'), `${G.T.lat.toFixed(5)}, ${G.T.lon.toFixed(5)}`);
  const lat0 = G.pins[0].lat, lon0 = G.pins[0].lon;
  const at = (n, dEast = 0, dNorth = 0) => ({ latitude: P(n).lat + dNorth / mPerDegLat, longitude: P(n).lon + dEast / mPerDegLon(P(n).lat), accuracy: 6 });

  // ------------------------------------------------------------ the exported file, with a mocked position
  const requests = [];
  const open = async (opts = {}) => {
    const ctx = await browser.newContext({ viewport: opts.viewport ?? { width: 1100, height: 900 }, ...(opts.mobile ? { hasTouch: true, isMobile: true, deviceScaleFactor: 2 } : {}), geolocation: opts.geo ?? at(1, 4, 3), permissions: opts.deny ? [] : ['geolocation', 'accelerometer', 'gyroscope', 'magnetometer'] });
    const page = await ctx.newPage();
    watch(page, opts.tag ?? 'file');
    page.on('request', (r) => { if (!r.url().startsWith('data:')) requests.push(r.url()); });
    if (opts.insecure) {
      await page.addInitScript(() => Object.defineProperty(window, 'isSecureContext', { value: false }));
      await page.route('http://site.test/plan.html', (route) => route.fulfill({ status: 200, contentType: 'text/html', body: exp.text }));
      await page.goto('http://site.test/plan.html');
    } else await page.goto(pathToFileURL(file).href);
    return { ctx, page };
  };
  const me = (page) => page.evaluate(() => { const g = document.getElementById('xo-me'); return g ? { x: Number(g.dataset.x), y: -Number(g.dataset.y), acc: Number(g.dataset.acc), cone: !!g.querySelector('path') } : null; });
  const msgs = (page) => page.evaluate(() => [...document.querySelectorAll('#xo-gps-msg li')].map((l) => l.textContent));
  const go = (page) => page.evaluate(() => document.getElementById('xo-nav-go').textContent);
  const tapPin = async (page, n) => {
    const b = await page.locator(`#xo-p${n}`).boundingBox();
    await page.mouse.click(b.x + b.width / 2, b.y + b.height / 2);
  };

  const { ctx, page } = await open({ tag: 'desktop' });
  check('the file starts with the plan and no position', (await page.locator('.xo-pin').count()) + (await page.locator('.xo-cluster').count()) > 0 && !(await me(page)));
  await page.click('#xo-gps-btn');
  await page.waitForSelector('#xo-dot');
  const m1 = await me(page);
  const wantPlan = await page.evaluate(([la, lo]) => XG.llToPlan(JSON.parse(document.getElementById('xo-geo').textContent).T, la, lo), [at(1, 4, 3).latitude, at(1, 4, 3).longitude]);
  check('the dot is where the position is on the plan, with its accuracy circle', Math.hypot(m1.x - wantPlan[0], m1.y - wantPlan[1]) < 0.01 && m1.acc === 6 && (await page.locator('#xo-acc').count()) === 1, JSON.stringify(m1));
  check('the dot is close to pin 1 (5 m)', Math.hypot(m1.x - P(1).x, m1.y - P(1).y) < 8);

  // distance and bearing to pin 2
  await tapPin(page, 2);
  const here = at(1, 4, 3);
  const wantD = hav(here.latitude, here.longitude, P(2).lat, P(2).lon);
  const t1 = await go(page);
  const dm = /^(\d+(?:\.\d)?) (m|km), ([NESW]{1,2}) \((\d+)°\)$/.exec(t1);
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

  // heading cone
  await page.evaluate(() => window.dispatchEvent(new DeviceOrientationEvent('deviceorientationabsolute', { alpha: 270, beta: 0, gamma: 0, absolute: true })));
  check('a compass heading draws a cone', (await me(page)).cone === true);

  // next nearest open issue: the nearest to the position, then the next one
  const rank = pinsOpen.map((p) => ({ n: p.n, d: hav(here.latitude, here.longitude, p.lat, p.lon) })).sort((a, b) => a.d - b.d).map((x) => x.n);
  await page.click('#xo-r2'); // deselect pin 2: the nearest is then the nearest to the position
  check('a second tap on the row deselects', (await page.locator('.xo-pin.sel').count()) === 0);
  await page.click('#xo-next');
  const sel1 = await page.evaluate(() => Number(document.querySelector('.xo-pin.sel')?.dataset.n));
  await page.click('#xo-next');
  const sel2 = await page.evaluate(() => Number(document.querySelector('.xo-pin.sel')?.dataset.n));
  check('Next nearest open issue: the nearest open one first, then the next', sel1 === rank[0] && sel2 === rank[1] && !pinsOpen.every((p) => p.n !== sel1) && ![3, 6].includes(sel1) && ![3, 6].includes(sel2), `${rank.join(',')} got ${sel1}, ${sel2}`);

  // directions links
  const dir = await page.evaluate(() => ({ row: document.querySelector('#xo-r2 a.xg-dir').getAttribute('href'), nav: document.getElementById('xo-nav-dir').getAttribute('href') }));
  check('Directions links carry the issue\'s place (Google Maps web on desktop) and not the position', /google\.com\/maps\/dir\/\?api=1&destination=49\.\d+,8\.\d+/.test(dir.row) && dir.row.includes(`${P(2).lat.toFixed(5)}`) && !dir.row.includes(String(here.latitude).slice(0, 8)), dir.row);

  // accuracy and far
  await ctx.setGeolocation({ ...at(1, 4, 3), accuracy: 60 });
  await page.waitForFunction(() => /good to about 60 m/.test(document.getElementById('xo-gps-msg').textContent));
  check('an accuracy worse than 25 m is said', (await msgs(page)).some((t) => /worse than 25 m/.test(t)));
  await ctx.setGeolocation({ latitude: P(1).lat + 0.02, longitude: P(1).lon, accuracy: 8 });
  await page.waitForFunction(() => /km from the site/.test(document.getElementById('xo-gps-msg').textContent));
  const far = (await msgs(page)).find((t) => /km from the site/.test(t));
  check('far outside the plan: "you are N km from the site", no dot', /^You are 2\.\d km from the site/.test(far) && !(await me(page)), far.slice(0, 60));
  const t3 = await go(page);
  check('distance and direction still work from far away', /^2\.\d km, [NESW]+ \(\d+°\)$/.test(t3), t3);
  await ctx.setGeolocation(at(1, 4, 3));
  await page.waitForSelector('#xo-dot');
  check('back on site the messages clear', !(await msgs(page)).some((t) => /km from the site|worse than/.test(t)));

  // calibration: the GPS is 20 m east of where we really stand (at pin 1); stand at pin 1
  await ctx.setGeolocation(at(1, 20, 0));
  await page.waitForFunction((x) => Math.abs(Number(document.getElementById('xo-me')?.dataset.x) - x) > 10, P(1).x).catch(() => undefined);
  await tapPin(page, 1);
  const before = await me(page);
  check('before calibrating the dot is off the pin by about 20 m', Math.hypot(before.x - P(1).x, before.y - P(1).y) > 15, JSON.stringify(before));
  await page.click('#xo-here');
  const after = await me(page);
  check('"I\'m at this pin" puts the dot on the pin', Math.hypot(after.x - P(1).x, after.y - P(1).y) < 0.05, JSON.stringify(after));
  const calTxt = await page.textContent('#xo-cal');
  check('the calibration is shown (offset in metres) and resettable', /Calibrated with 1 pin: shifted \d+\.\d m (east|west) and \d+\.\d m (north|south)/.test(calTxt) && !(await page.locator('#xo-calreset').isDisabled()), calTxt);
  // a second pin: stand at pin 4 while the plan is also turned by 12 degrees against the ground
  const raw1 = await page.evaluate(([la, lo]) => XG.llToPlan(JSON.parse(document.getElementById('xo-geo').textContent).T, la, lo), [at(1, 20, 0).latitude, at(1, 20, 0).longitude]);
  const ang = (12 * Math.PI) / 180;
  const dx4 = P(4).x - P(1).x, dy4 = P(4).y - P(1).y;
  const r4 = [raw1[0] + dx4 * Math.cos(ang) - dy4 * Math.sin(ang), raw1[1] + dx4 * Math.sin(ang) + dy4 * Math.cos(ang)];
  const ll4 = await page.evaluate(([x, y]) => XG.planToLL(JSON.parse(document.getElementById('xo-geo').textContent).T, x, y), r4);
  const prevX = (await me(page)).x;
  await ctx.setGeolocation({ latitude: ll4[0], longitude: ll4[1], accuracy: 5 });
  await page.waitForFunction((x) => Math.abs(Number(document.getElementById('xo-me').dataset.x) - x) > 1, prevX);
  await tapPin(page, 4);
  await page.click('#xo-here');
  const cal2 = await page.textContent('#xo-cal');
  const m4 = await me(page);
  check('two pins also fix the rotation', /Calibrated with 2 pins.*turned -?\d+\.\d°/.test(cal2) && Math.hypot(m4.x - P(4).x, m4.y - P(4).y) < 0.05, cal2);
  await page.screenshot({ path: join(shots, 'gps-calibrated.png') });
  // reload: the calibration is kept for this file, then reset
  await ctx.setGeolocation(at(1, 20, 0));
  await page.reload();
  await page.waitForSelector('#xo-gps-btn');
  check('the calibration is kept in the page for the session (localStorage)', /Calibrated with 2 pins/.test(await page.textContent('#xo-cal')));
  await page.click('#xo-calreset');
  check('Reset calibration clears it', /Calibration: none/.test(await page.textContent('#xo-cal')) && (await page.locator('#xo-calreset').isDisabled()));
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

  // ------------------------------------------------------------ a walk: course, trail, turn hint, clusters, Heading up
  {
    const w = await open({ tag: 'walk', geo: at(1, 0, 0), viewport: { width: 1100, height: 900 } });
    const wp = w.page;
    const course = () => wp.evaluate(() => { const g = document.getElementById('xo-me'); return g && g.dataset.course !== undefined ? Number(g.dataset.course) : null; });
    const trailN = () => wp.evaluate(() => Number(document.getElementById('xo-trail')?.dataset.n ?? 0));
    const turn = () => wp.evaluate(() => { const t = document.getElementById('xo-nav-turn'); return { text: t.firstChild?.textContent ?? '', n: t.dataset.turn === undefined ? null : Number(t.dataset.turn), how: t.dataset.src ?? '' }; });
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
    // select pin 2 and check the hint against the bearing from the last fix
    await tapPin(wp, 2);
    await wp.waitForSelector('#xo-p2.sel');
    const last = path[path.length - 1];
    const brg = (a, b, c, d) => { const r = Math.PI / 180, p1 = a * r, p2 = c * r, dl = (d - b) * r; return ((Math.atan2(Math.sin(dl) * Math.cos(p2), Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl)) / r) + 360) % 360; };
    const want = ((brg(last.latitude + 1 / mPerDegLat, last.longitude, P(2).lat, P(2).lon) - c1 + 540) % 360) - 180;
    const t1 = await turn();
    check('the turn hint is relative to the walking direction', t1.how === 'walking' && /^(Turn \d+° (left|right)|Straight ahead|Behind you)$/.test(t1.text) && t1.n !== null && Math.abs(t1.n - want) < 12, `${t1.text} (${t1.n}) wanted ${want.toFixed(0)}`);
    // walk on toward the pin: the hint changes as the position moves
    const before = (await go(wp));
    await w.ctx.setGeolocation({ ...at(2, 0, -8), accuracy: 3 });
    await wp.waitForFunction((v) => document.getElementById('xo-nav-go').textContent !== v, before);
    await wp.waitForTimeout(200);
    const t2 = await turn();
    check('the hint and the distance update live', t2.n !== null && t2.n !== t1.n, `${t1.text} -> ${t2.text}`);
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
    const north = await wp.evaluate(() => JSON.parse(document.getElementById('xo-geo').textContent).north);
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

  // ------------------------------------------------------------ denied, not secure, privacy
  const den = await open({ deny: true, tag: 'denied' });
  await den.page.click('#xo-gps-btn');
  await den.page.waitForFunction(() => /permission was denied/.test(document.getElementById('xo-gps-msg').textContent));
  check('permission denied gives a clear message and the button is back', (await den.page.textContent('#xo-gps-btn')) === 'You are here' && /Allow location for this page/.test((await msgs(den.page)).join(' ')), (await msgs(den.page)).join(' | ').slice(0, 140));
  await den.ctx.close();

  const ins = await open({ insecure: true, tag: 'insecure' });
  await ins.page.click('#xo-gps-btn');
  const insMsg = (await msgs(ins.page)).join(' | ');
  check('a page that is not a secure context says so', /plain http.*https/.test(insMsg) && (await me(ins.page)) === null, insMsg.slice(0, 140));
  await ins.ctx.close();

  // the phone
  const ph = await open({ mobile: true, viewport: { width: 390, height: 844 }, tag: 'phone' });
  await ph.page.click('#xo-gps-btn');
  await ph.page.waitForSelector('#xo-dot');
  await ph.page.evaluate(() => document.querySelector('#xo-r2 td').click());
  const lay = await ph.page.evaluate(() => ({ scrollX: document.documentElement.scrollWidth > innerWidth + 1, btn: [...document.querySelectorAll('.xg-bar button,.xg-nav button')].every((b) => b.getBoundingClientRect().width > 40 && b.getBoundingClientRect().height >= 36), map: document.getElementById('xo-map').getBoundingClientRect().height }));
  check('phone: no sideways scroll, big buttons, a tall map', !lay.scrollX && lay.btn && lay.map > 300, JSON.stringify(lay));
  await ph.page.evaluate(() => window.scrollTo(0, 0));
  await ph.page.screenshot({ path: join(shots, 'gps-phone.png') });
  await ph.page.evaluate(() => document.getElementById('xo-nav').scrollIntoView());
  await ph.page.screenshot({ path: join(shots, 'gps-phone-nav.png') });
  await ph.ctx.close();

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
  const ptext = await pp.evaluate(() => window.__xrayField.overhead.view.exportFile('html', false).text);
  const PG = JSON.parse(/id="xo-geo">([\s\S]*?)<\/script>/.exec(ptext)[1]);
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
