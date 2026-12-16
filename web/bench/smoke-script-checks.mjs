// Headless smoke test for check blocks (src/checks, the Script tab, report.write, `xray check`): a task with two rules runs in the Script tab on the FZK
// model, the Script tab shows one line for each rule, a click on a rule selects its failures, a click on the failed count tints them, report.write
// gives a CSV, and `node tools/xray.mjs check` prints the counts and exits 4 (and 0 for a rule that passes). Not in the fast tier.
// Usage: SMOKE_PORT=5747 node bench/smoke-script-checks.mjs
import { spawn, spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, writeFileSync, existsSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5747);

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

const RULES = [
  'script task',
  'check "Doors have no such name" for each door in class IfcDoor',
  '  expect the name of it matches "NOPE-###" else "The name is not NOPE-###"',
  'end check',
  'check "Everything has a class" for each element in everything as warning',
  '  expect the class of it is not empty',
  'end check',
  '',
].join('\n');

let browser;
let exitCode = 0;
const errors = [];
const model = resolve(root, '../models/AC20-FZK-Haus.ifc');
const out = mkdtempSync(join(tmpdir(), 'xray-checks-smoke-'));

try {
  await waitForServer();
  browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const context = await browser.newContext({ viewport: { width: 1600, height: 900 }, acceptDownloads: true });
  const page = await context.newPage();
  page.setDefaultTimeout(120000);
  page.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') errors.push(`[${m.type()}] ${m.text()}`); });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));
  await page.goto(`http://127.0.0.1:${port}/?model=building`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 120000 });
  await page.waitForFunction('!!window.__xrayScript && !!window.__xrayRightSidebar', null, { timeout: 60000 });
  await page.setInputFiles('#xray-open-file-input', [model]);
  await page.waitForFunction(() => /^Loaded \d+ elements/.test(window.__xray.app.panel.controllersRecursive().find((c) => c.property === 'status').getValue()), null, { timeout: 120000 });

  // quiet without checks
  await page.evaluate(() => window.__xrayScript.open());
  await page.waitForSelector('[data-script-panel]');
  const quiet = await page.evaluate(() => { const b = document.querySelector('[data-script-checks]'); return !b || b.hidden || b.children.length === 0; });
  check('the Script tab shows no check list before a run', quiet);

  await page.evaluate((t) => window.__xrayScript.setText(t), RULES);
  await page.click('[data-act=run]');
  await page.waitForFunction(() => document.querySelectorAll('[data-script-checks] li').length >= 2, null, { timeout: 120000 });
  const lines = await page.evaluate(() => [...document.querySelectorAll('[data-script-checks] li')].map((l) => l.textContent));
  check('one line for each rule, with counts', lines.length === 2 && /Doors have no such name/.test(lines[0]) && /failed/.test(lines[0]) && /Everything has a class/.test(lines[1]), JSON.stringify(lines));

  // click the rule: select its failures
  await page.evaluate(() => window.__xray.app.selectIds([]));
  await page.click('[data-script-checks] button[data-act=check-select][data-check="Doors have no such name"]');
  const sel = await page.evaluate(() => window.__xray.app.selection.length);
  const doors = await page.evaluate(() => window.__xray.app.controller.model.elements.filter((e) => e.ifcClass === 'IfcDoor').length);
  check('a click on a rule selects the elements that failed', sel > 0 && sel === doors, `${sel} selected, ${doors} doors`);

  // click the failed count: tint (twice: off again)
  await page.click('[data-script-checks] button[data-act=check-tint][data-check="Doors have no such name"]');
  const tinted = await page.evaluate(() => document.querySelector('[data-act=check-tint]')?.className ?? '');
  check('a click on the failed count tints them', /tinted/.test(tinted), tinted);
  await page.click('[data-script-checks] button[data-act=check-tint][data-check="Doors have no such name"]');
  const untinted = await page.evaluate(() => document.querySelector('[data-act=check-tint]')?.className ?? '');
  check('a second click takes the tint off', !/tinted/.test(untinted), untinted);

  // report.write as a csv download
  const dlp = page.waitForEvent('download', { timeout: 30000 });
  const opResult = await page.evaluate(() => window.__xrayScript.ops.run('report.write', { name: 'smoke-report', format: 'csv' }));
  console.log('report.write:', JSON.stringify(opResult));
  const dl = await dlp;
  const csvFile = join(out, dl.suggestedFilename());
  await dl.saveAs(csvFile);
  const csv = readFileSync(csvFile, 'utf8');
  check('report.write gives a csv with the columns and the failed doors', dl.suggestedFilename() === 'smoke-report.csv' && csv.split(/\r?\n/)[0] === 'rule,severity,result,reason,globalid,name,class,line' && csv.split(/\r?\n/).filter((l) => /,fail,/.test(l)).length === doors, `${dl.suggestedFilename()} ${csv.length} bytes`);

  const real = errors.filter((e) => !/favicon|No available adapters|GL Driver Message/i.test(e));
  check('no console errors', real.length === 0, real.slice(0, 2).join(' | '));
} catch (e) {
  console.error(e);
  exitCode = 1;
} finally {
  if (browser) await browser.close();
  vite.kill('SIGTERM');
}

// the command line (its own Chromium and dev server)
try {
  const rules = join(out, 'rules.xrayanim');
  writeFileSync(rules, RULES);
  const rep = join(out, 'cli.json');
  const r = spawnSync(process.execPath, ['tools/xray.mjs', 'check', rules, model, '--report', rep], { cwd: root, encoding: 'utf8', timeout: 600000 });
  check('xray check prints a line for each rule and exits 4 when a rule failed', r.status === 4 && /Doors have no such name: \d+ passed, \d+ failed/.test(r.stdout) && /Everything has a class: \d+ passed/.test(r.stdout), `exit ${r.status} ${r.stdout.trim().split('\n').join(' | ')} ${r.status === 4 ? '' : r.stderr.slice(-300)}`);
  const j = spawnSync(process.execPath, ['tools/xray.mjs', 'check', rules, model, '--json'], { cwd: root, encoding: 'utf8', timeout: 600000 });
  let parsed = null;
  try { parsed = JSON.parse(j.stdout); } catch { /* checked below */ }
  check('xray check --json prints {checks, results}', j.status === 4 && !!parsed && Array.isArray(parsed.checks) && Array.isArray(parsed.results) && parsed.checks.length === 2, `exit ${j.status}`);
  const cliRep = join(out, 'cli.csv');
  const ok = spawnSync(process.execPath, ['tools/xray.mjs', 'check', (writeFileSync(join(out, 'pass.xrayanim'), 'script task\ncheck "Always" for each door in class IfcDoor\n  expect 1 = 1\nend check\n'), join(out, 'pass.xrayanim')), model, '--report', cliRep], { cwd: root, encoding: 'utf8', timeout: 600000 });
  check('xray check exits 0 when every rule passed, and writes the report', ok.status === 0 && existsSync(cliRep), `exit ${ok.status}`);
  const bad = writeFileSync(join(out, 'bad.xrayanim'), 'script task\ncheck "X" for each door in class IfcDoor\nend check\nexpect 1 = 1\n');
  const b = spawnSync(process.execPath, ['tools/xray.mjs', 'check', join(out, 'bad.xrayanim'), model], { cwd: root, encoding: 'utf8', timeout: 600000 });
  check('xray check exits 2 for a script with errors', b.status === 2, `exit ${b.status} ${bad ?? ''}`);
} catch (e) {
  console.error(e);
  exitCode = 1;
}
if (checks.some((c) => !c.ok)) exitCode = 1;
process.exit(exitCode);
