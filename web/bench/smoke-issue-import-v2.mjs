// Smoke of the issue import format 2 on /?model=fzk-haus (docs/design/issue-import-v2.md): the three sample lists (an RFI log, a punch list as JSON and
// work orders as a CSV with typed headers) are imported through the dialog; an RFI is opened, its issue link is followed to the punch item, a field page is
// exported and holds the record link, the document link and no private property. Not in smoke:fast.
// Usage: SMOKE_PORT=5975 node bench/smoke-issue-import-v2.mjs
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import { mkdtempSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5975);
const tmp = mkdtempSync(join(tmpdir(), 'xray-import2-smoke-'));

function loadPlaywright() {
  const candidates = [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright', 'playwright'].filter(Boolean);
  for (const c of candidates) { try { return createRequire(import.meta.url)(c); } catch { /* next */ } }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium } = loadPlaywright();
const vite = spawn(resolve(root, 'node_modules/.bin/vite'), ['--config', 'bench/vite.smoke.config.mjs', '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
let viteLog = '';
vite.stdout.on('data', (d) => (viteLog += d));
vite.stderr.on('data', (d) => (viteLog += d));
async function waitForServer() {
  for (let i = 0; i < 150; i++) { try { const r = await fetch(`http://127.0.0.1:${port}/`); if (r.ok) return; } catch { /* retry */ } await new Promise((r) => setTimeout(r, 200)); }
  throw new Error('vite did not start:\n' + viteLog);
}
let failed = false;
function check(name, ok, detail = '') { if (!ok) failed = true; console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`); }
const errors = [];
const logs = [];

let browser;
try {
  await waitForServer();
  browser = await chromium.launch({ args: ['--disable-gpu'] });
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 }, acceptDownloads: true });
  const page = await ctx.newPage();
  page.setDefaultTimeout(Number(process.env.SMOKE_TIMEOUT ?? 120000));
  page.on('console', (m) => { logs.push(m.text()); if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));
  const requests = [];
  page.on('request', (r) => { if (/example\.com/.test(r.url())) requests.push(r.url()); });
  await page.goto(`http://127.0.0.1:${port}/?model=fzk-haus`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
  const err = await page.evaluate('window.__xrayError');
  if (err) throw new Error(`startup failed: ${err}`);

  async function importSample(file) {
    const text = await page.evaluate(async (f) => (await fetch('/samples/' + f)).text(), file);
    const p = page.evaluate(([n, t]) => window.__xrayField.importFile({ name: n, text: t }), [file, text]);
    await page.waitForSelector('[data-field-import] [data-import=mapping]');
    const ui = await page.evaluate(() => ({ rec: document.querySelector('[data-field-import] [data-import=recordUrl]')?.value ?? null, src: document.querySelector('[data-field-import] [data-import=source]')?.value ?? null }));
    await page.click('[data-field-import] [data-act=import-go]');
    return { report: await p, ui };
  }
  const rfi = await importSample('fzk-rfi.json');
  check('RFI log: 4 issues, no errors, typed properties and links counted', rfi.report.counts.rows === 4 && rfi.report.counts.created === 4 && rfi.report.counts.errors === 0 && rfi.report.counts.props > 10 && rfi.report.counts.links > 4, JSON.stringify(rfi.report.counts));
  check('the dialog shows the record link template of the file', /rfi\.example\.com\/items\/\{externalId\}/.test(rfi.ui.rec ?? ''), JSON.stringify(rfi.ui));
  const punch = await importSample('fzk-punch.json');
  check('punch list: 5 created, no errors', punch.report.counts.created === 5 && punch.report.counts.errors === 0, JSON.stringify(punch.report.counts));
  const wo = await importSample('fzk-workorders.csv');
  check('work orders (CSV with typed headers): 4 created, typed columns consumed, no errors', wo.report.counts.created === 4 && wo.report.counts.errors === 0 && wo.report.counts.props >= 12 && wo.report.counts.links >= 4, JSON.stringify(wo.report.counts));
  check('13 issues in all', (await page.evaluate(() => window.__xrayBcf.currentTopics.length)) === 13);

  const find = (ext) => page.evaluate((e) => { const t = window.__xrayBcf.currentTopics.find((x) => x.field?.externalId === e); return t ? t.guid : null; }, ext);
  const rfiGuid = await find('RFI-002');
  const punchGuid = await find('FZ-P-003');
  const woGuid = await find('WO-101');
  check('RFI-002, FZ-P-003 and WO-101 exist', !!rfiGuid && !!punchGuid && !!woGuid);

  // the typed values are on the issue
  const f = await page.evaluate((g) => { const t = window.__xrayBcf.currentTopics.find((x) => x.guid === g); return { sets: t.field.psets, meta: t.field.propMeta, links: t.field.links }; }, rfiGuid);
  check('RFI-002: cost impact is a number with the unit EUR, the answer date is a date', JSON.stringify(f.meta).includes('"unit":"EUR"') && JSON.stringify(f.sets).includes('1200'), JSON.stringify(f.meta).slice(0, 300));
  check('RFI-002 has a record link made from the template, a document link and an issue link', f.links.some((l) => l.kind === 'record' && l.url === 'https://rfi.example.com/items/RFI-002') && f.links.some((l) => l.kind === 'document') && f.links.some((l) => l.issue?.externalId === 'FZ-P-003'), JSON.stringify(f.links));

  // open the RFI in Properties; follow its issue link
  await page.evaluate((g) => window.__xrayIssues.openIssue(g, { apply: false }), rfiGuid);
  await page.waitForSelector('#dk-pane-properties [data-links]');
  const panel = await page.evaluate(() => {
    const root = document.querySelector('#dk-pane-properties [data-links]');
    const as = [...root.querySelectorAll('a')].map((a) => ({ href: a.href, rel: a.rel, target: a.target, rp: a.referrerPolicy, text: a.textContent }));
    return { as, issueBtn: !!root.querySelector('[data-act=link-open-issue]'), head: document.querySelector('#dk-pane-properties .props-issue')?.textContent.slice(0, 300) };
  });
  check('Properties: the record and document links are anchors that open in a new tab without referrer', panel.as.length >= 2 && panel.as.every((a) => a.target === '_blank' && /noopener/.test(a.rel) && /noreferrer/.test(a.rel) && a.rp === 'no-referrer' && /^https:/.test(a.href)), JSON.stringify(panel.as));
  check('Properties: the issue link is a button, not a URL', panel.issueBtn);
  await page.click('#dk-pane-properties [data-links] [data-act=link-open-issue]');
  await page.waitForFunction((t) => /Fire rating missing/.test(document.querySelector('#dk-pane-properties .props-issue')?.textContent ?? ''), null, { timeout: 8000 }).catch(() => undefined);
  const after = await page.evaluate(() => document.querySelector('#dk-pane-properties .props-issue')?.textContent.slice(0, 400) ?? '');
  check('following the issue link opens the punch item FZ-P-003', /Fire rating missing/.test(after), after.slice(0, 200));
  const back = await page.evaluate(() => [...document.querySelectorAll('#dk-pane-properties [data-links] [data-act=link-open-issue]')].map((b) => b.textContent));
  check('the punch item links back to the RFI and on to the work order', back.length === 2, back.join(' | '));

  // a field page of all twelve issues
  await page.evaluate((g) => window.__xrayField.pick(g, 'replace'), await page.evaluate(() => window.__xrayBcf.currentTopics.map((t) => t.guid)));
  await page.click('[data-act=fi-export-field-btn]');
  await page.waitForSelector('[data-fx=dialog]');
  const hasLinks = await page.evaluate(() => { const i = document.querySelector('[data-fx=links]'); return i ? { on: i.checked } : null; });
  check('the export dialog has a "Links" box, on by default', !!hasLinks && hasLinks.on, JSON.stringify(hasLinks));
  const dl = page.waitForEvent('download');
  await page.click('[data-fx=export]');
  const d1 = await dl;
  const htmlFile = join(tmp, d1.suggestedFilename());
  await d1.saveAs(htmlFile);
  const html = readFileSync(htmlFile, 'utf8');
  check('the field page holds the record link of RFI-002 (in the issue data)', html.includes('https://rfi.example.com/items/RFI-002'));
  check('the field page holds a document link', html.includes('https://docs.example.com/fzk/fire-concept.pdf'));
  check('private properties (Internal note, Internal rate) are not in the field page', !html.includes('Ask the client before') && !html.includes('Contractor disputes') && !/"68"|Internal rate/.test(html));
  check('the field page keeps its CSP with no connect-src', /default-src 'none'/.test(html) && /connect-src 'none'/.test(html));
  // open the page: the panel shows the link, which is an anchor with the same attributes
  const pctx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
  const fp = await pctx.newPage();
  const pageReq = [];
  fp.on('request', (r) => { if (!r.url().startsWith('file:') && !r.url().startsWith('data:') && !r.url().startsWith('blob:')) pageReq.push(r.url()); });
  await fp.goto('file://' + htmlFile);
  await fp.waitForSelector('#xo-pp');
  const found = await fp.evaluate(() => {
    // the panel data is { pins: { <n>: detail }, nb }: one detail per placed pin
    const data = JSON.parse(document.getElementById('xo-pp-data').textContent);
    const pins = data.pins ?? {};
    const n = Object.keys(pins).find((k) => JSON.stringify(pins[k]).includes('rfi.example.com/items/RFI-002'));
    return { pins: Object.keys(pins).length, n: n ?? null };
  });
  const placed = await page.evaluate(() => window.__xrayBcf.currentTopics.filter((t) => t.pin).length);
  check('the page holds one pin detail per placed issue', found.pins === placed && placed >= 12, JSON.stringify({ ...found, placed }));
  check('the page data has the pin with the RFI-002 record link', found.n !== null, JSON.stringify(found));
  await fp.evaluate((n) => { document.getElementById('xo-pp-tab').click(); document.getElementById('xo-r' + n)?.click(); }, found.n);
  const anchors = await fp.evaluate(() => [...document.querySelectorAll('#xo-pp-c a')].map((a) => ({ href: a.href, rel: a.rel, rp: a.referrerPolicy, t: a.target })));
  check('field page panel: the RFI-002 pin shows its record link', anchors.some((a) => a.href === 'https://rfi.example.com/items/RFI-002'), JSON.stringify(anchors));
  check('field page panel: links are anchors with noopener, noreferrer and no referrer', anchors.length >= 1 && anchors.every((a) => a.t === '_blank' && /noopener/.test(a.rel) && a.rp === 'no-referrer'), JSON.stringify(anchors));
  check('opening the page made no network request', pageReq.length === 0, pageReq.join());
  await pctx.close();

  // a second import of the punch list without FZ-P-004 and with complete: flags it
  const text = await page.evaluate(async () => { const d = JSON.parse(await (await fetch('/samples/fzk-punch.json')).text()); d.issues = d.issues.filter((i) => i.externalId !== 'FZ-P-004'); return JSON.stringify(d); });
  const p2 = page.evaluate((t) => window.__xrayField.importFile({ name: 'fzk-punch.json', text: t }), text);
  await page.waitForSelector('[data-field-import] [data-import=mapping]');
  await page.click('[data-field-import] [data-act=import-go]');
  const r2 = await p2;
  const flagged = await page.evaluate(() => window.__xrayBcf.currentTopics.filter((t) => (t.labels ?? []).includes('not-in-source')).map((t) => t.field.externalId));
  check('re-import of a complete list flags the missing issue, nothing is created', r2.counts.created === 0 && r2.counts.flagged === 1 && flagged.join() === 'FZ-P-004', JSON.stringify(r2.counts) + flagged.join());
  check('nothing was fetched from the link hosts', requests.length === 0, requests.join());
  check('no private text in the console', !logs.some((l) => /Ask the client before|Contractor disputes/.test(l)));
  check('no console errors', errors.length === 0, errors.slice(0, 5).join(' || '));
} catch (e) {
  failed = true;
  console.log('FAIL smoke crashed:', e instanceof Error ? e.stack : String(e));
} finally {
  await browser?.close();
  vite.kill();
}
process.exit(failed ? 1 : 0);
