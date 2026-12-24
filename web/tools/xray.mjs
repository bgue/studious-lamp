#!/usr/bin/env node
// xray: run viewer operators with no viewer (docs/design/operators.md section 5).
//   node tools/xray.mjs ops list [--json] [--surface S] [--group G] [--text T]
//   node tools/xray.mjs ops show <id>
//   node tools/xray.mjs run <op> [--param k=v ...] [--params FILE.json] [--select CRITERIA] [--issues FILE.bcfzip|list.json|list.csv] [--out PATH] [--yes] [--json] [model.ifc ...]
//   node tools/xray.mjs run-task task.xrayanim [--param k=v ...] [--answer TEXT ...] [--yes] [--issues FILE] [--out DIR] [--json] [model.ifc ...]
//   node tools/xray.mjs batch jobs.json [--issues FILE] --out DIR [--render] [--watch] [model.ifc ...]       many overhead files from one load (issues.overheadBatch); --watch runs again when an input changes
//   node tools/xray.mjs extract page.html|page.svg --out DIR                                      the public data block of an issue page as issues.json and its pictures (tools/xray/extract.mjs)
//   node tools/xray.mjs film script.xrayanim model.ifc --out DIR [--stills-only] [--check] ...     a script as a film with subtitles, chapters, stills (tools/xray/film.mjs)
//   node tools/xray.mjs check rules.xrayanim model.ifc [more.ifc] [--report out.csv|json|bcf] [--json] [--param k=v]   run the check blocks of a task and report them (tools/xray/check.mjs)
//   node tools/xray.mjs live [model.ifc ...] [--out DIR] [--show] [--size WxH]                    an interactive interpreter for xrayanim scripts (tools/xray/live.mjs)
//   --render (issues.overhead, batch): 3D pictures and PNG files from a headless Chromium (tools/xray/render.mjs; Playwright is optional)
// The operators are the ones of the viewer's registry (src/ops); here they run against the model files on the command line (web-ifc, no
// meshes kept), a selection that lives for the run and the issues of a bcfzip. Operators that need the viewer are refused with a reason.
// The TypeScript is bundled for Node on first use into tools/xray/xray.bundle.mjs (vite ssr, the way tools/xray-replay.mjs does it) and
// rebuilt when its sources are newer.
// Exit codes: 0 done; 1 bad input (usage, unknown operator, bad parameters, unreadable file); 2 refused (needs the viewer, no model, the
// operator's poll, not allowed, needs --yes); 3 the operator failed. A JSON result goes to standard output, progress and the summary to standard error.
import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import * as fs from 'node:fs';
import { existsSync, readFileSync, realpathSync, renameSync, rmSync, statSync } from 'node:fs';
import { basename, dirname, extname, isAbsolute, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

export const EXIT_OK = 0;
export const EXIT_INPUT = 1;
export const EXIT_REFUSED = 2;
export const EXIT_FAILED = 3;

const here = dirname(fileURLToPath(import.meta.url));
const webRoot = resolve(here, '..');
const bundleDir = join(here, 'xray');
const bundleFile = join(bundleDir, 'xray.bundle.mjs');
const RESULT_SCHEMA = 'xray-run/1';

class CliError extends Error {
  constructor(message, code = EXIT_INPUT) {
    super(message);
    this.code = code;
  }
}
const bad = (m) => new CliError(m, EXIT_INPUT);
/** The properties of an object that are set (not undefined): options are copied without one conditional spread each. */
const defined = (o) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== undefined));

// ---------------------------------------------------------------- the TypeScript bundle

function newestMtime(path) {
  if (!existsSync(path)) return 0;
  const st = statSync(path);
  if (!st.isDirectory()) return st.mtimeMs;
  let m = 0;
  for (const name of fs.readdirSync(path)) if (!name.endsWith('.bundle.mjs') && !name.startsWith('.build-')) m = Math.max(m, newestMtime(join(path, name)));
  return m;
}

/** The bundled operator registry and headless context: rebuilt when missing or older than its sources. Returns its path. */
export async function ensureBundle() {
  const sources = [join(webRoot, 'src'), join(bundleDir, 'entry.ts')];
  const built = existsSync(bundleFile) ? statSync(bundleFile).mtimeMs : 0;
  if (built > 0 && built >= Math.max(...sources.map(newestMtime))) return bundleFile;
  const { build } = await import(pathToFileURL(join(webRoot, 'node_modules', 'vite', 'dist', 'node', 'index.js')).href);
  // build into a private directory, then rename: two runs at once cannot leave a half-written bundle behind
  const tmp = join(bundleDir, `.build-${process.pid}`);
  try {
    await build({
      root: webRoot,
      configFile: false,
      logLevel: 'silent',
      publicDir: false,
      build: {
        ssr: join(bundleDir, 'entry.ts'),
        outDir: tmp,
        emptyOutDir: true,
        minify: false,
        target: 'node22',
        rollupOptions: { output: { format: 'es', entryFileNames: 'xray.bundle.mjs', codeSplitting: false } },
      },
    });
    renameSync(join(tmp, 'xray.bundle.mjs'), bundleFile);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
  return bundleFile;
}

import { createDirCache } from './xray/cache.mjs';
import { createWatchLoop, fsWatch } from './xray/watch.mjs';
import { MISSING as RENDER_MISSING, RenderUnavailable, createRenderer, loadPlaywright } from './xray/render.mjs';

/** The model cache of --cache DIR or XRAY_CACHE_DIR; undefined (nothing read or written) when neither is given. */
const cacheOf = (cmd) => {
  const dir = cmd.cache ?? process.env.XRAY_CACHE_DIR;
  return dir ? { cache: createDirCache(dir, bundleFile) } : {};
};

const loadLib = async () => import(pathToFileURL(await ensureBundle()).href);

// ---------------------------------------------------------------- help

const HELP = `xray: run viewer operators on IFC files, with no viewer

Usage:
  xray ops list [--json] [--surface palette|cli|mcp|script] [--group G] [--text T]
  xray ops show <operator> [--json]
  xray run <operator> [--param name=value ...] [--params FILE.json] [--select CRITERIA]
           [--issues FILE.bcfzip|list.json|list.csv] [--issues-param name=value ...] [--out PATH] [--yes] [--json] [--cache DIR] [model.ifc ...]
  xray run-task <task.xrayanim> [--param name=value ...] [--answer TEXT ...] [--yes] [--select CRITERIA] [--issues FILE] [--out DIR] [--json] [model.ifc ...]
  xray batch <jobs.json> [--issues FILE ...] --out DIR [--json] [--render] [--cache DIR] [--watch] [model.ifc ...]
  xray dispatch export [--config settings.json] [--issues FILE] [--reported FILE ...] [--go-on 12,15] --out problem.json [model.ifc ...]
  xray dispatch solve problem.json [--effort 1..100 | --solver "python solve.py"] --out solution.json
  xray dispatch check problem.json solution.json [--at-a-time 2] [--trip 30] [--json]
  xray dispatch pages problem.json solution.json [--plan plan-1] --issues FILE --out DIR [model.ifc ...]
  xray phone-test --out FILE.html [--to https://HOST]
  xray responses add|list|apply|revoke|clean|verify --register DIR ...
  xray serve --register DIR [--port 8787]
  xray extract <page.html|page.svg> --out DIR
  xray film <script.xrayanim> <model.ifc> --out DIR [--size 1920x1080] [--fps 30] [--format mp4|webm|png] [--stills-only] [--check] [--json] [--verbose] [--tree FILE.tree.json ...]
            [--param name=value ...] [--use-dir DIR] [--earlier old.ifc] [--plan build.4d.json] [--issues FILE] [--cloud FILE]
  xray check <rules.xrayanim> <model.ifc> [more.ifc ...] [--report out.csv|out.json|out.bcf] [--json] [--param name=value ...] [--viewer FILE|URL] [--size 1280x720] [--tree FILE.tree.json ...]
  xray live [model.ifc ...] [--tree FILE.tree.json ...] [--out DIR] [--show] [--size 1600x1000] [--viewer FILE|URL] [--issues FILE] [--plan build.4d.json] [--cloud FILE] [--earlier old.ifc] [--use-dir DIR]

Commands:
  run-task     run a task script (its first line is "script task") one statement after another; --answer gives the answers of ask, answer and
               confirm in order (else their defaults), --yes confirms a destructive operator; an operator that needs the viewer stops the task with a reason
  ops list     the operators, with effect and whether they run without the viewer (--json: the list as data)
  ops show     one operator with its parameters
  run          run one operator on the model files given
  batch        run the overhead jobs of a job file (issues.overheadBatch) on one load of the model and the issues; --watch runs it again when an input changes
  dispatch     plan who does which issues, in which order: export writes the problem (who may do what, where, how long), solve finds plans with the
               small planner built in or with the program of --solver (run as <command> problem.json solution.json; the command comes only from here,
               never from a file), check works every rule and number of a solution out again, pages writes one issue page for each walk of a plan
  phone-test   a page to open on a phone the way your crew opens its pages: does it keep marks, take photos, read GPS and compass, hand over a file (and
               with --to reach your server)? It records a walk, guides you back to a spot, and makes a report without any position
  responses    optional: give exported pages an address, so that people on site can send their updates to the office; then list them and take them in
               (xray responses --help). A page that did not go through "responses add" cannot send anything
  serve        the server these pages send to: it stores what comes in, in the folder of --register
  extract      read the public data block (xray-issues-page/1) of an exported issue page, HTML or SVG: DIR/issues.json (guid, key, position, typed
               properties, links) and DIR/images/<issue>-<id>.jpg (the pictures); no browser needed; exit 1 when the page has no block; xray extract --help
  film         record a script as a film: video, subtitles and chapters (.vtt), stills (.png) and film.json; xray film --help
  check        run the check blocks of a task script on the models and print one line for each rule with its counts; exit 0 all passed (warnings are fine), 4 some element failed,
               2 script errors, 3 the run failed, 5 no Chromium; --report writes the results as csv, json or bcf; xray check --help
  live         an interpreter: the viewer and the model stay loaded, you type xrayanim at a prompt and get stills in --out; xray live --help

Options of run:
  --param k=v    a parameter; the value is read as JSON when it parses, else as text (repeatable)
  --params FILE  parameters from a JSON file (--param wins)
  --select C     start the selection from criteria text, e.g. --select "class = 'IfcWall'"
  --issues FILE  the issues of a .bcf / .bcfzip (alias --bcf), for the operators that read or write issues; or a .json / .csv issue
                 list (the import formats), imported on the fly into an empty list (summary on standard error), so
                 "load a list, render subsets" is one command. --issues-param k=v sets issues.import parameters (tagProp, unit, mapping...).
                 Lists from separate systems: give --issues once per list (CSV or JSON); each keeps the source of its own file.
  --out PATH     where results go. A directory (existing, or ending in /): result.json, selection.json and any file the
                 operator writes. Otherwise one file: the file the operator writes, or else the JSON result.
  --yes          confirm a destructive operator
  --config FILE  run, run-task and batch: a configuration (JSON or YAML); its issues.typeWords says which word people see for an issue type,
                 such as {"Work order": "Task"} ("" shows plain Issue)
  --cache DIR    run and batch: keep what the model load made in DIR (or set XRAY_CACHE_DIR), so the next run of the same file skips the load; one stderr line
                 "[cache] hit|stored <file>". Off unless given. The entries hold the model's properties and geometry like the IFC: keep DIR local, never share it.
  --json         JSON only: no summary line on standard error
  --watch        batch: keep running; when the jobs file, an --issues file, a --since file or a model file changes (a save by rename counts; changes within
                 0.5 s make one run) run the batch again into the same --out, and print one line per run: time, files written, issues, ms. A failed run prints
                 its refusal and the watch goes on. The model stays loaded and is read again only when a model file changed; the jobs file and the lists are read
                 on every run. Needs --out; not with --json. Ctrl-C ends it with exit 0. A --since folder that is --out itself is not watched (the run writes it).
  --render       issues.overhead and batch: draw the 3D pictures with a headless Chromium (needs Playwright: npm i -D playwright &&
                 npx playwright install chromium): the HTML gets the 3D area picture, and next to each file come <name>-3d.png and
                 <name>-split.png (plan and 3D side by side); --param shots=true adds a picture per issue (<name>-shots/<n>.png).
                 Also --param png=false, width=1600, height=1000, scale=2, shotLimit=60. The index gets thumbnails.
  --panes P      issues.overhead and batch, HTML: the panes the page starts with: both (default), plan or 3d (the 3D picture needs --render)
  --panel M      issues.overhead and batch, HTML: the properties panel on the right: closed (default, an edge tab), open, or none
  --photos       issues.overhead and batch, HTML: embed the photos of the issues (flattened, captioned) in the panel's Picture group; only pictures of 1024 px or less
  --progress     issues.overhead and batch, HTML: field progress capture for 4D: pick a pin, mark the activities near it Started, Installed or N %, save a .progress.json (needs --progress-plan)
  --progress-plan F  the 4D plan (xray-4d plan -o build.4d.json) the activities come from; implies --progress
  --updates      issues.overhead and batch, HTML: crews mark issues Done, Not done, Constrained (with a reason) or Question in the panel and save <page>-updates.json (read it with issues.importUpdates)
  --since F      issues.overhead and batch: compare with an earlier pack: F is its issues-state.json (every batch writes one next to index.html) or its folder.
                 Pages mark what is new (solid ring) and changed (dashed ring), list what is no longer listed, and the index counts them;
                 --changed-only keeps only the new and changed issues (needs --since)
  --near-pin N   issues.overhead and batch, HTML with gps: the issue number the page starts in Nearby on (anchored on it)
  --nearby M     issues.overhead and batch, HTML with gps: the radius in metres (5 to 500, default 25) the Nearby mode of the page starts with
  --viewer FILE  with --render: the viewer page to draw with (default: xray-viewer.html when it has the render hook, else a dev server)

A JSON result goes to standard output; progress and the summary go to standard error.
Exit codes: 0 done; 1 bad input (usage, unknown operator, bad parameters, unreadable file);
            2 refused (needs the viewer, no model, nothing selected, not allowed, needs --yes); 3 the operator failed.`;

// ---------------------------------------------------------------- commands

const sha256 = (bytes) => createHash('sha256').update(bytes).digest('hex');

export async function run(argv, io = { out: (s) => process.stdout.write(s + '\n'), err: (s) => process.stderr.write(s + '\n') }) {
  try {
    if (argv[0] === 'live') return (await import('./xray/live.mjs')).runLive(argv.slice(1), { out: io.out, err: io.err });
    if (argv[0] === 'check') return (await import('./xray/check.mjs')).runCheck(argv.slice(1), io);
    if (argv[0] === 'extract') return (await import('./xray/extract.mjs')).runExtract(argv.slice(1), io);
    if (argv[0] === 'responses') return (await import('./xray/responses.mjs')).runResponses(argv.slice(1), io, loadLib);
    if (argv[0] === 'serve') return (await import('./xray/responses.mjs')).runServe(argv.slice(1), io, loadLib);
    if (argv[0] === 'phone-test') return (await import('./xray/phone-test.mjs')).runPhoneTest(argv.slice(1), io, loadLib);
    if (argv[0] === 'film') return (await import('./xray/film.mjs')).runFilm(argv.slice(1), io);
    if (argv.length === 0 || argv.includes('--help') || argv.includes('-h') || argv[0] === 'help') {
      io.out(HELP);
      return argv.length === 0 ? EXIT_INPUT : EXIT_OK;
    }
    const lib = await loadLib();
    lib.registerBuiltinOps(lib.opRegistry);
    let cmd;
    try { cmd = lib.parseCli(argv); } catch (e) { throw bad(e.message); }
    if (cmd.cmd === 'help') { io.out(HELP); return EXIT_OK; }
    if (cmd.cmd === 'list') return opsList(lib, cmd, io);
    if (cmd.cmd === 'show') return opsShow(lib, cmd, io);
    if (cmd.cmd === 'solver') return await runSolver(lib, cmd, io);
    applyConfig(lib, cmd);
    if (cmd.cmd === 'task') return await runTaskCmd(lib, cmd, io);
    if (cmd.watch) return await runWatchCmd(lib, cmd, io);
    return await runOp(lib, cmd, io);
  } catch (e) {
    if (e instanceof CliError) {
      io.err(`xray: ${e.message}`);
      return e.code;
    }
    io.err(`xray: ${e?.stack ?? e}`);
    return 70;
  }
}

/** The words of a command line: spaces part them, quotes keep them together. No shell reads it. */
export function commandWords(text) {
  const out = [];
  for (const m of text.matchAll(/((?:"[^"]*"|'[^']*'|[^\s"'])+)/g)) out.push(m[1].replace(/"([^"]*)"|'([^']*)'/g, (_, a, b) => a ?? b));
  return out;
}

/** `xray dispatch solve --solver CMD`: run an outside solver on the problem, then check what it wrote as any untrusted file. */
async function runSolver(lib, cmd, io) {
  const problemPath = resolve(cmd.problem);
  let problem;
  try { problem = lib.readProblem(Buffer.from(readFileArg(cmd.problem, 'problem').bytes).toString('utf8')); } catch (e) { throw e instanceof CliError ? e : bad(`${cmd.problem}: ${e.message}`); }
  const out = resolve(cmd.out);
  if (existsSync(out) && statSync(out).isDirectory()) throw bad(`--out ${cmd.out} is a folder; give the solution file`);
  const had = existsSync(out) ? statSync(out).mtimeMs : -1;
  const [program, ...args] = commandWords(cmd.solver);
  const limit = (problem.goals.max_seconds ?? 60) * 1.1 + 15;
  const child = spawn(program, [...args, problemPath, out], { stdio: ['ignore', 'ignore', 'pipe'], shell: false });
  child.stderr.on('data', (b) => { if (!cmd.json) process.stderr.write(b); });
  let late = false;
  const stop = setTimeout(() => { late = true; child.kill('SIGTERM'); setTimeout(() => child.kill('SIGKILL'), 5000).unref(); }, (io.solverSeconds ?? limit) * 1000);
  const code = await new Promise((done, no) => { child.on('error', (e) => no(new CliError(`the solver could not be started: ${e.message}`, EXIT_FAILED))); child.on('close', done); }).finally(() => clearTimeout(stop));
  if (code !== 0 && !late) throw new CliError(`the solver ended with exit code ${code}`, EXIT_FAILED);
  if (!existsSync(out) || statSync(out).mtimeMs === had) throw new CliError(late ? 'the solver did not stop in time and wrote no solution' : 'the solver wrote no solution', EXIT_FAILED);
  return runOp(lib, { cmd: 'run', op: 'dispatch.check', params: [['problem', cmd.problem], ['solution', cmd.out]], issuesParams: [], yes: false, json: cmd.json, render: false, files: [] }, io);
}

const headless = (op) => !op.needs.includes('viewer');

function opsList(lib, cmd, io) {
  const filter = {};
  if (cmd.surface) {
    if (!['palette', 'cli', 'mcp', 'script'].includes(cmd.surface)) throw bad(`--surface is palette, cli, mcp or script; got "${cmd.surface}"`);
    filter.surface = cmd.surface;
  }
  if (cmd.group) filter.group = cmd.group;
  if (cmd.text) filter.text = cmd.text;
  const entries = lib.listEntries(lib.opRegistry, filter).sort((a, b) => (a.group === b.group ? (a.id < b.id ? -1 : 1) : a.group < b.group ? -1 : 1));
  if (cmd.json) { io.out(JSON.stringify(entries, null, 1)); return EXIT_OK; }
  const w = Math.max(...entries.map((e) => e.id.length), 2);
  io.out(`${'ID'.padEnd(w)}  ${'EFFECT'.padEnd(11)}  CLI  LABEL`);
  for (const e of entries) io.out(`${e.id.padEnd(w)}  ${e.effect.padEnd(11)}  ${(e.needs.includes('viewer') ? 'no' : 'yes').padEnd(3)}  ${e.label}`);
  io.out(`${entries.length} operators. CLI "yes": runs without the viewer. xray ops show <id> lists the parameters.`);
  return EXIT_OK;
}

function opsShow(lib, cmd, io) {
  const op = lib.opRegistry.get(cmd.id);
  if (!op) throw bad(`no operator "${cmd.id}"; xray ops list shows them`);
  const entry = lib.listEntries(lib.opRegistry, { text: op.id }).find((e) => e.id === op.id);
  if (cmd.json) { io.out(JSON.stringify(entry, null, 1)); return EXIT_OK; }
  io.out(`${op.id}: ${op.label}`);
  if (op.description) io.out(op.description);
  io.out(`effect ${op.effect}; needs ${op.needs.join(', ') || 'nothing'}; ${headless(op) ? 'runs without the viewer' : 'needs the viewer'}`);
  const props = Object.entries(op.params.properties ?? {});
  if (!props.length) io.out('no parameters');
  for (const [k, s] of props) {
    const req = (op.params.required ?? []).includes(k) ? ' (required)' : '';
    const def = s.default !== undefined ? ` default ${JSON.stringify(s.default)}` : '';
    const en = s.enum ? ` one of ${s.enum.join(' | ')}` : '';
    io.out(`  ${k}: ${s.type ?? 'any'}${req}${def}${en}${s.description ? ` - ${s.description}` : ''}`);
  }
  return EXIT_OK;
}

/** A name an operator writes: a file name, or a path below --out ("x-shots/3.png"); never outside it. */
function outName(name) {
  if (!name.includes('/')) return basename(name);
  const parts = name.split('/');
  if (isAbsolute(name) || parts.some((x) => x === '' || x === '.' || x === '..' || /[\\:]/.test(x))) throw new CliError(`the operator named a file outside --out: ${name}`, EXIT_FAILED);
  return name;
}

/** Whether the jobs of a batch ask for rendering (a job with render: true). Errors are left to the operator. */
function jobsWantRender(lib, params) {
  try {
    const ref = params.jobsFile;
    if (!ref?.$file) return false;
    return lib.parseJobs(readFileSync(resolve(ref.$file), 'utf8')).some((j) => j.render === true);
  } catch { return false; }
}

function readFileArg(p, what) {
  const f = resolve(p);
  if (!existsSync(f) || !statSync(f).isFile()) throw bad(`cannot read ${what} ${p}`);
  return { name: basename(f), bytes: new Uint8Array(readFileSync(f)) };
}

/** `--config FILE` (JSON or YAML, xray-config/2 or xray.config.json): the words for issue types of this run. The other sections belong to the viewer. */
function applyConfig(lib, cmd) {
  let words = {};
  if (cmd.config) {
    const f = readFileArg(cmd.config, 'configuration');
    let doc;
    try { doc = lib.parseConfigText(Buffer.from(f.bytes).toString('utf8'), f.name); } catch (e) { throw bad(`${cmd.config}: ${e.message}`); }
    words = doc?.issues?.typeWords ?? {};
  }
  try { lib.setTypeWords(words); } catch (e) { throw bad(`${cmd.config}: ${e.message}`); }
}

async function runOp(lib, cmd, io, session) {
  const say = (m) => { if (!cmd.json) io.err(`xray: ${m}`); };
  const op = lib.opRegistry.get(cmd.op);
  if (!op) throw bad(`no operator "${cmd.op}"; xray ops list shows them`);
  // parameters: file, then --param (which wins)
  let base = {};
  if (cmd.paramsFile) {
    const f = readFileArg(cmd.paramsFile, 'parameter file');
    try { base = JSON.parse(Buffer.from(f.bytes).toString('utf8')); } catch (e) { throw bad(`${cmd.paramsFile} is not JSON: ${e.message}`); }
    if (!base || typeof base !== 'object' || Array.isArray(base)) throw bad(`${cmd.paramsFile} must hold a JSON object`);
  }
  const params = lib.coerceParams(op.params, cmd.params, base);
  // --since DIR: the issues-state.json of that folder
  if (params.since?.$file && existsSync(resolve(params.since.$file)) && statSync(resolve(params.since.$file)).isDirectory()) params.since = { $file: join(params.since.$file, 'issues-state.json') };
  // --render: a headless browser draws the 3D pictures (issues.overhead). Playwright is looked for first, so a missing one stops the run before the model is read.
  const wantsRender = params.render === true || (op.id === 'issues.overheadBatch' && params.render !== false && jobsWantRender(lib, params));
  let renderer = null;
  let rendererStart = null;
  if (wantsRender) {
    if (io.renderer) renderer = io.renderer;
    else {
      const pw = io.playwright ? io.playwright() : loadPlaywright();
      if (!pw) throw new CliError(RENDER_MISSING, EXIT_REFUSED);
      renderer = createRenderer({ files: cmd.files.map((p) => ({ path: resolve(p), name: basename(p) })), ...(cmd.viewer ? { viewer: cmd.viewer } : {}), pw, log: (m) => say(`render: ${m}`) });
    }
    // the browser starts while the model is read here
    rendererStart = renderer.start ? renderer.start().then(() => null, (e) => e) : Promise.resolve(null);
  }
  try {
    return await runWith(lib, cmd, io, op, params, renderer, rendererStart, say, session);
  } finally {
    await renderer?.close?.();
  }
}

/**
 * `xray batch ... --watch`: run the batch, then again whenever the jobs file, an --issues or --since file or a model file changes (tools/xray/watch.mjs).
 * The model stays loaded between runs and is read again only when a model file changed; the jobs file and the lists are read on every run.
 * One line per run goes to standard output. A run that fails prints its refusal and the watch goes on. Ctrl-C (or io.signal) ends it with 0.
 * io.watch and io.timers are for tests: a fake watcher and fake timers.
 */
async function runWatchCmd(lib, cmd, io) {
  const out = resolve(cmd.out);
  const inOut = (p) => p === out || p.startsWith(out + sep);
  const watched = new Map();
  const add = (p, kind) => { const f = resolve(p); if (!inOut(f)) watched.set(f, kind); };
  const jobs = cmd.params.find(([k]) => k === 'jobsFile')?.[1];
  const since = cmd.params.find(([k]) => k === 'since')?.[1];
  for (const [p, what] of [[jobs, 'job file'], ...[cmd.issues, ...(cmd.moreIssues ?? [])].filter(Boolean).map((p) => [p, 'issues file']), ...cmd.files.map((p) => [p, 'model'])]) readFileArg(p, what);
  add(jobs, 'list');
  for (const p of [cmd.issues, ...(cmd.moreIssues ?? [])]) if (p) add(p, 'list');
  if (since) add(existsSync(resolve(since)) && statSync(resolve(since)).isDirectory() ? join(since, 'issues-state.json') : since, 'list');
  for (const p of cmd.files) add(p, 'model');
  const session = {};
  const loop = createWatchLoop({
    files: watched,
    watch: io.watch ?? fsWatch(fs, dirname, join),
    log: (l) => io.out(l),
    ...(io.timers ?? {}),
    async run({ modelChanged }) {
      if (modelChanged) { session.files = undefined; session.scene = undefined; }
      let text = '';
      const lines = [];
      const code = await runOp(lib, { ...cmd, json: false, out: /[\\/]$/.test(cmd.out) ? cmd.out : cmd.out + sep }, { ...io, out: (s) => { text += `${s}\n`; }, err: (s) => lines.push(s) }, session);
      let result = null;
      try { result = JSON.parse(text); } catch { /* no result */ }
      if (code !== 0 || !result?.ok) {
        session.files = undefined; session.scene = undefined;
        const e = result?.error;
        throw new Error(e ? `${e.code}: ${e.message}` : (lines.filter((l) => !/^xray: wrote /.test(l)).pop() ?? `failed (exit ${code})`).replace(/^xray: /, ''));
      }
      return { files: lines.filter((l) => /^xray: wrote /.test(l) && !/[\\/](result|selection)\.json$/.test(l)).length, issues: result.value?.issues ?? 0 };
    },
  });
  io.err(`xray: watching ${[...watched.keys()].map((p) => relative(process.cwd(), p) || p).join(', ')}; Ctrl-C to stop`);
  const sig = io.signal;
  const onSig = () => loop.stop();
  if (sig) { if (sig.aborted) loop.stop(); else sig.addEventListener('abort', onSig, { once: true }); } else process.on('SIGINT', onSig);
  try {
    return await loop.start();
  } finally {
    if (sig) sig.removeEventListener('abort', onSig); else process.off('SIGINT', onSig);
  }
}

async function runTaskCmd(lib, cmd, io) {
  const say = (m) => { if (!cmd.json) io.err(`xray: ${m}`); };
  const f = readFileArg(cmd.file, 'task script');
  const text = Buffer.from(f.bytes).toString('utf8');
  const files = cmd.files.map((p) => readFileArg(p, 'model'));
  let issues;
  if (cmd.issues) issues = readFileArg(cmd.issues, 'issues file').bytes;
  const outPath = cmd.out ? resolve(cmd.out) : null;
  const writes = new Map();
  const ioPort = {
    async read(ref) { return readFileArg(ref.$file, 'file'); },
    async write(name, data) { writes.set(outName(name), typeof data === 'string' ? Buffer.from(data, 'utf8') : Buffer.from(data)); },
  };
  let hc;
  try {
    hc = await lib.createHeadlessContext({
      files, wasmPath: join(webRoot, 'node_modules', 'web-ifc', 'web-ifc-node.wasm'), io: ioPort, hash: sha256, via: 'task',
      ...defined({ select: cmd.select, issues }),
      progress: (d, t, what) => say(`${what ?? 'working'} ${d}/${t}`),
      ...(cmd.json ? {} : { log: (line) => io.err(line) }),
    });
  } catch (e) {
    if (e?.name === 'QueryError') throw bad(`--select: ${e.message}`);
    throw new CliError(`could not read the model: ${e?.message ?? e}`, EXIT_FAILED);
  }
  // libraries: other scripts next to the task, by file name ("use \"Name\"" reads Name.xrayanim)
  const libraries = {};
  const dir = dirname(resolve(cmd.file));
  for (const name of fs.readdirSync(dir)) if (/\.(xrayanim|txt)$/i.test(name) && name !== basename(cmd.file)) {
    try { libraries[name.replace(/\.[^.]+$/, '')] = readFileSync(join(dir, name), 'utf8'); } catch { /* unreadable: not a library */ }
  }
  const params = {};
  for (const [k, v] of cmd.params) { try { params[k] = JSON.parse(v); } catch { params[k] = v; } }
  const log = [];
  const res = await lib.runTaskHeadless(text, {
    ctx: hc.ctx, ops: lib.opRegistry, params, answers: cmd.answers, yes: cmd.yes, libraries,
    log: (l) => { log.push(l); say(`log: ${l}`); },
  });
  for (const d of res.diagnostics) say(`line ${d.line}: ${d.message}`);
  say(res.message);
  const result = { schema: 'xray-task/1', ok: res.ok, stopped: res.stopped, message: res.message, steps: res.steps, ops: res.ops, log: res.log, ...(res.line ? { line: res.line } : {}), selection: hc.selection().length };
  const out = `${JSON.stringify(result, null, 1)}\n`;
  if (outPath) {
    const dirMode = /[\\/]$/.test(cmd.out) || (existsSync(outPath) && statSync(outPath).isDirectory());
    if (!dirMode && writes.size) throw bad('a task may write several files; give --out as a directory (ending in /)');
    fs.mkdirSync(outPath, { recursive: true });
    for (const [n, d] of writes) { fs.mkdirSync(dirname(join(outPath, n)), { recursive: true }); fs.writeFileSync(join(outPath, n), d); say(`wrote ${join(outPath, n)}`); }
    fs.writeFileSync(join(outPath, 'result.json'), out);
  } else if (writes.size) throw bad(`the task writes ${[...writes.keys()].join(', ')}; give --out DIR`);
  io.out(out.trimEnd());
  if (res.ok) return EXIT_OK;
  if (res.stopped === 'error' && res.ops.some((o) => !o.ok && /viewer|needs/i.test(o.message ?? ''))) return EXIT_REFUSED;
  return res.ops.some((o) => !o.ok) || res.stopped === 'error' ? EXIT_FAILED : EXIT_REFUSED;
}

async function runWith(lib, cmd, io, op, params, renderer, rendererStart, say, session) {
  // model files, issues (a watch run keeps the files and the loaded scene between runs until a model file changes)
  const files = session?.files ?? cmd.files.map((p) => readFileArg(p, 'model'));
  let issues;
  let issueList;
  let moreIssueLists;
  if (cmd.issues) {
    const f = readFileArg(cmd.issues, 'issues file');
    if (/\.(json|csv)$/i.test(f.name)) {
      const importOp = lib.opRegistry.get('issues.import');
      issueList = { name: f.name, bytes: f.bytes, ...(cmd.issuesParams?.length ? { import: lib.coerceParams(importOp.params, cmd.issuesParams) } : {}) };
      // --issues given again: one list per system, each imported under the source of its own file
      for (const more of cmd.moreIssues ?? []) {
        const m = readFileArg(more, 'issues file');
        (moreIssueLists ??= []).push({ name: m.name, bytes: m.bytes, ...(issueList.import ? { import: issueList.import } : {}) });
      }
    } else issues = f.bytes;
  } else if (cmd.issuesParams?.length) throw bad('--issues-param needs --issues LIST.json');
  // outputs are held until the run is over: writes only under --out, and only if the run gave a result
  const outPath = cmd.out ? resolve(cmd.out) : null;
  const dirMode = !!cmd.out && (/[\\/]$/.test(cmd.out) || (existsSync(outPath) && statSync(outPath).isDirectory()));
  const writes = new Map();
  const ioPort = {
    async read(ref) { return readFileArg(ref.$file, 'file'); },
    async write(name, data) { writes.set(outName(name), typeof data === 'string' ? Buffer.from(data, 'utf8') : Buffer.from(data)); },
  };
  say(`${op.id}${files.length ? ` on ${files.map((f) => f.name).join(', ')}` : ''}`);
  let hc;
  try {
    hc = await lib.createHeadlessContext({
      files, wasmPath: join(webRoot, 'node_modules', 'web-ifc', 'web-ifc-node.wasm'), io: ioPort, hash: sha256, ...cacheOf(cmd),
      ...defined({ select: cmd.select, issues, issueList, moreIssueLists, render: renderer ?? undefined, scene: session?.scene }),
      progress: (d, t, what) => say(`${what ?? 'working'} ${d}/${t}`),
      // console output of an operator (the import summary): standard error, unless --json asked for the result only
      ...(cmd.json ? {} : { log: (line) => io.err(line) }),
    });
  } catch (e) {
    if (e?.name === 'QueryError') throw bad(`--select: ${e.message}`);
    if (/^(could not import|--issues)/.test(e?.message ?? '')) throw bad(e.message);
    throw new CliError(`could not read the model: ${e?.message ?? e}`, EXIT_FAILED);
  }
  if (session) { session.files = files; session.scene = hc.scene() ?? undefined; }
  if (rendererStart) {
    const e = await rendererStart;
    if (e) throw new CliError(e.message, e instanceof RenderUnavailable ? EXIT_REFUSED : EXIT_FAILED);
  }
  const outcome = await lib.opRegistry.run(op.id, params, hc.ctx, { confirmed: cmd.yes });
  const result = outcome.ok
    ? { schema: RESULT_SCHEMA, op: op.id, ok: true, ...(outcome.summary ? { summary: outcome.summary } : {}), value: outcome.value ?? null, ...(outcome.facts ? { facts: outcome.facts } : {}), selection: hc.selection().length }
    : { schema: RESULT_SCHEMA, op: op.id, ok: false, error: outcome.error };
  const text = `${JSON.stringify(result, null, 1)}\n`;
  let code = EXIT_OK;
  if (!outcome.ok) code = lib.exitFor(outcome.error.code);
  if (outcome.ok) say(outcome.summary ?? 'done');
  else say(`${outcome.error.code}: ${outcome.error.message}`);

  if (outcome.ok && writes.size && !outPath) throw bad(`${op.id} writes ${[...writes.keys()].join(', ')}; give --out`);
  if (outcome.ok && outPath) {
    const put = (file, data) => {
      fs.mkdirSync(dirname(file), { recursive: true });
      const tmp = `${file}.tmp-${process.pid}`;
      fs.writeFileSync(tmp, data);
      renameSync(tmp, file);
      say(`wrote ${file}`);
    };
    if (dirMode) {
      for (const [n, d] of writes) put(join(outPath, n), d);
      put(join(outPath, 'result.json'), text);
      if (hc.ctx.model) put(join(outPath, 'selection.json'), `${JSON.stringify({ schema: 'xray-selection/1', modelSetId: hc.ctx.model.modelSetId, globalIds: hc.selection() }, null, 1)}\n`);
    } else if (writes.size > 1 && [...writes.keys()].filter((n) => !n.endsWith('.png')).length === 1) {
      // one file and its PNG pictures (--render): --out names the file, the pictures take its name ("out-3d.png", "out-split.png", "out-shots/")
      const main = [...writes.keys()].find((n) => !n.endsWith('.png'));
      const stem = (n) => n.slice(0, n.length - extname(n).length);
      for (const [n, d] of writes) put(n === main ? outPath : join(dirname(outPath), stem(basename(outPath)) + n.slice(stem(main).length)), d);
    } else if (writes.size > 1) {
      throw bad(`${op.id} writes ${writes.size} files (${[...writes.keys()].join(', ')}); give --out as a directory (ending in ${sep})`);
    } else {
      put(outPath, writes.size ? [...writes.values()][0] : text);
    }
  }
  const problems = lib.privacyProblems(JSON.stringify(result));
  if (problems.length) throw bad(`internal error: the result would hold private fields (${problems[0]}); nothing printed`);
  io.out(text.trimEnd());
  return code;
}

if (process.argv[1] && import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href) {
  // `xray ... | head`: the reader has what it wants
  process.stdout.on('error', (e) => { if (e.code === 'EPIPE') process.exit(0); throw e; });
  process.exitCode = await run(process.argv.slice(2));
}
