// Runs a task script (`script task`) from the Script tab on Process-Plant: it changes a setting, loads the sample issues, updates one issue,
// asks a question (the dialog is answered here), takes a still; then ONE Undo puts the setting and the issue back. Screenshots (when
// SHOT_DIR is set) show the Script tab running the task and the question.
// Usage: SMOKE_PORT=5797 SHOT_DIR=/tmp/shots node bench/smoke-script-task.mjs    (SMOKE_REUSE=1 uses a server already on that port)
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5811);
const base = `http://127.0.0.1:${port}`;
const candidates = [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright', 'playwright'].filter(Boolean);
let chromium;
for (const c of candidates) { try { ({ chromium } = createRequire(import.meta.url)(c)); break; } catch { /* next */ } }
if (!chromium) throw new Error('playwright not found; set PLAYWRIGHT_MODULE');

let vite = null;
let viteLog = '';
if (!process.env.SMOKE_REUSE) {
  vite = spawn(resolve(root, 'node_modules/.bin/vite'), ['--config', resolve(here, 'vite.smoke.config.mjs'), '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
  vite.stdout.on('data', (d) => (viteLog += d));
  vite.stderr.on('data', (d) => (viteLog += d));
}
async function waitForServer() {
  for (let i = 0; i < 100; i++) {
    try { const r = await fetch(`${base}/`); if (r.ok) return; } catch { /* retry */ }
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error('vite did not start:\n' + viteLog);
}
const checks = [];
const check = (name, ok, detail = '') => { checks.push(ok); console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`); };

let browser;
let failed = false;
const shotDir = process.env.SHOT_DIR;
try {
  await waitForServer();
  browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 2, acceptDownloads: true });
  const page = await ctx.newPage();
  page.setDefaultTimeout(240000);
  await page.goto(`${base}/?model=process-plant`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000, polling: 500 });
  await page.waitForFunction('!!window.__xrayScript && !!window.__xrayRightSidebar && !!window.__xrayUndo && !!window.__xrayIssues', null, { timeout: 60000, polling: 500 });
  await page.evaluate(() => window.__xrayRightSidebar.open('script'));
  await page.waitForSelector('[data-script-text]', { state: 'visible' });

  const fps = () => page.evaluate(() => { try { return JSON.parse(localStorage.getItem('xray.record.options') ?? '{}').fps ?? null; } catch { return null; } });
  const issue1 = () => page.evaluate(() => { const all = window.__xrayIssues.controller.bcf.currentTopics; const t = all.find((x) => x.pinNumber === 1); return { status: t ? t.topicStatus : null, n: all.length }; });
  const fps0 = await fps();
  const issues0 = await issue1();
  console.log(`before: fps ${fps0}, issue 1 ${JSON.stringify(issues0)}`);
  await page.evaluate(() => window.__xrayUndo.clear());

  const task = [
    'script task',
    '-- Close issue #1 after asking which status to use, change a setting, take a still.',
    'ask "Which status for issue 1?" default "Open"',
    'put it into newStatus',
    'run settings.set(path = "film.record.fps", value = 24)',
    'run issues.loadSample',
    'run issue.update(number = 1, fields = "status: " & newStatus)',
    'run issues.summary',
    'log "issues: " & the result',
    'export still.take(width = 320, height = 200)',
    'log "status of 1 is now " & newStatus',
  ].join('\n');
  await page.fill('[data-script-text]', task);
  await page.waitForTimeout(600);
  const pre = await page.evaluate(() => window.__xrayScript.state());
  check('the editor knows it is a task (button reads "Run task", no errors)', pre.task === true && pre.errors === 0 && (await page.textContent('[data-act=run]')) === 'Run task', JSON.stringify({ task: pre.task, errors: pre.errors, status: pre.status }));

  const download = page.waitForEvent('download', { timeout: 120000 }).catch(() => null);
  await page.click('[data-act=run]');
  await page.waitForSelector('[data-task-dialog=ask]', { state: 'visible', timeout: 60000 });
  check('the question opens a dialog with the default filled in', (await page.inputValue('[data-task-input]')) === 'Open');
  if (shotDir) await page.screenshot({ path: `${shotDir}/task-question.png` });
  await page.fill('[data-task-input]', 'Closed');
  await page.click('[data-task-btn=OK]');
  await page.waitForFunction(() => !window.__xrayScript.state().running, null, { timeout: 120000, polling: 300 });
  const st = await page.evaluate(() => window.__xrayScript.state());
  console.log(`after the task: ${JSON.stringify({ status: st.status, log: st.taskLog, result: st.taskResult && { ok: st.taskResult.ok, steps: st.taskResult.steps, undoable: st.taskResult.undoable, notUndone: st.taskResult.notUndone } })}`);
  check('the task finished', st.taskResult?.ok === true, st.taskResult?.message);
  check('the answer was used (log line)', st.taskLog.some((l) => l.includes('status of 1 is now Closed')));
  const dl = await download;
  check('the still was handed out (a download)', !!dl, dl?.suggestedFilename());
  check('the setting changed (film.record.fps = 24)', (await fps()) === 24, String(await fps()));
  const after = await issue1();
  check('issue 1 is Closed', after?.status === 'Closed', JSON.stringify(after));
  check('the run is one undo step labelled Task', await page.evaluate(() => { const l = window.__xrayUndo.list().undo; return l.length >= 1 && l[l.length - 1].kind === 'task'; }));
  if (shotDir) await page.screenshot({ path: `${shotDir}/task-done.png` });

  await page.evaluate(() => window.__xrayUndo.undo());
  await page.waitForFunction(() => !window.__xrayUndo.settling, null, { timeout: 20000, polling: 200 });
  await page.waitForTimeout(800);
  const fps1 = await fps();
  const issues1 = await issue1();
  check('one Undo puts the setting back (30 is the default of an unset one)', (fps1 ?? 30) === (fps0 ?? 30), `${fps0} -> ${fps1}`);
  check('one Undo takes the loaded issues away again', issues1.n === issues0.n && issues1.status === issues0.status, `${issues0.n} -> ${issues1.n}`);
  check('nothing left to undo from the task', await page.evaluate(() => !window.__xrayUndo.list().undo.some((e) => e.kind === 'task')));
} catch (e) {
  failed = true;
  console.log('ERROR', e);
} finally {
  await browser?.close();
  if (vite) vite.kill();
}
console.log(`\n${checks.filter(Boolean).length}/${checks.length} checks passed`);
if (failed || checks.some((c) => !c)) process.exitCode = 1;
