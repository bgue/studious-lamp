// `xray check`: run the check blocks of a task script against one or more IFC files and report the results.
//   xray check rules.xrayanim model.ifc [more.ifc] [--report out.csv|out.json|out.bcf] [--json] [--param k=v] [--viewer FILE|URL] [--size WxH]
// A headless Chromium (Playwright, optional) runs the viewer; the script runs in the page as a task (window.__xrayScript.runTask), the way the Script
// tab runs it, and the report comes from the same code as the operator report.write. Prints one line per rule with its counts.
// Exit codes: 0 every rule passed (warnings are fine); 1 bad input; 2 script errors; 3 the run failed; 4 some element failed a rule or had an error in an error rule; 5 Chromium is missing.
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { basename, dirname, extname, resolve } from 'node:path';
import { fmtDiag, FilmError, input, mustExist, openModel, openTrees, openViewer, paramValue, readLibraries, FILM_FAILED, FILM_NO_CHROMIUM } from './film.mjs';
import { loadPlaywright } from './render.mjs';

export const CHECK_OK = 0;
export const CHECK_INPUT = 1;
export const CHECK_SCRIPT = 2;
export const CHECK_FAILED = 3;
export const CHECK_FAIL = 4;
export const CHECK_NO_CHROMIUM = 5;

export const CHECK_HELP = `xray check rules.xrayanim model.ifc [more.ifc ...] [options]

Runs the check blocks of a task script (its first line is "script task") on the model files and prints one line for each rule with its counts.
Needs Playwright with Chromium (npm i -D playwright && npx playwright install chromium).

Options:
  --report FILE     write the results: .csv (rule, severity, result, reason, globalid, name, class, line), .json ({checks, results}) or .bcf (one topic for each failed or warned element)
  --json            print {checks, results} as JSON on standard output (no summary lines)
  --param k=v       a script parameter (repeatable)
  --tree FILE       a source tree (.tree.json) to link to the model (repeatable); rules read it as "node ...", or check over "the nodes"
  --use-dir DIR     the *.xrayanim files that "use" may name
  --viewer FILE|URL the viewer page to use (default: a current dist-single build, else a dev server)
  --size WxH        the size of the browser window, default 1280x720
Exit codes: 0 all passed (warnings are fine); 1 bad input; 2 script errors; 3 the run failed; 4 some element failed (or had an error in a rule that is not a warning); 5 Chromium is missing.`;

const VALUE = new Set(['report', 'param', 'viewer', 'size', 'use-dir', 'tree']);
const FLAG = new Set(['json']);

export function parseCheckArgs(argv) {
  const a = { _: [], param: [] };
  for (let i = 0; i < argv.length; i++) {
    const t = argv[i];
    if (!t.startsWith('--')) { a._.push(t); continue; }
    const eq = t.indexOf('=');
    const k = eq > 0 ? t.slice(2, eq) : t.slice(2);
    if (FLAG.has(k)) { a[k] = true; continue; }
    if (!VALUE.has(k)) throw input(`unknown option --${k}; xray check --help lists them`);
    const v = eq > 0 ? t.slice(eq + 1) : argv[++i];
    if (v === undefined) throw input(`--${k} needs a value`);
    if (k === 'param') a.param.push(v);
    else if (k === 'tree') (a.tree ??= []).push(v);
    else a[k] = v;
  }
  return a;
}

/** One line for a rule, as the Script tab and the task log write it. */
export function ruleLine(s) {
  const parts = [`${s.pass} passed`];
  if (s.fail) parts.push(`${s.fail} failed`);
  if (s.warning) parts.push(`${s.warning} ${s.warning === 1 ? 'warning' : 'warnings'}`);
  if (s.notChecked) parts.push(`${s.notChecked} not checked`);
  if (s.error) parts.push(`${s.error} ${s.error === 1 ? 'error' : 'errors'}`);
  return `${s.rule}: ${parts.join(', ')}`;
}

/** Run `xray check`. `io` = { out, err }. Returns the exit code. */
export async function runCheck(argv, io) {
  try {
    if (argv.includes('--help') || argv.includes('-h') || argv.length === 0) {
      io.out(CHECK_HELP);
      return argv.length === 0 ? CHECK_INPUT : CHECK_OK;
    }
    const a = parseCheckArgs(argv);
    if (a._.length < 2) throw input('xray check needs rules and a model: xray check rules.xrayanim model.ifc');
    const rulesPath = mustExist(a._[0], 'the rules script');
    const isTree = (f) => /\.tree\.json$/i.test(f);
    const models = a._.slice(1).filter((f) => !isTree(f)).map((m) => mustExist(m, 'the model'));
    const trees = [...(a.tree ?? []), ...a._.slice(1).filter(isTree)].map((t) => mustExist(t, 'the source tree'));
    if (models.length === 0) throw input('xray check needs a model file as well as the rules');
    let viewport;
    if (a.size !== undefined) {
      const m = /^(\d{2,5})x(\d{2,5})$/.exec(a.size);
      if (!m) throw input(`--size needs WIDTHxHEIGHT like 1280x720, got "${a.size}"`);
      viewport = { width: Number(m[1]), height: Number(m[2]) };
    }
    let reportFormat = null;
    if (a.report !== undefined) {
      reportFormat = extname(a.report).slice(1).toLowerCase();
      if (!['csv', 'json', 'bcf'].includes(reportFormat)) throw input(`--report needs a file ending in .csv, .json or .bcf, got "${a.report}"`);
    }
    const params = {};
    for (const p of a.param) {
      const eq = p.indexOf('=');
      if (eq < 1) throw input(`--param needs name=value, got "${p}"`);
      params[p.slice(0, eq)] = paramValue(p.slice(eq + 1));
    }
    const libraries = readLibraries(a['use-dir']);
    const text = readFileSync(rulesPath, 'utf8').replace(/^﻿/, '');
    const log = (s) => { if (!a.json) io.err(s); };

    const pw = loadPlaywright();
    if (!pw) throw new FilmError('xray check needs Playwright with Chromium: npm i -D playwright && npx playwright install chromium', CHECK_NO_CHROMIUM);

    const t0 = Date.now();
    const v = await openViewer(pw, a.viewer, log, { ...(viewport ? { viewport } : {}), needs: '!!window.__xrayScript' });
    try {
      await openModel(v.page, models, log);
      await openTrees(v.page, trees, log);
      // the viewer reads every property of the files in the background: the rules compile against names it knows only when that is over
      await v.page.waitForFunction(() => { const f = window.__xrayFullProps; if (!f) return true; const st = f.state().status; return st !== 'building' && st !== 'idle' && st !== 'pending'; }, null, { timeout: 1800000, polling: 500 });
      // the model finishes loading its names and properties after the elements appear: compile until the diagnostics stop changing
      const compile = () => v.page.evaluate(({ text, params, libraries }) => window.__xrayScript.compile(text, { params, libraries }).errors, { text, params, libraries });
      let errors = await compile();
      let sig = JSON.stringify(errors.map((d) => [d.line, d.code, d.message]));
      for (let i = 0, same = 0; i < 120 && same < 3; i++) {
        await new Promise((r) => setTimeout(r, 500));
        errors = await compile();
        const n = JSON.stringify(errors.map((d) => [d.line, d.code, d.message]));
        same = n === sig ? same + 1 : 0;
        sig = n;
      }
      for (const d of errors) log(`${basename(rulesPath)}:${fmtDiag(d)}`);
      if (errors.some((d) => d.severity === 'error')) {
        if (a.json) io.out(JSON.stringify({ ok: false, diagnostics: errors.map((d) => ({ severity: d.severity, line: d.line, col: d.col, ...(d.code ? { code: d.code } : {}), message: d.message, ...(d.hint ? { hint: d.hint } : {}) })) }));
        else io.err(`${basename(rulesPath)}: the script has errors`);
        return CHECK_SCRIPT;
      }
      const res = await v.page.evaluate(async ({ text, params, libraries }) => {
        const r = await window.__xrayScript.runTask(text, { params, libraries, noDialogs: true, fast: true });
        return { ok: r.ok, stopped: r.stopped, message: r.message, steps: r.steps, checks: r.checks ?? [], results: r.results ?? [], log: r.log };
      }, { text, params, libraries });
      if (!res.ok) {
        if (a.json) io.out(JSON.stringify({ ok: false, message: res.message, checks: res.checks, results: res.results }));
        else io.err(`xray check: ${res.message}`);
        return CHECK_FAILED;
      }
      if (!res.checks.length) log('xray check: the script has no check block');
      const secs = ((Date.now() - t0) / 1000).toFixed(1);
      if (reportFormat) {
        const rep = await v.page.evaluate(({ format }) => window.__xrayScript.checkReport(format, 'report'), { format: reportFormat });
        if (!rep) throw new FilmError('the viewer kept no check results to write', FILM_FAILED);
        const file = resolve(a.report);
        mkdirSync(dirname(file), { recursive: true });
        writeFileSync(file, rep.base64 !== undefined ? Buffer.from(rep.base64, 'base64') : rep.text);
        log(`wrote ${file}`);
      }
      if (a.json) io.out(JSON.stringify({ checks: res.checks, results: res.results }));
      else {
        for (const s of res.checks) io.out(ruleLine(s));
        log(`${res.checks.length} rule${res.checks.length === 1 ? '' : 's'}, ${res.results.length} result${res.results.length === 1 ? '' : 's'}, ${secs} s`);
      }
      if (v.errors.length) log(`xray check: warning: ${v.errors.length} page error${v.errors.length > 1 ? 's' : ''}, the first: ${v.errors[0]}`);
      return res.checks.some((c) => c.fail > 0) ? CHECK_FAIL : CHECK_OK;
    } finally {
      await v.close();
    }
  } catch (e) {
    if (e instanceof FilmError) {
      io.err(`xray check: ${e.message}`);
      return e.code;
    }
    io.err(`xray check: ${e?.stack ?? e}`);
    return 70;
  }
}
