// Headless smoke test for the agent bridge (docs/design/agent-mcp.md sections 3 to 5), viewer side only.
//
// A vite dev server serves the viewer; a tiny same-origin Node stub sits in front of it. The stub proxies every path to vite, injects
// <meta name="xray-agent"> into the page and implements /agent/hello, /agent/stream and /agent/result of src/mcp/protocol.ts, so the
// smoke plays the part of the MCP server (xray-mcp itself is not needed). It drives: model_info, query, script_check, script_run with
// leave true and false (status until done), busy, a take-over by a mouse click on the canvas, the chip's Stop, screenshot refused and
// then allowed, bad_args; and checks that the meta is gone, the token is in no URL or storage, and the chip fits at 1500x900 and at
// phone width. Usage: SMOKE_PORT=5791 node bench/smoke-agent.mjs
import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { randomBytes } from 'node:crypto';
import { mkdtempSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5791);

function loadPlaywright() {
  const candidates = [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright'].filter(Boolean);
  for (const c of candidates) {
    try { return createRequire(import.meta.url)(c); } catch { /* try next */ }
  }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium } = loadPlaywright();

const vite = spawn(resolve(root, 'node_modules/.bin/vite'), ['--config', resolve(here, 'vite.smoke.config.mjs'), '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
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

const checks = [];
function check(name, ok, detail = '') {
  checks.push({ name, ok });
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`);
}
const GL = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
const T = 240000;
const tag = '[agent]';

// ------------------------------------------------------------------ the stub: the MCP server's part of the protocol

const TOKEN = randomBytes(16).toString('hex');
const stub = {
  server: null,
  origin: '',
  hellos: [],
  urls: [],
  stream: null,
  waiters: [],
  pending: new Map(),
  nextId: 1,
  /** Send a call to the viewer; resolves with the ResultMessage. */
  async call(tool, args, timeoutMs = 20000) {
    for (let i = 0; i < 100 && !this.stream; i++) await new Promise((r) => setTimeout(r, 100));
    if (!this.stream) throw new Error('no viewer stream');
    const id = this.nextId++;
    const p = new Promise((res, rej) => {
      const t = setTimeout(() => { this.pending.delete(id); rej(new Error(`timeout: ${tool}`)); }, timeoutMs);
      this.pending.set(id, (m) => { clearTimeout(t); res(m); });
    });
    this.stream.write(JSON.stringify({ type: 'call', id, tool, args }) + '\n');
    return p;
  },
};

function body(req) {
  return new Promise((res) => { const c = []; req.on('data', (d) => c.push(d)); req.on('end', () => res(Buffer.concat(c).toString('utf8'))); });
}

async function startStub() {
  stub.server = createServer(async (req, res) => {
    const url = req.url ?? '/';
    stub.urls.push(url);
    if (url.startsWith('/agent/')) {
      if (req.headers.authorization !== `Bearer ${TOKEN}`) { res.writeHead(401).end('no'); return; }
      if (url === '/agent/hello' && req.method === 'POST') {
        stub.hellos.push(JSON.parse(await body(req)));
        res.writeHead(200, { 'content-type': 'application/json' }).end('{}');
      } else if (url === '/agent/stream' && req.method === 'GET') {
        if (stub.stream) { stub.stream.write(JSON.stringify({ type: 'replaced' }) + '\n'); stub.stream.end(); }
        res.writeHead(200, { 'content-type': 'application/x-ndjson', 'cache-control': 'no-store' });
        res.write(JSON.stringify({ type: 'ping' }) + '\n');
        stub.stream = res;
        res.on('close', () => { if (stub.stream === res) stub.stream = null; });
      } else if (url === '/agent/result' && req.method === 'POST') {
        const m = JSON.parse(await body(req));
        stub.pending.get(m.id)?.(m);
        stub.pending.delete(m.id);
        res.writeHead(200, { 'content-type': 'application/json' }).end('{}');
      } else res.writeHead(404).end('no');
      return;
    }
    try {
      const headers = {};
      for (const [k, v] of Object.entries(req.headers)) if (!['host', 'connection', 'accept-encoding'].includes(k) && typeof v === 'string') headers[k] = v;
      const r = await fetch(`http://127.0.0.1:${port}${url}`, { method: req.method, headers, redirect: 'manual' });
      const buf = Buffer.from(await r.arrayBuffer());
      const out = {};
      r.headers.forEach((v, k) => { if (!['content-encoding', 'content-length', 'transfer-encoding', 'connection'].includes(k)) out[k] = v; });
      const isPage = (url === '/' || url.startsWith('/?')) && /text\/html/.test(out['content-type'] ?? '');
      if (isPage) {
        const html = buf.toString('utf8').replace(/<head>/i, `<head><meta name="xray-agent" content="${TOKEN}">`);
        out['cache-control'] = 'no-store';
        res.writeHead(r.status, out).end(html);
      } else res.writeHead(r.status, out).end(buf);
    } catch (e) {
      res.writeHead(502).end(String(e));
    }
  });
  await new Promise((r) => stub.server.listen(0, '127.0.0.1', r));
  stub.origin = `http://127.0.0.1:${stub.server.address().port}`;
}

// ------------------------------------------------------------------ the run

const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
const ok = (m) => m?.ok === true;
const code = (m) => (m?.ok === false ? m.error.code : 'ok');

async function chipBox(page) {
  return page.evaluate(() => {
    const el = document.getElementById('xray-agent-chip');
    if (!el) return null;
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    return { visible: cs.display !== 'none', left: r.left, right: r.right, top: r.top, bottom: r.bottom, vw: window.innerWidth, vh: window.innerHeight, text: el.innerText.replace(/\s+/g, ' ').trim(), scrollW: document.documentElement.scrollWidth };
  });
}

async function pollStatus(runId, want, ms = 30000) {
  const end = Date.now() + ms;
  let last = null;
  while (Date.now() < end) {
    const r = await stub.call('script_status', { runId });
    last = r.ok ? r.result : r;
    if (r.ok && want.includes(r.result.state)) return last;
    await new Promise((r2) => setTimeout(r2, 300));
  }
  return last;
}

async function run(browser) {
  const outDir = mkdtempSync(resolve(tmpdir(), 'xray-agent-smoke-'));
  const ctx = await browser.newContext({ viewport: { width: 1500, height: 900 } });
  const page = await ctx.newPage();
  const errors = [];
  const logs = [];
  page.on('console', (m) => { logs.push(m.text()); if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));
  await page.goto(`${stub.origin}/?model=building`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: T });
  const appErr = await page.evaluate('window.__xrayError');
  if (appErr) errors.push(`[app] ${appErr}`);
  await page.waitForFunction('window.__xrayAgent && window.__xrayAgent.state().connected && window.__xrayViews && window.__xrayScript', null, { timeout: 60000 });
  await page.waitForTimeout(500);

  // ---- pairing and secrecy
  check(`${tag} the meta element is gone from the document`, await page.evaluate(() => document.querySelector('meta[name="xray-agent"]') === null));
  check(`${tag} hello carries the protocol, release and model names`, stub.hellos.length >= 1 && stub.hellos.at(-1).protocol === 'xray-agent-bridge/1' && stub.hellos.at(-1).models.length >= 1 && typeof stub.hellos.at(-1).release === 'number', JSON.stringify(stub.hellos.at(-1)));
  const secrecy = async (label) => {
    const where = await page.evaluate((tok) => {
      const hits = [];
      if (location.href.includes(tok)) hits.push('url');
      for (const [n, s] of [['localStorage', localStorage], ['sessionStorage', sessionStorage]]) {
        for (let i = 0; i < s.length; i++) { const k = s.key(i); if (k.includes(tok) || String(s.getItem(k)).includes(tok)) hits.push(`${n}:${k}`); }
      }
      if (document.cookie.includes(tok)) hits.push('cookie');
      if (document.documentElement.outerHTML.includes(tok)) hits.push('dom');
      if (JSON.stringify(window.__xrayAgent.state()).includes(tok)) hits.push('state');
      return hits;
    }, TOKEN);
    check(`${tag} ${label}: the token is in no URL, storage, cookie, DOM or state`, where.length === 0, where.join(','));
  };
  await secrecy('after start-up');
  check(`${tag} no request URL and no console line carries the token`, !stub.urls.some((u) => u.includes(TOKEN)) && !logs.some((l) => l.includes(TOKEN)));

  // ---- the chip at desktop width
  let cb = await chipBox(page);
  check(`${tag} chip reads "Agent connected · Stop" at 1500x900`, !!cb && cb.visible && /Agent connected · Stop/.test(cb.text), cb?.text);
  check(`${tag} chip is at the top right inside the viewport at 1500x900`, !!cb && cb.right <= cb.vw && cb.right > cb.vw - 40 && cb.top >= 0 && cb.top < 80 && cb.left > cb.vw / 2, JSON.stringify(cb));
  await page.screenshot({ path: resolve(outDir, 'agent-chip-1500.png') });
  const helped = await page.evaluate(() => [...document.querySelectorAll('#xray-agent-chip [data-help-key], #xray-agent-chip')].map((e) => e.getAttribute('data-help-key')).filter(Boolean));
  const helpKnown = await page.evaluate(async (keys) => { const m = await import('/src/ui/helpText.ts'); return keys.filter((k) => !m.HELP[k]); }, helped);
  check(`${tag} every chip control has a help key with a text`, helped.length >= 3 && helpKnown.length === 0, `${helped.join(', ')} missing: ${helpKnown.join(', ') || 'none'}`);

  // ---- model_info, query, script_check
  const mi = await stub.call('model_info', {});
  const m0 = mi.ok ? mi.result.models[0] : null;
  const classes = m0 ? Object.keys(m0.classes) : [];
  check(`${tag} model_info lists the model with elements, storeys and classes`, ok(mi) && m0.elements >= 10 && classes.length > 2 && Array.isArray(m0.storeys), mi.ok ? `${m0.name} ${m0.elements} elements, ${classes.length} classes` : JSON.stringify(mi));
  const cls = classes.sort((a, b) => m0.classes[b] - m0.classes[a])[0];
  const q = await stub.call('query', { criteria: `class = '${cls}'`, limit: 3 });
  check(`${tag} query returns GlobalIds, the full count and truncated`, ok(q) && q.result.globalIds.length === 3 && q.result.count === m0.classes[cls] && q.result.truncated === true && q.result.globalIds.every((g) => /^[0-9A-Za-z_$]{22}$/.test(g)), JSON.stringify(q).slice(0, 160));
  const qBad = await stub.call('query', { criteria: 'class = ' });
  const qLimit = await stub.call('query', { criteria: `class = '${cls}'`, limit: 5000 });
  check(`${tag} query errors and a limit above 2000 are bad_args`, code(qBad) === 'bad_args' && code(qLimit) === 'bad_args', `${code(qBad)} ${code(qLimit)}`);
  const good = 'fly to everything over 1 seconds\norbit 60 degrees about everything over 1 seconds';
  const chk = await stub.call('script_check', { text: good });
  check(`${tag} script_check accepts a good script with duration and cues`, ok(chk) && chk.result.ok && Math.abs(chk.result.duration - 2) < 0.01 && chk.result.cues === 2, JSON.stringify(chk));
  const chkBad = await stub.call('script_check', { text: 'fly to everything over 1 seconds\nflub the wall' });
  check(`${tag} script_check reports the bad line`, ok(chkBad) && !chkBad.result.ok && chkBad.result.errors.some((e) => e.line === 2 && e.severity === 'error'), JSON.stringify(chkBad).slice(0, 200));
  const chkLimit = await stub.call('script_check', { text: 'wait 100 seconds\nwait 100 seconds' });
  check(`${tag} script_check applies the agent limits (120 s)`, ok(chkLimit) && !chkLimit.result.ok, JSON.stringify(chkLimit).slice(0, 200));

  // ---- bad_args
  const noSay = await stub.call('script_run', { text: good });
  check(`${tag} script_run without say is bad_args and plays nothing`, code(noSay) === 'bad_args' && (await page.evaluate(() => window.__xrayAgent.state().run)) === 'idle');

  // ---- script_run with leave true, then leave false
  const scriptBefore = await page.evaluate(() => window.__xrayScript.text());
  const cam0 = await page.evaluate(() => window.__xrayViews.camera());
  const t0 = Date.now();
  const r1 = await stub.call('script_run', { text: good, say: 'Showing the whole model.', leave: true });
  check(`${tag} script_run answers with a runId as soon as playback starts`, ok(r1) && /^r\d+$/.test(r1.result.runId) && Math.abs(r1.result.duration - 2) < 0.01, JSON.stringify(r1));
  const cap = await page.evaluate(() => { const c = document.getElementById('xray-agent-caption'); return { on: c.classList.contains('ag-on'), text: c.textContent }; });
  const sayChip = await page.evaluate(() => document.querySelector('#xray-agent-chip [data-role=agent-say]').textContent);
  check(`${tag} the say line shows as a caption and in the chip`, cap.on && cap.text === 'Showing the whole model.' && sayChip === 'Showing the whole model.', JSON.stringify(cap));
  check(`${tag} the write waited the dwell after the caption (>= 600 ms)`, Date.now() - t0 >= 600, `${Date.now() - t0} ms`);
  const mid = r1.ok ? await stub.call('script_status', { runId: r1.result.runId }) : null;
  check(`${tag} script_status while playing: running, with a line and a time`, ok(mid) && (mid.result.state === 'running' || mid.result.state === 'done') && mid.result.duration > 1.9, JSON.stringify(mid));
  const done1 = r1.ok ? await pollStatus(r1.result.runId, ['done', 'failed', 'stopped', 'took_over']) : null;
  check(`${tag} the run ends done with the last line and the time`, done1?.state === 'done' && done1.line >= 1 && done1.t >= 1.9, JSON.stringify(done1));
  const cam1 = await page.evaluate(() => window.__xrayViews.camera());
  check(`${tag} leave true keeps the end state (the camera moved)`, dist(cam0.position, cam1.position) > 0.05, `moved ${dist(cam0.position, cam1.position).toFixed(2)}`);
  check(`${tag} the run did not touch the user's script editor`, (await page.evaluate(() => window.__xrayScript.text())) === scriptBefore);
  await page.waitForTimeout(1600);
  check(`${tag} the caption goes away after its minimum time`, await page.evaluate(() => !document.getElementById('xray-agent-caption').classList.contains('ag-on')));

  const r2 = await stub.call('script_run', { text: good, say: 'Again, then back.', leave: false });
  const done2 = r2.ok ? await pollStatus(r2.result.runId, ['done', 'failed', 'stopped', 'took_over']) : null;
  await page.waitForTimeout(500);
  const cam2 = await page.evaluate(() => window.__xrayViews.camera());
  check(`${tag} leave false restores the view after the run`, done2?.state === 'done' && dist(cam1.position, cam2.position) < 0.05, `${done2?.state} drift ${dist(cam1.position, cam2.position).toFixed(3)}`);
  check(`${tag} script_status of an unknown run is unknown_run`, code(await stub.call('script_status', { runId: 'r999' })) === 'unknown_run');

  // ---- busy, then take-over by a mouse click on the canvas
  const long = 'fly to everything over 1 seconds\norbit 360 degrees about everything over 10 seconds';
  const r3 = await stub.call('script_run', { text: long, say: 'A long look around.', leave: false });
  const busy = await stub.call('script_run', { text: good, say: 'Second script.' });
  check(`${tag} a second script_run while one plays fails with busy`, ok(r3) && code(busy) === 'busy', `${code(busy)}`);
  await page.waitForTimeout(2800);
  const camMid = await page.evaluate(() => window.__xrayViews.camera());
  // a point of the canvas that nothing covers, near the top and away from the model: a click on the model would also select it and fly there
  const box = await page.evaluate(() => {
    const cv = document.querySelector('canvas');
    const r = cv.getBoundingClientRect();
    for (let fy = 0.12; fy < 0.6; fy += 0.04) for (let fx = 0.2; fx < 0.9; fx += 0.04) {
      const x = r.left + r.width * fx, y = r.top + r.height * fy;
      if (document.elementFromPoint(x, y) === cv) return { x, y };
    }
    return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
  });
  await page.mouse.click(box.x, box.y);
  await page.waitForTimeout(400);
  const took = r3.ok ? await stub.call('script_status', { runId: r3.result.runId }) : null;
  check(`${tag} a mouse click on the canvas takes over: took_over, user_took_over`, ok(took) && took.result.state === 'took_over' && took.result.error?.code === 'user_took_over', JSON.stringify(took));
  const camAfter = await page.evaluate(() => window.__xrayViews.camera());
  await page.waitForTimeout(600);
  const camLater = await page.evaluate(() => window.__xrayViews.camera());
  check(`${tag} take-over stops without restore and the camera holds`, dist(camAfter.position, camLater.position) < 0.05 && dist(camMid.position, cam2.position) > 0.01, `held ${dist(camAfter.position, camLater.position).toFixed(3)}`);
  check(`${tag} the player is free again after the take-over`, (await stub.call('script_check', { text: good })).ok && (await page.evaluate(async () => !(await import('/src/anim/score.ts')).getScorePlayer().playing)));

  // ---- the chip's Stop
  const r4 = await stub.call('script_run', { text: long, say: 'Another long look.' });
  await page.waitForTimeout(500);
  await page.locator('#xray-agent-chip [data-act=agent-stop]').click();
  const stopped = r4.ok ? await stub.call('script_status', { runId: r4.result.runId }) : null;
  check(`${tag} Stop on the chip ends the run as took_over`, ok(stopped) && stopped.result.state === 'took_over', JSON.stringify(stopped));
  const r5 = await stub.call('script_run', { text: long, say: 'And one more.' });
  const stopCall = await stub.call('script_stop', { say: 'Enough.' });
  check(`${tag} script_stop ends the agent's run`, ok(r5) && ok(stopCall) && stopCall.result.stopped === true, JSON.stringify(stopCall));
  const stoppedStatus = r5.ok ? await stub.call('script_status', { runId: r5.result.runId }) : null;
  check(`${tag} the stopped run reads stopped`, ok(stoppedStatus) && stoppedStatus.result.state === 'stopped', JSON.stringify(stoppedStatus));

  // ---- screenshot: refused, then allowed
  const shotNo = await stub.call('screenshot', { say: 'Taking a look.' });
  check(`${tag} screenshot is consent_required while the toggle is off`, code(shotNo) === 'consent_required' && (await page.evaluate(() => window.__xrayAgent.allowScreenshots())) === false);
  await page.locator('#xray-agent-chip [data-act=agent-screenshots]').check();
  check(`${tag} the toggle turns screenshots on`, (await page.evaluate(() => window.__xrayAgent.state().allowScreenshots)) === true);
  const shot = await stub.call('screenshot', { say: 'Taking a look.', width: 800 }, 30000);
  check(`${tag} screenshot returns a PNG at most 800 wide`, ok(shot) && shot.result.mimeType === 'image/png' && shot.result.data.startsWith('iVBOR') && shot.result.width <= 800 && shot.result.height > 50 && shot.result.data.length > 500, shot.ok ? `${shot.result.width}x${shot.result.height}` : JSON.stringify(shot));
  const shotBig = await stub.call('screenshot', { width: 4000 });
  check(`${tag} a width above 1280 is bad_args`, code(shotBig) === 'bad_args');

  // ---- issues through the port
  const ip = await stub.call('issue_propose', { title: 'Smoke check', say: 'Proposing an issue.' });
  const il = await stub.call('issue_list', {});
  const portless = ip.ok === false && ip.error.code === 'internal' && /issue proposals not available/.test(ip.error.message);
  check(`${tag} issue_propose and issue_list answer through the port (or "not available" without it)`, (ok(ip) && ok(il)) || (portless && code(il) === 'internal'), JSON.stringify(ip).slice(0, 160));

  // ---- phone width
  await page.setViewportSize({ width: 390, height: 800 });
  await page.waitForTimeout(500);
  cb = await chipBox(page);
  check(`${tag} chip fits at phone width (390) and keeps its text`, !!cb && cb.visible && /Agent connected · Stop/.test(cb.text) && cb.left >= 0 && cb.right <= cb.vw && cb.scrollW <= cb.vw, JSON.stringify(cb));
  const hitStop = await page.evaluate(() => { const b = document.querySelector('#xray-agent-chip [data-act=agent-stop]').getBoundingClientRect(); const e = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return e?.closest('#xray-agent-chip') !== null; });
  check(`${tag} Stop is reachable (not covered) at phone width`, hitStop);
  await page.screenshot({ path: resolve(outDir, 'agent-chip-390.png') });
  await page.setViewportSize({ width: 1500, height: 900 });

  await secrecy('at the end');
  check(`${tag} no request URL carries the token at the end`, !stub.urls.some((u) => u.includes(TOKEN)));

  // ---- reload: a new page, a new stream, the toggle is not kept
  const hellosBefore = stub.hellos.length;
  await page.goto(`${stub.origin}/?model=building`);
  await page.waitForFunction('window.__xrayReady === true', null, { timeout: T });
  await page.waitForFunction('window.__xrayAgent && window.__xrayAgent.state().connected', null, { timeout: 60000 });
  check(`${tag} a reload sends hello again`, stub.hellos.length > hellosBefore);
  check(`${tag} the screenshot toggle is not persisted across a reload`, (await page.evaluate(() => window.__xrayAgent.allowScreenshots())) === false && code(await stub.call('screenshot', {})) === 'consent_required');
  check(`${tag} the meta is gone again after the reload`, await page.evaluate(() => document.querySelector('meta[name="xray-agent"]') === null));

  // ---- a page without the meta never loads the client
  const plain = await ctx.newPage();
  await plain.goto(`http://127.0.0.1:${port}/?model=building`);
  await plain.waitForFunction('window.__xrayReady === true', null, { timeout: T });
  await plain.waitForTimeout(800);
  check(`${tag} a page without the tag has no agent client, chip or hook`, await plain.evaluate(() => !window.__xrayAgent && !document.getElementById('xray-agent-chip')));
  await plain.close();

  // the stub does not proxy vite's HMR websocket (the dev page asks for it anyway)
  const real = errors.filter((e) => !/favicon|WebSocket connection to 'ws:/i.test(e));
  check(`${tag} zero console errors`, real.length === 0, real.slice(0, 3).join(' | '));
  console.log(`pictures: ${outDir}`);
  await ctx.close();
}

let browser;
let exitCode = 0;
try {
  await waitForServer();
  await startStub();
  browser = await chromium.launch({ args: GL });
  await run(browser);
  if (checks.some((c) => !c.ok)) exitCode = 1;
  console.log(`\n${checks.filter((c) => c.ok).length}/${checks.length} checks passed`);
} catch (e) {
  console.error(e);
  exitCode = 1;
} finally {
  if (browser) await browser.close();
  stub.server?.closeAllConnections?.();
  stub.server?.close();
  vite.kill('SIGTERM');
}
process.exit(exitCode);
