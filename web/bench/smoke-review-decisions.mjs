// Headless smoke test for per-element review decisions: starts vite (bench/vite.smoke.config.mjs), loads process-plant, classifies with the
// rules, commits three confirmations through the review API, and checks that (1) the decisions are kept as events in IndexedDB
// (xray-classification-decisions) next to the review log, (2) after a reload they are found again, (3) an element whose name is changed
// afterwards is "stale: review again" in the walk (card line, header count, progress), is not applied and is not dropped, and deciding it
// again settles it, (4) the walk says nothing about the file when the model has no saved decisions. Zero console errors.
// Usage: SMOKE_PORT=5699 node bench/smoke-review-decisions.mjs
import { spawn } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5699);

function loadPlaywright() {
  const candidates = [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright'].filter(Boolean);
  for (const c of candidates) {
    try { return createRequire(import.meta.url)(c); } catch { /* try next */ }
  }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium } = loadPlaywright();

const vite = spawn(resolve(root, 'node_modules/.bin/vite'), ['--config', resolve(here, 'vite.smoke.config.mjs'), '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
let viteLog = '';
vite.stdout.on('data', (d) => (viteLog += d));
vite.stderr.on('data', (d) => (viteLog += d));
async function waitForServer() {
  for (let i = 0; i < 100; i++) {
    try { const r = await fetch(`http://127.0.0.1:${port}/`); if (r.ok) return; } catch { /* retry */ }
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error('vite did not start:\n' + viteLog);
}

const checks = [];
function check(name, ok, detail = '') {
  checks.push({ name, ok });
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`);
}
const GL = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
const shot = (page, name) => page.screenshot({ path: resolve(here, name), timeout: 180000 });

async function open(browser, ctxOrOpts = {}) {
  const ctx = ctxOrOpts.ctx ?? (await browser.newContext({ viewport: ctxOrOpts.viewport ?? { width: 1600, height: 900 }, acceptDownloads: true }));
  const page = await ctx.newPage();
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));
  await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, (route) => route.abort());
  await page.goto(`http://127.0.0.1:${port}/?model=process-plant`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 120000 });
  const err = await page.evaluate('window.__xrayError');
  if (err) errors.push(`[app] ${err}`);
  await page.waitForFunction('window.__xraySearch && window.__xraySearch.indexReady() && window.__xrayClassify', null, { timeout: 60000 });
  await page.evaluate(() => window.__xrayClassify.review.ready());
  await page.waitForTimeout(400);
  return { ctx, page, errors };
}

const walkState = (page) => page.evaluate(() => window.__xrayClassify.walk.state());
const pose = (page) => page.evaluate(() => { const r = window.__xray.app.renderer; return [r.camera.position.x, r.camera.position.y, r.camera.position.z, r.controls.target.x, r.controls.target.y, r.controls.target.z].map((v) => Math.round(v * 1000) / 1000); });
const settle = (page, ms = 900) => page.waitForTimeout(ms);


const NAME = 'Dora Decisions';

async function run(browser) {
  const tag = '[decisions]';
  const { ctx, page, errors } = await open(browser);
  try {
    await page.evaluate(() => window.__xrayClassify.configure({ provider: 'off' }));
    await page.evaluate(() => window.__xrayClassify.classify('all'));
    await page.evaluate((n) => window.__xrayClassify.review.setReviewer(n), NAME);
    const gids = await page.evaluate(() => window.__xrayClassify.results().filter((r) => r.source === 'rules').slice(0, 3).map((r) => r.id));
    await page.evaluate((g) => { window.__xrayClassify.review.propose(g, { action: 'confirm', item: 'smoke' }); window.__xrayClassify.review.commit('decisions smoke'); }, gids);
    await page.waitForTimeout(600);
    let d = await page.evaluate(() => window.__xrayClassify.review.decisions());
    check(`${tag} three decisions are kept as events, none stale, none read from a file`, d.events === 3 && d.found === 3 && d.stale === 0 && d.fromFile === 0, JSON.stringify(d));
    const idb = await page.evaluate(async () => {
      const db = await new Promise((res, rej) => { const r = indexedDB.open('xray-classification-decisions'); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
      const all = await new Promise((res, rej) => { const q = db.transaction('events').objectStore('events').getAll(); q.onsuccess = () => res(q.result); q.onerror = () => rej(q.error); });
      db.close();
      return all;
    });
    check(`${tag} the events are in IndexedDB with time, action, element, file, signature, codes and schema, and without the reviewer name`, idb.length === 3 && idb.every((e) => e.action === 'confirm' && e.gid && e.element.startsWith(`${e.gid}|`) && typeof e.file.name === 'string' && e.signature?.a && e.before.source === 'rules' && e.after.source === 'confirmed' && e.schema.id && e.schema.version && !JSON.stringify(e).includes('Decisions') && !('reviewer' in e)), JSON.stringify(idb[0]).slice(0, 300));

    // ---- a reload finds them again
    await page.reload();
    await page.waitForFunction('window.__xrayReady === true && window.__xrayClassify', null, { timeout: 120000 });
    await page.evaluate(() => window.__xrayClassify.review.ready());
    await page.waitForTimeout(500);
    d = await page.evaluate(() => window.__xrayClassify.review.decisions());
    const src = await page.evaluate((g) => g.map((x) => window.__xrayClassify.results().find((r) => r.id === x)?.source), gids);
    check(`${tag} after a reload the three decisions are found and applied (source confirmed)`, d.events >= 3 && d.found === 3 && d.stale === 0 && src.every((s) => s === 'confirmed'), JSON.stringify({ d, src }));

    // ---- an element that changed since is stale (classify first: the walk visits classified elements)
    await page.evaluate(() => window.__xrayClassify.configure({ provider: 'off' }));
    await page.evaluate(() => window.__xrayClassify.classify('all'));
    const target = gids[0];
    await page.evaluate((g) => { const m = window.__xray.app.controller.model; m.elements[m.byGlobalId.get(g)].name = 'Renamed after the review'; window.__xrayClassify.review.recheck(); }, target);
    d = await page.evaluate(() => window.__xrayClassify.review.decisions());
    check(`${tag} the renamed element is stale and counted, the other two keep their decision`, d.stale === 1 && d.staleIds[0] === target && d.found === 2, JSON.stringify(d));
    const resSrc = await page.evaluate((g) => window.__xrayClassify.results().find((r) => r.id === g)?.source, target);
    check(`${tag} the stale decision is not applied (the result is the run result again)`, resSrc !== 'confirmed' && resSrc !== 'corrected', resSrc);
    await page.keyboard.press('Shift+R');
    await page.waitForSelector('.xrw:not([hidden])');
    await page.locator('.xrw select[data-role=order]').selectOption('location');
    check(`${tag} the walk header counts the stale element`, /1 stale/.test(await page.locator('.xrw [data-role=progress]').textContent()), await page.locator('.xrw [data-role=progress]').textContent());
    check(`${tag} the walk says which elements changed since their decision`, /1 element changed since its decision: stale, review again/.test(await page.locator('.xrw [data-role=stale-count]').textContent()));
    check(`${tag} the walk says nothing about a file: this model has no saved decisions`, (await page.locator('.xrw [data-role=file-decisions]').count()) === 0);
    const items = await page.evaluate(() => window.__xrayClassify.walk.items());
    const at = items.findIndex((i) => i.key.endsWith(target));
    await page.evaluate((i) => window.__xrayClassify.walk.goto(i), at);
    await page.waitForSelector('.xrw [data-role=stale-state]', { timeout: 10000 });
    const line = await page.locator('.xrw [data-role=stale-state]').textContent();
    check(`${tag} the card of that element says "Stale: review again" with the earlier codes, the day and what changed`, /^Stale: review again\. [A-Z]+.* was decided on \d{4}-\d\d-\d\d.*its class, type, name, material or systems changed since/.test(line), line);
    check(`${tag} the stale decision is kept in the store (not dropped)`, (await page.evaluate(() => window.__xrayClassify.review.decisions().events)) >= 3);

    // ---- deciding again settles it
    await page.keyboard.press('Enter');
    await page.locator('.xrw [data-act=commit]').click();
    await page.waitForTimeout(500);
    d = await page.evaluate(() => window.__xrayClassify.review.decisions());
    check(`${tag} confirming it again and committing makes it current: no stale element, four decisions kept`, d.stale === 0 && d.events === 4 && d.found === 3, JSON.stringify(d));
    check(`${tag} the stale line is gone from the walk`, (await page.locator('.xrw [data-role=stale-count]').count()) === 0);
    await page.locator('.xrw-x').click();
  } finally {
    const real = errors.filter((e) => !/favicon/i.test(e));
    check(`${tag} zero console errors`, real.length === 0, real.slice(0, 3).join(' | '));
    await ctx.close();
  }
}

let browser;
let exitCode = 0;
try {
  await waitForServer();
  browser = await chromium.launch({ args: GL });
  await run(browser);
  if (checks.some((c) => !c.ok)) exitCode = 1;
  console.log(`\n${checks.filter((c) => c.ok).length}/${checks.length} checks passed`);
} catch (e) {
  console.error(e);
  exitCode = 1;
} finally {
  if (browser) await browser.close();
  vite.kill('SIGTERM');
}
process.exit(exitCode);
