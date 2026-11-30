#!/usr/bin/env node
// xray-replay: replay an activity ledger (xray-activity-ledger/1, docs/design/activity-ledger.md section 4) with no viewer.
//   node tools/xray-replay.mjs ledger.xray-ledger.jsonl model.ifc [more.ifc ...] [--mode reapply|rederive] [--config FILE] -o report.json
// The ledger's hash chain is verified first; a broken chain stops the run (exit 1) and names the line. Model files are matched to the
// ledger's model set by source sha256. Two modes:
//   reapply (default)  recorded results are put in as recorded, then the decisions, commits and reverts, in order; the final decisions digest is
//                      compared with the ledger's last review.commit or save.ifc. Nothing is run again.
//   rederive           the classification runs (rules or mock) and the id exports are computed again from the model files and the recorded
//                      configuration (or --config); each is reported as same, differs (short diff) or cannot re-derive (reason).
// The TypeScript (src/ledger, src/classify, src/identity, src/config) is bundled for Node on first use into tools/xray-replay/replay.bundle.mjs
// (vite ssr, the way tools/xray-classify.mjs does it) and rebuilt when its sources are newer.
// Exit codes: 0 done; 1 bad input (usage, unreadable or broken ledger, missing file, bad configuration); 4 differences found, with --strict.
// Progress goes to stderr; a JSON summary goes to standard output. The report holds no key, token or reviewer name.
import { createHash } from 'node:crypto';
import * as fs from 'node:fs';
import { existsSync, readFileSync, realpathSync, renameSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { basename, dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

export const EXIT_OK = 0;
export const EXIT_INPUT = 1;
export const EXIT_DIFFERS = 4;

const here = dirname(fileURLToPath(import.meta.url));
const webRoot = resolve(here, '..');
const bundleDir = join(here, 'xray-replay');
const bundleFile = join(bundleDir, 'replay.bundle.mjs');
const REPORT_SCHEMA = 'xray-replay-report/1';

export class CliError extends Error {
  constructor(message, code = EXIT_INPUT) {
    super(message);
    this.code = code;
  }
}
const bad = (m) => new CliError(m, EXIT_INPUT);

// ---------------------------------------------------------------- the TypeScript bundle

function newestMtime(path) {
  if (!existsSync(path)) return 0;
  const st = statSync(path);
  if (!st.isDirectory()) return st.mtimeMs;
  let m = 0;
  for (const name of fs.readdirSync(path)) if (!name.endsWith('.bundle.mjs') && !name.startsWith('.build-')) m = Math.max(m, newestMtime(join(path, name)));
  return m;
}

/** The bundled replay engine: rebuilt when missing or older than its sources. Returns its path. */
export async function ensureBundle() {
  const sources = ['ledger', 'classify', 'config', 'identity', 'model', 'revision', 'ifcsave', 'types.ts'].map((n) => join(webRoot, 'src', n));
  sources.push(join(bundleDir, 'entry.ts'));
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
        rollupOptions: { output: { format: 'es', entryFileNames: 'replay.bundle.mjs', codeSplitting: false } },
      },
    });
    renameSync(join(tmp, 'replay.bundle.mjs'), bundleFile);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
  return bundleFile;
}

const loadLib = async () => import(pathToFileURL(await ensureBundle()).href);

// ---------------------------------------------------------------- arguments

const SPEC = { '--mode': 'string', '--config': 'list', '--accept-revisions': 'bool', '--strict': 'bool', '--quiet': 'bool', '--help': 'bool' };

/** `--flag`, `--flag value`, `--flag=value`, `-o value`; 'list' options may repeat. */
export function parseArgs(argv) {
  const out = { _: [] };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '-o') {
      const v = argv[++i];
      if (v === undefined) throw bad('-o needs a value');
      out.out = v;
      continue;
    }
    if (a === '-h') { out.help = true; continue; }
    if (!a.startsWith('--')) { out._.push(a); continue; }
    const eq = a.indexOf('=');
    const name = eq >= 0 ? a.slice(0, eq) : a;
    const kind = SPEC[name];
    if (!kind) throw bad(`unknown option ${name}`);
    const key = name.slice(2);
    if (kind === 'bool') {
      if (eq >= 0) throw bad(`${name} takes no value`);
      out[key] = true;
      continue;
    }
    const value = eq >= 0 ? a.slice(eq + 1) : argv[++i];
    if (value === undefined) throw bad(`${name} needs a value`);
    if (kind === 'list') (out[key] ??= []).push(value);
    else out[key] = value;
  }
  return out;
}

const HELP = `xray-replay: replay an activity ledger with no viewer

Usage:
  xray-replay <ledger.xray-ledger.jsonl> <model.ifc> [more.ifc ...] [--mode reapply|rederive] [-o report.json]

Options:
  --mode M             reapply (default) | rederive
                         reapply: put the recorded results and decisions in as recorded; compare the final decisions digest
                         rederive: compute classification (rules, mock) and element ids again from the files and the recorded
                                   configuration; report each event as same, differs or cannot re-derive
  --config FILE        rederive: configuration to derive with, JSON or YAML (repeatable, later files win); default: the ledger's own
  --accept-revisions   rederive: a model file with another hash than the ledger's is taken as a revision of it
  --strict             exit 4 when anything differs (default: report it and exit 0)
  -o FILE              the JSON report (default: <ledger>.replay-report.json beside the ledger)
  --quiet              no messages on stderr

Model files are matched to the ledger's model set by their sha256. The ledger's hash chain is verified first.
Exit codes: 0 done; 1 bad input, broken chain or missing model file; 4 differences found, with --strict.`;

const sha256 = (bytes) => createHash('sha256').update(bytes).digest('hex');

export async function run(argv, io = { out: (s) => process.stdout.write(s + '\n'), err: (s) => process.stderr.write(s + '\n') }) {
  try {
    const args = parseArgs(argv);
    if (args.help || argv.length === 0) {
      io.out(HELP);
      return argv.length === 0 ? EXIT_INPUT : EXIT_OK;
    }
    return await runCommand(args, io);
  } catch (e) {
    if (e instanceof CliError) {
      io.err(`xray-replay: ${e.message}`);
      return e.code;
    }
    io.err(`xray-replay: ${e?.stack ?? e}`);
    return 70;
  }
}

async function runCommand(args, io) {
  const say = (m) => { if (!args.quiet) io.err(`xray-replay: ${m}`); };
  const mode = args.mode ?? 'reapply';
  if (!['reapply', 'rederive'].includes(mode)) throw bad(`--mode is reapply or rederive; got "${mode}"`);
  if (args._.length < 1) throw bad('give a ledger file: xray-replay ledger.xray-ledger.jsonl model.ifc');
  if (mode === 'reapply' && args.config) throw bad('--config applies to --mode rederive only');
  if (mode === 'reapply' && args['accept-revisions']) throw bad('--accept-revisions applies to --mode rederive only (re-apply on a revision needs the viewer\'s geometry signatures)');
  const [ledgerArg, ...modelArgs] = args._;
  const ledgerPath = resolve(ledgerArg);
  if (!existsSync(ledgerPath) || !statSync(ledgerPath).isFile()) throw bad(`cannot read ledger ${ledgerArg}`);
  const modelPaths = modelArgs.map((f) => resolve(f));
  for (const [i, p] of modelPaths.entries()) if (!existsSync(p) || !statSync(p).isFile()) throw bad(`cannot read ${modelArgs[i]}`);
  const outPath = resolve(args.out ?? join(dirname(ledgerPath), `${basename(ledgerPath).replace(/\.xray-ledger\.jsonl$|\.jsonl$/i, '')}.replay-report.json`));
  if (outPath === ledgerPath || modelPaths.includes(outPath)) throw bad('the report file is an input file; choose another -o');

  const lib = await loadLib();
  const text = readFileSync(ledgerPath, 'utf8');

  // 1. the hash chain, before anything else
  const v = await lib.verifyLedger(text);
  if (!v.ok) throw bad(`the ledger does not verify: line ${v.badLine}: ${v.problem}. Nothing was replayed.`);
  say(`ledger verified: ${v.events} events, head ${v.head.slice(0, 12)}`);
  const { header } = lib.readLedger(text);

  // 2. the model files, by hash
  const files = modelPaths.map((p) => ({ name: basename(p), bytes: new Uint8Array(readFileSync(p)) }));
  const wasmPath = join(webRoot, 'node_modules', 'web-ifc', 'web-ifc-node.wasm');
  const models = lib.nodeModels(files, wasmPath, sha256);
  for (const m of models) say(`${m.name}: ${m.sha256.slice(0, 12)}`);

  // 3. replay
  let report;
  if (mode === 'rederive') {
    let config;
    if (args.config) {
      const sources = args.config.map((f) => {
        const p = resolve(f);
        if (!existsSync(p) || !statSync(p).isFile()) throw bad(`cannot read configuration ${f}`);
        return { name: p, text: readFileSync(p, 'utf8') };
      });
      const cfg = await lib.resolveConfig({ registry: lib.configRegistry, files: sources, reader: async (path) => readFileSync(path, 'utf8') });
      for (const i of cfg.issues) io.err(`xray-replay: config ${i.severity}: ${i.path}: ${i.message}`);
      if (!cfg.ok) throw bad('the configuration has errors (above)');
      config = cfg.config;
    }
    report = await lib.rederiveLedger(text, { models, ...(config ? { config } : {}) }, { acceptRevisions: args['accept-revisions'] ? 'all' : [] });
  } else {
    const loaded = [];
    for (const m of models) loaded.push({ name: m.name, sha256: m.sha256, model: (await m.load()).model });
    const host = lib.createHeadlessReplayHost(loaded);
    report = await lib.replayLedger(text, host, { mode: 'reapply' });
  }
  if (report.refused) throw bad(report.refused);

  // 4. the report (no timestamps, no paths: the same inputs give the same file)
  const out = {
    schema: REPORT_SCHEMA,
    mode,
    ledger: { file: basename(ledgerPath), created: header?.created ?? null, events: v.events, head: v.head, modelSetId: header?.modelSetId ?? null, configHash: header?.configHash ?? null },
    ...report,
  };
  const body = `${JSON.stringify(out, null, 1)}\n`;
  const problems = lib.privacyProblems(JSON.stringify(out));
  if (problems.length) throw bad(`internal error: the report would hold private fields (${problems[0]}); nothing written`);
  fs.mkdirSync(dirname(outPath), { recursive: true });
  const tmp = `${outPath}.tmp-${process.pid}`;
  writeFileSync(tmp, body);
  renameSync(tmp, outPath);
  say(`wrote ${outPath}`);

  const counts = out.rederive?.counts;
  const differs = counts ? counts.differs : out.differing.length;
  io.out(JSON.stringify({
    schema: 'xray-replay-run/1',
    output: outPath,
    mode,
    events: v.events,
    ...(counts ? { same: counts.same, differs: counts.differs, cannot: counts.cannot, inputs: counts.inputs, configSame: out.rederive.config.same } : { applied: out.applied, skipped: out.skipped.reduce((a, s) => a + s.count, 0), differing: out.differing.length, digestMatch: out.digest.match }),
  }, null, 2));
  if (args.strict && (differs > 0 || (out.digest?.match === false))) return EXIT_DIFFERS;
  return EXIT_OK;
}

if (process.argv[1] && import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href) {
  process.exitCode = await run(process.argv.slice(2));
}
