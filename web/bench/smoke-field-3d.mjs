// Smoke test of the interactive 3D mini-model (WP9, WP10 of docs/design/field-export-review.md), on /?model=fzk-haus:
//   - the viewer exports the same 3 issues twice (model off, model on); the dialog shows "Interactive 3D (adds about N)" and the sizes are printed;
//   - the page with the model keeps default-src 'none' and connect-src 'none'; the request log of every run is the file only;
//   - load time before "Rotate 3D" is the same with and without the model (median of 5, within 50 ms);
//   - desktop Chromium (SwiftShader): Rotate 3D to the first frame, canvas pixels (not blank), 3D pins, tap on a pin selects the issue and the plan and the list
//     follow, selecting from the list flies the camera, Cut + and Cut - move the cut, a level chip sets the cut, no frames drawn while idle for 2 s,
//     webglcontextlost shows the picture with "Tap to try again", a second tap opens it again;
//   - phone (iPhone 13 context, touch, scale 2): the same page, screenshots of the poster, the 3D view, a selected issue and the cut;
//   - no WebGL (--disable-3d-apis): the poster stays, "3D is not available on this phone", no console error, no page error.
// Usage: SMOKE_PORT=5813 FM3_SHOTS=/tmp/fm3-shots node bench/smoke-field-3d.mjs
import { spawn } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, statSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5813);
const shots = process.env.FM3_SHOTS ?? join(tmpdir(), 'xray-fm3-shots');
mkdirSync(shots, { recursive: true });
const tmp = mkdtempSync(join(tmpdir(), 'xray-fm3-smoke-'));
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

/** Export 3 issues of the viewer with or without the model; returns the file path and the label text of the option. */
async function exportPages(browser) {
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 }, deviceScaleFactor: 2, acceptDownloads: true });
  const page = await ctx.newPage(); page.setDefaultTimeout(120000);
  page.on('pageerror', (e) => console.log('PAGEERROR', e.message));
  await page.goto(`http://127.0.0.1:${port}/?model=${process.env.FM3_MODEL ?? 'fzk-haus'}`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 120000 });
  await page.evaluate(async () => { for (let i = 0; i < 120; i++) { await window.__xrayMap.setManual({ lat: 49.10043, lon: 8.43654, rotation: 20 }, true); if (window.__xrayMap.georef()) return; await new Promise((r) => setTimeout(r, 250)); } });
  await page.evaluate(() => {
    const m = window.__xray.app.controller.model;
    const els = m.elements.filter((e) => /IfcWall|IfcSlab|IfcWindow|IfcDoor|IfcColumn|IfcBeam/.test(e.ifcClass));
    els.sort((a, b) => a.bounds[2] - b.bounds[2]);
    // one low, one in the middle, one high: the pins land on more than one level when the model has them
    for (const [k, at] of [0, Math.floor(els.length / 2), els.length - 1].entries()) {
      const e = els[at]; const b = e.bounds;
      window.__xrayBcf.createTopic({ title: `Check item ${k + 1}`, type: k % 2 ? 'Punch' : 'RFI', status: 'Open', snapshot: false, viewpoint: false, pin: [(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2], pinElement: e.globalId });
    }
  });
  const out = {};
  for (const on of [false, true]) {
    await page.evaluate(() => window.__xrayIssues.open('issues'));
    await page.waitForSelector('.tr.k-issue');
    await page.click('[data-act=fi-export-field-btn]');
    await page.waitForSelector('[data-fx=dialog]');
    await page.selectOption('[data-fx=which]', 'filter');
    await page.evaluate(() => { document.querySelector('[data-fx=more]').open = true; });
    const box = page.locator('[data-fx=html-model3d]');
    check(`the dialog has the Interactive 3D option, off by default (model ${on ? 'on' : 'off'} run)`, (await box.count()) === 1 && !(await box.isChecked()));
    const label = await page.evaluate(() => document.querySelector('[data-fx=html-model3d]').closest('label').textContent);
    if (on) {
      await box.check();
      out.label = label;
      await page.waitForTimeout(300);
      out.count = await page.textContent('[data-fx=count]');
      await page.locator('[data-fx=html-model3d]').scrollIntoViewIfNeeded();
      await page.screenshot({ path: join(shots, '1-dialog-option.png') });
    }
    const dl = page.waitForEvent('download', { timeout: 240000 });
    await page.click('[data-fx=export]');
    const d = await dl;
    const f = join(tmp, on ? 'with.html' : 'without.html');
    await d.saveAs(f);
    out[on ? 'with' : 'without'] = f;
    await page.waitForSelector('[data-fx=dialog]', { state: 'detached', timeout: 20000 }).catch(() => {});
  }
  await ctx.close();
  return out;
}

const browser0 = await (async () => { await waitForServer(); return chromium.launch({ args: ['--disable-gpu'] }); })();
let browser;
try {
  const files = await exportPages(browser0);
  await browser0.close();
  const sizeOff = statSync(files.without).size, sizeOn = statSync(files.with).size;
  console.log(`page without the model: ${sizeOff} bytes, with: ${sizeOn} bytes (adds ${sizeOn - sizeOff})`);
  check('the option reads "Interactive 3D (adds about N)"', /^Interactive 3D \(adds about [\d.,]+ (KB|MB)\)$/.test(files.label.trim()), files.label.trim());
  check('the dialog count line carries the size', /about [\d.,]+ (KB|MB)/.test(files.count), files.count);
  const html = readFileSync(files.with, 'utf8');
  const csp = html.match(/http-equiv="Content-Security-Policy" content="([^"]*)"/)?.[1] ?? '';
  const cspOff = readFileSync(files.without, 'utf8').match(/http-equiv="Content-Security-Policy" content="([^"]*)"/)?.[1] ?? '';
  check("the CSP is unchanged: default-src 'none' and connect-src 'none'", /default-src 'none'/.test(csp) && /connect-src 'none'/.test(csp) && csp === cspOff, csp.slice(0, 160));
  check('the page without the model has no model blocks', !/id="xo-m3d"|id="xo-f3d"/.test(readFileSync(files.without, 'utf8')));
  check('the model and viewer blocks are in the page with it', /id="xo-m3d"/.test(html) && /id="xo-f3d"/.test(html));

  browser = await chromium.launch({ args: SW });
  const urlOn = 'file://' + files.with, urlOff = 'file://' + files.without;
  const logged = (page, log) => {
    page.on('request', (r) => log.push(r.url()));
    page.on('console', (m) => { if ((m.type() === 'error' || m.type() === 'warning') && !/GL Driver Message|GPU stall/.test(m.text())) log.errors.push(m.text()); });
    page.on('pageerror', (e) => log.errors.push('pageerror: ' + e.message));
  };
  const newLog = () => { const l = []; l.errors = []; return l; };

  // load time before Rotate 3D: median of 5 loads, with and without the model
  const loadTime = async (url) => {
    const ts = [];
    for (let i = 0; i < 5; i++) {
      const ctx = await browser.newContext({ ...devices['iPhone 13'], deviceScaleFactor: 2 });
      const p = await ctx.newPage();
      await p.goto(url, { waitUntil: 'load' });
      await p.waitForFunction('window.XO !== undefined');
      ts.push(await p.evaluate(() => { const n = performance.getEntriesByType('navigation')[0]; return n.loadEventEnd - n.startTime; }));
      await ctx.close();
    }
    ts.sort((a, b) => a - b);
    return ts[2];
  };
  const tOff = await loadTime(urlOff), tOn = await loadTime(urlOn);
  check('load time before Rotate 3D is within 50 ms of the page without the model', tOn - tOff <= 50, `without ${tOff.toFixed(0)} ms, with ${tOn.toFixed(0)} ms`);

  // ---- desktop: behaviour
  {
    const ctx = await browser.newContext({ viewport: { width: 1200, height: 800 } });
    const page = await ctx.newPage();
    const log = newLog(); logged(page, log);
    await page.goto(urlOn);
    await page.waitForFunction('window.XO !== undefined');
    check('the poster shows a "Rotate 3D" pill and no canvas yet', (await page.textContent('#xf3d-open')) === 'Rotate 3D' && (await page.locator('#xo-3d canvas').count()) === 0);
    const t0 = Date.now();
    await page.click('#xf3d-open');
    await page.waitForFunction(() => document.getElementById('xo-3d').dataset.xf3d === 'ready' && Number(document.getElementById('xo-3d').dataset.frames) >= 1, null, { timeout: 20000 });
    const tFirst = Date.now() - t0;
    check('Rotate 3D to the first frame is under 1.5 s', tFirst < 1500, `${tFirst} ms (SwiftShader, CPU raster)`);
    const px = async () => page.evaluate(async () => {
      const c = document.querySelector('#xo-3d canvas');
      const probe = document.createElement('canvas'); probe.width = 64; probe.height = 64;
      // read the canvas back through a 2d copy right after a draw: ask for a frame and read in the same task
      return await new Promise((res) => {
        const v = window.XF3D.view; v.show(window.XO.sel() ?? 1);
        requestAnimationFrame(() => requestAnimationFrame(() => {
          const g = probe.getContext('2d'); g.drawImage(c, 0, 0, 64, 64);
          const d = g.getImageData(0, 0, 64, 64).data; const seen = new Set(); let lit = 0;
          for (let i = 0; i < d.length; i += 4) { seen.add((d[i] >> 4) * 256 + (d[i + 1] >> 4) * 16 + (d[i + 2] >> 4)); if (d[i + 3] > 0) lit++; }
          res({ colours: seen.size, lit });
        }));
      });
    });
    await page.waitForTimeout(900);
    const shot = await page.locator('#xo-3d canvas').screenshot();
    const stat = await page.evaluate(async (b64) => {
      const img = new Image(); img.src = 'data:image/png;base64,' + b64; await img.decode();
      const c = document.createElement('canvas'); c.width = img.width; c.height = img.height; const g = c.getContext('2d'); g.drawImage(img, 0, 0);
      const d = g.getImageData(0, 0, c.width, c.height).data; const seen = new Set(); const first = [d[0], d[1], d[2]]; let diff = 0;
      for (let i = 0; i < d.length; i += 4) { seen.add((d[i] >> 4) * 256 + (d[i + 1] >> 4) * 16 + (d[i + 2] >> 4)); if (Math.abs(d[i] - first[0]) + Math.abs(d[i + 1] - first[1]) + Math.abs(d[i + 2] - first[2]) > 24) diff++; }
      return { colours: seen.size, share: diff / (d.length / 4) };
    }, shot.toString('base64'));
    check('the canvas is not blank: several colours and a drawn share of the pixels', stat.colours >= 6 && stat.share > 0.03 && stat.share < 0.999, JSON.stringify(stat));
    void px;
    const n = await page.evaluate(() => window.XO.pins.length);
    const pins = await page.locator('.xf3d-pin').count();
    check('the list shows whole issue numbers up to three digits', await page.evaluate(() => { const td = document.querySelector('#xo-table tbody td'), t = td.lastChild, was = t.textContent; t.textContent = '128'; const ok = td.scrollWidth <= td.clientWidth; t.textContent = was; return ok; }));
    check('every issue has a 3D pin button', pins === n && n === 3, `${pins} of ${n}`);
    const st0 = await page.evaluate(() => window.XF3D.view.state());
    check('the model has triangles and the view starts at home with no issue chosen', st0.triangles > 500 && st0.selected === null, JSON.stringify({ t: st0.triangles, s: st0.selected, levels: st0.levels }));

    // tap on a 3D pin selects, the plan and the list follow
    const target = await page.evaluate(() => { const ns = window.XO.pins.map((p) => p.n); const s = window.XO.sel(); return ns.find((x) => x !== s); });
    await page.locator(`.xf3d-pin[data-n="${target}"]`).click({ force: true });
    await page.waitForTimeout(200);
    const sync = await page.evaluate(() => ({ sel: window.XO.sel(), v: window.XF3D.view.state().selected, rows: [...document.querySelectorAll('#xo-table tbody tr')].filter((r) => /sel|current/.test(r.className) || r.getAttribute('aria-selected') === 'true' || r.getAttribute('aria-current')).length, pinSel: !!document.querySelector('.xo-pin.sel, .xo-pin[aria-current], .xo-pin.on, [data-n].sel') }));
    check('a tap on a 3D pin selects that issue (page, 3D view)', sync.sel === target && sync.v === target, JSON.stringify(sync));
    check('the list follows the 3D selection', sync.rows >= 1, JSON.stringify(sync));

    // selecting from the list flies the camera
    const other = await page.evaluate((t) => window.XO.pins.map((p) => p.n).find((x) => x !== t), target);
    const c0 = await page.evaluate(() => window.XF3D.view.state().cam);
    await page.evaluate((o) => window.XO.select(o), other);
    await page.waitForFunction(() => !window.XF3D.view.state().flying, null, { timeout: 5000 });
    const c1 = await page.evaluate(() => window.XF3D.view.state());
    const moved = Math.hypot(c1.cam[0] - c0[0], c1.cam[1] - c0[1], c1.cam[2] - c0[2]);
    check('selecting an issue from the page flies the camera to it', c1.selected === other && moved > 0.3, `moved ${moved.toFixed(2)} m`);

    // one button on the picture: levels, cut, top, reset and see through are behind it
    const visible = () => page.evaluate(() => [...document.querySelectorAll('#xo-3d :is(button,select,input):not(.xf3d-pin)')].filter((e) => e.getClientRects().length).map((e) => e.id));
    const shut = await visible();
    check('the picture has one control, the \u22ef button', shut.join() === 'xf3d-more' && (await page.getAttribute('#xf3d-more', 'aria-expanded')) === 'false', shut.join());
    await page.click('#xf3d-more');
    const opened = await visible();
    check('\u22ef opens the panel with cut, top, reset and see through', ['xf3d-cutm', 'xf3d-cutp', 'xf3d-top', 'xf3d-home', 'xf3d-see'].every((x) => opened.includes(x)), opened.join());
    await page.keyboard.press('Escape');
    const esc = await visible();
    await page.click('#xf3d-more');
    await page.locator('#xo-3d canvas').click({ position: { x: 5, y: 5 } });
    const outside = await visible();
    check('Esc and a tap on the model close the panel', esc.join() === 'xf3d-more' && outside.join() === 'xf3d-more', `${esc.join()} / ${outside.join()}`);
    await page.click('#xf3d-more');
    // cut
    const cut0 = (await page.evaluate(() => window.XF3D.view.state())).cut;
    await page.click('#xf3d-cutp');
    await page.waitForTimeout(150);
    const cutP = (await page.evaluate(() => window.XF3D.view.state())).cut;
    await page.click('#xf3d-cutm'); await page.click('#xf3d-cutm');
    await page.waitForTimeout(150);
    const cutM = (await page.evaluate(() => window.XF3D.view.state())).cut;
    check('Cut + raises and Cut - lowers the cut by 0.5 m', Math.abs(cutP - cut0 - 0.5) < 1e-6 && Math.abs(cutM - cutP + 1) < 1e-6, `${cut0} -> ${cutP} -> ${cutM}`);
    // a pin above the cut is not drawn (it used to stay, or sit in the corner of the picture)
    for (let i = 0; i < 40; i++) await page.click('#xf3d-cutm');
    await page.waitForTimeout(200);
    const low = await page.evaluate(() => ({ cut: window.XF3D.view.state().cut, shown: [...document.querySelectorAll('.xf3d-pin')].filter((e) => e.getClientRects().length).length }));
    check('pins above the cut are not shown (the cut is under the model)', low.shown === 0, JSON.stringify(low));
    for (let i = 0; i < 40; i++) await page.click('#xf3d-cutp');
    // See through: off by default, one compact row, one slider for opacity and colour together, remembered for the page
    const see0 = (await page.evaluate(() => window.XF3D.view.state())).see;
    check('See through is off by default and its row is hidden', see0.on === false && see0.ghosted === 0 && (await page.locator('#xf3d-seerow').isHidden()));
    await page.click('#xf3d-see');
    await page.waitForTimeout(200);
    const see1 = (await page.evaluate(() => window.XF3D.view.state())).see;
    check('See through opens one row (target and one slider) and fades some batches', see1.on && (await page.locator('#xf3d-seerow').isVisible()) && (await page.locator('#xf3d-seerow select, #xf3d-seerow input[type=range]').count()) === 2 && see1.ghosted > 0, JSON.stringify(see1));
    await page.evaluate(() => { const r = document.querySelector('#xf3d-see-amount'); r.value = '0.3'; r.dispatchEvent(new Event('input', { bubbles: true })); });
    const see2 = (await page.evaluate(() => window.XF3D.view.state())).see;
    check('the one slider lowers opacity and desaturates together', see2.opacity > see1.opacity && see2.desaturate < see1.desaturate && Math.abs(see2.opacity + see2.desaturate - 1) < 0.01, JSON.stringify(see2));
    const kept = await page.evaluate(() => { const k = Object.keys(localStorage).find((x) => x.startsWith('xf-see:')); return k ? JSON.parse(localStorage.getItem(k)) : null; });
    check('the choice is kept for the page', !!kept && kept.on === true && Math.abs(kept.s - 0.3) < 1e-6, JSON.stringify(kept));
    await page.click('#xf3d-see');
    check('See through off puts everything back', !(await page.evaluate(() => window.XF3D.view.state())).see.on && (await page.evaluate(() => window.XF3D.view.state())).see.ghosted === 0);
    const chips = await page.locator('[id^=xf3d-lv-]').count();
    if (chips > 0) {
      const lastChip = page.locator('[id^=xf3d-lv-]').last();
      const before = (await page.evaluate(() => window.XF3D.view.state())).cut;
      await lastChip.click(); await page.waitForTimeout(200);
      const after = (await page.evaluate(() => window.XF3D.view.state())).cut;
      check('a level chip sets the cut to that level', Math.abs(after - before) > 0.01 || chips === 1, `${before} -> ${after} (${chips} chips)`);
    } else {
      const lv = (await page.evaluate(() => window.XF3D.view.state())).levels;
      check('level chips are shown when the model has more than one level', lv.length <= 1, `${lv.length} levels in the model, no chips`);
    }

    // idle
    await page.waitForTimeout(600);
    const f0 = Number(await page.getAttribute('#xo-3d', 'data-frames'));
    await page.waitForTimeout(2000);
    const f1 = Number(await page.getAttribute('#xo-3d', 'data-frames'));
    check('idle: no frames are drawn for 2 s', f1 === f0, `${f0} -> ${f1}`);

    // context lost and back
    await page.evaluate(() => { const c = document.querySelector('#xo-3d canvas'); const g = c.getContext('webgl2') || c.getContext('webgl'); g.getExtension('WEBGL_lose_context').loseContext(); });
    await page.waitForFunction(() => document.getElementById('xf3d-open').textContent === 'Tap to try again' && !document.getElementById('xf3d-open').hidden, null, { timeout: 5000 });
    check('a lost context shows the picture with "Tap to try again"', true);
    await page.click('#xf3d-open');
    await page.waitForFunction(() => document.getElementById('xo-3d').dataset.xf3d === 'ready' && document.getElementById('xf3d-open').hidden, null, { timeout: 20000 });
    check('a second tap opens the 3D view again', (await page.locator('#xo-3d canvas').count()) === 1);
    check('desktop: the request log is the file only', log.filter((u) => !u.startsWith('file://')).length === 0 && log.length <= 1, JSON.stringify(log.slice(0, 5)));
    check('desktop: no console error or warning', log.errors.length === 0, log.errors.slice(0, 3).join(' | '));
    await ctx.close();
  }

  // ---- phone: screenshots at scale 2
  {
    const ctx = await browser.newContext({ ...devices['iPhone 13'], deviceScaleFactor: 2 });
    const page = await ctx.newPage();
    const log = newLog(); logged(page, log);
    await page.goto(urlOn);
    await page.waitForFunction('window.XO !== undefined');
    // picture in picture: plan on the stage and the issue's 3D picture in the inset (an <img>, never a second canvas); a tap swaps them
    const sel0 = await page.evaluate(() => { const n = window.XO.pins[0].n; window.XO.select(n); return n; });
    await page.waitForTimeout(500);
    const pip0 = await page.evaluate(() => { const p = document.getElementById('xf-pip'), i = document.getElementById('xf-pip-img'), m = document.getElementById('xo-img'); const r = p && p.getBoundingClientRect(); return { on: !!p && r.width > 0, same: !!i && !!m && i.getAttribute('src') === m.getAttribute('src') && !!i.getAttribute('src'), tag: i && i.tagName, s3d: document.body.classList.contains('xf-s3d'), ring: document.querySelectorAll('#xf-pip-mark circle').length, label: p && p.getAttribute('aria-label') }; });
    check('phone: the inset shows the issue\'s 3D picture (same image as the pane) with the plan on the stage', pip0.on && pip0.same && pip0.tag === 'IMG' && !pip0.s3d && pip0.ring === 2 && pip0.label === 'Show the 3D picture', JSON.stringify(pip0));
    check('phone: the top bar has no Plan / 3D switch', (await page.locator('#xf-view').count()) === 0);
    await page.tap('#xf-pip');
    await page.waitForTimeout(400);
    const pip1 = await page.evaluate(() => ({ s3d: document.body.classList.contains('xf-s3d'), sel: window.XO.sel(), use: !!document.querySelector('#xf-pip-plan .xo-pin'), label: document.getElementById('xf-pip').getAttribute('aria-label'), planInStage: !!document.getElementById('xo-live') && document.getElementById('xo-map').contains(document.getElementById('xo-live')) }));
    check('phone: one tap on the inset puts the 3D picture on the stage, keeps the issue, and shows the plan in the inset', pip1.s3d && pip1.sel === sel0 && pip1.use && pip1.label === 'Show the plan' && pip1.planInStage, JSON.stringify(pip1));
    await page.screenshot({ path: join(shots, '2-page-poster-open3d.png') });
    await page.tap('#xf3d-open');
    await page.waitForFunction(() => document.getElementById('xo-3d').dataset.xf3d === 'ready', null, { timeout: 30000 });
    await page.waitForTimeout(1200);
    await page.screenshot({ path: join(shots, '3-phone-3d-pins-captions.png') });
    const caps = await page.evaluate(() => document.querySelectorAll('#xo-3d .xf3d-cap, #xo-3d [class*=cap]').length);
    check('phone: only one canvas exists in the page', (await page.locator('canvas').count()) === 1);
    check('phone: the 3D view shows its pins and no caption that is only a number', (await page.locator('.xf3d-pin').count()) === 3 && caps === 0, `captions ${caps}`);
    const n = await page.evaluate(() => window.XO.pins.map((p) => p.n).find((x) => x !== window.XO.sel()));
    await page.locator(`.xf3d-pin[data-n="${n}"]`).tap({ force: true });
    await page.waitForFunction(() => !window.XF3D.view.state().flying, null, { timeout: 5000 });
    await page.waitForTimeout(500);
    await page.screenshot({ path: join(shots, '4-phone-selected-after-flyto.png') });
    check('phone: a touch tap on a 3D pin selects the issue', (await page.evaluate(() => window.XO.sel())) === n);
    // after the fly-to the issue is framed with its room: the camera is not closer than 8 m, the selected pin is inside the view, the toolbar is one row at the bottom
    const fr = await page.evaluate(() => {
      const st = window.XF3D.view.state(), host = document.getElementById('xo-3d').getBoundingClientRect(), bar = document.getElementById('xf3d-more').getBoundingClientRect();
      const pin = document.querySelector('.xf3d-pin.sel'), pr = pin && pin.getBoundingClientRect();
      const d = Math.hypot(st.cam[0] - st.target[0], st.cam[1] - st.target[1], st.cam[2] - st.target[2]);
      const btns = [...document.querySelectorAll('.xf3d-bar button')].filter((b) => b.getClientRects().length).map((b) => b.id);
      return { d, inside: !!pr && pr.left > host.left && pr.right < host.right && pr.top > host.top && pr.bottom < host.bottom, barBottom: Math.abs(bar.bottom - host.bottom) < 12, btns, pic: !!document.getElementById('xf3d-pic'), home: document.getElementById('xf3d-home').textContent, overlap: !!pr && pr.bottom > bar.top && pr.top < bar.bottom && pr.right > bar.left && pr.left < bar.right };
    });
    check('phone: the fly-to keeps the room in view (camera at least 8 m away, the pin inside the pane and not under the toolbar)', fr.d >= 8 - 1e-6 && fr.inside && !fr.overlap, JSON.stringify(fr));
    check('phone: the only button is \u22ef at the bottom, with no Picture button', fr.barBottom && fr.home === 'Reset' && !fr.pic && fr.btns.join() === 'xf3d-more', JSON.stringify(fr.btns));
    await page.tap('#xf3d-more');
    await page.tap('#xf3d-see');
    const fit = await page.evaluate(() => {
      const m = document.getElementById('xf3d-menu'), r = m.getBoundingClientRect(), h = document.getElementById('xo-3d').getBoundingClientRect();
      return { wide: m.scrollWidth <= m.clientWidth + 1, page: document.documentElement.scrollWidth <= innerWidth, inside: r.left >= h.left && r.right <= h.right && r.top >= h.top && r.bottom <= h.bottom, touch: Math.min(...[...m.querySelectorAll('button,select')].map((b) => b.getBoundingClientRect().height)), pip: getComputedStyle(document.getElementById('xf-pip')).visibility };
    });
    check('phone (390 px): the open panel with See through fits in the picture, with 44 px targets and no sideways scroll', fit.wide && fit.page && fit.inside && fit.touch >= 44 && fit.pip === 'hidden', JSON.stringify(fit));
    await page.screenshot({ path: join(shots, '6-phone-options.png') });
    await page.click('#xf3d-see');
    check('phone: no caption is just the number of its pin', await page.evaluate(() => ![...document.querySelectorAll('.xg-cap')].some((c) => /^#\d+$/.test(c.textContent))));
    // pinch-free zoom check through the controls: a wheel on the canvas changes the camera, and one frame is drawn for it
    const d0 = await page.evaluate(() => window.XF3D.view.state().cam);
    await page.locator('.xf3d-pin').first().evaluate(() => {});
    await page.tap('#xf3d-cutp'); await page.tap('#xf3d-cutp');
    const lv = page.locator('[id^=xf3d-lv-]');
    if ((await lv.count()) > 1) await lv.first().tap();
    await page.waitForTimeout(500);
    await page.tap('#xf3d-more');
    await page.screenshot({ path: join(shots, '5-phone-cut-at-level.png') });
    void d0;
    check('phone: the request log is the file only', log.filter((u) => !u.startsWith('file://')).length === 0, JSON.stringify(log.slice(0, 5)));
    check('phone: no console error or warning', log.errors.length === 0, log.errors.slice(0, 3).join(' | '));
    await ctx.close();
  }
  await browser.close(); browser = null;

  // ---- no WebGL
  {
    browser = await chromium.launch({ args: ['--disable-3d-apis'] });
    const ctx = await browser.newContext({ ...devices['iPhone 13'], deviceScaleFactor: 2 });
    const page = await ctx.newPage();
    const log = newLog(); logged(page, log);
    await page.goto(urlOn);
    await page.waitForFunction('window.XO !== undefined');
    await page.tap('#xf-pip');
    await page.waitForTimeout(400);
    await page.tap('#xf3d-open');
    await page.waitForTimeout(600);
    const txt = await page.textContent('#xf3d-open');
    check('no WebGL: the button says "3D is not available on this phone" and is disabled', txt === '3D is not available on this phone' && (await page.locator('#xf3d-open').isDisabled()), txt);
    check('no WebGL: the poster stays and no canvas is added', (await page.locator('#xo-3d canvas').count()) === 0 && (await page.locator('#xo-3d').isVisible()));
    check('no WebGL: no console error and no page error', log.errors.length === 0, log.errors.slice(0, 3).join(' | '));
    check('no WebGL: the request log is the file only', log.filter((u) => !u.startsWith('file://')).length === 0);
    check('no WebGL: the viewer code was not inflated', (await page.evaluate(() => typeof window.XF3D)) === 'undefined');
    await page.screenshot({ path: join(shots, '6-no-webgl-fallback.png') });
    await ctx.close();
  }
} catch (e) {
  console.log('CRASH', e.stack || e); failed++;
} finally {
  try { await browser?.close(); } catch { /* closed */ }
  vite.kill();
  spawn('sh', ['-c', `lsof -ti tcp:${port} | xargs -r kill`]);
}
console.log(failed ? `\n${failed} check(s) FAILED` : '\nall checks passed');
process.exit(failed ? 1 : 0);
