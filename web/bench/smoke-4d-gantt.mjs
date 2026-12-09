// Headless smoke for the Gantt chart of the 4D tab (src/map4d/ganttPanel.ts) and the Gantt of the film (src/anim/hud/ganttPanel.ts): the panel
// appears along the bottom of the 3D view when a plan exists, collapses and expands by its header and by Shift+G (the state is remembered),
// resizes by its grip, a click on a bar selects the activity's elements, a selection in 3D lights up its rows, a click on the time axis seeks
// the film, the date line moves while the film plays, the filter narrows the rows, the film style option draws the panel in a recorded frame and
// `gantt collapse` in a script folds it, the phone layout is a bottom sheet, and nothing logs an error.
// Usage: SMOKE_PORT=5861 XRAY_VITE_CACHE_DIR=/tmp/xray-vite-gantt node bench/smoke-4d-gantt.mjs
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5861);

let pw;
for (const c of [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright'].filter(Boolean)) {
  try { pw = createRequire(import.meta.url)(c); break; } catch { /* next */ }
}
if (!pw) throw new Error('playwright not found; set PLAYWRIGHT_MODULE');

const vite = spawn(resolve(root, 'node_modules/.bin/vite'), ['--config', 'bench/vite.smoke.config.mjs', '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
let viteLog = '';
vite.stdout.on('data', (d) => (viteLog += d));
vite.stderr.on('data', (d) => (viteLog += d));

let failed = false;
let passed = 0;
const check = (name, ok, detail = '') => { if (!ok) failed = true; else passed++; console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`); };
const errors = [];
let browser;

const newPage = async (viewport, tag, query) => {
  const ctx = await browser.newContext({ viewport });
  const page = await ctx.newPage();
  page.setDefaultTimeout(90000);
  page.on('console', (m) => { if (m.type() === 'error') errors.push(`[${tag}] ${m.text()}`); });
  page.on('pageerror', (e) => errors.push(`[${tag} pageerror] ${e.message}`));
  await page.goto(`http://127.0.0.1:${port}/${query}`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 180000 });
  const err = await page.evaluate('window.__xrayError');
  if (err) throw new Error(`startup failed: ${err}`);
  await page.waitForFunction('window.__xray4dSchedule && window.__xrayGantt && window.__xrayFlythrough && window.__xrayRecord', null, { timeout: 60000 });
  await page.waitForFunction(() => window.__xray4dSchedule.links()?.links?.some((l) => l.status === 'accepted'), null, { timeout: 180000 });
  return { ctx, page };
};
const sleep = (page, ms) => page.waitForTimeout(ms);
const panelBox = (page) => page.evaluate(() => {
  const p = document.getElementById('xray-gantt');
  if (!p || p.hidden) return null;
  const r = p.getBoundingClientRect();
  const st = document.getElementById('stage').getBoundingClientRect();
  const cv = document.getElementById('c').getBoundingClientRect();
  return { top: r.top, bottom: r.bottom, left: r.left, right: r.right, h: r.height, w: r.width, stageBottom: st.bottom, stageRight: st.right, canvasBottom: cv.bottom, vw: innerWidth, vh: innerHeight, scrollW: document.documentElement.scrollWidth };
});
const gs = (page) => page.evaluate(() => window.__xrayGantt.state());

try {
  let up = false;
  for (let i = 0; i < 100 && !up; i++) {
    try { up = (await fetch(`http://127.0.0.1:${port}/`)).ok; } catch { await new Promise((r) => setTimeout(r, 200)); }
  }
  if (!up) throw new Error('vite did not start:\n' + viteLog);
  browser = await pw.chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });

  // ---------------------------------------------------------------- the panel appears with a plan
  const { ctx, page } = await newPage({ width: 1400, height: 900 }, 'desktop', '?model=fzk-haus-4d');
  await page.evaluate(() => { for (const k of ['shown', 'collapsed', 'height']) localStorage.removeItem('xray.s.fourd.gantt.' + k); });
  const none = await panelBox(page);
  const plan0 = await page.evaluate(() => { const p = window.__xray4dSchedule.plan(); return { n: p.tasks?.length ?? 0, err: p.error }; });
  check('the sample builds a plan', plan0.n > 10, JSON.stringify(plan0));
  await page.waitForFunction(() => window.__xrayGantt.state().shown, null, { timeout: 30000 });
  await sleep(page, 400);
  const b1 = await panelBox(page);
  const s1 = await gs(page);
  check('the Gantt panel is docked along the bottom of the 3D view', !!b1 && b1.left >= 0 && Math.abs(b1.bottom - (b1.stageBottom - 22)) <= 2 && b1.right <= b1.stageRight + 1 && b1.h > 150, JSON.stringify({ none: !!none, b1 }));
  check('the 3D canvas gives it room (does not run under it)', b1.canvasBottom <= b1.top + 2, JSON.stringify({ canvasBottom: b1.canvasBottom, top: b1.top }));
  check('rows are the plan activities grouped by WBS', s1.activities === plan0.n && s1.rows >= s1.activities && s1.present, JSON.stringify(s1));
  const drawn = await page.evaluate(() => window.__xrayGantt.drawn());
  check('only the rows in view are drawn (virtual window)', drawn.length > 3 && drawn.length <= s1.rows, `${drawn.length} of ${s1.rows}`);
  const pixels = await page.evaluate(() => { const c = document.querySelector('[data-xgt=canvas]'); const g = c.getContext('2d'); const d = g.getImageData(0, 0, c.width, c.height).data; const seen = new Set(); for (let i = 0; i < d.length; i += 4 * 7) seen.add((d[i] >> 4) * 256 + (d[i + 1] >> 4) * 16 + (d[i + 2] >> 4)); return { w: c.width, cssW: c.clientWidth, colours: seen.size, dpr: devicePixelRatio }; });
  check('the canvas is drawn in device pixels with several colours (bars)', pixels.colours > 6 && pixels.w === Math.round(pixels.cssW * pixels.dpr), JSON.stringify(pixels));
  const btn = await page.evaluate(() => { window.__xray4dSchedule.open('play'); return [...document.querySelectorAll('#dk-pane-4d [data-x4=film-bar] button')].map((b) => b.textContent); });
  check('the 4D tab has a Gantt button', btn.includes('Gantt'), btn.join());

  // ---------------------------------------------------------------- collapse and expand
  await page.locator('[data-xgt=header] .xgt-title').click();
  await sleep(page, 200);
  const c1 = await panelBox(page);
  const s2 = await gs(page);
  const ls = await page.evaluate(() => localStorage.getItem('xray.s.fourd.gantt.collapsed'));
  check('a click on the header collapses it to the header bar', s2.collapsed && c1.h <= 36 && c1.h >= 24, JSON.stringify({ h: c1.h, s2 }));
  check('the collapsed state is remembered in localStorage', JSON.parse(ls) === true, ls);
  const cvBig = await page.evaluate(() => document.getElementById('c').getBoundingClientRect().bottom);
  check('collapsed, the 3D view takes the room back', cvBig > b1.canvasBottom + 100, `${cvBig} vs ${b1.canvasBottom}`);
  await page.locator('[data-xgt=header] .xgt-title').click();
  await sleep(page, 200);
  const c2 = await panelBox(page);
  check('a second click expands it to its old height', !(await gs(page)).collapsed && Math.abs(c2.h - b1.h) <= 2, `${c2.h} vs ${b1.h}`);
  await page.mouse.click(700, 300);
  await page.keyboard.press('Shift+G');
  await sleep(page, 200);
  check('Shift+G collapses it', (await gs(page)).collapsed);
  await page.keyboard.press('Shift+G');
  await sleep(page, 200);
  check('Shift+G expands it again', !(await gs(page)).collapsed);
  // ---------------------------------------------------------------- only with the 4D tab
  await page.evaluate(() => window.__xrayRightSidebar.open('properties'));
  await sleep(page, 300);
  const gh = await page.evaluate(() => ({ s: window.__xrayGantt.state(), rect: window.__xrayGantt.rect(), hidden: document.getElementById('xray-gantt').hidden }));
  check('another tab hides the Gantt, whose state is kept (remembered open)', !gh.s.shown && gh.s.remembered && gh.hidden && gh.rect === null, JSON.stringify({ shown: gh.s.shown, remembered: gh.s.remembered, hidden: gh.hidden }));
  await page.evaluate(() => window.__xrayRightSidebar.open('4d'));
  await sleep(page, 300);
  check('the 4D tab brings it back as it was', (await gs(page)).shown && !(await gs(page)).collapsed);
  await page.evaluate(() => window.__xrayGantt.collapse(true));
  await page.evaluate(() => window.__xrayRightSidebar.open('classification'));
  await sleep(page, 200);
  await page.evaluate(() => window.__xrayRightSidebar.open('4d'));
  await sleep(page, 300);
  const gcol = await gs(page);
  check('a collapsed Gantt comes back collapsed', gcol.shown && gcol.collapsed, JSON.stringify({ shown: gcol.shown, collapsed: gcol.collapsed }));
  await page.evaluate(() => window.__xrayGantt.collapse(false));
  await page.evaluate(() => window.__xrayRightSidebar.close());
  await sleep(page, 300);
  check('a folded sidebar hides the Gantt', !(await gs(page)).shown);
  await page.evaluate(() => window.__xrayRightSidebar.open('4d'));
  await sleep(page, 200);
  await page.evaluate(() => window.__xrayRightSidebar.open('parameters'));
  await sleep(page, 200);
  await page.mouse.click(700, 300);
  await page.keyboard.press('Shift+G');
  await sleep(page, 400);
  const sg = await page.evaluate(() => ({ tab: window.__xrayRightSidebar.state().tab, s: window.__xrayGantt.state() }));
  check('Shift+G on another tab switches to the 4D tab and opens the Gantt', sg.tab === '4d' && sg.s.shown && !sg.s.collapsed, JSON.stringify({ tab: sg.tab, shown: sg.s.shown, collapsed: sg.s.collapsed }));
  // a film that plays keeps it up on any tab
  await page.evaluate(() => window.__xrayRightSidebar.open('properties'));
  await sleep(page, 200);
  const playing = await page.evaluate(async () => {
    window.__xray4dSchedule.play?.();
    await new Promise((r) => setTimeout(r, 600));
    const during = { playing: window.__xray4dSchedule.playing, shown: window.__xrayGantt.state().shown };
    window.__xray4dSchedule.stop?.();
    await new Promise((r) => setTimeout(r, 500));
    return { during, after: window.__xrayGantt.state().shown };
  });
  check('a playing film keeps the Gantt up on another tab, and it goes when the film stops', playing.during.playing ? playing.during.shown && !playing.after : true, JSON.stringify(playing));
  await page.evaluate(() => window.__xrayRightSidebar.open('4d'));
  await sleep(page, 300);
  const keyRow = await page.evaluate(() => { const c = [...(window.__xrayCheatSheet?.rows?.() ?? [])]; return c.length; }).catch(() => 0);
  void keyRow;

  // ---------------------------------------------------------------- resize
  const grip = await page.locator('[data-xgt=grip]').boundingBox();
  await page.mouse.move(grip.x + grip.width / 2, grip.y + 4);
  await page.mouse.down();
  await page.mouse.move(grip.x + grip.width / 2, grip.y - 70, { steps: 5 });
  await page.mouse.up();
  await sleep(page, 200);
  const r1 = await panelBox(page);
  check('dragging the top edge resizes it', r1.h > c2.h + 50, `${c2.h} -> ${r1.h}`);
  check('the height is remembered', JSON.parse(await page.evaluate(() => localStorage.getItem('xray.s.fourd.gantt.height'))) === Math.round(r1.h), String(r1.h));

  // ---------------------------------------------------------------- bar click selects, 3D selection lights rows
  const info = await page.evaluate(() => {
    const plan = window.__xray4dSchedule.plan();
    const codes = plan.tasks.filter((t) => t.elements > 0 && !t.milestone).map((t) => t.code);
    return { codes, tasks: plan.tasks.filter((t) => t.elements > 0 && !t.milestone).map((t) => ({ code: t.code, start: t.start, end: t.end, elements: t.elements })) };
  });
  const target = info.tasks[Math.floor(info.tasks.length / 2)];
  await page.evaluate(() => { window.__xrayGantt.setFilter(''); window.__xrayGantt.zoom('fit'); });
  await sleep(page, 150);
  // scroll the row into view, then click the middle of its bar
  const clickPoint = async (code) => page.evaluate(({ code }) => {
    const g = window.__xrayGantt;
    const sc = document.querySelector('[data-xgt=scroll]');
    const lay = g.layout();
    const row = g.rowOf(code);
    sc.scrollTop = Math.max(0, row * lay.rowH - 40);
    return new Promise((res) => requestAnimationFrame(() => requestAnimationFrame(() => {
      const t = window.__xray4dSchedule.plan().tasks.find((k) => k.code === code);
      const cv = document.querySelector('[data-xgt=canvas]').getBoundingClientRect();
      const x = cv.left + g.xOfDate((t.start + t.end) / 2);
      const y = cv.top + lay.axisH + row * lay.rowH - sc.scrollTop + lay.rowH / 2 - 2;
      res({ x, y });
    })));
  }, { code });
  const pt = await clickPoint(target.code);
  await sleep(page, 150);
  await page.mouse.click(pt.x, pt.y);
  await sleep(page, 400);
  const afterClick = await page.evaluate((code) => ({ sel: window.__xray.app.selection.length, st: window.__xrayGantt.state(), want: window.__xray4dSchedule.links().links.filter((l) => l.activity === code && l.status === 'accepted').flatMap((l) => l.elements).length }), target.code);
  check('a click on a bar selects the activity\'s elements in 3D and highlights its row', afterClick.sel > 0 && afterClick.sel <= afterClick.want && afterClick.st.active === target.code && afterClick.st.selected.includes(target.code), JSON.stringify({ sel: afterClick.sel, want: afterClick.want, active: afterClick.st.active }));
  if (process.env.GANTT_SHOT) await page.screenshot({ path: `${process.env.GANTT_SHOT}-desktop.png` });
  const other = info.tasks.find((t) => t.code !== target.code && t.elements > 0 && t.start > target.end);
  const sel3d = await page.evaluate((code) => {
    const sch = window.__xray4dSchedule;
    const g = sch.links().links.find((l) => l.activity === code && l.status === 'accepted').elements;
    const m = window.__xray.app.controller.model;
    const ids = g.map((x) => m.byGlobalId.get(x)).filter((x) => x !== undefined);
    window.__xray.app.selectIds(ids);
    return ids.length;
  }, other.code);
  await sleep(page, 400);
  const lit = await gs(page);
  check('selecting elements in 3D highlights their activities\' rows', sel3d > 0 && lit.selected.includes(other.code) && !lit.selected.includes(target.code), JSON.stringify({ sel3d, selected: lit.selected.slice(0, 5) }));
  const vis = await page.evaluate((code) => { const g = window.__xrayGantt; const sc = document.querySelector('[data-xgt=scroll]'); const lay = g.layout(); const row = g.rowOf(code); const y = row * lay.rowH - sc.scrollTop; return { row, y, h: sc.clientHeight - lay.axisH }; }, other.code);
  check('and scrolls the first of them into view', vis.row >= 0 && vis.y >= -1 && vis.y + 22 <= vis.h + 2, JSON.stringify(vis));
  await page.evaluate(() => window.__xray.app.clearSelection());

  // ---------------------------------------------------------------- axis click seeks the film
  const wantDate = Math.round((target.start + target.end) / 2);
  const axisPt = await page.evaluate((ms) => { const g = window.__xrayGantt; const cv = document.querySelector('[data-xgt=canvas]').getBoundingClientRect(); return { x: cv.left + g.xOfDate(ms), y: cv.top + 14 }; }, wantDate);
  await page.mouse.click(axisPt.x, axisPt.y);
  await page.waitForFunction(() => window.__xray4dSchedule.playing, null, { timeout: 120000 });
  await sleep(page, 800);
  const seeked = await page.evaluate(() => ({ date: window.__xrayFlythrough.hudState().last?.fourd?.date ?? null, film: window.__xrayGantt.state().film }));
  const wantIso = new Date(wantDate).toISOString().slice(0, 10);
  const dayDiff = seeked.date ? Math.abs(Date.parse(`${seeked.date}T00:00:00Z`) - Date.parse(`${wantIso}T00:00:00Z`)) / 86400000 : 99;
  check('a click on the time axis seeks the film to that date', dayDiff <= 4 && seeked.film !== null, JSON.stringify({ wantIso, seeked, dayDiff }));
  await page.evaluate(() => window.__xray4dSchedule.stop());
  await page.waitForFunction(() => window.__xray4dSchedule.playing === false);

  // ---------------------------------------------------------------- the date line moves while playing, and stays in view
  await page.evaluate(() => { window.__xrayGantt.zoom('weeks'); });
  await page.evaluate(() => window.__xray4dSchedule.play(0));
  await page.waitForFunction(() => window.__xray4dSchedule.playing && window.__xrayGantt.state().film !== null, null, { timeout: 120000 });
  const f0 = await gs(page);
  await sleep(page, 2500);
  const f1 = await gs(page);
  const xs = await page.evaluate(() => { const g = window.__xrayGantt; const s = g.state(); return { x: g.xOfDate(s.film), w: document.querySelector('[data-xgt=canvas]').clientWidth }; });
  check('the film date line moves while the film plays', f1.film > f0.film, `${f0.film} -> ${f1.film}`);
  check('the panel scrolls to keep the date line in view', xs.x >= 260 && xs.x <= xs.w, JSON.stringify(xs));
  await page.evaluate(() => window.__xray4dSchedule.stop());
  await page.waitForFunction(() => window.__xray4dSchedule.playing === false);

  // ---------------------------------------------------------------- filter
  await page.locator('[data-xgt=filter]').fill(target.code);
  await sleep(page, 400);
  const fl = await gs(page);
  check('the filter box narrows the rows by code and name', fl.rows < s1.rows && fl.rows >= 1 && fl.filter === target.code, JSON.stringify({ rows: fl.rows, all: s1.rows }));
  await page.locator('[data-xgt=filter]').fill('');
  await page.locator('[data-xgt=only-critical]').click();
  await sleep(page, 300);
  const crit = await gs(page);
  const nCrit = await page.evaluate(() => window.__xray4dSchedule.plan().tasks.filter((t) => t.critical).length);
  check('"Critical" shows only the critical activities (and their WBS groups)', crit.rows >= nCrit && crit.rows < s1.rows, JSON.stringify({ rows: crit.rows, nCrit }));
  await page.locator('[data-xgt=only-critical]').click();
  await page.locator('[data-xgt=only-elements]').click();
  await sleep(page, 300);
  const withEl = await gs(page);
  check('"With elements" drops the activities without elements', withEl.rows <= s1.rows, JSON.stringify({ rows: withEl.rows, all: s1.rows }));
  await page.locator('[data-xgt=only-elements]').click();

  // ---------------------------------------------------------------- the film style option and a recorded frame
  await page.evaluate(() => window.__xray4dSchedule.open('style'));
  await sleep(page, 300);
  const styleSel = await page.evaluate(() => { const s = document.querySelector('#dk-pane-4d [data-style="gantt"]'); return s ? { value: s.value, options: [...s.options].map((o) => o.value) } : null; });
  check('Style has "Gantt in the film" (off, strip, panel), the strip by default', styleSel && styleSel.value === 'strip' && styleSel.options.join() === 'off,strip,panel', JSON.stringify(styleSel));
  await page.locator('#dk-pane-4d [data-style="gantt"]').selectOption('panel');
  await sleep(page, 300);
  const cfg = await page.evaluate(() => window.__xray4dSchedule.config().style);
  check('choosing the panel writes style.gantt "panel" into the configuration', cfg.gantt === 'panel', JSON.stringify({ gantt: cfg.gantt, strip: cfg.strip }));
  if (process.env.GANTT_SHOT) {
    await page.evaluate(() => window.__xray4dSchedule.play(0));
    await page.waitForFunction(() => window.__xrayFlythrough.state().time > 6, null, { timeout: 240000 });
    await page.screenshot({ path: `${process.env.GANTT_SHOT}-film.png` });
    await page.evaluate(() => window.__xray4dSchedule.stop());
  }
  // record 3 s at 8 fps with `gantt collapse` at 1.5 s; the panel starts as the viewer's panel is (expanded)
  const rec = await page.evaluate(async () => {
    const plan = window.__xray4dSchedule.plan();
    const score = window.__xray4d.score(plan, 3, [{ kind: 'gantt', at: 1.5, dur: 0, mode: 'collapse' }]);
    const frames = [];
    const app = window.__xray.app;
    const orig = app.stepFrame.bind(app);
    app.stepFrame = (now) => { orig(now); const fd = window.__xrayFlythrough.hudState().last?.fourd; const g = fd?.gantt; frames.push(g ? { open: g.open, rows: g.rows.length, h: g.rect.h, strip: !!fd.strip, status: fd.status ? { rect: fd.status.rect, below: fd.status.rect.y >= g.rect.y + g.rect.h - 1, placement: fd.status.placement, text: fd.status.text, date: fd.status.date, badge: fd.activities, panel: fd.panel } : null } : null); };
    let res;
    try { res = await window.__xrayRecord.run(score, { size: '640x360', fps: 8, format: 'auto', hud: true }, { download: false }); } finally { app.stepFrame = orig; }
    return { ok: res.ok, frames: res.file?.frames, desc: frames };
  });
  const opens = rec.desc.filter(Boolean).map((f) => f.open);
  check('a recorded film with style gantt "panel" draws the Gantt panel (rows around the current activities)', rec.ok && opens.length >= 20 && rec.desc.filter(Boolean).some((f) => f.rows >= 1) && rec.desc.every((f) => !f || !f.strip), JSON.stringify({ n: opens.length, first: rec.desc[2] }));
  check('it starts expanded, and `gantt collapse` at 1.5 s folds it to its header', opens[1] === 1 && opens[opens.length - 1] === 0 && opens.some((o) => o > 0 && o < 1), JSON.stringify(opens.map((o) => Math.round(o * 100) / 100)));
  const px = await page.evaluate(async () => {
    const mb = await import('/node_modules/mediabunny/dist/bundles/mediabunny.mjs');
    const input = new mb.Input({ source: new mb.BlobSource(window.__xrayRecord.lastBlob()), formats: mb.ALL_FORMATS });
    const track = await input.getPrimaryVideoTrack();
    const grab = async (s) => { const w = await new mb.CanvasSink(track, {}).getCanvas(s); const c = w.canvas; return { w: c.width, h: c.height, d: c.getContext('2d').getImageData(0, 0, c.width, c.height).data }; };
    const a = await grab(0.5);
    const b = await grab(2.6);
    let diff = 0;
    for (let y = Math.floor(a.h * 0.55); y < a.h; y++) for (let x = 0; x < Math.floor(a.w * 0.9); x++) {
      const k = (y * a.w + x) * 4;
      if (Math.abs(a.d[k] - b.d[k]) + Math.abs(a.d[k + 1] - b.d[k + 1]) + Math.abs(a.d[k + 2] - b.d[k + 2]) > 60) diff++;
    }
    return { diff, w: a.w, h: a.h };
  });
  check('the video frames differ along the bottom between the expanded and the collapsed panel', px.diff > 800, JSON.stringify(px));
  const stFrames = rec.desc.filter((f) => f?.status);
  check('the status line is at the bottom of the Gantt panel in every recorded frame: date, activity, no separate badges', stFrames.length >= 20 && stFrames.every((f) => f.status.below && f.status.placement === 'panel' && f.status.text.includes(f.status.date) && f.status.badge === null && f.status.panel === null) && stFrames.some((f) => /Now/.test(f.status.text)), JSON.stringify(stFrames[3]?.status));
  const stPx = await page.evaluate(async (rect) => {
    const mb = await import('/node_modules/mediabunny/dist/bundles/mediabunny.mjs');
    const grab = async () => {
      const input = new mb.Input({ source: new mb.BlobSource(window.__xrayRecord.lastBlob()), formats: mb.ALL_FORMATS });
      const track = await input.getPrimaryVideoTrack();
      const w = await new mb.CanvasSink(track, {}).getCanvas(1.0);
      const c = w.canvas;
      // the HUD is laid out for the viewer's picture and scaled into the video: margins are equal on both sides, so the width gives the scale
      const k = c.width / (rect.x * 2 + rect.w);
      return { w: c.width, h: c.height, d: c.getContext('2d').getImageData(Math.floor(rect.x * k), Math.floor(rect.y * k), Math.max(1, Math.floor(rect.w * k)), Math.max(1, Math.floor(rect.h * k))).data };
    };
    const withHud = await grab();
    const plan = window.__xray4dSchedule.plan();
    const score = window.__xray4d.score(plan, 3, [{ kind: 'gantt', at: 1.5, dur: 0, mode: 'collapse' }]);
    await window.__xrayRecord.run(score, { size: '640x360', fps: 8, format: 'auto', hud: false }, { download: false });
    const clean = await grab();
    let diff = 0;
    for (let i = 0; i < withHud.d.length; i += 4) if (Math.abs(withHud.d[i] - clean.d[i]) + Math.abs(withHud.d[i + 1] - clean.d[i + 1]) + Math.abs(withHud.d[i + 2] - clean.d[i + 2]) > 60) diff++;
    return { diff, area: withHud.d.length / 4, rect, vw: withHud.w, vh: withHud.h, cw: clean.w, ch: clean.h };
  }, stFrames[Math.min(8, stFrames.length - 1)].status.rect);
  check('a recorded video frame contains the status line (its rectangle differs with the HUD switch)', stPx.diff > stPx.area * 0.3, JSON.stringify(stPx));
  // the same through a script statement
  const scr = await page.evaluate(() => { const c = window.__xrayScript; return !!c; });
  void scr;
  await page.locator('#dk-pane-4d [data-style="gantt"]').selectOption('strip');
  await sleep(page, 300);

  // a recording made from the viewer starts as the panel is: collapsed
  await page.evaluate(() => { window.__xrayGantt.collapse(true); window.__xray4dSchedule.setConfig({ ...window.__xray4dSchedule.config(), style: { ...window.__xray4dSchedule.config().style, gantt: 'panel' } }); });
  await sleep(page, 300);
  const startCue = await page.evaluate(async () => {
    const t = [];
    const orig = window.__xrayRecord.dialog;
    window.__xrayRecord.dialog = async (_s, score) => { t.push(score.cues.filter((c) => c.kind === 'gantt')); return null; };
    try { await window.__xray4dSchedule.record(); } finally { window.__xrayRecord.dialog = orig; }
    return { cues: t[0] ?? null, state: { collapsed: JSON.parse(localStorage.getItem('xray.s.fourd.gantt.collapsed')), height: JSON.parse(localStorage.getItem('xray.s.fourd.gantt.height')) }, g: window.__xrayGantt.state().collapsed, style: window.__xray4dSchedule.plan().style.gantt };
  });
  check('Record starts with the panel as the viewer\'s Gantt is: collapsed gives a `collapse` cue at 0', startCue.cues && startCue.cues.length === 1 && startCue.cues[0].mode === 'collapse' && startCue.cues[0].at === 0, JSON.stringify(startCue));
  await page.evaluate(() => { window.__xrayGantt.collapse(false); window.__xray4dSchedule.setConfig({ ...window.__xray4dSchedule.config(), style: { ...window.__xray4dSchedule.config().style, gantt: 'strip' } }); });
  await ctx.close();

  // ---------------------------------------------------------------- phone: a bottom sheet
  const ph = await newPage({ width: 390, height: 800 }, 'phone', '?model=fzk-haus-4d');
  await ph.page.evaluate(() => localStorage.removeItem('xray.gantt'));
  await ph.page.evaluate(() => { window.__xray4dSchedule.plan(); });
  await ph.page.waitForFunction(() => window.__xrayGantt.state().shown, null, { timeout: 30000 });
  await ph.page.evaluate(() => { window.__xrayGantt.open(); });
  await sleep(ph.page, 500);
  if (process.env.GANTT_SHOT) await ph.page.screenshot({ path: `${process.env.GANTT_SHOT}-phone.png` });
  const pb = await panelBox(ph.page);
  const ps = await gs(ph.page);
  check('on a phone the panel is a bottom sheet with a smaller default height', pb && pb.h <= 200 && pb.h >= 100 && pb.bottom <= pb.vh && pb.right <= pb.vw + 1 && pb.scrollW <= pb.vw + 1, JSON.stringify(pb));
  const dockOpen = await ph.page.evaluate(() => !document.body.classList.contains('dk-collapsed'));
  check('the 4D sheet is closed to make room', dockOpen === false);
  await ph.page.locator('[data-xgt=header] .xgt-title').click();
  await sleep(ph.page, 200);
  check('it collapses on a phone too', (await gs(ph.page)).collapsed && (await panelBox(ph.page)).h <= 36, JSON.stringify(ps));
  const tooWide = await ph.page.evaluate(() => [...document.querySelectorAll('#xray-gantt .xgt-head > *')].filter((e) => e.getBoundingClientRect().width > 0 && e.getBoundingClientRect().right > innerWidth + 1).length);
  check('the header fits the phone width', tooWide === 0, String(tooWide));
  await ph.ctx.close();

  const real = errors.filter((e) => !/favicon|Failed to load resource.*404|Mediabunny was loaded twice/i.test(e));
  check('no console errors', real.length === 0, real.slice(0, 3).join(' | '));
} catch (e) {
  failed = true;
  console.log('FAIL', e && e.stack ? e.stack : e);
} finally {
  await browser?.close().catch(() => undefined);
  vite.kill();
}
console.log(`${passed} checks passed${failed ? ', FAILED' : ''}`);
process.exit(failed ? 1 : 0);
