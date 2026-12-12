// Smoke for "Export to Blender" and the Export menu: starts its own vite (port 5943), opens the house, opens the Export menu (every row, disabled reasons, Shift+E, the Presets drawer without Blender buttons), opens the dialog from the menu, checks the script in the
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

  // ---- the Export menu: one place for every export
  const openBlender = async (pg) => {
    await pg.locator('#xray-topbar .tb-export').click();
    await pg.locator('[data-export="export.blender"]').click();
  };
  const menu = page.locator('[data-xray-menu="export"]');
  await page.locator('#xray-topbar .tb-export').click();
  await menu.waitFor({ timeout: 10000 });
  const menuRows = await page.evaluate(() => ({ dom: [...document.querySelectorAll('[data-xray-menu="export"] [data-export]')].map((b) => b.getAttribute('data-export')), api: window.__xrayExportMenu.entries().map((e) => e.id), groups: [...document.querySelectorAll('[data-xray-menu="export"] .xe-sec')].map((g) => g.textContent) }));
  check('the Export button of the top bar opens the menu with the five groups', menuRows.groups.join() === 'Model,Look,Pictures & film,Issues,Data', menuRows.groups.join());
  check('every export has a row (the DOM rows are the entries of the list)', menuRows.dom.length >= 25 && menuRows.dom.join() === menuRows.api.join(), String(menuRows.dom.length));
  const labels = await menu.locator('.xe-label').allInnerTexts();
  for (const l of ['Save IFC…', 'Save cleaned copy…', 'Export as glb', 'Export as USDZ', 'Export to Blender…', 'Parameters (JSON)', 'Copy share link', 'Parameters (Python dict)', 'Picture…', 'Pictures of many shots…', 'Export for the field…', 'BCF file…', 'A set as criteria…', 'Quantities (CSV)', 'Classification results…', 'Activity ledger…']) check(`the menu has a row "${l}"`, labels.includes(l));
  check('every row has a one-line description', (await menu.locator('.xe-desc').allInnerTexts()).every((t) => t.length > 15));
  const ifcRow = menu.locator('[data-export="export.ifc"]');
  const sampleHasIfc = await page.evaluate(() => (window.__xrayIfcSave?.sources().length ?? 0) > 0);
  check('a row that cannot run says why (Save IFC on a model without an IFC)', sampleHasIfc || ((await ifcRow.getAttribute('aria-disabled')) === 'true' && /Open an IFC first/.test(await ifcRow.locator('[data-role="reason"]').innerText())), String(sampleHasIfc));
  await page.keyboard.press('Escape');
  check('Escape closes the menu', (await menu.count()) === 0);
  await page.locator('canvas').first().focus().catch(() => {});
  await page.keyboard.press('Shift+E');
  await menu.waitFor({ timeout: 5000 });
  check('Shift+E opens the menu (action export.open)', await menu.isVisible());
  await page.keyboard.press('Shift+E');
  await page.waitForTimeout(150);
  check('Shift+E again closes it', (await menu.count()) === 0);
  await page.screenshot({ path: resolve(tmpdir(), 'xray-export-menu-probe.png') });

  // ---- the Presets drawer no longer has the Blender buttons
  await page.evaluate(() => window.__xrayToolbar.open('presets'));
  await page.waitForTimeout(500);
  const buttons = await page.evaluate(() => [...document.querySelectorAll('.xt-drawer button')].filter((b) => /Blender/.test(b.textContent ?? '')).length);
  check('the Presets drawer has no Export to Blender buttons any more', buttons === 0, String(buttons));
  const guiHas = await page.evaluate(() => [...document.querySelectorAll('.lil-gui .name')].some((n) => /Blender/.test(n.textContent ?? '')));
  check('the Presets folder of the parameter panel has none either', !guiHas);

  // a known viewer pose: the "Current view" export must carry it into Blender coordinates (x, -z, y, plus the origin shift for Bonsai)
  const pose = await page.evaluate(() => {
    const r = window.__xray.app.renderer;
    r.camera.position.set(30, 20, 25);
    r.controls.target.set(0, 2, 0);
    r.camera.updateMatrixWorld();
    r.controls.update();
    return { pos: r.camera.position.toArray(), tgt: r.controls.target.toArray(), fov: r.camera.fov, shift: window.__xray.app.loaded.model.originShift };
  });
  await openBlender(page);
  const dlg = page.locator('[data-xray-dialog="blender-export"]');
  await dlg.waitFor({ timeout: 30000 });
  check('the Blender row of the Export menu opens the dialog', await dlg.isVisible());
  const styleOpts = await dlg.locator('select').first().locator('option').count();
  check('the Style select still offers the presets', styleOpts >= 10, String(styleOpts));
  check('the dialog uses the app\'s UI font, not a serif', await dlg.evaluate((e) => /system-ui|Segoe|sans-serif/.test(getComputedStyle(e).fontFamily) && !/^serif/.test(getComputedStyle(e).fontFamily)), await dlg.evaluate((e) => getComputedStyle(e).fontFamily));
  check('the built-in groups are shown in the namespaced form and a built-in group with no element shows no warning', (await dlg.locator('.xbe-g [data-set="match"]').evaluateAll((l) => l.map((i) => i.value))).join() === 'view.focus = true,view.occluded = true,view.context = true,view.hidden = true' && (await dlg.locator('.xbe-g .xbe-warn').count()) === 0, (await dlg.locator('.xbe-g [data-set="match"]').evaluateAll((l) => l.map((i) => i.value))).join());
  const ifcOff = dlg.locator('[data-field="ifc-check"]');
  check('Save the IFC as well is disabled, with the reason, for a model with no IFC', sampleHasIfc || ((await ifcOff.isDisabled()) && /not opened from an IFC/.test(await dlg.locator('[data-field="ifc-why"]').innerText())));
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
  await openBlender(page);
  await dlg.waitFor({ timeout: 30000 });
  await page.keyboard.press('Escape');
  await page.waitForTimeout(200);
  check('Escape closes the dialog', (await page.locator('[data-xray-dialog="blender-export"]').count()) === 0);

  // ---- settings groups: a rule group (occluded = true) and a list group from the selection, counts, warnings, and the downloaded script
  const shotDir = process.env.BLGROUPS_SHOTS ?? resolve(tmpdir(), 'xray-blender-groups');
  mkdirSync(shotDir, { recursive: true });
  const info = await page.evaluate(() => {
    const app = window.__xray.app;
    const els = app.loaded.model.elements;
    // the focus: a roof member inside the house; the camera outside, so the outer walls stand in the way
    const pick = els.findIndex((e) => e.ifcClass === 'IfcMember') >= 0 ? els.findIndex((e) => e.ifcClass === 'IfcMember') : 0;
    app.selectIds([pick]);
    const b = els[pick].bounds;
    const cam = app.renderer.camera;
    const ctl = app.renderer.controls;
    ctl.target.set((b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2);
    cam.position.set(ctl.target.x + 14, ctl.target.y + 5, ctl.target.z + 14);
    cam.updateMatrixWorld();
    ctl.update();
    app.runSightlinesNow();
    app.controller.settle();
    app.renderer.markDirty();
    const st = app.renderer.state;
    const ghost = [];
    for (let i = 0; i < els.length; i++) if (i !== pick && (st.flags[i] & 1) === 0 && st.alpha[i] >= 0 && st.alpha[i] < 0.995) ghost.push(els[i].globalId);
    return { sel: els[pick].globalId, ghost };
  });
  await openBlender(page);
  await dlg.waitFor({ timeout: 30000 });
  check('the dialog has a Groups section with the built-in groups', (await dlg.locator('[data-field="groups"]').count()) === 1 && (await dlg.locator('.xbe-g').count()) === 4, String(await dlg.locator('.xbe-g').count()));
  let gtext = await script();
  const dataOf = (t) => JSON.parse(execSync(`python3 -I -c '${["import ast, json, sys", "tree = ast.parse(open(sys.argv[1]).read())", "out = {}", "for n in tree.body:", "    if isinstance(n, ast.Assign) and n.targets[0].id in (\"STYLE\", \"GROUPS\"):", "        out[n.targets[0].id] = ast.literal_eval(n.value)", "print(json.dumps(out))"].join('\n')}' ${(() => { const f = resolve(tmpdir(), `xray-groups-smoke-${process.pid}.py`); writeFileSync(f, t); return f; })()}`, { maxBuffer: 1 << 28 }).toString());
  let gd = dataOf(gtext);
  check('the script carries the four built-in groups with their rule text', gd.GROUPS.map((g) => g.name).join() === 'Focus,Occluders,Context,Hidden' && gd.GROUPS[1].match === 'view.occluded = true');
  const occ0 = gd.GROUPS[1].ids;
  check('the built-in Occluders group holds the elements the viewer ghosts', occ0.length === info.ghost.length && info.ghost.every((g) => occ0.includes(g)), `${occ0.length} / ${info.ghost.length}`);
  // start the list again: remove the built-ins, add a rule group by hand
  while ((await dlg.locator('.xbe-g').count()) > 0) await dlg.locator('.xbe-g [data-act="remove"]').first().click();
  check('all groups can be removed (the script then has none)', /^GROUPS = \[\]$/m.test(await script()));
  await dlg.locator('[data-act="add-rule"]').click();
  const row1 = dlg.locator('.xbe-g').nth(0);
  await row1.locator('[data-set="name"]').fill('Occluders');
  await row1.locator('[data-set="match"]').fill('occluded = true'); // the old bare name is read and shown namespaced
  await row1.locator('[data-set="match"]').dispatchEvent('change');
  await row1.locator('[data-set="opacity"]').fill('0.15');
  await row1.locator('[data-set="opacity"]').dispatchEvent('change');
  await row1.locator('[data-set="desaturate"]').fill('0.8');
  await row1.locator('[data-set="desaturate"]').dispatchEvent('change');
  await page.waitForTimeout(400);
  const stat1 = await row1.locator('[data-field="group-status"]').innerText();
  check('the rule group shows its live count', stat1.startsWith(`${info.ghost.length} element`), stat1);
  await dlg.locator('[data-act="add-selection"]').click();
  const row2 = dlg.locator('.xbe-g').nth(1);
  check('Add from selection makes a list group of the selected element', /list: 1 element/.test(await row2.locator('[data-set="match"]').innerText()) && /1 element/.test(await row2.locator('[data-field="group-status"]').innerText()));
  await dlg.locator('[data-act="add-rule"]').click();
  const row3 = dlg.locator('.xbe-g').nth(2);
  await row3.locator('[data-set="match"]').fill('ifcClass = IfcBoat*');
  await row3.locator('[data-set="match"]').dispatchEvent('change');
  await dlg.locator('[data-act="add-rule"]').click();
  const row4 = dlg.locator('.xbe-g').nth(3);
  await row4.locator('[data-set="match"]').fill('focus = maybe');
  await row4.locator('[data-set="match"]').dispatchEvent('change');
  await page.waitForTimeout(400);
  check('a rule that matches nothing shows a warning', /matches no element/.test(await row3.locator('[data-field="group-status"]').innerText()));
  check('a rule that does not parse shows what to write', /true or false/.test(await row4.locator('[data-field="group-status"]').innerText()));
  await page.screenshot({ path: resolve(shotDir, 'dialog-groups.png') });
  await dlg.screenshot({ path: resolve(shotDir, 'dialog-groups-box.png') });
  await dlg.locator('.xbe-g').nth(3).locator('[data-act="remove"]').click();
  await dlg.locator('.xbe-g').nth(2).locator('[data-act="remove"]').click();
  await dlg.locator('.xbe-g').nth(1).locator('[data-act="up"]').click();
  check('a group moves up', (await dlg.locator('.xbe-g').nth(0).locator('[data-set="match"]').innerText()).startsWith('list:'));
  await page.waitForTimeout(300);
  const [dl3] = await Promise.all([page.waitForEvent('download', { timeout: 60000 }), dlg.locator('[data-act="download"]').click()]);
  const gfile = readFileSync(await dl3.path(), 'utf8');
  writeFileSync(resolve(shotDir, 'example-groups.py'), gfile);
  gd = dataOf(gfile);
  const sel = gd.GROUPS.find((g) => g.match.startsWith('list'));
  const occ = gd.GROUPS.find((g) => g.match === 'view.occluded = true');
  check('the downloaded script has both groups, the list group first', gd.GROUPS.length === 2 && gd.GROUPS[0] === sel, gd.GROUPS.map((g) => g.name).join());
  check('the list group holds the GlobalId of the selection', sel && sel.ids.join() === info.sel, sel?.ids.join());
  check('the rule group holds the ghosted elements with its settings', occ && occ.ids.length === info.ghost.length && info.ghost.every((g) => occ.ids.includes(g)) && occ.settings.opacity === 0.15 && occ.settings.desaturate === 0.8, JSON.stringify(occ?.settings));
  check('the groups were saved: the dialog opens with them again', await (async () => {
    await openBlender(page);
    await dlg.waitFor({ timeout: 30000 });
    const n = await dlg.locator('.xbe-g').count();
    // back to the built-in groups for the rest of the smoke
    await dlg.locator('[data-act="reset-groups"]').click();
    await page.keyboard.press('Escape');
    await page.waitForTimeout(200);
    return n === 2;
  })());

  // ---- See-through: the export is faithful to the mode (its look, the colour loss in the colours, a See-through group in front)
  const see = await page.evaluate(() => {
    const app = window.__xray.app;
    app.selectIds([]);
    window.__xraySeeThrough.set({ enabled: true, target: 'outer-walls', opacity: 0.25, desaturate: 0.7 });
    app.controller.settle();
    const els = app.loaded.model.elements;
    const st = app.renderer.state;
    return { ids: window.__xraySeeThrough.ghostedIds().map((i) => els[i].globalId), alphas: window.__xraySeeThrough.ghostedIds().map((i) => st.alpha[i]) };
  });
  check('See-through ghosts some walls in the viewer', see.ids.length > 0, String(see.ids.length));
  await openBlender(page);
  await dlg.waitFor({ timeout: 30000 });
  await page.waitForTimeout(500);
  const sd = dataOf(await script());
  check('the look is See-through', sd.STYLE.look === 'seethrough', sd.STYLE.look);
  check('the ghost shader adds no colour loss of its own (the viewer locks it too)', sd.STYLE.roles.context.shader === 'ghost' && sd.STYLE.roles.context.desaturate === 0);
  check('a See-through group is first and holds exactly the ghosted elements', sd.GROUPS[0]?.name === 'See-through' && sd.GROUPS[0].ids.length === see.ids.length && see.ids.every((g) => sd.GROUPS[0].ids.includes(g)), `${sd.GROUPS[0]?.ids.length} / ${see.ids.length}`);
  check('the ghosted elements carry the mode\'s opacity in the script', (await script()).includes('"a": 0.25,'));
  await page.screenshot({ path: resolve(shotDir, 'dialog-see-through.png') });
  await page.keyboard.press('Escape');
  await page.evaluate(() => window.__xraySeeThrough.set({ enabled: false }));

  // ---- Save the IFC as well: open the IFC itself, tick the box, Download gives ONE zip with the .py and the .ifc
  const FZK = resolve(root, '..', 'models', 'AC20-FZK-Haus.ifc');
  await page.addInitScript(() => { delete window.showSaveFilePicker; delete window.showDirectoryPicker; });
  await page.evaluate(() => window.__xray.app.panel.controllersRecursive().find((c) => c.property === 'status').setValue(''));
  await page.setInputFiles('#xray-open-file-input', FZK);
  await page.waitForFunction(() => { const s = window.__xray.app.panel.controllersRecursive().find((c) => c.property === 'status').getValue(); return /^Loaded \d+ elements/.test(s) || /fail|error|cannot/i.test(s); }, null, { timeout: 240000 });
  check('the IFC has its source retained', await page.evaluate(() => window.__xrayIfcSave.sources().length === 1));
  await page.locator('#xray-topbar .tb-export').click();
  await menu.waitFor({ timeout: 10000 });
  check('with an IFC open the Save IFC rows are enabled', (await menu.locator('[data-export="export.ifc"]').getAttribute('aria-disabled')) === null && (await menu.locator('[data-export="export.ifcCleaned"]').getAttribute('aria-disabled')) === null);
  await menu.locator('[data-export="export.blender"]').click();
  await dlg.waitFor({ timeout: 30000 });
  const ifcCb = dlg.locator('[data-field="ifc-check"]');
  await dlg.locator('select').nth(1).selectOption('bonsai'); // the dialog remembers the earlier glTF choice
  await page.waitForTimeout(300);
  check('Save the IFC as well is on by default for the IFC open in Bonsai', (await ifcCb.isEnabled()) && (await ifcCb.isChecked()), JSON.stringify(await page.evaluate(() => ({ n: document.querySelectorAll('[data-xray-dialog="blender-export"]').length, src: window.__xrayIfcSave.sources().length, dis: document.querySelector('[data-field="ifc-check"]').disabled, ch: document.querySelector('[data-field="ifc-check"]').checked, why: document.querySelector('[data-field="ifc-why"]').textContent }))));
  await dlg.locator('select').nth(1).selectOption('gltf');
  await page.waitForTimeout(300);
  check('and off for glTF', !(await ifcCb.isChecked()));
  await dlg.locator('select').nth(1).selectOption('bonsai');
  await page.waitForTimeout(300);
  check('and on again for Bonsai', await ifcCb.isChecked());
  const zipText = await script();
  check('the script header names the IFC and says to open it in Bonsai first', /# IFC file:\s+xray-current-[a-z-]+-blender\.ifc \(saved with this script\): open it in Bonsai first/.test(zipText));
  check('the Download button says it makes a zip', /zip/i.test(await dlg.locator('[data-act="download"]').innerText()));
  const [dlz] = await Promise.all([page.waitForEvent('download', { timeout: 120000 }), dlg.locator('[data-act="download"]').click()]);
  check('Download gives one .zip', /^xray-current-[a-z-]+-blender\.zip$/.test(dlz.suggestedFilename()), dlz.suggestedFilename());
  const zpath = await dlz.path();
  const zinfo = JSON.parse(execSync(`python3 -I -c '${["import zipfile, json, sys", "z = zipfile.ZipFile(sys.argv[1])", "n = z.namelist()", "py = z.read([x for x in n if x.endswith(\".py\")][0]).decode()", "ifc = z.read([x for x in n if x.endswith(\".ifc\")][0])", "print(json.dumps({\"names\": n, \"py\": py[:3000], \"ifc\": ifc[:13].decode(), \"ifcSize\": len(ifc)}))"].join('\n')}' ${zpath}`, { maxBuffer: 1 << 28 }).toString());
  const base = dlz.suggestedFilename().replace(/\.zip$/, '');
  check('the zip holds the .py and the .ifc with the same base name', zinfo.names.join() === `${base}.py,${base}.ifc`, zinfo.names.join());
  check('the .ifc is a STEP file and the .py names it', zinfo.ifc === 'ISO-10303-21;' && zinfo.ifcSize > 100000 && zinfo.py.includes(`${base}.ifc`), `${zinfo.ifcSize} bytes`);
  await page.keyboard.press('Escape');
  await dlg.waitFor({ state: 'detached', timeout: 10000 });
  // the other contents: Save IFC with the viewer's data
  await page.locator('#xray-topbar .tb-export').click();
  await menu.locator('[data-export="export.blender"]').click();
  await dlg.waitFor({ timeout: 30000 });
  await dlg.locator('[data-field="ifc-content"]').selectOption('withData');
  const [dlz2] = await Promise.all([page.waitForEvent('download', { timeout: 180000 }), dlg.locator('[data-act="download"]').click()]);
  const z2 = JSON.parse(execSync(`python3 -I -c '${["import zipfile, json, sys", "z = zipfile.ZipFile(sys.argv[1])", "n = z.namelist()", "ifc = z.read([x for x in n if x.endswith(\".ifc\")][0])", "print(json.dumps({\"names\": n, \"ifcSize\": len(ifc), \"head\": ifc[:13].decode()}))"].join('\n')}' ${await dlz2.path()}`, { maxBuffer: 1 << 28 }).toString());
  check('Save IFC with the viewer\'s data also lands in the zip (a STEP file, not smaller than the original)', z2.names.length === 2 && z2.head === 'ISO-10303-21;' && z2.ifcSize >= zinfo.ifcSize, `${z2.ifcSize} vs ${zinfo.ifcSize}`);
  await page.keyboard.press('Escape');
  await dlg.waitFor({ state: 'detached', timeout: 10000 }).catch(() => {});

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
  await openBlender(p2);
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
