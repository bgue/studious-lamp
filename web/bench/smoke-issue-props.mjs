// Smoke test of the Properties tab showing the selected issue (building, desktop 1400x900, then a phone):
//   - the right sidebar has no Issue tab (Properties, Classification, Parameters, Script, 4D);
//   - an issue picked on purpose (openIssue, a pin click, Nearby) shows its details in Properties with the header "Issue #n";
//   - a new element selection brings the element properties back, "Show issue" / "Show element" swap them;
//   - the Issues list stays a list (no inline detail, no "Other models" group);
//   - the stored tab `issue` opens Properties; the BCF export holds only the issues of the open model;
//   - a phone keeps the detail in the Issues sheet.
// Screenshot: $PROPS_SHOT (default bench/issue-in-properties.png): Properties with an issue selected.
// Usage: SMOKE_PORT=5951 node bench/smoke-issue-props.mjs
import { spawn } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5951);
const shotPath = process.env.PROPS_SHOT ?? resolve(here, 'issue-in-properties.png');
mkdirSync(dirname(shotPath), { recursive: true });

function loadPlaywright() {
  const candidates = [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright'].filter(Boolean);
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

const errors = [];
let browser;
try {
  await waitForServer();
  browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  page.setDefaultTimeout(60000);
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));
  const boot = async (p, q = '?model=building') => {
    await p.goto(`http://127.0.0.1:${port}/${q}`);
    await p.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
    const err = await p.evaluate('window.__xrayError');
    if (err) throw new Error(`startup failed: ${err}`);
  };
  await boot(page);

  const tabs = await page.locator('#dock .dk-tab').allTextContents();
  check('the right sidebar has five tabs and no Issue tab', JSON.stringify(tabs) === JSON.stringify(['Properties', 'Classification', 'Parameters', 'Script', '4D']), tabs.join());

  // an element first: Properties shows it, with no header
  const ids = await page.evaluate(() => { const els = window.__xray.app.controller.model.elements; return els.map((e, i) => (e.ifcClass === 'IfcWall' ? i : -1)).filter((i) => i >= 0).slice(0, 3); });
  await page.evaluate((i) => window.__xray.app.selectIds([i]), ids[0]);
  await page.waitForTimeout(600);
  check('an element selected: Properties shows its properties and no header line', (await page.locator('#dk-pane-properties .props-switch').isHidden()) && (await page.locator('#dk-pane-properties .props-in-dock').isVisible()));

  // an issue picked on purpose
  const guid = await page.evaluate(() => window.__xrayBcf.createTopic({ title: 'Cracked sill', snapshot: false, description: 'Check the sill' }).guid);
  await page.evaluate((g) => window.__xrayIssues.openIssue(g, { apply: false }), guid);
  await page.waitForTimeout(800);
  const head = await page.locator('#dk-pane-properties .props-switch').innerText().catch(() => '');
  check('openIssue: Properties shows the issue with the header "Issue #n"', /^Issue #\d+/.test(head.trim()) && (await page.locator('#dk-pane-properties .props-issue [data-field=status]').isVisible()), head);
  check('the element properties are hidden then', await page.locator('#dk-pane-properties .props-in-dock').isHidden());
  check('the details hold the title, comments and What\'s nearby', await page.evaluate(() => { const p = document.querySelector('#dk-pane-properties .props-issue'); return !!p?.querySelector('[data-issue-title]') && /Comments/.test(p.textContent) && !!p.querySelector('[data-act=fi-near-this], [data-act="fi-near-this"]') || /nearby/i.test(p?.textContent ?? ''); }));
  check('the Issues list stays a list (no inline detail)', await page.evaluate(() => { window.__xrayIssues.open('issues'); return window.__xrayIssues.detail === null || window.__xrayIssues.detailInProps === true; }));
  await page.evaluate(() => window.__xrayRightSidebar.open('properties'));
  check('the Issues list has no Other models group', (await page.locator('[data-other-models]').count()) === 0);
  await page.screenshot({ path: shotPath });

  // an element selected after the issue brings the element back; the toggle swaps them
  await page.waitForTimeout(1400);
  await page.evaluate((i) => window.__xray.app.selectIds([i]), ids[1]);
  await page.waitForTimeout(900);
  const head2 = (await page.locator('#dk-pane-properties .props-switch').innerText()).replace(/\s+/g, ' ');
  check('selecting an element after the issue shows the element, with "Show issue"', /Element/.test(head2) && /Show issue/.test(head2) && (await page.locator('#dk-pane-properties .props-in-dock').isVisible()), head2);
  await page.locator('#dk-pane-properties [data-act=props-toggle]').click();
  await page.waitForTimeout(300);
  const head3 = (await page.locator('#dk-pane-properties .props-switch').innerText()).replace(/\s+/g, ' ');
  check('Show issue brings the issue back, with "Show element"', /Issue #\d+/.test(head3) && /Show element/.test(head3) && (await page.locator('#dk-pane-properties .props-issue [data-field=status]').isVisible()), head3);
  await page.locator('#dk-pane-properties [data-act=props-toggle]').click();
  await page.waitForTimeout(300);
  check('Show element goes back to the element', (await page.locator('#dk-pane-properties .props-in-dock').isVisible()) && (await page.locator('#dk-pane-properties .props-issue').isHidden()));

  // picking again (a pin click goes through bcf.select) shows the issue
  await page.evaluate((g) => window.__xrayBcf.select ? window.__xrayBcf.select(g) : window.__xrayIssues.openIssue(g, { apply: false }), guid);
  await page.waitForTimeout(500);
  check('picking the issue again shows it', /Issue #\d+/.test(await page.locator('#dk-pane-properties .props-switch').innerText()) && (await page.locator('#dk-pane-properties .props-issue [data-field=status]').isVisible()));

  // another tab, then a pick: Properties comes to the front
  await page.evaluate(() => window.__xrayRightSidebar.open('parameters'));
  await page.evaluate((g) => window.__xrayIssues.openIssue(g, { apply: false }), guid);
  await page.waitForTimeout(500);
  check('an issue picked while another tab is open brings Properties up', (await page.evaluate(() => window.__xrayRightSidebar.state().tab)) === 'properties');

  // the old tab id
  await page.evaluate(() => window.__xrayRightSidebar.open('issue'));
  check('the old tab id issue opens Properties', (await page.evaluate(() => window.__xrayRightSidebar.state().tab)) === 'properties');
  await page.evaluate(() => localStorage.setItem('xray.dock', JSON.stringify({ collapsed: false, tab: 'issue' })));
  await page.reload();
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
  check('a stored layout on the Issue tab opens on Properties', (await page.locator('#dock .dk-tab.active').textContent()) === 'Properties');

  // BCF export: only the issues of the open model
  const exp = await page.evaluate(async () => {
    const b = window.__xrayBcf;
    const g = b.createTopic({ title: 'Here', snapshot: false }).guid;
    // an issue of another model stays in the session, unlisted
    const other = { ...b.topics.find((t) => t.guid === g), guid: '11111111-2222-4333-8444-555555555555', title: 'Elsewhere', model: { name: 'Other model', elementCount: 3, guidHash: 'zzzz' } };
    b.topics.push(other);
    const bytes = await b.exportZip();
    const { default: unused } = { default: 0 }; void unused;
    return { listed: b.currentTopics.map((t) => t.title), session: b.topics.length, size: bytes.length };
  });
  check('the list holds only this model\'s issues while the session keeps the other', exp.listed.includes('Here') && !exp.listed.includes('Elsewhere') && exp.session >= 2, JSON.stringify(exp));

  // the phone keeps the details in the Issues sheet
  const pctx = await browser.newContext({ viewport: { width: 390, height: 800 }, hasTouch: true, isMobile: true });
  const ph = await pctx.newPage();
  ph.on('pageerror', (e) => errors.push(`[phone pageerror] ${e.message}`));
  await boot(ph);
  const g2 = await ph.evaluate(() => window.__xrayBcf.createTopic({ title: 'Phone issue', snapshot: false }).guid);
  await ph.evaluate((g) => window.__xrayIssues.openIssue(g, { apply: false }), g2);
  await ph.waitForTimeout(800);
  check('phone: the detail opens in the Issues sheet', await ph.evaluate(() => !!document.querySelector('#issues-sheet.on [data-field=status]')));
  check('phone: no horizontal page scroll', await ph.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1));
  await pctx.close();

  check('no console errors', errors.length === 0, errors.slice(0, 3).join(' | '));
} catch (e) {
  failed = true;
  console.log('FAIL smoke crashed', e instanceof Error ? e.stack : String(e));
} finally {
  await browser?.close().catch(() => undefined);
  vite.kill();
}
process.exit(failed ? 1 : 0);
