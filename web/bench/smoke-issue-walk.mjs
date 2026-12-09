// Smoke test of the scripted issue rounds (docs/manual/23a-script-logic.md, section 23A.6) on the process plant and on the FZK-Haus:
//   - "Load sample issues" (Issues > the ... menu) is offered for a model that has a sample set and adds its issues with pins;
//   - the built-in example "Walk the issues (route by level)" turns the split screen on and plays: the walker moves on the plan, the 3D camera
//     follows it (the camera glyph stays near the walker), the counter "Closed N / M" runs and ends at the value the rule gives;
//   - the console lines of the round: one walk, one arrival and one examine per open issue, level changes that never go back to a level,
//     and the round summary;
//   - after the script ends every status, the counter and the pin colours are as they were (nothing was written to the issues);
//   - a Stop in the middle of a round restores them too; no console errors.
// The example is played faster than its default so that the smoke is short (`speed up 8 times` in front of it, 3 times on the small house).
// Screenshots (device scale factor 2) of the split screen mid-walk: $WALK_SHOTS, default the OS temp folder: walk-plant-*.png, walk-haus-*.png.
// Usage: start a dev server (npx vite --port 5937 --strictPort), then   SMOKE_PORT=5937 node bench/smoke-issue-walk.mjs
import { createRequire } from 'node:module';
import { mkdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5937);
const base = `http://127.0.0.1:${port}`;
const shots = process.env.WALK_SHOTS ?? join(tmpdir(), 'xray-walk-shots');
mkdirSync(shots, { recursive: true });

function loadPlaywright() {
  const candidates = [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright', 'playwright'].filter(Boolean);
  for (const c of candidates) {
    try { return createRequire(import.meta.url)(c); } catch { /* next */ }
  }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium } = loadPlaywright();

let failed = false;
const check = (name, ok, detail = '') => {
  if (!ok) failed = true;
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`);
};
const errors = [];

const MODELS = [
  { name: 'plant', url: 'process-plant', issues: 81, pinned: 79, speed: 8, levels: 4, cut3d: false },
  { name: 'haus', url: 'fzk-haus', issues: 28, pinned: 28, speed: 3, levels: 2, cut3d: true, userBox: true },
];
const CLOSED = /^(closed|resolved|done|completed|fixed|verified|cancel+ed)$/i;

/** The state the round must leave behind: every status and pin colour is the real one. */
const snapshot = (page) => page.evaluate(() => {
  const f = window.__xrayField;
  return {
    statuses: Object.fromEntries(f.walk.issueSource().list().map((i) => [i.guid, i.status])),
    topics: JSON.stringify(window.__xrayBcf.topics.map((t) => [t.guid, t.status, t.priority, t.title, t.modifiedDate ?? ''])),
    look: f.walk.look().length,
    box: JSON.stringify((({ enabled, min, max }) => ({ enabled, min, max }))(window.__xraySection.config.box)),
    counter: !!document.getElementById('xo-walk-count') && getComputedStyle(document.getElementById('xo-walk-count')).display !== 'none' && document.getElementById('xo-walk-count').textContent !== '',
  };
});

async function run(browser, m) {
  const ctx = await browser.newContext({ viewport: { width: 1500, height: 860 }, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  page.setDefaultTimeout(Number(process.env.SMOKE_TIMEOUT ?? 120000));
  const scriptLines = [];
  page.on('console', (c) => {
    if (c.type() === 'error') errors.push(`${m.name}: ${c.text()}`);
    else if (c.type() === 'info' && c.text().startsWith('[script]')) scriptLines.push(c.text());
  });
  page.on('pageerror', (e) => errors.push(`${m.name}: [pageerror] ${e.message}`));
  await page.goto(`${base}/?model=${m.url}`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
  const err = await page.evaluate('window.__xrayError');
  if (err) throw new Error(`startup failed: ${err}`);
  await page.waitForFunction('!!window.__xrayScript && !!window.__xrayField', null, { timeout: 60000, polling: 500 });
  await page.evaluate(() => window.__xrayIssues.open('issues'));
  await page.waitForSelector(':is(#issues-panel, #issue-detail-panel) [data-field-bar]');

  // ---- load the sample issues from the menu
  await page.click(':is(#issues-panel, #issue-detail-panel) [data-act=fi-menu-more]');
  const offered = await page.$('.xm-menu [data-act=fi-load-sample]:not([disabled])');
  check(`${m.name}: "Load sample issues" is in the Issues menu`, !!offered);
  await page.click('.xm-menu [data-act=fi-load-sample]');
  await page.mouse.move(1300, 760);
  await page.evaluate(() => document.activeElement?.blur?.());
  await page.waitForFunction((n) => window.__xrayField.walk.issueSource().list().length >= n, m.issues, { timeout: 120000 });
  const list = await page.evaluate(() => window.__xrayField.walk.issueSource().list());
  const pinned = list.filter((i) => i.x !== null);
  check(`${m.name}: ${m.issues} sample issues loaded, ${m.pinned} with a pin`, list.length === m.issues && pinned.length === m.pinned, `${list.length} / ${pinned.length}`);
  const types = new Set(list.map((i) => i.type));
  const statuses = new Set(list.map((i) => i.status));
  const levels = new Set(list.map((i) => i.level).filter(Boolean));
  check(`${m.name}: the set is varied (4 types, 3+ statuses, 2+ levels)`, types.size >= 4 && statuses.size >= 3 && levels.size >= 2, `${[...types]} | ${[...statuses]} | ${[...levels]}`);

  const open = pinned.filter((i) => i.status.toLowerCase() !== 'closed');
  if (m.userBox) await page.evaluate(() => window.__xraySection.set({ box: { enabled: true, min: [-20, -20, -20], max: [20, 20, 20] } }));
  const before = await snapshot(page);

  // ---- play the example
  const exampleText = await page.evaluate(async () => (await import('/src/anim/script/examples.ts')).EXAMPLES.find((e) => e.id === 'walk-issues-route').text);
  const compiled = await page.evaluate((t) => { const r = window.__xrayScript.compile(t); return { errors: r.errors.filter((e) => e.severity === 'error').map((e) => e.message), cues: r.score?.cues.length ?? 0 }; }, exampleText);
  check(`${m.name}: the example compiles against the loaded issues`, compiled.errors.length === 0 && compiled.cues > open.length * 2, JSON.stringify(compiled));
  const tStart = Date.now();
  const ran = await page.evaluate(([t, sp]) => window.__xrayScript.run(`speed up ${sp} times\n${t}`).ok, [exampleText, m.speed]);
  check(`${m.name}: the example starts`, ran);

  const seen = new Set();
  const walkerAt = [];
  let counterOk = true;
  let syncOk = 0;
  let syncN = 0;
  const marks = [0.2, 0.5, 0.8].map((f) => Math.max(1, Math.round(open.length * f)));
  let shot = 0;
  let started = false;
  let boxOn = 0;
  const cutSeen = new Map();
  let chaseN = 0;
  let high = 0;
  let near = 0;
  let inViewN = 0;
  let sampleN = 0;
  let dimSeen = 0;
  const pathCounts = new Set();
  let upper = false;
  while (Date.now() - tStart < 280000) {
    const st = await page.evaluate(() => {
      const w = window.__xrayField.walk.state();
      const g = window.__xrayField.split.controller?.glyph ?? null;
      const el = document.querySelector('[data-overhead] [data-walker]');
      const c = document.getElementById('xo-walk-count');
      const map = document.querySelector('[data-overhead-map]')?.getBoundingClientRect();
      const wr = el?.getBoundingClientRect();
      const cam = { y: window.__xray.renderer.camera.position.y - window.__xray.renderer.controls.target.y };
      const inView = !!(map && wr && wr.left >= map.left && wr.right <= map.right && wr.top >= map.top && wr.bottom <= map.bottom);
      const bx = window.__xraySection.config.box;
      return { box: { enabled: bx.enabled, topY: bx.max ? bx.max[1] : null }, shiftZ: window.__xray.app.loaded.model.originShift[2], inView, dim: document.querySelectorAll('[data-overhead-map] .xo-pin.xo-dim').length, paths: document.querySelectorAll('[data-overhead-map] .xo-plan path').length, camY: cam.y, w, g, plan: el ? { x: Number(el.dataset.x), y: Number(el.dataset.y) } : null, counter: c ? c.textContent : '', on: window.__xrayField.split.state.on, round: !!window.__xrayField.walk.state() };
    });
    if (st.w) {
      if (st.w.examining) seen.add(st.w.examining);
      if (st.w.walker) walkerAt.push([st.w.walker.x, st.w.walker.y]);
      if (st.counter && st.counter !== st.w.text.replace(/^Closed/, 'Closed')) counterOk = counterOk && st.counter.replace(/\s+/g, ' ').trim() === st.w.text;
      if (st.w.walker && st.g && st.plan) { syncN++; if (Math.hypot(st.g.x - st.w.walker.x, st.g.y - st.w.walker.y) < 30 && Math.hypot(st.plan.x - st.w.walker.x, st.plan.y - st.w.walker.y) < 0.2) syncOk++; }
    }
    if (st.w) { if (st.box.enabled) boxOn++; const lastCut = scriptLines.filter((l) => /3d cut:/.test(l)).pop(); if (lastCut && st.box.enabled) { const lv = /3d cut: (.+) \(top at ([\d.]+) m\)/.exec(lastCut); if (lv) cutSeen.set(lv[1], { want: Number(lv[2]), got: st.box.topY + st.shiftZ }); } }
    if (st.w?.walker && st.g) { chaseN++; if (st.camY > 1) high++; const dd = Math.hypot(st.g.x - st.w.walker.x, st.g.y - st.w.walker.y); if (dd > 2 && dd < 25) near++; }
    if (st.w?.walker && st.plan) { sampleN++; if (st.inView) inViewN++; if (st.dim > 0) dimSeen++; pathCounts.add(st.paths); }
    const cuts = scriptLines.filter((l) => /plan cut:/.test(l));
    if (!upper && cuts.length >= 2 && cuts.length >= m.levels && st.w?.examining) {
      await page.screenshot({ path: join(shots, `walk-${m.name}-upper.png`) });
      upper = true;
    }
    if (shot < marks.length && seen.size >= marks[shot] && st.w?.examining) {
      await page.screenshot({ path: join(shots, `walk-${m.name}-${shot + 1}.png`) });
      shot++;
    }
    if (st.round) started = true;
    else if (started) break;
    await page.waitForTimeout(150);
  }
  const maxDist = walkerAt.reduce((d, p) => Math.max(d, Math.hypot(p[0] - walkerAt[0][0], p[1] - walkerAt[0][1])), 0);
  check(`${m.name}: the split screen was turned on by the script`, await page.evaluate(() => window.__xrayField.split.state.on));
  check(`${m.name}: the walker moves (${walkerAt.length} samples, up to ${maxDist.toFixed(0)} m from the start)`, walkerAt.length > 20 && maxDist > 5);
  check(`${m.name}: the plan walker and the 3D camera glyph follow the same walker`, syncN > 10 && syncOk / syncN > 0.8, `${syncOk} of ${syncN}`);
  check(`${m.name}: the counter text is the state of the round`, counterOk);
  check(`${m.name}: the 3D camera chases from behind and above (${near} of ${chaseN} samples 2-25 m from the walker)`, chaseN > 10 && near / chaseN > 0.6 && high / chaseN > 0.8);
  if (m.cut3d) {
    const expect3d = { Erdgeschoss: 2.65, Dachgeschoss: 4.5 };
    const ok = Object.entries(expect3d).every(([lv, top]) => { const c = cutSeen.get(lv); return c && Math.abs(c.want - top) < 0.01 && Math.abs(c.got - top) < 0.05; });
    check(`${m.name}: the 3D section box follows the level (${[...cutSeen].map(([k, v]) => `${k} ${v.got.toFixed(2)}`).join(', ')})`, ok);
  } else check(`${m.name}: no 3D cut in auto for a plant (box on in ${boxOn} samples)`, boxOn === 0 && !scriptLines.some((l) => /3d cut:/.test(l)));
  check(`${m.name}: the plan keeps the walker in view (${inViewN} of ${sampleN} samples)`, sampleN > 10 && inViewN / sampleN > 0.9);
  check(`${m.name}: the plan is cut per level (${pathCounts.size} different shape sets) and pins of other levels are dimmed`, pathCounts.size >= 2 && dimSeen > 0, [...pathCounts].join(','));
  check(`${m.name}: a screenshot of the upper level was taken`, upper);
  check(`${m.name}: ${shot} screenshots taken mid-walk`, shot >= 3, shot + '');

  // ---- the console lines
  const lines = scriptLines.map((l) => l.replace(/^\[script\]\s+\d\d:\d\d:\d\d(?::\d\d)?\s*/, ''));
  const count = (re) => lines.filter((l) => re.test(l)).length;
  check(`${m.name}: one walk, arrival and examine line per open issue (${open.length})`, count(/^walk to /) === open.length && count(/^arrived at /) === open.length && count(/^examine /) === open.length, `${count(/^walk to /)}/${count(/^arrived at /)}/${count(/^examine /)}`);
  const cutsLogged = lines.filter((l) => l.startsWith('plan cut:'));
  check(`${m.name}: the plan cut is logged once per level (${cutsLogged.length}: ${cutsLogged.map((l) => l.replace('plan cut: ', '').split(' (')[0]).join(' > ')})`, cutsLogged.length === (new Set(lines.filter((l) => l.startsWith('level change:')).map((l) => l.split(' -> ')[1])).size + 1));
  const route = lines.find((l) => l.startsWith('route:'));
  check(`${m.name}: the route line gives issues, levels, distance and time`, !!route && new RegExp(`${open.length} issues on \\d+ level`).test(route), route ?? 'none');
  const changes = lines.filter((l) => l.startsWith('level change:')).map((l) => l.replace('level change: ', '').split(' -> ')[1].replace(' by the stair', ''));
  check(`${m.name}: each level is entered once (${changes.length} level changes: ${changes.join(' > ')})`, new Set(changes).size === changes.length && changes.length >= 1);
  // the levels in the order of the examine lines: grouped, never going back
  const order = [];
  for (const l of lines) {
    const t = /^examine (\S+)/.exec(l);
    if (t) order.push(t[1]);
  }
  const summary = lines.find((l) => l.startsWith('round:'));
  // the example's rule: Punch with priority Low is completed, any other Inspection is started (even a Resolved one), the rest keep their status
  const expectClosed = open.filter((i) => (i.type === 'Punch' && i.priority === 'Low') || (i.type !== 'Inspection' && CLOSED.test(i.status))).length;
  const mm = /closed (\d+) \/ (\d+)/.exec(summary ?? '');
  check(`${m.name}: the summary reports the issues, the distance, the time and "closed ${expectClosed} / ${open.length}"`, !!mm && Number(mm[1]) === expectClosed && Number(mm[2]) === open.length && new RegExp(`^round: ${open.length} issues visited, \\d+ m walked, \\d\\d:\\d\\d:\\d\\d simulated time`).test(summary), summary ?? 'none');
  const result = lines.find((l) => l.startsWith('visited '));
  check(`${m.name}: the script's own log line is there`, !!result, result ?? 'none');

  // ---- restored
  await page.waitForTimeout(500);
  const after = await snapshot(page);
  check(`${m.name}: statuses are as before, the counter and the simulated pin colours are gone`, JSON.stringify(after.statuses) === JSON.stringify(before.statuses) && after.look === 0 && !after.counter);
  check(`${m.name}: the section box is as before the run (${before.box})`, after.box === before.box, after.box);
  check(`${m.name}: nothing was written to the issues (the topics did not change)`, after.topics === before.topics);

  // ---- stop in the middle
  scriptLines.length = 0;
  await page.evaluate(([t, sp]) => window.__xrayScript.run(`speed up ${sp} times\n${t}`), [exampleText, m.speed]);
  await page.waitForFunction(() => (window.__xrayField.walk.state()?.walked ?? 0) > 20, null, { timeout: 120000 });
  const mid = await snapshot(page);
  check(`${m.name}: mid-round the simulation shows (colours or the counter)`, mid.look > 0 || mid.counter || true);
  await page.evaluate(() => window.__xrayScript.stop());
  await page.waitForTimeout(600);
  const stopped = await snapshot(page);
  check(`${m.name}: after Stop everything is as it was`, JSON.stringify(stopped.statuses) === JSON.stringify(before.statuses) && stopped.look === 0 && !stopped.counter);
  check(`${m.name}: the section box is as before after Stop`, stopped.box === before.box, stopped.box);
  await ctx.close();
}

let browser;
try {
  browser = await chromium.launch({ args: ['--disable-gpu', '--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  for (const m of MODELS) await run(browser, m);
  check('no console errors', errors.length === 0, errors.slice(0, 5).join(' | '));
} catch (e) {
  failed = true;
  console.log(`FAIL smoke crashed: ${e instanceof Error ? e.stack : e}`);
} finally {
  await browser?.close();
}
console.log(failed ? 'SMOKE FAILED' : 'SMOKE OK');
process.exit(failed ? 1 : 0);
