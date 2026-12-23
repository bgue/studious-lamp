// Export sample field pages (Cutaway look, Interactive 3D on), one for each model named: fzk-haus (5 issues) and process-plant (12 of its punch list, on every level).
// Run from web/ (tools/release.sh does): SMOKE_PORT=5821 node tools/make-field-sample.mjs fzk-haus=<file> process-plant=<file>
// It starts the smoke dev server (bench/vite.smoke.config.mjs) on SMOKE_PORT and drives it with Playwright; the server is stopped at the end.
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import { resolve } from 'node:path';

const root = process.cwd();
const port = Number(process.env.SMOKE_PORT ?? 5821);
const MODELS = ['fzk-haus', 'process-plant'];
const PLANT_ISSUES = ['PP-001', 'PP-003', 'PP-006', 'PP-008', 'PP-017', 'PP-021', 'PP-023', 'PP-024', 'PP-048', 'PP-052', 'PP-058', 'PP-062'];
// the assignments: these are priority 1, so the page lists them as Do now and every other issue as If time
const PLANT_FIRST = ['PP-001', 'PP-048'];
const jobs = process.argv.slice(2).map((a) => { const i = a.indexOf('='); return { model: a.slice(0, i), out: a.slice(i + 1) }; });
if (!jobs.length || jobs.some((j) => !MODELS.includes(j.model) || !j.out)) { console.error(`make-field-sample: give <model>=<file.html> for each page; the models are ${MODELS.join(', ')}`); process.exit(1); }
const { chromium } = createRequire(resolve(root, 'package.json'))('playwright');
const vite = spawn(resolve(root, 'node_modules/.bin/vite'), ['--config', 'bench/vite.smoke.config.mjs', '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { cwd: root, stdio: 'ignore' });
try {
  for (let i = 0; i < 150; i++) { try { if ((await fetch(`http://127.0.0.1:${port}/`)).ok) break; } catch { /* retry */ } await new Promise((r) => setTimeout(r, 200)); }
  const browser = await chromium.launch({ args: ['--disable-gpu'] });
  const make = async ({ model, out }) => {
    const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 }, acceptDownloads: true });
    const page = await ctx.newPage(); page.setDefaultTimeout(180000);
    page.on('pageerror', (e) => console.log(model, 'PAGEERROR', e.message));
    await page.goto(`http://127.0.0.1:${port}/?model=${model}`);
    await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 180000 });
    await page.evaluate(async () => { for (let i = 0; i < 120; i++) { await window.__xrayMap.setManual({ lat: 49.10043, lon: 8.43654, rotation: 20 }, true); if (window.__xrayMap.georef()) return; await new Promise((r) => setTimeout(r, 250)); } });
    if (model === 'fzk-haus') await page.evaluate(() => {
      const m = window.__xray.app.controller.model;
      const pick = (re, frac) => { const els = m.elements.filter((e) => re.test(e.ifcClass)).sort((a, b) => a.bounds[2] - b.bounds[2]); return els[Math.min(els.length - 1, Math.floor(frac * els.length))]; };
      const specs = [
        [/IfcDoor/, 0.1, 'Door frame out of plumb', 'Punch', '1 - Immediate', 'Frame leans about 6 mm over its height. Check and re-fix before the lining goes on.'],
        [/IfcWindow/, 0.2, 'Window sill flashing missing', 'Punch', 'Normal', 'No flashing under the sill on the outside. Confirm the detail with the façade drawings.'],
        [/IfcWall/, 0.5, 'Opening for duct not on the drawings', 'RFI', 'Normal', 'An opening has been cut in this wall. Is it the ventilation duct route, and who approved it?'],
        [/IfcSlab/, 0.7, 'Slab edge damaged', 'Punch', 'Low', 'Chipped slab edge near the stair. Repair with mortar before the screed.'],
        [/IfcWindow/, 0.9, 'Roof window: confirm the fire rating', 'RFI', 'High', 'The schedule asks for EI30. Ask the supplier for the certificate.'],
      ];
      let k = 0;
      for (const [re, frac, title, type, priority, description] of specs) {
        const e = pick(re, frac); if (!e) continue; const b = e.bounds;
        const t = window.__xrayBcf.createTopic({ title, type, priority, description, status: 'Open', snapshot: false, viewpoint: false, pin: [(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2], pinElement: e.globalId });
        // a made-up system of record, so the page shows "Open in ..."
        const id = `H-${String(++k).padStart(3, '0')}`;
        t.field = { ...t.field, source: 'snag-list', externalId: id, links: [{ url: `https://snags.example.com/items/${id}`, label: 'Record in Sample snag list', kind: 'record', origin: 'import' }] };
      }
    });
    await page.evaluate(() => window.__xrayIssues.open('issues'));
    if (model === 'process-plant') {
      const report = page.evaluate(async ({ ids, first }) => {
        const list = await (await fetch('/samples/process-plant-punch.json')).json();
        // a made-up system of record, so the page shows "Open in ..." (record links are of format 2)
        delete list.$schema;
        list.format = 'xray-issue-import/2';
        list.source = { name: list.source.name, system: 'Sample punch system', recordUrl: 'https://punch.example.com/items/{externalId}' };
        list.issues = list.issues.filter((i) => ids.includes(i.externalId)).map((i) => (first.includes(i.externalId) ? { ...i, priority: '1 - Immediate' } : i));
        return window.__xrayField.importFile({ name: 'process-plant-punch.json', text: JSON.stringify(list) });
      }, { ids: PLANT_ISSUES, first: PLANT_FIRST });
      for (const act of ['import-scan', 'import-go']) {
        await page.waitForSelector(act === 'import-scan' ? '[data-field-import] [data-import=mapping]' : '[data-field-import] [data-candidate]');
        await page.evaluate((x) => document.querySelector(`[data-field-import] [data-act=${x}]`).click(), act);
      }
      const n = (await report)?.counts?.created;
      if (n !== PLANT_ISSUES.length) throw new Error(`process-plant: ${n} of ${PLANT_ISSUES.length} issues imported`);
    }
    await page.waitForSelector('.tr.k-issue');
    await page.click('[data-act=fi-export-field-btn]');
    await page.waitForSelector('[data-fx=dialog]');
    await page.selectOption('[data-fx=which]', 'filter');
    await page.evaluate(() => { document.querySelector('[data-fx=more]').open = true; });
    await page.locator('[data-fx=html-model3d]').check();
    await page.waitForTimeout(300);
    console.log(model, 'count line:', await page.textContent('[data-fx=count]'));
    const dl = page.waitForEvent('download', { timeout: 300000 });
    await page.click('[data-fx=export]');
    const d = await dl;
    await d.saveAs(out);
    console.log(model, 'saved', out, d.suggestedFilename());
    await ctx.close();
  };
  await Promise.all(jobs.map(make));
  await browser.close();
} finally {
  vite.kill();
}
