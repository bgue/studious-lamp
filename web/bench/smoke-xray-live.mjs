// Smoke for `xray live` (tools/xray/live.mjs): the interpreter on piped input and on an emulated terminal.
// Runs `node tools/xray.mjs live ../models/AC20-FZK-Haus.ifc --out DIR` with a script on standard input: task mode (the default) with the many-shots
// example (repeat with, repeat for each storey, export picture), `run ... into`, a handler that outlives its chunk, `.shot`, `.camera`, `.js` (an
// expression, a block, out()), `.mode film` and a film chunk with a block, a deliberate syntax error (exit code 2 at the end, the other stills written).
// Then an emulated terminal (a PassThrough stream with readline in terminal mode): prompts, a continuation prompt, a still, an error, Ctrl-C twice.
// Needs Playwright with Chromium. No server port. Usage: node bench/smoke-xray-live.mjs
import { spawn } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, readdirSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { PassThrough } from 'node:stream';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const model = resolve(root, '..', 'models', 'AC20-FZK-Haus.ifc');

let passed = 0;
let failed = false;
const check = (name, ok, detail = '') => {
  if (ok) passed++; else failed = true;
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`);
};
const png = (file) => {
  if (!existsSync(file)) return null;
  const b = readFileSync(file);
  return b.length > 24 && b.readUInt32BE(0) === 0x89504e47 ? { w: b.readUInt32BE(16), h: b.readUInt32BE(20), bytes: b.length } : null;
};

/** Run the CLI with `input` on standard input. Returns { code, stdout, stderr }. */
function runCli(args, input, ms = 300000) {
  return new Promise((res) => {
    const child = spawn(process.execPath, ['tools/xray.mjs', 'live', ...args], { cwd: root, stdio: ['pipe', 'pipe', 'pipe'], env: { ...process.env, XRAY_HISTFILE: join(tmpdir(), 'xray-live-smoke-hist-unused') } });
    let stdout = '';
    let stderr = '';
    child.stdout.on('data', (d) => (stdout += d));
    child.stderr.on('data', (d) => (stderr += d));
    const timer = setTimeout(() => { try { process.kill(child.pid, 'SIGTERM'); } catch { /* gone */ } }, ms);
    child.on('close', (code) => { clearTimeout(timer); res({ code, stdout, stderr }); });
    child.stdin.end(input);
  });
}

const tmp = mkdtempSync(join(tmpdir(), 'xray-live-smoke-'));
try {
  // ---- piped: task mode, then film mode
  const out = join(tmp, 'out');
  const script = [
    '-- many shots, task mode (the default)',
    'mode solid',
    'repeat with a from 0 to 270 by 90',
    '  camera azimuth a elevation 25 fov 30 distance 30 m',
    '  export picture(name = "orbit-" & a, width = 640, height = 400)',
    'end repeat',
    'repeat for each storey in storeys',
    '  section box around where storey = the name of it',
    '  camera top fov 2 fit model',
    '  export picture(name = "plan-" & the name of it, width = 640, height = 400)',
    'end repeat',
    'run model.info into info',
    'log "info: " & the result',
    'on twice n',
    '  log "twice " & n & n',
    'end twice',
    'twice "ab"',
    '.shot current 480x300',
    '.camera',
    '.js app.loaded.model.elements.length',
    '.js',
    'const n = app.loaded.model.elements.length;',
    'await out("count.json", { n });',
    'return n;',
    '.end',
    '.js out("note.txt", "hello")',
    '.mode film',
    'repeat with a from 0 to 1',
    '  camera azimuth a * 90 elevation 20 fov 30 distance 25 m',
    '  export picture(name = "film-" & a, width = 320, height = 200)',
    'end repeat',
    'mode solidd',
    'mode ghost',
    '',
  ].join('\n');
  const r = await runCli([model, '--out', out], script);
  check('piped session exits with 2 (a compile error)', r.code === 2, `code ${r.code}`);
  check('banner names the model and the out folder', /xray live: AC20-FZK-Haus\.ifc, \d+ elements, out /.test(r.stdout), r.stdout.split('\n')[0]);
  check('no prompts on piped input', !r.stdout.includes('xray> ') && !r.stdout.includes('...> '));
  for (const n of ['orbit-0', 'orbit-90', 'orbit-180', 'orbit-270']) {
    const p = png(join(out, `${n}.png`));
    check(`task mode still ${n}.png is 640x400`, !!p && p.w === 640 && p.h === 400 && p.bytes > 2000, p ? `${p.w}x${p.h} ${p.bytes} bytes` : 'missing');
  }
  const plans = existsSync(out) ? readdirSync(out).filter((f) => /^plan-.*\.png$/.test(f)) : [];
  check('a plan still for each storey', plans.length >= 2, plans.join(', '));
  check('saved lines are printed with the size', /saved .*orbit-0\.png 640x400/.test(r.stdout));
  const cur = png(join(out, 'current.png'));
  check('.shot writes current.png at the size given', !!cur && cur.w === 480 && cur.h === 300, cur ? `${cur.w}x${cur.h}` : 'missing');
  check('run ... into / the result works in task mode', /info: .*elements/.test(r.stdout) || /\d+ elements, \d+ classes/.test(r.stdout), '');
  check('a handler stays for the next chunk', /twice abab/.test(r.stdout));
  check('.camera prints the camera', /"azimuth":/.test(r.stdout));
  check('.js expression prints its value', /^\d+$/m.test(r.stdout));
  let count = null;
  try { count = JSON.parse(readFileSync(join(out, 'count.json'), 'utf8')).n; } catch { /* missing */ }
  check('.js block wrote count.json through out()', typeof count === 'number' && count > 0, String(count));
  check('out() wrote note.txt', existsSync(join(out, 'note.txt')) && readFileSync(join(out, 'note.txt'), 'utf8') === 'hello');
  for (const n of ['film-0', 'film-1']) {
    const p = png(join(out, `${n}.png`));
    check(`film mode still ${n}.png is 320x200`, !!p && p.w === 320 && p.h === 200, p ? `${p.w}x${p.h}` : 'missing');
  }
  check('the syntax error is printed like film --check', /chunk:error 1:6 \[value\.type\] `solidd` is not a mode/.test(r.stderr), r.stderr.split('\n').find((l) => l.includes('solidd')) ?? '');
  check('the chunk after the error ran', !/ghost.*error/.test(r.stderr));

  // ---- exit code 3: a run that fails
  const out2 = join(tmp, 'out2');
  const r3 = await runCli([model, '--out', out2], '.op nosuch.operator\n');
  check('a failed run exits with 3', r3.code === 3, `code ${r3.code}`);
  const r0 = await runCli([model, '--out', out2], '.ops camera\n.quit\n');
  check('.ops lists operators and a clean session exits with 0', r0.code === 0 && /camera\.get/.test(r0.stdout), `code ${r0.code}`);

  // ---- try / catch and `is empty` against the real viewer (piped)
  const out4 = join(tmp, 'out4');
  const r4 = await runCli([model, '--out', out4], [
    'try',
    '  put 1 / 0 into x',
    'catch problem',
    '  log "caught " & the code of problem & " line " & the line of problem',
    'end try',
    'stop on error',
    'try',
    '  run issue.update(id = "no-such-issue", fields = "status: Closed")',
    'catch e',
    '  log "refused " & the code of e',
    'end try',
    'put 0 into blank',
    'put 0 into filled',
    'put the count of elements where class = IfcWall into walls',
    'repeat for each element in everything',
    '  if property "Pset_WallCommon.IsExternal" of it is empty then',
    '    add 1 to blank',
    '  else',
    '    add 1 to filled',
    '  end if',
    'end repeat',
    'put blank + filled > 0 into seen',
    'put walls >= 0 into counted',
    'log "split " & seen & " walls " & counted',
    'if "x" is one of "a", "x" and "7" is a number then log "tests ok"',
    '',
  ].join('\n'));
  check('try/catch: a run-time error is caught with its code and line', /caught value\.math line 3/.test(r4.stdout), r4.stdout.split('\n').find((l) => l.includes('caught')) ?? r4.stderr.slice(0, 200));
  check('try/catch: a refused operator is caught despite stop on error', /refused op\.refused/.test(r4.stdout) && r4.code === 0, `code ${r4.code} ${r4.stderr.slice(0, 200)}`);
  check('is empty / is one of / is a number run against the real model', /split true walls true/.test(r4.stdout) && /tests ok/.test(r4.stdout), r4.stderr.slice(0, 200));
  // ---- `matches`, units and fire ratings against real elements
  const out5 = join(tmp, 'out5');
  const r5 = await runCli([model, '--out', out5], [
    'put 0 into total',
    'put 0 into named',
    'put 0 into tall',
    'repeat for each element in everything',
    '  add 1 to total',
    '  if the class of it matches "Ifc@*" then add 1 to named',
    '  if the minutes of "EI 60" >= 60 and 900 mm < 1 m then add 1 to tall',
    'end repeat',
    'put named = total and total > 0 into allNamed',
    'put tall = total into allTall',
    'log "matched " & allNamed & " units " & allTall',
    'if "REI 90" >= "EI 60" and not "E 60" >= "EI 60" then log "ratings ok"',
    '',
  ].join('\n'));
  check('matches runs on the class of every real element', /matched true units true/.test(r5.stdout), r5.stdout.split('\n').find((l) => l.includes('matched')) ?? r5.stderr.slice(0, 200));
  check('a unit comparison and fire ratings run in a real task', /ratings ok/.test(r5.stdout), r5.stderr.slice(0, 200));

  // ---- objects and relations on the real model
  const out6 = join(tmp, 'out6');
  const r6 = await runCli([model, '--out', out6], [
    'put 0 into hosted',
    'put 0 into wallHosts',
    'put 0 into back',
    'repeat for each element in class IfcDoor',
    '  put the host of it into h',
    '  if h is not empty then add 1 to hosted',
    '  if h is not empty and the class of h begins with "IfcWall" then add 1 to wallHosts',
    '  put the fillers of h into f',
    '  if f contains it then add 1 to back',
    'end repeat',
    'log "doors " & the count of class IfcDoor & " hosted " & hosted & " walls " & wallHosts & " back " & back',
    'repeat for each element in class IfcDoor',
    '  put the storey of it into st',
    '  log "storey " & the name of st & " has " & the count of st & " elements"',
    '  log "height mm " & the height of it in mm',
    '  exit repeat',
    'end repeat',
    'put the model into m',
    'log "model " & m & " " & the count of m',
    '',
  ].join('\n'));
  const line6 = r6.stdout.split('\n').find((l) => l.includes('doors ')) ?? '';
  const nums = /doors (\d+) hosted (\d+) walls (\d+) back (\d+)/.exec(line6);
  check('relations: the doors of the real model have host walls, and the walls list them back', !!nums && +nums[1] > 0 && +nums[2] > 0 && nums[2] === nums[3] && nums[2] === nums[4], line6 || r6.stderr.slice(0, 300));
  check('objects: a storey object, its elements, a height in mm and the model object', /storey .+ has \d+ elements/.test(r6.stdout) && /height mm \d/.test(r6.stdout) && /model .+ \d+/.test(r6.stdout), r6.stdout.slice(-300) + r6.stderr.slice(0, 200));

  // ---- an emulated terminal
  const { runLive } = await import(pathToFileURL(join(root, 'tools', 'xray', 'live.mjs')).href);
  const input = new PassThrough();
  const output = new PassThrough();
  let screen = '';
  output.on('data', (d) => (screen += d));
  const errs = [];
  const hist = join(tmp, 'history');
  const out3 = join(tmp, 'out3');
  const done = runLive([model, '--out', out3], { input, output, tty: true, err: (s) => errs.push(s), out: (s) => output.write(`${s}\n`), historyFile: hist });
  const until = async (pred, ms = 120000) => { const t0 = Date.now(); while (!pred() && Date.now() - t0 < ms) await new Promise((x) => setTimeout(x, 100)); return pred(); };
  const type = async (line, expect) => { const n = (screen.match(expect) ?? []).length; input.write(`${line}\n`); await until(() => (screen.match(expect) ?? []).length > n); };
  await until(() => screen.includes('xray> '));
  await type('mode solid', /xray> /g);
  await type('repeat with a from 0 to 1', /\.\.\.> /g);
  await type('  export picture(name = "tty-" & a, width = 320, height = 200)', /\.\.\.> /g);
  await type('end repeat', /saved .*tty-1\.png 320x200/g);
  await until(() => screen.split('xray> ').length > 3);
  await type('mode solidd', /xray> /g);
  await type('repeat with a from 0 to 1', /\.\.\.> /g);
  input.write('\x03');
  await until(() => screen.includes('^C'));
  await type('.verbose off', /verbose off/g);
  input.write('\x03');
  await until(() => screen.includes('press Ctrl-C again'));
  input.write('\x03');
  const code = await done;
  check('terminal: a prompt, a continuation prompt and the saved stills', screen.includes('xray> ') && screen.includes('...> ') && !!png(join(out3, 'tty-0.png')) && !!png(join(out3, 'tty-1.png')));
  check('terminal: the error is printed and the session goes on', errs.some((e) => /solidd/.test(e)) && screen.includes('verbose off'));
  check('terminal: Ctrl-C drops a pending block; twice at the prompt leaves with 0', screen.includes('^C') && code === 0, `code ${code}`);
  const h = existsSync(hist) ? readFileSync(hist, 'utf8').split('\n').filter(Boolean) : [];
  check('terminal: the history file has the lines', h.includes('mode solid') && h.includes('end repeat'), `${h.length} lines`);
} catch (e) {
  failed = true;
  console.log(`FAIL smoke crashed: ${e?.stack ?? e}`);
} finally {
  rmSync(tmp, { recursive: true, force: true });
}
console.log(`${passed} checks passed${failed ? ', some failed' : ''}`);
process.exit(failed ? 1 : 0);
