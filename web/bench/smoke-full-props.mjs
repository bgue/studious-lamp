// Headless smoke test for the full property index (src/fullprops, src/plugins/fullProps.ts): a model with a non-Common property set is
// loaded, the index is built in the worker, the Properties panel shows the set, a `where` on a non-Common key finds elements and a
// task script reads the property. Not in the fast tier.
// Usage: SMOKE_PORT=5746 node bench/smoke-full-props.mjs
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5746);

function loadPlaywright() {
  const candidates = [
    process.env.PLAYWRIGHT_MODULE,
    resolve(root, 'node_modules/playwright'),
    '/opt/node-tools/node_modules/playwright',
    '/opt/node22/lib/node_modules/playwright',
  ].filter(Boolean);
  for (const c of candidates) {
    try { return createRequire(import.meta.url)(c); } catch { /* try next */ }
  }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium } = loadPlaywright();

const vite = spawn(resolve(root, 'node_modules/.bin/vite'), ['--config', resolve(here, 'vite.smoke.config.mjs'), '--host', '127.0.0.1', '--port', String(port), '--strictPort'], {
  cwd: root, stdio: ['ignore', 'pipe', 'pipe'],
});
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

let browser;
let exitCode = 0;
const errors = [];
const model = resolve(root, '../models/AC20-FZK-Haus.ifc');

try {
  await waitForServer();
  browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const context = await browser.newContext({ viewport: { width: 1600, height: 900 } });
  const page = await context.newPage();
  page.setDefaultTimeout(120000);
  page.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') errors.push(`[${m.type()}] ${m.text()}`); });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));
  await page.goto(`http://127.0.0.1:${port}/?model=building`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 120000 });
  await page.waitForFunction('!!window.__xrayFullProps && !!window.__xrayScript && !!window.__xrayRightSidebar', null, { timeout: 60000 });

  await page.setInputFiles('#xray-open-file-input', [model]);
  await page.waitForFunction(() => /^Loaded \d+ elements/.test(window.__xray.app.panel.controllersRecursive().find((c) => c.property === 'status').getValue()), null, { timeout: 120000 });
  await page.waitForFunction(() => ['ready', 'failed'].includes(window.__xrayFullProps.state().status), null, { timeout: 120000, polling: 250 });
  const st = await page.evaluate(() => window.__xrayFullProps.state());
  check('the index is built in the background and ready', st.status === 'ready' && st.keys > 100, JSON.stringify(st));
  const cols = await page.evaluate(() => window.__xrayFullProps.columns());
  check('the model table has the full keys as columns', cols > 100, String(cols));

  // select an element that has a non-Common set: the first that shows an ArchiCADProperties heading
  await page.evaluate(() => window.__xrayRightSidebar.open('properties'));
  const found = await page.evaluate(async () => {
    const a = window.__xray.app;
    const els = a.controller.model.elements;
    for (let i = 0; i < els.length; i++) {
      if (!/^IfcWall|^IfcSpace|^IfcDoor|^IfcWindow|^IfcSlab/.test(els[i].ifcClass)) continue;
      a.selectIds([i]);
      await new Promise((r) => setTimeout(r, 60));
      const sets = [...document.querySelectorAll('#dk-pane-properties .props-list dt.pl-set')].map((d) => d.textContent);
      if (sets.some((s) => /ArchiCADProperties/.test(s))) return { i, cls: els[i].ifcClass, sets };
    }
    return null;
  });
  check('the Properties panel shows a non-Common set as a group heading', !!found && found.sets.length >= 1, JSON.stringify(found));
  const note = await page.evaluate(() => document.querySelector('#props-list-note')?.textContent ?? '');
  check('no "Reading all properties" note once the index is ready', !/Reading all properties/.test(note), note);

  // a where on a non-Common key finds elements, and a task script reads the same property
  const r = await page.evaluate(() => window.__xrayScript.runTask([
    'script task',
    'put 0 into n',
    'repeat for each element in where "ArchiCADProperties.Tragende Funktion" is not null',
    '  add 1 to n',
    'end repeat',
    'log "found " & n',
    'put 0 into m',
    'repeat for each element in where "ArchiCADProperties.Tragende Funktion" is not null',
    '  if property "ArchiCADProperties.Tragende Funktion" of it is not empty then add 1 to m',
    'end repeat',
    'log "read " & m',
  ].join('\n'), { noDialogs: true }));
  const log = (r.log ?? []).join(' | ');
  const n = Number(/found (\d+)/.exec(log)?.[1] ?? 0);
  const m = Number(/read (\d+)/.exec(log)?.[1] ?? 0);
  check('a where on a non-Common key finds elements', n > 0, log || JSON.stringify(r.diagnostics?.slice(0, 2)));
  check('a script reads the property of those elements', m === n && m > 0, log);

  const real = errors.filter((e) => !/favicon|No available adapters|GL Driver Message/i.test(e));
  console.log('console errors/warnings:', real.length ? '\n' + real.join('\n') : 'none');
  check('no console errors', real.length === 0, real.slice(0, 2).join(' | '));
  if (checks.some((c) => !c.ok)) exitCode = 1;
} catch (e) {
  console.error(e);
  exitCode = 1;
} finally {
  if (browser) await browser.close();
  vite.kill('SIGTERM');
}
process.exit(exitCode);
