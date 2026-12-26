// Smoke test of the field marks and the way back (WP6, WP7 of docs/design/field-export-review.md), on /?model=fzk-haus:
//   - the viewer exports a live field page (6 issues); the page opens on an iPhone 13 context with a MOCKED device position and a recorded request log;
//   - three issues are marked (Done, Constrained, Question), one gets a note and one a photo (a JPEG that carries an EXIF block with a fake GPS stamp);
//     the page is reloaded: marks, note, photo, "1 of 6 done" and the unsent count are all still there; the To do filter and the Next bar follow the marks;
//   - Send: the Send sheet says what is in the file ("3 marks, 1 note, 1 photo in 3 issues"), Download gives <title>-field-<date>.bcfzip;
//   - privacy: the zip, localStorage, IndexedDB, the DOM and every request hold neither coordinate of the mocked device position; no name unless typed
//     (then only the typed one, and only after opting in); the photo in the zip is a JPEG without an EXIF block; requests: the file only; no console error;
//   - the viewer's own parser reads the zip (3 topics, the same GUIDs, the new statuses, 1 snapshot);
//   - WP7 (office import): the viewer opens the zip with Issues > Open BCF: 3 issues updated, 1 photo, 0 new; again: nothing changes; a status changed in the
//     office after the export keeps the office status, gets the "Changed on both sides" label and a comment.
//   - contrast (bench/lib-contrast.mjs): the page, in light and dark colour scheme and in Sun mode, on a phone, a phone on its side and a desktop, at rest, with an
//     issue selected, with the tools panel open: body text 7:1 and every other text 4.5:1 against its effective background;
//   - screenshots in $FM_SHOTS (marks sheet, Send sheet, phone portrait and landscape, desktop).
// Usage: SMOKE_PORT=5811 FM_SHOTS=/tmp/fx-after node bench/smoke-field-marks.mjs
import { spawn } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { auditContrast, formatAudit } from './lib-contrast.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5811);
const shots = process.env.FM_SHOTS ?? join(tmpdir(), 'xray-fm-shots');
mkdirSync(shots, { recursive: true });
const tmp = mkdtempSync(join(tmpdir(), 'xray-fm-smoke-'));
function loadPlaywright() {
  for (const c of [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright', 'playwright'].filter(Boolean)) {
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
let failed = false;
const check = (name, ok, detail = '') => { if (!ok) failed = true; console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`); };
const errors = [];
const watch = (page, tag) => { page.on('console', (m) => { if (m.type() === 'error') errors.push(`[${tag}] ${m.text()}`); }); page.on('pageerror', (e) => errors.push(`[${tag} pageerror] ${e.message}`)); };

// the mocked device position: nowhere near a pin, and its digits appear nowhere else
const DEV = { latitude: 49.100612, longitude: 8.436731, accuracy: 8 };
const DEV_STRS = ['49.100612', '8.436731', '49.1006', '8.4367'];
const hasDev = (text) => DEV_STRS.some((s) => text.includes(s));

/** A small JPEG with an EXIF APP1 block that holds a fake GPS stamp and a device name (inserted after the SOI of a canvas JPEG). */
async function jpegWithExif(page) {
  const b64 = await page.evaluate(() => { const c = document.createElement('canvas'); c.width = 320; c.height = 240; const g = c.getContext('2d'); g.fillStyle = '#c33'; g.fillRect(0, 0, 320, 240); g.fillStyle = '#fff'; g.fillRect(40, 40, 120, 80); return c.toDataURL('image/jpeg', 0.9).split(',')[1]; });
  const jpg = Buffer.from(b64, 'base64');
  const payload = Buffer.from('Exif\0\0MM\0*\0\0\0\x08MOCKGPS 49.100612 N 8.436731 E MOCKPHONE-X1\0');
  const seg = Buffer.concat([Buffer.from([0xff, 0xe1, (payload.length + 2) >> 8, (payload.length + 2) & 255]), payload]);
  return Buffer.concat([jpg.subarray(0, 2), seg, jpg.subarray(2)]);
}

let browser;
try {
  await waitForServer();
  browser = await chromium.launch({ args: ['--disable-gpu'] });
  // ------------------------------------------------------------ the viewer: six issues, one live page
  const vctx = await browser.newContext({ viewport: { width: 1400, height: 860 }, acceptDownloads: true });
  const vp = await vctx.newPage();
  vp.setDefaultTimeout(Number(process.env.SMOKE_TIMEOUT ?? 120000));
  watch(vp, 'viewer');
  await vp.goto(`http://127.0.0.1:${port}/?model=fzk-haus`);
  await vp.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
  await vp.evaluate(async () => { for (let i = 0; i < 120; i++) { await window.__xrayMap.setManual({ lat: 49.10043, lon: 8.43654, rotation: 20 }, true); if (window.__xrayMap.georef()) return; await new Promise((r) => setTimeout(r, 250)); } });
  const made = await vp.evaluate(async () => {
    const m = window.__xray.app.controller.model;
    const els = m.elements.filter((e) => /IfcWall|IfcSlab|IfcWindow|IfcDoor|IfcRoof/.test(e.ifcClass)).slice(0, 400);
    const xs = els.map((e) => (e.bounds[0] + e.bounds[3]) / 2), zs = els.map((e) => (e.bounds[2] + e.bounds[5]) / 2);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), z0 = Math.min(...zs), z1 = Math.max(...zs);
    const spots = [[0.1, 0.1], [0.9, 0.15], [0.85, 0.9], [0.15, 0.85], [0.5, 0.5], [0.5, 0.05]];
    const out = [];
    let i = 0;
    for (const [fx, fz] of spots) { i++; out.push(window.__xrayBcf.createTopic({ title: `Check ${i}`, type: 'Punch', status: 'Open', snapshot: false, viewpoint: false, pin: [x0 + fx * (x1 - x0), 0.5, z0 + fz * (z1 - z0)] }).guid); }
    return out;
  });
  check('six pinned issues', made.length === 6);
  await vp.evaluate(() => window.__xrayIssues.open('issues'));
  await vp.evaluate(async () => { await window.__xrayField.overhead.open({}); });
  await vp.waitForSelector('[data-overhead] [data-overhead-map] .xo-pin', { state: 'attached' });
  await vp.waitForFunction(() => !!window.__xrayField.overhead.view.data()?.geo, null, { timeout: 20000 });
  await vp.evaluate(() => { const g = document.querySelector('[data-field=overhead-gps]'); if (g && !g.checked) g.click(); });
  const exp = await vp.evaluate(async () => { const r = await window.__xrayField.overhead.view.exportFile('html', false); return r ? { name: r.name, text: r.text } : null; });
  const fileA = join(tmp, exp.name);
  writeFileSync(fileA, exp.text);
  check('the page has the runtime, the marks and the CSP of a file with no network', /id="xf-runtime"/.test(exp.text) && /"mk":1/.test(exp.text) && /default-src 'none'/.test(exp.text) && /connect-src 'none'/.test(exp.text));
  check('the page carries the topic GUIDs of the issues and the export time', made.every((g) => exp.text.includes(g)) && /"made":"20\d\d-/.test(exp.text));

  // ------------------------------------------------------------ the page on a phone
  const requests = [];
  const mkCtx = async (opts) => {
    const c = await browser.newContext({ ...opts, acceptDownloads: true, geolocation: DEV, permissions: ['geolocation'], deviceScaleFactor: 2 });
    return c;
  };
  const ctx = await mkCtx(devices['iPhone 13']);
  ctx.on('request', (r) => requests.push(r.url()));
  const pg = await ctx.newPage();
  watch(pg, 'phone');
  // Update mode is on when the link ends in #update (the marking workflow of the page; Read mode hides it)
  const open = async (p) => { await p.goto('file://' + fileA + '#update'); await p.waitForSelector('#xf-nav'); await p.waitForTimeout(300); };

  // ---- Read mode (the default) hides the marking workflow; the Update switch in the tools brings it back and a mark survives switching back
  {
    const cR = await mkCtx(devices['iPhone 13']);
    const pr = await cR.newPage();
    watch(pr, 'read');
    await pr.goto('file://' + fileA);
    await pr.waitForSelector('#xf-dots');
    await pr.waitForTimeout(300);
    await pr.evaluate(() => window.XO.select(1));
    await pr.waitForTimeout(300);
    const vis = (sel) => pr.locator(sel).isVisible();
    check('Read mode: marks, Next bar, Send, the count, the filter and the Sun button are not shown', !(await vis('#xf-marks')) && !(await vis('#xf-nav')) && !(await vis('#xf-send-btn')) && !(await vis('#xf-count')) && !(await vis('#xo-sun')), '');
    check('Read mode: the page title is whole (no count beside it)', await pr.evaluate(() => { const t = document.getElementById('xf-title'); return t.scrollWidth <= t.clientWidth + 1; }), '');
    const card = await pr.evaluate(() => {
      const r = (id) => document.getElementById(id).getBoundingClientRect();
      const st = r('xf-stage'), sh = r('xf-sheet'), pin = r('xo-p1'), t = document.getElementById('xf-sh-t'), sheet = document.getElementById('xf-sheet');
      return { stageH: Math.round(st.height), stageBottom: Math.round(st.bottom), cardTop: Math.round(sh.top), noScroll: sheet.scrollHeight <= sheet.clientHeight + 1, titleWhole: t.scrollHeight <= t.clientHeight + 1, pinIn: pin.top >= st.top && pin.bottom <= st.bottom && pin.left >= st.left && pin.right <= st.right, cardMax: sh.height <= innerHeight / 2 + 1 };
    });
    check('card: the stage is 290 px or more and ends where the card begins, the selected pin is in the stage', card.stageH >= 290 && Math.abs(card.stageBottom - card.cardTop) <= 1 && card.pinIn, JSON.stringify(card));
    check('card: the whole title and description show without a scroll, and the card is at most half the screen', card.noScroll && card.titleWhole && card.cardMax, JSON.stringify(card));
    await pr.click('#xf-dots');
    check('the tools hold the Update switch (off) and the Sun switch', (await pr.getAttribute('#xf-upd-sw', 'aria-checked')) === 'false' && (await vis('#xf-sun-sw')), '');
    await pr.click('#xf-upd-sw');
    await pr.click('#xf-dots');
    check('Update switch: marks, Next bar, Send and the count show', (await vis('#xf-marks')) && (await vis('#xf-nav')) && (await vis('#xf-send-btn')) && (await vis('#xf-count')), '');
    await pr.click('#xf-m-done');
    await pr.click('#xf-dots');
    await pr.click('#xf-upd-sw');
    await pr.click('#xf-dots');
    const back = await pr.evaluate(() => ({ cls: document.getElementById('xo-p1').getAttribute('class'), dot: !document.getElementById('xf-dotmark').hidden, sw: document.getElementById('xf-upd-t').textContent }));
    check('back in Read mode: the mark stays on the pin, the tools button carries a dot and the switch says what is not sent', /xf-m-done/.test(back.cls) && back.dot && /not sent/.test(back.sw) && !(await vis('#xf-marks')), JSON.stringify(back));
    await pr.click('#xf-dots');
    await pr.click('#xf-sun-sw');
    check('the Sun switch turns the page into Sun mode through the hidden button', await pr.evaluate(() => document.documentElement.classList.contains('xo-sun') && document.getElementById('xf-sun-sw').getAttribute('aria-checked') === 'true'), '');
    await pr.click('#xf-sun-sw');
    await pr.click('#xf-dots');
    await pr.click('#xf-sh-x');
    check('× clears the selection and the card goes', await pr.evaluate(() => window.XO.sel() === null && document.getElementById('xf-sheet').hidden), '');
    await cR.close();
  }
  await open(pg);
  const sel = (n) => pg.evaluate((k) => window.XO.select(k), n);
  const shape = async () => pg.evaluate(() => ({
    sh: document.documentElement.scrollHeight, ih: innerHeight, sw: document.documentElement.scrollWidth, iw: innerWidth,
    count: document.getElementById('xf-count').innerText.replace(/\s+/g, ' '),
  }));
  const g0 = await shape();
  check('phone: 6 issues in the bar, no document scroll', /6 of 6|0 of 6 done/.test(g0.count) && g0.sh === g0.ih && g0.sw <= g0.iw, JSON.stringify(g0));

  // issue 1: Done + note + photo
  await sel(1);
  await pg.click('#xf-m-done');
  await pg.fill('#xf-note', 'Patched and painted');
  await pg.click('#xf-note-save');
  const photo = await jpegWithExif(pg);
  writeFileSync(join(tmp, 'site.jpg'), photo);
  await pg.setInputFiles('#xf-photo', { name: 'IMG_0001.jpg', mimeType: 'image/jpeg', buffer: photo });
  await pg.waitForSelector('#xf-thumbs img', { timeout: 15000 });
  await sel(2);
  await pg.click('#xf-m-constrained');
  await pg.selectOption('#xf-why', 'access');
  await sel(3);
  await pg.click('#xf-m-question');
  const after3 = await pg.evaluate(() => ({ count: document.getElementById('xf-count').innerText.replace(/\s+/g, ' '), pins: ['1', '2', '3'].map((n) => document.getElementById('xo-p' + n).getAttribute('class')), send: document.getElementById('xf-send-btn').textContent }));
  check('three marks: "1 of 6 done", the pins change shape, the bar counts what is not sent', /1 of 6 done/.test(after3.count) && /xf-m-done/.test(after3.pins[0]) && /xf-m-constrained/.test(after3.pins[1]) && /xf-m-question/.test(after3.pins[2]) && /3 changes? not sent|5 changes? not sent/.test(after3.count) && /^Send \d/.test(after3.send), JSON.stringify(after3));
  await pg.screenshot({ path: join(shots, 'marks-sheet-portrait.png') });

  // reload: all still there, also when the browser lost localStorage of the page (it does, for a page opened from a file)
  await pg.waitForTimeout(500);
  await pg.evaluate(() => { for (const k of Object.keys(localStorage)) if (k.startsWith('xf-marks')) localStorage.removeItem(k); });
  await pg.reload();
  await pg.waitForSelector('#xf-nav');
  await pg.waitForTimeout(300);
  await sel(1);
  const re = await pg.evaluate(() => ({ count: document.getElementById('xf-count').innerText.replace(/\s+/g, ' '), done: document.getElementById('xf-m-done').getAttribute('aria-pressed'), note: document.getElementById('xf-note').value, thumbs: document.querySelectorAll('#xf-thumbs img').length, p2: document.getElementById('xo-p2').getAttribute('class') }));
  await pg.waitForFunction(() => document.querySelectorAll('#xf-thumbs img').length === 1, null, { timeout: 8000 }).catch(() => {});
  const thumbs = await pg.evaluate(() => document.querySelectorAll('#xf-thumbs img').length);
  check('reload: the mark, the note, the photo and the count are still there', /1 of 6 done/.test(re.count) && re.done === 'true' && re.note === 'Patched and painted' && thumbs === 1 && /xf-m-constrained/.test(re.p2), JSON.stringify({ ...re, thumbs }));

  // To do filter and the Next bar
  await pg.click('#xf-sh-x'); // back to the list (the at-rest card of a phone)
  check('the list is the at-rest card: the head and at least 3 rows show, and the filter is in its head in Update mode', await pg.evaluate(() => { const l = document.getElementById('xf-list').getBoundingClientRect(); const rows = [...document.querySelectorAll('#xo-table tbody tr')].filter((r) => { const b = r.getBoundingClientRect(); return b.height > 0 && b.top >= l.top && b.bottom <= l.bottom + 1; }).length; return l.height > 0 && rows >= 3 && document.getElementById('xf-filter').getBoundingClientRect().height > 0; }), '');
  const sc0 = await pg.evaluate(() => { const t = document.querySelector('#xf-list .tw'); t.scrollTop = 96; return t.scrollTop; });
  await pg.click('#xo-r5');
  const picked = await pg.evaluate(() => ({ sel: window.XO.sel(), card: !document.getElementById('xf-sheet').hidden, list: getComputedStyle(document.getElementById('xf-list')).display }));
  await pg.click('#xf-sh-x');
  const sc1 = await pg.evaluate(() => document.querySelector('#xf-list .tw').scrollTop);
  check('a row tap selects and shows the card; × returns to the list at the same scroll position', picked.sel === 5 && picked.card && picked.list === 'none' && sc0 > 0 && sc1 === sc0, JSON.stringify([picked, sc0, sc1]));
  await pg.click('#xf-filter');
  const todo = await pg.evaluate(() => ({ rows: [...document.querySelectorAll('#xo-table tbody tr')].filter((r) => r.offsetParent !== null).length, next: document.getElementById('xf-nav').getAttribute('data-count') }));
  check('To do filter: the done issue leaves the list and the Next bar', todo.rows === 5 && todo.next === '5', JSON.stringify(todo));
  await pg.click('#xf-filter');
  await sel(1);

  // geolocation on: still never in storage or in the DOM
  await pg.click('#xf-dots');
  await pg.click('#xf-loc');
  await pg.click('#xf-dots');
  await pg.waitForTimeout(800);

  // Send
  await pg.click('#xf-send-btn');
  await pg.waitForFunction(() => !document.getElementById('xf-send-dl').disabled, null, { timeout: 15000 });
  const sheet = await pg.evaluate(() => ({ sum: document.getElementById('xf-send-sum').textContent, share: document.getElementById('xf-send-share').hidden, name: document.getElementById('xf-name').checked }));
  check('the Send sheet says what is in the file; the name is off by default', /^3 marks, 1 note, 1 photo in 3 issues\.$/.test(sheet.sum) && !sheet.name, JSON.stringify(sheet));
  await pg.screenshot({ path: join(shots, 'send-sheet-portrait.png') });
  const [dl] = await Promise.all([pg.waitForEvent('download'), pg.click('#xf-send-dl')]);
  const zipPath = join(tmp, dl.suggestedFilename());
  await dl.saveAs(zipPath);
  check('Download gives <title>-field-<date>.bcfzip', /^[\w.-]+-field-\d{4}-\d\d-\d\d\.bcfzip$/.test(dl.suggestedFilename()), dl.suggestedFilename());
  const unsentAfter = await pg.evaluate(() => document.getElementById('xf-send-btn').textContent);
  check('after Send nothing is "not sent"', unsentAfter === 'Send', unsentAfter);

  // a crew reads what to do, not how the page works
  const words = await pg.evaluate(() => { const o = []; const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); while (w.nextNode()) { const e = w.currentNode.parentElement; if (!e.closest('script,style')) o.push(w.currentNode.textContent); } document.querySelectorAll('[title],[aria-label]').forEach((e) => o.push(e.title, e.getAttribute('aria-label') ?? '')); return o; });
  const tech = words.filter((s) => /this device|this phone|this browser|in this page|on this page|memory|network|https|\bbcf\b|IfcMap|EPSG|storage|elements drawn|calibrat/i.test(s));
  check('no text about how the page works', !tech.length, tech.map((s) => s.trim().slice(0, 80)).join(' | '));

  // privacy scans
  const zipBytes = readFileSync(zipPath);
  const zlatin = zipBytes.toString('latin1');
  const store = await pg.evaluate(async () => {
    const out = { ls: JSON.stringify(Object.fromEntries(Object.keys(localStorage).map((k) => [k, localStorage.getItem(k)]))), idb: '' };
    try {
      const dbs = indexedDB.databases ? await indexedDB.databases() : [];
      for (const d of dbs) {
        const db = await new Promise((res, rej) => { const r = indexedDB.open(d.name); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
        for (const name of db.objectStoreNames) {
          const all = await new Promise((res) => { const r = db.transaction(name).objectStore(name).getAll(); r.onsuccess = () => res(r.result); });
          for (const rec of all) out.idb += JSON.stringify({ ...rec, bytes: undefined }) + new TextDecoder('latin1').decode(new Uint8Array(rec.bytes));
        }
        db.close();
      }
    } catch (e) { out.idb += 'ERR ' + e; }
    return out;
  });
  const dom = await pg.evaluate(() => document.documentElement.outerHTML);
  check('privacy: the device position is in neither storage, the DOM nor the zip', !hasDev(store.ls) && !hasDev(store.idb) && !hasDev(dom.replace(/<script[\s\S]*?<\/script>/g, '')) && !hasDev(zlatin), `ls ${store.ls.length}b, idb ${store.idb.length}b`);
  check('privacy: no name is stored unless the person opted in', !/"name"/.test(store.ls));
  // the photo in the zip: no EXIF block, no fake GPS stamp, no device name
  const jpgAt = zipBytes.indexOf(Buffer.from([0xff, 0xd8, 0xff]));
  const jpgPart = jpgAt >= 0 ? zipBytes.subarray(jpgAt, jpgAt + 400000) : Buffer.alloc(0);
  check('the photo in the return is a re-encoded JPEG: no EXIF block (no GPS, no device name)', jpgAt >= 0 && !jpgPart.includes('Exif') && !jpgPart.includes('MOCKGPS') && !jpgPart.includes('MOCKPHONE') && !zlatin.includes('MOCKGPS') && !zlatin.includes('MOCKPHONE'), `jpeg at ${jpgAt}`);
  check('the page asked for nothing but itself (no network request, nothing carries the position)', requests.every((u) => u.startsWith('file://')) && requests.length <= 2 && !requests.some(hasDev), JSON.stringify(requests));

  // the viewer's own parser reads the zip
  const zipB64 = zipBytes.toString('base64');
  const parsed = await vp.evaluate(async ([b64]) => {
    const { parseBcf } = await import('/src/bcf/parse.ts');
    const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
    const p = await parseBcf(bytes);
    return { v: p.versionId, topics: p.topics.map((t) => [t.guid, t.topicStatus, t.comments.length, t.viewpoints.filter((v) => v.snapshot).length, t.creationAuthor, t.comments.map((c) => c.author).join()]), warnings: p.warnings };
  }, [zipB64]);
  const want = new Map([[made[0], 'Done'], [made[1], 'Constrained'], [made[2], 'Question']]);
  check('the viewer parser reads the zip: 3 topics, the same GUIDs, the new statuses, 1 snapshot', parsed.topics.length === 3 && parsed.topics.every((t) => want.get(t[0]) === t[1]) && parsed.topics.reduce((n, t) => n + t[3], 0) === 1 && parsed.topics.every((t) => t[4] === 'Field'), JSON.stringify(parsed));

  // an opted-in name goes into the file, and only then
  await pg.click('#xf-send-btn');
  await pg.waitForFunction(() => !document.getElementById('xf-send-dl').disabled);
  await pg.check('#xf-name');
  await pg.fill('#xf-name-in', 'Sam Site');
  await pg.dispatchEvent('#xf-name-in', 'change');
  await pg.waitForTimeout(300);
  await pg.waitForFunction(() => !document.getElementById('xf-send-dl').disabled);
  const [dl2] = await Promise.all([pg.waitForEvent('download'), pg.click('#xf-send-dl')]);
  const zip2 = join(tmp, 'named-' + dl2.suggestedFilename());
  await dl2.saveAs(zip2);
  const parsed2 = await vp.evaluate(async ([b64]) => { const { parseBcf } = await import('/src/bcf/parse.ts'); const p = await parseBcf(Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))); return p.topics.map((t) => t.creationAuthor + '|' + t.comments.map((c) => c.author).join()); }, [readFileSync(zip2).toString('base64')]);
  check('opted in: the typed name is the author (and only that)', parsed2.every((s) => s.startsWith('Sam Site|')));
  await pg.click('#xf-send-x');
  await ctx.close();

  // ------------------------------------------------------------ in the preview of an app: a frame, where a download arrives nowhere (a real iPhone, 2026-12-26)
  {
    const fc = await browser.newContext({ ...devices['iPhone 13'], permissions: [] });
    const host = await fc.newPage();
    await host.setContent('<meta name="viewport" content="width=device-width"><iframe id="f" sandbox="allow-scripts allow-same-origin" style="position:fixed;inset:0;width:100%;height:100%;border:0"></iframe>');
    await host.evaluate((t) => { document.getElementById('f').srcdoc = t; }, exp.text);
    const f = await (await host.waitForSelector('#f')).contentFrame();
    await f.waitForSelector('#xf-send-btn', { state: 'attached' });
    check('app preview: the line for apps that run nothing is gone', (await f.locator('#xo-off').count()) === 0);
    await f.evaluate((g) => { const p = window.XO.pins.find((x) => x.g === g); window.XO.select(p.n); }, made[0]);
    await f.evaluate(() => { if (!document.body.classList.contains('xf-upd')) document.getElementById('xf-upd-sw').click(); });
    await f.locator('#xf-marks button', { hasText: 'Done' }).first().click();
    await f.click('#xf-send-btn');
    await f.waitForFunction(() => !document.getElementById('xf-send-dl').disabled);
    await f.click('#xf-send-dl');
    const at = () => f.evaluate(() => ({ msg: document.getElementById('xf-send-msg').textContent, ask: document.getElementById('xf-there-yes').offsetParent !== null, copy: document.getElementById('xf-copy').offsetParent !== null, btn: document.getElementById('xf-send-btn').textContent }));
    const a1 = await at();
    check('app preview: Download asks if the file is there; nothing counts as sent', a1.ask && !a1.copy && /Is it there\?$/.test(a1.msg) && a1.btn === 'Send 1', JSON.stringify(a1));
    await f.click('#xf-there-no');
    const a2 = await at();
    await f.evaluate(() => { window.__copied = ''; document.addEventListener('copy', () => { window.__copied = document.activeElement?.value ?? ''; }); Object.defineProperty(navigator, 'clipboard', { value: undefined }); });
    await host.screenshot({ path: join(shots, 'send-in-app.png') });
    await f.click('#xf-copy');
    const text = await f.evaluate(() => window.__copied);
    check('app preview: not there: the page says to open a browser, and the marks can be copied as text', !a2.ask && a2.copy && /cannot save the file/.test(a2.msg) && (await at()).btn === 'Send 1' && /, field update \d{4}-\d\d-\d\d\n#\d+ .*: Done\n$/.test(text) && !hasDev(text), JSON.stringify([a2, text, await at()]));
    await f.click('#xf-send-dl'); await f.click('#xf-there-yes');
    check('app preview: it is there: sent', (await at()).btn === 'Send', JSON.stringify(await at()));
    await fc.close();
    const off = await browser.newContext({ ...devices['iPhone 13'], javaScriptEnabled: false });
    const op = await off.newPage();
    await op.goto('file://' + fileA);
    await op.waitForTimeout(2300);
    check('an app that runs no scripts: the page says that its buttons do not work', /The buttons do not work in this app/.test(await op.locator('#xo-off').innerText()) && await op.locator('#xo-off').isVisible());
    await op.screenshot({ path: join(shots, 'no-scripts.png') });
    await off.close();
  }

  // ------------------------------------------------------------ WP7: the office reads the return
  const info = await vp.evaluate(async ([b64, guids]) => {
    const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
    const bcf = window.__xrayBcf;
    const snap = () => bcf.currentTopics.map((t) => [t.guid, t.topicStatus, t.comments.length, (t.photos ?? []).length, t.labels.join('|')]);
    const before = snap();
    const f = new File([bytes], 'return-field-2026-12-10.bcfzip');
    await bcf.load(f);
    const first = snap();
    const sum1 = { ...bcf.lastFieldReturn };
    const status1 = document.querySelector('[data-bcf-status], .is-status')?.textContent ?? '';
    await bcf.load(f);
    const second = snap();
    return { before, first, second, summary: sum1, sum2: { ...bcf.lastFieldReturn }, status1 };
  }, [readFileSync(zipPath).toString('base64'), made]);
  const byG = (a, g) => a.find((r) => r[0] === g);
  check('office import: 3 issues updated (status, comment), 1 photo, 0 new', info.first.length === info.before.length && made.slice(0, 3).every((g, i) => byG(info.first, g)[1] === ['Done', 'Constrained', 'Question'][i] && byG(info.first, g)[2] > byG(info.before, g)[2]) && made.slice(3).every((g) => byG(info.first, g)[1] === 'Open') && byG(info.first, made[0])[3] === 1, JSON.stringify(info.first.slice(0, 3)));
  check('office import: the summary says what happened', !!info.summary && info.summary.updated === 3 && info.summary.photos === 1 && info.summary.added === 0 && info.summary.both === 0, JSON.stringify(info.summary));
  check('office import again: nothing changes (0 updated, 0 photos)', JSON.stringify(info.second) === JSON.stringify(info.first) && info.sum2.updated === 0 && info.sum2.photos === 0 && info.sum2.comments === 0, JSON.stringify(info.sum2));

  // an office change after the export wins, and is flagged
  const both = await vp.evaluate(async ([b64, guids]) => {
    const bcf = window.__xrayBcf;
    const c = bcf;
    // reset issue 2 to Open as if the field had not touched it, then let the office change it AFTER the export time carried in the file
    const t = c.currentTopics.find((x) => x.guid === guids[1]);
    t.comments = t.comments.filter((x) => !/Field mark/.test(x.text));
    t.topicStatus = 'Resolved';
    t.modifiedAuthor = 'Office';
    t.modifiedDate = new Date(Date.now() + 60000).toISOString();
    const f = new File([Uint8Array.from(atob(b64), (ch) => ch.charCodeAt(0))], 'return-field-2026-12-10.bcfzip');
    await bcf.load(f);
    const t2 = c.currentTopics.find((x) => x.guid === guids[1]);
    return { status: t2.topicStatus, labels: t2.labels, comments: t2.comments.map((x) => x.text), summary: bcf.lastFieldReturn };
  }, [readFileSync(zipPath).toString('base64'), made]);
  check('office changed after the export: the office status stays, the issue is flagged "Changed on both sides" and a comment holds both values', both.status === 'Resolved' && both.labels.includes('Changed on both sides') && both.comments.some((x) => /Resolved/.test(x) && /Constrained/.test(x)) && both.summary.both === 1, JSON.stringify(both));

  // ------------------------------------------------------------ screenshots
  for (const [name, opts] of [['landscape', devices['iPhone 13 landscape']], ['desktop', { viewport: { width: 1400, height: 900 } }]]) {
    const c = await mkCtx(opts);
    const p = await c.newPage();
    watch(p, name);
    await p.goto('file://' + fileA + '#update');
    await p.waitForSelector('#xf-nav');
    await p.evaluate(() => window.XO.select(1));
    await p.waitForTimeout(500);
    await p.screenshot({ path: join(shots, `marks-${name}.png`) });
    await c.close();
  }
  // ------------------------------------------------------------ contrast: light, dark and Sun, three sizes, three states
  const cvs = [['phone', devices['iPhone 13']], ['landscape', devices['iPhone 13 landscape']], ['desktop', { viewport: { width: 1280, height: 800 } }]];
  let nAudited = 0;
  const bad = [];
  for (const scheme of ['dark', 'light']) for (const [vn, vopts] of cvs) for (const sun of [false, true]) {
    const c = await mkCtx({ ...vopts, colorScheme: scheme });
    const p = await c.newPage();
    watch(p, `contrast-${vn}-${scheme}`);
    await p.goto('file://' + fileA + '#update');
    await p.waitForSelector('#xf-nav');
    if (sun) await p.evaluate(() => document.documentElement.classList.add('xo-sun'));
    for (const state of ['rest', 'issue', 'tools']) {
      if (state === 'issue') { await p.evaluate(() => window.XO.select(1)); await p.waitForTimeout(500); }
      if (state === 'tools') { await p.locator('#xf-dots').click(); await p.waitForTimeout(300); }
      const a = await auditContrast(p);
      nAudited += a.rows.length;
      if (a.failures.length) bad.push(formatAudit(`${vn}/${scheme}${sun ? '/sun' : ''}/${state}`, { rows: a.failures, failures: a.failures }, 3));
      if (!sun && state === 'issue' && vn === 'phone') console.log(formatAudit(`worst, ${vn}/${scheme}/${state}`, a, 2));
    }
    await c.close();
  }
  check('text contrast: body text 7:1, other text 4.5:1, light and dark and Sun, phone, landscape and desktop', bad.length === 0 && nAudited > 500, `${nAudited} texts audited` + (bad.length ? '\n' + bad.slice(0, 4).join('\n') : ''));
  check('no console error anywhere (a CSP violation would be one)', errors.length === 0, errors.slice(0, 3).join(' | '));
} catch (e) {
  failed = true;
  console.log('FAIL smoke crashed: ' + (e instanceof Error ? e.stack : e));
  if (errors.length) console.log('console errors: ' + errors.slice(0, 5).join(' | '));
} finally {
  await browser?.close();
  vite.kill();
}
process.exit(failed ? 1 : 0);
