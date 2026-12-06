// Smoke for "Export to Blender": starts its own vite (port 5943), opens the house, opens the dialog from the Presets drawer, checks the script in the
// dialog (header, STYLE dict), the style choice, the Copy button (the clipboard holds the script) and the Download button (a .py file with the same text).
// Usage: SMOKE_PORT=5943 node bench/smoke-blender-export.mjs      (kills its vite by port at the end: lsof -ti tcp:5943 | xargs -r kill)
import { spawn, execSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5943);

function loadPlaywright() {
  const candidates = [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright'].filter(Boolean);
  for (const c of candidates) {
    try { return createRequire(import.meta.url)(c); } catch { /* try next */ }
  }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium } = loadPlaywright();

const vite = spawn('npx', ['vite', '--config', resolve(here, 'vite.smoke.config.mjs'), '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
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

let failed = 0;
function check(name, ok, detail = '') {
  if (!ok) failed++;
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`);
}

let browser;
try {
  await waitForServer();
  browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const context = await browser.newContext({ viewport: { width: 1600, height: 900 }, acceptDownloads: true, permissions: ['clipboard-read', 'clipboard-write'] });
  const errors = [];
  const page = await context.newPage();
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  // warm: the first load compiles every module
  await page.goto(`http://127.0.0.1:${port}/?model=fzk-haus`, { timeout: 300000 });
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
  const startErr = await page.evaluate('window.__xrayError');
  if (startErr) throw new Error(startErr);
  await page.waitForFunction('!!window.__xrayPresets', null, { timeout: 20000 });

  await page.evaluate(() => window.__xrayToolbar.open('presets'));
  await page.waitForTimeout(500);
  const buttons = await page.evaluate(() => [...document.querySelectorAll('.xt-drawer button')].filter((b) => b.textContent === 'Export to Blender…').length);
  check('the Presets drawer has Export to Blender buttons (current view and one per preset)', buttons >= 15, String(buttons));

  // a known viewer pose: the "Current view" export must carry it into Blender coordinates (x, -z, y, plus the origin shift for Bonsai)
  const pose = await page.evaluate(() => {
    const r = window.__xray.app.renderer;
    r.camera.position.set(30, 20, 25);
    r.controls.target.set(0, 2, 0);
    r.camera.updateMatrixWorld();
    r.controls.update();
    return { pos: r.camera.position.toArray(), tgt: r.controls.target.toArray(), fov: r.camera.fov, shift: window.__xray.app.loaded.model.originShift };
  });
  await page.locator('.xt-drawer button', { hasText: 'Export to Blender…' }).first().click();
  const dlg = page.locator('[data-xray-dialog="blender-export"]');
  await dlg.waitFor({ timeout: 30000 });
  check('the dialog opens', await dlg.isVisible());
  const script = () => dlg.locator('[data-field="script"]').inputValue();
  let text = await script();
  check('the preview holds the header and the settings dict', text.startsWith('# X-ray viewer style for Blender') || text.slice(0, 400).includes('X-ray viewer style for Blender'), text.slice(0, 80));
  check('the script has STYLE, ELEMENTS and SCENE dicts and the run notes', /^STYLE = \{/m.test(text) && /^ELEMENTS = \{/m.test(text) && /^SCENE = \{/m.test(text) && text.includes('NOT MAPPED'));
  check('no network, key or token in the script', !/(https?:\/\/|import (urllib|socket|requests|http)|api[_-]?key|secret|token)/i.test(text));

  const camOf = (t) => JSON.parse((t.match(/"camera": (\{[^}]*\})/) ?? ['', 'null'])[1].replace(/None/g, 'null').replace(/,(\s*[}\]])/g, '$1'));
  const cam = camOf(text);
  const shift = /"target": "bonsai"/.test(text) ? pose.shift : [0, 0, 0];
  const want = (v) => [v[0] + shift[0], -v[2] + shift[1], v[1] + shift[2]];
  const near = (a, b) => a.every((x, i) => Math.abs(x - b[i]) < 0.01);
  check('the current view camera is the viewer pose in Blender coordinates', cam && near(cam.location, want(pose.pos)) && near(cam.target, want(pose.tgt)) && Math.abs(cam.fov_y_deg - pose.fov) < 0.01, JSON.stringify({ cam, pose }));

  // pick the glow look and the glTF side
  await dlg.locator('select').first().selectOption('focus-glow');
  await page.waitForTimeout(500);
  text = await script();
  check('choosing Focus glow rewrites the script', /"id": "focus-glow"/.test(text) && /"look": "glow"/.test(text));
  await dlg.locator('select').nth(1).selectOption('gltf');
  await page.waitForTimeout(300);
  check('the glTF side is in the settings', /"target": "gltf"/.test(await script()));
  await dlg.locator('select').nth(2).selectOption('cycles');
  await page.waitForTimeout(300);
  text = await script();
  check('Cycles is in the settings', /"engine": "Cycles"/i.test(text), (text.match(/"engine": "[A-Za-z]+"/) ?? [''])[0]);

  await dlg.locator('[data-act="copy"]').click();
  await page.waitForTimeout(600);
  const clip = await page.evaluate(() => navigator.clipboard.readText()).catch((e) => 'ERR ' + e.message);
  check('Copy to clipboard puts the script on the clipboard', clip === text, `${clip.length} vs ${text.length}`);
  check('the status line says it was copied and the dialog stays open', /Copied/.test(await dlg.locator('[data-field="status"]').innerText()) && (await dlg.isVisible()));

  const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 60000 }), dlg.locator('[data-act="download"]').click()]);
  const path = await dl.path();
  const file = readFileSync(path, 'utf8');
  check('the download is the text the dialog showed', file === text, `${file.length} vs ${text.length}`);
  check('Download saves a .py file', /\.py$/.test(dl.suggestedFilename()), dl.suggestedFilename());
  check('the file holds the header and the settings dict of the chosen style', /^STYLE = \{/m.test(file) && /"look": "glow"/.test(file) && file.includes('# Generated:'), `${file.length} chars`);
  check('the dialog closes after Download', (await page.locator('[data-xray-dialog="blender-export"]').count()) === 0);

  // the Escape key closes it too
  await page.locator('.xt-drawer button', { hasText: 'Export to Blender…' }).first().click();
  await dlg.waitFor({ timeout: 30000 });
  await page.keyboard.press('Escape');
  await page.waitForTimeout(200);
  check('Escape closes the dialog', (await page.locator('[data-xray-dialog="blender-export"]').count()) === 0);
  check('no page errors', errors.length === 0, errors.slice(0, 3).join(' | '));
} catch (e) {
  failed++;
  console.log('FAIL smoke crashed: ' + (e?.stack ?? e));
} finally {
  if (browser) await browser.close().catch(() => {});
  try { vite.kill(); } catch { /* gone */ }
  try { execSync(`lsof -ti tcp:${port} | xargs -r kill`, { shell: '/bin/bash' }); } catch { /* nothing listens */ }
}
console.log(failed ? `\n${failed} check(s) failed` : '\nall checks passed');
process.exit(failed ? 1 : 0);
