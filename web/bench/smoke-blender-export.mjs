// Smoke for "Export to Blender": starts its own vite (port 5943), opens the house, opens the dialog from the Presets drawer, checks the script in the
// dialog (header, STYLE dict), the style choice, the Copy button (the clipboard holds the script) and the Download button (a .py file with the same text).
// A second part exports the Process-Plant from a known selection and camera (fire-water pipes behind the pump house wall) and compares the opacities and colours in the downloaded
// script with what the renderer holds. BLENDER_OCC_OUT=<dir> keeps the case for tools/blender_check.py (--occluder): the script, the viewer's alphas and a screenshot.
// Usage: SMOKE_PORT=5943 node bench/smoke-blender-export.mjs      (kills its vite by port at the end: lsof -ti tcp:5943 | xargs -r kill)
import { spawn, execSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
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

  // ---- the occluder case on the plant: the script's opacities and colours are the renderer's
  const outDir = process.env.BLENDER_OCC_OUT ?? resolve(tmpdir(), 'xray-blender-occluder');
  mkdirSync(outDir, { recursive: true });
  const ctx2 = await browser.newContext({ viewport: { width: 1280, height: 800 }, acceptDownloads: true });
  const p2 = await ctx2.newPage();
  const errors2 = [];
  p2.on('pageerror', (e) => errors2.push(e.message));
  await p2.goto(`http://127.0.0.1:${port}/?model=process-plant`, { timeout: 300000 });
  await p2.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
  await p2.waitForFunction('!!window.__xrayPresets', null, { timeout: 20000 });
  const SEL = 1572; // pipe 200-FW-9104-D1A spool 01: its run (the fire-water system) is the focus; the pump house wall S stands between it and the camera
  const live = await p2.evaluate((sel) => {
    const app = window.__xray.app;
    // the camera of this case stands inside the fire-water tank (T-701); the person hides tanks first, as one would to look out of one
    app.controller.setClassStyles({ IfcTank: { hidden: true } });
    app.selectIds([sel]);
    const cam = app.renderer.camera;
    const ctl = app.renderer.controls;
    cam.position.set(-15, -6, 25);
    ctl.target.set(-15, -9, 14);
    cam.updateMatrixWorld();
    ctl.update();
    app.runSightlinesNow();
    app.controller.settle();
    app.renderer.markDirty();
    const els = app.loaded.model.elements;
    const st = app.renderer.state;
    const rows = els.map((e, i) => ({ gid: e.globalId, cls: e.ifcClass, name: e.name, alpha: st.alpha[i], flags: st.flags[i], color: [st.color[i * 3], st.color[i * 3 + 1], st.color[i * 3 + 2]], model: e.color.slice(0, 3) }));
    return { rows, focus: [...app.controller.classification.focus].map((i) => els[i].globalId), cam: { pos: cam.position.toArray(), tgt: ctl.target.toArray(), fov: cam.fov, aspect: cam.aspect } };
  }, SEL);
  await p2.waitForTimeout(1500);
  await p2.screenshot({ path: resolve(outDir, 'blender-occluder-viewer.png') });
  // the canvas alone (same frustum as the Blender still), with the focus in front (the default) and without it
  await p2.locator('canvas').first().screenshot({ path: resolve(outDir, 'viewer-canvas-front.png') });
  await p2.evaluate(() => { window.__xray.app.renderer.setInFront(false); window.__xray.app.renderer.markDirty(); });
  await p2.waitForTimeout(1500);
  await p2.locator('canvas').first().screenshot({ path: resolve(outDir, 'viewer-canvas-nofront.png') });
  await p2.evaluate(() => { window.__xray.app.renderer.setInFront(true); window.__xray.app.renderer.markDirty(); });
  await p2.waitForTimeout(800);
  await p2.evaluate(() => window.__xrayToolbar.open('presets'));
  await p2.waitForTimeout(500);
  await p2.locator('.xt-drawer button', { hasText: 'Export to Blender…' }).first().click();
  const dlg2 = p2.locator('[data-xray-dialog="blender-export"]');
  await dlg2.waitFor({ timeout: 60000 });
  await dlg2.locator('select').nth(1).selectOption('gltf');
  await p2.waitForTimeout(500);
  const [dl2] = await Promise.all([p2.waitForEvent('download', { timeout: 120000 }), dlg2.locator('[data-act="download"]').click()]);
  const plantScript = readFileSync(await dl2.path(), 'utf8');
  writeFileSync(resolve(outDir, 'occluder.py'), plantScript);
  const pyCode = ['import ast, json, sys', 'tree = ast.parse(open(sys.argv[1]).read())', 'out = {}', 'for n in tree.body:', '    if isinstance(n, ast.Assign) and n.targets[0].id in ("STYLE", "ELEMENTS", "SCENE"):', '        out[n.targets[0].id] = ast.literal_eval(n.value)', 'print(json.dumps(out))'].join('\n');
  const dicts = JSON.parse(execSync(`python3 -I -c '${pyCode}' ${resolve(outDir, 'occluder.py')}`, { maxBuffer: 1 << 28 }).toString());
  const lk = dicts.ELEMENTS.look;
  const byGid = new Map();
  for (const g of lk.groups) for (const id of g.ids) byGid.set(id, { color: lk.palette[g.c], alpha: g.a, role: g.r });
  const rows = live.rows;
  const hid = (r) => (r.flags & 2) !== 0 || r.alpha < 0;
  let worstA = 0;
  let worstC = 0;
  let missing = 0;
  for (const r of rows) {
    const e = byGid.get(r.gid);
    if (!e) { missing++; continue; }
    if (!hid(r)) worstA = Math.max(worstA, Math.abs(e.alpha - ((r.flags & 1) !== 0 ? 1 : r.alpha)));
    worstC = Math.max(worstC, ...e.color.map((v, i) => Math.abs(v - r.color[i])));
  }
  check('the script carries every element of the plant (palette and groups)', missing === 0 && byGid.size === rows.length, `${byGid.size} of ${rows.length}`);
  check('the script says the opacities are exported, from the live view', dicts.STYLE.occluders === 'exported' && lk.opacity === true && lk.source === 'viewer');
  check('the opacity of every element in the script is the renderer\'s live alpha (settled, quantised to 0.01)', worstA <= 0.0051, `worst difference ${worstA.toFixed(4)}`);
  check('the colour of every element in the script is the renderer\'s colour (to 0.001)', worstC <= 0.00051, `worst difference ${worstC.toFixed(4)}`);
  const wall = rows.find((r) => r.name === 'Pump house wall S');
  const far = rows.find((r) => ['IfcWall', 'IfcSlab', 'IfcBeam', 'IfcColumn'].includes(r.cls) && r.alpha >= 0.99 && !hid(r) && /wall|slab/i.test(r.name));
  check('the wall in front of the focus is ghosted in the script and in the viewer', byGid.get(wall.gid).alpha < 0.85 && wall.alpha < 0.85, `${byGid.get(wall.gid).alpha} / ${wall.alpha.toFixed(2)}`);
  check('a wall or slab the focus does not look through stays opaque in both', byGid.get(far.gid).alpha >= 0.95 && far.alpha >= 0.95, `${byGid.get(far.gid).alpha} / ${far.alpha.toFixed(2)}`);
  const pipeA = rows.find((r) => r.cls === 'IfcPipeSegment' && r.model.join() === '0.2,0.7,0.35');
  const pipeB = rows.find((r) => r.cls === 'IfcPipeSegment' && r.model.join() === '0.88,0.62,0.2');
  check('pipes of two services keep their own colours (not the class mean)', byGid.get(pipeA.gid).color.join() === '0.2,0.7,0.35' && byGid.get(pipeB.gid).color.join() === '0.88,0.62,0.2', `${byGid.get(pipeA.gid).color} ${byGid.get(pipeB.gid).color}`);
  check('the occluder information for recomputing is there (focus and context)', Array.isArray(lk.occ) && lk.occ.reduce((n, g) => n + g.ids.length, 0) > 100 && lk.groups.some((g) => g.r === 'f'));
  check('the script of the whole plant stays under 1 MB', plantScript.length < 1_000_000, `${(plantScript.length / 1024).toFixed(0)} KB, ${lk.palette.length} colours, ${lk.groups.length} groups`);
  check('the focus in front is on in the script', dicts.STYLE.focus_front === true);
  const caseDoc = {
    selection: SEL, selGid: rows[SEL].gid, selColor: rows[SEL].color.map((v) => Math.round(v * 1000) / 1000), camera: live.cam, focus: live.focus, script: 'occluder.py',
    blocker: wall.gid, blockerAlpha: wall.alpha, clearContext: far.gid, clearAlpha: far.alpha,
    pipes: { orange: { gid: pipeB.gid, color: pipeB.model }, green: { gid: pipeA.gid, color: pipeA.model } },
    alphas: Object.fromEntries(rows.filter((r) => !hid(r) && (r.flags & 1) === 0).map((r) => [r.gid, Math.round(r.alpha * 1000) / 1000])),
    hidden: rows.filter(hid).map((r) => r.gid),
    colors: Object.fromEntries(rows.map((r) => [r.gid, r.color.map((v) => Math.round(v * 1000) / 1000)])),
  };
  writeFileSync(resolve(outDir, 'occluder-case.json'), JSON.stringify(caseDoc));
  check('no page errors in the plant part', errors2.length === 0, errors2.slice(0, 3).join(' | '));
  await ctx2.close();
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
