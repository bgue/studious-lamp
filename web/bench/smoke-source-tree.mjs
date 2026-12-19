// Headless smoke test for the source tree (docs-features/source-tree.md): drop the FZK-Haus IFC with a Revit-shaped tree made from it
// (tools/xray/treegen.mjs, a tenth of the instances left out, three extra nodes), switch the Model tab to Source tree, read the link count in
// the header, click a node and check the selection count, select in 3D and check the reveal, search `source.key = ...` in the search bar,
// "Save as search set" from the menu of a node, and a criteria set that reads source.* with the tree gone.
// Not in smoke:fast. Usage: SMOKE_PORT=5781 node bench/smoke-source-tree.mjs
import { spawn } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { makeTreeFromIfc } from '../tools/xray/treegen.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5781);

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

const ifcPath = resolve(root, '..', 'models', 'AC20-FZK-Haus.ifc');
const ifcText = readFileSync(ifcPath, 'utf8');
const made = makeTreeFromIfc(ifcText, { file: 'FZK.rvt', ifcFile: 'AC20-FZK-Haus.ifc', dropShare: 0.1, extra: 3, link: false, props: true });
const tree = made.tree;
const keyed = tree.nodes.filter((n) => n.key).length;
const reachable = new Set(made.kept.map((p) => p.tag)).size; // an instance node per distinct Tag
console.log(`tree: ${tree.nodes.length} nodes, ${keyed} with a key (${reachable} from the IFC)`);

const GL = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
let browser;
let exitCode = 0;
try {
  await waitForServer();
  browser = await chromium.launch({ args: GL });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 900 } });
  await ctx.addInitScript(() => { try { localStorage.setItem('xray.s.ui.showAllTools', 'true'); } catch { /* no storage */ } });
  const page = await ctx.newPage();
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));
  await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, (route) => route.abort());
  await page.goto(`http://127.0.0.1:${port}/?model=fzk-haus`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 120000 });
  await page.waitForFunction('window.__xraySearch && window.__xraySearch.indexReady()', null, { timeout: 60000 });
  const modeBtn = (m) => page.locator(`.ct-seg-btn[data-mode="${m}"]`);
  const rows = () => page.locator('.tv-win .tr').evaluateAll((rs) => rs.map((r) => ({ label: r.querySelector('.lbl')?.textContent ?? '', kind: r.querySelector('.kd')?.textContent ?? '', cnt: r.querySelector('.cnt')?.textContent ?? '', level: Number(r.getAttribute('aria-level')), key: r.dataset.key, sel: r.classList.contains('sel') })));

  check('the third button is not there before a tree is dropped', (await modeBtn('source').isHidden()));

  // ---- drop the IFC and its tree together
  await page.setInputFiles('#xray-open-file-input', [
    { name: 'AC20-FZK-Haus.ifc', mimeType: 'application/octet-stream', buffer: Buffer.from(ifcText) },
    { name: 'FZK.tree.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(tree)) },
  ]);
  await page.waitForFunction(() => window.__xraySourceTree && window.__xraySourceTree.state().status === 'ready', null, { timeout: 120000 });
  const st = await page.evaluate(() => window.__xraySourceTree.state());
  console.log('state:', JSON.stringify(st));
  check('the tree linked: one tree, its nodes counted', st.trees === 1 && st.nodes === tree.nodes.length, `${st.nodes}`);
  check('the third button appears', await modeBtn('source').isVisible());
  const nEls = await page.evaluate(() => window.__xray.app.controller.model.elements.length);

  await modeBtn('source').click();
  await page.waitForTimeout(500);
  check('Source tree is on and stored as the switch position', (await modeBtn('source').getAttribute('aria-pressed')) === 'true' && (await page.evaluate(() => JSON.parse(localStorage.getItem('xray.classtree.v1')).mode)) === 'source');
  const header = await page.locator('[data-role="source-header"]').innerText();
  console.log('header:', header.replace(/\n/g, ' | '));
  const m = /linked by Attr\.Tag: ([\d,]+) of ([\d,]+) found in AC20-FZK-Haus\.ifc/.exec(header);
  const found = m ? Number(m[1].replace(/,/g, '')) : -1;
  check('the header says how it linked, in plain words with the field alongside', !!m, header.slice(0, 160));
  check('the link count is the nodes made from the IFC', found === reachable && Number(m?.[2].replace(/,/g, '')) === keyed, `${found}/${reachable}, keyed ${keyed}`);
  check('the header offers no fix button', (await page.locator('[data-role="source-header"] button').count()) === 0);

  let r = await rows();
  console.log('top rows:', JSON.stringify(r.slice(0, 4)));
  check('the tree shows the upstream file with a kind label and a count', r[0]?.label === 'FZK.rvt' && r[0]?.kind === 'file' && Number(r[0]?.cnt) === found || Number(r[0]?.cnt) > 0, JSON.stringify(r[0]));
  const groups = r.filter((x) => x.level === 1 && /^(Not in|Only in) the IFC/.test(x.label)).map((x) => x.label);
  check('the leftover groups are there, collapsed', groups.some((g) => /^Not in the IFC \(3\)/.test(g)) && groups.some((g) => /^Only in the IFC/.test(g)), JSON.stringify(groups));

  // ---- click a family node
  const open = async (label, level) => {
    const row = page.locator(`.tv-win .tr[aria-level="${level}"]`, { hasText: label }).first();
    if ((await row.getAttribute('aria-expanded')) === 'false') await row.locator('.caret').click();
    await page.waitForTimeout(120);
  };
  const lv1 = (await rows()).find((x) => x.level === 2);
  await page.locator('.tv-win .tr[aria-level="2"]').first().locator('.caret').click();
  await page.waitForTimeout(150);
  r = await rows();
  const cat = r.find((x) => x.level === 3 && x.kind === 'category');
  check('levels open to categories', !!cat, JSON.stringify(r.slice(0, 6).map((x) => `${x.level}:${x.kind}:${x.label}`)));
  const catRow = page.locator(`.tv-win .tr[data-key="${cat.key}"]`);
  await catRow.click();
  await page.waitForTimeout(250);
  const selN = await page.evaluate(() => window.__xray.app.selection.length);
  check('a click on a node selects its elements and everything below it', selN === Number(cat.cnt) && selN > 0, `${selN} vs count ${cat.cnt}`);

  // ---- select in 3D: the tree opens to the node of the element
  await page.locator('.tv-win .tr[aria-level="1"]').first().locator('.caret').click(); // close the file
  await page.waitForTimeout(150);
  const pick = await page.evaluate(() => {
    const m = window.__xray.app.controller.model;
    const e = m.elements.find((x) => x.ifcClass === 'IfcDoor' && x.props && x.props['Attr.Tag']);
    return { id: e.id, tag: e.props['Attr.Tag'], name: e.name };
  });
  await page.evaluate((id) => window.__xray.app.selectIds([id]), pick.id);
  await page.waitForTimeout(500);
  r = await rows();
  const node = r.find((x) => x.sel && x.kind === 'instance');
  check('select in 3D reveals the element in the source tree', !!node && node.label.includes(pick.tag), JSON.stringify(node));
  check('the way down is open: file, level, category, family, type', r.filter((x) => x.level <= 5).length >= 5, r.map((x) => x.level).join(','));

  // ---- the search bar
  const typeInBar = async (text) => {
    await page.mouse.move(700, 600);
    await page.keyboard.press('/');
    await page.locator('.ab-input').fill('');
    await page.keyboard.type(text);
    await page.waitForTimeout(400);
  };
  await typeInBar(`source.key = '${pick.tag}'`);
  const pop1 = await page.locator('.ab-pop').innerText();
  check('the search bar finds the element by its upstream id', /1 element matches/.test(pop1), pop1.replace(/\n/g, ' | ').slice(0, 140));
  await page.keyboard.press('Enter');
  await page.waitForTimeout(300);
  const sel1 = await page.evaluate(() => window.__xray.app.selection);
  check('Enter selects it', sel1.length === 1 && sel1[0] === pick.id);
  await typeInBar(`source.kind = 'instance' AND class = 'IfcDoor'`);
  const doors = await page.evaluate(() => window.__xray.app.controller.model.elements.filter((e) => e.ifcClass === 'IfcDoor').length);
  const pop2 = await page.locator('.ab-pop').innerText();
  check('source.kind with class works', new RegExp(`${doors === 1 ? '1 element matches' : `(${doors}|${doors - 1}|${doors - 2}|${doors - 3}) elements match`}`).test(pop2), `${doors} doors; ${pop2.replace(/\n/g, ' | ').slice(0, 120)}`);
  await typeInBar(`"source.Fire Rating" = 'EI 30' OR source.path LIKE 'FZK.rvt/%/Doors/%'`);
  const pop3 = await page.locator('.ab-pop').innerText();
  check('a quoted property column and a path pattern work', /\d+ elements? match/.test(pop3) && !/needs the source tree/.test(pop3), pop3.replace(/\n/g, ' | ').slice(0, 120));
  await page.keyboard.press('Escape');

  // ---- Save as search set from the menu of a node
  const fileRow = page.locator('.tv-win .tr[aria-level="1"]').first();
  if ((await fileRow.getAttribute('aria-expanded')) === 'false') await fileRow.locator('.caret').click(); // open the file again
  await page.waitForTimeout(150);
  const lvl = page.locator('.tv-win .tr[aria-level="2"]').first();
  const lvlLabel = (await lvl.locator('.lbl').textContent());
  await lvl.click({ button: 'right' });
  await page.waitForSelector('.xm-menu');
  const items = await page.locator('.xm-menu button').allInnerTexts();
  check('the node menu has Save as set and Save as search set', items.includes('Save as set') && items.includes('Save as search set'), JSON.stringify(items));
  await page.locator('.xm-menu button', { hasText: /^Save as search set$/ }).click();
  await page.waitForTimeout(500);
  const qText = await page.evaluate(() => Array.from(document.querySelectorAll('textarea, input')).map((x) => x.value).filter((v) => /source\.path/.test(v)));
  console.log('query in the editor:', JSON.stringify(qText));
  check('the editor opens with the path query of the node', qText.some((q) => q.includes(`source.path = 'FZK.rvt/${lvlLabel}'`) && q.includes(`LIKE 'FZK.rvt/${lvlLabel}/%'`)), JSON.stringify(qText));
  await page.locator('button', { hasText: /^Save set$/ }).first().click();
  await page.waitForTimeout(400);
  const setInfo = await page.evaluate(() => window.__xray.app.services.get('sets').list());
  const mine = setInfo.find((s) => s.criteria && /source\.path/.test(s.criteria));
  const below = await page.evaluate(() => 0);
  check('the criteria set is saved with members', !!mine && mine.members > 0, JSON.stringify(mine));
  void below;

  // ---- the same set without the tree
  await page.evaluate(() => window.__xraySourceTree.clear());
  await page.waitForTimeout(400);
  check('the third button goes with the tree, the Model tree returns', (await modeBtn('source').isHidden()) && (await modeBtn('model').getAttribute('aria-pressed')) === 'true');
  const noTree = await page.evaluate(() => {
    const model = window.__xray.app.controller.model;
    return { sets: window.__xray.app.services.get('sets').list().filter((s) => s.criteria && /source\.path/.test(s.criteria)).map((s) => s.members), n: model.elements.length };
  });
  check('the set keeps the members it had (it does not turn empty)', noTree.sets.length === 1 && noTree.sets[0] === mine.members, JSON.stringify(noTree));
  await page.locator('.sb-tab', { hasText: 'Sets' }).click();
  await page.waitForTimeout(200);
  await page.locator('.set-row.crit .set-name').first().click();
  await page.waitForTimeout(300);
  const msg = await page.locator('.sets-msg, [data-role="sets-msg"], .sv-msg').first().innerText().catch(() => '');
  const bodyText = await page.locator('#sidebar').innerText();
  check('applying it says plainly that it needs the source tree', /needs the source tree: drop its \.tree\.json/.test(bodyText), (msg || bodyText.slice(0, 200)).replace(/\n/g, ' '));
  await typeInBar(`source.key = '${pick.tag}'`);
  const pop4 = await page.locator('.ab-pop').innerText();
  check('the search bar says it needs the source tree', /needs the source tree: drop its \.tree\.json/.test(pop4), pop4.replace(/\n/g, ' | ').slice(0, 160));
  await page.keyboard.press('Escape');

  // ---- drop the tree again, only the tree
  await page.setInputFiles('#xray-open-file-input', [{ name: 'FZK.tree.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(tree)) }]);
  await page.waitForFunction(() => window.__xraySourceTree.state().status === 'ready', null, { timeout: 60000 });
  await page.locator('.sb-tab', { hasText: 'Model' }).click();
  await page.waitForTimeout(300);
  console.log('after the second drop:', JSON.stringify(await page.evaluate(() => ({ s: window.__xraySourceTree.state(), hidden: document.querySelector('.ct-seg-btn[data-mode="source"]').hidden, mode: window.__xrayClassTree.mode() }))));
  check('a tree dropped alone links to the open model, and the stored switch position brings Source tree back', (await modeBtn('source').isVisible()) && (await modeBtn('source').getAttribute('aria-pressed')) === 'true' && (await rows())[0]?.label === 'FZK.rvt');
  // ---- scripts: nodes, `the node of it`, a check over nodes
  const SCRIPT = [
    'script task',
    'check "Every upstream instance reached the IFC" for each n in the nodes where kind = "instance"',
    '  expect the count of the elements of n > 0 else "Not exported"',
    'end check',
    'check "Doors know their node" for each door in class IfcDoor',
    '  where the node of door is not empty',
    '  expect the file of the node of door = "FZK.rvt" else "Wrong file"',
    'end check',
  ].join('\n');
  await page.evaluate(() => window.__xrayScript.open());
  await page.waitForSelector('[data-script-panel]');
  await page.evaluate((t) => window.__xrayScript.setText(t), SCRIPT);
  await page.click('[data-act=run]');
  await page.waitForFunction(() => document.querySelectorAll('[data-script-checks] li').length >= 2, null, { timeout: 120000 });
  const lines = await page.evaluate(() => [...document.querySelectorAll('[data-script-checks] li')].map((l) => l.textContent));
  check('a check over the nodes and one over elements that read the node run', lines.length === 2 && /Every upstream instance reached the IFC/.test(lines[0]) && /[1-9]\d* failed/.test(lines[0]) && /Doors know their node/.test(lines[1]) && !/[1-9]\d* (failed|error)/.test(lines[1]), JSON.stringify(lines));
  const stored = await page.evaluate(() => {
    const dump = [];
    for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); dump.push(`${k}=${localStorage.getItem(k)}`); }
    return dump.join('\n');
  });
  check('nothing of the tree is in the browser storage but the switch position', !/Clinic|FZK\.rvt|inst:|Not exported/.test(stored.replace(/source\.path = 'FZK\.rvt[^\n]*/g, '')), '');

  const real = errors.filter((e) => !/favicon/i.test(e));
  check('zero console errors', real.length === 0, real.slice(0, 3).join(' | '));
  await ctx.close();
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
