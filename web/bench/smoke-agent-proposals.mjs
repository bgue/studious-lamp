// Headless check for the agent issue proposals (docs/design/agent-mcp.md section 6) on /?model=building: through
// window.__xrayIssues.proposals propose 3, check the "Proposed by agent (N)" segment and its rows, accept 1 (it becomes a topic
// with label agent and status Draft), discard 1 (button), click a row (applies its viewpoint), reload (1 pending survives), check
// that the BCF export holds only the accepted topic, check the per-minute cap, Accept all / Discard all, and that the author
// setting (localStorage xray.bcf.author) is never written. Fails on any console error.
// Usage: SMOKE_PORT=5792 node bench/smoke-agent-proposals.mjs
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5792);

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
let passed = 0;
function check(name, ok, detail = '') {
  if (!ok) failed = true;
  else passed++;
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`);
}

const errors = [];
let browser;
try {
  await waitForServer();
  browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 900 } });
  const page = await ctx.newPage();
  page.setDefaultTimeout(120000);
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));

  async function ready() {
    await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 180000 });
    const err = await page.evaluate('window.__xrayError');
    if (err) throw new Error(`startup failed: ${err}`);
    await page.evaluate(() => window.__xrayWork.restored());
    await page.evaluate(() => window.__xrayIssues.open('issues'));
  }

  await page.goto(`http://127.0.0.1:${port}/?model=building`);
  await ready();
  await page.evaluate(() => window.__xrayWork.reset());
  const ids = await page.evaluate(() => window.__xray.app.controller.model.elements.filter((e) => e.ifcClass.startsWith('IfcWall') || e.ifcClass.startsWith('IfcSlab') || e.ifcClass.startsWith('IfcWindow')).slice(0, 6).map((e) => e.globalId));
  check('model has elements to propose about', ids.length >= 6, `${ids.length}`);

  check('no segment while nothing is pending', await page.evaluate(() => !document.querySelector(':is(#issues-panel, #issue-detail-panel) [data-proposed-filter]')));
  const noAuthor = await page.evaluate(() => localStorage.getItem('xray.bcf.author'));

  // ---- propose 3 through the hook
  const results = await page.evaluate(async (g) => {
    const p = window.__xrayIssues.proposals;
    const out = [];
    out.push(await p.propose({ title: 'Wall clash', description: 'Two walls overlap', globalIds: [g[0], g[1]], priority: 'High', say: 'x', author: 'Mallory' }));
    out.push(await p.propose({ title: 'Slab edge', globalIds: [g[2]], say: 'x' }));
    out.push(await p.propose({ title: 'Window size', globalIds: [g[3], g[4]], priority: 'Low', type: 'Request', say: 'x' }));
    out.push(await p.propose({ title: '  wall CLASH ', globalIds: [g[1], g[0]], say: 'x' })); // deduped
    return out;
  }, ids);
  check('three proposals made', results.slice(0, 3).every((r) => r.proposalId && r.deduped === false), JSON.stringify(results.map((r) => r.pending)));
  check('identical proposal is deduped to the first id', results[3].deduped === true && results[3].proposalId === results[0].proposalId && results[3].pending === 3);
  check('project has no topics yet', await page.evaluate(() => window.__xrayBcf.topics.length === 0));

  const seg = await page.evaluate(() => document.querySelector(':is(#issues-panel, #issue-detail-panel) [data-proposed-filter]')?.textContent);
  check('segment "Proposed by agent (3)" shown', seg === 'Proposed by agent (3)', String(seg));
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-proposed-filter]');
  const rows = await page.evaluate(() => [...document.querySelectorAll(':is(#issues-panel, #issue-detail-panel) [data-proposal]')].map((r) => ({ title: r.querySelector('.is-t').textContent, accept: !!r.querySelector('[data-act=proposal-accept]'), discard: !!r.querySelector('[data-act=proposal-discard]'), img: !!r.querySelector('img') })));
  check('three rows with Accept and Discard', rows.length === 3 && rows.every((r) => r.accept && r.discard), rows.map((r) => r.title).join(' | '));
  check('Accept all and Discard all offered', await page.evaluate(() => !!document.querySelector('[data-act=proposal-accept-all]') && !!document.querySelector('[data-act=proposal-discard-all]')));

  const listed = await page.evaluate(() => window.__xrayIssues.proposals.list({}));
  check('list shows kind proposal for the three', listed.issues.length === 3 && listed.issues.every((i) => i.kind === 'proposal' && i.status === 'Draft' && i.labels.includes('agent')));
  const authors = await page.evaluate(() => window.__xrayIssues.controller.pendingProposals().map((p) => p.topic.creationAuthor));
  check('author is never taken from the agent', authors.every((a) => a === 'unknown') && (await page.evaluate(() => localStorage.getItem('xray.bcf.author'))) === noAuthor, authors.join(','));

  // ---- a row click applies the viewpoint
  await page.evaluate(() => window.__xray.app.selectIds([]));
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-proposal]:has-text("Wall clash")');
  await page.waitForTimeout(1500);
  const applied = await page.evaluate((g) => {
    const app = window.__xray.app;
    const els = app.controller.model.elements;
    return { sel: app.selection.map((i) => els[i].globalId).sort(), want: [g[0], g[1]].sort() };
  }, ids);
  check('clicking a row applies its viewpoint (selection of its elements)', JSON.stringify(applied.sel) === JSON.stringify(applied.want), applied.sel.join(','));
  await page.evaluate(() => window.__xrayBcf.clearViewpoint(true));

  // ---- accept 1 through the hook, discard 1 with the button
  const guid = await page.evaluate((id) => window.__xrayIssues.proposals.accept(id), results[0].proposalId);
  const t = await page.evaluate(() => window.__xrayBcf.topics.map((t) => ({ guid: t.guid, title: t.title, status: t.topicStatus, labels: t.labels, snap: t.viewpoints[0]?.snapshot?.length ?? 0, sel: t.viewpoints[0]?.data?.selection.length, author: t.creationAuthor, pin: t.pinNumber })));
  check('accepted proposal is a topic labelled agent, status Draft, viewpoint and snapshot kept', t.length === 1 && t[0].guid === guid && t[0].labels.join() === 'agent' && t[0].status === 'Draft' && t[0].snap > 1000 && t[0].sel === 2, JSON.stringify(t[0]));
  check('accepted topic keeps the user author ("unknown")', t[0].author === 'unknown');
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-proposal]:has-text("Slab edge") [data-act=proposal-discard]');
  const after = await page.evaluate(() => ({ pending: window.__xrayIssues.controller.pendingProposals().map((p) => p.topic.title), seg: document.querySelector(':is(#issues-panel, #issue-detail-panel) [data-proposed-filter]')?.textContent, rows: document.querySelectorAll(':is(#issues-panel, #issue-detail-panel) [data-proposal]').length }));
  check('discarded proposal is gone; tab count follows', JSON.stringify(after.pending) === JSON.stringify(['Window size']) && after.seg === 'Proposed by agent (1)' && after.rows === 1, JSON.stringify(after));

  // ---- reload: 1 pending survives
  await page.evaluate(() => window.__xrayWork.save());
  await page.reload();
  await ready();
  const rl = await page.evaluate(() => ({ pending: window.__xrayIssues.controller.pendingProposals().map((p) => [p.topic.title, p.topic.viewpoints[0].snapshot?.length > 1000]), topics: window.__xrayBcf.topics.map((t) => t.title), seg: document.querySelector(':is(#issues-panel, #issue-detail-panel) [data-proposed-filter]')?.textContent }));
  check('after reload 1 proposal is pending (with snapshot) and the accepted topic is back', rl.pending.length === 1 && rl.pending[0][0] === 'Window size' && rl.pending[0][1] && rl.topics.join() === 'Wall clash' && rl.seg === 'Proposed by agent (1)', JSON.stringify(rl));
  const dd = await page.evaluate(async (g) => (await window.__xrayIssues.proposals.propose({ title: 'window size', globalIds: [g[4], g[3]], say: 'x' })).deduped, ids);
  check('dedupe still works against a restored proposal', dd === true);

  // ---- BCF export holds only the accepted topic
  const exported = await page.evaluate(async () => {
    const { parseBcf } = await import('/src/bcf/parse.ts');
    const out = {};
    for (const v of ['2.1', '3.0']) out[v] = (await parseBcf(await window.__xrayBcf.exportZip(v))).topics.map((t) => [t.title, t.topicStatus, t.labels.join()]);
    return out;
  });
  check('BCF 2.1 and 3.0 export hold only the accepted topic', JSON.stringify(exported['2.1']) === '[["Wall clash","Draft","agent"]]' && JSON.stringify(exported['3.0']) === '[["Wall clash","Draft","agent"]]', JSON.stringify(exported));

  // ---- Accept all (button): window so far after the reload is 0 (the deduped call does not count)
  await page.evaluate(async (g) => {
    const p = window.__xrayIssues.proposals;
    await p.propose({ title: 'All A', globalIds: [g[5]], say: 'x' });
    await p.propose({ title: 'All B', globalIds: [g[0]], say: 'x' });
    window.__xrayIssues.controller.showProposed = true;
    window.__xrayIssues.controller.emit();
  }, ids);
  await page.click('[data-act=proposal-accept-all]');
  const all = await page.evaluate(() => ({ pending: window.__xrayIssues.controller.pendingProposals().length, topics: window.__xrayBcf.topics.map((t) => [t.title, t.topicStatus, t.labels.join()]) }));
  check('Accept all turns every pending proposal into a Draft topic labelled agent', all.pending === 0 && all.topics.length === 4 && all.topics.every((t) => t[1] === 'Draft' && t[2] === 'agent'), JSON.stringify(all.topics.map((t) => t[0])));

  // ---- the cap: 2 used in this minute, so 8 more are allowed, then limit
  const cap = await page.evaluate(async (g) => {
    const p = window.__xrayIssues.proposals;
    const out = [];
    for (let i = 0; i < 9; i++) out.push(await p.propose({ title: `Cap ${i}`, globalIds: [g[i % 6]], description: String(i), say: 'x' }));
    return out.map((r) => r.code ?? (r.deduped ? 'dedupe' : 'ok'));
  }, ids);
  check('cap: 10 proposals per minute, then limit', cap.slice(0, 8).every((c) => c === 'ok') && cap[8] === 'limit', cap.join(','));
  const limitMsg = await page.evaluate(async () => (await window.__xrayIssues.proposals.propose({ title: 'Cap again', say: 'x' })).message);
  check('limit message is clear', /per minute/.test(limitMsg), limitMsg);

  // ---- Discard all (button)
  await page.evaluate(() => { window.__xrayIssues.controller.showProposed = true; window.__xrayIssues.controller.emit(); });
  const nPending = await page.evaluate(() => window.__xrayIssues.controller.pendingProposals().length);
  await page.click('[data-act=proposal-discard-all]');
  const gone = await page.evaluate(() => ({ n: window.__xrayIssues.controller.pendingProposals().length, seg: !!document.querySelector(':is(#issues-panel, #issue-detail-panel) [data-proposed-filter]'), topics: window.__xrayBcf.topics.length }));
  check('Discard all clears the pending list and hides the segment; topics untouched', gone.n === 0 && !gone.seg && gone.topics === 4 && nPending === 8, `${nPending} were pending`);

  check('xray.bcf.author never written', (await page.evaluate(() => localStorage.getItem('xray.bcf.author'))) === noAuthor);
  check('no console errors', errors.length === 0, errors.slice(0, 3).join(' | '));
} catch (e) {
  failed = true;
  console.log('ERROR', e instanceof Error ? e.stack ?? e.message : e);
} finally {
  await browser?.close();
  vite.kill();
}
console.log(`${passed} passed${failed ? ', FAILED' : ''}`);
process.exit(failed ? 1 : 0);
