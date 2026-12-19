// `xray live`: an interactive interpreter for xrayanim scripts. One headless (or visible) Chromium runs the viewer, the model stays loaded, and every
// chunk of script you type is compiled and run against it. See docs-features/xray-live.md.
//   xray live [model.ifc ...] [--tree FILE.tree.json]... [--out DIR] [--show] [--size WxH] [--viewer FILE|URL] [--issues FILE] [--plan FILE] [--cloud FILE] [--earlier FILE] [--use-dir DIR]
// The viewer page, the model, the compile and the recorder are the ones of `xray film` (tools/xray/film.mjs). Stills are taken by the recorder
// (the same code as `xray film --stills-only`) and written as soon as each is taken; the state the chunk leaves in the viewer stays.
// Exit codes: 0 done; 1 bad input; 2 a chunk had compile errors (piped input only); 3 a run failed (piped input only); 5 Chromium is missing.
import { existsSync, mkdirSync, readFileSync, readdirSync, statSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { basename, dirname, isAbsolute, join, relative, resolve } from 'node:path';
import readline from 'node:readline';
import { FILM_FAILED, FILM_NO_CHROMIUM, FILM_OK, FILM_SCRIPT, FilmError, applyInputs, fmtDiag, input, mustExist, openModel, openTrees, openViewer, readLibraries } from './film.mjs';
import { Prelude, stripLine, blockDepth, chunkLine, compactJson, complete, isBlank, isIncomplete, loadHistory, paramText, parseDot, parseKv, parseOnOff, parseSize, pushHistory, saveHistory } from './live-lib.mjs';
import { loadPlaywright } from './render.mjs';

export const LIVE_HELP = `xray live [model.ifc ...] [--out DIR] [options]

An interactive interpreter for xrayanim scripts. Starts the viewer once, loads the model(s) and gives you a prompt. Each complete chunk of
script is compiled and run against the live viewer; the camera, mode, selection, section box and settings stay between chunks. Stills
("export picture(...)") are written to DIR as soon as they are taken. Type .help at the prompt.

Options:
  --out DIR          where pictures and exports go (default ./xray-out)
  --show             open a visible Chromium window and play at real speed
  --size WxH         the size of pictures that give none (default 1600x1000)
  --viewer FILE|URL  the viewer page to use (default: a current dist-single build, else a dev server)
  --issues FILE      the issues (.bcf, .bcfzip, .json, .csv)
  --plan FILE        a 4D plan (.4d.json)
  --cloud FILE       a point cloud (.e57, .las, .laz, .ply)
  --earlier FILE     the earlier model for revision (an IFC file)
  --tree FILE        a source tree (.tree.json) linked to the model (repeatable): scripts read it as "node ..."; a .tree.json among the files works too
  --use-dir DIR      the *.xrayanim files that "use" may name
Piped input (no terminal): no prompts, chunks run as they complete, exit at the end of input.
Exit codes: 0 done; 1 bad input; 2 a chunk had compile errors; 3 a run failed (2 and 3 for piped input); 5 Chromium is missing.`;

export const DOT_HELP = `Script: type xrayanim. A block (repeat, if, on, function, together) goes on at the "...> " prompt until its "end" line.
  Ctrl-C at "...> " drops the block; Ctrl-C while a chunk runs stops it; Ctrl-C twice at the prompt, Ctrl-D or .quit leaves.
Commands:
  .help                    this list
  .load FILE               run a .xrayanim file as one chunk
  .check FILE|on|off       compile a file and print the diagnostics; on: chunks are only compiled, not run
  .open FILE...            open another set of models; a .tree.json among them is linked as a source tree
  .shot [name] [WxH]       a still of the current view (default name shot-N)
  .camera                  print the camera (the operator camera.get)
  .ops [text]              list the operators (all, or those matching text)
  .op ID k=v ...           run one operator, like "run ID(k = v)" in a script
  .out DIR                 where pictures and exports go
  .verbose on|off          the technical block of each diagnostic; whole results
  .realtime on|off         play scripts at their own speed (off: jump to the end)
  .reset                   clear the prelude (the handlers, functions, use and param lines kept between chunks) and the names
  .vars                    the names the session keeps (every name a task chunk put a value in)
  .js EXPR                 run JavaScript in the viewer page: app, x, ops, script, out(name, data), last in scope; ".js" alone starts a block ended by ".end"
  .jsfile FILE             run a .js file the same way (its text is the function body)
  .set name = EXPR         a script parameter (param name default ...) from a JavaScript expression, for later chunks
  .quit                    leave (also .exit)
What stays: the viewer state, and handlers, functions, "use" and "param" lines of chunks that compile cleanly. Variables ("put ... into x") do not.`;

/** The arguments of `xray live`. */
export function parseLiveArgs(argv) {
  const a = { _: [] };
  const VALUE = new Set(['out', 'size', 'viewer', 'issues', 'plan', 'cloud', 'earlier', 'use-dir', 'tree']);
  for (let i = 0; i < argv.length; i++) {
    const t = argv[i];
    if (!t.startsWith('--')) { a._.push(t); continue; }
    const eq = t.indexOf('=');
    const k = eq > 0 ? t.slice(2, eq) : t.slice(2);
    if (k === 'show' || k === 'help') { a[k] = true; continue; }
    if (!VALUE.has(k)) throw input(`unknown option --${k}; xray live --help lists them`);
    const v = eq > 0 ? t.slice(eq + 1) : argv[++i];
    if (v === undefined) throw input(`--${k} needs a value`);
    if (k === 'tree') (a.tree ??= []).push(v);
    else a[k] = v;
  }
  return a;
}

const rel = (p) => {
  const r = relative(process.cwd(), p);
  return r && !r.startsWith('..') && !isAbsolute(r) ? r : p;
};

/** A file name below the out folder: no folder climbing, no absolute path. */
export function safeName(name) {
  const parts = String(name).split(/[\\/]/).filter((p) => p !== '' && p !== '.');
  if (parts.length === 0 || parts.some((p) => p === '..') || /^[A-Za-z]:/.test(parts[0])) return basename(String(name)) || 'file';
  return parts.join('/');
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/**
 * Run `xray live`. `io`: { out, err } lines; optional { input, output, tty } to drive it from streams (the tests do), { historyFile }.
 * Returns the exit code.
 */
export async function runLive(argv, io = {}) {
  const stdout = io.output ?? process.stdout;
  const stdin = io.input ?? process.stdin;
  const out = io.out ?? ((s) => stdout.write(`${s}\n`));
  const err = io.err ?? ((s) => process.stderr.write(`${s}\n`));
  const tty = io.tty ?? !!(stdin.isTTY && stdout.isTTY);
  let v = null;
  let closeSource = () => undefined;
  try {
    const a = parseLiveArgs(argv);
    if (a.help || argv.includes('-h')) { out(LIVE_HELP); return FILM_OK; }
    const isTree = (f) => /\.tree\.json$/i.test(f);
    const models = a._.filter((f) => !isTree(f)).map((p) => mustExist(p, 'the model'));
    const trees = [...(a.tree ?? []), ...a._.filter(isTree)].map((p) => mustExist(p, 'the source tree'));
    const size = a.size ?? '1600x1000';
    if (!parseSize(size)) throw input(`--size needs WIDTHxHEIGHT like 1600x1000, got "${size}"`);
    const inputs = {};
    for (const k of ['earlier', 'issues', 'cloud']) if (a[k]) inputs[k] = mustExist(a[k], `--${k} file`);
    const planPath = a.plan ? mustExist(a.plan, 'the plan') : null;
    const libraries = readLibraries(a['use-dir']);
    const pw = io.playwright ?? loadPlaywright();
    if (!pw) throw new FilmError('xray live needs Playwright with Chromium: npm i -D playwright && npx playwright install chromium', FILM_NO_CHROMIUM);

    const src = lineSource({ stdin, stdout, tty, historyFile: io.historyFile ?? process.env.XRAY_HISTFILE ?? join(homedir(), '.xray_history') });
    closeSource = () => src.rl.close();
    const s = new Session({ out, err, outDir: resolve(a.out ?? 'xray-out'), size, libraries, show: !!a.show, tty });
    err('xray live: starting the viewer...');
    v = await openViewer(pw, a.viewer, () => undefined, { show: !!a.show });
    await s.attach(v);
    if (models.length) await s.openModels(models);
    if (trees.length) await s.openTrees(trees);
    await applyInputs(v.page, planPath, inputs);
    await s.banner(models);
    return await s.loop(src);
  } catch (e) {
    if (e instanceof FilmError) { err(`xray live: ${e.message}`); return e.code; }
    err(`xray live: ${e?.stack ?? e}`);
    return 70;
  } finally {
    closeSource();
    await v?.close();
  }
}

/** Standard input as lines, from the start (the viewer takes a while to open; what is typed meanwhile waits here). */
function lineSource({ stdin, stdout, tty, historyFile }) {
  const hist = tty ? loadHistory(historyFile) : [];
  const rl = readline.createInterface({
    input: stdin,
    output: tty ? stdout : undefined,
    terminal: tty,
    history: tty ? [...hist].reverse() : undefined,
    historySize: 1000,
    prompt: tty ? 'xray> ' : '',
    completer: tty ? (line) => complete(line, listFiles) : undefined,
  });
  const src = { rl, stdout, tty, historyFile, hist, queue: [], closed: false, onLine: null, onClose: null, onSigint: null };
  rl.on('line', (l) => (src.onLine ? src.onLine(l) : src.queue.push(l)));
  rl.on('close', () => { if (src.onClose) src.onClose(); else src.closed = true; });
  rl.on('SIGINT', () => src.onSigint?.());
  return src;
}

class Session {
  constructor({ out, err, outDir, size, libraries, show, tty }) {
    this.out = out;
    this.err = err;
    this.outDir = outDir;
    this.size = size;
    this.libraries = libraries;
    this.show = show;
    this.tty = tty;
    this.prelude = new Prelude();
    this.verbose = false;
    this.realtime = show;
    this.mode = 'task';
    this.checkOnly = false;
    this.running = false;
    this.compileErrors = 0;
    this.runFailures = 0;
    this.shotN = 0;
    this.openedAt = Date.now();
    this.saves = [];
    this.pageErrors = 0;
    this.last = null;
  }

  // ---------------------------------------------------------------- the page

  async attach(v) {
    this.v = v;
    const page = (this.page = v.page);
    page.on('console', (m) => {
      const t = m.text();
      if (t.startsWith('[script]')) this.out(t);
    });
    page.on('download', (dl) => {
      this.saves.push((async () => {
        try {
          const name = safeName(dl.suggestedFilename());
          const file = join(this.outDir, name);
          mkdirSync(dirname(file), { recursive: true });
          await dl.saveAs(file);
          this.out(`saved ${rel(file)} ${pngSize(file) ?? `${statSync(file).size} bytes`}`);
        } catch (e) { this.err(`xray live: could not save a download: ${e?.message ?? e}`); }
      })());
    });
    await page.exposeFunction('__liveStill', async (s) => {
      const file = join(this.outDir, safeName(s.file));
      mkdirSync(dirname(file), { recursive: true });
      writeFileSync(file, Buffer.from(s.png, 'base64'));
      this.out(`saved ${rel(file)} ${s.width}x${s.height}`);
    });
    await page.exposeFunction('__liveOutRaw', async (name, kind, payload) => {
      const file = join(this.outDir, safeName(name));
      mkdirSync(dirname(file), { recursive: true });
      const bytes = kind === 'dataurl' ? Buffer.from(payload.slice(payload.indexOf(',') + 1), /;base64,/.test(payload.slice(0, payload.indexOf(',') + 1)) ? 'base64' : 'utf8') : kind === 'base64' ? Buffer.from(payload, 'base64') : Buffer.from(payload, 'utf8');
      writeFileSync(file, bytes);
      this.out(`saved ${rel(file)} ${bytes.length} bytes`);
      return rel(file);
    });
    await page.evaluate(() => {
      window.__liveOps = { run: (id, params) => window.__xrayScript.ops.run(id, params), list: (t) => window.__xrayScript.ops.list(t) };
      window.__liveOut = async (name, data) => {
        let kind = 'text';
        let payload;
        if (typeof data === 'string') { kind = /^data:/.test(data) ? 'dataurl' : 'text'; payload = data; }
        else if (data instanceof ArrayBuffer || ArrayBuffer.isView(data)) {
          const u8 = data instanceof ArrayBuffer ? new Uint8Array(data) : new Uint8Array(data.buffer, data.byteOffset, data.byteLength);
          let bin = '';
          for (let i = 0; i < u8.length; i += 0x8000) bin += String.fromCharCode(...u8.subarray(i, i + 0x8000));
          kind = 'base64';
          payload = btoa(bin);
        } else payload = JSON.stringify(data, null, 1);
        return window.__liveOutRaw(String(name), kind, payload);
      };
    });
  }

  async openModels(models) {
    this.openedAt = Date.now();
    await openModel(this.page, models, () => undefined);
    this.models = models;
  }

  async openTrees(trees) {
    const lines = await openTrees(this.page, trees, () => undefined);
    for (const l of lines) this.out(l);
  }

  async elementCount() {
    return this.page.evaluate(() => window.__xray.app.loaded?.model.elements.length ?? 0);
  }

  async banner(models) {
    const n = await this.elementCount();
    this.out(`xray live: ${models.length ? models.map((m) => basename(m)).join(', ') : 'no model'}, ${n} elements, out ${rel(this.outDir)}${this.realtime ? ', real time' : ''}. .help for commands`);
  }

  // ---------------------------------------------------------------- compile and run

  /** Compile `text` in the page; the score stays there (window.__liveScore). */
  async compile(text, { retry = false } = {}) {
    const params = {};
    const args = { text, params, libraries: this.libraries };
    const once = () => this.page.evaluate(({ text, params, libraries }) => {
      const r = window.__xrayScript.compile(text, { params, libraries, ...(window.__liveVars ? { vars: window.__liveVars } : {}) });
      window.__liveScore = r.score;
      return { errors: r.errors, duration: r.score ? r.score.duration : null, cues: r.score ? r.score.cues.length : 0 };
    }, args);
    let r = await once();
    // the model finishes loading its names and properties a moment after its elements appear: errors in the first minute are looked at again
    if (retry && r.errors.some((d) => d.severity === 'error') && Date.now() - this.openedAt < 60000 && r.errors.every((d) => !/^(syntax|block)\./.test(d.code ?? ''))) {
      let sig = JSON.stringify(r.errors.map((d) => [d.line, d.code, d.message]));
      for (let i = 0, same = 0; i < 12 && same < 2; i++) {
        await sleep(400);
        r = await once();
        const n = JSON.stringify(r.errors.map((d) => [d.line, d.code, d.message]));
        same = n === sig ? same + 1 : 0;
        sig = n;
      }
    }
    return r;
  }

  /** The text to compile for a chunk: the prelude and the chunk; in task mode behind the line `script task`. `offset` lines come before the chunk. */
  composeFor(text, mode) {
    const c = this.prelude.compose(text);
    return mode === 'task' ? { text: `script task\n${c.text}`, offset: c.offset + 1 } : c;
  }

  /** Whether the text is waiting for more lines: the compiler says a block is open (the keyword depth if it cannot be asked). */
  async incomplete(text) {
    try {
      const r = await this.compile(this.composeFor(text, this.mode).text);
      return isIncomplete(r.errors);
    } catch {
      return blockDepth(text) > 0;
    }
  }

  async printDiagnostics(errors, offset, name) {
    const shown = [];
    for (const d of errors) {
      const line = chunkLine(d.line, offset);
      if (line === null && d.severity !== 'error') continue;
      // a handler defined at the prompt is called by a later line: "never called" is noise here
      if (d.code === 'name.unused' && d.severity !== 'error' && /^The (handler|function) /.test(d.message)) continue;
      shown.push({ d, line });
    }
    let details = [];
    if (this.verbose && shown.length) details = await this.page.evaluate((ds) => ds.map((d) => window.__xrayScript.detail(d)), shown.map((x) => x.d));
    shown.forEach((x, i) => {
      const label = x.line === null ? 'prelude' : name;
      this.err(`${label}:${fmtDiag({ ...x.d, line: x.line ?? x.d.line })}`);
      if (details[i]) this.err(details[i].replace(/^/gm, '    '));
    });
  }

  /** Compile and run one chunk. Returns 'ok', 'compile' (errors), 'failed' (the run failed) or 'stopped'. */
  async chunk(text, name = 'chunk', { learn = true } = {}) {
    // a chunk that starts with `script task` is a task whatever the mode is (the line is blanked so the line numbers stay)
    let mode = this.mode;
    const lines = text.split('\n');
    const first = lines.findIndex((l) => stripLine(l) !== '');
    if (first >= 0 && /^script\s+task$/i.test(stripLine(lines[first]))) { lines[first] = ''; text = lines.join('\n'); mode = 'task'; }
    const task = mode === 'task';
    const { text: composed, offset } = this.composeFor(text, mode);
    const t0 = Date.now();
    const c = await this.compile(composed, { retry: true });
    await this.printDiagnostics(c.errors, offset, name);
    const hasErrors = c.errors.some((d) => d.severity === 'error') || (!task && c.duration === null);
    if (hasErrors) {
      if (!c.errors.length) this.err(`${name}: the script has errors`);
      this.compileErrors++;
      return 'compile';
    }
    if (this.checkOnly) {
      const warns = c.errors.filter((d) => chunkLine(d.line, offset) !== null).length;
      this.out(`${name}: no errors${warns ? `, ${warns} warning${warns > 1 ? 's' : ''}` : ''}${task ? ', a task' : `, ${c.duration.toFixed(2)} s`}`);
      return 'ok';
    }
    if (learn) this.prelude.absorb(text);
    if (!task && c.cues === 0) return 'ok';
    this.running = true;
    try {
      const res = task ? await this.runTask(composed) : await this.runFilm();
      await Promise.all(this.saves.splice(0));
      if (this.stopRequested) { this.stopRequested = false; this.out('stopped'); return 'stopped'; }
      if (!res.ok) {
        this.runFailures++;
        this.err(`xray live: ${res.message}`);
        return 'failed';
      }
      if (this.verbose) this.out(`done in ${((Date.now() - t0) / 1000).toFixed(1)} s`);
      return 'ok';
    } catch (e) {
      this.runFailures++;
      this.err(`xray live: the run failed: ${String(e?.message ?? e).split('\n')[0]}`);
      return 'failed';
    } finally {
      this.running = false;
      await this.reportPageErrors();
    }
  }

  /** Task mode: the task runner of the viewer, statement by statement. */
  async runTask(text) {
    const r = await this.page.evaluate(async ({ text, libraries, fast }) => {
      const ac = new AbortController();
      window.__liveAbort = ac;
      const res = await window.__xrayScript.runTask(text, { libraries, noDialogs: true, fast, signal: ac.signal, ...(window.__liveVars ? { vars: window.__liveVars } : {}) });
      // the names of the chunk live on in the session (in the page: lists and records stay what they are)
      if (res.vars) window.__liveVars = res.vars;
      return { ok: res.ok, stopped: res.stopped, message: res.message, log: res.log, ops: res.ops.map((o) => ({ op: o.op, ok: o.ok, message: o.message })) };
    }, { text, libraries: this.libraries, fast: !this.realtime });
    for (const l of r.log ?? []) if (this.verbose || !/^film\.picture: /.test(l)) this.out(l);
    if (!r.ok) {
      // a refused operator stops the task: say which
      const bad = r.ops.find((o) => !o.ok);
      if (bad && !r.message.includes(bad.message ?? '')) r.message += ` (${bad.op}: ${bad.message})`;
    }
    return r;
  }

  /** Film mode: the pictures by the recorder (as `xray film --stills-only` takes them), then what the script leaves in the viewer. */
  async runFilm() {
    return this.page.evaluate(async ({ size, realtime }) => {
      const score = window.__liveScore;
      const isPic = (q) => q.kind === 'op' && q.export === true && (q.op === 'film.picture' || q.op === 'picture');
      const pics = score.cues.filter(isPic).length;
      const pending = [];
      const take = async () => {
        if (pics === 0) return { ok: true };
        const r = await window.__xrayRecord.run(score, { size, name: 'live' }, { download: false, picturesOnly: true, onStill: (s) => { pending.push(window.__liveStill(s)); } });
        await Promise.all(pending);
        return r;
      };
      const play = () => window.__xrayScript.keep(score, { realtime });
      let r;
      if (realtime) {
        r = await play();
        if (r.ok && pics) r = await take();
      } else {
        r = await take();
        if (r.ok || r.cancelled) { const k = await play(); if (!r.cancelled) r = k; }
      }
      return { ok: !!r.ok, cancelled: !!r.cancelled, message: r.message ?? '' };
    }, { size: this.size, realtime: this.realtime });
  }

  async reportPageErrors() {
    const errs = this.v.errors;
    if (errs.length > this.pageErrors) {
      this.err(`xray live: warning: page error: ${errs[errs.length - 1]}`);
      this.pageErrors = errs.length;
    }
  }

  /** Ctrl-C while a chunk runs. */
  async stop() {
    this.stopRequested = true;
    try { await this.page.evaluate(() => { try { window.__liveAbort?.abort(); window.__xrayRecord?.cancel(); } catch { /* idle */ } window.__xrayScript.stop(); }); } catch { /* page busy */ }
  }

  // ---------------------------------------------------------------- JavaScript in the page

  async js(code, { whole = false, quiet = false } = {}) {
    let body;
    try {
      const AsyncFunction = (async () => undefined).constructor;
      // a single expression is the result; else the text is the body of an async function (the code is only parsed here, it runs in the page)
      new AsyncFunction(`return (${code}\n);`);
      body = `return (${code}\n);`;
    } catch { body = code; }
    const src = `(async (app, x, ops, script, out, last) => {\n${body}\n})(window.__xray.app, window.__xray, window.__liveOps, window.__xrayScript, window.__liveOut, window.__liveLast)`;
    try {
      const r = await this.page.evaluate(src);
      await Promise.all(this.saves.splice(0));
      this.last = r === undefined ? null : r;
      await this.page.evaluate((l) => { window.__liveLast = l; }, this.last);
      if (r !== undefined && !quiet) this.out(compactJson(r, this.verbose || whole ? 0 : 600));
      return r;
    } catch (e) {
      const text = String(e?.stack ?? e?.message ?? e).split('\n').filter((l) => !/UtilityScript|live\.mjs|node:internal|node_modules/.test(l)).join('\n');
      this.err(this.verbose ? String(e?.stack ?? e) : text);
      this.jsFailed = true;
      this.runFailures++;
      return undefined;
    }
  }

  // ---------------------------------------------------------------- dot commands

  /** Run a dot command. Returns 'quit' to leave. */
  async dot(d) {
    const { cmd, args, rest } = d;
    const need = (n, what) => { if (args.length < n) throw new Error(`${cmd} needs ${what}`); };
    try {
      switch (cmd) {
        case '.help': this.out(DOT_HELP); break;
        case '.quit': return 'quit';
        case '.load': {
          need(1, 'a file');
          const f = mustExist(args[0], 'the script');
          await this.chunk(readFileSync(f, 'utf8').replace(/^﻿/, ''), basename(f));
          break;
        }
        case '.check': {
          need(1, 'a file, on or off');
          const onoff = args.length === 1 ? parseOnOff(args[0]) : null;
          if (onoff !== null && !existsSync(args[0])) { this.checkOnly = onoff; this.out(`check mode ${onoff ? 'on: chunks are compiled, not run' : 'off'}`); break; }
          const f = mustExist(args[0], 'the script');
          const was = this.checkOnly;
          this.checkOnly = true;
          try { await this.chunk(readFileSync(f, 'utf8').replace(/^﻿/, ''), basename(f), { learn: false }); } finally { this.checkOnly = was; }
          break;
        }
        case '.open': {
          need(1, 'a model file');
          const all = args.map((p) => mustExist(p, 'the model'));
          const files = all.filter((f) => !/\.tree\.json$/i.test(f));
          const trees = all.filter((f) => /\.tree\.json$/i.test(f));
          if (files.length) await this.openModels(files);
          if (trees.length) await this.openTrees(trees);
          this.out(`opened ${all.map((f) => basename(f)).join(', ')}, ${await this.elementCount()} elements`);
          break;
        }
        case '.shot': {
          let name = null;
          let size = null;
          for (const t of args) { if (parseSize(t)) size = parseSize(t); else name = t; }
          if (!name) { do { this.shotN++; name = `shot-${this.shotN}`; } while (existsSync(join(this.outDir, `${name}.png`))); }
          if (!/^[\p{L}\p{N}](?:[\p{L}\p{N} _-]*[\p{L}\p{N}_-])?$/u.test(name)) throw new Error(`the picture name "${name}" cannot be a file name (letters, digits, spaces, - and _)`);
          const sz = size ?? parseSize(this.size);
          const wh = `, width = ${sz.width}, height = ${sz.height}`;
          await this.chunk(`export picture(name = "${name}"${wh})`, 'shot', { learn: false });
          break;
        }
        case '.camera': {
          const r = await this.page.evaluate(() => window.__xrayScript.ops.run('camera.get', {}));
          if (r.ok) this.out(compactJson(r.value, this.verbose ? 0 : 1200));
          else { this.err(`camera.get: ${r.error.message}`); this.runFailures++; }
          break;
        }
        case '.ops': {
          const list = await this.page.evaluate((t) => window.__xrayScript.ops.list(t), rest.trim() || undefined);
          if (!list.length) { this.out('no operators match'); break; }
          const w = Math.max(...list.map((e) => e.id.length));
          for (const e of list.sort((p, q) => (p.id < q.id ? -1 : 1))) this.out(`${e.id.padEnd(w)}  ${e.effect.padEnd(8)}  ${e.label}`);
          this.out(`${list.length} operators. .op ID k=v runs one.`);
          break;
        }
        case '.op': {
          need(1, 'an operator id');
          const params = parseKv(args.slice(1));
          const r = await this.page.evaluate(({ id, params }) => window.__xrayScript.ops.run(id, params), { id: args[0], params });
          await Promise.all(this.saves.splice(0));
          if (r.ok) {
            this.out(`${args[0]}: ${r.summary ?? 'done'}`);
            if (r.value !== null && r.value !== undefined) this.out(compactJson(r.value, this.verbose ? 0 : 600));
          } else { this.err(`${args[0]}: ${r.error.code}: ${r.error.message}`); this.runFailures++; }
          break;
        }
        case '.out': {
          need(1, 'a folder');
          this.outDir = resolve(rest.trim());
          this.out(`out ${rel(this.outDir)}`);
          break;
        }
        case '.verbose': case '.realtime': {
          const b = parseOnOff(args[0]);
          if (b === null) throw new Error(`${cmd} is on or off`);
          if (cmd === '.verbose') this.verbose = b; else this.realtime = b;
          this.out(`${cmd.slice(1)} ${b ? 'on' : 'off'}`);
          break;
        }
        case '.mode': {
          if (!['task', 'film'].includes((args[0] ?? '').toLowerCase())) throw new Error('.mode is task or film');
          this.mode = args[0].toLowerCase();
          this.out(`mode ${this.mode}`);
          break;
        }
        case '.reset': {
          const n = this.prelude.size;
          this.prelude.reset();
          await this.page.evaluate(() => { window.__liveVars = undefined; });
          this.out(`prelude cleared (${n} definition${n === 1 ? '' : 's'}) and the names; the viewer is as it was`);
          break;
        }
        case '.vars': {
          const rows = await this.page.evaluate(() => [...(window.__liveVars ?? new Map())].map(([k, v]) => [k, JSON.stringify(v instanceof Map ? Object.fromEntries(v) : v)]));
          if (rows.length === 0) this.out('no names yet (put a value into a name in task mode)');
          for (const [k, v] of rows) this.out(`${k} = ${v.length > 200 ? `${v.slice(0, 200)}...` : v}`);
          break;
        }
        case '.js': {
          need(1, 'an expression or statements');
          await this.js(rest.trim());
          break;
        }
        case '.jsfile': {
          need(1, 'a file');
          const f = mustExist(args[0], 'the JavaScript file');
          await this.js(readFileSync(f, 'utf8'));
          break;
        }
        case '.set': {
          const m = /^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*([\s\S]+)$/.exec(rest.trim());
          if (!m) throw new Error('.set needs name = expression, e.g. .set floor = "Level 2"');
          this.jsFailed = false;
          const val = await this.js(m[2], { whole: true, quiet: true });
          if (this.jsFailed) break;
          const pt = paramText(val);
          if (pt.error) throw new Error(pt.error);
          const keep = [...this.prelude.defs];
          this.prelude.setParam(m[1], pt.text);
          const c = await this.compile(this.composeFor('', this.mode).text);
          const bad = c.errors.find((d) => d.severity === 'error');
          if (bad) { this.prelude.defs = keep; throw new Error(`${m[1]} cannot be a parameter: ${bad.message}`); }
          this.out(`param ${m[1]} default ${pt.text} (a chunk can use ${m[1]}; param lines stay until .reset)`);
          break;
        }
        default:
          this.err(`unknown command ${cmd}; .help lists them`);
      }
    } catch (e) {
      this.err(`${cmd}: ${e?.message ?? e}`);
    }
    return null;
  }

  // ---------------------------------------------------------------- the loop

  loop(src) {
    const { rl, stdout, tty, historyFile } = src;
    return new Promise((resolveLoop) => {
      let hist = src.hist;
      let buffer = [];
      let jsBuf = null;
      let chain = Promise.resolve();
      let quitting = false;
      let finished = false;
      let armed = false;
      const setPrompt = () => { if (tty) { rl.setPrompt(jsBuf ? 'js> ' : buffer.length ? '...> ' : 'xray> '); rl.prompt(); } };
      const remember = (line) => { if (tty) { hist = pushHistory(hist, line); } };

      const handle = async (line) => {
        armed = false;
        if (jsBuf) {
          if (line.trim() === '.end') { const code = jsBuf.join('\n'); jsBuf = null; remember('.end'); await this.js(code); }
          else { jsBuf.push(line); remember(line); }
          return;
        }
        if (buffer.length === 0) {
          if (isBlank(line) && !/^\s*\.[A-Za-z]/.test(line)) return;
          const d = parseDot(line);
          if (d) {
            remember(line);
            if (d.cmd === '.js' && d.rest.trim() === '') { jsBuf = []; return; }
            if (await this.dot(d) === 'quit') quitting = true;
            return;
          }
        } else if (line.trim() === '') return; // a blank line on a continuation prompt cancels nothing
        remember(line);
        buffer.push(line);
        const text = buffer.join('\n');
        if (await this.incomplete(text)) return;
        buffer = [];
        await this.chunk(text);
      };

      const finish = async () => {
        if (buffer.length) { // the input ended inside a block: compile it so the error shows
          const text = buffer.join('\n');
          buffer = [];
          await this.chunk(text);
        }
        if (tty) saveHistory(historyFile, hist);
        finished = true;
        rl.close();
        resolveLoop(tty ? FILM_OK : this.runFailures ? FILM_FAILED : this.compileErrors ? FILM_SCRIPT : FILM_OK);
      };

      src.onLine = (line) => {
        chain = chain.then(async () => {
          if (quitting) return;
          try { await handle(line); } catch (e) { this.err(`xray live: ${e?.stack ?? e}`); }
          if (tty) saveHistory(historyFile, hist);
          if (quitting) { await finish(); return; }
          setPrompt();
        });
      };
      src.onClose = () => { if (!finished) { finished = true; chain = chain.then(finish); } };
      src.onSigint = () => {
        if (this.running) { void this.stop(); return; }
        if (jsBuf || buffer.length) { jsBuf = null; buffer = []; stdout.write('^C\n'); setPrompt(); return; }
        if (armed) { stdout.write('\n'); quitting = true; finished = true; chain = chain.then(finish); return; }
        armed = true;
        stdout.write('\n(press Ctrl-C again, Ctrl-D or type .quit to leave)\n');
        setPrompt();
      };
      if (!tty) {
        const bye = () => { void (async () => { await this.stop(); await this.v.close(); process.exit(130); })(); };
        process.once('SIGINT', bye);
        process.once('SIGTERM', bye);
        const prevClose = src.onClose;
        src.onClose = () => { process.off('SIGINT', bye); process.off('SIGTERM', bye); prevClose(); };
      }
      setPrompt();
      for (const l of src.queue.splice(0)) src.onLine(l);
      if (src.closed) src.onClose();
    });
  }
}

/** `WxH` of a PNG file, or null. */
function pngSize(file) {
  try {
    if (!/\.png$/i.test(file)) return null;
    const b = readFileSync(file).subarray(0, 24);
    return b.length === 24 && b.readUInt32BE(12) === 0x49484452 ? `${b.readUInt32BE(16)}x${b.readUInt32BE(20)}` : null;
  } catch { return null; }
}

/** The names in a folder for the file completion of .load and friends. */
function listFiles(part) {
  try {
    const dir = part.includes('/') ? part.slice(0, part.lastIndexOf('/') + 1) : '';
    const names = readdirSync(dir === '' ? '.' : dir, { withFileTypes: true });
    return names.map((n) => dir + n.name + (n.isDirectory() ? '/' : ''));
  } catch { return []; }
}
