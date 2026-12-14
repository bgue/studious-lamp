// Headless smoke test for Settings -> Configuration (docs/design/configuration.md section 5).
//
// Opens the demo model, loads a YAML configuration through the real file picker (a classify provider, cleanup rules, class styles,
// a concrete section the viewer holds no live settings for, and an unknown section), and checks: the live settings changed, the load
// report lists the skipped sections, the status line shows name, version and short hash. Then a setting is changed (status says
// "modified"), the configuration is saved from the dialog (YAML download, and JSON by the api) and the saved text loads back to the same
// hash, a second file with a literal token is refused, and Reset to defaults puts everything back.
// Usage: SMOKE_PORT=5899 node bench/smoke-config.mjs
import { spawn } from 'node:child_process';
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5899);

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
  for (let i = 0; i < 150; i++) {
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
const T = 240000;
const tag = '[config]';

const YAML = `schema: xray-config/2
meta:
  name: Smoke plant checks
  version: 7
  description: written by smoke-config
classify:
  provider: mock
  minConfidence: 0.8
cleanup:
  rules:
    tiny: { enabled: false, maxSize: 0.2 }
viewer:
  classStyles:
    IfcWall: { alphaMax: 0.4 }
concrete:
  standard: EN206
future:
  note: a section a newer tool knows
`;
const TOKEN_YAML = `schema: xray-config/2
classify:
  provider: mock
  hfToken: hf_abcdefghijklmnopqrstuvwxyz0123
`;

async function run(browser) {
  const dir = mkdtempSync(resolve(tmpdir(), 'xray-config-smoke-'));
  const file = resolve(dir, 'plant.xray.yaml');
  const bad = resolve(dir, 'token.xray.yaml');
  writeFileSync(file, YAML);
  writeFileSync(bad, TOKEN_YAML);

  const ctx = await browser.newContext({ viewport: { width: 1500, height: 900 }, acceptDownloads: true });
  await ctx.addInitScript(() => { try { localStorage.setItem('xray.s.ui.showAllTools', 'true'); } catch { /* no storage */ } }); // the smoke drives the whole rail: the short main path hides most tools
  const page = await ctx.newPage();
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));
  await page.goto(`http://127.0.0.1:${port}/?model=building`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: T });
  const appErr = await page.evaluate('window.__xrayError');
  if (appErr) errors.push(`[app] ${appErr}`);
  await page.waitForFunction('window.__xrayConfig && window.__xrayCleanup && window.__xrayClassify', null, { timeout: 60000 });
  await page.waitForTimeout(800);

  const statusText = () => page.locator('[data-role=config-status] input').inputValue();
  const apiStatus = () => page.evaluate(() => window.__xrayConfig.status());
  const live = () => page.evaluate(() => {
    const c = window.__xrayConfig.collect();
    return { provider: c.classify.provider, min: c.classify.minConfidence, tiny: c.cleanup.rules.tiny, styles: c.viewer.classStyles.IfcWall ?? null };
  });

  // before: defaults
  const s0 = await apiStatus();
  check(`${tag} nothing loaded at the start`, !s0.loaded && /^No configuration loaded · [0-9a-f]{8}$/.test(s0.text), s0.text);
  const before = await live();
  check(`${tag} the settings are not the ones of the file yet`, before.provider !== 'mock' && before.tiny.maxSize !== 0.2, JSON.stringify(before.tiny));

  // open the folder in the panel
  await page.locator('#dock .dk-tab', { hasText: 'Parameters' }).click();
  await page.locator('.lil-gui .lil-title, .lil-gui .title', { hasText: /^Configuration$/ }).first().click();
  check(`${tag} the Configuration folder has Load, Save and Reset`, (await page.locator('.lil-gui .lil-name, .lil-gui .name', { hasText: /Load configuration…|Save configuration…|Reset to defaults/ }).count()) >= 3);

  // load through the file picker
  await page.setInputFiles('#xray-config-file-input', file);
  await page.waitForSelector('[data-role=config-report]', { timeout: 30000 });
  const reportText = await page.locator('[data-role=config-report]').innerText();
  check(`${tag} the report names the file, version and applied sections`, /Smoke plant checks, version 7/.test(reportText) && /Applied: .*classify/.test(reportText) && /cleanup/.test(reportText) && /viewer/.test(reportText), reportText.replace(/\n+/g, ' | ').slice(0, 220));
  check(`${tag} the report lists the skipped sections (concrete, future)`, /Skipped concrete/.test(reportText) && /Skipped future/.test(reportText));
  await page.locator('[data-act=config-report-close]').click();

  const after = await live();
  check(`${tag} the classifier provider and threshold changed`, after.provider === 'mock' && after.min === 0.8, `${after.provider} ${after.min}`);
  check(`${tag} the cleanup rules changed`, after.tiny.enabled === false && after.tiny.maxSize === 0.2, JSON.stringify(after.tiny));
  check(`${tag} the class style changed`, after.styles?.alphaMax === 0.4, JSON.stringify(after.styles));
  const liveCleanup = await page.evaluate(() => window.__xrayCleanup.rules.tiny);
  check(`${tag} the cleanup plugin itself holds the rules`, liveCleanup.maxSize === 0.2);

  const s1 = await apiStatus();
  const shown = await statusText();
  check(`${tag} the status line shows name, version and short hash`, /^Smoke plant checks v7 · [0-9a-f]{8}$/.test(s1.text) && shown === s1.text, `${shown} | ${s1.text}`);
  check(`${tag} not modified right after loading`, s1.modified === false);

  // a change makes it modified
  await page.evaluate(() => window.__xrayCleanup.setRules({ tiny: { maxSize: 0.3 } }));
  const s2 = await apiStatus();
  check(`${tag} a change shows "modified" and a new hash`, s2.modified && / · modified$/.test(s2.text) && s2.hash !== s1.hash, s2.text);

  // save through the dialog (YAML) and through the api (JSON)
  await page.locator('.lil-gui .lil-name, .lil-gui .name', { hasText: /^Save configuration…$/ }).first().click();
  await page.waitForSelector('[data-role=config-save]');
  const [dl] = await Promise.all([page.waitForEvent('download'), page.locator('[data-act=config-save-go]').click()]);
  const savedPath = resolve(dir, 'saved.xray.yaml');
  await dl.saveAs(savedPath);
  const savedText = readFileSync(savedPath, 'utf8');
  check(`${tag} the dialog saves YAML with the schema, name and the changed value`, /schema: xray-config\/2/.test(savedText) && /Smoke plant checks/.test(savedText) && /maxSize: 0\.3/.test(savedText), dl.suggestedFilename());
  check(`${tag} the saved file holds no key, token or reviewer name`, !/hf_[A-Za-z0-9]{16,}|sk-[A-Za-z0-9]{16,}|apiKey|reviewerName: true/.test(savedText));
  await page.locator('[data-act=config-save-close]').click();
  const json = await page.evaluate(() => window.__xrayConfig.save({ format: 'json', inline: true }));
  let parsed = null;
  try { parsed = JSON.parse(json.text); } catch { /* reported below */ }
  check(`${tag} the api saves JSON that parses and names its sections`, !!parsed && parsed.schema === 'xray-config/2' && json.sections.includes('classify') && json.sections.includes('cleanup'), json.sections.join(','));

  // the saved JSON loads back to the same hash
  const hashSaved = (await apiStatus()).hash;
  const reload = await page.evaluate(async (text) => { const r = await window.__xrayConfig.loadText(text, 'saved.xray.json'); return { ok: r.ok, issues: r.issues.length, hash: window.__xrayConfig.status().hash }; }, json.text);
  check(`${tag} saved JSON loads back with the same hash`, reload.ok && reload.hash === hashSaved, `${reload.hash.slice(0, 8)} vs ${hashSaved.slice(0, 8)}`);

  // a literal token is refused and nothing changes
  const hashBefore = (await apiStatus()).hash;
  await page.evaluate(() => window.__xrayConfig.reset());
  await page.setInputFiles('#xray-config-file-input', bad);
  await page.waitForSelector('[data-role=config-report]', { timeout: 30000 });
  const badText = await page.locator('[data-role=config-report]').innerText();
  check(`${tag} a file with a token is refused, naming the path and not the value`, /not loaded/i.test(badText) && /hfToken/.test(badText) && !/hf_abcdefghijklmnopqrstuvwxyz0123/.test(badText), badText.replace(/\n+/g, ' | ').slice(0, 200));
  await page.locator('[data-act=config-report-close]').click();
  check(`${tag} the refused file changed nothing`, (await live()).provider !== 'mock');
  void hashBefore;

  // load again, then Reset to defaults from the panel
  await page.setInputFiles('#xray-config-file-input', file);
  await page.waitForSelector('[data-role=config-report]', { timeout: 30000 });
  await page.locator('[data-act=config-report-close]').click();
  check(`${tag} loaded again`, (await live()).provider === 'mock');
  await page.locator('.lil-gui .lil-name, .lil-gui .name', { hasText: /^Reset to defaults$/ }).last().click();
  await page.waitForFunction(() => !window.__xrayConfig.status().loaded, null, { timeout: 30000 });
  const reset = await live();
  const s3 = await apiStatus();
  check(`${tag} reset puts classify, cleanup and class styles back`, reset.provider !== 'mock' && reset.tiny.maxSize !== 0.2 && reset.styles === null, JSON.stringify(reset));
  check(`${tag} reset clears the loaded name and the modified mark`, !s3.loaded && !s3.modified && /^No configuration loaded/.test(await statusText()), await statusText());

  // restore the last loaded from browser storage
  const stored = await page.evaluate(() => { try { return localStorage.getItem('xray.config.last'); } catch { return null; } });
  check(`${tag} reset forgot the stored last configuration`, stored === null);
  await page.setInputFiles('#xray-config-file-input', file);
  await page.waitForSelector('[data-role=config-report]', { timeout: 30000 });
  await page.locator('[data-act=config-report-close]').click();
  const stored2 = await page.evaluate(() => { try { return localStorage.getItem('xray.config.last'); } catch { return null; } });
  check(`${tag} browser storage keeps the last loaded configuration`, !!stored2 && stored2.includes('Smoke plant checks'));

  const real = errors.filter((e) => !/favicon/i.test(e));
  check(`${tag} zero console errors`, real.length === 0, real.slice(0, 3).join(' | '));
  await ctx.close();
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
