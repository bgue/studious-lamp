// Smoke test of the phone test page (src/phonetest, `xray phone-test`), opened from disk as an iPhone and as an Android phone, with a made-up GPS and compass:
//   - closing and opening again turns the first step green, also when one of the two copies is lost; a phone that keeps nothing is told;
//   - photo and selfie; the compass goes round; one that is not allowed or silent is a problem, not a wait;
//   - a walk of a known length: distance, the line, "13.2 m SE" back to a marked spot and how far off it was; a refused position is told;
//   - the file is a .bcfzip the office can read; sending reaches `xray serve`, which keeps nothing; a server that is not ours, or none, is a problem;
//   - the report holds no position; nothing but the file and that one address is asked for.
// Usage: node bench/smoke-phone-test.mjs   (PT_SHOTS=DIR for screenshots)
import { execFile, spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync } from 'node:fs';
import { createServer } from 'node:http';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { auditContrast, formatAudit } from './lib-contrast.mjs';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const tmp = mkdtempSync(join(tmpdir(), 'xray-pt-smoke-')), at = (...n) => join(tmp, ...n);
const shots = process.env.PT_SHOTS ?? at('shots');
mkdirSync(shots, { recursive: true });
function loadPlaywright() {
  for (const c of [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright', 'playwright'].filter(Boolean)) { try { return createRequire(import.meta.url)(c); } catch { /* next */ } }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium, devices } = loadPlaywright();
let failed = false;
const check = (name, ok, detail = '') => { if (!ok) failed = true; console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail && !ok ? ` (${detail})` : ''}`); };
const xray = (...argv) => new Promise((ok) => { execFile(process.execPath, [join(root, 'tools/xray.mjs'), ...argv], { cwd: tmp }, (e, out, err) => ok({ code: e ? e.code : 0, out, err })); });
const LAT = 49.123456, LON = 8.434567, KY = 111209, KX = 73020;

let browser, server, other;
try {
  const plain = await xray('phone-test', '--out', 'plain.html');
  check('the command writes the page', plain.code === 0 && existsSync(at('plain.html')), plain.err);
  const bad = [await xray('phone-test'), await xray('phone-test', '--out', 'x.html', '--to', 'http://example.com'), await xray('phone-test', '--out', 'x.html', '--other', '1')];
  check('wrong arguments are told', bad.every((r) => r.code === 1 && /^xray: /.test(r.err)) && !existsSync(at('x.html')), JSON.stringify(bad));
  check('without an address the page can reach nothing', /connect-src &#39;none&#39;|connect-src 'none'/.test(readFileSync(at('plain.html'), 'utf8')));

  server = spawn(process.execPath, [join(root, 'tools/xray.mjs'), 'serve', '--register', at('register'), '--port', '0'], { stdio: ['ignore', 'ignore', 'pipe'] });
  const port = await new Promise((ok, no) => { let log = ''; server.stderr.on('data', (d) => { log += d; const m = /http:\/\/127\.0\.0\.1:(\d+)\//.exec(log); if (m) ok(Number(m[1])); }); server.once('exit', () => no(new Error(log))); });
  other = createServer((_q, r) => { r.writeHead(200, { 'Access-Control-Allow-Origin': '*', 'Content-Type': 'application/json' }); r.end('{"hello":1}'); });
  await new Promise((ok) => other.listen(0, '127.0.0.1', ok));
  await xray('phone-test', '--out', 'office.html', '--to', `http://127.0.0.1:${port}`);
  await xray('phone-test', '--out', 'other.html', '--to', `http://127.0.0.1:${other.address().port}`);
  await xray('phone-test', '--out', 'nobody.html', '--to', 'http://127.0.0.1:9');

  browser = await chromium.launch({ args: ['--disable-gpu'] });
  const errors = [], asked = [];
  async function phone(device, o = {}) {
    const ctx = await browser.newContext({ ...devices[device], acceptDownloads: true });
    ctx.on('request', (r) => { if (!/^(data|blob):/.test(r.url())) asked.push(`${r.method()} ${r.url().replace(/^file:.*\//, 'file:')}`); });
    await ctx.addInitScript((q) => {
      // our own clock, GPS and compass
      const real = Date.now.bind(Date);
      window.__skew = 0; Date.now = () => real() + window.__skew;
      let on = null;
      Object.defineProperty(navigator, 'geolocation', { value: {
        watchPosition(f, e) { if (q.denied) setTimeout(() => e({ code: 1, message: 'User denied Geolocation' }), 10); else on = f; return 1; }, clearWatch() { on = null; },
      } });
      window.__fix = (lat, lon, accuracy, speed) => { window.__skew += 1000; on?.({ coords: { latitude: lat, longitude: lon, accuracy, speed }, timestamp: 0 }); };
      window.__turn = (h) => { const e = new Event(q.iphone ? 'deviceorientation' : 'deviceorientationabsolute'); if (q.iphone) { e.webkitCompassHeading = h; e.webkitCompassAccuracy = 10; } else { e.alpha = (360 - h) % 360; e.absolute = true; } window.dispatchEvent(e); };
      if (q.iphone) window.DeviceOrientationEvent.requestPermission = () => Promise.resolve(q.noCompass ? 'denied' : 'granted'); else delete window.DeviceOrientationEvent.requestPermission;
      if (q.noStorage) for (const k of ['localStorage', 'indexedDB']) Object.defineProperty(window, k, { get() { throw new Error('no'); } });
    }, { iphone: /iPhone/.test(device), ...o });
    const open = async (file) => { const page = await ctx.newPage(); page.setDefaultTimeout(15000); page.on('pageerror', (e) => errors.push(e.message)); await page.goto(pathToFileURL(at(file)).href); await page.waitForFunction(() => document.getElementById('report')?.value); return page; };
    return { ctx, open };
  }
  const res = (p, k) => p.locator(`#r-${k}`).textContent();
  const chip = (p, k) => p.evaluate((x) => { const s = document.getElementById(`r-${x}`).closest('section'); const i = [...s.querySelectorAll('.res[id^=r-]')].findIndex((r) => r.id === `r-${x}`); return s.querySelectorAll('.st')[i].dataset.s ?? ''; }, k);
  const until = (p, k, re) => p.waitForFunction(([x, s]) => new RegExp(s).test(document.getElementById(`r-${x}`).textContent), [k, re.source]).then(() => true, () => false);

  // ---------------------------------------------------------------- an iPhone, all the way through
  const a = await phone('iPhone 13');
  let p = await a.open('office.html');
  check('the warning for apps that run nothing is gone when the page runs', await p.locator('#off').isHidden());
  check('in a browser there is no word about an app', (await p.locator('#inside').count()) === 0 && /, in a browser, /.test(await p.locator('#report').inputValue()));
  check('the first time nothing is done', /^0 of 7 done/.test(await p.locator('#sum').textContent()), await p.locator('#sum').textContent());
  await p.selectOption('#from', 'Mail');
  await p.waitForTimeout(300);
  await p.reload(); await p.waitForFunction(() => document.getElementById('report')?.value); await p.waitForTimeout(300);
  await p.close();
  p = await a.open('office.html');
  check('opened again: kept, and the app that was chosen too', await until(p, 'keep', /both copies/) && (await p.locator('#from').inputValue()) === 'Mail', await res(p, 'keep'));
  const jpeg = Buffer.from(await p.evaluate(() => { const c = document.createElement('canvas'); c.width = 2000; c.height = 1500; const g = c.getContext('2d'); g.fillStyle = '#48a'; g.fillRect(0, 0, 2000, 1500); return c.toDataURL('image/jpeg').split(',')[1]; }), 'base64');
  for (const k of ['photo', 'selfie']) { await p.setInputFiles(`#take-${k}`, { name: 'a.jpg', mimeType: 'image/jpeg', buffer: jpeg }); await until(p, k, /1024 x 768/); }
  check('photo and selfie are made small and kept', (await chip(p, 'photo')) === 'ok' && (await chip(p, 'selfie')) === 'ok' && (await p.locator('section img').count()) === 2, `${await res(p, 'photo')} ${await res(p, 'selfie')}`);

  await p.click('#compass');
  await p.evaluate(() => window.__turn(10));
  const some = await res(p, 'compass');
  for (let h = 20; h <= 370; h += 20) await p.evaluate((x) => window.__turn(x % 360), h);
  check('the compass is green when it went round', /Turn around/.test(some) && (await chip(p, 'compass')) === 'ok' && /iPhone heading, says it is off by 10°/.test(await res(p, 'compass')), `${some} | ${await res(p, 'compass')}`);
  await p.locator('#rose').scrollIntoViewIfNeeded();
  await p.screenshot({ path: join(shots, 'iphone-top.png') });

  // a walk: 60 m east, 40 m south, and back towards the spot, holding the phone 5 degrees to the right
  const step = (x, y, dir, speed = 1.25) => p.evaluate(([la, lo, h, s]) => { window.__turn(h); window.__fix(la, lo, 4, s); }, [LAT + y / KY, LON + x / KX, (dir + 5) % 360, speed]);
  await p.click('#walk');
  for (let i = 0; i < 8; i++) await step(0, 0, 90, 0);
  check('before there is a spot there is no way to it', await p.locator('#way').isHidden() && await p.locator('#here').isHidden());
  await p.click('#mark');
  check('somebody who has not left cannot be back', await p.locator('#here').isDisabled());
  for (let x = 0; x <= 60; x += 1.25) await step(x, 0, 90);
  for (let y = 0; y >= -40; y -= 1.25) await step(60, y, 180);
  const far = await p.locator('#way-text').textContent();
  check('it says how far and which way the spot is', /^72\.\d m NW$/.test(far), far);
  const rot = Number(/rotate\((-?[\d.]+)\)/.exec(await p.locator('#way path').getAttribute('transform'))[1]);
  check('the arrow points there from the way the phone is held', Math.abs(rot - (303.7 - 185)) < 1.5, String(rot));
  check('walking, one instruction at a time', /Go back to the spot/.test(await p.locator('#walk-step').textContent()));
  await p.evaluate(() => document.getElementById('walk').closest('section').scrollIntoView());
  await p.screenshot({ path: join(shots, 'iphone-walk.png') });
  const fun = () => p.evaluate(() => { const g = document.querySelector('#funnel > g'); return { is: g.dataset.is, rot: Number(/[\d.]+/.exec(g.getAttribute('transform'))[0]), paths: g.querySelectorAll('path').length }; });
  const away = await fun();
  await p.evaluate(() => window.__turn(300));
  const onto = await fun();
  check('the funnel on the dot turns with the phone, and green on the spot', away.is === '18 false' && away.rot === 185 && onto.is === '18 true' && onto.rot === 300 && onto.paths === 3, JSON.stringify([away, onto]));
  await p.evaluate(() => document.getElementById('map').scrollIntoView({ block: 'center' }));
  await p.screenshot({ path: join(shots, 'iphone-funnel.png') });
  for (let i = 1; i <= 54; i++) await step(60 - i * 1.0417, -40 + i * 0.6944, 304);
  const near = await p.locator('#way-text').textContent(), hint = await p.locator('#way-sub').textContent();
  check('near the spot it says to look around', /^4\.\d m NW$/.test(near) && /Look around/.test(hint), `${near} | ${hint}`);
  for (let i = 0; i < 8; i++) await step(2, -1.2, 304, 0);
  await p.click('#here');
  check('back on the spot it says how far off GPS was', /said 2\.3 m away/.test(await res(p, 'way')) && (await chip(p, 'way')) === 'ok', await res(p, 'way'));
  await p.click('#pause'); await step(40, 40, 0); await p.click('#pause');
  await p.click('#walk');
  const walk = await res(p, 'walk'), m = Number(/^(\d+) m/.exec(walk)?.[1]);
  // 60 + 40 + 72 = 172 metres; corners are cut a little
  check('the walk has its distance', m > 150 && m < 185 && (await chip(p, 'walk')) === 'ok', walk);
  check('with the speed, the holes, the screen and the compass against the walking direction', /km\/h/.test(walk) && /by the speed the phone tells/.test(walk) && /0 holes/.test(walk) && /screen/.test(walk) && /compass \d+° right/.test(walk), walk);
  check('the line is drawn', (await p.locator('#map polyline').count()) >= 1);
  await p.evaluate(() => document.getElementById('map').scrollIntoView({ block: 'center' }));
  await p.screenshot({ path: join(shots, 'iphone-done.png') });

  const [d] = await Promise.all([p.waitForEvent('download'), p.click('#save')]);
  await d.saveAs(at('back.bcfzip'));
  await p.click('#file-yes');
  check('the file is there and the page asks', /^Saved, and it was there/.test(await res(p, 'file')), await res(p, 'file'));
  const zip = readFileSync(at('back.bcfzip'));
  check('it is a .bcfzip with the photo', d.suggestedFilename() === 'phone-test.bcfzip' && zip.includes('xray-field.json') && zip.includes('.jpg'));

  await p.click('#send');
  check('the office answers, and keeps nothing', await until(p, 'send', /answered in/) && (await chip(p, 'send')) === 'ok' && !existsSync(at('register', 'responses')) && !existsSync(at('register', 'register.jsonl')), await res(p, 'send'));
  const report = await p.locator('#report').inputValue();
  check('everything is done and in the report', /^8 of 8 done/.test(await p.locator('#sum').textContent()) && !/not tested/.test(report) && /Opened from: Mail/.test(report) && /iPhone/.test(report), report);
  const kept = await p.evaluate(() => JSON.stringify(Object.entries(localStorage)));
  check('no position is in the report or kept on the phone', ![report, kept].some((t) => /49\.1|8\.43|latitude/i.test(t)));
  const [r] = await Promise.all([p.waitForEvent('download'), p.click('#result')]);
  check('the report says which page made it', /page v\d+,/.test(report), report.slice(0, 80));
  check('the result is a text file', r.suggestedFilename() === 'phone-test-result.txt');
  const wide = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  check('nothing is wider than the phone', wide <= 0, String(wide));
  const contrast = await auditContrast(p);
  check('the text can be read outdoors (contrast)', contrast.failures.length === 0, formatAudit('page', contrast));
  await p.screenshot({ path: join(shots, 'iphone-full.png'), fullPage: true });
  await p.evaluate(() => localStorage.clear());
  await p.close();
  p = await a.open('office.html');
  check('one lost copy is found out, and the results are still there', /^8 of 8/.test(await p.locator('#sum').textContent()), await p.locator('#sum').textContent());
  await a.ctx.close();

  // ---------------------------------------------------------------- an Android phone where things go wrong
  const b = await phone('Pixel 7', { denied: true, noStorage: true });
  p = await b.open('nobody.html');
  check('a phone that keeps nothing is told', await until(p, 'keep', /refuses to keep/) && (await chip(p, 'keep')) === 'bad', await res(p, 'keep'));
  await p.click('#compass');
  check('a compass that says nothing is a problem', await until(p, 'compass', /gives no direction/), await res(p, 'compass'));
  await p.click('#walk');
  check('a position that is not allowed is told, and Start is back', await until(p, 'walk', /not allowed/) && (await p.locator('#walk').textContent()) === 'Walk again', await res(p, 'walk'));
  await p.click('#send');
  check('nobody there is told', await until(p, 'send', /No answer from 127\.0\.0\.1:9/), await res(p, 'send'));
  await b.ctx.close();
  const c = await phone('iPhone 13', { noCompass: true });
  p = await c.open('other.html');
  await p.click('#compass');
  check('a compass that was not allowed is told', await until(p, 'compass', /not allowed/), await res(p, 'compass'));
  await p.click('#send');
  check('a server that is not ours is a problem', await until(p, 'send', /not as the office side does/), await res(p, 'send'));
  await p.click('#lost');
  check('It forgot me is kept as a problem', (await chip(p, 'keep')) === 'bad');
  await c.ctx.close();

  {
    const ctx = await browser.newContext({ ...devices['iPhone 13'] });
    const host = await ctx.newPage();
    await host.setContent('<iframe id="f" sandbox="allow-scripts allow-same-origin"></iframe>');
    await host.evaluate((t) => { document.getElementById('f').srcdoc = t; }, readFileSync(at('plain.html'), 'utf8'));
    const f = await (await host.waitForSelector('#f')).contentFrame();
    await f.waitForSelector('#inside');
    check('inside an app the page says that the result is about the app', /You are testing this app/.test(await f.locator('#inside').textContent()) && /inside an app \(in a frame\)/.test(await f.locator('#report').inputValue()));
    await ctx.close();
  }

  const okUrls = new Set([`POST http://127.0.0.1:${port}/r/R-0000`, 'POST http://127.0.0.1:9/r/R-0000', `POST http://127.0.0.1:${other.address().port}/r/R-0000`]);
  check('nothing else is asked for', asked.every((u) => /^GET file:(office|nobody|other)\.html$/.test(u) || okUrls.has(u)), [...new Set(asked)].join(', '));
  check('no errors in the page', !errors.length, errors.join(' | '));
} catch (e) { failed = true; console.log(`FAIL ${e.stack}`); } finally {
  await browser?.close(); server?.kill('SIGTERM'); other?.close();
  if (!process.env.PT_KEEP) rmSync(tmp, { recursive: true, force: true });
}
console.log(failed ? 'SMOKE FAILED' : 'SMOKE OK');
process.exit(failed ? 1 : 0);
