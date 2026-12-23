// Smoke test of the overhead view of the issues on /?model=process-plant with the sample punch list:
//   - the sample list is imported (dialog flow); the "Plan & split" tool of the left strip opens the overhead view, the palette action and the operator exist;
//   - the plan shows one numbered pin per pinned issue, coloured like the legend; pan and wheel zoom change the view;
//   - the filter checkbox: on follows the Issues filter (here Type = Punch), off shows every issue in the region;
//   - a level region and a dragged rectangle narrow the pins; the rectangle and the status say how many;
//   - Export SVG and Export HTML (real downloads) are parsed in the browser: the SVG is XML, the HTML has a table, the counts are the
//     counts of the list; opened in a page, hovering a row marks its pin, clicking a pin scrolls to its row, a heading sorts;
//   - the exported page's properties panel and layout bar (bench/htmlPanelChecks.mjs): a pin opens the panel with the right number, groups collapse, the
//     divider drags, the layout is kept over a reload and works without storage, the phone gets a bottom sheet; the panel data has no person;
//   - Nearby of the exported page with no GPS (bench/htmlPanelChecks.mjs htmlNearbyChecks): What's nearby, the 5 nearest in order, a row flips and the anchor stays, Re-centre here;
//   - the phone layout: buttons reachable, no sideways scroll, a pinch zooms; fails on any console error.
// Screenshots: $OVERHEAD_SHOTS (default bench/): overhead-desktop.png, overhead-region.png, overhead-html.png, overhead-html-sorted.png, overhead-phone.png.
// Usage: SMOKE_PORT=5932 node bench/smoke-issue-overhead.mjs
import { spawn, spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { gear, planTool } from './overheadGear.mjs';
import { htmlNearbyChecks, htmlPanelChecks, viewerNearbyChecks } from './htmlPanelChecks.mjs';
import { blockOf } from './pageData.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5932);
const shots = process.env.OVERHEAD_SHOTS ?? here;
mkdirSync(shots, { recursive: true });
const dl = mkdtempSync(join(tmpdir(), 'xray-overhead-smoke-'));

function loadPlaywright() {
  const candidates = [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright', 'playwright'].filter(Boolean);
  for (const c of candidates) {
    try { return createRequire(import.meta.url)(c); } catch { /* next */ }
  }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium } = loadPlaywright();

const vite = spawn(resolve(root, 'node_modules/.bin/vite'), ['--config', 'bench/vite.smoke.config.mjs', '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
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

let failed = false;
function check(name, ok, detail = '') {
  if (!ok) failed = true;
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`);
}
const menuAct = async (page, which, act) => { await page.click(`:is(#issues-panel, #issue-detail-panel) [data-act=fi-menu-${which}]`); await page.waitForSelector(`.xm-menu [data-act=${act}]:not([disabled])`); await page.click(`.xm-menu [data-act=${act}]`); };

const errors = [];
let browser;
try {
  await waitForServer();
  browser = await chromium.launch({ args: ['--disable-gpu'] });
  const ctx = await browser.newContext({ viewport: { width: 1500, height: 860 }, acceptDownloads: true });
  const page = await ctx.newPage();
  page.setDefaultTimeout(Number(process.env.SMOKE_TIMEOUT ?? 120000));
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));

  await page.goto(`http://127.0.0.1:${port}/?model=process-plant`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
  const err = await page.evaluate('window.__xrayError');
  if (err) throw new Error(`startup failed: ${err}`);

  // ---- the sample punch list
  await page.evaluate(() => window.__xrayIssues.open('issues'));
  await page.waitForSelector(':is(#issues-panel, #issue-detail-panel) [data-field-bar]');
  const csv = await page.evaluate(async () => (await fetch('/samples/process-plant-punch.csv')).text());
  const imp = page.evaluate((text) => window.__xrayField.importFile({ name: 'process-plant-punch.csv', text }), csv);
  await page.waitForSelector('[data-field-import] [data-import=mapping]');
  await page.evaluate(() => document.querySelector('[data-field-import] [data-act=import-scan]').click());
  await page.waitForSelector('[data-field-import] [data-candidate]', { timeout: 120000 });
  await page.evaluate(() => document.querySelector('[data-field-import] [data-act=import-go]').click());
  const report = await imp;
  check('the sample punch list is imported', report?.counts?.created >= 55, JSON.stringify(report?.counts?.created));
  await page.evaluate(() => window.__xrayField.colour('type'));
  const pinned = await page.evaluate(() => window.__xrayField.state.compute().all.filter((t) => t.pin).length);
  check('most issues have a pin', pinned >= 55, String(pinned));

  // ---- open from the ⋯ menu; the palette action and the operator exist
  const hasAction = await page.evaluate(() => !!window.__xray?.app && true);
  check('the app is up', hasAction);
  await planTool(page, 'plan-only');
  await page.waitForSelector('[data-overhead] [data-overhead-map] .xo-pin', { state: 'attached' });
  check('the Plan & split tool opens the overhead view', true);
  const ops = await page.evaluate(() => (window.__xrayOps?.registry?.list?.({ surface: 'palette' }) ?? []).map((o) => o.id));
  check('issues.overhead is a palette operator', ops.length === 0 || ops.includes('issues.overhead'), ops.length ? 'listed' : 'registry not exposed');

  const pinCount = () => page.evaluate(() => document.querySelectorAll('[data-overhead-map] .xo-pin').length);
  const status = () => page.textContent('[data-overhead-status]');
  const all = await pinCount();
  check('one numbered pin per pinned issue', all === pinned, `${all} of ${pinned}`);
  const colours = await page.evaluate(() => [...new Set([...document.querySelectorAll('[data-overhead-map] .xo-pin circle:not([style])')].map((c) => c.getAttribute('fill')))].length);
  const legend = await page.evaluate(() => document.querySelectorAll('[data-overhead-legend] span').length);
  check('the pins are coloured by type with a legend', colours === 4 && legend === 4, `${colours} colours, ${legend} legend rows`);
  check('the status line says what is shown', /Whole model: \d+ issues?\./.test((await status()) ?? ''), await status());

  // ---- pan and wheel zoom
  const vbOf = () => page.evaluate(() => document.querySelector('[data-overhead-map] svg.xo-svg').getAttribute('viewBox').split(' ').map(Number));
  const map = await page.locator('[data-overhead-map]').boundingBox();
  const v0 = await vbOf();
  await page.mouse.move(map.x + map.width / 2, map.y + map.height / 2);
  await page.mouse.wheel(0, -400);
  const v1 = await vbOf();
  check('the wheel zooms in', v1[2] < v0[2] * 0.9, `${v0[2].toFixed(1)} -> ${v1[2].toFixed(1)}`);
  await page.mouse.down();
  await page.mouse.move(map.x + map.width / 2 + 80, map.y + map.height / 2 + 40, { steps: 4 });
  await page.mouse.up();
  const v2 = await vbOf();
  check('a drag pans', Math.abs(v2[0] - v1[0]) > 0.5, `${v1[0].toFixed(1)} -> ${v2[0].toFixed(1)}`);
  await page.click('[data-act=overhead-fit]');

  // ---- the filter checkbox
  await page.evaluate(() => window.__xrayField.setFilter({}, "type = 'Punch'"));
  await page.waitForFunction(() => document.querySelectorAll('[data-overhead-map] .xo-pin').length < 58, null, { timeout: 5000 }).catch(() => undefined);
  const punchPins = await page.evaluate(() => window.__xrayField.pinsShown().length);
  const onCount = await pinCount();
  check('filter on: the pins follow the Issues filter', onCount === punchPins && punchPins < pinned && punchPins > 0, `${onCount} of ${punchPins}`);
  await gear(page);
  await page.uncheck('[data-field=overhead-filter]');
  await page.waitForFunction((n) => document.querySelectorAll('[data-overhead-map] .xo-pin').length === n, pinned);
  check('filter off: every issue in the region', (await pinCount()) === pinned);
  await gear(page);
  await page.check('[data-field=overhead-filter]');
  await page.evaluate(() => window.__xrayField.clearFilter());
  await page.waitForFunction((n) => document.querySelectorAll('[data-overhead-map] .xo-pin').length === n, pinned);

  // ---- a level, then a dragged rectangle
  const levels = await page.evaluate(() => [...document.querySelectorAll('[data-field=overhead-region] optgroup[label=Levels] option')].map((o) => o.value));
  check('the region list has the levels, units and the section box', levels.length >= 1 && (await page.evaluate(() => [...document.querySelectorAll('[data-field=overhead-region] option')].some((o) => o.value === 'box'))), levels.join(' | '));
  const perLevel = await page.evaluate((ls) => ls.map((l) => {
    const name = l.slice(6);
    return [l, window.__xrayField.state.compute().all.filter((t) => t.pin && t.field?.level?.name === name).length];
  }), levels);
  const biggest = perLevel.sort((a, b) => b[1] - a[1])[0];
  if (biggest && biggest[1] > 0) {
    await page.selectOption('[data-field=overhead-region]', biggest[0]);
    await page.waitForFunction((n) => document.querySelectorAll('[data-overhead-map] .xo-pin').length === n, biggest[1], { timeout: 5000 }).catch(() => undefined);
    check(`level region: the pins of ${biggest[0]}`, (await pinCount()) === biggest[1], `${await pinCount()} of ${biggest[1]}`);
  }
  await page.selectOption('[data-field=overhead-region]', 'model');
  await page.waitForFunction((n) => document.querySelectorAll('[data-overhead-map] .xo-pin').length === n, pinned);
  await page.waitForTimeout(200);
  await gear(page);
  await page.click('[data-act=overhead-area]');
  const box = await page.locator('[data-overhead-map]').boundingBox();
  const a = await page.evaluate(() => { const d = window.__xrayField.overhead.view.data(); return { n: d.pins.length }; });
  // a rectangle around the pins in the left-middle third of the map
  const x0 = box.x + box.width * 0.18;
  const x1 = box.x + box.width * 0.62;
  const y0 = box.y + box.height * 0.25;
  const y1 = box.y + box.height * 0.75;
  await page.mouse.move(x0, y0);
  await page.mouse.down();
  await page.mouse.move(x1, y1, { steps: 8 });
  await page.mouse.up();
  await page.waitForFunction(() => !!window.__xrayField.overhead.view.state.rect);
  const sel = await page.evaluate(() => {
    const v = window.__xrayField.overhead.view;
    const d = v.exportData();
    const [rx0, ry0, rx1, ry1] = v.state.rect;
    const inside = v.data().pins.filter((p) => p.x >= rx0 && p.x <= rx1 && p.y >= ry0 && p.y <= ry1).length;
    return { rect: v.state.rect, inRect: d.pins.length, byGeometry: inside, shown: document.querySelectorAll('[data-overhead-map] .xo-pin.in').length };
  });
  check('a dragged rectangle selects the pins inside it', sel.inRect === sel.byGeometry && sel.inRect > 0 && sel.inRect < a.n && sel.shown === sel.inRect, JSON.stringify({ ...sel, rect: undefined, total: a.n }));
  check('the status names the area', /\(area\): \d+ issues?/.test((await status()) ?? ''), await status());
  await page.screenshot({ path: join(shots, 'overhead-desktop.png') });

  // ---- exports (real downloads)
  const dlOf = async (act) => {
    await gear(page);
    const [d] = await Promise.all([page.waitForEvent('download'), page.click(`[data-act=${act}]`)]);
    const path = join(dl, d.suggestedFilename());
    await d.saveAs(path);
    return { name: d.suggestedFilename(), text: readFileSync(path, 'utf8') };
  };
  const svgFile = await dlOf('overhead-svg');
  const htmlFile = await dlOf('overhead-html');
  check('the file names are <model>-issues-<region>', /^process-plant-issues-model-area\.svg$/.test(svgFile.name) && /^process-plant-issues-model-area\.html$/.test(htmlFile.name), `${svgFile.name}, ${htmlFile.name}`);
  // the subset fields of the gear: a where query writes one filtered file; Split by writes a zip
  await gear(page);
  await page.fill('[data-field=overhead-where]', "Type = 'Punch'");
  const [wd] = await Promise.all([page.waitForEvent('download', { timeout: 120000 }), page.click('[data-act=overhead-html]')]);
  check('the where field exports the subset through the operator', /\.html$/.test(wd.suggestedFilename()), wd.suggestedFilename());
  await page.selectOption('[data-field=overhead-splitby]', 'type');
  const [zd] = await Promise.all([page.waitForEvent('download', { timeout: 120000 }), page.click('[data-act=overhead-html]')]);
  check('Split by writes one zip with an index', /\.zip$/.test(zd.suggestedFilename()), zd.suggestedFilename());
  await page.fill('[data-field=overhead-where]', '');
  await page.selectOption('[data-field=overhead-splitby]', '');
  const parsed = await page.evaluate(([svg, html]) => {
    const s = new DOMParser().parseFromString(svg, 'image/svg+xml');
    const h = new DOMParser().parseFromString(html, 'text/html');
    return {
      svgError: !!s.querySelector('parsererror'),
      svgPins: s.querySelectorAll('.xo-pin').length,
      htmlPins: h.querySelectorAll('svg .xo-pin').length,
      rows: h.querySelectorAll('#xo-table tbody tr').length,
      external: /https?:/.test(html.replace(/xmlns="[^"]*"/g, '').replace(/https?:\/\/www\.w3\.org\/\d+\/\w+/g, '')) || [...h.querySelectorAll('[src],[href]')].some((e) => !/^(data:|#)/.test(e.getAttribute('src') ?? e.getAttribute('href') ?? '')) || /url\((?!['"]?(data:|#))/.test(html) || /href=|src=|url\(/.test(svg),
      scripts: h.querySelectorAll('script[src]').length,
      why: [/https?:/.test(html.replace(/xmlns="[^"]*"/g, '').replace(/https?:\/\/www\.w3\.org\/\d+\/\w+/g, '')) && html.match(/.{30}https?:.{30}/)?.[0], /url\((?!['"]?(data:|#))/.test(html) && html.match(/.{30}url\(.{30}/)?.[0], /href=|src=|url\(/.test(svg) && svg.match(/.{30}(href=|src=|url\().{30}/)?.[0]],
    };
  }, [svgFile.text, htmlFile.text]);
  check('the SVG is XML and the HTML parses', !parsed.svgError && parsed.rows > 0);
  check('both exports hold exactly the pins of the area', parsed.svgPins === sel.inRect && parsed.htmlPins === sel.inRect && parsed.rows === sel.inRect, JSON.stringify(parsed));
  check('nothing external in the files', !parsed.external && parsed.scripts === 0, JSON.stringify(parsed.why));
  check('the title block says model, region, filter, date and counts', ['process-plant', 'No filter', new Date().toISOString().slice(0, 4), 'Pins by Type'].every((t) => svgFile.text.includes(t)) && /area -?\d+(\.\d)?, -?\d+(\.\d)? to /.test(svgFile.text));
  // the HTML may carry the 3D area picture (a data: image); the page itself stays small and the pictures have their own budget
  const htmlBare = htmlFile.text.replace(/data:image\/[a-z]+;base64,[A-Za-z0-9+/=]+/g, '');
  check('export sizes', svgFile.text.length < 400000 && htmlBare.length < 400000 && htmlFile.text.length - htmlBare.length < 1600000, `svg ${(svgFile.text.length / 1024).toFixed(0)} KB, html ${(htmlFile.text.length / 1024).toFixed(0)} KB (pictures ${((htmlFile.text.length - htmlBare.length) / 1024).toFixed(0)} KB)`);

  // whole-model exports for the sizes and the full count
  const full = await page.evaluate(async () => {
    const v = window.__xrayField.overhead.view;
    v.setRect(null);
    const svg = await v.exportFile('svg', false);
    const html = await v.exportFile('html', false);
    return { pins: v.exportData().pins.length, rows: (html.text.match(/<tr id="xo-r/g) ?? []).length, svgKB: Math.round(svg.text.length / 1024), htmlKB: Math.round(html.text.length / 1024) };
  });
  check('whole model: the HTML rows are the pinned issues', full.rows === pinned && full.pins === pinned, `svg ${full.svgKB} KB, html ${full.htmlKB} KB`);
  // the export goes through the operator: the dialog's file input gives it the issues-state.json of an earlier export (`since`)
  check('the dialog has the file input for an earlier export, with a plain label', await page.evaluate(() => { const i = document.querySelector('[data-field=overhead-since]'); return !!i && i.type === 'file' && /Compare with an earlier export \(issues-state\.json\)/.test(i.closest('label')?.textContent ?? ''); }));
  const noSince = await page.evaluate(async () => (await window.__xrayField.overhead.view.exportFile('html', false)).text);
  check('without an earlier export the page has no marks', !/id="xo-newonly"/.test(noSince));
  await page.setInputFiles('[data-field=overhead-since]', { name: 'issues-state.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify({ format: 'xray-issues-state/1', made: '2026-01-01T00:00:00.000Z', model: 'x', issues: [] })) });
  await page.waitForFunction(() => window.__xrayField.overhead.view.since === 'issues-state.json');
  const withSince = await page.evaluate(async () => (await window.__xrayField.overhead.view.exportFile('html', false)).text);
  check('with it the page marks what is new since (the New and changed only box, a mark on every row)', /id="xo-newonly"/.test(withSince) && (withSince.match(/<tr id="xo-r\d+"[^>]*data-sn="n"/g) ?? []).length === pinned, `${(withSince.match(/data-sn="n"/g) ?? []).length} marked, ${pinned} pinned`);
  await page.setInputFiles('[data-field=overhead-since]', []);
  await page.waitForFunction(() => window.__xrayField.overhead.view.since === null);
  // dispatch from the dialog: the task input and the radius go to the operator; one task, the rest of the page is "if time" or left off
  const taskN = Number(/<tr id="xo-r(\d+)"/.exec(noSince)?.[1] ?? 0);
  const dlg = await page.evaluate(async (n) => {
    const set = (f, v) => { const i = document.querySelector(`[data-field=${f}]`); i.value = v; i.dispatchEvent(new Event('input', { bubbles: true })); };
    set('overhead-dispatch', String(n)); set('overhead-dispatch-radius', '15');
    const r = await window.__xrayField.overhead.view.exportFile('html', false);
    set('overhead-dispatch', '');
    const b = JSON.parse(/id="xray-issues"[^>]*>([\s\S]*?)<\/script>/.exec(r?.text ?? '')?.[1] ?? '{"issues":[]}');
    return { ok: !!r, tasks: b.issues.filter((i) => i.role === 'task').map((i) => i.n), opp: b.issues.filter((i) => i.role === 'opportunistic').length, all: b.issues.length, title: /Task #\d+/.test(r?.text ?? '') };
  }, taskN);
  check('dispatch from the dialog: the task input makes one task sheet, the others near it as if time', dlg.ok && dlg.tasks.length === 1 && dlg.tasks[0] === taskN && dlg.all === 1 + dlg.opp && dlg.all <= pinned && dlg.title, JSON.stringify({ ...dlg, pinned, taskN }));
  // the walking route and the time budget from the dialog
  const walkDlg = await page.evaluate(async (n) => {
    const set = (f, v) => { const i = document.querySelector(`[data-field=${f}]`); i.value = v; i.dispatchEvent(new Event('input', { bubbles: true })); };
    const run = async () => { const r = await window.__xrayField.overhead.view.exportFile('html', false); const text = r?.text ?? ''; return { text, b: JSON.parse(/id="xray-issues"[^>]*>([\s\S]*?)<\/script>/.exec(text)?.[1] ?? '{"issues":[],"page":{}}') }; };
    set('overhead-dispatch', String(n)); set('overhead-dispatch-radius', '40');
    const all = await run();
    set('overhead-dispatch-budget', '60');
    const short = await run();
    set('overhead-dispatch', ''); set('overhead-dispatch-budget', ''); set('overhead-dispatch-radius', '15');
    const opp = all.b.issues.filter((i) => i.role === 'opportunistic');
    return { order: all.b.page.dispatch?.order, opp: opp.length, steps: opp.every((i, k) => i.walkStep === k + 1), route: /class="xo-route"/.test(all.text), based: all.b.issues.every((i) => i.estimate?.basis === 'proforma' || i.estimate?.basis === 'issue'),
      budget: short.b.page.dispatch?.params?.timeBudget, total: short.b.page.dispatch?.time?.totalMinutes, beyond: short.b.issues.filter((i) => i.beyondBudget).length, cut: /class="xo-opp xo-cut"/.test(short.text) };
  }, taskN);
  check('dispatch from the dialog: a walking route with a step for each if-time issue, drawn on the plan, work times with their basis', walkDlg.order === 'walk' && walkDlg.opp > 1 && walkDlg.steps && walkDlg.route && walkDlg.based, JSON.stringify(walkDlg));
  check('dispatch from the dialog: a time budget leaves stops beyond it, after a cut line', walkDlg.budget === 60 && walkDlg.total <= 60 && walkDlg.beyond > 0 && walkDlg.cut, JSON.stringify(walkDlg));
  console.log(`INFO export sizes, whole model: svg ${full.svgKB} KB, html ${full.htmlKB} KB; area: svg ${(svgFile.text.length / 1024).toFixed(0)} KB, html ${(htmlFile.text.length / 1024).toFixed(0)} KB`);

  // ---- Nearby with no GPS: select a pin, What's nearby, flip, re-centre
  await page.evaluate(() => window.__xrayField.overhead.view.setRect(null));
  await viewerNearbyChecks({ page, check, label: 'overhead' });

  // ---- the exported HTML opened in a page
  const hp = await ctx.newPage();
  hp.on('pageerror', (e) => errors.push(`[exported page] ${e.message}`));
  await hp.setViewportSize({ width: 1300, height: 900 });
  await hp.setContent(htmlFile.text);
  await hp.screenshot({ path: join(shots, 'overhead-html.png'), fullPage: false });
  const firstRow = await hp.evaluate(() => document.querySelector('#xo-table tbody tr').getAttribute('data-n'));
  await hp.hover(`#xo-r${firstRow}`);
  check('hovering a row marks its pin', await hp.evaluate((n) => document.getElementById(`xo-p${n}`).classList.contains('hl'), firstRow));
  const lastN = await hp.evaluate(() => [...document.querySelectorAll('#xo-table tbody tr')].pop().getAttribute('data-n'));
  await hp.evaluate((n) => document.getElementById(`xo-p${n}`).dispatchEvent(new MouseEvent('click', { bubbles: true })), lastN);
  await hp.waitForTimeout(700);
  check('clicking a pin scrolls to and flashes its row', await hp.evaluate((n) => document.getElementById(`xo-r${n}`).classList.contains('flash'), lastN));
  const before = await hp.evaluate(() => [...document.querySelectorAll('#xo-table tbody tr')].map((r) => r.getAttribute('data-n')).join(','));
  await hp.click('#xo-table th:nth-child(2) button');
  await hp.click('#xo-table th:nth-child(2) button');
  const sorted = await hp.evaluate(() => [...document.querySelectorAll('#xo-table tbody tr')].map((r) => r.cells[1].textContent));
  const desc = sorted.every((v, i) => i === 0 || sorted[i - 1].localeCompare(v, undefined, { numeric: true, sensitivity: 'base' }) >= 0);
  check('a heading sorts the table', desc && before !== (await hp.evaluate(() => [...document.querySelectorAll('#xo-table tbody tr')].map((r) => r.getAttribute('data-n')).join(','))));
  await hp.screenshot({ path: join(shots, 'overhead-html-sorted.png'), fullPage: false });
  await hp.close();

  // ---- the exported page's properties panel and layout (file://): privacy of its data, then the browser checks shared with the split smoke
  const panelData = Object.fromEntries(blockOf(htmlFile.text).issues.map((i) => [i.n, i])); // the panel reads the public block
  const assignees = [...new Set(csv.trim().split('\n').slice(1).map((l) => l.split(',').pop().trim()).filter((v) => v.length > 4))];
  check('the export has the layout bar and a properties panel that starts closed', htmlFile.text.includes('id="xo-hd"') && htmlFile.text.includes('id="xo-pp"') && htmlFile.text.includes('data-panel="closed"'));
  check('the panel data holds exactly the pins of the file and no person (people opt-in is off)', Object.keys(panelData).length === parsed.rows && Object.values(panelData).every((d) => !('assignee' in d) && !('createdBy' in d) && !('modifiedBy' in d)) && !assignees.some((a) => htmlFile.text.includes(a)), `${Object.keys(panelData).length} issues; ${assignees.length} assignee values searched`);
  check('the panel data has descriptions, dates and property sets', Object.values(panelData).some((d) => d.description) && Object.values(panelData).some((d) => d.due) && Object.values(panelData).some((d) => d.properties?.length));
  await htmlPanelChecks({ browser, file: join(dl, htmlFile.name), check, errors, has3d: htmlFile.text.includes('id="xo-c-3d"'), shotsDir: shots, label: 'overhead page' });
  await htmlNearbyChecks({ browser, file: join(dl, htmlFile.name), check, errors, has3d: htmlFile.text.includes('id="xo-c-3d"'), shotsDir: shots, shot: 'overhead-nearby-page.png', label: 'overhead page' });

  // ---- the region screenshot: a level with units outlined
  if (biggest && biggest[1] > 0) await page.selectOption('[data-field=overhead-region]', biggest[0]);
  await gear(page);
  await page.check('[data-field=overhead-units]');
  const outlined = await page.waitForFunction(() => (window.__xrayField.overhead.view.data()?.outlines.length ?? 0) > 0, null, { timeout: 90000 }).then(() => true, () => false);
  check('Units draws the outlines of the partition units', outlined, await page.evaluate(() => JSON.stringify((window.__xrayField.overhead.view.data()?.outlines ?? []).slice(0, 3).map((o) => o.label))));
  await page.waitForTimeout(300);
  await page.screenshot({ path: join(shots, 'overhead-region.png') });
  await gear(page);
  await page.uncheck('[data-field=overhead-units]');
  await page.selectOption('[data-field=overhead-region]', 'model');
  // the operator in the viewer: the live filter and colouring, the file is a download
  const opRun = await page.evaluate(async () => {
    const { opRegistry } = await import('/src/ops/default.ts');
    const { viewerContext } = await import('/src/ops/viewerContext.ts');
    window.__xrayField.setFilter({}, "type = 'RFI'");
    const ctx = viewerContext(window.__xray.app, 'palette');
    const on = await opRegistry.run('issues.overhead', { region: 'model', filter: true, format: 'svg' }, { ...ctx, io: { read: ctx.io.read, write: async (n, d) => { window.__opFile = { n, d }; } } });
    const off = await opRegistry.run('issues.overhead', { region: 'model', filter: false, format: 'svg' }, { ...ctx, io: { read: ctx.io.read, write: async (n, d) => { window.__opFile2 = { n, d }; } } });
    window.__xrayField.clearFilter();
    return { on: on.ok ? on.value.issues : on.error, off: off.ok ? off.value.issues : off.error, file: window.__opFile?.n, rfi: window.__xrayField.state.compute().all.filter((t) => t.pin && t.topicType === 'RFI').length };
  });
  check('the operator in the viewer follows the filter', opRun.on === opRun.rfi && opRun.off > opRun.on && /issues-model\.svg$/.test(opRun.file ?? ''), JSON.stringify(opRun));
  // dispatch mode in the viewer: one task, the issues within 15 m on its level as "if time", nothing else; refused with near and when nothing matches
  const dsp = await page.evaluate(async () => {
    const { opRegistry } = await import('/src/ops/default.ts');
    const { viewerContext } = await import('/src/ops/viewerContext.ts');
    const ctx = viewerContext(window.__xray.app, 'palette');
    const files = {};
    const io = { read: ctx.io.read, write: async (n, d) => { files[n] = d; } };
    const one = await opRegistry.run('issues.overhead', { region: 'model', filter: false, format: 'svg', dispatch: 'ids:PP-005' }, { ...ctx, io });
    const wide = await opRegistry.run('issues.overhead', { region: 'model', filter: false, format: 'svg', dispatch: 'ids:PP-005', dispatchRadius: 500, dispatchLevels: 'all', fileName: 'wide' }, { ...ctx, io });
    const none = await opRegistry.run('issues.overhead', { region: 'model', filter: false, format: 'svg', dispatch: "Type = 'Nonexistent'" }, { ...ctx, io });
    const near = await opRegistry.run('issues.overhead', { region: 'model', filter: false, format: 'svg', dispatch: 'ids:PP-005', near: '#1', radius: 10 }, { ...ctx, io });
    const all = window.__xrayField.state.compute().all.filter((t) => t.pin).length;
    const svg = String(files[Object.keys(files).find((k) => !/wide/.test(k))] ?? '');
    return { one: one.ok ? one.value : one.error, wide: wide.ok ? wide.value.issues : wide.error, none: none.ok ? 'ok' : none.error.message, near: near.ok ? 'ok' : near.error.message, all, tasks: (svg.match(/class="xo-pin xo-task"/g) ?? []).length, opp: (svg.match(/class="xo-pin xo-opp"/g) ?? []).length, legend: /If time \d+/.test(svg) && /Task 1</.test(svg), title: /Task #\d+ \u2014 .+ \(and \d+ nearby if time\)/.test(svg) };
  });
  check('dispatch in the viewer: one task large, the issues near it as if-time pins, the rest left off', dsp.one.dispatch?.tasks === 1 && dsp.tasks === 1 && dsp.opp === dsp.one.dispatch.opportunistic && dsp.one.issues === 1 + dsp.opp && dsp.one.issues < dsp.all && dsp.legend && dsp.title, JSON.stringify({ ...dsp, one: dsp.one.dispatch }));
  check('dispatch: a wide radius on all levels takes every other pinned issue', dsp.wide === dsp.all, `${dsp.wide} of ${dsp.all}`);
  check('dispatch is refused when nothing matches and together with near', /no issue of the subset matches/.test(dsp.none) && /not with near/.test(dsp.near), `${dsp.none} | ${dsp.near}`);
  // the same through the command line: a sheet per task and an index with the counts
  const cliOut = mkdtempSync(join(tmpdir(), 'xray-dispatch-cli-'));
  const cli = spawnSync('node', [resolve(root, 'tools/xray.mjs'), 'run', 'issues.overhead', '--issues', resolve(root, 'public/samples/process-plant-punch.json'), '--param', 'format=html', '--param', 'dispatch=ids:PP-005,PP-009', '--param', 'splitBy=task', '--out', `${cliOut}/`, resolve(root, '../models/Process-Plant.ifc')], { encoding: 'utf8' });
  const sheet5 = cli.status === 0 ? readFileSync(join(cliOut, 'Process-Plant-task-5-solid.html'), 'utf8') : '';
  const block5 = sheet5 ? blockOf(sheet5) : null;
  const index5 = cli.status === 0 ? readFileSync(join(cliOut, 'index.html'), 'utf8') : '';
  check('dispatch from the command line: one sheet per task, roles in the data block, the index counts tasks and if-time issues',
    cli.status === 0 && block5?.issues.filter((i) => i.role === 'task').length === 1 && block5.issues.every((i) => i.role === 'task' || (i.distance <= 15 && i.nearTask === 5)) && /Distance<\/button>/.test(sheet5) && /<th class="n">Tasks<\/th><th class="n">If time<\/th>/.test(index5), cli.status === 0 ? `${block5?.issues.length} issues on the sheet of #5` : cli.stderr.slice(-300));
  // the sheet in a browser: the route is painted under the pins, the Walk column is there and the table sorts back into route order by it
  const rp = await ctx.newPage();
  rp.on('pageerror', (e) => errors.push(`[walk page] ${e.message}`));
  await rp.setViewportSize({ width: 1300, height: 900 });
  await rp.setContent(sheet5 || '<p></p>');
  const seen = await rp.evaluate(() => {
    const line = document.querySelector('.xo-route polyline[stroke-dasharray]');
    const box = line?.getBoundingClientRect();
    const th = [...document.querySelectorAll('#xo-table th button')];
    const rows = () => [...document.querySelectorAll('#xo-table tbody tr')].map((r) => r.getAttribute('data-n')).join(',');
    const before = rows();
    th.find((b) => b.textContent === 'Title')?.click();
    th.find((b) => b.textContent === 'Walk')?.click();
    return { drawn: !!box && box.width + box.height > 20, under: !!line && !!(line.compareDocumentPosition(document.querySelector('.xo-pins')) & Node.DOCUMENT_POSITION_FOLLOWING), back: before === rows(), stops: document.querySelectorAll('.xo-stop').length, walk: /about \d+ m walk/.test(document.body.textContent), times: /pro forma|issue estimate|\b\d+ min\b/.test(document.body.innerText) };
  });
  check('dispatch sheet in a browser: a dashed route under the pins, stops numbered, the walk in words and no work times, the Walk column restores the order', seen.drawn && seen.under && seen.back && seen.stops > 0 && seen.walk && !seen.times, JSON.stringify(seen));
  await rp.screenshot({ path: join(shots, 'overhead-walk.png'), fullPage: false });
  await rp.close();
  const refused = spawnSync('node', [resolve(root, 'tools/xray.mjs'), 'run', 'issues.overhead', '--issues', resolve(root, 'public/samples/process-plant-punch.json'), '--param', "dispatch=Type = 'Nonexistent'", '--out', join(cliOut, 'x.svg'), resolve(root, '../models/Process-Plant.ifc')], { encoding: 'utf8' });
  check('dispatch from the command line: a filter that matches nothing is refused with the reason', refused.status === 1 && /no issue of the subset matches/.test(refused.stderr), refused.stderr.slice(-160));
  await page.click('[data-act=overhead-close]');

  // ---- the phone
  const phone = await browser.newContext({ viewport: { width: 390, height: 800 }, hasTouch: true, isMobile: true, acceptDownloads: true });
  const pp = await phone.newPage();
  pp.setDefaultTimeout(120000);
  pp.on('console', (m) => { if (m.type() === 'error') errors.push(`[phone] ${m.text()}`); });
  pp.on('pageerror', (e) => errors.push(`[phone pageerror] ${e.message}`));
  await pp.goto(`http://127.0.0.1:${port}/?model=process-plant`);
  await pp.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
  await pp.evaluate(async (text) => {
    window.__xrayIssues.open('issues');
    const p = window.__xrayField.importFile({ name: 'process-plant-punch.csv', text });
    const wait = (sel) => new Promise((res) => { const t = setInterval(() => { if (document.querySelector(sel)) { clearInterval(t); res(); } }, 100); });
    await wait('[data-field-import] [data-import=mapping]');
    document.querySelector('[data-field-import] [data-act=import-scan]').click();
    await wait('[data-field-import] [data-candidate]');
    document.querySelector('[data-field-import] [data-act=import-go]').click();
    await p;
  }, csv);
  await pp.evaluate(() => { window.__xrayIssues.close?.(); return window.__xrayField.overhead.open({}); });
  await pp.waitForSelector('[data-overhead-map] .xo-pin', { state: 'attached' });
  await gear(pp);
  const lay = await pp.evaluate(() => {
    const inView = (sel) => { const e = document.querySelector(sel); if (!e) return false; const r = e.getBoundingClientRect(); return r.width > 0 && r.left >= 0 && r.right <= innerWidth + 1 && r.top >= 0 && r.bottom <= innerHeight; };
    return { svg: inView('[data-act=overhead-svg]'), html: inView('[data-act=overhead-html]'), close: inView('[data-act=overhead-close]'), region: inView('[data-field=overhead-region]'), scrollX: document.documentElement.scrollWidth > innerWidth + 1, map: document.querySelector('[data-overhead-map]').getBoundingClientRect().height };
  });
  check('phone: export and close buttons are reachable, no sideways scroll', lay.svg && lay.html && lay.close && lay.region && !lay.scrollX && lay.map > 300, JSON.stringify(lay));
  // a pinch: two pointers moving apart zoom in
  const pz = await pp.evaluate(() => {
    const map = document.querySelector('[data-overhead-map]');
    const r = map.getBoundingClientRect();
    const cx = r.left + r.width / 2;
    const cy = r.top + r.height / 2;
    const vb = () => document.querySelector('svg.xo-svg').getAttribute('viewBox').split(' ').map(Number);
    const w0 = vb()[2];
    const ev = (type, id, x, y) => map.dispatchEvent(new PointerEvent(type, { pointerId: id, pointerType: 'touch', clientX: x, clientY: y, bubbles: true, isPrimary: id === 1, button: 0 }));
    ev('pointerdown', 1, cx - 30, cy); ev('pointerdown', 2, cx + 30, cy);
    for (let i = 1; i <= 6; i++) { ev('pointermove', 1, cx - 30 - i * 15, cy); ev('pointermove', 2, cx + 30 + i * 15, cy); }
    ev('pointerup', 1, cx - 120, cy); ev('pointerup', 2, cx + 120, cy);
    const w1 = vb()[2];
    // then a one-finger drag pans
    const x0 = vb()[0];
    ev('pointerdown', 3, cx, cy); for (let i = 1; i <= 5; i++) ev('pointermove', 3, cx + i * 12, cy + i * 6); ev('pointerup', 3, cx + 60, cy + 30);
    return { w0, w1, panned: Math.abs(vb()[0] - x0) > 0.1 };
  });
  check('phone: pinch zooms and a drag pans', pz.w1 < pz.w0 * 0.6 && pz.panned, `${pz.w0.toFixed(0)} -> ${pz.w1.toFixed(0)}`);
  await pp.click('[data-act=overhead-fit]');
  await pp.screenshot({ path: join(shots, 'overhead-phone.png') });
  await phone.close();

  check('no console errors', errors.length === 0, errors.slice(0, 3).join(' | '));
} catch (e) {
  failed = true;
  console.log(`FAIL smoke: ${e instanceof Error ? e.stack : e}`);
} finally {
  await browser?.close();
  vite.kill();
}
process.exit(failed ? 1 : 0);
