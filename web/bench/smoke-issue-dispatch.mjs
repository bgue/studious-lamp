// Smoke test of "Plan who does what" (src/dispatch/ui.ts) on /?model=process-plant with its sample issues:
//   - it opens from the Issues menu with a line for each kind of issue; at most 8 controls on a step besides the lines of its table;
//   - a team left empty leaves its issues out; two people in a team give two walks; the settings are still there the next time it opens;
//   - Save problem downloads a problem file without assignees or descriptions; Quick plan gives a plan that keeps every rule, with its walks drawn;
//   - "A few to choose from" gives several plans; Open solution takes the file of a solver, refuses one of another problem and one that breaks a rule;
//   - Make the pages downloads a zip with a page for each walk, in the order of the plan, and an index;
//   - Read updates: what the crews reported leaves the plan or waits; a tick lets an issue go on, and can be taken back; a .bcfzip of another program is refused;
//   - it fits a phone; no console errors. Screenshots in $DP_SHOTS: dispatch-1.png ... dispatch-5.png, dispatch-phone.png.
// Usage: SMOKE_PORT=5957 node bench/smoke-issue-dispatch.mjs
import { spawn } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5957);
const shots = process.env.DP_SHOTS ?? join(tmpdir(), 'xray-dp-shots');
mkdirSync(shots, { recursive: true });
const tmp = mkdtempSync(join(tmpdir(), 'xray-dp-smoke-'));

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
const watch = (page, tag) => {
  page.on('console', (m) => { if (m.type() === 'error') errors.push(`[${tag}] ${m.text()}`); });
  page.on('pageerror', (e) => errors.push(`[${tag} pageerror] ${e.message}`));
};

let browser;
try {
  await waitForServer();
  browser = await chromium.launch({ args: ['--disable-gpu'] });
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 860 }, deviceScaleFactor: 1, acceptDownloads: true });
  const page = await ctx.newPage();
  page.setDefaultTimeout(Number(process.env.SMOKE_TIMEOUT ?? 120000));
  watch(page, 'viewer');
  await page.goto(`http://127.0.0.1:${port}/?model=process-plant`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
  const err = await page.evaluate('window.__xrayError');
  if (err) throw new Error(`startup failed: ${err}`);
  await page.evaluate(() => window.__xrayIssues.open('issues'));
  await page.locator('[data-act=fi-menu-more]').click();
  await page.locator('[data-act=fi-load-sample]').click();
  await page.waitForFunction(() => window.__xrayBcf.currentTopics.length > 50);
  const openIt = async () => {
    await page.locator('[data-act=fi-menu-more]').click();
    await page.locator('[data-act=fi-dispatch]').click();
    await page.waitForSelector('[data-dp=dialog]');
  };
  const D = (n) => page.locator(`[data-dp="${n}"]`);
  const status = () => D('status').textContent();
  const settled = async () => { await page.waitForTimeout(350); return status(); };
  const shot = (n) => page.locator('[data-dp=dialog]').screenshot({ path: join(shots, `${n}.png`) });
  const controls = () => page.evaluate(() => [...document.querySelectorAll('[data-dp=dialog] :is(input,select,button)')].filter((e) => e.getClientRects().length && !e.closest('table') && !e.closest('.dp-steps') && !e.closest('.dp-walks')).length);
  const save = async (click) => { const [d] = await Promise.all([page.waitForEvent('download'), click()]); const f = join(tmp, d.suggestedFilename()); await d.saveAs(f); return f; };
  const json = (f) => JSON.parse(readFileSync(f, 'utf8'));

  // ---- who
  await openIt();
  const first = await settled();
  check('it opens with the jobs, teams and walks counted', /^\d+ jobs, \d+ teams, \d+ walks/.test(first), first);
  const kinds = await page.evaluate(() => [...document.querySelectorAll('[data-dp=page] tr')].slice(1).map((r) => [r.cells[0].textContent, r.cells[2].querySelector('input').value]));
  check('each kind of issue has a line with its usual team', kinds.some(([k, t]) => k === 'Inspection' && t === 'QA') && kinds.some(([k, t]) => /Punch/.test(k) && t === 'Foreman'), JSON.stringify(kinds));
  await shot('dispatch-1');
  const most = [await controls()];
  await D('each-discipline').uncheck();
  check('without a team for each discipline there are two teams', / 2 teams, 2 walks/.test(await settled()), await status());
  const punch = kinds.findIndex(([k]) => /Punch/.test(k));
  await D('team').nth(punch).fill('');
  const fewer = await settled();
  await D('team').nth(punch).fill('Foreman');
  check('a kind without a team is left out', /no team \d+/.test(fewer) && fewer !== (await settled()), fewer);

  // ---- how many
  await D('next').click();
  await D('people').first().fill('0');
  const none = await settled();
  await D('people').first().fill('2');
  await D('people').nth(1).fill('2');
  check('people in a team are walks; nobody leaves its jobs out', / 1 team, 1 walk/.test(none) && / 2 teams, 4 walks/.test(await settled()), `${none} | ${await status()}`);
  await D('start').fill('the gate');
  const bad = await settled();
  await D('start').fill('12, 10');
  check('a start that is not there is told', /^Start: /.test(bad) && / 4 walks/.test(await settled()), bad);
  await shot('dispatch-2'); most.push(await controls());
  await D('divide-zones').click();
  check('zones: one walk for each team in each zone', (await settled()) !== first && (await D('zone-by').inputValue()) === 'level', await status());
  await D('divide-people').click();
  await D('hours').fill('8');

  // ---- times and what counts
  await D('next').click();
  await settled();
  check('the standard minutes of the kinds are shown', (await D('minutes').count()) >= 2, String(await D('minutes').count()));
  await D('minutes').first().fill('30');
  await D('at-a-time').fill('1.5');
  check('issues at a time is a whole number', (await D('at-a-time').getAttribute('aria-invalid')) === 'true');
  await D('at-a-time').fill('2');
  await shot('dispatch-3'); most.push(await controls());
  await D('next').click();
  await settled();
  await shot('dispatch-4'); most.push(await controls());
  const problemFile = await save(() => D('save-problem').click());
  const problem = json(problemFile);
  check('Save problem writes the problem', problem.format === 'xray-dispatch-problem/1' && problem.slots.length === 4 && problem.slots.every((s) => s.to_minute === 480) && problem.jobs.some((j) => j.work_minutes === 30), `${problem.jobs.length} jobs`);
  const people = await page.evaluate(() => [...new Set(window.__xrayBcf.currentTopics.flatMap((t) => [t.assignedTo, t.creationAuthor]).filter((x) => x && x.length > 3))]);
  check('the problem names nobody', people.every((n) => !readFileSync(problemFile, 'utf8').includes(n)), `${people.length} names looked for`);

  // ---- the quick plan
  await D('next').click();
  await page.waitForSelector('[data-dp=map] polyline', { timeout: 20000 });
  check('Quick plan: one plan, a line for each walk, its lines on the plan', (await page.locator('[data-dp^=plan-]').count()) === 1 && (await D('walk').count()) === (await page.locator('[data-dp=map] polyline').count()), `${await D('walk').count()} walks`);
  const held = await page.evaluate(() => [...document.querySelectorAll('[data-dp=nominal] tr')].slice(1).map((r) => [...r.cells].map((c) => c.textContent)));
  check('the plan is held against 2 at a time from the site office', held.length === 2 && /2 at a time from the site office, 30 min/.test(held[1][0]) && parseInt(held[1][2], 10) > parseInt(held[0][2], 10) && parseInt(held[1][1], 10) < parseInt(held[0][1], 10), JSON.stringify(held));
  await D('walk').first().click();
  check('a walk can be shown alone', (await page.evaluate(() => [...document.querySelectorAll('[data-dp=map] g[data-walk]')].filter((g) => Number(g.getAttribute('opacity')) > 0.5).length)) === 1);
  await D('walk').first().click();
  await shot('dispatch-5'); most.push(await controls());
  await D('step-3').click();
  await D('trip').fill('0');
  await D('step-5').click();
  check('another time for the trip keeps the plan and changes only what it is held against', /0 min there and back/.test(await D('nominal').textContent()) && (await D('nominal').locator('tr').nth(1).textContent()) === held[0].join(''), await D('nominal').textContent());
  await D('step-3').click();
  await D('trip').fill('30');
  await D('step-5').click();
  const solutionFile = await save(() => D('save-solution').click());
  const solution = json(solutionFile);
  check('at most 8 controls on a step besides its table', most.every((n) => n <= 8), most.join(', '));

  // ---- the pages
  const zip = await save(() => D('next').click());
  const inside = await page.evaluate(async (b) => { const m = await import('/src/bcf/zip.ts'); const f = await m.readZip(Uint8Array.from(atob(b), (c) => c.charCodeAt(0))); return Promise.all(f.map(async (x) => [x.name, new TextDecoder().decode(await x.read())])); }, readFileSync(zip).toString('base64'));
  const pages = inside.filter(([n]) => /\.html$/.test(n) && n !== 'index.html');
  check('Make the pages: a zip with a page for each list and an index', pages.length >= solution.plans[0].routes.length && inside.some(([n]) => n === 'index.html'), inside.map(([n]) => n).join(', '));
  const number = new Map(problem.jobs.map((j) => [j.id, j.number]));
  const routes = solution.plans[0].routes.map((r) => r.stops.map((s) => number.get(s.job)).join());
  const orders = pages.map(([, t]) => [...t.matchAll(/<tr id="xo-r(\d+)"/g)].map((m) => m[1]).join());
  check('the pages have the order of the plan', orders.every((x) => x && routes.some((r) => `,${r},`.includes(`,${x},`))), orders[0]);
  check('no times on the pages', pages.every(([, t]) => !/\d+ (min|h)\b/.test(t.replace(/<(script|style)[\s\S]*?<\/\1>/g, ''))));

  // ---- several plans, and the file of a solver
  await D('step-4').click();
  await D('goal-options').click();
  await D('next').click();
  await page.waitForSelector('[data-dp=map] polyline', { timeout: 20000 });
  check('A few to choose from: several plans', (await page.locator('[data-dp^=plan-]').count()) > 1, String(await page.locator('[data-dp^=plan-]').count()));
  await shot('dispatch-options');
  await D('step-4').click();
  await D('file').setInputFiles(solutionFile);
  await page.waitForFunction(() => /changed since/.test(document.querySelector('[data-dp=status]').textContent));
  check('a solution of another problem is refused, and says what to do', /both|together/.test(await status()), await status());
  await D('file').setInputFiles([problemFile, solutionFile]);
  await page.waitForSelector('[data-dp=map] polyline');
  check('with its problem file it opens', (await page.locator('[data-dp^=plan-]').count()) === 1);
  const wrong = structuredClone(solution);
  wrong.plans[0].routes[0].stops.push(wrong.plans[0].routes[1].stops[0]);
  const wrongFile = join(tmp, 'wrong.json');
  writeFileSync(wrongFile, JSON.stringify(wrong));
  await D('step-4').click();
  await D('file').setInputFiles([problemFile, wrongFile]);
  await page.waitForFunction(() => /Not allowed/.test(document.querySelector('[data-dp=page]').textContent));
  check('a plan that breaks a rule is shown as not allowed and makes no pages', await D('next').isDisabled(), (await page.locator('[data-dp^=plan-]').textContent()).slice(0, 120));

  // ---- again, and on a phone
  await page.keyboard.press('Escape');
  check('Escape closes it', (await page.locator('[data-dp=dialog]').count()) === 0);
  await openIt();
  await D('step-2').click();
  check('the settings are still there', (await D('people').first().inputValue()) === '2' && (await D('start').inputValue()) === '12, 10' && (await D('hours').inputValue()) === '8');
  await page.setViewportSize({ width: 390, height: 780 });
  await D('step-4').click();
  await D('next').click();
  await page.waitForSelector('[data-dp=nominal]', { timeout: 30000 });
  await D('nominal').scrollIntoViewIfNeeded();
  check('the table fits a phone', await page.evaluate(() => { const t = document.querySelector('[data-dp=nominal]'); return t.scrollWidth <= t.clientWidth + 1; }));
  await shot('dispatch-nominal-phone');
  await D('step-2').click();
  const over = await page.evaluate(() => { const d = document.querySelector('[data-dp=dialog]'); return [d.scrollWidth - d.clientWidth, Math.round(d.getBoundingClientRect().width)]; });
  check('it fits a phone', over[0] <= 0 && over[1] <= 390, over.join());
  await shot('dispatch-phone');

  // ---- the next plan: what the crews reported
  await page.keyboard.press('Escape');
  await page.setViewportSize({ width: 1400, height: 860 });
  await openIt();
  const jobsNow = async () => Number(/^(\d+) jobs/.exec(await settled())[1]);
  const day1 = await jobsNow();
  check('nothing waits before anything is reported', (await D('waiting').count()) === 0);
  const four = await page.evaluate(() => { const l = window.__xrayBcf.currentTopics.filter((t) => t.topicStatus === 'Open' && t.pin && ['Inspection', 'Punch'].includes(t.topicType)).slice(0, 4); return l.map((t) => ({ guid: t.guid, n: t.pinNumber, source: t.field.source, externalId: t.field.externalId })); });
  const what = [{ status: 'done' }, { status: 'notdone' }, { status: 'constrained', reason: 'material', note: 'Posts <b>950</b> high, 1100 needed' }, { status: 'question', note: 'Which side?' }];
  const day = join(tmp, 'crew-updates.json');
  writeFileSync(day, JSON.stringify({ format: 'xray-issue-updates/2', page: { title: 'Crew', made: '2027-01-11T06:00:00Z', model: 'm', viewer: 65 }, made: '2027-01-11T16:00:00Z', updates: four.map((f, i) => ({ key: `${f.source}:${f.externalId}`.toLowerCase(), ...f, ...what[i], at: '2027-01-11T12:00:00Z' })) }));
  page.on('dialog', (d) => void d.accept());
  await D('updates-file').setInputFiles(day);
  await page.waitForSelector('[data-dp=note]');
  check('Read updates says what was read in', /1 done, 1 not done, 1 constrained, 1 question/.test(await D('note').textContent()), await D('note').textContent());
  const day2 = await jobsNow();
  check('done leaves the plan, constrained and the question wait, not done stays', day2 === day1 - 3 && /reported done 1/.test(await status()) && /constrained 1/.test(await status()) && /question open 1/.test(await status()), `${day1} -> ${day2}: ${await status()}`);
  const rows = await page.evaluate(() => [...document.querySelectorAll('[data-dp=waiting] tr')].slice(1).map((r) => r.cells[1].textContent));
  check('the two that wait are listed with the reason and the note, as text', rows.length === 2 && rows.includes('Constrained: Material. Posts <b>950</b> high, 1100 needed') && rows.includes('Question. Which side?'), rows.join(' | '));
  await shot('dispatch-next');
  most.push(await controls());
  const stateOf = () => page.evaluate((g) => { const t = window.__xrayBcf.currentTopics.find((x) => x.guid === g); return `${t.topicStatus} ${t.field.psets.Constraint?.Reason ?? '-'}`; }, four[2].guid);
  const tick = page.locator('[data-dp=waiting] tr', { hasText: 'Material' }).locator('input');
  await tick.check();
  check('ticked: it is in the plan again and open', (await jobsNow()) === day2 + 1 && (await stateOf()) === 'Open -', await stateOf());
  await tick.uncheck();
  check('the tick taken back: it waits as before', (await jobsNow()) === day2 && (await stateOf()) === 'Constrained Material', await stateOf());
  await tick.check();
  await settled();
  const before = await page.evaluate(() => window.__xrayBcf.currentTopics.length);
  const alien = join(tmp, 'other.bcfzip');
  writeFileSync(alien, Buffer.from('504b0506000000000000000000000000000000000000', 'hex'));
  await D('updates-file').setInputFiles(alien);
  await page.waitForFunction(() => /did not come back/.test(document.querySelector('[data-dp=note]')?.textContent ?? ''));
  check('a file that did not come from a page is refused and the issues stay', (await page.evaluate(() => window.__xrayBcf.currentTopics.length)) === before && (await page.locator('[data-dp=waiting] tr').count()) === 2);
  // the way back of a GPS page: the crew did the one with the question
  const returned = await page.evaluate(async (g) => { const { writeFieldReturn } = await import('/src/bcf/writeField.ts'); const now = '2027-01-12T12:00:00Z'; return [...await writeFieldReturn([{ guid: g, title: 'x', status: 'Done', created: now, comments: [], photos: [], update: { status: 'done', at: now } }], { page: 'p', exported: now, sent: now, title: 'p' })]; }, four[3].guid);
  const backFile = join(tmp, 'crew-field.bcfzip');
  writeFileSync(backFile, Buffer.from(returned));
  const n3 = await jobsNow();
  await D('updates-file').setInputFiles(backFile);
  await page.waitForFunction(() => /1 issue updated/.test(document.querySelector('[data-dp=note]')?.textContent ?? ''));
  check('a .bcfzip of a page is read in too', (await jobsNow()) === n3 && (await D('waiting').count()) === 0 && /reported done 2/.test(await status()), await status());
  check('at most 8 controls here too', most.at(-1) <= 8, most.join(', '));
  const third = JSON.parse(readFileSync(day, 'utf8'));
  third.updates = third.updates.slice(2).map((u) => ({ ...u, at: '2027-01-13T12:00:00Z' }));
  writeFileSync(day, JSON.stringify(third));
  await D('updates-file').setInputFiles(day);
  await page.waitForSelector('[data-dp=waiting]');
  await page.setViewportSize({ width: 390, height: 780 });
  const wide = await page.evaluate(() => { const d = document.querySelector('[data-dp=dialog]'); return d.scrollWidth - d.clientWidth; });
  check('the waiting list fits a phone', wide <= 0, String(wide));
  await shot('dispatch-next-phone');
  check('no console errors', errors.length === 0, errors.slice(0, 3).join(' | '));
} catch (e) { failed = true; console.log(`FAIL ${e.stack ?? e}`); }
finally { await browser?.close(); vite.kill(); }
console.log(failed ? 'SMOKE FAILED' : 'SMOKE OK');
process.exit(failed ? 1 : 0);
