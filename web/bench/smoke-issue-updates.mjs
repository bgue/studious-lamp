// Smoke test of status sync back, on /?model=fzk-haus: the export dialog's "Let crews mark issues done or constrained", the exported page marked
// on a phone (marks kept after a reload, the updates file saved, no request), and the file back in the viewer: dropped on the page (not taken
// for a drawings file) and through "Import field updates…", with the confirm that lists the counts; a bad file is refused.
// Usage: SMOKE_PORT=5977 node bench/smoke-issue-updates.mjs
import { spawn } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { gear } from './overheadGear.mjs';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const port = Number(process.env.SMOKE_PORT ?? 5977);
const tmp = mkdtempSync(join(tmpdir(), 'xray-upd-smoke-'));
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
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 }, acceptDownloads: true });
  const vp = await ctx.newPage();
  vp.setDefaultTimeout(Number(process.env.SMOKE_TIMEOUT ?? 120000));
  watch(vp, 'viewer');
  const dialogs = [];
  let answer = true;
  vp.on('dialog', (d) => { dialogs.push(d.message()); void (d.type() === 'confirm' && !answer ? d.dismiss() : d.accept()); });
  await vp.goto(`http://127.0.0.1:${port}/?model=fzk-haus`);
  await vp.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
  await vp.evaluate(() => {
    const m = window.__xray.app.controller.model;
    const els = m.elements.filter((e) => /IfcWall|IfcSlab/.test(e.ifcClass)).slice(0, 3);
    els.forEach((e, i) => window.__xrayBcf.createTopic({ title: `Check ${i + 1}`, type: 'Punch', status: 'Open', snapshot: false, viewpoint: false, pin: [(e.bounds[0] + e.bounds[3]) / 2, e.bounds[4], (e.bounds[2] + e.bounds[5]) / 2] }));
  });
  await vp.evaluate(() => window.__xrayIssues.open('issues'));
  await vp.evaluate(async () => { await window.__xrayField.overhead.open({}); });
  await vp.waitForSelector('[data-overhead] [data-overhead-map] .xo-pin', { state: 'attached' });
  await gear(vp);
  const label = await vp.evaluate(() => document.querySelector('[data-field=overhead-updates]')?.closest('label')?.textContent?.trim());
  check('the export dialog has "Let crews mark issues done or constrained", off', label === 'Let crews mark issues done or constrained' && !(await vp.isChecked('[data-field=overhead-updates]')), label);
  await vp.check('[data-field=overhead-updates]');
  const exp = await vp.evaluate(async () => { const r = await window.__xrayField.overhead.view.exportFile('html', false); return r ? { name: r.name, text: r.text } : null; });
  check('the exported page has the buttons and allows no connection', !!exp && /id="xo-upd-data"/.test(exp.text) && /connect-src 'none'/.test(exp.text), exp?.name);
  const file = join(tmp, exp.name);
  writeFileSync(file, exp.text);

  // ---- the crew, on a phone
  const phone = await browser.newContext({ viewport: { width: 390, height: 780 }, hasTouch: true, isMobile: true, acceptDownloads: true });
  const pg = await phone.newPage();
  watch(pg, 'page');
  const requests = [];
  pg.on('request', (r) => { if (/^(https?|wss?):/.test(r.url())) requests.push(r.url()); });
  await pg.goto(pathToFileURL(file).href);
  const row = (n) => pg.click(`#xo-r${n} td:nth-child(2)`);
  await row(1);
  await pg.fill('#xu-note', 'Painted');
  await pg.click('[data-xu=done]');
  await pg.click('#xo-pp-next');
  await pg.click('[data-xu=constrained]');
  await pg.selectOption('#xu-why', 'material');
  const size = await pg.evaluate(() => ({ b: Math.min(...[...document.querySelectorAll('#xu-sec button')].map((b) => b.getBoundingClientRect().height)), sw: document.documentElement.scrollWidth, w: innerWidth }));
  check('phone: the buttons are at least 44 px and the page does not scroll sideways', size.b >= 44 && size.sw <= size.w, JSON.stringify(size));
  await pg.reload();
  check('the marks are kept after a reload, with a badge on pin and row', (await pg.textContent('#xu-save')) === 'Save updates (2)' && (await pg.locator('#xo-p1 .xu-badge').count()) === 1 && (await pg.locator('#xo-r2 .xu-rb[data-s=constrained]').count()) === 1);
  if (await pg.isVisible('#xo-pp-x')) await pg.click('#xo-pp-x');
  await row(1);
  const [dl] = await Promise.all([pg.waitForEvent('download'), pg.click('#xu-psave')]);
  const saved = join(tmp, dl.suggestedFilename());
  await dl.saveAs(saved);
  const doc = JSON.parse(readFileSync(saved, 'utf8'));
  check('the saved file is xray-issue-updates/2 with the two marks and no name', /-updates\.json$/.test(saved) && doc.format === 'xray-issue-updates/2' && doc.updates.map((u) => u.status).join() === 'done,constrained' && doc.updates[1].reason === 'material' && doc.updates[0].note === 'Painted' && !/"by"/.test(JSON.stringify(doc)));
  check('the page made no request', requests.length === 0, requests.slice(0, 2).join());
  await phone.close();

  // ---- back in the viewer
  const statuses = () => vp.evaluate(() => window.__xrayBcf.topics.map((t) => [t.topicStatus, t.field?.psets?.['Field update']?.Note ?? '']));
  const input = '[data-field-updates]';
  answer = false;
  await vp.setInputFiles(input, saved);
  await vp.waitForTimeout(500);
  check('the confirm lists the counts, and Cancel changes nothing', /1 set to Done\n1 set to Constrained/.test(dialogs.at(-1) ?? '') && (await statuses()).every(([s]) => s === 'Open'), JSON.stringify(dialogs.at(-1)));
  answer = true;
  const drawings = () => vp.evaluate(() => window.__xrayMarkup?.list?.().length ?? 0);
  const before = await drawings();
  await vp.evaluate((text) => {
    const dt = new DataTransfer();
    dt.items.add(new File([text], 'crew-updates.json', { type: 'application/json' }));
    (document.querySelector('.is-root') ?? document.body).dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: dt }));
  }, readFileSync(saved, 'utf8'));
  await vp.waitForFunction(() => window.__xrayBcf.topics.some((t) => t.topicStatus === 'Done'), null, { timeout: 20000 });
  const after = await statuses();
  check('dropping the file applies status and the Field update note', after[0][0] === 'Done' && after[0][1] === 'Painted' && after[1][0] === 'Constrained' && after[2][0] === 'Open', JSON.stringify(after));
  check('the drop is not taken for a drawings file', (await drawings()) === before);
  const n = dialogs.length;
  await vp.setInputFiles(input, saved);
  await vp.waitForTimeout(500);
  check('the same file again: nothing to apply', dialogs.length === n + 1 && /2 already up to date/.test(dialogs.at(-1)), dialogs.at(-1));
  const bad = join(tmp, 'bad-updates.json');
  writeFileSync(bad, JSON.stringify({ ...doc, updates: [{ ...doc.updates[0], status: 'deleted' }] }));
  await vp.setInputFiles(input, bad);
  await vp.waitForTimeout(500);
  check('a bad file is refused with a JSON pointer', /\/updates\/0\/status/.test(dialogs.at(-1) ?? ''), dialogs.at(-1));
  check('no console errors', errors.length === 0, errors.slice(0, 3).join(' | '));
} catch (e) {
  failed = true;
  console.log('FAIL smoke crashed:', e && e.stack ? e.stack : e);
} finally {
  if (browser) await browser.close().catch(() => undefined);
  vite.kill();
  rmSync(tmp, { recursive: true, force: true });
}
console.log(failed ? 'SMOKE FAILED' : 'done');
process.exit(failed ? 1 : 0);
