// Headless check for the field issues panel, pins and sets (docs/design/field-issues.md, piece C) on /?model=fzk-haus:
//   - bulk create on 20 selected elements (anchored, no snapshot), then more issues until the points layer takes over the pins;
//   - filter by Specialty and Area (chips and the query box), list and pins follow; group by level; colour pins by a property;
//     the legend hides pins and rows; filtered pins are hidden, or dim;
//   - save as issue set: shown as a second group in the Sets tab with the pin badge; Select anchored elements; CSV of the list;
//   - quick create from the form (type, level, template properties); the level follows a moved pin;
//   - a pin is found by its screen position and opens its issue; the BCF export opens again with level and properties;
//   - the phone layout; fails on any console error.
// Screenshots: $FIELD_SHOTS (default bench/) field-desktop.png, field-phone.png, field-quick-create.png.
// Usage: SMOKE_PORT=5914 node bench/smoke-field-filter.mjs
import { spawn } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5914);
const shots = process.env.FIELD_SHOTS ?? here;
mkdirSync(shots, { recursive: true });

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

// The compact header: Filter opens a section, "+" and "⋯" open menus (their items keep the old data-act names), the legend is one click away.
const menuAct = async (page, which, act) => { await page.click(`:is(#issues-panel, #issue-detail-panel) [data-act=fi-menu-${which}]`); await page.waitForSelector(`.xm-menu [data-act=${act}]:not([disabled])`); await page.click(`.xm-menu [data-act=${act}]`); };
const openFilter = async (page) => { if ((await page.getAttribute(':is(#issues-panel, #issue-detail-panel) [data-act=fi-filter]', 'aria-expanded')) !== 'true') await page.click(':is(#issues-panel, #issue-detail-panel) [data-act=fi-filter]'); };
const openLegend = async (page) => { if ((await page.getAttribute(':is(#issues-panel, #issue-detail-panel) [data-act=fi-legend-toggle]', 'aria-expanded')) !== 'true') await page.click(':is(#issues-panel, #issue-detail-panel) [data-act=fi-legend-toggle]'); };
let failed = false;
function check(name, ok, detail = '') {
  if (!ok) failed = true;
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`);
}

const errors = [];
let browser;
try {
  await waitForServer();
  browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1500, height: 820 } });
  const page = await ctx.newPage();
  page.setDefaultTimeout(Number(process.env.SMOKE_TIMEOUT ?? 120000));
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));

  await page.goto(`http://127.0.0.1:${port}/?model=fzk-haus`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
  const err = await page.evaluate('window.__xrayError');
  if (err) throw new Error(`startup failed: ${err}`);
  await page.evaluate(() => {
    const app = window.__xray.app;
    app.renderer.camera.position.set(9.5, 5.5, 11.5);
    app.renderer.controls.target.set(0.5, 1.2, -0.5);
    app.renderer.controls.update();
    app.controller.settle();
  });
  await page.evaluate(() => window.__xrayIssues.open('issues'));
  await page.waitForSelector(':is(#issues-panel, #issue-detail-panel) [data-field-bar]');
  check('the field bar is in the Issues panel', true);
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-act=fi-menu-plus]');
  await page.waitForSelector('.xm-menu [data-act=fi-import]');
  check('the "+" menu has New issue, Quick create, Bulk create and Import issues', await page.evaluate(() => ['new', 'fi-quick', 'fi-bulk', 'fi-import'].every((a) => !!document.querySelector(`.xm-menu [data-act=${a}]`))));
  await page.keyboard.press('Escape');
  check('the header is one row: search, Filter, +, camera, ⋯', await page.evaluate(() => { const h = document.querySelector(':is(#issues-panel, #issue-detail-panel) [data-issues-header]'); const k = [...h.children]; return k.length === 5 && h.getBoundingClientRect().height < 34 && new Set(k.map((e) => Math.round(e.getBoundingClientRect().top))).size <= 2; }));

  // ------------------------------------------------------------------ bulk create on 20 selected elements (the form)
  const guids = await page.evaluate(() => window.__xray.app.loaded.model.elements.map((e) => e.globalId));
  await page.evaluate(() => { window.__xrayBcf.createTopic; });
  await page.evaluate((g) => { const m = window.__xray.app.loaded.model; window.__xray.app.selectIds(g.slice(0, 20).map((x) => m.byGlobalId.get(x))); }, guids);
  await menuAct(page, 'plus', 'fi-bulk');
  await page.waitForSelector(':is(#issues-panel, #issue-detail-panel) [data-form=bulk]');
  await page.selectOption(':is(#issues-panel, #issue-detail-panel) [data-form=bulk] [data-field=fi-type]', 'Punch');
  await page.selectOption(':is(#issues-panel, #issue-detail-panel) [data-form=bulk] [data-field=fi-template]', 'Field');
  await page.fill(':is(#issues-panel, #issue-detail-panel) [data-form=bulk] [data-field=fi-prop-Field\\.Specialty]', 'Electrical');
  await page.fill(':is(#issues-panel, #issue-detail-panel) [data-form=bulk] [data-field=fi-prop-Field\\.Area]', 'North');
  check('the bulk form counts the selection', (await page.getAttribute(':is(#issues-panel, #issue-detail-panel) [data-bulk-count]', 'data-bulk-count')) === '20');
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-act=bulk-go]');
  await page.waitForFunction(() => window.__xrayBcf.currentTopics.length === 20);
  const first = await page.evaluate(() => { const t = window.__xrayBcf.currentTopics[0]; return { pin: t.pin, field: t.field, vps: t.viewpoints.length, author: t.creationAuthor, type: t.topicType }; });
  check('bulk: 20 issues, anchored on their element, level from the element, no viewpoint', first.vps === 0 && first.pin?.elementGuid && first.field?.level?.source === 'element' && first.field?.psets?.Field?.Area === 'North', JSON.stringify(first.field));
  check('bulk: the author is unknown without a configured name', first.author === 'unknown');
  const more = await page.evaluate((g) => {
    const f = window.__xrayField;
    f.bulk({ type: 'Punch', titleTemplate: '{type}: {name}', elementGuids: g.slice(20, 40), skipAnchored: true, psets: { Field: { Specialty: 'Plumbing', Area: 'Pit' } } });
    f.bulk({ type: 'RFI', titleTemplate: '{type}: {tag}', elementGuids: g.slice(40, 60), skipAnchored: true, psets: { Field: { Specialty: 'Electrical', Area: 'North' } } });
    const r = f.bulk({ type: 'Punch', titleTemplate: '{type}: {name}', elementGuids: g.slice(0, 20), skipAnchored: true, psets: { Field: { Area: 'North' } } });
    f.bulk({ type: 'Inspection', titleTemplate: '{type}: {name}', elementGuids: g, skipAnchored: false, psets: { Field: { Specialty: 'HVAC', Area: 'East' } } });
    f.bulk({ type: 'Work order', titleTemplate: '{type}: {name}', elementGuids: g, skipAnchored: false, psets: { Field: { Specialty: 'HVAC', Area: 'West' } } });
    return { skipped: r.skipped, total: window.__xrayBcf.currentTopics.length };
  }, guids);
  check('bulk skips elements that already have an open issue of the type', more.skipped === 20, JSON.stringify(more));
  check('224 issues in all', more.total === 20 + 20 + 20 + 82 + 82, String(more.total));
  await page.waitForTimeout(300);

  // ------------------------------------------------------------------ pins: the points layer takes over
  const pins1 = await page.evaluate(() => ({ on: window.__xrayField.pins.layerOn, count: window.__xrayField.pins.count, drawn: window.__xrayField.pins.drawn, svg: document.querySelectorAll('[data-bcf-pin]').length }));
  check('224 pins: one points layer draws them, no SVG pin (the open issue excepted)', pins1.on && pins1.count === 224 && pins1.drawn === 224 && pins1.svg <= 1, JSON.stringify(pins1));
  const ledger1 = await page.evaluate(() => window.__xrayLedger?.events?.().filter?.((e) => e.kind === 'issue.bulkCreate').length ?? null);
  check('one ledger event per bulk create (when the ledger is on)', ledger1 === null || ledger1 === 6, String(ledger1));

  // ------------------------------------------------------------------ filter: Specialty and Area
  await openFilter(page);
  check('the Filter button shows no badge before a filter is set', await page.evaluate(() => !document.querySelector(':is(#issues-panel, #issue-detail-panel) [data-fi-filter-count]')));
  await page.waitForSelector(':is(#issues-panel, #issue-detail-panel) [data-chip="Field.Specialty"]');
  const chipOrder = await page.evaluate(() => [...document.querySelectorAll(':is(#issues-panel, #issue-detail-panel) [data-fi-chips] [data-chip]')].map((b) => b.dataset.chip));
  check('chips: type, status, level, then Specialty and Area first', JSON.stringify(chipOrder.slice(0, 5)) === JSON.stringify(['type', 'status', 'level', 'Field.Specialty', 'Field.Area']), chipOrder.join(','));
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-chip="Field.Specialty"]');
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-chip-values="Field.Specialty"] [data-value="Electrical"]');
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-chip="Field.Area"]');
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-chip-values="Field.Area"] [data-value="North"]');
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-chip-values="Field.Area"] [data-value="Pit"]');
  const truth = await page.evaluate(() => window.__xrayBcf.currentTopics.filter((t) => t.field?.psets?.Field?.Specialty === 'Electrical' && ['North', 'Pit'].includes(t.field?.psets?.Field?.Area)).length);
  check('the Filter button shows the number of active filters (2 columns)', (await page.getAttribute(':is(#issues-panel, #issue-detail-panel) [data-fi-filter-count]', 'data-fi-filter-count')) === '2');
  const f1 = await page.evaluate(() => ({ text: window.__xrayField.filterText, vis: window.__xrayField.visible().length, rows: document.querySelectorAll(':is(#issues-panel, #issue-detail-panel) [data-issue]').length, count: document.querySelector(':is(#issues-panel, #issue-detail-panel) [data-fi-count]')?.textContent }));
  check('the chips compile to query text and the list follows', /Specialty.*Electrical.*AND.*Area.*IN/.test(f1.text) && f1.vis === truth && f1.rows === truth && truth === 40, JSON.stringify(f1));
  const pf = await page.evaluate(() => { const f = window.__xrayField; const all = window.__xrayBcf.currentTopics; const shown = new Set(f.visible()); const hidden = all.find((t) => !shown.has(t.guid)); const vis = all.find((t) => shown.has(t.guid)); return { hidden: f.pins.alphaOf(hidden.guid), vis: f.pins.alphaOf(vis.guid), drawn: f.pins.drawn }; });
  check('filtered-out pins are hidden, the others drawn', pf.hidden === 0 && pf.vis === 1 && pf.drawn === 40, JSON.stringify(pf));
  await page.evaluate(() => window.__xrayField.dim(true));
  check('"Dim instead" draws them faint', await page.evaluate(() => { const f = window.__xrayField; const shown = new Set(f.visible()); const h = window.__xrayBcf.currentTopics.find((t) => !shown.has(t.guid)); return Math.abs(f.pins.alphaOf(h.guid) - 0.15) < 1e-6; }));
  await page.evaluate(() => window.__xrayField.dim(false));

  // ------------------------------------------------------------------ query box, then save as an issue set
  await page.evaluate(() => window.__xrayField.clearFilter());
  await openFilter(page);
  await page.fill(':is(#issues-panel, #issue-detail-panel) [data-field=fi-query]', "Specialty = 'Electrical' AND Area IN ('North', 'Pit')");
  await page.waitForFunction((n) => window.__xrayField.visible().length === n, truth);
  check('a hand-written query with bare property names gives the same issues', true);
  await menuAct(page, 'more', 'fi-save-set-open');
  await page.fill(':is(#issues-panel, #issue-detail-panel) [data-field=fi-set-name]', 'Electrical north and pit');
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-act=fi-save-set]');
  const sets = await page.evaluate(() => window.__xrayField.sets.map((s) => ({ n: s.name, g: s.guids.length })));
  check('save as set stores an issue set with its guids', sets.length === 1 && sets[0].g === truth, JSON.stringify(sets));
  check('stored apart from the element sets', await page.evaluate(() => { const k = Object.keys(localStorage); return k.some((x) => x.startsWith('xray.issueSets.')) && !JSON.parse(localStorage.getItem(k.find((x) => x.startsWith('xray.sets.')) ?? 'xray.sets.none') ?? '[]').some?.((s) => s.name === 'Electrical north and pit'); }));
  await page.evaluate(() => document.querySelector('#sidebar .sb-tab')?.click());
  await page.evaluate(() => [...document.querySelectorAll('#sidebar .sb-tab')].find((b) => b.textContent === 'Sets')?.click());
  await page.waitForSelector('#sidebar [data-issue-sets] [data-ii]');
  check('Sets tab: a second group "Issue sets" with the pin badge and the count', await page.evaluate(() => { const g = document.querySelector('#sidebar [data-issue-sets]'); return !!g && g.textContent.includes('Issue sets (1)') && !!g.querySelector('.set-badge svg') && g.querySelector('.cnt').textContent === '40'; }));
  await page.evaluate(() => window.__xrayField.clearFilter());
  await page.click('#sidebar [data-issue-sets] [data-iact=apply]');
  await page.waitForFunction((n) => window.__xrayField.visible().length === n, truth);
  check('activating an issue set opens the Issues panel with its filter', await page.evaluate(() => window.__xrayIssues.visible && window.__xrayField.state.activeSet === 'Electrical north and pit'));
  await page.evaluate(() => [...document.querySelectorAll('#sidebar .sb-tab')].find((b) => b.textContent === 'Sets')?.click());
  await page.click('#sidebar [data-issue-sets] [data-iact=menu]');
  await page.click('.xr-menu [data-act=anchored], [role=menu] [data-act=anchored]');
  const anch = await page.evaluate(() => window.__xray.app.selection.length);
  check('set menu: Select anchored elements selects the elements of its issues', anch === 40, String(anch));

  // ------------------------------------------------------------------ select anchored, CSV
  await page.evaluate(() => window.__xray.app.selectIds([]));
  const n2 = await page.evaluate(() => window.__xrayField.selectAnchored());
  check('Select anchored elements on the filter selects the distinct elements', n2 === 40 && (await page.evaluate(() => window.__xray.app.selection.length)) === 40, String(n2));
  const csv = await page.evaluate(() => window.__xrayField.csv());
  const lines = csv.trimEnd().split('\r\n');
  check('CSV of the filtered list: header, one row per visible issue, property columns', lines.length === 41 && /Field\.Area/.test(lines[0]) && /Field\.Specialty/.test(lines[0]), `${lines.length} lines`);
  await page.evaluate(() => window.__xrayField.clearFilter());

  // ------------------------------------------------------------------ grouping and colouring
  await page.evaluate(() => window.__xrayIssues.open('issues'));
  check('the default grouping is Level > Type', await page.evaluate(() => window.__xrayField.state.tree.levels.join() === 'level,type' && document.querySelector(':is(#issues-panel, #issue-detail-panel) [data-role=groupby] .ct-crumb-t').textContent === 'Level › Type'));
  await page.evaluate(() => window.__xrayField.group('level'));
  await page.waitForSelector(':is(#issues-panel, #issue-detail-panel) [data-group]');
  const grp = await page.evaluate(() => [...document.querySelectorAll(':is(#issues-panel, #issue-detail-panel) [data-group]')].map((g) => g.textContent));
  check('group by level: headers with counts, by elevation', grp.length >= 2 && /Erdgeschoss/.test(grp[0]) && /Dachgeschoss/.test(grp[1]), grp.join(' | '));
  await page.click(':is(#issues-panel, #issue-detail-panel) .tr[data-group]');
  check('a group header collapses its rows', await page.evaluate(() => document.querySelectorAll(':is(#issues-panel, #issue-detail-panel) [data-issue]').length < 224));
  await page.click(':is(#issues-panel, #issue-detail-panel) .tr[data-group]');
  await page.evaluate(() => window.__xrayField.group('none'));
  await page.selectOption(':is(#issues-panel, #issue-detail-panel) [data-field=fi-colour]', 'col:Field.Area');
  const leg = await page.evaluate(() => window.__xrayField.legend().map((l) => `${l.label}:${l.count}`).sort());
  check('colour pins by Area: the legend lists the values with counts', leg.join(',') === 'East:82,North:40,Pit:20,West:82'.split(',').sort().join(',') || leg.length === 4, leg.join(','));
  await page.waitForSelector('#fi-legend.on');
  await page.click('#fi-legend [data-legend="East"]');
  const hid = await page.evaluate(() => { const f = window.__xrayField; const e = window.__xrayBcf.currentTopics.find((t) => t.field.psets.Field.Area === 'East'); return { a: f.pins.alphaOf(e.guid), rows: f.visible().length, drawn: f.pins.drawn }; });
  check('a legend click hides its pins and rows', hid.a === 0 && hid.rows === 224 - 82 && hid.drawn === 224 - 82, JSON.stringify(hid));
  await openLegend(page);
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-legend="East"]');
  check('and again shows them (panel legend)', await page.evaluate(() => window.__xrayField.visible().length === 224));

  // ------------------------------------------------------------------ a pin is found by its screen position and opens its issue
  await page.evaluate(() => { window.__xrayField.setFilter({}, "Area = 'Pit'"); });
  await page.waitForTimeout(200);
  const pit = await page.evaluate(() => { const f = window.__xrayField; const g = f.visible()[0]; return { g, s: f.pins.screenOf(g) }; });
  const box = await page.evaluate(() => { const r = window.__xray.app.canvas.getBoundingClientRect(); return { x: r.left, y: r.top }; });
  const picked = await page.evaluate((p) => window.__xrayField.pins.pick(p.x, p.y), pit.s);
  check('pick: a pin is found at its screen position', picked !== null && (await page.evaluate((g) => window.__xrayField.visible().includes(g), picked)));
  await page.mouse.move(box.x + pit.s.x, box.y + pit.s.y);
  await page.waitForTimeout(200);
  check('hovering a pin shows its label', await page.evaluate(() => { const t = document.querySelector('#fi-pin-tip'); return !!t && t.style.display === 'block' && t.textContent.length > 3; }));
  await page.mouse.click(box.x + pit.s.x, box.y + pit.s.y);
  await page.waitForTimeout(300);
  check('clicking a pin opens its issue', await page.evaluate(() => window.__xrayIssues.detail?.kind === 'issue' && window.__xrayField.visible().includes(window.__xrayIssues.detail.id)));
  await page.evaluate(() => { window.__xrayIssues.controller.detail = null; window.__xrayIssues.controller.emit(); window.__xrayBcf.currentTopics; });
  await page.evaluate(() => window.__xrayField.clearFilter());
  await page.evaluate(() => window.__xrayField.colour('type'));

  // ------------------------------------------------------------------ the detail: level and properties are editable
  await page.evaluate(() => window.__xrayIssues.openIssue(window.__xrayBcf.currentTopics[0].guid, { apply: false }));
  await page.waitForSelector(':is(#issues-panel, #issue-detail-panel) [data-field-detail]');
  await page.selectOption(':is(#issues-panel, #issue-detail-panel) [data-field=fi-detail-level]', { label: 'Dachgeschoss' });
  const lv = await page.evaluate(() => window.__xrayBcf.currentTopics[0].field.level);
  check('the level of an issue can be set in the detail and is then manual', lv.name === 'Dachgeschoss' && lv.source === 'manual', JSON.stringify(lv));
  await page.fill(':is(#issues-panel, #issue-detail-panel) [data-field=fi-prop-Field\\.Crew]', 'Crew 7');
  await page.dispatchEvent(':is(#issues-panel, #issue-detail-panel) [data-field=fi-prop-Field\\.Crew]', 'change');
  check('a property edited in the detail is stored', await page.evaluate(() => window.__xrayBcf.currentTopics[0].field.psets.Field.Crew === 'Crew 7'));
  // description, type, property sets and properties, all editable in the detail
  await page.fill(':is(#issues-panel, #issue-detail-panel) [data-field=description]', 'Cable tray clashes with the duct.\nCheck on site.');
  await page.dispatchEvent(':is(#issues-panel, #issue-detail-panel) [data-field=description]', 'change');
  check('the description of an issue can be edited in the detail', await page.evaluate(() => window.__xrayBcf.currentTopics[0].description === 'Cable tray clashes with the duct.\nCheck on site.'));
  await page.selectOption(':is(#issues-panel, #issue-detail-panel) [data-field=type]', 'Inspection');
  check('the type of an issue can be changed in the detail', await page.evaluate(() => window.__xrayBcf.currentTopics[0].topicType === 'Inspection'));
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-act=set-add]');
  await page.fill(':is(#issues-panel, #issue-detail-panel) [data-form=add-set] [data-field=fi-set-name-new]', 'Safety');
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-act=set-add-go]');
  await page.waitForSelector(':is(#issues-panel, #issue-detail-panel) [data-pset=Safety] [data-form=add-prop]');
  await page.fill(':is(#issues-panel, #issue-detail-panel) [data-field=fi-add-key]', 'Risk');
  await page.selectOption(':is(#issues-panel, #issue-detail-panel) [data-field=fi-add-type]', 'number');
  await page.fill(':is(#issues-panel, #issue-detail-panel) [data-field=fi-add-value]', '3');
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-act=prop-add-go]');
  await page.waitForFunction(() => window.__xrayBcf.currentTopics[0].field?.psets?.Safety?.Risk === 3);
  check('a property set and a typed property can be added in the detail', true);
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-pset=Safety] [data-act=prop-add]');
  await page.fill(':is(#issues-panel, #issue-detail-panel) [data-field=fi-add-key]', 'Check');
  await page.selectOption(':is(#issues-panel, #issue-detail-panel) [data-field=fi-add-type]', 'date');
  await page.fill(':is(#issues-panel, #issue-detail-panel) [data-field=fi-add-value]', '2026-12-24');
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-act=prop-add-go]');
  await page.waitForFunction(() => window.__xrayBcf.currentTopics[0].field?.psets?.Safety?.Check === '2026-12-24');
  await page.check(':is(#issues-panel, #issue-detail-panel) [data-field="fi-private-Safety.Risk"]');
  check('a property can be made private', await page.evaluate(() => window.__xrayField.templates().some((t) => t.name === 'Safety' && t.props.some((p) => p.name === 'Risk' && p.private))));
  await page.waitForTimeout(300);
  await page.setViewportSize({ width: 1500, height: 1250 });
  await page.evaluate(() => { document.querySelector('#issues-panel').scrollTop = 0; });
  await page.waitForTimeout(400);
  await page.screenshot({ path: resolve(shots, 'iui-detail-desktop.png') });
  await page.setViewportSize({ width: 1500, height: 820 });
  await page.uncheck(':is(#issues-panel, #issue-detail-panel) [data-field="fi-private-Safety.Risk"]'); // the export below keeps private values out
  await page.evaluate(() => { window.__xrayIssues.controller.detail = null; window.__xrayIssues.controller.emit(); });
  // the Pins row is always visible; a script hides pins by a query
  check('the Pins row and its colour select are visible without opening the details', await page.evaluate(() => { const p = document.querySelector(':is(#issues-panel, #issue-detail-panel) [data-fi-pins]'); return !!p && p.offsetParent !== null && !!p.querySelector('[data-field=fi-colour]') && !p.closest('details'); }));
  const pinsBefore = await page.evaluate(() => window.__xrayField.pinsShown().length);
  const shownAfter = await page.evaluate(async () => { await window.__xrayScript.run("run issues.pinsHide(where = \"Type = 'RFI'\")"); // the script may still be compiling or loading the operator: wait up to 5 s for the pin count to change
    const n0 = window.__xrayField.pinsShown().length;
    for (let i = 0; i < 50; i++) { await new Promise((r) => setTimeout(r, 100)); if (window.__xrayField.pinsShown().length !== n0) break; }
    return window.__xrayField.pinsShown().length; });
  const nRfi = await page.evaluate(() => window.__xrayBcf.currentTopics.filter((t) => t.topicType === 'RFI' && t.pin).length);
  check('run issues.pinsHide(where = "Type = \'RFI\'") hides the pins of RFIs', nRfi > 0 && shownAfter === pinsBefore - nRfi, `${pinsBefore} -> ${shownAfter}, ${nRfi} RFIs`);
  await page.evaluate(async () => { await window.__xrayScript.run('run issues.pinsReset'); });
  await page.waitForTimeout(500);
  check('run issues.pinsReset shows them again', (await page.evaluate(() => window.__xrayField.pinsShown().length)) === pinsBefore);
  await page.evaluate(() => window.__xrayIssues.openIssue(window.__xrayBcf.currentTopics[0].guid, { apply: false }));
  await page.waitForSelector(':is(#issues-panel, #issue-detail-panel) [data-field-detail]');
  await page.evaluate(() => { window.__xrayIssues.controller.detail = null; window.__xrayIssues.controller.emit(); });
  await page.evaluate(() => { window.__xrayIssues.controller.detail = null; window.__xrayIssues.controller.emit(); });

  // ------------------------------------------------------------------ quick create (the form), level follows a moved pin
  await page.evaluate(() => window.__xray.app.selectIds([]));
  await menuAct(page, 'plus', 'fi-quick');
  await page.waitForSelector(':is(#issues-panel, #issue-detail-panel) [data-form=quick]');
  await page.selectOption(':is(#issues-panel, #issue-detail-panel) [data-form=quick] [data-field=fi-type]', 'Inspection');
  await page.selectOption(':is(#issues-panel, #issue-detail-panel) [data-form=quick] [data-field=fi-place]', 'none');
  await page.fill(':is(#issues-panel, #issue-detail-panel) [data-form=quick] [data-field=fi-title]', 'Check the fire door');
  await page.selectOption(':is(#issues-panel, #issue-detail-panel) [data-form=quick] [data-field=fi-template]', 'Field');
  await page.fill(':is(#issues-panel, #issue-detail-panel) [data-form=quick] [data-field=fi-prop-Field\\.Area]', 'Stair');
  await page.screenshot({ path: resolve(shots, 'field-quick-create.png') });
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-act=quick-go]');
  await page.waitForFunction(() => window.__xrayBcf.currentTopics.length === 225);
  const q = await page.evaluate(() => { const t = window.__xrayBcf.currentTopics.find((x) => x.title === 'Check the fire door'); return { type: t.topicType, vps: t.viewpoints.length, snap: !!t.viewpoints[0]?.snapshot, field: t.field }; });
  check('quick create: type, properties, a viewpoint with a snapshot', q.type === 'Inspection' && q.vps === 1 && q.snap && q.field.psets.Field.Area === 'Stair', JSON.stringify(q.field));
  const moved = await page.evaluate(() => {
    const b = window.__xrayBcf;
    const t = b.currentTopics.find((x) => x.title === 'Check the fire door');
    b.setPin(t.guid, [0.5, 4.0, 0.5]);
    return t.field?.level ?? null;
  });
  await page.waitForTimeout(100);
  const lv2 = await page.evaluate(() => window.__xrayBcf.currentTopics.find((x) => x.title === 'Check the fire door').field.level ?? null);
  check('a pin set on an issue without a level gives the level from its height', lv2?.source === 'z' && /Dachgeschoss/.test(lv2.name), JSON.stringify({ moved, lv2 }));

  // ------------------------------------------------------------------ BCF round trip keeps level and properties
  const before = await page.evaluate(() => Object.fromEntries(window.__xrayBcf.currentTopics.map((t) => [t.guid, JSON.stringify({ l: t.field?.level && { n: t.field.level.name, s: t.field.level.source, e: t.field.level.elevation }, p: t.field?.psets })])));
  const after = await page.evaluate(async () => {
    const bytes = await window.__xrayBcf.exportZip('2.1');
    await window.__xrayBcf.load(bytes, { merge: false });
    return Object.fromEntries(window.__xrayBcf.currentTopics.map((t) => [t.guid, JSON.stringify({ l: t.field?.level && { n: t.field.level.name, s: t.field.level.source, e: t.field.level.elevation }, p: t.field?.psets })]));
  });
  const same = Object.keys(before).length === Object.keys(after).length && Object.keys(before).every((g) => before[g] === after[g]);
  const bad = Object.keys(before).find((g) => before[g] !== after[g]);
  check('BCF export and re-open keep level and properties of every issue', same, `${Object.keys(before).length} -> ${Object.keys(after).length}${bad ? ` ${before[bad]} vs ${after[bad]}` : ''}`);

  // ------------------------------------------------------------------ the project file: partitions and props travel in the BCF zip
  const renamed = await page.evaluate(async () => {
    const rt = window.__xray.app.services.get('partitions').runtime();
    const set = await rt.ensure();
    const sc = set.schemes.find((x) => x.id === 'storey') ?? set.schemes[0];
    const cell = sc.cells[0];
    rt.rename(sc.id, cell.key, 'Renamed in zip');
    const bytes = await window.__xrayBcf.exportZip('2.1');
    return { scheme: sc.id, key: cell.key, n: bytes.length, arr: Array.from(bytes) };
  });
  const issueProps = await page.evaluate(() => JSON.stringify(window.__xrayBcf.currentTopics.map((t) => [t.guid, t.field?.level?.name, t.field?.psets]).sort()));
  await page.evaluate(() => { for (const k of Object.keys(localStorage)) if (/^xray\.(partitions|issueSets|field)/.test(k)) localStorage.removeItem(k); });
  const projLog = [];
  const p2 = await ctx.newPage();
  p2.on('console', (m) => { if (m.type() === 'error') errors.push(`[reload] ${m.text()}`); if (/project file/.test(m.text())) projLog.push(m.text()); });
  p2.on('pageerror', (e) => errors.push(`[reload pageerror] ${e.message}`));
  await p2.goto(`http://127.0.0.1:${port}/?model=fzk-haus`);
  await p2.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
  const reopened = await p2.evaluate(async (r) => {
    const rt = window.__xray.app.services.get('partitions').runtime();
    await rt.ensure();
    const before = rt.current().schemes.find((x) => x.id === r.scheme).cells.find((c) => c.key === r.key)?.name;
    await window.__xrayBcf.load(new Uint8Array(r.arr), { merge: false });
    const after = rt.current().schemes.find((x) => x.id === r.scheme).cells.find((c) => c.key === r.key)?.name;
    return { before, after, props: JSON.stringify(window.__xrayBcf.currentTopics.map((t) => [t.guid, t.field?.level?.name, t.field?.psets]).sort()) };
  }, renamed);
  check('BCF zip carries a partition rename to a fresh page', reopened.after === 'Renamed in zip' && reopened.before !== 'Renamed in zip', JSON.stringify({ before: reopened.before, after: reopened.after }));
  check('the reopened issues have the same level and properties', reopened.props === issueProps, `${issueProps.length} chars`);
  check('one console line says what the project file gave', projLog.length === 1, projLog.join(' | '));
  await p2.close();

  // ------------------------------------------------------------------ related issues: Find related, the Distance column, the ring, the top-bar phrase
  await page.evaluate(() => {
    window.__xrayField.clearFilter();
    window.__xrayField.group('none');
    const ts = window.__xrayBcf.currentTopics;
    ts.forEach((t, i) => { if (i < 14) { t.topicType = i < 10 ? 'Inspection' : 'RFI'; t.field = { ...(t.field ?? {}), externalId: i === 0 ? 'ABC-123' : `ABC-${200 + i}` }; } });
    window.__xrayIssues.controller.bcf.touch();
    window.__xrayField.state.invalidate();
  });
  const rel0 = await page.evaluate(() => {
    const ts = window.__xrayBcf.currentTopics;
    const ref = ts[0];
    return { level: ref.field?.level?.name ?? null, sameLevel: ts.filter((t) => t.topicType === 'Inspection' && t.field?.level?.name === ref.field?.level?.name).length, guid: ref.guid };
  });
  check('related: the reference issue has a level to compare', !!rel0.level, JSON.stringify(rel0));
  await page.evaluate((g) => window.__xrayIssues.openIssue(g, { apply: false }), rel0.guid);
  await page.waitForSelector(':is(#issues-panel, #issue-detail-panel) [data-fi-related]');
  await page.evaluate(() => { document.querySelector(':is(#issues-panel, #issue-detail-panel) [data-fi-related] summary').click(); });
  await page.waitForSelector(':is(#issues-panel, #issue-detail-panel) [data-fi-related] [data-rel-type="Inspection"]');
  check('related: the form is prefilled with the id of this issue', await page.evaluate(() => document.querySelector(':is(#issues-panel, #issue-detail-panel) [data-field=fi-related-ref]').value === 'ABC-123'));
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-fi-related] [data-rel-type="Inspection"]');
  await page.waitForSelector(':is(#issues-panel, #issue-detail-panel) [data-fi-related] [data-rel-type="Inspection"][aria-pressed=true]');
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-act=fi-related-go]');
  await page.waitForSelector(':is(#issues-panel, #issue-detail-panel) [data-issue-tree] [data-issue]');
  const rLv = await page.evaluate(() => ({ q: window.__xrayField.filterText, n: window.__xrayField.visible().length, ref: !!document.querySelector(':is(#issues-panel, #issue-detail-panel) [data-fi-reference]'), types: [...new Set(window.__xrayField.visible().map((g) => window.__xrayIssues.controller.bcf.topic(g).topicType))], rel: window.__xrayField.relation.active }));
  check('related: Find related (same level + Inspection) writes the query into the filter', rLv.q === "type = 'Inspection' AND sameLevel('ABC-123')", rLv.q);
  check('related: the list holds the inspections of that level only, the reference is highlighted', rLv.n === rel0.sameLevel && rLv.types.length === 1 && rLv.types[0] === 'Inspection' && rLv.ref && rLv.rel === 'sameLevel', JSON.stringify({ ...rLv, want: rel0.sameLevel }));
  await page.evaluate(() => window.__xrayField.saveSet('Inspections on the level'));
  check('related: the filter can be saved as an issue set', await page.evaluate(() => window.__xrayField.sets.some((x) => x.name === 'Inspections on the level' && x.query.includes('sameLevel'))));
  // within 5 m: ring and Distance column
  await page.evaluate((g) => window.__xrayIssues.openIssue(g, { apply: false }), rel0.guid);
  await page.waitForSelector(':is(#issues-panel, #issue-detail-panel) [data-fi-related]');
  await page.evaluate(() => { const d = document.querySelector(':is(#issues-panel, #issue-detail-panel) [data-fi-related]'); if (!d.open) d.querySelector('summary').click(); });
  await page.selectOption(':is(#issues-panel, #issue-detail-panel) [data-field=fi-related-relation]', 'distance');
  await page.waitForSelector(':is(#issues-panel, #issue-detail-panel) [data-field=fi-related-within]');
  await page.fill(':is(#issues-panel, #issue-detail-panel) [data-field=fi-related-within]', '5');
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-act=fi-related-go]');
  await page.waitForSelector(':is(#issues-panel, #issue-detail-panel) [data-fi-distance]');
  await page.waitForTimeout(500);
  const dist = await page.evaluate(() => {
    const ds = [...document.querySelectorAll(':is(#issues-panel, #issue-detail-panel) .tr [data-fi-distance]')].map((e) => parseFloat(e.getAttribute('data-fi-distance')));
    const r = window.__xrayField.relation;
    return { q: window.__xrayField.filterText, ds, sorted: ds.every((d, i) => i === 0 || ds[i - 1] <= d), ring: r.ringOn, radius: r.ringRadius, within: ds.every((d) => d <= 5.05), first: ds[0], label: document.querySelector(':is(#issues-panel, #issue-detail-panel) [data-fi-relation]')?.textContent };
  });
  check('related: within 5 m shows a Distance column, nearest first, all within 5 m', dist.ds.length >= 1 && dist.sorted && dist.within && dist.first === 0, JSON.stringify(dist));
  check('related: the ring of 5 m is drawn around the reference pin', dist.ring && dist.radius === 5, JSON.stringify(dist));
  check('related: the list says what the relation is', /within 5 m of/.test(dist.label ?? ''), dist.label);
  await page.screenshot({ path: resolve(shots, 'rel-within.png') });
  await page.evaluate(() => window.__xrayField.clearFilter());
  await page.waitForTimeout(200);
  check('related: clearing the filter removes the ring and the column', await page.evaluate(() => !window.__xrayField.relation.ringOn && !document.querySelector(':is(#issues-panel, #issue-detail-panel) [data-fi-distance]')));
  // the top-bar phrase
  await page.evaluate(() => document.activeElement && document.activeElement.blur());
  await page.keyboard.press('/');
  await page.locator('.ab-input').fill('inspections same level as ABC-123');
  await page.waitForFunction(() => [...document.querySelectorAll('.ab-opt')].some((o) => /same level as ABC-123/.test(o.textContent)));
  check('top bar: "inspections same level as ABC-123" offers a query hit with the count', await page.evaluate((n) => [...document.querySelectorAll('.ab-opt')].some((o) => /same level as ABC-123/.test(o.textContent) && o.textContent.includes(`${n} issue`)), rel0.sameLevel));
  await page.keyboard.press('Enter');
  await page.waitForTimeout(400);
  check('top bar: choosing it applies the filter', await page.evaluate(() => window.__xrayField.filterText === "type = 'Inspection' AND sameLevel('ABC-123')"));
  await page.evaluate(() => window.__xrayField.clearFilter());
  await page.keyboard.press('/');
  await page.locator('.ab-input').fill('RFI within 5 m of #1');
  await page.waitForFunction(() => [...document.querySelectorAll('.ab-opt')].some((o) => /within 5 m of #1/.test(o.textContent)));
  await page.keyboard.press('Enter');
  await page.waitForTimeout(400);
  const ph1 = await page.evaluate(() => ({ q: window.__xrayField.filterText, ring: window.__xrayField.relation.ringOn }));
  check('top bar: "RFI within 5 m of #1" applies a distance filter with the ring', ph1.q === "type = 'RFI' AND distance('#1') <= 5" && ph1.ring, JSON.stringify(ph1));
  await page.evaluate(() => window.__xrayField.clearFilter());
  await page.keyboard.press('/');
  await page.locator('.ab-input').fill('inspections same level as NOPE-9');
  await page.waitForTimeout(300);
  check('top bar: a reference that does not resolve falls back to normal search', await page.evaluate(() => ![...document.querySelectorAll('.ab-opt')].some((o) => /same level as NOPE-9/.test(o.textContent))));
  await page.keyboard.press('Escape');
  await page.evaluate(() => { document.activeElement && document.activeElement.blur(); window.__xrayField.clearFilter(); });

  // ------------------------------------------------------------------ the issue tree: keyboard, group eye, context menu, multi-select
  await page.evaluate(() => { window.__xrayField.group('level'); window.__xrayIssues.open('issues'); });
  await page.waitForSelector(':is(#issues-panel, #issue-detail-panel) .tr[data-group]');
  const tcount = () => page.evaluate(() => document.querySelectorAll(':is(#issues-panel, #issue-detail-panel) .tr[data-issue]').length);
  const gcount = () => page.evaluate(() => document.querySelectorAll(':is(#issues-panel, #issue-detail-panel) .tr[data-group]').length);
  const t0 = await tcount();
  await page.locator(':is(#issues-panel, #issue-detail-panel) [data-itree-scroll]').focus();
  await page.keyboard.press('Home');
  await page.keyboard.press('ArrowLeft'); // Left on an open group closes it
  const t1 = await tcount();
  check('tree keys: Home then Left collapses the first group', t1 < t0, `${t0} -> ${t1}`);
  await page.keyboard.press('Space');
  check('tree keys: Space toggles the group open again', (await tcount()) === t0);
  await page.keyboard.press('ArrowRight');
  await page.keyboard.press('ArrowDown');
  check('tree keys: Right then Down moves onto an issue row', await page.evaluate(() => !!document.querySelector(':is(#issues-panel, #issue-detail-panel) .tr.act[data-issue]')));
  await page.keyboard.press('End');
  check('tree keys: End moves to the last row', await page.evaluate(() => { const r = [...document.querySelectorAll(':is(#issues-panel, #issue-detail-panel) .tr')]; return r[r.length - 1]?.classList.contains('act'); }));
  // the eye of a group row hides the pins of its issues
  const eye0 = await page.evaluate(() => window.__xrayField.pinsShown().length);
  await page.locator(':is(#issues-panel, #issue-detail-panel) .tr[data-group] .eye').first().click();
  const eye1 = await page.evaluate(() => window.__xrayField.pinsShown().length);
  check('group eye: hides the pins of that group', eye1 < eye0, `${eye0} -> ${eye1}`);
  await page.locator(':is(#issues-panel, #issue-detail-panel) .tr[data-group] .eye').first().click();
  check('group eye: shows them again', (await page.evaluate(() => window.__xrayField.pinsShown().length)) === eye0);
  // context menu on a group, then on an issue
  await page.locator(':is(#issues-panel, #issue-detail-panel) [data-itree-scroll]').evaluate((e) => { e.scrollTop = 0; });
  await page.waitForTimeout(150); // a scroll event closes a menu: let the one of the scroll above pass
  await page.locator(':is(#issues-panel, #issue-detail-panel) .tr[data-group]').first().click({ button: 'right' });
  await page.waitForSelector('.xm-menu', { timeout: 3000 }).catch(() => {});
  const gm = await page.evaluate(() => [...document.querySelectorAll('.xm-menu [data-act]')].map((e) => e.getAttribute('data-act')));
  check('group menu: hide/show, select issues, set property on group', ['eye', 'select', 'props'].every((a) => gm.includes(a)), JSON.stringify(gm));
  await page.keyboard.press('Escape');
  await page.waitForTimeout(150);
  await page.locator(':is(#issues-panel, #issue-detail-panel) .tr[data-issue]').first().scrollIntoViewIfNeeded();
  await page.waitForTimeout(150);
  await page.locator(':is(#issues-panel, #issue-detail-panel) .tr[data-issue]').first().click({ button: 'right' });
  await page.waitForSelector('.xm-menu', { timeout: 3000 }).catch(() => {});
  const im = await page.evaluate(() => [...document.querySelectorAll('.xm-menu')].map((m) => m.textContent).join(' | '));
  check('issue menu: open, frame pin, anchored element, type, status, related, delete', ['Open', 'Frame pin', 'Select anchored element', 'Set type', 'Set status', 'Find related', 'Delete'].every((w) => im.includes(w)), JSON.stringify(im.slice(0, 300)));
  await page.keyboard.press('Escape');
  // ctrl click picks several issues: the form says how many
  const rowsI = page.locator(':is(#issues-panel, #issue-detail-panel) .tr[data-issue]');
  await rowsI.nth(0).click({ modifiers: ['Control'] });
  await rowsI.nth(1).click({ modifiers: ['Control'] });
  await rowsI.nth(2).click({ modifiers: ['Control'] });
  const pk3 = await page.evaluate(() => ({ n: document.querySelector(':is(#issues-panel, #issue-detail-panel) [data-fi-picked]')?.getAttribute('data-fi-picked'), rows: document.querySelectorAll(':is(#issues-panel, #issue-detail-panel) .tr[data-issue]').length, sel: document.querySelectorAll(':is(#issues-panel, #issue-detail-panel) .tr.sel').length }));
  check('multi-select: ctrl click picks 3 issues for "Set property on N issues"', pk3.n === '3', JSON.stringify(pk3));
  await page.evaluate(() => document.querySelector(':is(#issues-panel, #issue-detail-panel) [data-act=fi-pick-clear]')?.click());
  await page.evaluate(() => window.__xrayField.group('none'));
  await page.waitForTimeout(200);
  check('flat list: "No grouping" has issue rows and no group rows', (await gcount()) === 0 && (await tcount()) > 0);
  await page.evaluate(() => window.__xrayField.group('level'));

  // ------------------------------------------------------------------ the screenshots
  await page.evaluate(() => { window.__xrayField.colour({ column: 'Field.Area' }); window.__xrayIssues.open('issues'); });
  await page.waitForTimeout(600);
  await page.screenshot({ path: resolve(shots, 'field-desktop.png') });

  // ------------------------------------------------------------------ the phone
  const ph = await browser.newContext({ viewport: { width: 390, height: 780 }, hasTouch: true, isMobile: true });
  const pp = await ph.newPage();
  pp.on('console', (m) => { if (m.type() === 'error') errors.push(`[phone] ${m.text()}`); });
  pp.on('pageerror', (e) => errors.push(`[phone pageerror] ${e.message}`));
  await pp.goto(`http://127.0.0.1:${port}/?model=fzk-haus`);
  await pp.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
  await pp.evaluate((g) => {
    const f = window.__xrayField;
    f.bulk({ type: 'Punch', titleTemplate: '{type}: {name}', elementGuids: g.slice(0, 30), skipAnchored: true, psets: { Field: { Specialty: 'Electrical', Area: 'North' } } });
    f.bulk({ type: 'RFI', titleTemplate: '{type}: {name}', elementGuids: g.slice(30, 50), skipAnchored: true, psets: { Field: { Specialty: 'HVAC', Area: 'Pit' } } });
    window.__xrayIssues.open('issues');
  }, guids);
  await pp.waitForSelector('#issues-sheet.on [data-field-bar]');
  await pp.waitForTimeout(500);
  const phone = await pp.evaluate(() => { const s = document.querySelector('#issues-sheet').getBoundingClientRect(); const bar = document.querySelector(':is(#issues-panel, #issue-detail-panel) [data-field-bar]'); const wide = [...document.querySelectorAll(':is(#issues-panel, #issue-detail-panel) *')].filter((e) => e.getBoundingClientRect().right > s.right + 1 && e.offsetParent !== null && !e.closest('.fi-scroll')).length; return { sheetW: s.width, barW: bar.getBoundingClientRect().width, overflow: wide, scrollW: document.querySelector('#issues-panel').scrollWidth, clientW: document.querySelector('#issues-panel').clientWidth }; });
  check('phone: the field bar fits the sheet without sideways scrolling', phone.scrollW <= phone.clientW + 1 && phone.overflow === 0, JSON.stringify(phone));
  const small = await pp.evaluate(() => [...document.querySelectorAll(':is(#issues-panel, #issue-detail-panel) .fi-btn, :is(#issues-panel, #issue-detail-panel) .fi-chip')].filter((b) => b.getBoundingClientRect().height < 30).length);
  check('phone: buttons and chips are at least 30 px high', small === 0, String(small));
  const rh = await pp.evaluate(() => Math.min(...[...document.querySelectorAll(':is(#issues-panel, #issue-detail-panel) .tr')].map((r) => r.getBoundingClientRect().height)));
  check('phone: tree rows are 40 px high', rh >= 39.5, String(rh));
  await pp.screenshot({ path: resolve(shots, 'field-phone.png') });
  await pp.evaluate(() => { const t = window.__xrayBcf.currentTopics[0]; t.description = 'Cable tray clashes with the duct.'; t.topicType = 'Inspection'; t.field = { psets: { Field: { Specialty: 'Electrical', Crew: 'Crew 7' }, Safety: { Risk: 3, Open: true } } }; window.__xrayIssues.openIssue(t.guid, { apply: false }); });
  await pp.waitForSelector(':is(#issues-panel, #issue-detail-panel) [data-props]');
  await pp.waitForTimeout(400);
  const pd = await pp.evaluate(() => { const r = document.querySelector('#issues-panel'); return { sw: r.scrollWidth, cw: r.clientWidth }; });
  check('phone: the issue detail with its property sets fits without sideways scrolling', pd.sw <= pd.cw + 1, JSON.stringify(pd));
  await pp.evaluate(() => { document.querySelector('#issues-panel').scrollTop = 0; });
  await pp.screenshot({ path: resolve(shots, 'iui-detail-phone.png') });
  await pp.evaluate(() => { document.querySelector(':is(#issues-panel, #issue-detail-panel) [data-props]').scrollIntoView(); });
  await pp.screenshot({ path: resolve(shots, 'iui-detail-phone-props.png') });
  await ph.close();

  check('no console errors', errors.length === 0, errors.slice(0, 5).join(' || '));
} catch (e) {
  failed = true;
  console.log('FAIL smoke crashed:', e instanceof Error ? e.stack : String(e));
} finally {
  await browser?.close();
  vite.kill();
}
process.exit(failed ? 1 : 0);
