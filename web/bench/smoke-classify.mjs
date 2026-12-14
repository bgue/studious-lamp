// Headless smoke test for the Classify tool: starts vite (bench/vite.smoke.config.mjs) on port 5691, loads synth5k at
// 1600x900 and drives the Classification tab (formerly the drawer; #dk-pane-classification) and window.__xrayClassify with Playwright. The Jev endpoint is a page.route that returns
// Jev-shaped answers (no real network). It covers: classify all with the rules (0 requests) and with the rules off (requests
// against elements), a WHERE on discipline in the search bar, colour by discipline, a manual override, the CSV export,
// the WebLLM provider without WebGPU (a plain message), the phone layout, and zero console errors.
// Screenshots: bench/classify-*.png.
// Usage: SMOKE_PORT=5691 node bench/smoke-classify.mjs
import { spawn } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5691);

function loadPlaywright() {
  const candidates = [
    process.env.PLAYWRIGHT_MODULE,
    resolve(root, 'node_modules/playwright'),
    '/opt/node-tools/node_modules/playwright',
    '/opt/node22/lib/node_modules/playwright',
  ].filter(Boolean);
  for (const c of candidates) {
    try { return createRequire(import.meta.url)(c); } catch { /* try next */ }
  }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium } = loadPlaywright();

const vite = spawn(resolve(root, 'node_modules/.bin/vite'), ['--config', resolve(here, 'vite.smoke.config.mjs'), '--host', '127.0.0.1', '--port', String(port), '--strictPort'], {
  cwd: root, stdio: ['ignore', 'pipe', 'pipe'],
});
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

const GL = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
const KEY = 'sk-smoke-test-key-123';
const JEV = 'https://api.typesafe.ai/v1/systemone';
const shot = (page, name) => page.screenshot({ path: resolve(here, name), timeout: 180000 });

// ---------------------------------------------------------------- the fake Jev endpoint

/** IFC classes that the fake endpoint answers with a low confidence and a close runner-up. */
const lowFor = new Set();

/** Decide by the IFC class in the state, like a model that knows IFC. Returns the Jev response for a request. */
function fakeJev(req) {
  const cls = String(req.state.class ?? '');
  const map = {
    IfcDuctSegment: ['MEC', '23', 'DUC'], IfcPipeSegment: ['PLB', '22', 'SUP'], IfcBeam: ['STR', '05', 'BEM'],
    IfcColumn: ['STR', '05', 'COL'], IfcSlab: ['STR', '03', 'SLB'], IfcWall: ['ARC', '09', 'WAL'],
  };
  const [disc, div, sub] = map[cls] ?? ['GEN', '01', 'UNC'];
  const answers = {};
  for (const [name, q] of Object.entries(req.questions)) {
    if (q.type === 'noul') { answers[name] = { type: 'noul', noul: 0.97 }; continue; }
    const options = Object.keys(q.criteria);
    const want = name === 'discipline' ? disc : name === 'masterformat' ? div : options.find((o) => o === sub || o.endsWith(`/${sub}`)) ?? options[0];
    const probabilities = {};
    const rest = options.filter((o) => o !== want);
    const low = lowFor.has(cls) && name === 'discipline';
    probabilities[want] = low ? 0.5 : 0.9;
    rest.forEach((o, i) => { probabilities[o] = low ? (i === 0 ? 0.42 : 0.08 / Math.max(1, rest.length - 1)) : i === 0 ? 0.05 : 0.05 / Math.max(1, rest.length - 1); });
    answers[name] = { type: 'choice', choice: want, confidence: probabilities[want], probabilities };
  }
  return { model: req.model, answers, usage: { input_tokens: 700, output_tokens: 5 } };
}

async function open(browser, opts = {}) {
  const ctx = await browser.newContext({ viewport: opts.viewport ?? { width: 1600, height: 900 }, acceptDownloads: true });
  await ctx.addInitScript(() => { try { localStorage.setItem('xray.s.ui.showAllTools', 'true'); } catch { /* no storage */ } }); // the smoke drives the whole rail: the short main path hides most tools
  const page = await ctx.newPage();
  const errors = [];
  const jev = { calls: 0, auth: [], models: new Set(), foreign: [] };
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));
  await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, async (route) => {
    const req = route.request();
    const cors = { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': 'POST, OPTIONS' };
    if (req.method() === 'OPTIONS') return route.fulfill({ status: 204, headers: cors });
    if (req.url() === JEV) {
      jev.calls++;
      jev.auth.push(req.headers()['authorization'] ?? '');
      const body = JSON.parse(req.postData() ?? '{}');
      jev.models.add(body.model);
      return route.fulfill({ status: 200, headers: { ...cors, 'content-type': 'application/json' }, body: JSON.stringify(fakeJev(body)) });
    }
    jev.foreign.push(req.url());
    return route.abort();
  });
  await page.goto(`http://127.0.0.1:${port}/?model=${opts.model ?? 'synth5k'}`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 120000 });
  const err = await page.evaluate('window.__xrayError');
  if (err) errors.push(`[app] ${err}`);
  await page.waitForFunction('window.__xraySearch && window.__xraySearch.indexReady() && window.__xrayClassify', null, { timeout: 60000 });
  await page.waitForTimeout(500);
  return { ctx, page, errors, jev };
}

const openSettings = (page) => page.evaluate(() => { const s = document.querySelector('[data-role="classify-settings"]'); if (!s) return; s.open = true; s.querySelectorAll('details.xc-sg').forEach((d) => { d.open = true; }); });
const exportItem = async (page, label) => {
  await page.locator('#dk-pane-classification .xt-btn', { hasText: /^Export…$/ }).click();
  await page.locator('.xm-menu button', { hasText: new RegExp(`^${label.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}$`) }).click();
};
const openDrawer = async (page) => {
  await page.locator('.xt-btn-tool[data-tool="classify"]').click();
  await page.waitForSelector('#dk-pane-classification [data-role="classify-head"]');
  await openSettings(page);
  await page.waitForTimeout(300);
};
const ensureDrawer = async (page) => {
  if (!(await page.locator('#dk-pane-classification').isVisible())) await openDrawer(page);
};
const typeInBar = async (page, text) => {
  await page.keyboard.press('/');
  await page.locator('.ab-input').fill('');
  await page.keyboard.type(text);
  await page.waitForTimeout(250);
};

// ---------------------------------------------------------------- desktop

async function runDesktop(browser) {
  const tag = '[synth5k]';
  const { ctx, page, errors, jev } = await open(browser);
  try {
    check(`${tag} the Classify tool is in the action panel`, (await page.locator('.xt-btn-tool[data-tool="classify"]').count()) === 1);
    await openDrawer(page);
    {
      const dt = await page.locator('#dk-pane-classification').textContent();
      check(`${tag} the drawer names the Throughline-aligned default schema and says how to replace it`, /Throughline-aligned default/.test(dt) && /Load the Discipline code list of your company standards/.test(dt) && !/PLACEHOLDER/.test(dt));
    }

    // ---- the settings: jev, key, test connection
    await page.evaluate(() => window.__xrayClassify.configure({ provider: 'jev' }));
    await page.waitForTimeout(200);
    await page.locator('#dk-pane-classification input[aria-label="API key"]').fill(KEY);
    await page.locator('#dk-pane-classification .xt-btn', { hasText: 'Save key' }).click();
    const keyText = await page.locator('#dk-pane-classification .xt-status', { hasText: 'API key' }).textContent();
    check(`${tag} the key is masked in the drawer`, !keyText.includes(KEY) && /hidden/.test(keyText), keyText);
    check(`${tag} the key box is a password field and empty after saving`, (await page.locator('#dk-pane-classification input[aria-label="API key"]').inputValue()) === '');
    await page.locator('#dk-pane-classification .xt-btn', { hasText: 'Test connection' }).click();
    await page.waitForFunction(() => /Connected/.test(document.querySelector('#dk-pane-classification')?.textContent ?? ''), null, { timeout: 15000 });
    check(`${tag} test connection reaches the fake endpoint and reports the model`, jev.calls === 1 && /jev-1\.13\.0/.test(await page.locator('#dk-pane-classification').textContent()), `calls ${jev.calls}`);
    check(`${tag} the key goes in the Authorization header of the endpoint`, jev.auth[0] === `Bearer ${KEY}`);
    const stored = await page.evaluate(() => ({ s: Object.keys(sessionStorage), l: Object.keys(localStorage).filter((k) => /key/i.test(k)) }));
    check(`${tag} the key is in sessionStorage and not in localStorage by default`, stored.s.some((k) => /apiKey/.test(k)) && stored.l.length === 0, JSON.stringify(stored));
    const doc = await page.evaluate(() => JSON.stringify(window.__xray.exportParams?.collect?.() ?? window.__xrayParams?.collect?.() ?? {}));
    check(`${tag} the key is not in the exported params`, !doc.includes(KEY));
    const shareUrl = await page.evaluate(() => (window.__xrayParams?.shareUrl ?? window.__xray.exportParams?.shareUrl)?.() ?? '');
    check(`${tag} the key is not in the share link`, !shareUrl.includes(KEY) && !shareUrl.includes(btoa(KEY).replace(/=+$/, '')));

    // ---- estimate and classify all with the rules (no request)
    const est = await page.evaluate(() => window.__xrayClassify.estimate('all'));
    console.log(tag, 'estimate (rules on)', JSON.stringify(est));
    check(`${tag} the estimate: every element has a final rule, 0 requests`, est.byRules === 5000 && est.calls === 0);
    const callsBefore = jev.calls;
    const t0 = Date.now();
    await page.evaluate(() => window.__xrayClassify.classify('all'));
    const s1 = await page.evaluate(() => window.__xrayClassify.stats());
    console.log(tag, `classify all with rules: ${Date.now() - t0} ms`, JSON.stringify({ bySource: s1.bySource, calls: s1.calls, needsReview: s1.needsReview }));
    check(`${tag} classify all: 5000 results, all by rules, the only requests are the facet questions`, s1.total === 5000 && s1.bySource.rules === 5000 && jev.calls - callsBefore === s1.calls);

    // ---- WHERE in the search bar and a quantity summary by discipline
    await typeInBar(page, "where discipline = 'MEC'");
    let st = await page.evaluate(() => window.__xraySearch.state());
    check(`${tag} the search bar counts where discipline = 'MEC' (870 ducts)`, st.rows[0]?.section === 'query' && st.rows[0].label === '870 elements match', st.rows[0]?.label);
    await page.keyboard.press('Escape');
    await page.evaluate(() => document.activeElement && document.activeElement.blur());
    const sum = await page.evaluate(() => { const x = window.__xraySearch.summarize('sum length by discipline'); return { total: x.total, groups: x.groups.map((g) => [g.key, Math.round(g.total)]) }; });
    console.log(tag, 'sum length by discipline', JSON.stringify(sum));
    check(`${tag} sum length by discipline groups by the written property`, sum.groups.length >= 4 && sum.groups.some(([k]) => k === 'MEC') && sum.groups.some(([k]) => k === 'STR'));
    const cnt = await page.evaluate(() => window.__xraySearch.summarize("count where discipline = 'PLB'").total);
    check(`${tag} count where discipline = 'PLB' gives 924 pipes`, cnt === 924, String(cnt));

    // ---- classify all with the rules off: requests against elements
    await ensureDrawer(page); // Escape in the search bar closed it
    await page.evaluate(() => window.__xrayClassify.clear());
    const est2 = await page.evaluate(() => window.__xrayClassify.estimate('all', { rules: false }));
    console.log(tag, 'estimate (rules off)', JSON.stringify(est2));
    const fest = await page.evaluate(() => window.__xrayClassify.facets.estimate('all'));
    const c0 = jev.calls;
    await page.evaluate(() => window.__xrayClassify.classify('all', { rules: false }));
    const s2 = await page.evaluate(() => window.__xrayClassify.stats());
    const made = jev.calls - c0;
    console.log(tag, 'rules off:', JSON.stringify({ elements: s2.total, calls: made, signatures: s2.signatures, bySource: s2.bySource, models: s2.models, usage: s2.usage }));
    check(`${tag} rules off: ${made} requests for ${s2.total} elements (cache answers the rest)`, s2.total === 5000 && made === s2.calls && made <= est2.calls + fest.calls + 12 && made > 0 && made < 120 && s2.bySource.model + s2.bySource.cache === 5000);
    check(`${tag} the endpoint saw only the pinned model id`, [...jev.models].join() === 'jev-1.13.0');
    check(`${tag} every result carries the model id of the answer`, await page.evaluate(() => window.__xrayClassify.results().every((r) => r.model === 'jev-1.13.0')));
    console.log(tag, 'run1 facets', JSON.stringify(await page.evaluate(() => window.__xrayClassify.facets.stats())));
    const again = jev.calls;
    await page.evaluate(() => window.__xrayClassify.classify('all', { rules: false }));
    console.log(tag, 'run2 facets', JSON.stringify(await page.evaluate(() => window.__xrayClassify.facets.stats())), jev.calls - again);
    check(`${tag} a second run is answered from the cache (0 requests)`, jev.calls === again);
    check(`${tag} no request went to any other host`, jev.foreign.length === 0, jev.foreign.join(' '));
    await page.evaluate(() => window.__xray.app.selectIds(window.__xray.app.controller.model.elements.slice(0, 40).map((e) => e.id)));
    await page.waitForTimeout(400);
    await shot(page, 'classify-drawer-settings.png');
    await page.locator('#dk-pane-classification .xt-table-wrap').scrollIntoViewIfNeeded();
    await page.evaluate(() => { const b = document.querySelector('#dk-pane-classification .xc-tab-body'); b.scrollTop = b.scrollHeight * 0.45; });
    await page.waitForTimeout(200);
    await shot(page, 'classify-drawer-results.png');

    // ---- colour by discipline
    const colours = await page.evaluate(() => {
      const m = window.__xray.app.controller.model;
      const col = window.__xray.app.renderer.state.color;
      const ids = ['IfcDuctSegment', 'IfcSlab'].map((c) => m.elements.find((e) => e.ifcClass === c).id);
      const read = () => ids.map((i) => [col[i * 3], col[i * 3 + 1], col[i * 3 + 2]].map((v) => Math.round(v * 100) / 100));
      const before = read();
      window.__xrayClassify.colourByDiscipline(true);
      const after = read();
      return { before, after };
    });
    check(`${tag} colour by discipline tints a duct blue (MEC) and a slab red (STR)`, colours.after[0][2] > colours.after[0][0] && colours.after[1][0] > colours.after[1][2] && JSON.stringify(colours.before) !== JSON.stringify(colours.after), JSON.stringify(colours));
    await page.evaluate(() => { window.__xray.app.selectIds([]); window.__xray.app.frameAll?.(); });
    await page.waitForTimeout(600);
    await shot(page, 'classify-colour-by-discipline.png');
    check(`${tag} the legend lists the disciplines`, (await page.locator('.xc-legend span').count()) >= 4);
    await page.evaluate(() => window.__xrayClassify.colourByDiscipline(false));

    // ---- manual override from the drawer
    const firstRow = page.locator('#dk-pane-classification tbody tr').first();
    const editedGid = await firstRow.getAttribute('data-gid');
    await firstRow.locator('.xc-edit').click();
    await page.waitForSelector('.xc-editor:not([hidden])');
    await page.locator('.xc-editor select').first().selectOption('CIV');
    await page.locator('.xc-editor .xt-btn', { hasText: 'Apply override' }).click();
    await page.waitForTimeout(300);
    const manual = await page.evaluate(() => {
      const r = window.__xrayClassify.results().filter((x) => x.source === 'manual');
      const m = window.__xray.app.controller.model;
      return { n: r.length, code: r[0]?.discipline.code, conf: r[0]?.discipline.confidence, prop: r[0] && m.elements[m.byGlobalId.get(r[0].id)].props['XR_Classification.Discipline'], gid: r[0]?.id };
    });
    check(`${tag} a manual override sets source manual, confidence 1 and the written property`, manual.n === 1 && manual.code === 'CIV' && manual.conf === 1 && manual.prop === 'CIV' && manual.gid === editedGid, JSON.stringify(manual));
    await page.evaluate(() => window.__xrayClassify.classify('all', { rules: false }));
    check(`${tag} a manual override survives a new run`, await page.evaluate((g) => window.__xrayClassify.results().find((r) => r.id === g)?.source === 'manual', manual.gid));
    await page.evaluate(() => window.__xrayClassify.clear());
    check(`${tag} a manual override survives Clear (it is kept per model)`, await page.evaluate(() => window.__xrayClassify.results().length === 1));
    const bad = await page.evaluate((g) => { try { window.__xrayClassify.override(g, { discipline: 'ZZZ' }); return 'no error'; } catch (e) { return e.message; } }, manual.gid);
    check(`${tag} an override with a code that is not in the schema is refused in plain words`, /not in the schema/.test(bad), bad);
    await page.evaluate(() => window.__xrayClassify.classify('all'));

    // ---- the needs-review set and the exact payload
    const nr = await page.evaluate(() => window.__xrayClassify.selectNeedsReview());
    console.log(tag, 'needs review', nr);
    const q = await page.evaluate(() => window.__xrayClassify.questions(window.__xray.app.controller.model.elements.find((e) => e.ifcClass === 'IfcDuctSegment').globalId));
    check(`${tag} questions() shows the exact Jev request`, q.main.model === 'jev-1.13.0' && Object.keys(q.main.questions).join() === 'discipline,building_element,masterformat' && q.main.state.class === 'IfcDuctSegment', JSON.stringify(Object.keys(q.main)));

    // ---- low confidence: needs review, the top-2 combined sub-discipline question, the set and the filter chips
    lowFor.add('IfcBeam');
    await ensureDrawer(page);
    await page.locator('#dk-pane-classification .xt-btn', { hasText: 'Clear cache' }).click();
    const c1 = jev.calls;
    await page.evaluate(() => window.__xrayClassify.classify('all', { rules: false }));
    const s3 = await page.evaluate(() => window.__xrayClassify.stats());
    const beams = await page.evaluate(() => window.__xray.app.controller.model.elements.filter((e) => e.ifcClass === 'IfcBeam').length);
    console.log(tag, 'low confidence for IfcBeam:', JSON.stringify({ calls: jev.calls - c1, needsReview: s3.needsReview, beams }));
    check(`${tag} a low-confidence answer marks its elements needsReview (all ${beams} beams)`, s3.needsReview === beams, `${s3.needsReview}`);
    const nrCount = await page.evaluate(() => window.__xrayClassify.selectNeedsReview());
    check(`${tag} Select needs review selects them`, nrCount === beams && (await page.evaluate(() => window.__xray.app.selection.length)) === beams);
    check(`${tag} the query engine sees XR_Classification.NeedsReview`, (await page.evaluate(() => window.__xraySearch.summarize('count where NeedsReview = TRUE').matched)) === beams);
    await page.locator('#dk-pane-classification .xt-chip', { hasText: 'Needs review' }).click();
    await page.waitForTimeout(300);
    const shown = await page.evaluate(() => [...document.querySelectorAll('#dk-pane-classification tbody tr')].every((tr) => tr.querySelector('.xc-review')));
    check(`${tag} the Needs review chip filters the table to amber rows`, shown && (await page.locator('#dk-pane-classification tbody tr').count()) === 200);
    await page.locator('#dk-pane-classification tbody tr').first().scrollIntoViewIfNeeded();
    await shot(page, 'classify-needs-review.png');
    await page.locator('#dk-pane-classification .xt-chip', { hasText: 'Needs review' }).click();
    lowFor.clear();
    await page.locator('#dk-pane-classification .xt-btn', { hasText: 'Clear cache' }).click();
    await page.evaluate(() => window.__xrayClassify.classify('all', { rules: false }));

    // ---- CSV export
    const dl = page.waitForEvent('download', { timeout: 15000 });
    await exportItem(page, 'Export CSV');
    const d = await dl;
    const csv = readFileSync(await d.path(), 'utf8');
    const lines = csv.trim().split(/\r?\n/);
    console.log(tag, 'csv', d.suggestedFilename(), `${lines.length - 1} rows`, lines[0]);
    check(`${tag} the CSV has a header and one row per result`, lines[0].startsWith('GlobalId,Discipline') && lines.length === 5001 && d.suggestedFilename().endsWith('.csv'));
    const apiCsv = await page.evaluate(() => window.__xrayClassify.export('csv'));
    check(`${tag} export('csv') returns the same text`, apiCsv === csv);
    const json = JSON.parse(await page.evaluate(() => window.__xrayClassify.export('json')));
    check(`${tag} export('json') carries the results and the stats`, json.schema === 'xray-classification/1' && json.results.length === 5000 && json.stats.models);

    // ---- WebLLM without WebGPU
    await page.evaluate(() => window.__xrayClassify.configure({ provider: 'webllm' }));
    await page.waitForTimeout(800);
    const hasGpu = await page.evaluate(async () => !!navigator.gpu && !!(await navigator.gpu.requestAdapter().catch(() => null)));
    const drawerText = await page.locator('#dk-pane-classification').textContent();
    if (!hasGpu) {
      check(`${tag} WebLLM without WebGPU shows a plain message`, /WebGPU/.test(drawerText) && /cannot run/.test(drawerText) && /Jev provider|rules only/.test(drawerText), '');
      await page.locator('#dk-pane-classification .xt-btn', { hasText: 'Test connection' }).click();
      await page.waitForTimeout(500);
      check(`${tag} Test connection under WebLLM gives the same message, no crash`, /WebGPU/.test(await page.locator('#dk-pane-classification .xt-status.xc-err').first().textContent().catch(() => '')));
    } else {
      check(`${tag} WebGPU is present here, so the missing-GPU message is not shown`, !/not available/.test(drawerText));
    }
    check(`${tag} the drawer shows the model download size for WebLLM`, /download about \d+ MB/.test(drawerText));
    await shot(page, 'classify-webllm-no-webgpu.png');
    const cdn = jev.foreign.filter((u) => /jsdelivr/.test(u));
    check(`${tag} nothing was fetched from the CDN until a model run needs it`, cdn.length === 0, cdn.join(' '));
    await page.evaluate(() => window.__xrayClassify.configure({ provider: 'off' }));
  } finally {
    const real = errors.filter((e) => !/favicon/i.test(e));
    check(`${tag} zero console errors`, real.length === 0, real.slice(0, 3).join(' | '));
    await ctx.close();
  }
}

// ---------------------------------------------------------------- phone

async function runPhone(browser) {
  const tag = '[phone]';
  const { ctx, page, errors } = await open(browser, { viewport: { width: 390, height: 844 } });
  try {
    await page.locator('.xt-btn-tool[data-tool="classify"]').click();
    await page.waitForSelector('#dk-pane-classification [data-role="classify-head"]');
    await openSettings(page);
    await page.evaluate(() => window.__xrayClassify.classify('all'));
    await page.waitForTimeout(500);
    const box = await page.evaluate(() => {
      const d = document.querySelector('#dock').getBoundingClientRect(); // the sheet: the classify panel is the Classification tab of the right sidebar
      return { left: d.left, right: d.right, vw: window.innerWidth, scrollW: document.documentElement.scrollWidth };
    });
    check(`${tag} the sheet with the Classification tab fits inside the phone width`, box.right <= box.vw + 1 && box.scrollW <= box.vw + 1, JSON.stringify(box));
    const btns = await page.evaluate(() => [...document.querySelectorAll('#dk-pane-classification .xt-btn')].every((b) => b.getBoundingClientRect().right <= window.innerWidth));
    check(`${tag} every button is inside the screen`, btns);
    await shot(page, 'classify-phone.png');
  } finally {
    const real = errors.filter((e) => !/favicon/i.test(e));
    check(`${tag} zero console errors`, real.length === 0, real.slice(0, 3).join(' | '));
    await ctx.close();
  }
}

// ---------------------------------------------------------------- facets on the FZK-Haus

async function runFacets(browser) {
  const tag = '[fzk-haus facets]';
  const { ctx, page, errors } = await open(browser, { model: 'fzk-haus' });
  try {
    await page.locator('.xt-btn-tool[data-tool="classify"]').click();
    await page.waitForSelector('#dk-pane-classification [data-role="classify-head"]');
    await openSettings(page);
    const t0 = Date.now();
    await page.evaluate(() => window.__xrayClassify.classify('all'));
    console.log(tag, `classify all with facets: ${Date.now() - t0} ms`);
    const info = await page.evaluate(() => {
      const api = window.__xrayClassify;
      const res = api.facets.results();
      const ids = Object.keys(res);
      const by = (facet) => { const o = {}; for (const g of ids) { const c = res[g][facet]?.code; if (c) o[c] = (o[c] ?? 0) + 1; } return o; };
      const els = api.results().map((r) => r.id);
      return { elements: els.length, withOrientation: ids.filter((g) => res[g].Orientation).length, trade: by('Trade'), placement: by('Placement'), material: by('Material'), phase: by('Phase'), orientation: by('Orientation'), classRepair: by('ClassRepair'), res };
    });
    console.log(tag, JSON.stringify({ elements: info.elements, withOrientation: info.withOrientation, trade: info.trade, placement: info.placement, material: info.material, phase: info.phase, orientation: info.orientation, classRepair: info.classRepair }));
    check(`${tag} every element has an Orientation`, info.elements > 0 && info.withOrientation === info.elements, `${info.withOrientation}/${info.elements}`);
    const cls = await page.evaluate(() => {
      const api = window.__xrayClassify;
      const res = api.facets.results();
      const out = { walls: [], slabs: [] };
      for (const r of api.results()) {
        const inp = api.buildInput(r.id);
        const f = res[r.id];
        if (!inp || !f) continue;
        if (/^IfcWall/.test(inp.ifcClass) && inp.psets && (Object.values(inp.psets).some((p) => p.IsExternal === true) || /aussen|[-_ ]ext[-_ ]|exterior|external/i.test(inp.name))) out.walls.push(f.Placement?.code);
        if (/^IfcSlab/.test(inp.ifcClass)) out.slabs.push(f.Orientation?.code);
      }
      return out;
    });
    console.log(tag, `external walls ${cls.walls.length}, slabs ${cls.slabs.length}`);
    check(`${tag} the exterior walls (IsExternal, or Ext/Aussen in the name) get XR_Placement.Code = BOUNDARY`, cls.walls.length > 0 && cls.walls.every((c) => c === 'BOUNDARY'), JSON.stringify(cls.walls.slice(0, 5)));
    check(`${tag} slabs are HORIZONTAL`, cls.slabs.length > 0 && cls.slabs.every((c) => c === 'HORIZONTAL' || c === 'INCLINED'), JSON.stringify([...new Set(cls.slabs)]));
    const flat = cls.slabs.filter((c) => c === 'HORIZONTAL').length;
    check(`${tag} most slabs are HORIZONTAL (the rest are roof slabs)`, flat >= cls.slabs.length / 2, `${flat}/${cls.slabs.length}`);
    const conc = await page.evaluate(() => window.__xraySearch.summarize("count where Trade = 'CONC'").total);
    console.log(tag, "count where Trade = 'CONC':", conc);
    check(`${tag} count where Trade = 'CONC' answers`, typeof conc === 'number' && conc >= 0 && conc === (info.trade['CONC'] ?? 0), String(conc));
    const bounds = await page.evaluate(() => window.__xraySearch.summarize("count where XR_Placement.Code = 'BOUNDARY'").total);
    check(`${tag} the query engine sees XR_Placement.Code`, bounds === (info.placement['BOUNDARY'] ?? 0) && bounds > 0, String(bounds));
    // the Facets folder
    const folder = page.locator('#dk-pane-classification [data-testid="classify-facets"]');
    check(`${tag} the Facets folder has a switch per facet and none for Concrete`, (await folder.locator('input[type="checkbox"]').count()) === 6 && (await folder.locator('input[type="checkbox"]:checked').count()) === 6 && (await folder.locator('[data-facet="Concrete"]').count()) === 0);
    check(`${tag} concrete is off by default, so the run wrote no XR_Concrete* sets`, (await page.evaluate(() => window.__xrayClassify.concrete.enabled())) === false && (await page.evaluate(() => Object.keys(window.__xrayClassify.concrete.results()).length)) === 0);
    check(`${tag} the Classification tab has no identity block`, (await page.locator('#dk-pane-classification [data-testid="classify-identity"]').count()) === 0);
    const first = await page.evaluate(() => Object.keys(window.__xrayClassify.facets.results())[0]);
    await page.evaluate((gid) => { const app = window.__xray.app; const idx = app.controller.model.byGlobalId.get(gid); app.selectIds([idx]); }, first);
    await page.waitForTimeout(400);
    const rows = await page.locator('#dk-pane-classification').locator('[data-role="facet-selected"] [data-facet]').count();
    check(`${tag} the selected element shows its facet values`, rows >= 4, String(rows));
    await checkTable(page, tag);
    // switch a facet off: its properties go away
    await folder.locator('label[data-facet="Trade"] input').uncheck();
    await page.waitForTimeout(200);
    const gone = await page.evaluate(() => window.__xraySearch.summarize("count where XR_Trade.Code = 'CONC'").total);
    check(`${tag} switching Trade off removes the XR_Trade properties`, gone === 0, String(gone));
    await folder.locator('label[data-facet="Trade"] input').check();
    // a manual override
    await page.evaluate(() => window.__xrayClassify.facets.classify('all'));
    const g0 = first;
    await page.evaluate((gid) => window.__xrayClassify.facets.override(gid, 'Trade', { code: 'OTHER' }), g0);
    const man = await page.evaluate((gid) => window.__xrayClassify.facets.of(gid).Trade, g0);
    check(`${tag} a manual override has source manual and confidence 1`, man.source === 'manual' && man.confidence === 1 && man.code === 'OTHER');
    const csv = await page.evaluate(() => window.__xrayClassify.export('csv').split('\r\n')[0]);
    check(`${tag} the CSV export has the facet columns`, csv.includes('XR_Trade.Code') && csv.includes('XR_Orientation.Plausible'));
    // concrete (experimental, its own tool, off by default): switch it on in the tool, run it, then the FZK-Haus slabs get a role, a mark and a volume
    await page.evaluate(() => window.__xrayToolbar.open('concrete'));
    const conTool = page.locator('#xray-toolbar-drawer [data-testid="concrete-tool"]');
    await conTool.waitFor();
    check(`${tag} the Concrete tool has the switch, the run buttons and the identity block`, (await conTool.locator('label[data-facet="Concrete"] input').count()) === 1 && (await conTool.locator('button:has-text("Run: all")').count()) === 1 && (await conTool.locator('[data-testid="classify-identity"]').count()) === 1);
    await conTool.locator('label[data-facet="Concrete"] input').check();
    await conTool.locator('button:has-text("Run: all")').click();
    await page.waitForFunction(() => window.__xrayClassify.concrete.stats() !== null, null, { timeout: 120000 });
    await page.waitForTimeout(300);
    check(`${tag} the stats line shows the run`, /concrete element/.test(await conTool.locator('[data-role="concrete-stats"]').textContent()));
    await page.evaluate(() => window.__xrayToolbar.close());
    const cc = await page.evaluate(() => {
      const api = window.__xrayClassify;
      const out = [];
      for (const r of api.results()) {
        const inp = api.buildInput(r.id);
        if (!inp || !/^IfcSlab/.test(inp.ifcClass)) continue;
        const c = api.concrete.of(r.id);
        if (!c.ConcreteElement) continue;
        out.push({ name: inp.name, role: c.ConcreteElement.code, source: c.ConcreteElement.source, mark: c.ConcreteElement.fields.Mark, volume: c.ConcreteGeometry?.fields.Volume, estimated: c.ConcreteGeometry?.fields.VolumeEstimated, strength: c.ConcreteSpec?.code, method: c.ConcreteMethod?.code, group: c.ConcreteElement.fields.HostGroup });
      }
      const all = Object.values(api.concrete.results());
      const roles = {};
      for (const c of all) roles[c.ConcreteElement.code] = (roles[c.ConcreteElement.code] ?? 0) + 1;
      const volume = all.reduce((a, c) => a + (c.ConcreteGeometry?.fields.Volume ?? 0), 0);
      return { slabs: out, total: all.length, roles, volume: Math.round(volume * 100) / 100, marks: all.map((c) => c.ConcreteElement.fields.Mark).slice(0, 14), stats: api.concrete.stats() };
    });
    console.log(tag, 'concrete', JSON.stringify(cc));
    check(`${tag} concrete slabs exist`, cc.slabs.length > 0, String(cc.slabs.length));
    check(`${tag} every concrete slab has role SUSPENDED_SLAB or SLAB_ON_GRADE, a mark and a volume`, cc.slabs.every((x) => (x.role === 'SUSPENDED_SLAB' || x.role === 'SLAB_ON_GRADE') && typeof x.mark === 'string' && x.mark.length > 0 && x.volume > 0), JSON.stringify(cc.slabs.map((x) => [x.role, x.mark, x.volume])));
    check(`${tag} the marks are unique`, new Set(cc.slabs.map((x) => x.mark)).size === cc.slabs.length);
    const cnt = await page.evaluate(() => window.__xraySearch.summarize("count where ConcreteElement = 'SUSPENDED_SLAB' or ConcreteElement = 'SLAB_ON_GRADE'").total);
    check(`${tag} the query engine sees XR_ConcreteElement.Code`, cnt === cc.slabs.filter((x) => x.role === 'SUSPENDED_SLAB' || x.role === 'SLAB_ON_GRADE').length || cnt >= cc.slabs.length, String(cnt));
    const csvc = await page.evaluate(() => window.__xrayClassify.export('csv').split('\r\n')[0]);
    check(`${tag} the CSV export has the concrete columns`, csvc.includes('XR_ConcreteElement.Mark') && csvc.includes('XR_ConcreteGeometry.Volume'));
    await shot(page, 'classify-facets.png');
  } finally {
    const real = errors.filter((e) => !/favicon/i.test(e));
    check(`${tag} zero console errors`, real.length === 0, real.slice(0, 3).join(' | '));
    await ctx.close();
  }
}

// ---------------------------------------------------------------- the table of the selected element and the EPD section

/** The left x of each column (name, value, label, meta, action) over every row of a grid must agree within 1 px. */
async function columnLefts(page, gridSelector) {
  return page.evaluate((sel) => {
    const grid = document.querySelector(sel);
    const out = {};
    for (const role of ['name', 'value', 'label', 'meta', 'action']) {
      const xs = [...grid.querySelectorAll(`.xct-row [data-role="${role}"]`)].filter((c) => c.offsetParent !== null).map((c) => Math.round(c.getBoundingClientRect().left * 10) / 10);
      out[role] = { n: xs.length, spread: xs.length ? Math.max(...xs) - Math.min(...xs) : 0 };
    }
    const g = grid.getBoundingClientRect();
    return { cols: out, overflow: grid.scrollWidth - grid.clientWidth, width: g.width };
  }, gridSelector);
}

async function checkTable(page, tag) {
  const t = '#dk-pane-classification [data-testid="classify-table"]';
  check(`${tag} the selected element has one table`, (await page.locator(t).count()) === 1);
  const groups = await page.evaluate((sel) => [...document.querySelectorAll(`${sel} .xct-grp`)].map((g) => g.textContent), t);
  check(`${tag} the model group and the facet group are in the same table`, groups.includes('From the model') && groups.includes('Facets (XR_)'), JSON.stringify(groups));
  const kinds = await page.evaluate((sel) => ({ model: document.querySelectorAll(`${sel} .xct-row[data-group="model"]`).length, facets: document.querySelectorAll(`${sel} .xct-row[data-group="facets"]`).length }), t);
  check(`${tag} the table has IFC class and facet rows`, kinds.model >= 1 && kinds.facets >= 4, JSON.stringify(kinds));
  const cls = await page.evaluate((sel) => document.querySelector(`${sel} .xct-row[data-key="ifc-class"] [data-role="value"]`)?.textContent ?? '', t);
  check(`${tag} the IFC class is a row of the "From the model" group`, /^Ifc/.test(cls), cls);
  const heads = await page.evaluate((sel) => [...document.querySelectorAll(`${sel} [role="columnheader"]`)].map((h) => h.textContent), t);
  check(`${tag} the columns are Name, Code, Label, Source, Action`, heads.join(',') === 'Name,Code,Label,Source,Action', heads.join(','));
  const lefts = await columnLefts(page, t);
  console.log(tag, 'column lefts', JSON.stringify(lefts.cols));
  check(`${tag} the left x of each column is equal across rows (within 1 px)`, Object.values(lefts.cols).every((c) => c.n >= 2 && c.spread <= 1), JSON.stringify(lefts.cols));
  // a narrow container (a phone) must not scroll sideways
  const narrow = await page.evaluate((sel) => { const g = document.querySelector(sel); const old = g.style.width; g.style.width = '330px'; const r = { overflow: g.scrollWidth - g.clientWidth, labels: [...g.querySelectorAll('[data-role="label"]')].every((c) => getComputedStyle(c).display === 'none') }; g.style.width = old; return r; }, t);
  check(`${tag} at phone width the table has no sideways scroll and drops the label column`, narrow.overflow <= 1 && narrow.labels, JSON.stringify(narrow));
}

async function runEpd(browser) {
  const tag = '[epd]';
  const { ctx, page, errors } = await open(browser, { model: 'fzk-haus' });
  const ifc = resolve(root, '../models/AC20-FZK-Haus.ifc');
  const foreign = [];
  page.on('request', (r) => { if (!/^(http:\/\/127\.0\.0\.1|blob:|data:)/.test(r.url())) foreign.push(r.url()); });
  try {
    await page.setInputFiles('#xray-open-file-input', [ifc]);
    await page.waitForFunction(() => /^Loaded \d+ elements/.test(window.__xray.app.panel.controllersRecursive().find((c) => c.property === 'status').getValue()), null, { timeout: 180000 });
    await page.waitForFunction('window.__xraySearch && window.__xraySearch.indexReady()', null, { timeout: 60000 });
    await page.locator('.xt-btn-tool[data-tool="classify"]').click();
    await page.waitForSelector('#dk-pane-classification [data-role="classify-head"]');
    await page.evaluate(() => window.__xrayClassify.classify('all'));
    const pick = await page.evaluate(() => {
      const api = window.__xrayClassify; const res = api.facets.results();
      const conc = Object.keys(res).filter((g) => res[g].Material?.code === 'CONCRETE');
      const other = Object.keys(res).find((g) => res[g].Material && res[g].Material.code !== 'CONCRETE');
      return { conc, other };
    });
    check(`${tag} the model has concrete elements`, pick.conc.length >= 2, String(pick.conc.length));
    const select = (gid) => page.evaluate((g) => { const app = window.__xray.app; app.selectIds([app.controller.model.byGlobalId.get(g)]); }, gid);
    await select(pick.conc[0]);
    await page.waitForTimeout(400);
    const epd = '#dk-pane-classification [data-testid="classify-epd"]';
    check(`${tag} the EPD section is there and says the library is empty`, /No EPD in the library/.test(await page.locator(`${epd} [data-role="epd-hint"]`).textContent()));
    // add to the library through the form
    await page.locator(`${epd} [data-testid="epd-library"] summary`).click();
    await page.locator(`${epd} [data-role="epd-add"]`).click();
    const fill = async (f, v) => page.locator(`${epd} [data-field="${f}"]`).fill(v);
    await page.locator(`${epd} [data-role="epd-save"]`).click(); // empty id: refused with a sentence
    check(`${tag} an EPD without an id is refused`, /needs an id/.test(await page.locator(`${epd} [data-role="epd-message"]`).textContent()));
    await fill('id', 'S-P-01234'); await fill('programme', 'EPD International (environdec)'); await fill('name', 'Ready-mix concrete C30/37');
    await fill('url', 'javascript:alert(1)'); await page.locator(`${epd} [data-role="epd-save"]`).click();
    check(`${tag} a javascript: URL is refused`, /https/.test(await page.locator(`${epd} [data-role="epd-message"]`).textContent()));
    await fill('url', 'https://environdec.com/library/epd1234'); await fill('declaredUnit', 'm3'); await fill('gwpA1A3', '285'); await fill('validUntil', '2020-01-01'); await fill('note', 'smoke');
    await page.locator(`${epd} [data-role="epd-save"]`).click();
    check(`${tag} the EPD is in the library`, (await page.evaluate(() => window.__xrayClassify.epd.entries().map((e) => e.id))).join() === 'S-P-01234' && (await page.locator(`${epd} [data-role="epd-library-table"] .xct-row[data-epd="S-P-01234"]`).count()) === 1);
    check(`${tag} an expired EPD is warned about in the library`, /expired on 2020-01-01/.test(await page.locator(`${epd} [data-role="epd-library-warning"]`).first().textContent()));
    // link by material
    await page.locator(`${epd} [data-role="epd-material-row"] select`).selectOption('S-P-01234');
    await page.waitForTimeout(300);
    const row = page.locator(`${epd} [data-role="epd-row"]`);
    check(`${tag} the element shows its EPD and that it comes from the material`, (await row.locator('[data-role="value"]').textContent()) === 'S-P-01234' && (await row.locator('[data-role="meta"]').textContent()) === 'material' && (await row.getAttribute('data-level')) === 'material');
    check(`${tag} the other concrete element has it too`, (await page.evaluate((g) => window.__xrayClassify.epd.of(g)?.level, pick.conc[1])) === 'material');
    check(`${tag} the EPD is warned about as expired on the element`, /expired/.test(await page.locator(`${epd} [data-role="epd-warning"]`).first().textContent()));
    check(`${tag} the URL is a link that opens in a new tab with noopener`, (await page.locator(`${epd} [data-role="epd-url"]`).getAttribute('target')) === '_blank' && /noopener/.test(await page.locator(`${epd} [data-role="epd-url"]`).getAttribute('rel')));
    const lefts = await columnLefts(page, `${epd} [data-role="epd-grid"]`);
    check(`${tag} the EPD grid columns line up`, Object.values(lefts.cols).every((c) => c.n >= 2 && c.spread <= 1), JSON.stringify(lefts.cols));
    // the element override wins over the material
    await page.evaluate(() => window.__xrayClassify.epd.upsert({ id: 'EC3-77', name: 'Rebar', declaredUnit: 'kg' }));
    await page.waitForTimeout(200);
    await page.locator(`${epd} [data-role="epd-row"] select`).selectOption('EC3-77');
    await page.waitForTimeout(300);
    check(`${tag} a per-element link wins over the material and says so`, (await row.locator('[data-role="meta"]').textContent()) === 'element' && (await row.locator('[data-role="value"]').textContent()) === 'EC3-77');
    // the colour mode shows linked and missing
    await page.evaluate(() => window.__xrayClassify.colourBy('EPD'));
    await page.waitForTimeout(400);
    const legend = await page.locator('#dk-pane-classification [data-role="colour-legend"] [data-role="legend-row"]').allTextContents();
    check(`${tag} Colour by EPD has a legend with linked, expired and missing`, legend.length === 3 && /linked/.test(legend[0]) && /missing/.test(legend[2]), JSON.stringify(legend));
    await page.evaluate(() => window.__xrayClassify.colourBy('Off'));
    await shot(page, 'classify-epd.png');
    // save to IFC and read it back in a fresh load
    const saved = await page.evaluate(async () => {
      const r = await window.__xrayIfcSave.save({ target: 'none', includeFacets: true });
      const o = window.__xrayIfcSave.lastOutputs()[0];
      const buf = new Uint8Array(await o.blob.arrayBuffer());
      let bin = ''; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
      return { name: o.name, b64: btoa(bin), files: r.files.length };
    });
    const bytes = Buffer.from(saved.b64, 'base64');
    check(`${tag} the saved IFC holds the XR_EPD set`, bytes.toString('latin1').includes("'XR_EPD'") && bytes.toString('latin1').includes('S-P-01234'));
    await page.setInputFiles('#xray-open-file-input', [{ name: 'AC20-FZK-Haus.ifc', mimeType: 'application/octet-stream', buffer: bytes }]);
    await page.waitForTimeout(500);
    await page.waitForFunction(() => /^Loaded \d+ elements/.test(window.__xray.app.panel.controllersRecursive().find((c) => c.property === 'status').getValue()), null, { timeout: 180000 });
    await page.waitForFunction('window.__xrayClassify', null, { timeout: 60000 });
    const back = await page.evaluate((g) => ({ ids: window.__xrayClassify.epd.entries().map((e) => e.id).sort(), st: window.__xrayClassify.epd.state().links, lvl: window.__xrayClassify.epd.of(g[0]) }), pick.conc);
    console.log(tag, 'read back', JSON.stringify({ ids: back.ids, materials: back.st.materials }));
    check(`${tag} saved and read back: the library, the material link and the element link come back`, back.ids.join() === 'EC3-77,S-P-01234' && back.st.materials.CONCRETE === 'S-P-01234' && back.st.elements[pick.conc[0]] === 'EC3-77' && back.lvl?.level === 'element');
    check(`${tag} no request went to a registry or any other host`, foreign.length === 0, foreign.slice(0, 3).join(' '));
  } finally {
    const real = errors.filter((e) => !/favicon/i.test(e));
    check(`${tag} zero console errors`, real.length === 0, real.slice(0, 3).join(' | '));
    await ctx.close();
  }
}

let browser;
let exitCode = 0;
try {
  await waitForServer();
  browser = await chromium.launch({ args: GL });
  // SMOKE_ONLY=facets runs just the FZK-Haus part (facets, concrete and EPD)
  if (process.env.SMOKE_ONLY !== 'facets') {
    await runDesktop(browser);
    await runPhone(browser);
  }
  await runFacets(browser);
  await runEpd(browser);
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
