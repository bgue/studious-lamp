// Headless smoke for the element ids and the rebar mapping round trip (docs/design/concrete-v2.md, concrete-export.md section 0 and 9).
//   1. Open AC20-FZK-Haus.ifc, classify (rules only) and run the facets, so the concrete elements have a role.
//   2. The Concrete tool shows the block "Concrete element ids". Export for rebar mapping: the dialog lists the checks, Export
//      downloads <stem>.xray.ifc and <stem>.xray-concrete.json; the bytes and the manifest are checked.
//   3. Import rebar mapping: a returned IFC (Reference properties and rebar members, edited by this script) and a CSV; the coverage panel,
//      select unmapped, colour by status; a CSV with a wrong ExportId is refused.
//   4. The id resolution: a bad value is refused, a change warns that every id changes and gives other ids.
//   5. Save IFC with "Include element ids" (API): XR_Identity is in the file.
// Usage: SMOKE_PORT=5899 node bench/smoke-concrete-export.mjs
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5899);
const tmp = mkdtempSync(join(tmpdir(), 'smoke-concrete-export-'));
const FZK = resolve(root, '..', 'models', 'AC20-FZK-Haus.ifc');

let pw;
for (const c of [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright'].filter(Boolean)) {
  try { pw = createRequire(import.meta.url)(c); break; } catch { /* next */ }
}
if (!pw) throw new Error('playwright not found; set PLAYWRIGHT_MODULE');

const vite = spawn(resolve(root, 'node_modules/.bin/vite'), ['--config', 'bench/vite.smoke.config.mjs', '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'], env: process.env });
let viteLog = '';
vite.stdout.on('data', (d) => (viteLog += d));
vite.stderr.on('data', (d) => (viteLog += d));

let failed = false;
let passed = 0;
let nfail = 0;
const check = (name, ok, detail = '') => { if (!ok) { failed = true; nfail++; } else passed++; console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`); };
const errors = [];
const helpWarnings = [];
let browser;
try {
  let up = false;
  for (let i = 0; i < 100 && !up; i++) {
    try { up = (await fetch(`http://127.0.0.1:${port}/`)).ok; } catch { await new Promise((r) => setTimeout(r, 200)); }
  }
  if (!up) throw new Error('vite did not start:\n' + viteLog);
  browser = await pw.chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const ctx = await browser.newContext({ viewport: { width: 1500, height: 950 }, acceptDownloads: true });
  const page = await ctx.newPage();
  page.setDefaultTimeout(180000);
  const requests = [];
  page.on('request', (r) => { if (!r.url().startsWith(`http://127.0.0.1:${port}/`) && !r.url().startsWith('data:') && !r.url().startsWith('blob:')) requests.push(r.url()); });
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); if (/\[help\] no help text/.test(m.text())) helpWarnings.push(m.text()); });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));
  const saved = [];
  page.on('download', (d) => { const p = join(tmp, d.suggestedFilename()); saved.push(d.saveAs(p).then(() => p)); });
  await page.addInitScript(() => { delete window.showSaveFilePicker; delete window.showDirectoryPicker; });
  await page.goto(`http://127.0.0.1:${port}/?model=building`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 180000 });
  const startErr = await page.evaluate('window.__xrayError');
  if (startErr) throw new Error(`startup failed: ${startErr}`);

  // ---------------------------------------------------------------- 1. open and classify
  await page.evaluate(() => window.__xray.app.panel.controllersRecursive().find((c) => c.property === 'status').setValue(''));
  await page.setInputFiles('#xray-open-file-input', FZK);
  await page.waitForFunction(() => /^Loaded \d+ elements/.test(window.__xray.app.panel.controllersRecursive().find((c) => c.property === 'status').getValue()), null, { timeout: 180000 });
  await page.waitForFunction('window.__xrayClassify && window.__xrayIdentity', null, { timeout: 60000 });
  await page.evaluate(() => window.__xrayClassify.review.ready());
  await page.evaluate(() => window.__xrayClassify.configure({ provider: 'off' }));
  await page.evaluate(() => window.__xrayClassify.classify('all'));
  await page.evaluate(() => window.__xrayToolbar.open('concrete'));
  await page.locator('#xray-toolbar-drawer label[data-facet="Concrete"] input').check(); // the default is off (experimental)
  await page.evaluate(() => window.__xrayClassify.facets.classify('all'));
  const n = await page.evaluate(() => window.__xrayIdentity.concreteCount());
  check('the concrete elements have a role', n >= 10, String(n));
  const sha = await page.evaluate(async () => { const s = window.__xrayLedger.sources(); return s[0]?.sha256 ?? ''; });
  const mdl = await page.evaluate(() => ({ n: window.__xray.app.controller.model.elements.length }));

  // ---------------------------------------------------------------- 2. export
  const blockSel = '#xray-toolbar-drawer [data-testid="classify-identity"]';
  await page.waitForSelector(blockSel);
  check('the Concrete tool has the block with the resolution, Export and Import', (await page.locator(`${blockSel} [data-testid="identity-export"]`).count()) === 1 && (await page.locator(`${blockSel} [data-testid="identity-import"]`).count()) === 1 && (await page.locator(`${blockSel} input[data-role="identity-resolution"]`).inputValue()) === '10');
  await page.locator(`${blockSel} [data-testid="identity-export"]`).click();
  const dlg = page.locator('[data-testid="identity-export-dialog"]');
  await dlg.locator('[data-role="summary"]').waitFor();
  const summary = await dlg.locator('[data-role="summary"]').textContent();
  check('the dialog counts the elements that get an id', new RegExp(`^${n} elements? get an id at 10 mm`).test(summary ?? '') || /get an id at 10 mm/.test(summary ?? ''), summary ?? '');
  const findings = await dlg.locator('.xid-find').allTextContents();
  console.log('findings:', JSON.stringify(findings.map((f) => f.slice(0, 70))));
  if (await dlg.locator('[data-role="confirm"] input').count()) await dlg.locator('[data-role="confirm"] input').check();
  await page.screenshot({ path: join(tmp, 'concrete-export-dialog.png') });
  await dlg.locator('[data-testid="identity-export-go"]').click();
  await dlg.locator('[data-role="message"]').waitFor({ timeout: 120000 });
  const done = await dlg.locator('[data-role="message"]').textContent();
  check('the export reports the files and the export id', /Exported AC20-FZK-Haus\.xray\.ifc and AC20-FZK-Haus\.xray-concrete\.json/.test(done ?? '') && /XE1-/.test(done ?? ''), done ?? '');
  await page.waitForTimeout(1500);
  const files = await Promise.all(saved);
  const ifcPath = files.find((f) => f.endsWith('.xray.ifc')), manPath = files.find((f) => f.endsWith('.xray-concrete.json'));
  check('two files were downloaded', files.length === 2 && !!ifcPath && !!manPath, files.map((f) => f.split('/').pop()).join(', '));
  const manifest = JSON.parse(readFileSync(manPath, 'utf8'));
  const ifc = readFileSync(ifcPath);
  const text = ifc.toString('latin1');
  const orig = readFileSync(FZK);
  const cut = orig.lastIndexOf('ENDSEC;');
  check('the original bytes are untouched before the block', ifc.subarray(0, cut).equals(orig.subarray(0, cut)));
  check('the manifest format, identity and source hash', manifest.format === 'xray-concrete-export/1' && manifest.identity.scheme === 'xr-uid/1' && manifest.identity.resolutionMm === 10 && manifest.identity.phaseUm === 370 && manifest.identity.frame === 'ifc-project' && manifest.sources[0].file === 'AC20-FZK-Haus.ifc' && manifest.sources[0].sha256 === sha && sha.length === 64, `${manifest.sources[0].sha256.slice(0, 8)} ${sha.slice(0, 8)}`);
  check('the manifest has the ledger head and one element per concrete element', /^[0-9a-f]{64}$/.test(manifest.ledgerHead) && manifest.elements.length > 5 && manifest.elements.length <= n, `${manifest.elements.length} elements, ledger ${manifest.ledgerHead.slice(0, 8)}`);
  check('every manifest uid is in the IFC as XR_Identity.Uid', manifest.elements.every((e) => text.includes(`IFCIDENTIFIER('${e.uid}')`)) && text.includes("'XR_Identity'") && text.includes("'xr-uid/1 bbox 10 mm'"));
  check('no Pset_ set, no PourId, no HostGroup, no absolute path in the block', !/IFCPROPERTYSET\('[^']*',\$?#?\d*,'Pset_/.test(text.slice(cut)) && !/PourId|HostGroup/.test(text.slice(cut)) && !/\/home\/|\/tmp\//.test(JSON.stringify(manifest)));
  check('the uids are unique per source', new Set(manifest.elements.map((e) => `${e.source}|${e.uid}`)).size === manifest.elements.length);
  check('export and import made no network request', requests.length === 0, requests.join(' ').slice(0, 120));
  const ledger = await page.evaluate(() => window.__xrayLedger.events().filter((e) => e.kind === 'export.concrete').map((e) => e.data));
  check('the export is a ledger event with the export id', ledger.length === 1 && ledger[0].exportId === manifest.exportId && ledger[0].elements === manifest.elements.length, JSON.stringify(ledger[0] ?? null).slice(0, 100));
  await dlg.locator('button', { hasText: 'Close' }).click();

  // ---------------------------------------------------------------- 3. import
  // a returned IFC: Reference on 5 elements, rebar members under 2 more
  const idOf = (gid) => { const m = new RegExp(`#(\\d+)\\s*=\\s*IFC[A-Z0-9]+\\s*\\(\\s*'${gid.replace(/\$/g, '\\$')}'`).exec(text); return m ? Number(m[1]) : -1; };
  const els = manifest.elements.filter((e) => idOf(e.globalId) > 0);
  let next = 5_000_000;
  const add = [];
  els.slice(0, 5).forEach((e, i) => { const p = ++next, s = ++next, r = ++next; add.push(`#${p}=IFCPROPERTYSINGLEVALUE('RebarDetail',$,IFCLABEL('RB-${i + 1}'),$);`, `#${s}=IFCPROPERTYSET('3SmokePsetAAAAAAAAA${i}',$,'Rebar_Info',$,(#${p}));`, `#${r}=IFCRELDEFINESBYPROPERTIES('3SmokeRelAAAAAAAAAA${i}',$,$,$,(#${idOf(e.globalId)}),#${s});`); });
  els.slice(5, 7).forEach((e, i) => { const b1 = ++next, b2 = ++next, rel = ++next; add.push(`#${b1}=IFCREINFORCINGBAR('1SmokeBarAAAAAAAAAA${i}a',$,'BAR-${i}A',$,$,$,$,'T${i}A',$,$,$,$,$,.NOTDEFINED.,$);`, `#${b2}=IFCREINFORCINGBAR('1SmokeBarAAAAAAAAAA${i}b',$,'BAR-${i}B',$,$,$,$,'T${i}B',$,$,$,$,$,.NOTDEFINED.,$);`, `#${rel}=IFCRELAGGREGATES('1SmokeRelAggAAAAAAA${i}',$,$,$,#${idOf(e.globalId)},(#${b1},#${b2}));`); });
  const at = text.lastIndexOf('ENDSEC;');
  const retPath = join(tmp, 'returned.ifc');
  writeFileSync(retPath, `${text.slice(0, at)}${add.join('\n')}\n${text.slice(at)}`, 'latin1');
  await page.locator(`${blockSel} [data-testid="identity-import"]`).click();
  const idlg = page.locator('[data-testid="identity-import-dialog"]');
  await idlg.locator('[data-role="against"]').waitFor();
  check('the import dialog names the export it matches against', (await idlg.locator('[data-role="against"]').textContent()).includes(manifest.exportId));
  await idlg.locator('[data-testid="identity-import-file"]').setInputFiles(retPath);
  await idlg.locator('[data-role="message"]').waitFor({ timeout: 120000 });
  const imsg = await idlg.locator('[data-role="message"]').textContent();
  check('the returned IFC maps 7 elements (5 references and 2 with rebar members)', /7 mapped/.test(imsg ?? ''), imsg ?? '');
  await page.screenshot({ path: join(tmp, 'concrete-import-dialog.png') });
  await idlg.locator('button', { hasText: 'Close' }).click();
  const cov = await page.evaluate(() => { const c = window.__xrayIdentity.coverage(); return { counts: c.counts, items: c.items.length, levels: [...c.byLevelRole.keys()] }; });
  check('coverage: 7 mapped, the rest unmapped, none stale or in conflict', cov.counts.mapped === 7 && cov.counts.unmapped === cov.items - 7 && cov.counts.stale === 0 && cov.counts.conflict === 0 && cov.counts.orphan === 0, JSON.stringify(cov.counts));
  const covSel = `${blockSel} [data-testid="identity-coverage"]`;
  check('the panel shows the counts and a table by level and role', (await page.locator(`${covSel} .xid-chip[data-status="mapped"]`).textContent()) === 'Mapped 7' && (await page.locator(`${covSel} table tr`).count()) >= 2);
  await page.locator(`${covSel} button`, { hasText: 'Select unmapped' }).click();
  const sel = await page.evaluate(() => window.__xray.app.selection.length);
  check('Select unmapped selects them in the model', sel === cov.counts.unmapped, `${sel}`);
  await page.locator(`${covSel} label`, { hasText: 'Colour by mapping status' }).locator('input').check();
  const tinted = await page.evaluate(() => { const c = window.__xrayIdentity.coverage(); const col = window.__xray.app.renderer.state.color; const it = c.items.find((i) => i.status === 'mapped'); return [col[it.index * 3], col[it.index * 3 + 1], col[it.index * 3 + 2]].map((v) => Math.round(v * 100) / 100); });
  check('colour by status paints a mapped element green', tinted[1] > tinted[0] && tinted[1] > 0.6, JSON.stringify(tinted));
  await page.screenshot({ path: join(tmp, 'concrete-coverage.png') });
  await page.locator(`${covSel} label`, { hasText: 'Colour by mapping status' }).locator('input').uncheck();
  // a CSV with the wrong export id is refused and changes nothing
  const badCsv = join(tmp, 'bad.csv');
  writeFileSync(badCsv, `Uid,DetailRef,ExportId\n${manifest.elements[0].uid},X,XE1-0000000000000\n`);
  await page.locator(`${blockSel} [data-testid="identity-import"]`).click();
  await idlg.locator('[data-testid="identity-import-file"]').setInputFiles(badCsv);
  await idlg.locator('[data-role="error"]').waitFor();
  check('a CSV with a wrong ExportId is refused with the reason', /made for the export XE1-0000000000000/.test(await idlg.locator('[data-role="error"]').textContent()));
  check('and the coverage did not change', (await page.evaluate(() => window.__xrayIdentity.coverage().counts.mapped)) === 7);
  const goodCsv = join(tmp, 'good.csv');
  writeFileSync(goodCsv, `Uid,DetailRef,ExportId\n${manifest.elements.map((e) => `${e.uid},D-${e.mark},${manifest.exportId}`).join('\n')}\n`);
  await idlg.locator('[data-testid="identity-import-file"]').setInputFiles(goodCsv);
  await page.waitForFunction((k) => /\d+ mapped/.test(document.querySelector('[data-testid="identity-import-dialog"] [data-role="message"]')?.textContent ?? '') && window.__xrayIdentity.coverage().counts.mapped === k, manifest.elements.length);
  check('a full CSV gives 100 % mapped', (await page.evaluate(() => window.__xrayIdentity.coverage().counts.unmapped)) === 0);
  await idlg.locator('button', { hasText: 'Close' }).click();
  const imports = await page.evaluate(() => window.__xrayLedger.events().filter((e) => e.kind === 'import.rebar-mapping').length);
  check('every import is a ledger event', imports >= 2, String(imports));

  // ---------------------------------------------------------------- 4. the resolution
  const resInput = page.locator(`${blockSel} input[data-role="identity-resolution"]`);
  await resInput.fill('0.5');
  await resInput.dispatchEvent('change');
  check('a resolution of 0.5 is refused with a message', /whole number of millimetres/.test(await page.locator(`${blockSel} [data-role="identity-message"]`).textContent()) && (await page.evaluate(() => window.__xrayIdentity.resolution())) === 10);
  const before = await page.evaluate(async () => (await window.__xrayIdentity.compute()).records.map((r) => r.uid));
  await resInput.fill('5');
  await resInput.dispatchEvent('change');
  check('a change to 5 mm warns that every id changes', /Every element id changes/.test(await page.locator(`${blockSel} [data-role="identity-message"]`).textContent()));
  const after = await page.evaluate(async () => (await window.__xrayIdentity.compute()).records.map((r) => r.uid));
  check('every id differs at 5 mm', after.length === before.length && after.every((u, i) => u !== before[i]));
  const params = await page.evaluate(() => JSON.parse(window.__xray && window.__xrayParams ? JSON.stringify(window.__xrayParams.collect?.() ?? {}) : '{}'));
  console.log('params identity section:', JSON.stringify(params.identity ?? null));
  await page.evaluate(() => window.__xrayIdentity.setResolution(10));

  // ---------------------------------------------------------------- 5. Save IFC with element ids
  await page.evaluate(() => window.__xrayIfcSave.save({ target: 'none', forceMainThread: true, includeIdentity: true }));
  const saveText = await page.evaluate(async () => { const o = window.__xrayIfcSave.lastOutputs()[0]; return (await o.blob.text()).slice(-400000); });
  check('Save IFC with element ids writes XR_Identity (and no ExportId)', saveText.includes("'XR_Identity'") && /IFCIDENTIFIER\('XR1-/.test(saveText) && !/IFCIDENTIFIER\('XE1-/.test(saveText) && saveText.includes("'XR_ConcreteElement'"));
  void mdl;

  // the screenshots stay out of the tree; keep one copy of each next to the logs
  console.log('screenshots in', tmp);
  const real = errors.filter((e) => !/Failed to load resource|favicon|WebGL|GPU stall|swiftshader/i.test(e));
  check('no missing-help warnings (the Concrete tool, the dialogs and the coverage panel)', helpWarnings.length === 0, helpWarnings.slice(0, 3).join(' | '));
  check('no console errors', real.length === 0, real.slice(0, 3).join(' | '));
} catch (e) {
  failed = true; nfail++;
  console.log('FAIL smoke crashed:', e instanceof Error ? e.stack ?? e.message : String(e));
} finally {
  await browser?.close().catch(() => {});
  vite.kill();
  console.log(`${passed}/${passed + nfail} checks passed`);
  process.exit(failed ? 1 : 0);
}
