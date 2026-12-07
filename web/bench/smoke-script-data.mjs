// Measures the data-set extensions of the animation script on Process-Plant in a real browser: the clash count against the count of the
// Penetrations panel, the plant extension (inferred warning once, 18 passes of the system loop, a downstream set), and the Script tab run.
// Usage: SMOKE_PORT=5811 XRAY_VITE_CACHE_DIR=/tmp/scriptdata-vite-cache node bench/smoke-script-data.mjs    (SMOKE_REUSE=1 uses a server already on that port)
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5811);
const base = `http://127.0.0.1:${port}`;
const candidates = [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright', 'playwright'].filter(Boolean);
let chromium;
for (const c of candidates) { try { ({ chromium } = createRequire(import.meta.url)(c)); break; } catch { /* next */ } }
if (!chromium) throw new Error('playwright not found; set PLAYWRIGHT_MODULE');

let vite = null;
let viteLog = '';
if (!process.env.SMOKE_REUSE) {
  vite = spawn(resolve(root, 'node_modules/.bin/vite'), ['--config', resolve(here, 'vite.smoke.config.mjs'), '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
  vite.stdout.on('data', (d) => (viteLog += d));
  vite.stderr.on('data', (d) => (viteLog += d));
}
async function waitForServer() {
  for (let i = 0; i < 100; i++) {
    try { const r = await fetch(`${base}/`); if (r.ok) return; } catch { /* retry */ }
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error('vite did not start:\n' + viteLog);
}
const checks = [];
const check = (name, ok, detail = '') => { checks.push(ok); console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`); };

let browser;
let failed = false;
try {
  await waitForServer();
  browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const page = await (await browser.newContext({ viewport: { width: 1600, height: 900 } })).newPage();
  page.setDefaultTimeout(240000);
  await page.goto(`${base}/?model=process-plant`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000, polling: 500 });
  await page.waitForFunction('!!window.__xrayScript && !!window.__xrayRightSidebar && !!window.__xrayPenetrations', null, { timeout: 60000, polling: 500 });
  await page.evaluate(() => window.__xrayRightSidebar.open('script'));
  await page.waitForSelector('[data-script-text]', { state: 'visible' });

  // the panel's own count, in the scope the tool is set to
  const panel = await page.evaluate(() => { window.__xrayPenetrations.analyse(); return { rows: window.__xrayPenetrations.rows.length, summary: window.__xrayPenetrations.summary }; });
  console.log(`Penetrations panel: ${JSON.stringify(panel)}`);

  check('Process-Plant, default scope: the Penetrations panel lists 45 penetrations (recorded)', panel.rows === 45, String(panel.rows));

  const runText = async (text) => {
    await page.fill('[data-script-text]', text);
    await page.waitForTimeout(500);
    await page.click('[data-act=run]');
    await page.waitForFunction(() => !/Preparing|Working/i.test(window.__xrayScript.state().status ?? ''), null, { timeout: 120000, polling: 300 });
    return page.evaluate(() => window.__xrayScript.state());
  };

  // The Script tab prepares on Run and compiles with the prepared data; `state().cues` is the cue count of that compile. One cue per
  // clash (`select it` in the loop), so the cue count is the clash count.
  const loop = 'use clash\nrepeat for each clash in clashes\n  select it\nend repeat';
  const st = await runText(loop);
  console.log(`Script state after Run: ${JSON.stringify(st)}`);
  check('the clash loop visits as many clashes as the Penetrations panel lists', st.errors === 0 && st.cues === panel.rows, `script ${st.cues}, panel ${panel.rows}`);

  const plant = 'use plant flow from where name contains "V-301"\nisolate class IfcValve downstream of where name contains "P-101A" fading over 1 seconds\ncaption the count of (connected to where name contains "P-101A") & " elements on the P-101A run"\nrepeat for each system in systems\n  isolate it fading over 0.5 seconds\n  caption the name of it for 1 seconds\nend repeat';
  const sp = await runText(plant);
  console.log(`plant state after Run: ${JSON.stringify(sp)}`);
  check('plant: no error, one warning (plant.inferred), 18 system passes (2 + 18 x 2 cues)', sp.errors === 0 && sp.warnings === 1 && sp.cues === 38);
} catch (e) {
  failed = true;
  console.log('ERROR', e);
} finally {
  await browser?.close();
  if (vite) vite.kill();
}
console.log(`\n${checks.filter(Boolean).length}/${checks.length} checks passed`);
process.exit(failed || checks.some((c) => !c) ? 1 : 0);
