// Headless check for the field issue import (docs/design/field-issues.md section 9) on /?model=synth5k:
//   a generated 5,000-row CSV (tags are element names; 70% real tags, 20% unknown tags with x, y, z, 10% nothing; a planted person name):
//   the mapping is auto-detected in the dialog, the tag property is suggested, the counts in `lastImport` equal the generator's truth,
//   the console group is captured and checked (its lines, no planted person name), a re-import updates and creates nothing,
//   and the whole import stays under its time budget; fails on any console error.
// Usage: SMOKE_PORT=5915 node bench/smoke-field-import.mjs
import { spawn } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5915);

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

const errors = [];
const logs = [];
let browser;
try {
  await waitForServer();
  browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
  const page = await ctx.newPage();
  page.setDefaultTimeout(Number(process.env.SMOKE_TIMEOUT ?? 180000));
  page.on('console', (m) => { logs.push(m.text()); if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));
  await page.goto(`http://127.0.0.1:${port}/?model=synth5k`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 300000 });
  const err = await page.evaluate('window.__xrayError');
  if (err) throw new Error(`startup failed: ${err}`);

  const PERSON = 'Zebediah Plantedname';
  const gen = await page.evaluate((person) => {
    const els = window.__xray.app.loaded.model.elements;
    const count = new Map();
    for (const e of els) count.set(e.name, (count.get(e.name) ?? 0) + 1);
    const unique = els.filter((e) => e.name && count.get(e.name) === 1).map((e) => e.name);
    const q = (s) => `"${s.replace(/"/g, '""')}"`;
    const lines = ['ID,Title,Type,Status,Priority,Tag,X,Y,Z,Level,Assignee,Specialty'];
    let byTag = 0, byXyz = 0, unplaced = 0;
    const rows = 5000;
    for (let i = 0; i < rows; i++) {
      const k = i % 10;
      let tag = '', x = '', y = '', z = '';
      if (k < 7) { tag = unique[(i * 7) % unique.length]; byTag++; }
      else if (k < 9) { tag = `ZZ-${i}`; x = String(10 + (i % 40)); y = String(10 + (i % 30)); z = '1'; byXyz++; }
      else unplaced++;
      lines.push(`WO-${i},${q(`Issue ${i}, with comma`)},${i % 2 ? 'Punch' : 'RFI'},Open,${['High', 'Low'][i % 2]},${q(tag)},${x},${y},${z},Level ${i % 3},${person},${i % 3 ? 'Mechanical' : 'Electrical'}`);
    }
    return { csv: lines.join('\n') + '\n', rows, byTag, byXyz, unplaced };
  }, PERSON);
  check('generated 5,000 rows', gen.rows === 5000 && gen.byTag === 3500 && gen.byXyz === 1000 && gen.unplaced === 500, JSON.stringify({ byTag: gen.byTag, byXyz: gen.byXyz, unplaced: gen.unplaced }));

  async function importOnce(name) {
    const t0 = Date.now();
    const p = page.evaluate(([n, text]) => window.__xrayField.importFile({ name: n, text }), [name, gen.csv]);
    await page.waitForSelector('[data-field-import] [data-import=mapping]');
    const map = await page.evaluate(() => Object.fromEntries([...document.querySelectorAll('[data-field-import] [data-target]')].map((s) => [s.dataset.target, s.value])));
    await page.click('[data-field-import] [data-act=import-scan]');
    await page.waitForSelector('[data-field-import] [data-candidate]', { timeout: 120000 });
    const cand = await page.evaluate(() => [...document.querySelectorAll('[data-field-import] [data-candidate]')].map((c) => ({ p: c.dataset.candidate, on: c.querySelector('input').checked })));
    await page.click('[data-field-import] [data-act=import-go]');
    const report = await p;
    return { map, cand, report, wall: Date.now() - t0 };
  }

  const first = await importOnce('punch-2026-12-01.csv');
  const m = first.map;
  check('mapping auto-detected: ID, Title, Type, Tag, X, Y, Z, Level, Assignee', m.ID === 'externalId' && m.Title === 'title' && m.Type === 'type' && m.Tag === 'tag' && m.X === 'x' && m.Y === 'y' && m.Z === 'z' && m.Level === 'level' && m.Assignee === 'person', JSON.stringify(m));
  check('the tag property is suggested and preselected (name)', first.cand.length > 0 && first.cand[0].p === 'name' && first.cand[0].on, JSON.stringify(first.cand.slice(0, 3)));
  const r = first.report;
  check('counts equal the generator truth', r.counts.rows === 5000 && r.counts.created === 5000 && r.counts.updated === 0 && r.counts.byTag === gen.byTag && r.counts.byXyz === gen.byXyz && r.counts.unplaced === gen.unplaced && r.counts.errors === 0, JSON.stringify(r.counts));
  check('lastImport is kept for scripts', await page.evaluate(() => window.__xrayField.lastImport?.counts?.created === 5000));
  const total = r.ms.parse + r.ms.scan + r.ms.plan + r.ms.adopt;
  check('the import is under its time budget (2 s x 5 allowance for CI; this model has 5,000 elements)', total < 10000, `${Math.round(total)} ms, wall ${first.wall} ms`);
  const sum = await page.evaluate(() => { const t = window.__xrayBcf.currentTopics; return { n: t.length, people: t.filter((x) => x.assignedTo).length, authors: [...new Set(t.map((x) => x.creationAuthor))] }; });
  check('5,000 issues made; the person column was dropped; the author is unknown', sum.n === 5000 && sum.people === 0 && sum.authors.join() === 'unknown', JSON.stringify(sum));
  const group = logs.findIndex((l) => /^\[field-import\] punch-2026-12-01\.csv: 5000 rows, 5000 created, 0 updated, 0 errors/.test(l));
  check('the console group head is printed', group >= 0, logs.filter((l) => l.includes('[field-import]')).join(' | ').slice(0, 300));
  const body2 = logs.slice(group).join('\n');
  check('the group has the source, tag, placement, duplicate, level and time lines', /source "punch", format csv/.test(body2) && /anchored by tag: 3500 \(name 3500;/.test(body2) && /placed by x,y,z: 1000/.test(body2) && /unplaced: 500/.test(body2) && /duplicates updated: 0, duplicates in file: 0, not in file: 0/.test(body2) && /level: from element 0, from z 0, from file 5000, none 0/.test(body2) && !/level not in model/.test(body2) && /time: parse \d+ ms, scan \d+ ms, plan \d+ ms, adopt \d+ ms/.test(body2), body2.slice(0, 600));
  check('no planted person name in the console or the report', !logs.some((l) => l.includes(PERSON)) && !JSON.stringify(r).includes(PERSON));
  const ledger = await page.evaluate(() => (window.__xrayLedger?.events ? JSON.stringify(window.__xrayLedger.events().filter((e) => e.kind === 'issue.import')) : null));
  check('the ledger event (when the ledger is on) has no person and no title', ledger === null || (!ledger.includes('Zebediah') && !ledger.includes('Issue 1,')));

  const again = await importOnce('punch-2026-12-02.csv');
  const r2 = again.report;
  check('re-import (same source and ids) updates and creates nothing new', r2.counts.created === 0 && r2.counts.updated === 5000 && r2.counts.duplicatesInFile === 0, JSON.stringify(r2.counts));
  check('the list still has 5,000 issues', (await page.evaluate(() => window.__xrayBcf.currentTopics.length)) === 5000);
  check('the second console group says 0 created, 5000 updated', logs.some((l) => /^\[field-import\] punch-2026-12-02\.csv: 5000 rows, 0 created, 5000 updated/.test(l)));

  // the published JSON format: the sample list validates and imports; a bad file shows its problems with JSON pointers
  async function importJson(name, text) {
    const p = page.evaluate(([n, t]) => window.__xrayField.importFile({ name: n, text: t }), [name, text]);
    await page.waitForSelector('[data-field-import] [data-import=mapping]');
    const ui = await page.evaluate(() => ({
      src: document.querySelector('[data-field-import] [data-import=source]').value,
      buttons: ['import-format', 'import-schema', 'import-template'].map((a) => !!document.querySelector(`[data-field-import] [data-act=${a}]`)),
    }));
    await page.click('[data-field-import] [data-act=import-format]');
    const help = await page.evaluate(() => { const e = document.querySelector('[data-field-import] [data-import=format-help]'); return { shown: getComputedStyle(e).display !== 'none', text: e.textContent }; });
    await page.click('[data-field-import] [data-act=import-format]'); // fold the help again so the Import button stays in view
    await page.click('[data-field-import] [data-act=import-go]');
    return { ui, help, report: await p };
  }
  const sample = await page.evaluate(async () => (await fetch('/samples/process-plant-punch.json')).text());
  const ok = await importJson('process-plant-punch.json', sample);
  check('JSON sample: source name from the file, format row and help in the dialog', ok.ui.src === 'process-plant-punch' && ok.ui.buttons.every(Boolean) && ok.help.shown && ok.help.text.includes('xray-issue-import/1'), JSON.stringify(ok.ui));
  // the count of the sample file itself (it grew from 60 to 81 issues with the process plant rework)
  const nSample = JSON.parse(readFileSync(new URL('../public/samples/process-plant-punch.json', import.meta.url), 'utf8')).issues.length;
  check(`JSON sample validates: ${nSample} issues checked, none invalid`, ok.report.format === 'json' && ok.report.validation?.issues === nSample && ok.report.validation.invalid === 0 && ok.report.counts.rows === nSample, JSON.stringify(ok.report.validation));
  check('the console summary has the schema line', logs.some((l) => new RegExp(`^schema xray-issue-import/1: ${nSample} issues checked, 0 with problems`).test(l)));
  const bad = JSON.stringify({ format: 'xray-issue-import/1', source: { name: 'bad-list' }, issues: [{ externalId: 'B-1', title: 'Fine', x: 12, y: 12, z: 1 }, { externalId: 'B-2', title: 'Bad latitude', lat: 120 }, { externalId: 'B-3' }] });
  const nope = await importJson('bad-list.json', bad);
  const cols = nope.report.errors.map((e) => `${e.row} ${e.column}`);
  check('bad JSON: invalid issues are left out and listed with row and JSON pointer', nope.report.counts.rows === 1 && nope.report.validation?.invalid === 2 && cols.includes('3 /issues/1/lat') && cols.includes('4 /issues/2/title'), JSON.stringify(nope.report.validation) + cols.join('|'));
  check('the console summary counts the problems', logs.some((l) => /^schema xray-issue-import\/1: 3 issues checked, 2 with problems \(not imported\), 2 problems/.test(l)));
  check('no planted person name after the re-import either', !logs.some((l) => l.includes(PERSON)));
  check('no console errors', errors.length === 0, errors.slice(0, 5).join(' || '));
} catch (e) {
  failed = true;
  console.log('FAIL smoke crashed:', e instanceof Error ? e.stack : String(e));
} finally {
  await browser?.close();
  vite.kill();
}
process.exit(failed ? 1 : 0);
