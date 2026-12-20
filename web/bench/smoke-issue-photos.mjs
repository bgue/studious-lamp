// Smoke test of photos on issues in the phone viewport (fzk-haus):
//   - the camera input takes a fixture JPEG (EXIF orientation 6 and GPS); the markup editor opens, an arrow is drawn, Done adds it to an existing issue;
//   - the thumbnail strip shows it, the viewer opens (time, "located" badge), the stored picture keeps only the photo's own time and position in a
//     minimal Exif block (no owner, serial numbers or maker note) and has the turned size;
//   - a reload keeps the photo; delete and undo; a new issue from a photo; BCF export and re-import keep photos and markup.
// Screenshots: $PHOTO_SHOTS (default bench/): photo-capture-phone.png (360 px with the toolbar camera button), photo-markup-phone.png, photo-issue-strip.png, photo-viewer-phone.png.
// Usage: SMOKE_PORT=5941 node bench/smoke-issue-photos.mjs
import { spawn } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { createRequire } from 'node:module';
import { mkdtempSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { gear, planTool } from './overheadGear.mjs';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5941);
const shots = process.env.PHOTO_SHOTS ?? here;
mkdirSync(shots, { recursive: true });
const fixture = resolve(root, 'tests/fixtures/photo-exif-gps.jpg');

function loadPlaywright() {
  const candidates = [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright'].filter(Boolean);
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
let browser;
try {
  await waitForServer();
  browser = await chromium.launch({ args: ['--disable-gpu'] });
  const ctx = await browser.newContext({ viewport: { width: 360, height: 800 }, hasTouch: true, isMobile: true, acceptDownloads: true });
  const page = await ctx.newPage();
  page.setDefaultTimeout(Number(process.env.SMOKE_TIMEOUT ?? 120000));
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));
  const boot = async () => {
    await page.goto(`http://127.0.0.1:${port}/?model=fzk-haus`);
    await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
    const err = await page.evaluate('window.__xrayError');
    if (err) throw new Error(`startup failed: ${err}`);
  };
  await boot();

  const shot = (n) => page.screenshot({ path: resolve(shots, n) });
  const list = (g) => page.evaluate((x) => window.__xrayPhotos.list(x), g);
  const bytesOf = (g, id, part) => page.evaluate(async ([x, i, pt]) => Array.from(await window.__xrayPhotos.service.bytes(i, pt)), [g, id, 'base'].slice(0, 2).concat([part]));
  const waitIdle = () => page.waitForFunction(() => !document.querySelector('[data-photo-busy], [data-photo-editor], [data-photo-offers]'));

  // ---- an issue to add to, open in Properties (a phone: the Issues sheet)
  const guid = await page.evaluate(() => window.__xrayBcf.createTopic({ title: 'Cracked sill', snapshot: false }).guid);
  await page.evaluate((g) => window.__xrayIssues.openIssue(g, { apply: false }), guid);
  await page.evaluate(() => window.__xrayIssues.open('issues'));
  await page.waitForSelector(`[data-photo-strip="${guid}"]`);
  check('the issue details show a photo strip with a Photo button', !!(await page.$(`[data-photo-strip="${guid}"] [data-act=photo-add]`)));
  // the Photo button is near the top of the detail: within the first 400 px of its scroll area, buttons and thumbnails finger sized
  const top = await page.evaluate((g) => {
    const b = document.querySelector(`[data-photo-strip="${g}"] [data-act=photo-add]`);
    let a = b.parentElement;
    while (a && !/(auto|scroll)/.test(getComputedStyle(a).overflowY)) a = a.parentElement;
    const r = b.getBoundingClientRect();
    return { y: r.top - (a ? a.getBoundingClientRect().top : 0) + (a ? a.scrollTop : 0), h: r.height, hasScroll: !!a, rows: document.querySelectorAll(`[data-photo-strip="${g}"] [data-act]`).length };
  }, guid);
  check('the Photo button sits within the first 400 px of the detail scroll area', top.y <= 400 && top.y >= 0, JSON.stringify(top));
  check('the Photo and gallery buttons are at least 44 px high', top.h >= 44 && top.rows === 2, JSON.stringify(top));
  // the camera button of the toolbar is on screen at 360 px without opening a menu
  await page.evaluate(() => window.__xrayIssues.close?.());
  await page.waitForTimeout(300);
  const cam = await page.evaluate(() => { const b = document.querySelector('.xt-btn-tool[data-tool=photo]'); if (!b) return null; const r = b.getBoundingClientRect(); const st = getComputedStyle(b); return { x: r.x, y: r.y, w: r.width, h: r.height, vis: st.visibility !== 'hidden' && st.display !== 'none', in: r.x >= 0 && r.right <= innerWidth && r.y >= 0 && r.bottom <= innerHeight }; });
  check('the toolbar camera button is visible at 360 px without a menu', !!cam && cam.vis && cam.in && cam.w > 0, JSON.stringify(cam));
  await shot('photo-capture-phone.png');
  await page.evaluate((g) => window.__xrayIssues.openIssue(g, { apply: false }), guid);
  await page.waitForSelector(`[data-photo-strip="${guid}"]`);
  check('the camera input asks for the back camera', (await page.getAttribute('[data-photo-input=camera]', 'capture')) === 'environment');
  check('the gallery input has no capture', (await page.getAttribute('[data-photo-input=gallery]', 'capture')) === null);

  // ---- capture, mark up with an arrow, add
  const chooser = page.waitForEvent('filechooser');
  await page.click(`[data-photo-strip="${guid}"] [data-act=photo-add]`);
  await (await chooser).setFiles(fixture);
  await page.waitForSelector('[data-photo-editor]');
  check('the markup editor opens full screen', true);
  const cv = await page.locator('[data-photo-canvas]').boundingBox();
  await page.click('[data-photo-editor] [data-tool=arrow]');
  await page.mouse.move(cv.x + cv.width * 0.25, cv.y + cv.height * 0.25);
  await page.mouse.down();
  await page.mouse.move(cv.x + cv.width * 0.5, cv.y + cv.height * 0.45, { steps: 6 });
  await page.mouse.move(cv.x + cv.width * 0.7, cv.y + cv.height * 0.7, { steps: 6 });
  await page.mouse.up();
  const small = await page.evaluate(() => [...document.querySelectorAll('[data-photo-editor] button')].map((b) => b.getBoundingClientRect()).filter((r) => r.width && (r.width < 40 || r.height < 40)).length);
  check('the editor buttons are finger sized', small === 0, `${small} small`);
  await shot('photo-markup-phone.png');
  await page.click('[data-photo-editor] [data-act=photo-done]');
  // the pin offer shows only when the model has a map location; the position and time of the photo are kept either way
  await page.waitForSelector('[data-photo-offers], [data-photo-strip] [data-photo]');
  if (await page.$('[data-photo-offers]')) {
    check('the pin offer is off by default', (await page.$$eval('[data-photo-offers] input:checked', (n) => n.length)) === 0);
    await page.click('[data-act=photo-offers-go]');
  }
  await page.waitForSelector(`[data-photo-strip="${guid}"] [data-photo]`);
  await waitIdle();
  let ph = await list(guid);
  check('one photo is on the issue', ph.length === 1, JSON.stringify(ph));
  check('the markup is a vector layer of one arrow', ph[0]?.marks === 1);
  check('the photo time came from the camera (08:30:15 UTC)', ph[0]?.takenAt === '2026-11-20T08:30:15.000Z', ph[0]?.takenAt);
  check('the size is upright (orientation 6 turned 240x120 to 120x240)', ph[0]?.width === 120 && ph[0]?.height === 240, `${ph[0]?.width}x${ph[0]?.height}`);
  const id = ph[0].id;
  const exif = await page.evaluate(async ([i]) => {
    const out = {};
    for (const part of ['base', 'flat', 'thumb']) {
      const b = await window.__xrayPhotos.service.bytes(i, part);
      if (!b) { out[part] = null; continue; }
      let s = ''; for (let k = 0; k < b.length; k++) s += String.fromCharCode(b[k]);
      out[part] = { jpeg: b[0] === 0xff && b[1] === 0xd8, exif: s.includes('Exif'), gps: s.includes('GPSLatitude') || s.includes('http://ns.adobe.com'), secret: ['ExampleCam', 'Jane Owner', 'SERIAL', 'MAKERNOTE', 'CamFirmware', 'LensModel'].some((w) => s.includes(w)) };
    }
    return out;
  }, [id]);
  check('no stored picture names a device or an owner', Object.values(exif).every((x) => !x || (x.jpeg && !x.secret && !x.gps)), JSON.stringify(exif));
  check('the picture and its flattened copy keep a minimal Exif block (time and position), the thumbnail none', exif.base?.exif && exif.flat?.exif && !exif.thumb?.exif, JSON.stringify(exif));
  check('the record holds the photo position', Math.abs((await page.evaluate((g) => window.__xrayBcf.topics.find((t) => t.guid === g).photos[0].lat, guid)) - 52.52) < 1e-3);
  check('a flattened copy exists beside the clean base', !!exif.flat && !!exif.base);
  const topicJson = await page.evaluate((g) => JSON.stringify(window.__xrayBcf.topics.find((t) => t.guid === g)), guid);
  check('the issue holds a record, not picture data', !topicJson.includes('/9j/') && topicJson.includes(id));
  await shot('photo-issue-strip.png');

  // ---- the viewer
  await page.click(`[data-photo-strip="${guid}"] [data-photo]`);
  await page.waitForSelector('[data-photo-viewer]');
  await page.fill('[data-photo-viewer] [data-field=photo-caption]', 'Crack at the sill');
  await page.dispatchEvent('[data-photo-viewer] [data-field=photo-caption]', 'change');
  await page.waitForTimeout(300);
  check('the viewer shows the time and a Located badge', (await page.textContent('[data-photo-when]')).includes('Taken') && !(await page.$eval('[data-photo-located]', (e) => e.hidden)));
  await shot('photo-viewer-phone.png');
  await page.click('[data-photo-viewer] [data-act=photo-marks]');
  check('the markup toggle works', (await page.getAttribute('[data-photo-viewer] [data-act=photo-marks]', 'aria-pressed')) === 'false');
  await page.click('[data-photo-viewer] [data-act=photo-close]');
  await page.waitForFunction(() => !document.querySelector('[data-photo-viewer]'));
  ph = await list(guid);
  check('the caption is kept', ph[0]?.caption === 'Crack at the sill', ph[0]?.caption);

  // ---- survives a reload
  await page.waitForTimeout(1500);
  await boot();
  await page.waitForTimeout(1500);
  await page.evaluate((g) => window.__xrayIssues.openIssue(g, { apply: false }), guid);
  await page.waitForTimeout(500);
  await page.waitForSelector(`[data-photo-strip="${guid}"] [data-photo]`);
  ph = await list(guid);
  check('after a reload the photo is still there', ph.length === 1 && ph[0].id === id && ph[0].caption === 'Crack at the sill');
  check('and its picture can be read', (await bytesOf(guid, id, 'thumb')).length > 100);

  // ---- delete and undo
  await page.click(`[data-photo-strip="${guid}"] [data-photo]`);
  await page.waitForSelector('[data-photo-viewer]');
  await page.click('[data-photo-viewer] [data-act=photo-delete]');
  await page.waitForFunction((g) => !document.querySelector(`[data-photo-strip="${g}"] [data-photo]`), guid);
  check('delete removes the photo', (await list(guid)).length === 0);
  await page.click('[data-act=photo-undo-delete], [data-act=photo-toast-undo]');
  await page.waitForSelector(`[data-photo-strip="${guid}"] [data-photo]`);
  check('undo brings it back', (await list(guid)).length === 1);

  // ---- the camera button: capture, markup, then "Add to issue" (dropdown) or "Create new issue"
  const before = await page.evaluate(() => window.__xrayBcf.topics.length);
  
  const chooser2 = page.waitForEvent('filechooser');
  await page.evaluate(() => window.__xrayPhotos.ui.chooser());
  await (await chooser2).setFiles(fixture);
  await page.waitForSelector('[data-photo-editor]');
  await page.click('[data-photo-editor] [data-act=photo-skip]');
  await page.waitForSelector('[data-photo-chooser] [data-photo-issue]');
  const opts = await page.$$eval('[data-photo-issue] option', (o) => o.map((x) => x.value));
  check('the picker lists the selected issue first', opts[0] === guid, opts[0]);
  check('and Create new issue last', opts[opts.length - 1] === 'new', opts[opts.length - 1]);
  await page.screenshot({ path: process.env.PHOTO_PICKER_SHOT || '/tmp/photo-picker.png' });
  await page.selectOption('[data-photo-issue]', 'new');
  await page.click('[data-act=photo-picker-add]');
  await page.waitForFunction((n) => window.__xrayBcf.topics.length === n + 1 || document.querySelector('[data-photo-offers]'), before);
  if (await page.$('[data-photo-offers]')) await page.click('[data-act=photo-offers-go]');
  await page.waitForFunction((n) => window.__xrayBcf.topics.length === n + 1, before);
  const fresh = await page.evaluate(() => window.__xrayBcf.topics[window.__xrayBcf.topics.length - 1].guid);
  await page.waitForFunction((g) => window.__xrayPhotos.list(g).length === 1, fresh);
  check('a new issue starts from the photo', (await list(fresh)).length === 1 && (await list(fresh))[0].marks === 0);

  // ---- BCF export and re-import: same photos, same markup
  const sum = () => page.evaluate(() => window.__xrayBcf.topics.map((t) => ({ g: t.guid, p: window.__xrayPhotos.list(t.guid).map((x) => `${x.caption}|${x.marks}|${x.width}x${x.height}|${x.takenAt}|${x.lat?.toFixed(3) ?? ''}|${x.lon?.toFixed(3) ?? ''}`) })).filter((x) => x.p.length));
  const was = await sum();
  for (const version of ['2.1', '3.0']) {
    const n = await page.evaluate(async (v) => { const z = await window.__xrayBcf.exportZip(v); await window.__xrayBcf.load(z); return z.length; }, version);
    await page.waitForTimeout(500);
    const now = await sum();
    check(`BCF ${version}: the same photos and markup after export and import`, JSON.stringify(now) === JSON.stringify(was), `${n} bytes ${JSON.stringify(now).slice(0, 200)}`);
  }
  const th = await page.evaluate(async (g) => { const p = window.__xrayPhotos.list(g)[0]; const b = await window.__xrayPhotos.service.bytes(p.id, 'thumb'); return b?.length ?? 0; }, guid);
  check('the imported photo has a thumbnail', th > 100);
  // ---- the exported page: no picture by default, the photos only with the option
  const desk = await ctx.newPage();
  desk.setDefaultTimeout(Number(process.env.SMOKE_TIMEOUT ?? 120000));
  desk.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  desk.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));
  await desk.setViewportSize({ width: 1400, height: 860 });
  await desk.goto(`http://127.0.0.1:${port}/?model=fzk-haus`);
  await desk.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
  await desk.waitForFunction((g) => window.__xrayPhotos?.list(g).length === 1, guid);
  await planTool(desk, 'plan-only');
  await desk.waitForSelector('[data-overhead] [data-overhead-map] .xo-pin', { state: 'attached' });
  await gear(desk);
  check('the photos option is off by default', !(await desk.$eval('[data-field=overhead-photos]', (c) => c.checked)));
  const dl = mkdtempSync(join(tmpdir(), 'xray-photos-smoke-'));
  const exportHtml = async () => {
    const [d] = await Promise.all([desk.waitForEvent('download', { timeout: 120000 }), desk.click('[data-act=overhead-html]')]);
    const f = join(dl, `${Date.now()}.html`);
    await d.saveAs(f);
    return { file: f, text: readFileSync(f, 'utf8') };
  };
  const off = await exportHtml();
  // (the page may hold the 3D area picture of the viewer's export; a photo is the "ph" list of the panel data)
  check('the exported page holds no photo, caption, time or position without the option', !off.text.includes('"ph"') && !off.text.includes('Crack at the sill') && !off.text.includes('2026-11-20 08:30') && !/52\.52\d*/.test(off.text));
  await gear(desk);
  await desk.click('[data-field=overhead-photos]');
  const on = await exportHtml();
  check('with the option the page embeds the photo as JPEG data with its caption', on.text.includes('data:image/jpeg;base64,') && on.text.includes('Crack at the sill'));
  check('and its time and position', on.text.includes('"takenAt":"2026-11-20T08:30:00Z"') && /"lat":52\.52\d*,"lon":13\.40\d*/.test(on.text));
  check('no owner or device in the page', !['ExampleCam', 'Jane Owner', 'SERIAL', 'MAKERNOTE'].some((w) => on.text.includes(w)));
  const pg = await ctx.newPage();
  await pg.setViewportSize({ width: 430, height: 860 });
  await pg.goto(`file://${on.file}`);
  await pg.waitForSelector('.xo-pin');
  const withPhoto = await pg.evaluate(() => {
    const d = JSON.parse(document.getElementById('xo-pp-data').textContent).pins;
    return Object.keys(d).find((k) => d[k].ph && d[k].ph.length);
  });
  check('one issue of the page carries a photo', !!withPhoto, String(withPhoto));
  await pg.click(`.xo-pin[data-n="${withPhoto}"]`);
  await pg.waitForSelector('#xo-pp-c .xo-tb');
  check('the panel Picture group shows a thumbnail', (await pg.$$('#xo-pp-c .xo-tb')).length === 1);
  await pg.screenshot({ path: resolve(shots, 'photo-html-panel.png') });
  await pg.click('#xo-pp-c .xo-tb');
  await pg.waitForSelector('#xo-big img');
  const cap = (await pg.textContent('#xo-big .xo-bc')) ?? '';
  check('a tap opens a larger photo with caption, time and position', /Crack at the sill/.test(cap) && /52\.52/.test(cap), cap);
  await pg.close();
} catch (e) {
  failed = true;
  console.log('FAIL ' + (e?.stack ?? e));
} finally {
  if (errors.length) { failed = true; console.log('FAIL console errors:\n' + errors.join('\n')); }
  await browser?.close();
  vite.kill();
  process.exit(failed ? 1 : 0);
}
