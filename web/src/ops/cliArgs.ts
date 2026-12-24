// Argument parsing of `xray` (tools/xray.mjs): `ops list|show`, `run <op>`. Pure; throws `CliArgError` (exit 1) on bad input.
//   xray ops list [--json] [--surface S] [--group G] [--text T]
//   xray ops show <id>
//   xray run <op> [--param k=v ...] [--params FILE.json] [--select CRITERIA] [--issues FILE] [--out PATH] [--yes] [--json] <model.ifc ...>
//   (issues.overhead and batch also take --panes both|plan|3d and --panel open|closed|none: the starting layout of an HTML page, = --param panes=... --param panel=...; --nearby M, the radius in metres the Nearby mode of a GPS page starts with, = --param nearby=M; and --near-pin N, the issue number it starts anchored on, = --param nearPin=N)
//   and --photos (embed the issue photos in an HTML page's panel, = --param photos=true), --progress (field progress capture in the HTML page, = --param progress=true)
//   with --progress-plan build.4d.json (the 4D plan the activities come from, = --param progressPlan=build.4d.json)
//   and --since FILE|DIR (an earlier pack's issues-state.json, or its folder: mark what is new and changed since it, = --param since=FILE; --changed-only keeps only those)
//   xray batch <jobs.json> [--issues FILE ...] [--out DIR] [--json] [--watch] <model.ifc ...>     (= run issues.overheadBatch --param jobsFile=jobs.json; --watch runs again when an input file changes, needs --out, not with --json)
//   (run and batch: --issues may be given once per CSV or JSON list, one per system; each list keeps the source of its own file)

import type { OpParams, OpSchema, OpValue } from './types';

export class CliArgError extends Error {}

export type CliCommand =
  | { cmd: 'help' }
  | { cmd: 'list'; json: boolean; surface?: string; group?: string; text?: string }
  | { cmd: 'show'; id: string; json: boolean }
  /** An outside solver: its command comes from here only, never from a file. */
  | { cmd: 'solver'; solver: string; problem: string; out: string; json: boolean }
  | { cmd: 'task'; file: string; params: Array<[string, string]>; answers: string[]; select?: string; issues?: string; out?: string; config?: string; yes: boolean; json: boolean; files: string[] }
  | { cmd: 'run'; op: string; params: Array<[string, string]>; paramsFile?: string; select?: string; issues?: string; /** Further `--issues` lists (CSV or JSON), one per system, imported after the first, each under its own source. */ moreIssues?: string[]; issuesParams: Array<[string, string]>; out?: string; yes: boolean; json: boolean; render: boolean; viewer?: string; /** `--cache DIR`: the model cache (opt-in). */ cache?: string; /** `--config FILE`: its `issues` section (the words for issue types) applies to this run. */ config?: string; /** `--watch` (batch): run again when an input changes. */ watch?: boolean; files: string[] };

const VALUE_OPTS = new Set(['--reported', '--go-on', '--at-a-time', '--trip', '--solver', '--plan', '--effort', '--param', '--params', '--select', '--issues', '--bcf', '--out', '--issues-param', '--surface', '--group', '--text', '--viewer', '--panes', '--panel', '--nearby', '--near-pin', '--progress-plan', '--since', '--answer', '--cache', '--config']);
const BOOL_OPTS = new Set(['--yes', '--json', '--help', '--render', '--photos', '--progress', '--changed-only', '--watch']);

function issuesParams(opt: Map<string, string[]>): Array<[string, string]> {
  return (opt.get('--issues-param') ?? []).map((kv): [string, string] => {
    const eq = kv.indexOf('=');
    if (eq <= 0) throw new CliArgError(`--issues-param needs name=value; got "${kv}"`);
    return [kv.slice(0, eq), kv.slice(eq + 1)];
  });
}

/** The switches that stand for `name=true`, as parameters. */
const FLAG_PARAMS = [['--render', 'render'], ['--photos', 'photos'], ['--progress', 'progress'], ['--updates', 'updates'], ['--changed-only', 'changedOnly']] as const;
function flagParams(flag: ReadonlySet<string>): Array<[string, string]> {
  return FLAG_PARAMS.filter(([f]) => flag.has(f)).map(([, name]): [string, string] => [name, 'true']);
}

/** `--panes`, `--panel`, `--nearby` and `--near-pin` as parameters (the starting layout of the HTML pages and the radius of Nearby), before the `--param` pairs so that those win. */
function layoutParams(opt: Map<string, string[]>): Array<[string, string]> {
  const out: Array<[string, string]> = [];
  for (const [flag, name] of [['--panes', 'panes'], ['--panel', 'panel'], ['--nearby', 'nearby'], ['--near-pin', 'nearPin'], ['--progress-plan', 'progressPlan'], ['--since', 'since']] as const) {
    const l = opt.get(flag);
    if (l && l.length > 1) throw new CliArgError(`${flag} given more than once`);
    if (l) out.push([name, l[0]!]);
  }
  return out;
}

export function parseCli(argv: readonly string[]): CliCommand {
  if (argv.length === 0 || argv[0] === '--help' || argv[0] === '-h' || argv[0] === 'help') return { cmd: 'help' };
  const [head, ...rest] = argv;
  const pos: string[] = [];
  const opt = new Map<string, string[]>();
  const flag = new Set<string>();
  for (let i = 0; i < rest.length; i++) {
    const a = rest[i]!;
    if (a === '-h') { flag.add('--help'); continue; }
    if (a === '-o') { const v = rest[++i]; if (v === undefined) throw new CliArgError('-o needs a value'); opt.set('--out', [v]); continue; }
    if (!a.startsWith('--')) { pos.push(a); continue; }
    const eq = a.indexOf('=');
    const name = eq >= 0 ? a.slice(0, eq) : a;
    if (BOOL_OPTS.has(name)) { if (eq >= 0) throw new CliArgError(`${name} takes no value`); flag.add(name); continue; }
    if (!VALUE_OPTS.has(name)) throw new CliArgError(`unknown option ${name}`);
    const v = eq >= 0 ? a.slice(eq + 1) : rest[++i];
    if (v === undefined) throw new CliArgError(`${name} needs a value`);
    const l = opt.get(name) ?? [];
    l.push(v);
    opt.set(name, l);
  }
  if (flag.has('--help')) return { cmd: 'help' };
  const one = (n: string): string | undefined => { const l = opt.get(n); if (l && l.length > 1) throw new CliArgError(`${n} given more than once`); return l?.[0]; };
  /** `--issues` of run and batch: one bcfzip, or one or more CSV / JSON lists (one per system). */
  const issueFiles = (c: Record<string, unknown>): void => {
    const l = [...(opt.get('--issues') ?? []), ...(opt.get('--bcf') ?? [])];
    if (l.length === 0) return;
    if (l.length > 1) {
      const notList = l.find((f) => !/\.(json|csv)$/i.test(f));
      if (notList) throw new CliArgError(`--issues given more than once: only CSV or JSON lists can be combined (one per system); ${notList} is not one`);
      if ((opt.get('--issues-param') ?? []).some((kv) => /^source=/i.test(kv))) throw new CliArgError('--issues-param source= names one source; with several lists each takes its source from its own file');
      c.moreIssues = l.slice(1);
    }
    c.issues = l[0];
  };
  if (head === 'ops') {
    const sub = pos[0];
    if (sub === 'list') {
      const c: CliCommand = { cmd: 'list', json: flag.has('--json') };
      for (const [k, key] of [['--surface', 'surface'], ['--group', 'group'], ['--text', 'text']] as const) { const v = one(k); if (v !== undefined) (c as Record<string, unknown>)[key] = v; }
      return c;
    }
    if (sub === 'show') {
      if (!pos[1]) throw new CliArgError('ops show needs an operator id');
      return { cmd: 'show', id: pos[1], json: flag.has('--json') };
    }
    throw new CliArgError(`ops needs list or show; got ${sub ? `"${sub}"` : 'nothing'}`);
  }
  if (head === 'dispatch') {
    // short for the operators dispatch.export, solve, check and pages; here --config is the file of dispatch settings
    const [sub, ...files] = pos;
    const c = { cmd: 'run', issuesParams: issuesParams(opt), yes: flag.has('--yes'), json: flag.has('--json'), render: false, files: [] as string[], params: [] as Array<[string, string]> } as CliCommand & { cmd: 'run' };
    const extra = (opt.get('--param') ?? []).map((kv): [string, string] => { const eq = kv.indexOf('='); if (eq <= 0) throw new CliArgError(`--param needs name=value; got "${kv}"`); return [kv.slice(0, eq), kv.slice(eq + 1)]; });
    for (const [k, key] of [['--out', 'out'], ['--cache', 'cache']] as const) { const v = one(k); if (v !== undefined) (c as Record<string, unknown>)[key] = v; }
    for (const [k, only] of [['--solver', 'solve'], ['--effort', 'solve'], ['--plan', 'pages'], ['--config', 'export'], ['--reported', 'export'], ['--go-on', 'export'], ['--at-a-time', 'check'], ['--trip', 'check']] as const) if (opt.has(k) && sub !== only) throw new CliArgError(`${k} is for dispatch ${only}`);
    if (sub === 'export') {
      issueFiles(c as unknown as Record<string, unknown>);
      const settings = one('--config');
      return { ...c, op: 'dispatch.export', params: [...(settings ? [['config', settings] as [string, string]] : []), ...(opt.get('--reported') ?? []).map((v): [string, string] => ['updates', v]), ...(opt.has('--go-on') ? [['goOn', opt.get('--go-on')!.join(',')] as [string, string]] : []), ...extra], files };
    }
    if (sub === 'solve') {
      if (files.length !== 1) throw new CliArgError('dispatch solve needs the problem file: xray dispatch solve problem.json [--solver "python solve.py"] --out solution.json');
      const solver = one('--solver');
      if (solver !== undefined) {
        if (!solver.trim()) throw new CliArgError('--solver needs a command, such as --solver "python solve.py"');
        return { cmd: 'solver', solver, problem: files[0]!, out: one('--out') ?? 'dispatch-solution.json', json: flag.has('--json') };
      }
      const effort = one('--effort');
      return { ...c, op: 'dispatch.solve', params: [['problem', files[0]!], ...(effort ? [['effort', effort] as [string, string]] : []), ...extra] };
    }
    if (sub === 'check' || sub === 'pages') {
      if (files.length < 2 || (sub === 'check' && files.length > 2)) throw new CliArgError(sub === 'check' ? 'dispatch check needs the two files: xray dispatch check problem.json solution.json' : 'dispatch pages needs the two files and the model: xray dispatch pages problem.json solution.json --issues FILE --out DIR model.ifc');
      const plan = one('--plan');
      if (sub === 'pages') {
        issueFiles(c as unknown as Record<string, unknown>);
        const out = one('--out');
        if (!out) throw new CliArgError('dispatch pages needs --out DIR: one page for each walk, and an index');
        c.out = /[\\/]$/.test(out) ? out : `${out}/`;
      }
      return { ...c, op: `dispatch.${sub}`, params: [['problem', files[0]!], ['solution', files[1]!], ...(plan ? [['plan', plan] as [string, string]] : []), ...([['--at-a-time', 'atATime'], ['--trip', 'trip']] as const).flatMap(([k, key]) => { const v = one(k); return v === undefined ? [] : [[key, v] as [string, string]]; }), ...extra], files: files.slice(2) };
    }
    throw new CliArgError(`dispatch needs export, solve, check or pages; got ${sub ? `"${sub}"` : 'nothing'}`);
  }
  if (head === 'batch') {
    const jobs = pos[0];
    if (!jobs) throw new CliArgError('batch needs a job file: xray batch jobs.json [--issues FILE] --out DIR model.ifc');
    const c: CliCommand = { cmd: 'run', op: 'issues.overheadBatch', params: [...flagParams(flag), ...layoutParams(opt), ['jobsFile', jobs]], issuesParams: issuesParams(opt), yes: flag.has('--yes'), json: flag.has('--json'), render: flag.has('--render'), files: pos.slice(1) };
    for (const [k, key] of [['--select', 'select'], ['--out', 'out'], ['--viewer', 'viewer'], ['--cache', 'cache'], ['--config', 'config']] as const) { const v = one(k); if (v !== undefined) (c as Record<string, unknown>)[key] = v; }
    issueFiles(c as Record<string, unknown>);
    if (flag.has('--watch')) {
      if (flag.has('--json')) throw new CliArgError('--watch cannot be combined with --json: a watch prints one line per run, not a JSON result');
      if (!one('--out')) throw new CliArgError('--watch needs --out DIR: every run writes there');
      if (pos.length < 2) throw new CliArgError('--watch needs a model file');
      (c as Record<string, unknown>).watch = true;
    }
    return c;
  }
  if (head === 'run-task') {
    const file = pos[0];
    if (!file) throw new CliArgError('run-task needs a task script: xray run-task task.xrayanim [--param k=v] [--answer text] [--yes] [model.ifc ...]');
    const params = (opt.get('--param') ?? []).map((kv): [string, string] => {
      const eq = kv.indexOf('=');
      if (eq <= 0) throw new CliArgError(`--param needs name=value; got "${kv}"`);
      return [kv.slice(0, eq), kv.slice(eq + 1)];
    });
    const c: CliCommand = { cmd: 'task', file, params, answers: opt.get('--answer') ?? [], yes: flag.has('--yes'), json: flag.has('--json'), files: pos.slice(1) };
    for (const [k, key] of [['--select', 'select'], ['--issues', 'issues'], ['--bcf', 'issues'], ['--out', 'out'], ['--config', 'config']] as const) { const v = one(k); if (v !== undefined) (c as Record<string, unknown>)[key] = v; }
    return c;
  }
  if (head === 'run') {
    const op = pos[0];
    if (!op) throw new CliArgError('run needs an operator id: xray run <op> [--param k=v ...] model.ifc');
    if (flag.has('--watch')) throw new CliArgError('--watch is for batch: xray batch jobs.json --out DIR --watch model.ifc');
    const params = [...flagParams(flag), ...layoutParams(opt), ...(opt.get('--param') ?? []).map((kv): [string, string] => {
      const eq = kv.indexOf('=');
      if (eq <= 0) throw new CliArgError(`--param needs name=value; got "${kv}"`);
      return [kv.slice(0, eq), kv.slice(eq + 1)] as [string, string];
    })];
    const c: CliCommand = { cmd: 'run', op, params, issuesParams: issuesParams(opt), yes: flag.has('--yes'), json: flag.has('--json'), render: flag.has('--render'), files: pos.slice(1) };
    for (const [k, key] of [['--params', 'paramsFile'], ['--select', 'select'], ['--out', 'out'], ['--viewer', 'viewer'], ['--cache', 'cache'], ['--config', 'config']] as const) { const v = one(k); if (v !== undefined) (c as Record<string, unknown>)[key] = v; }
    issueFiles(c as Record<string, unknown>);
    return c;
  }
  throw new CliArgError(`unknown command "${head}"; try xray --help`);
}

/** A `--param` value: JSON when it parses, else the text. */
export function parseParamValue(text: string): OpValue {
  try { return JSON.parse(text) as OpValue; } catch { return text; }
}

/**
 * `--param` pairs to parameters, read against the schema: a string property keeps its text even when it parses as a number or a
 * boolean ("1"); a file property takes the text as the path of the file reference.
 */
export function coerceParams(schema: OpSchema, pairs: ReadonlyArray<readonly [string, string]>, base: OpParams = {}): OpParams {
  const out: OpParams = { ...base };
  for (const [k, raw] of pairs) {
    const p = schema.properties?.[k];
    let v: OpValue = parseParamValue(raw);
    if (p?.format === 'file') v = typeof v === 'object' && v !== null && !Array.isArray(v) ? v : { $file: raw };
    // several files: `--param file=a.json --param file=b.json` (or one JSON list of paths)
    else if (p?.type === 'array' && p.items?.format === 'file') {
      const list = (Array.isArray(v) ? v : [typeof v === 'object' && v !== null ? v : raw]).map((x) => (typeof x === 'string' ? { $file: x } : x));
      const had = out[k];
      v = [...(Array.isArray(had) ? had : []), ...list];
    }
    else if (p?.type === 'string' && typeof v !== 'string') v = raw;
    // an array of texts may be given as `a,b` (or one text): `--param types=Inspection,RFI`
    else if (p?.type === 'array' && p.items?.type === 'string' && !Array.isArray(v)) v = raw.split(',').map((x) => x.trim()).filter(Boolean);
    out[k] = v;
  }
  return out;
}

/** Exit codes of the CLI, by the error code of the outcome. */
export const EXIT = { ok: 0, input: 1, refused: 2, failed: 3 } as const;

export function exitFor(code: string): number {
  switch (code) {
    case 'unknown_op': case 'bad_params': case 'limit': return EXIT.input;
    case 'no_model': case 'needs_viewer': case 'poll_refused': case 'confirm_required': case 'not_allowed': return EXIT.refused;
    default: return EXIT.failed;
  }
}
