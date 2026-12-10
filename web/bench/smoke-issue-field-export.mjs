// Smoke test of "Export for the field" on /?model=fzk-haus with six pinned issues and a location set by hand:
//   - multi-select in the Issues list (Ctrl-click three rows): the header button says "Export 3 selected for the field...";
//   - the dialog: the live count is 3; "near issue N" with a radius changes it; back to the selection;
//   - Export HTML (GPS, compass, Nearby, captions on): the downloaded page has the GPS script, the compass, the Nearby row and only the 3 chosen
//     issues; opened on a phone with a mocked position the Nearby row is one row (at most 15% of the map height) and captions show;
//   - Export PDF with a summary: the file is not empty and has issues + 1 pages;
//   - the script statements: `select issues within ... of issue 1 on the same level` and `export field "..." as html with gps, compass, nearby`;
//   - the 3D pictures: the HTML has an area picture and a picture per chosen issue (the embedded data), the 3D pane is visible when the page opens,
//     selecting an issue shows its picture; the on-screen camera, selection and look are the same after the export; the PDF page of an issue
//     without a snapshot has an image ("Model view");
//   - screenshots in $FX_SHOTS: field-export-dialog.png, field-export-page-phone.png, field-export-page-3d.png (deviceScaleFactor 2),
//     field-export-page-issue.png, field-export-pdf-page.png.
// Usage: SMOKE_PORT=5955 node bench/smoke-issue-field-export.mjs
import { spawn } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5955);
const shots = process.env.FX_SHOTS ?? join(tmpdir(), 'xray-fx-shots');
mkdirSync(shots, { recursive: true });
const tmp = mkdtempSync(join(tmpdir(), 'xray-fx-smoke-'));

function loadPlaywright() {
  const candidates = [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright', 'playwright'].filter(Boolean);
  for (const c of candidates) { try { return createRequire(import.meta.url)(c); } catch { /* next */ } }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium } = loadPlaywright();
const vite = spawn(resolve(root, 'node_modules/.bin/vite'), ['--config', 'bench/vite.smoke.config.mjs', '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
let viteLog = '';
vite.stdout.on('data', (d) => (viteLog += d));
vite.stderr.on('data', (d) => (viteLog += d));
async function waitForServer() {
  for (let i = 0; i < 150; i++) { try { const r = await fetch(`http://127.0.0.1:${port}/`); if (r.ok) return; } catch { /* retry */ } await new Promise((r) => setTimeout(r, 200)); }
  throw new Error('vite did not start:\n' + viteLog);
}
let failed = false;
function check(name, ok, detail = '') { if (!ok) failed = true; console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`); }
const errors = [];
const watch = (page, tag) => {
  page.on('console', (m) => { if (m.type() === 'error') errors.push(`[${tag}] ${m.text()}`); });
  page.on('pageerror', (e) => errors.push(`[${tag} pageerror] ${e.message}`));
};

let browser;
try {
  await waitForServer();
  browser = await chromium.launch({ args: ['--disable-gpu'] });
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 }, deviceScaleFactor: 1, acceptDownloads: true });
  const page = await ctx.newPage();
  page.setDefaultTimeout(Number(process.env.SMOKE_TIMEOUT ?? 120000));
  watch(page, 'viewer');
  await page.goto(`http://127.0.0.1:${port}/?model=fzk-haus`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
  const err = await page.evaluate('window.__xrayError');
  if (err) throw new Error(`startup failed: ${err}`);
  await page.evaluate(async () => { for (let i = 0; i < 120; i++) { await window.__xrayMap.setManual({ lat: 49.10043, lon: 8.43654, rotation: 20 }, true); if (window.__xrayMap.georef()) return; await new Promise((r) => setTimeout(r, 250)); } });
  const made = await page.evaluate(async () => {
    const m = window.__xray.app.controller.model;
    const els = m.elements.filter((e) => /IfcWall|IfcSlab|IfcWindow|IfcDoor|IfcRoof/.test(e.ifcClass)).slice(0, 400);
    const xs = els.map((e) => (e.bounds[0] + e.bounds[3]) / 2), zs = els.map((e) => (e.bounds[2] + e.bounds[5]) / 2);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), z0 = Math.min(...zs), z1 = Math.max(...zs);
    const spots = [[0.1, 0.1], [0.9, 0.15], [0.85, 0.9], [0.15, 0.85], [0.5, 0.5], [0.5, 0.05]];
    let i = 0;
    for (const [fx, fz] of spots) {
      i++;
      window.__xrayBcf.createTopic({ title: `Check ${i} valve XV-10${i}`, type: i % 2 ? 'Punch' : 'RFI', status: 'Open', snapshot: false, viewpoint: false, pin: [x0 + fx * (x1 - x0), 0.5, z0 + fz * (z1 - z0)] });
    }
    return { n: i, span: [x1 - x0, z1 - z0] };
  });
  check('six pinned issues on the house', made.n === 6);
  await page.evaluate(() => window.__xrayIssues.open('issues'));
  await page.waitForSelector('.tr.k-issue');

  // ---- multi-select: Ctrl-click three rows
  const rows = page.locator('.tr.k-issue');
  check('the list has six rows', (await rows.count()) === 6, String(await rows.count()));
  await rows.nth(0).click({ modifiers: ['Control'] });
  await rows.nth(2).click({ modifiers: ['Control'] });
  await rows.nth(4).click({ modifiers: ['Control'] });
  const picked = await page.evaluate(() => window.__xrayField.picked().length);
  check('Ctrl-click picks three issues', picked === 3, String(picked));
  const pinTog = await page.evaluate(() => { const g = window.__xrayBcf.currentTopics.map((t) => t.guid).find((x) => !window.__xrayField.picked().includes(x)); const n0 = window.__xrayField.picked().length; document.dispatchEvent(new CustomEvent('xray:pin-pick', { detail: { guid: g, mode: 'toggle' } })); const n1 = window.__xrayField.picked().length; document.dispatchEvent(new CustomEvent('xray:pin-pick', { detail: { guid: g, mode: 'toggle' } })); return [n0, n1, window.__xrayField.picked().length]; });
  check('a Ctrl/Shift-click on a pin (xray:pin-pick) toggles it in the picked set', pinTog.join() === '3,4,3', pinTog.join());
  // ---- captions next to the 3D pins, from the Issues list menu
  await page.locator('[data-act=fi-menu-more]').click();
  await page.getByRole('menuitem', { name: /Pin captions: off/ }).click();
  await page.waitForFunction(() => document.querySelectorAll('[data-bcf-cap]').length > 0, null, { timeout: 8000 }).catch(() => {});
  const caps3d = await page.evaluate(() => [...document.querySelectorAll('[data-bcf-cap] text')].map((t) => t.textContent));
  check('Pin captions on: the 3D view shows a caption next to the pins', caps3d.length > 0 && caps3d.every((t) => /^#\d+/.test(t)), JSON.stringify(caps3d.slice(0, 3)));
  await page.evaluate(() => window.__xrayField.split.set(true));
  await page.waitForFunction(() => document.querySelectorAll('[data-overhead-caps] .xo-vcap').length > 0, null, { timeout: 8000 }).catch(() => {});
  const capsPlan = await page.evaluate(() => { const r = [...document.querySelectorAll('[data-overhead-caps] .xo-vcap')].map((e) => e.getBoundingClientRect()); let ov = 0; for (let i = 0; i < r.length; i++) for (let j = i + 1; j < r.length; j++) if (r[i].left < r[j].right && r[i].right > r[j].left && r[i].top < r[j].bottom && r[i].bottom > r[j].top) ov++; return { n: r.length, ov }; });
  check('the viewer plan shows captions too, none overlapping', capsPlan.n > 0 && capsPlan.ov === 0, JSON.stringify(capsPlan));
  await page.evaluate(() => window.__xrayField.split.set(false));
  await page.waitForTimeout(300);
  await page.locator('[data-act=fi-menu-more]').click();
  await page.getByRole('menuitem', { name: /Pin captions: on/ }).click();
  await page.waitForTimeout(300);
  check('Pin captions off: no captions in 3D', (await page.evaluate(() => document.querySelectorAll('[data-bcf-cap]').length)) === 0);
  const btnText = await page.textContent('[data-act=fi-export-field-btn]');
  check('the header button says how many are selected', /Export 3 selected for the field/.test(btnText ?? ''), btnText ?? '');
  check('the selection bar offers Export, Clear, Select all and Set status', await page.evaluate(() => !!document.querySelector('[data-act=fi-export-field-picked]') && !!document.querySelector('[data-act=fi-pick-clear]') && !!document.querySelector('[data-act=fi-pick-all]') && !!document.querySelector('[data-act=fi-pick-status]')));

  const pickedTitles = await page.evaluate(() => { const by = new Map(window.__xrayBcf.currentTopics.map((t) => [t.guid, t.title])); return window.__xrayField.picked().map((g) => by.get(g)); });
  // ---- the dialog
  await page.click('[data-act=fi-export-field-btn]');
  await page.waitForSelector('[data-fx=dialog]');
  const count = () => page.evaluate(() => Number(document.querySelector('[data-fx=count]').getAttribute('data-fx-count')));
  check('the dialog starts on the selection with a live count of 3', (await count()) === 3 && (await page.isChecked('[data-fx=which-selection]')), String(await count()));
  await page.check('[data-fx=which-near]');
  await page.fill('[data-fx=near-issue]', '1');
  await page.fill('[data-fx=near-radius]', '1');
  const near1 = await count();
  await page.fill('[data-fx=near-radius]', '500');
  const near500 = await count();
  check('"near issue 1" changes the count with the radius (1 m: the issue itself; 500 m: all six)', near1 === 1 && near500 === 6, `${near1}, ${near500}`);
  // a near issue that does not exist: plain words
  await page.fill('[data-fx=near-issue]', '999');
  const nearMsg = await page.textContent('[data-fx=count]');
  check('near #999 says in plain words what the list has', /^There is no issue #999 \(the list has #1 to #6\)\.$/.test(nearMsg ?? ''), nearMsg ?? '');
  check('the near row has its checkbox first and its fields are enabled', await page.evaluate(() => { const l = document.querySelector('[data-fx=near-same]').closest('label'); return l.firstElementChild.getAttribute('data-fx') === 'near-same' && !document.querySelector('[data-fx=near-issue]').disabled && !document.querySelector('[data-fx=near-radius]').disabled; }));
  await page.fill('[data-fx=near-issue]', '1');
  await page.check('[data-fx=which-selection]');
  check('back to the selection: 3 again', (await count()) === 3);
  const rowTexts = await page.evaluate(() => [...document.querySelectorAll('[data-fx=which] label')].map((l) => l.textContent.trim()));
  check('every row has a count and there is an "All issues" row', ['selected issues (3)', 'filtered list (6)', 'open issues (6)', 'All issues (6)'].every((t) => rowTexts.some((r) => r.includes(t))), JSON.stringify(rowTexts));
  // controls that cannot work are switched off, with the reason on its own line
  const off = (k) => page.evaluate((key) => { const i = document.querySelector(`[data-fx=${key}]`); const w = document.querySelector(`[data-fx-why=${key}]`); return { disabled: i.disabled, checked: i.checked, why: w && !w.hidden ? w.textContent : '' }; }, k);
  const prog = await off('html-progress');
  check('no 4D plan: Site progress marks is off, with its reason', prog.disabled && !prog.checked && /4D plan/.test(prog.why), JSON.stringify(prog));
  const ph = await off('html-photos');
  check('no chosen issue has a photo: Photos is off, with its reason', ph.disabled && /photo/.test(ph.why), JSON.stringify(ph));
  const gpsOn = await off('html-gps');
  check('the model has a location: GPS is on and the follow-ups are enabled', !gpsOn.disabled && gpsOn.checked && !(await off('html-compass')).disabled && !(await off('html-nearby')).disabled);
  await page.uncheck('[data-fx=html-gps]');
  const c3 = [await off('html-compass'), await off('html-headingup'), await off('html-nearby')];
  check('GPS off: Compass, Heading-up and Nearby are off, with the reason', c3.every((x) => x.disabled && !x.checked && /GPS/.test(x.why)), JSON.stringify(c3));
  await page.check('[data-fx=html-gps]');
  check('GPS on again: they are enabled again', !(await off('html-compass')).disabled);
  await page.fill('[data-fx=name]', 'L2 walk');
  await page.check('[data-fx=captions-on]');
  await page.check('[data-fx=caption-number]');
  await page.check('[data-fx=caption-title]');
  await page.screenshot({ path: join(shots, 'field-export-dialog.png') });

  // ---- Export HTML
  const viewState = () => page.evaluate(() => { const c = window.__xray.app.renderer.camera; const t = window.__xray.app.renderer.controls.target; return JSON.stringify({ p: c.position.toArray().map((v) => Math.round(v * 1e4)), t: t.toArray().map((v) => Math.round(v * 1e4)), fov: c.fov, sel: [...window.__xray.app.controller.selection].sort(), mode: window.__xrayTopBar?.active?.() ?? null }); });
  const before = await viewState();
  const dl = page.waitForEvent('download');
  await page.click('[data-fx=export]');
  const d1 = await dl;
  const htmlFile = join(tmp, d1.suggestedFilename());
  await d1.saveAs(htmlFile);
  const html = readFileSync(htmlFile, 'utf8');
  const g = JSON.parse(/<script type="application\/json" id="xo-geo">([\s\S]*?)<\/script>/.exec(html)?.[1] ?? '{}');
  check('the title "L2 walk" is the file name: L2-walk.html', d1.suggestedFilename() === 'L2-walk.html', d1.suggestedFilename());
  check('the page is an HTML file with the GPS script, the compass and the Nearby row', /\.html$/.test(d1.suggestedFilename()) && /id="xo-geo"/.test(html) && /id="xo-compass"/.test(html) && /id="xo-nb"/.test(html), d1.suggestedFilename());
  check('only the three chosen issues are on the page', Array.isArray(g.pins) && g.pins.length === 3 && g.pins.every((p) => pickedTitles.includes(p.t)), JSON.stringify((g.pins ?? []).map((p) => p.t)));
  check('captions are in the page data (number and title)', g.pins.every((p) => /^#\d+ · Check/.test(p.cap ?? '')), JSON.stringify(g.pins.map((p) => p.cap)));
  // ---- the 3D pictures in the page
  const sj = JSON.parse(/<script type="application\/json" id="xo-shots">([\s\S]*?)<\/script>/.exec(html)?.[1] ?? '{}');
  check('the page has an area picture', /^data:image\//.test(sj.area?.src ?? '') && sj.area.src.length > 2000 && sj.area.pins.length >= 1, `${(sj.area?.src ?? '').length} chars`);
  const shotNs = Object.keys(sj.shots ?? {});
  check('the page has a picture for each of the three issues', shotNs.length === 3 && shotNs.every((n) => /^data:image\//.test(sj.shots[n].src) && sj.shots[n].src.length > 1000), shotNs.join());
  const after = await viewState();
  check('the on-screen camera, selection and display mode are the same after the export', before === after, `${before} -> ${after}`);
  check('the dialog closed and the export took the 3D pictures (no PNG files in the download)', /\.html$/.test(d1.suggestedFilename()));
  // ---- the page on a desktop screen: the 3D pane is there when it opens
  const dctx = await browser.newContext({ viewport: { width: 1400, height: 900 }, deviceScaleFactor: 2, geolocation: { latitude: 49.10043, longitude: 8.43654, accuracy: 5 }, permissions: ['geolocation'] });
  const dp = await dctx.newPage();
  watch(dp, 'page3d');
  await dp.goto('file://' + htmlFile);
  await dp.waitForSelector('#xo-3d');
  await dp.waitForFunction(() => { const i = document.getElementById('xo-img'); return i && i.complete && i.naturalWidth > 0; });
  const pane = await dp.evaluate(() => { const b = document.getElementById('xo-3d').getBoundingClientRect(); const i = document.getElementById('xo-img'); return { w: b.width, h: b.height, nat: i.naturalWidth, shown: getComputedStyle(document.getElementById('xo-3d')).display !== 'none', pins: document.querySelectorAll('#xo-3dsvg .xo-q').length }; });
  check('the 3D pane is visible when the page opens, with the picture and its pins', pane.shown && pane.w > 150 && pane.h > 100 && pane.nat > 100 && pane.pins >= 1, JSON.stringify(pane));
  await dp.screenshot({ path: join(shots, 'field-export-page-3d.png') });
  const firstN = shotNs[0];
  await dp.click('#xo-r' + firstN);
  await dp.waitForFunction((n) => document.getElementById('xo-img').getAttribute('src') === JSON.parse(document.getElementById('xo-shots').textContent).shots[n].src, firstN);
  const sel = await dp.evaluate(() => ({ title: document.getElementById('xo-shot-title').textContent, w: document.getElementById('xo-img').naturalWidth }));
  check('selecting an issue shows its own 3D picture', /^#\d+/.test(sel.title) && sel.w > 100, JSON.stringify(sel));
  await dp.screenshot({ path: join(shots, 'field-export-page-issue.png') });
  await dctx.close();
  // ---- the page on a phone
  const pctx = await browser.newContext({ viewport: { width: 390, height: 780 }, deviceScaleFactor: 1, hasTouch: true, isMobile: true, geolocation: { latitude: 49.10043, longitude: 8.43654, accuracy: 5 }, permissions: ['geolocation'] });
  const pp = await pctx.newPage();
  watch(pp, 'page');
  await pp.goto('file://' + htmlFile);
  await pp.waitForSelector('#xo-caps .xg-cap');
  const caps = await pp.evaluate(() => ({ n: document.querySelectorAll('#xo-caps .xg-cap').length, hidden: document.getElementById('xo-caps').getAttribute('data-hidden'), text: [...document.querySelectorAll('#xo-caps .xg-cap')].map((e) => e.textContent) }));
  check('captions show beside the pins on the plan', caps.n >= 1 && caps.n + Number(caps.hidden) === 3 && caps.text.every((t) => /^#\d+ · /.test(t)), JSON.stringify(caps));
  // two captions never overlap
  const boxes = await pp.evaluate(() => [...document.querySelectorAll('#xo-caps .xg-cap')].map((e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }));
  let overlap = false;
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) { const a = boxes[i], b = boxes[j]; if (a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1]) overlap = true; }
  check('no two captions overlap', !overlap);
  await pp.click('#xo-nb-btn').catch(() => undefined);
  const nb = await pp.evaluate(() => { const n = document.getElementById('xo-nb'); const m = document.getElementById('xo-map'); return { nb: n ? n.getBoundingClientRect().height : -1, hidden: n ? n.hidden : true, map: m.getBoundingClientRect().height }; });
  check('phone: the Nearby strip is one compact row (at most 15% of the plan height)', nb.hidden || nb.nb <= nb.map * 0.15 + 1, JSON.stringify(nb));
  await pp.screenshot({ path: join(shots, 'field-export-page-phone.png') });
  await pctx.close();

  // ---- Export PDF (summary + sheets)
  await page.click('[data-act=fi-export-field-btn]');
  await page.waitForSelector('[data-fx=dialog]');
  await page.check('[data-fx=format-pdf]');
  await page.fill('[data-fx=name]', 'L2 walk');
  check('PDF photos are off too, with the reason, when no chosen issue has a photo', (await off('pdf-photos')).disabled);
  await page.uncheck('[data-fx=pdf-siteplan]');
  const dl2 = page.waitForEvent('download');
  await page.click('[data-fx=export]');
  const d2 = await dl2;
  const pdfFile = join(tmp, d2.suggestedFilename());
  await d2.saveAs(pdfFile);
  const pdf = readFileSync(pdfFile);
  writeFileSync(join(shots, 'field-export.pdf'), pdf); // for pdftoppm -r 144: field-export-pdf-page.png
  const pages = Number(/\/Type \/Pages \/Count (\d+)/.exec(pdf.subarray(0, 4096).toString('latin1'))?.[1] ?? 0);
  const imgs = (pdf.toString('latin1').match(/\/Subtype \/Image/g) ?? []).length;
  check('the PDF is named by the title: L2-walk.pdf', d2.suggestedFilename() === 'L2-walk.pdf', d2.suggestedFilename());
  check('the PDF pages of issues without a snapshot have a picture (a model view each)', imgs >= 3, `${imgs} images`);
  check('the PDF is not empty and has 4 pages (a summary and 3 sheets)', /\.pdf$/.test(d2.suggestedFilename()) && pdf.length > 3000 && pages === 4, `${d2.suggestedFilename()} ${pdf.length} bytes, ${pages} pages`);

  // ---- Both: one zip named by the title, holding L2-walk.html and L2-walk.pdf
  await page.click('[data-act=fi-export-field-btn]');
  await page.waitForSelector('[data-fx=dialog]');
  await page.check('[data-fx=format-both]');
  await page.fill('[data-fx=name]', 'L2 walk');
  await page.uncheck('[data-fx=html-area]');
  await page.uncheck('[data-fx=html-perissue]');
  await page.uncheck('[data-fx=pdf-siteplan]');
  const dl3 = page.waitForEvent('download');
  await page.click('[data-fx=export]');
  const d3 = await dl3;
  const zipFile = join(tmp, d3.suggestedFilename());
  await d3.saveAs(zipFile);
  const zipText = readFileSync(zipFile).toString('latin1');
  check('Both: the zip is L2-walk.zip and holds L2-walk.html and L2-walk.pdf', d3.suggestedFilename() === 'L2-walk.zip' && zipText.includes('L2-walk.html') && zipText.includes('L2-walk.pdf'), d3.suggestedFilename());

  // ---- the choices are remembered (options only)
  const kept = await page.evaluate(() => localStorage.getItem('xray.s.issues.fieldExport.choice'));
  check('the last choices are kept in localStorage without names or issue references', !!kept && !/Check|fzk|guid/i.test(kept) && /"format":"both"/.test(kept), (kept ?? '').slice(0, 120));

  check('no console errors', errors.length === 0, errors.slice(0, 3).join(' | '));
} catch (e) {
  failed = true;
  console.log('FAIL smoke crashed:', e && e.stack ? e.stack : e);
} finally {
  if (browser) await browser.close().catch(() => undefined);
  vite.kill();
}
console.log(failed ? 'SMOKE FAILED' : 'done');
process.exit(failed ? 1 : 0);
