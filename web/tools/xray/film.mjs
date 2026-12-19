// `xray film`: record an animation script as a film with its sidecars (docs/design/script-extensions.md C.11, D.3).
//   xray film script.xrayanim model.ifc --out DIR [--size 1920x1080] [--fps 30] [--format mp4|webm|png] [--stills-only] [--check] [--json] [--verbose]
//             [--param name=value]... [--use-dir DIR] [--earlier old.ifc] [--plan build.4d.json] [--issues file] [--cloud file] [--hud on|off] [--viewer FILE|URL]
// Writes DIR/<script>.mp4 (or .webm, or a zip of frames for png), <script>.vtt, <script>.chapters.vtt, stills/<name>.png and film.json.
// A headless Chromium (Playwright, optional) runs the viewer; the script is compiled and recorded in the page by window.__xrayScript and window.__xrayRecord,
// the same code as the Record button. Exit codes: 0 done; 1 bad input; 2 the script has errors (--check: the same); 3 the recording failed; 5 Chromium is missing.
import { existsSync, mkdirSync, readFileSync, readdirSync, statSync, writeFileSync } from 'node:fs';
import { basename, extname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { builtViewer, loadPlaywright } from './render.mjs';

export const FILM_OK = 0;
export const FILM_INPUT = 1;
export const FILM_SCRIPT = 2;
export const FILM_FAILED = 3;
export const FILM_NO_CHROMIUM = 5;

const webRoot = resolve(fileURLToPath(new URL('.', import.meta.url)), '..', '..');

export const FILM_HELP = `xray film script.xrayanim model.ifc --out DIR [options]

Records a script as a film. Writes DIR/<script>.mp4 (.webm, or frames), <script>.vtt (subtitles), <script>.chapters.vtt,
stills/<name>.png (one per "export picture") and film.json (duration, chapters with times, stills, diagnostics).
Needs Playwright with Chromium (npm i -D playwright && npx playwright install chromium).

Options:
  --size WxH        picture size, default 1920x1080
  --fps N           frames per second, default 30
  --format F        mp4, webm or png (a zip of frames); default: what the browser can write
  --hud on|off      draw the HUD (timer, captions, labels, legend) into the video frames; default on. Stills never have it unless the picture says hud = true. Subtitles are written either way
  --stills-only     the stills only: no video
  --check           compile only and print the diagnostics (exit 0 clean, 2 script errors)
  --json            the result as JSON on standard output; each diagnostic carries its "trace" (phase, grammar rule path, found and expected, excerpt)
  --verbose         after each diagnostic line, print its technical block (error[code] line, excerpt with caret, rule path, found, expected)
  --param name=value  a script parameter (repeatable)
  --use-dir DIR     the *.xrayanim files that "use" may name
  --earlier FILE    the earlier model for revision (an IFC file)
  --plan FILE       a 4D plan (.4d.json)
  --issues FILE     the issues (.bcf, .bcfzip, .json, .csv)
  --cloud FILE      a point cloud (.e57, .las, .laz, .ply)
  --tree FILE       a source tree (.tree.json) to link to the model (repeatable); scripts read it as "node ..."
  --viewer FILE|URL the viewer page to use (default: a current dist-single build, else a dev server)
Exit codes: 0 done; 1 bad input; 2 script errors; 3 recording failed; 5 Chromium is missing.`;

export class FilmError extends Error {
  constructor(message, code) {
    super(message);
    this.code = code;
  }
}
export const input = (m) => new FilmError(m, FILM_INPUT);

const VALUE = new Set(['out', 'size', 'fps', 'format', 'hud', 'param', 'use-dir', 'earlier', 'plan', 'issues', 'cloud', 'viewer', 'tree']);
const FLAG = new Set(['stills-only', 'check', 'json', 'verbose']);

export function parseFilmArgs(argv) {
  const a = { _: [], param: [] };
  for (let i = 0; i < argv.length; i++) {
    const t = argv[i];
    if (!t.startsWith('--')) { a._.push(t); continue; }
    const eq = t.indexOf('=');
    const k = eq > 0 ? t.slice(2, eq) : t.slice(2);
    if (FLAG.has(k)) { a[k] = true; continue; }
    if (!VALUE.has(k)) throw input(`unknown option --${k}; xray film --help lists them`);
    const v = eq > 0 ? t.slice(eq + 1) : argv[++i];
    if (v === undefined) throw input(`--${k} needs a value`);
    if (k === 'param') a.param.push(v);
    else if (k === 'tree') (a.tree ??= []).push(v);
    else a[k] = v;
  }
  return a;
}

export const paramValue = (s) => (/^-?\d+(\.\d+)?$/.test(s) ? Number(s) : s === 'true' ? true : s === 'false' ? false : s);

export function readLibraries(dir) {
  if (!dir) return {};
  const d = resolve(dir);
  if (!existsSync(d) || !statSync(d).isDirectory()) throw input(`--use-dir ${dir} is not a folder`);
  const out = {};
  for (const f of readdirSync(d).sort()) if (/\.xrayanim$/i.test(f)) out[f.replace(/\.xrayanim$/i, '')] = readFileSync(join(d, f), 'utf8').replace(/^﻿/, '');
  return out;
}

export function mustExist(path, what) {
  if (!existsSync(path) || !statSync(path).isFile()) throw input(`${what} ${path} does not exist`);
  return resolve(path);
}

const newestMtime = (p) => {
  const st = statSync(p);
  if (!st.isDirectory()) return st.mtimeMs;
  let m = 0;
  for (const n of readdirSync(p)) m = Math.max(m, newestMtime(join(p, n)));
  return m;
};

/** Open the viewer page: --viewer, a current built single file, else a dev server. Returns { page, close }. */
export async function openViewer(pw, viewer, log, { show = false, viewport = { width: 1280, height: 720 }, needs = '!!window.__xrayRecord && !!window.__xrayScript' } = {}) {
  let browser;
  try {
    browser = await pw.chromium.launch({ headless: !show, args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--enable-unsafe-webgpu'] });
  } catch (e) {
    throw new FilmError(`cannot start Chromium: ${String(e.message ?? e).split('\n')[0]}. npx playwright install chromium`, FILM_NO_CHROMIUM);
  }
  let server = null;
  const close = async () => {
    try { await browser.close(); } catch { /* gone */ }
    try { await server?.close(); } catch { /* gone */ }
  };
  try {
    let url = viewer;
    if (url && !/^(https?|file):/i.test(url)) url = pathToFileURL(mustExist(url, 'the viewer page')).href;
    if (!url && existsSync(builtViewer) && statSync(builtViewer).mtimeMs >= newestMtime(join(webRoot, 'src'))) url = pathToFileURL(builtViewer).href;
    if (!url) {
      const { createServer } = await import(pathToFileURL(join(webRoot, 'node_modules', 'vite', 'dist', 'node', 'index.js')).href);
      const cfg = join(webRoot, 'bench', 'vite.smoke.config.mjs');
      server = await createServer({ configFile: existsSync(cfg) ? cfg : false, root: webRoot, logLevel: 'error', server: { host: '127.0.0.1', port: 0, hmr: false, watch: null } });
      await server.listen();
      const addr = server.httpServer.address();
      url = `http://127.0.0.1:${typeof addr === 'object' && addr ? addr.port : 5173}/`;
    }
    log(`opening the viewer ${url}`);
    const ctx = await browser.newContext({ viewport });
    const page = await ctx.newPage();
    page.setDefaultTimeout(0);
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await page.goto(url);
    await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 180000, polling: 300 });
    const err = await page.evaluate('window.__xrayError');
    if (err) throw new FilmError(`the viewer did not start: ${String(err).split('\n')[0]}`, FILM_FAILED);
    await page.waitForFunction(needs, null, { timeout: 60000, polling: 300 });
    return { page, close, errors };
  } catch (e) {
    await close();
    throw e;
  }
}

export async function openModel(page, modelPath, log) {
  const paths = Array.isArray(modelPath) ? modelPath : [modelPath];
  const before = await page.evaluate('window.__xray.app.modelName');
  await page.setInputFiles('#xray-open-file-input', paths);
  await page.waitForFunction(({ before }) => {
    const a = window.__xray?.app;
    return !!a?.loaded && a.modelName !== before && !document.body.innerText.includes('Loading');
  }, { before }, { timeout: 600000 });
  await page.waitForFunction(() => !!window.__xray.app.loaded && window.__xray.app.loaded.model.elements.length > 0, null, { timeout: 600000 });
  log(`model opened: ${paths.map((p) => basename(p)).join(', ')}`);
}

export const fmtDiag = (d) => `${d.severity} ${d.line}:${d.col}${d.code ? ` [${d.code}]` : ''} ${d.message}${d.hint ? ` (${d.hint})` : ''}`;

/**
 * Load source trees (*.tree.json) into the open model, the way a drop on the viewer does, and wait until they are linked.
 * Returns the lines of the panel header (what was found); refuses when a file is not a tree the viewer can read.
 */
export async function openTrees(page, trees, log) {
  if (!trees || trees.length === 0) return [];
  await page.setInputFiles('#xray-open-file-input', trees);
  const st = await page.waitForFunction(() => {
    const s = window.__xraySourceTree?.state();
    if (!s) return false;
    if (s.status === 'ready' || (s.problems.length > 0 && s.trees === 0 && s.status !== 'waiting')) return { status: s.status, trees: s.trees, lines: s.lines, problems: s.problems };
    return false;
  }, null, { timeout: 600000, polling: 200 }).then((h) => h.jsonValue());
  if (st.status !== 'ready') throw input(`the source tree could not be read: ${st.problems.join(' ')}`);
  for (const l of st.lines) log(l);
  return st.lines;
}

/** Hand the 4D plan and the extra input files (--earlier, --issues, --cloud) to the page: window.__xrayFilmInputs = { earlier: { name, base64 }, issues, cloud }. */
export async function applyInputs(page, planPath, inputs) {
  if (planPath) {
    const plan = JSON.parse(readFileSync(planPath, 'utf8'));
    const pname = basename(planPath).replace(/\.4d\.json$|\.json$/i, '') || 'plan';
    await page.evaluate(({ pname, plan }) => window.__xray4d?.registerPlan(pname, plan), { pname, plan });
  }
  if (Object.keys(inputs).length) {
    const data = Object.fromEntries(Object.entries(inputs).map(([k, p]) => [k, { name: basename(p), base64: readFileSync(p).toString('base64') }]));
    await page.evaluate((d) => { window.__xrayFilmInputs = d; }, data);
  }
}

async function pullBlob(page) {
  const size = await page.evaluate(() => window.__xrayRecord.lastBlob()?.size ?? -1);
  if (size < 0) throw new FilmError('the recorder kept no video', FILM_FAILED);
  const chunks = [];
  const STEP = 4 * 1024 * 1024;
  for (let off = 0; off < size; off += STEP) {
    const b64 = await page.evaluate(({ off, STEP }) => new Promise((res, rej) => {
      const fr = new FileReader();
      fr.onload = () => res(String(fr.result).split(',')[1] ?? '');
      fr.onerror = () => rej(new Error('read'));
      fr.readAsDataURL(window.__xrayRecord.lastBlob().slice(off, off + STEP));
    }), { off, STEP });
    chunks.push(Buffer.from(b64, 'base64'));
  }
  return Buffer.concat(chunks);
}

/** Run `xray film`. `io` = { out, err }. Returns the exit code. */
export async function runFilm(argv, io) {
  try {
    if (argv.includes('--help') || argv.includes('-h') || argv.length === 0) {
      io.out(FILM_HELP);
      return argv.length === 0 ? FILM_INPUT : FILM_OK;
    }
    const a = parseFilmArgs(argv);
    if (a._.length !== 2) throw input('xray film needs a script and a model: xray film script.xrayanim model.ifc --out DIR');
    const scriptPath = mustExist(a._[0], 'the script');
    const modelPath = mustExist(a._[1], 'the model');
    if (!a.check && !a.out) throw input('xray film needs --out DIR (or --check)');
    const size = a.size ?? '1920x1080';
    const sm = /^(\d{2,5})x(\d{2,5})$/.exec(size);
    if (!sm) throw input(`--size needs WIDTHxHEIGHT like 1920x1080, got "${size}"`);
    const fps = a.fps === undefined ? 30 : Number(a.fps);
    if (!Number.isInteger(fps) || fps < 1 || fps > 120) throw input('--fps needs a whole number from 1 to 120');
    const format = a.format ?? 'auto';
    if (!['auto', 'mp4', 'webm', 'png'].includes(format)) throw input(`--format is mp4, webm or png, got "${format}"`);
    if (a.hud !== undefined && !['on', 'off'].includes(a.hud)) throw input('--hud is on or off');
    const params = {};
    for (const p of a.param) {
      const eq = p.indexOf('=');
      if (eq < 1) throw input(`--param needs name=value, got "${p}"`);
      params[p.slice(0, eq)] = paramValue(p.slice(eq + 1));
    }
    const libraries = readLibraries(a['use-dir']);
    const scriptText = readFileSync(scriptPath, 'utf8').replace(/^﻿/, '');
    const inputs = {};
    for (const k of ['earlier', 'issues', 'cloud']) if (a[k]) inputs[k] = mustExist(a[k], `--${k} file`);
    const planPath = a.plan ? mustExist(a.plan, 'the plan') : null;
    const trees = (a.tree ?? []).map((t) => mustExist(t, '--tree file'));
    const name = basename(scriptPath, extname(scriptPath));
    const log = (s) => { if (!a.json) io.err(s); };

    const pw = loadPlaywright();
    if (!pw) throw new FilmError('xray film needs Playwright with Chromium: npm i -D playwright && npx playwright install chromium', FILM_NO_CHROMIUM);

    const t0 = Date.now();
    const v = await openViewer(pw, a.viewer, log);
    try {
      await openModel(v.page, modelPath, log);
      await openTrees(v.page, trees, log);
      await applyInputs(v.page, planPath, inputs);
      // the model finishes loading its names and properties after the elements appear: compile until the diagnostics stop changing
      let lastSig = null;
      let stable = 0;
      for (let i = 0; i < 120 && stable < 3; i++) {
        const sig = await v.page.evaluate(({ scriptText, params, libraries }) => JSON.stringify(window.__xrayScript.compile(scriptText, { params, libraries }).errors.map((d) => [d.line, d.code, d.message])), { scriptText, params, libraries });
        stable = sig === lastSig ? stable + 1 : 0;
        lastSig = sig;
        if (stable < 3) await new Promise((r) => setTimeout(r, 500));
      }
      const compiled = await v.page.evaluate(({ scriptText, params, libraries }) => {
        const r = window.__xrayScript.compile(scriptText, { params, libraries });
        if (r.score) window.__film = r.score;
        return { errors: r.errors, duration: r.score ? r.score.duration : null, cues: r.score ? r.score.cues.length : 0 };
      }, { scriptText, params, libraries });
      const diags = compiled.errors.map((d) => ({ severity: d.severity, line: d.line, col: d.col, ...(d.code ? { code: d.code } : {}), message: d.message }));
      // the JSON on standard output also carries the hint and the trace of each diagnostic (the files keep the short form)
      const diagsFull = compiled.errors.map((d, i) => ({ ...diags[i], ...(d.hint ? { hint: d.hint } : {}), ...(d.trace ? { trace: d.trace } : {}) }));
      const hasErrors = compiled.errors.some((d) => d.severity === 'error') || compiled.duration === null;
      const details = a.verbose && compiled.errors.length ? await v.page.evaluate((ds) => ds.map((d) => window.__xrayScript.detail(d)), compiled.errors) : [];
      compiled.errors.forEach((d, i) => {
        log(`${basename(scriptPath)}:${fmtDiag(d)}`);
        if (details[i]) log(details[i].replace(/^/gm, '    '));
      });
      if (hasErrors) {
        if (a.json) io.out(JSON.stringify({ ok: false, diagnostics: diagsFull }));
        else io.err(`${basename(scriptPath)}: the script has errors`);
        return FILM_SCRIPT;
      }
      if (a.check) {
        if (a.json) io.out(JSON.stringify({ ok: true, duration: compiled.duration, diagnostics: diagsFull }));
        else io.err(`${basename(scriptPath)}: no errors${diags.length ? `, ${diags.length} warning${diags.length > 1 ? 's' : ''}` : ''}, ${compiled.duration.toFixed(2)} s`);
        return FILM_OK;
      }

      const out = resolve(a.out);
      mkdirSync(join(out, 'stills'), { recursive: true });
      const tick = setInterval(async () => {
        try {
          const t = await v.page.evaluate(() => document.querySelector('[data-record-status]')?.textContent ?? '');
          if (t) log(`  ${t.trim()}`);
        } catch { /* page busy or closed */ }
      }, 5000);
      let res;
      try {
        res = await v.page.evaluate(({ size, fps, format, hud, name, picturesOnly }) => window.__xrayRecord.run(window.__film, { size, fps, format, hud, name }, { download: false, picturesOnly }), { size, fps, format, hud: a.hud !== 'off', name, picturesOnly: !!a['stills-only'] });
      } finally {
        clearInterval(tick);
      }
      if (!res.ok) throw new FilmError(`recording failed: ${res.message}`, FILM_FAILED);
      const side = res.sidecars ?? { subtitles: [], chapters: [], subtitlesVtt: null, chaptersVtt: null, stills: [] };
      let video = null;
      if (!a['stills-only']) {
        const bytes = await pullBlob(v.page);
        const file = res.file;
        const ext = (file?.name ?? '').split('.').pop() || 'mp4';
        const fileName = `${name}.${ext}`;
        writeFileSync(join(out, fileName), bytes);
        video = { file: fileName, bytes: bytes.length, frames: file?.frames ?? 0, format: ext };
      }
      let subtitlesFile = null;
      let chaptersFile = null;
      if (side.subtitlesVtt) { subtitlesFile = `${name}.vtt`; writeFileSync(join(out, subtitlesFile), side.subtitlesVtt); }
      if (side.chaptersVtt) { chaptersFile = `${name}.chapters.vtt`; writeFileSync(join(out, chaptersFile), side.chaptersVtt); }
      const [w, h] = [Number(sm[1]), Number(sm[2])];
      const stills = side.stills.map((s) => {
        const buf = Buffer.from(s.png, 'base64');
        writeFileSync(join(out, 'stills', s.file), buf);
        return { name: s.name, file: `stills/${s.file}`, at: s.at, width: s.width ?? w, height: s.height ?? h, bytes: buf.length };
      });
      const r3 = (n) => Math.round(n * 1000) / 1000;
      const film = {
        schema: 'xray-film/1',
        script: basename(scriptPath),
        model: basename(modelPath),
        duration: r3(compiled.duration),
        fps,
        size: { width: w, height: h },
        video,
        subtitles: { file: subtitlesFile, cues: side.subtitles.map((s) => ({ start: r3(s.start), end: r3(s.end), text: s.text })) },
        chapters: { file: chaptersFile, items: side.chapters.map((c) => ({ at: r3(c.at), title: c.title })) },
        stills,
        diagnostics: diags,
      };
      writeFileSync(join(out, 'film.json'), JSON.stringify(film, null, 2) + '\n');
      log(`wrote ${out}: ${video ? `${video.file} (${video.frames} frames), ` : ''}${stills.length} still${stills.length === 1 ? '' : 's'}, ${side.chapters.length} chapter${side.chapters.length === 1 ? '' : 's'}, ${side.subtitles.length} subtitle${side.subtitles.length === 1 ? '' : 's'} in ${((Date.now() - t0) / 1000).toFixed(1)} s`);
      if (v.errors.length) log(`xray film: warning: ${v.errors.length} page error${v.errors.length > 1 ? 's' : ''}, the first: ${v.errors[0]}`);
      if (a.json) io.out(JSON.stringify({ ok: true, out, ...film }));
      return FILM_OK;
    } finally {
      await v.close();
    }
  } catch (e) {
    if (e instanceof FilmError) {
      io.err(`xray film: ${e.message}`);
      return e.code;
    }
    io.err(`xray film: ${e?.stack ?? e}`);
    return 70;
  }
}
