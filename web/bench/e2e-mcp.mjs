// End-to-end check of agent control (docs/design/agent-mcp.md): the real xray-mcp server serves the built single-file viewer, a
// headless browser opens it, and this script plays the MCP client over the server's stdin/stdout. Needs `npm run bundle` first.
//   node bench/e2e-mcp.mjs [screenshot.png]      exit code 1 if any check fails
import { createRequire } from 'node:module';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
process.chdir(root);
function loadPlaywright() {
  const candidates = [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright'].filter(Boolean);
  for (const c of candidates) {
    try { return createRequire(import.meta.url)(c); } catch { /* try next */ }
  }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium } = loadPlaywright();
let failed = 0;
import { spawn } from 'node:child_process';
const port = Number(process.env.MCP_PORT ?? 7899);
const srv = spawn('node', ['tools/xray-mcp.mjs', '--no-open', '--port', String(port), '--viewer', 'dist-single/xray-viewer.html'], { stdio: ['pipe', 'pipe', 'pipe'] });
let buf = ''; const waiters = new Map(); let nid = 1; let errlog = '';
srv.stderr.on('data', d => { errlog += d; });
srv.stdout.on('data', d => { buf += d; let i; while ((i = buf.indexOf('\n')) >= 0) { const line = buf.slice(0, i); buf = buf.slice(i + 1); if (!line.trim()) continue; const m = JSON.parse(line); waiters.get(m.id)?.(m); } });
const rpc = (method, params) => new Promise(r => { const id = nid++; waiters.set(id, r); srv.stdin.write(JSON.stringify({ jsonrpc: '2.0', id, method, params }) + '\n'); });
const call = async (name, args) => { const m = await rpc('tools/call', { name, arguments: args }); const c = m.result?.content?.[0]; return { err: m.result?.isError, text: c?.type === 'text' ? c.text : `[${c?.type} ${c?.mimeType} ${c?.data?.length}]` }; };
const ok = (n, c, d = '') => { if (!c) failed++; console.log(`${c ? 'PASS' : 'FAIL'} ${n} ${d}`.slice(0, 300)); };
await new Promise(r => setTimeout(r, 4000));
const init = await rpc('initialize', { protocolVersion: '2025-06-18', capabilities: {}, clientInfo: { name: 'e2e', version: '1' } });
ok('initialize', init.result?.protocolVersion === '2025-06-18');
srv.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' }) + '\n');
ok('not_connected before page', (await call('model_info', {})).text.startsWith('not_connected'));
const b = await chromium.launch(); const page = await (await b.newContext({ viewport: { width: 1400, height: 900 } })).newPage();
await page.goto(`http://127.0.0.1:${port}/?model=building`);
await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 240000 });
await page.waitForFunction('window.__xrayAgent && window.__xrayAgent.state().connected', null, { timeout: 30000 }).catch(() => {});
ok('meta removed', await page.evaluate(() => !document.querySelector('meta[name=xray-agent]')));
const mi = await call('model_info', {}); ok('model_info', !mi.err, mi.text.slice(0, 400));
const q = await call('query', { criteria: 'class = IfcBeam', limit: 3 }); ok('query', !q.err && /"count":\s*\d+/.test(q.text), q.text.slice(0, 160));
const sc = await call('script_check', { text: 'fly to where class = IfcBeam over 1 second\ncaption "beams" for 1 second' }); ok('script_check', !sc.err, sc.text.slice(0, 160));
const run = await call('script_run', { text: 'isolate class IfcBeam\nfly to class IfcBeam over 1 second', say: 'Isolating the beams', leave: true }); ok('script_run', !run.err, run.text);
const runId = run.err ? null : JSON.parse(run.text).runId;
let st; for (let i = 0; i < 40 && runId; i++) { st = await call('script_status', { runId }); if (!/"running"/.test(st.text)) break; await new Promise(r => setTimeout(r, 500)); }
ok('script_status done', st && /"done"/.test(st.text), st?.text);
const ids = q.err ? [] : JSON.parse(q.text).globalIds.slice(0, 2);
const ip = await call('issue_propose', { title: 'Check wall junction', say: 'Proposing an issue on two walls', globalIds: ids, priority: 'High' }); ok('issue_propose', !ip.err, ip.text);
const il = await call('issue_list', {}); ok('issue_list has proposal', /"proposal"/.test(il.text), il.text.slice(0, 160));
ok('screenshot refused', (await call('screenshot', { say: 'look' })).text.startsWith('consent_required'));
await page.evaluate(() => window.__xrayAgent.allowScreenshots(true));
const shot = await call('screenshot', { say: 'Taking a look', width: 640 }); ok('screenshot allowed', /image\/png/.test(shot.text), shot.text);
const ol = await call('op_list', { text: 'select' }); ok('op_list', !ol.err && /"select\.where"/.test(ol.text) && /"effect":\s*"view"/.test(ol.text), ol.text.slice(0, 160));
const orr = await call('op_run', { id: 'model.info' }); ok('op_run read without say', !orr.err && /"ok":\s*true/.test(orr.text), orr.text.slice(0, 160));
ok('op_run view needs say', (await call('op_run', { id: 'select.where', params: { criteria: 'class = IfcBeam' } })).text.startsWith('bad_args'));
const ov = await call('op_run', { id: 'select.where', params: { criteria: 'class = IfcBeam' }, say: 'Selecting the beams' }); ok('op_run view', !ov.err && /"ok":\s*true/.test(ov.text), ov.text.slice(0, 160));
ok('op_run bad_params', (await call('op_run', { id: 'select.where', params: { criteria: 5 }, say: 'x' })).text.startsWith('bad_params'));
ok('op_run unknown_op', (await call('op_run', { id: 'no.such' })).text.startsWith('unknown_op'));
ok('op_run refuses a file', (await call('op_run', { id: 'select.where', params: { criteria: { $file: 'a' } } })).text.startsWith('bad_params'));
ok('op_run does not offer an operator without the mcp surface', (await call('op_run', { id: 'config.reset', say: 'Resetting' })).text.startsWith('unknown_op'));
ok('bad_args without say', (await call('script_run', { text: 'wait 1' })).text.startsWith('bad_args'));
ok('chip visible', await page.evaluate(() => [...document.querySelectorAll('*')].some(e => /Agent connected/.test(e.textContent ?? '') && e.offsetParent !== null)));
if (process.argv[2]) await page.screenshot({ path: process.argv[2] });
ok('token not in url/storage/stderr', await page.evaluate(() => !/[0-9a-f]{32}/.test(location.href + JSON.stringify(localStorage) + JSON.stringify(sessionStorage))) && !/[0-9a-f]{32}/.test(errlog));
await b.close(); srv.stdin.end(); srv.kill();
console.log(failed ? `${failed} failed` : "all checks passed"); process.exit(failed ? 1 : 0);
