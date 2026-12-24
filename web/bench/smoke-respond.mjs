// Smoke test of pages that send their updates back (src/respond, tools/xray/responses.mjs; docs/design/register-and-responses.md), without the viewer:
//   - the command line makes a page with update buttons and a GPS page; `xray serve` runs on this computer; `xray responses add` gives copies its address;
//   - the pages are opened from disk (file://), as on a phone: mark, photo, initials, selfie, Send; what arrives is what was marked;
//   - no server: the update waits, is still there after a reload, and goes when the server is back; a revoked page says so and still saves its file;
//   - only the file and that one address are ever asked for; another path of the same server is blocked; a page without an address cannot send at all.
// Usage: node bench/smoke-respond.mjs   (RS_SHOTS=DIR for screenshots)
import { execFile, spawn } from 'node:child_process';
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { formatAudit, auditContrast } from './lib-contrast.mjs';

const here = dirname(fileURLToPath(import.meta.url)), root = resolve(here, '..');
const tmp = mkdtempSync(join(tmpdir(), 'xray-rs-smoke-')), at = (...n) => join(tmp, ...n);
const shots = process.env.RS_SHOTS ?? at('shots');
mkdirSync(shots, { recursive: true });
function loadPlaywright() {
  for (const c of [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright', 'playwright'].filter(Boolean)) {
    try { return createRequire(import.meta.url)(c); } catch { /* next */ }
  }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium, devices } = loadPlaywright();
let failed = false;
const check = (name, ok, detail = '') => { if (!ok) failed = true; console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail && !ok ? ` (${detail})` : ''}`); };
const xray = (...argv) => new Promise((ok) => { execFile(process.execPath, [join(root, 'tools/xray.mjs'), ...argv], { cwd: tmp, maxBuffer: 1e8 }, (e, out, err) => ok({ code: e ? e.code : 0, out, err })); });

let server = null, port = 0;
/** `xray serve` as its own program. */
async function up() {
  server = spawn(process.execPath, [join(root, 'tools/xray.mjs'), 'serve', '--register', at('register'), '--port', String(port)], { stdio: ['ignore', 'ignore', 'pipe'] });
  let log = '';
  await new Promise((ok, no) => { server.stderr.on('data', (d) => { log += d; const m = /http:\/\/127\.0\.0\.1:(\d+)\//.exec(log); if (m) { port = Number(m[1]); ok(); } }); server.once('exit', () => no(new Error(`serve stopped: ${log}`))); });
}
async function down() { if (!server) return; const s = server; server = null; s.removeAllListeners('exit'); await new Promise((ok) => { s.once('exit', ok); s.kill('SIGTERM'); setTimeout(() => s.kill('SIGKILL'), 3000).unref(); }); }
const stored = (r) => (existsSync(at('register', 'responses', r)) ? readdirSync(at('register', 'responses', r)) : []);
const responses = (r) => stored(r).filter((f) => f.endsWith('.json')).map((f) => JSON.parse(readFileSync(at('register', 'responses', r, f), 'utf8')).response).sort((a, b) => (a.sent < b.sent ? -1 : 1));
async function until(f, ms = 15000) { for (const t = Date.now(); Date.now() - t < ms;) { if (await f()) return true; await new Promise((r) => setTimeout(r, 100)); } return false; }

let browser;
try {
  writeFileSync(at('iss.json'), JSON.stringify({ format: 'xray-issue-import/1', source: { name: 'site', system: 'site' }, frame: 'ifc', units: 'm', issues: [1, 2, 3, 4, 5, 6].map((i) => ({ externalId: `T-${i}`, type: 'Punch', title: `Issue ${i}`, status: 'Open', x: i * 1.5, y: i, z: 1 })) }));
  const house = resolve(root, '../models/AC20-FZK-Haus.ifc');
  const first = await xray('run', 'issues.overhead', '--param', 'format=html', '--param', 'updates=true', '--param', 'panel=closed', '--issues', at('iss.json'), '--out', at('card.html'), house);
  const second = await xray('run', 'issues.exportField', '--param', 'which=all', '--param', 'pictures=none', '--issues', at('iss.json'), '--out', at('gps.html'), house);
  check('the command line makes the two pages', first.code === 0 && second.code === 0, `${first.err.slice(-200)}${second.err.slice(-200)}`);
  copyFileSync(at('card.html'), at('plain.html'));
  await up();
  const add = await xray('responses', 'add', at('card.html'), at('gps.html'), '--register', at('register'), '--to', `http://127.0.0.1:${port}`);
  check('responses add gives both an address', add.code === 0 && /2 pages can send/.test(add.out), add.err + add.out);

  browser = await chromium.launch({ args: ['--disable-gpu'] });
  const errors = [];
  /** A phone with the page open from disk, and a log of everything it asks for. */
  async function phone(file, device = 'iPhone 13') {
    const ctx = await browser.newContext({ ...devices[device], acceptDownloads: true });
    const asked = [];
    ctx.on('request', (r) => { if (!/^(data|blob):/.test(r.url())) asked.push(`${r.method()} ${r.url()}`); });
    const page = await ctx.newPage();
    page.setDefaultTimeout(20000);
    page.on('pageerror', (e) => errors.push(`${file}: ${e.message}`));
    await page.goto(pathToFileURL(at(file)).href);
    return { ctx, page, asked };
  }
  const text = (page, sel) => page.locator(sel).innerText();
  const jpeg = async (page, w, h) => Buffer.from(await page.evaluate(([w, h]) => { const c = document.createElement('canvas'); c.width = w; c.height = h; const g = c.getContext('2d'); g.fillStyle = '#27a'; g.fillRect(0, 0, w, h); g.fillStyle = '#fd4'; g.fillRect(w / 4, h / 4, w / 3, h / 3); return c.toDataURL('image/jpeg', 0.95).split(',')[1]; }, [w, h]), 'base64');

  // ---------------------------------------------------------------- a page with update buttons
  const a = await phone('card.html');
  const p = a.page;
  const url = `http://127.0.0.1:${port}/r/R-0001`;
  check('nothing is sent by opening the page; Send is there and off', a.asked.every((x) => x.startsWith('GET file:')) && await p.locator('#xu-bar .xr-open').isDisabled() && !(await p.locator('#xu-save').isVisible()), a.asked.join(' '));
  const open = (n) => p.evaluate((k) => { document.getElementById(`xo-r${k}`).click(); }, n);
  await open(1);
  await p.click('#xu-sec [data-xu=done]');
  await p.fill('#xu-note', 'Fitted');
  await p.setInputFiles('#xu-sec .xr-ph input', { name: 'a.jpg', mimeType: 'image/jpeg', buffer: await jpeg(p, 2400, 1800) });
  await p.waitForSelector('#xu-sec .xr-ph img[src^="data:"]');
  await open(2);
  check('the photo stays with its issue', await p.locator('#xu-sec .xr-ph img').count() === 0);
  await p.click('#xu-sec [data-xu=constrained]');
  await p.selectOption('#xu-why', 'access');
  await p.screenshot({ path: join(shots, 'card.png') });
  await p.click('#xu-sec .xr-open');
  check('the dialog says what goes and where', (await text(p, '#xr-sum')) === `2 updates and 1 photo to send to 127.0.0.1:${port}.`, await text(p, '#xr-sum'));
  check('no initials are filled in, and the selfie can be left out', (await p.inputValue('#xr-initials')) === '' && (await text(p, '#xr-go')) === 'Send without a selfie');
  await p.click('#xr-go');
  check('it asks for the initials first', /initials/.test(await text(p, '#xr-msg')) && a.asked.every((x) => x.startsWith('GET file:')));
  await p.fill('#xr-initials', 'JM');
  await p.setInputFiles('#xr-selfie', { name: 's.jpg', mimeType: 'image/jpeg', buffer: await jpeg(p, 1200, 1600) });
  await p.waitForSelector('#xr-box .xr-row img');
  await p.screenshot({ path: join(shots, 'send.png') });
  const contrast = await auditContrast(p);
  check('contrast with the dialog open', contrast.failures.length === 0, contrast.failures.length ? formatAudit('dialog', contrast) : '');
  await p.click('#xr-go');
  await p.waitForFunction(() => /^Received \d\d:\d\d\.$/.test(document.getElementById('xr-msg').textContent), null, { timeout: 20000 });
  await p.screenshot({ path: join(shots, 'received.png') });
  check('the pictures of who signed are gone from the dialog', await p.locator('#xr-box .xr-row img').count() === 0 && (await p.inputValue('#xr-initials')) === '');
  const got = responses('R-0001')[0];
  check('what arrived is what was marked', got.updates.map((u) => `${u.n} ${u.status} ${u.reason ?? ''} ${u.note ?? ''} ${u.photos?.length ?? 0}`).join('|') === '1 done  Fitted 1|2 constrained access  0' && got.signoff.initials === 'JM', JSON.stringify(got.updates));
  const jpgs = stored('R-0001').filter((f) => f.endsWith('.jpg'));
  const width = (f) => { const b = readFileSync(at('register', 'responses', 'R-0001', f)); for (let i = 2; i < b.length;) { if (b[i] === 0xff && b[i + 1] >= 0xc0 && b[i + 1] <= 0xc2) return Math.max(b.readUInt16BE(i + 5), b.readUInt16BE(i + 7)); i += 2 + b.readUInt16BE(i + 2); } return 0; };
  check('the photo is 1024 px and the selfie 480 px', jpgs.length === 2 && width(jpgs.find((f) => !f.includes('selfie'))) === 1024 && width(jpgs.find((f) => f.includes('selfie'))) === 480, jpgs.map((f) => `${f}:${width(f)}`).join(' '));
  check('only that one address was used', a.asked.filter((x) => !x.startsWith('GET file:')).every((x) => x === `POST ${url}`), [...new Set(a.asked)].join(' '));
  const keptText = await p.evaluate(() => JSON.stringify(localStorage));
  check('nothing about who signed, and no token, is left on the phone', !/JM|initials|selfie/.test(keptText) && !keptText.includes(await p.evaluate(() => window.XR_CONFIG.token)));
  await p.click('#xr-close');
  check('there is nothing more to send', await p.locator('#xu-bar .xr-open').isDisabled() && await p.locator('#xr-pill').isHidden());
  const other = await p.evaluate(async (u) => { try { await fetch(u, { method: 'POST', body: 'x' }); return 'sent'; } catch { return 'blocked'; } }, url.replace('R-0001', 'R-0002'));
  check('another path of the same server is blocked by the page itself', other === 'blocked', other);

  // the same issue again: its photo is there already
  await open(1);
  await p.fill('#xu-note', 'Fitted and tested');
  const before = a.asked.length;
  await p.click('#xu-sec .xr-open');
  await p.fill('#xr-initials', 'JM');
  await p.click('#xr-go');
  check('a changed note goes as an update of its own, without the photo twice', await until(() => responses('R-0001').length === 2) && await until(async () => /^Received/.test(await text(p, '#xr-msg'))) && a.asked.length === before + 1 && stored('R-0001').filter((f) => f.endsWith('.jpg')).length === 2, a.asked.slice(before).join(' '));
  await p.click('#xr-close');

  // no server
  await down();
  await open(3);
  await p.click('#xu-sec [data-xu=question]');
  await p.click('#xu-sec .xr-open');
  await p.fill('#xr-initials', 'JM');
  await p.click('#xr-go');
  await p.waitForFunction(() => !document.getElementById('xr-pill').hidden && !/Sending/.test(document.getElementById('xr-msg').textContent), null, { timeout: 20000 });
  check('no server: the update waits and says so', (await text(p, '#xr-pill')) === '1 update waiting' && /Kept on this phone/.test(await text(p, '#xr-msg')), await text(p, '#xr-msg'));
  await p.click('#xr-close');
  await p.screenshot({ path: join(shots, 'waiting.png') });
  // the browser can lose localStorage of a page opened from a file: the second copy is used
  await p.waitForTimeout(500);
  await p.evaluate(() => localStorage.clear());
  await p.reload();
  check('it still waits after the page was closed and opened', await until(async () => (await p.locator('#xr-pill').isVisible()) && (await text(p, '#xr-pill')) === '1 update waiting'));
  await up();
  await p.evaluate(() => window.dispatchEvent(new Event('online')));
  check('it goes when there is a signal again, once', await until(() => responses('R-0001').length === 3) && await until(() => p.locator('#xr-pill').isHidden()), String(responses('R-0001').length));

  // the office stops the page
  const revoke = await xray('responses', 'revoke', 'R-0001', '--register', at('register'));
  await open(4);
  await p.click('#xu-sec [data-xu=notdone]');
  await p.click('#xu-sec .xr-open');
  await p.fill('#xr-initials', 'JM');
  await p.click('#xr-go');
  check('a revoked page says that it can not send', revoke.code === 0 && await until(async () => /can no longer send/.test(await text(p, '#xr-msg'))) && (await text(p, '#xr-pill')) === 'Not sent: save the file');
  const [dl] = await Promise.all([p.waitForEvent('download'), p.click('#xr-file')]);
  await dl.saveAs(at('updates.json'));
  check('and still saves the file, with every mark', JSON.parse(readFileSync(at('updates.json'), 'utf8')).updates.length === 4);
  await a.ctx.close();

  // ---------------------------------------------------------------- the marks of a GPS page
  const g = await phone('gps.html');
  const q = g.page;
  await q.waitForSelector('#xf-dots', { state: 'attached' });
  if (!(await q.locator('#xf-send-btn').isVisible())) { await q.click('#xf-dots'); await q.click('#xf-upd-sw'); await q.click('#xf-dots'); }
  await q.evaluate(() => window.XO.select(1));
  await q.click('#xf-m-done');
  await q.setInputFiles('#xf-photo', { name: 'b.jpg', mimeType: 'image/jpeg', buffer: await jpeg(q, 900, 700) });
  await q.waitForSelector('#xf-thumbs img');
  await q.evaluate(() => window.XO.select(2));
  await q.fill('#xf-note', 'Look at this');
  await q.click('#xf-note-save');
  await q.click('#xf-send-btn');
  check('GPS page: Send opens the same dialog, and names the issue that has only a note', (await text(q, '#xr-sum')) === `1 update and 1 photo to send to 127.0.0.1:${port}.` && /1 issue with only a note or photo: mark it/.test(await text(q, '#xr-box')), await text(q, '#xr-box'));
  await q.screenshot({ path: join(shots, 'gps-send.png') });
  await q.fill('#xr-initials', 'KL');
  await q.click('#xr-go');
  await q.waitForFunction(() => /^Received/.test(document.getElementById('xr-msg').textContent), null, { timeout: 20000 });
  const r2 = responses('R-0002');
  check('GPS page: the mark and its photo arrived, signed without a selfie', r2.length === 1 && r2[0].updates[0].status === 'done' && r2[0].updates[0].photos.length === 1 && !r2[0].signoff.selfie && stored('R-0002').filter((f) => f.endsWith('.jpg')).length === 1);
  check('GPS page: only that one address was used', g.asked.filter((x) => !x.startsWith('GET file:')).every((x) => x === `POST http://127.0.0.1:${port}/r/R-0002`), [...new Set(g.asked)].join(' '));
  await q.click('#xr-file');
  check('GPS page: Save file opens its own sheet', await q.locator('#xf-send').isVisible());
  await g.ctx.close();

  // ---------------------------------------------------------------- a page as it is exported
  const n = await phone('plain.html');
  const res = await n.page.evaluate(async (u) => { try { await fetch(u, { method: 'POST', body: 'x' }); return 'sent'; } catch { return 'blocked'; } }, url);
  check('a page without an address cannot send, and shows nothing about it', res === 'blocked' && await n.page.locator('#xr-pill, #xr-dlg, .xr-open').count() === 0 && await n.page.locator('#xu-save').isVisible() && n.asked.every((x) => x.startsWith('GET file:')));
  await n.ctx.close();

  // ---------------------------------------------------------------- the office
  const l = await xray('responses', 'list', '--register', at('register'));
  const ap = await xray('responses', 'apply', '--register', at('register'), '--out', at('in.bcfzip'));
  const ve = await xray('responses', 'verify', '--register', at('register'));
  check('the office lists them, takes them in as one file, and the register holds', /4 responses waiting/.test(l.out) && ap.code === 0 && existsSync(at('in.bcfzip')) && ve.code === 0, `${l.out}${ap.err}${ve.err}`.slice(-300));
  check('no error in any page', errors.length === 0, errors.join(' | '));
} catch (e) {
  failed = true;
  console.log(`FAIL ${e?.stack ?? e}`);
} finally {
  await browser?.close();
  await down();
  if (!process.env.RS_KEEP) rmSync(tmp, { recursive: true, force: true });
}
console.log(failed ? 'SMOKE FAILED' : 'SMOKE OK');
process.exit(failed ? 1 : 0);
