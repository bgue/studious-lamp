#!/usr/bin/env node
// xray-classify: classify IFC models with no viewer and write a review package (.xrc.json). Design: docs/design/classification-offline.md
// (sections 3 to 6, 10). `run`, `apply`, `inspect` and `stats` exist; `review` (the terminal walk) does not yet.
//   node tools/xray-classify.mjs run model.ifc [more.ifc ...] [--config FILE] [--schema FILE] [--facets LIST] -o results.xrc.json
//   node tools/xray-classify.mjs apply d1.xrd.json [d2.xrd.json ...] --to results.xrc.json [--model model.ifc] [-o merged.xrc.json] [--write-ifc out.ifc]
//   node tools/xray-classify.mjs inspect results.xrc.json
//   node tools/xray-classify.mjs stats results.xrc.json --truth truth.json
// The classifier is TypeScript (src/classify). It is bundled for node on first use into tools/xray-classify/classify.bundle.mjs (vite ssr,
// the way tools/xray-4d.mjs bundles its parser) and rebuilt when its sources are newer. The IFC is read with the 4D CLI's reader
// (tools/pack/convert.mjs).
// Exit codes: 0 done; 1 bad input (usage, unreadable file, bad configuration or schema); 2 provider unavailable; 3 interrupted
// (resumable with --resume). Progress and messages go to stderr; a JSON summary goes to standard output.
// Secrets: endpoint keys come only from the environment (XRAY_JEV_KEY); they are never read from flags and never written anywhere.
import { createHash } from 'node:crypto';
import * as fs from 'node:fs';
import { existsSync, readFileSync, realpathSync, renameSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { basename, dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { gzipSync } from 'node:zlib';
import { releaseNumber } from './release-number.mjs';
import { applyCommand, inspectCommand, statsCommand } from './xray-classify/commands.mjs';
import { reviewCommand } from './xray-classify/review.mjs';

export const EXIT_OK = 0;
export const EXIT_INPUT = 1;
export const EXIT_PROVIDER = 2;
export const EXIT_INTERRUPTED = 3;

const here = dirname(fileURLToPath(import.meta.url));
const webRoot = resolve(here, '..');
const bundleDir = join(here, 'xray-classify');
const bundleFile = join(bundleDir, 'classify.bundle.mjs');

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

/** The bundled classifier: rebuilt when missing or older than its sources. Returns its path. */
export async function ensureBundle() {
  const sources = ['classify', 'config', 'identity', 'model', 'ifcsave', 'revision', 'types.ts'].map((n) => join(webRoot, 'src', n));
  sources.push(join(bundleDir, 'entry.ts'), join(bundleDir, 'nodeGeometry.ts'));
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
        rollupOptions: { output: { format: 'es', entryFileNames: 'classify.bundle.mjs', codeSplitting: false } },
      },
    });
    renameSync(join(tmp, 'classify.bundle.mjs'), bundleFile);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
  return bundleFile;
}

const loadLib = async () => import(pathToFileURL(await ensureBundle()).href);

// ---------------------------------------------------------------- arguments

const SPEC = {
  '--config': 'list', '--schema': 'string', '--facets': 'string', '--scope': 'string', '--provider': 'string', '--model': 'string', '--endpoint': 'string',
  '--prior': 'list', '--prior-signatures': 'bool', '--calibration': 'string', '--workers': 'int', '--batch-size': 'int', '--max-calls': 'int', '--resume': 'bool',
  '--cache': 'string', '--write-ifc': 'string', '--to': 'string', '--ifc': 'list', '--prefer': 'string', '--force': 'bool', '--filter': 'string', '--viewer-url': 'string', '--reviewer': 'string', '--truth': 'string', '--created': 'string', '--quiet': 'bool', '--help': 'bool',
};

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
    let value = eq >= 0 ? a.slice(eq + 1) : argv[++i];
    if (value === undefined) throw bad(`${name} needs a value`);
    if (kind === 'list') {
      // --prior a.xrd.json b.xrd.json: a list option takes every following value up to the next option
      (out[key] ??= []).push(value);
      if (eq < 0) while (i + 1 < argv.length && !argv[i + 1].startsWith('-')) out[key].push(argv[++i]);
      continue;
    }
    if (kind === 'int') {
      if (!/^\d+$/.test(value)) throw bad(`${name} needs a whole number, got "${value}"`);
      value = Number(value);
    }
    out[key] = value;
  }
  return out;
}

const FACET_NAMES = ['discipline', 'trade', 'placement', 'material', 'phase', 'orientation', 'classrepair', 'concrete'];
const FACET_ID = { trade: 'Trade', placement: 'Placement', material: 'Material', phase: 'Phase', orientation: 'Orientation', classrepair: 'ClassRepair', discipline: 'discipline', concrete: 'concrete' };
const SCOPES = ['all', 'unreviewed', 'needs-review'];
/** Providers that need a browser or a library this build does not run under Node. */
const NOT_UNDER_NODE = {
  decision: 'the in-process decision model (transformers.js) is not available under Node in this build',
  embed: 'the embedding provider (transformers.js) is not available under Node in this build',
  d3: 'the d3 provider is not available under Node in this build',
  webllm: 'webllm runs only in a browser',
};

function parseFacets(text) {
  if (text === undefined || text === 'all') return undefined;
  const names = text.split(',').map((s) => s.trim().toLowerCase()).filter(Boolean);
  if (!names.length) throw bad('--facets needs "all" or a list such as trade,placement');
  for (const n of names) if (!FACET_NAMES.includes(n)) throw bad(`unknown facet "${n}" (facets: all, ${FACET_NAMES.join(', ')})`);
  return [...new Set(['discipline', ...names])].map((n) => FACET_ID[n]);
}

// ---------------------------------------------------------------- run

const HELP = `xray-classify: classify IFC models with no viewer and write a review package

Usage:
  xray-classify run <model.ifc> [more.ifc ...] [options] -o results.xrc.json
  xray-classify apply <decisions.xrd.json ...> --to results.xrc.json [--model model.ifc] [-o merged.xrc.json] [--write-ifc out.ifc]
  xray-classify inspect <results.xrc.json>
  xray-classify stats <results.xrc.json> --truth truth.json
  xray-classify review <results.xrc.json> [-o decisions.xrd.json] [--filter needs-review|all] [--viewer-url URL]
  (xray-classify <command> --help shows the options of apply, inspect, stats and review)

Options (run):
  -o FILE                 the review package (default: <first model>.xrc.json beside the model; a name ending .gz is gzipped)
  --config FILE           configuration, JSON or YAML (repeatable, later files win); its hash and identity.resolution go into the package
  --schema FILE           classification schema (default: the shipped schema)
  --facets LIST           all (default) or discipline,trade,placement,material,phase,orientation,classrepair,concrete
  --scope S               all (default) | unreviewed | needs-review: which elements the package lists
  --provider P            rules (default) | jev | mock; decision, embed and d3 are refused under Node (exit 2)
  --model ID              model id sent to the provider (jev)
  --endpoint URL          endpoint of the jev provider (required for jev; the key is read from XRAY_JEV_KEY)
  --calibration M         auto (default) | fitted | off
  --workers N             parallel requests (jev)
  --max-calls N           stop after N requests to the model (exit 3; continue with --resume)
  --cache DIR             where the decision cache is kept (default: beside the package, only when a model is used)
  --resume                reuse the decisions of an earlier, interrupted run from the cache
  --created ISO|none      timestamp of the package; "none" leaves out the timestamp and the run time, for reproducible files
  --quiet                 no progress on stderr

Not yet available for run: --prior, --prior-signatures, --write-ifc, --batch-size. (apply --write-ifc writes the IFC.)
Exit codes: 0 done; 1 bad input; 2 provider unavailable; 3 interrupted (resumable with --resume).`;

const sha256 = (bytes) => createHash('sha256').update(bytes).digest('hex');
const fmtS = (ms) => `${(ms / 1000).toFixed(1)} s`;

async function readConfig(lib, files) {
  const sources = [];
  for (const f of files) {
    const p = resolve(f);
    if (!existsSync(p) || !statSync(p).isFile()) throw bad(`cannot read configuration ${f}`);
    sources.push({ name: p, text: readFileSync(p, 'utf8') });
  }
  const res = await lib.resolveConfig({
    registry: lib.configRegistry,
    files: sources,
    reader: async (path) => readFileSync(path, 'utf8'),
  });
  return res;
}

export async function run(argv, io = { out: (s) => process.stdout.write(s + '\n'), err: (s) => process.stderr.write(s + '\n') }, env = process.env, streams = { stdin: process.stdin, stdout: process.stdout }) {
  try {
    const [cmd, ...rest] = argv;
    if (cmd === undefined || cmd === '--help' || cmd === '-h' || cmd === 'help') {
      io.out(HELP);
      return cmd === undefined ? EXIT_INPUT : EXIT_OK;
    }
    if (!['run', 'apply', 'inspect', 'stats', 'review'].includes(cmd)) throw bad(`unknown command "${cmd}" (commands: run, apply, inspect, stats, review)`);
    const args = parseArgs(rest);
    if (cmd !== 'run') {
      const ctx = { bad, loadLib, webRoot, EXIT_OK, tool: `xray-classify ${releaseNumber() ?? '0'}` };
      return await { apply: applyCommand, inspect: inspectCommand, stats: statsCommand, review: reviewCommand }[cmd](args, io, { ...ctx, streams });
    }
    if (args.help) {
      io.out(HELP);
      return EXIT_OK;
    }
    return await runCommand(args, io, env);
  } catch (e) {
    if (e instanceof CliError) {
      io.err(`xray-classify: ${e.message}`);
      return e.code;
    }
    io.err(`xray-classify: ${e?.stack ?? e}`);
    return 70;
  }
}

async function runCommand(args, io, env) {
  const t0 = performance.now();
  const say = (m) => { if (!args.quiet) io.err(`xray-classify: ${m}`); };
  if (args._.length === 0) throw bad('run needs an IFC file: xray-classify run model.ifc -o results.xrc.json');
  for (const [flag, what] of [['prior', '--prior'], ['prior-signatures', '--prior-signatures'], ['write-ifc', '--write-ifc']]) {
    if (args[flag] !== undefined) throw bad(`${what} is not available in this build (the decisions file and the IFC write-back come later)`);
  }
  if (args['batch-size'] !== undefined) say('--batch-size has no effect yet: the engine sends one request per signature');
  const scope = args.scope ?? 'all';
  if (!SCOPES.includes(scope)) throw bad(`--scope is ${SCOPES.join(', ')}; got "${scope}"`);
  const calibration = args.calibration ?? 'auto';
  if (!['auto', 'fitted', 'off'].includes(calibration)) throw bad(`--calibration is auto, fitted or off; got "${calibration}"`);
  const facets = parseFacets(args.facets);
  const kind = args.provider ?? 'rules';
  if (NOT_UNDER_NODE[kind]) throw new CliError(`provider ${kind}: ${NOT_UNDER_NODE[kind]}. Use --provider rules, jev or mock.`, EXIT_PROVIDER);
  if (!['rules', 'jev', 'mock'].includes(kind)) throw bad(`--provider is rules, decision, embed, jev or d3; got "${kind}"`);
  if (kind === 'jev' && !args.endpoint) throw bad('--provider jev needs --endpoint URL (element data is sent there; no default is assumed)');
  if (kind !== 'jev' && (args.endpoint || args.model) && kind === 'rules') say('--endpoint and --model are ignored by the rules provider');
  let created = args.created;
  if (created !== undefined && created !== 'none' && Number.isNaN(Date.parse(created))) throw bad(`--created needs an ISO time or "none", got "${created}"`);
  if (created === undefined && env.SOURCE_DATE_EPOCH && /^\d+$/.test(env.SOURCE_DATE_EPOCH)) created = new Date(Number(env.SOURCE_DATE_EPOCH) * 1000).toISOString().replace(/\.\d+Z$/, 'Z');
  const reproducible = created !== undefined;

  const inputs = args._.map((f) => resolve(f));
  for (const [i, p] of inputs.entries()) if (!existsSync(p) || !statSync(p).isFile()) throw bad(`cannot read ${args._[i]}`);
  const outPath = resolve(args.out ?? join(dirname(inputs[0]), `${basename(inputs[0]).replace(/\.(ifczip|ifc)$/i, '')}.xrc.json`));
  const real = (p) => (existsSync(p) ? realpathSync(p) : p);
  if (inputs.some((p) => real(p) === real(outPath))) throw bad('the output file is an input file; choose another -o');

  const lib = await loadLib();

  // configuration: JSON or YAML, through the config core
  const cfg = await readConfig(lib, args.config ?? []);
  for (const i of cfg.issues) io.err(`xray-classify: config ${i.severity}: ${i.path}: ${i.message}`);
  if (!cfg.ok) throw bad('the configuration has errors (above)');
  const problems = lib.configRegistry.apply(cfg.config);
  if (problems.length) throw bad(`the configuration cannot be applied: ${problems.map((p) => `${p.path}: ${p.message}`).join('; ')}`);
  const resolution = cfg.config.identity?.resolution;
  if (!Number.isInteger(resolution)) throw bad('the configuration has no identity.resolution');

  // schema
  let schema = lib.defaultSchema();
  if (args.schema) {
    const sp = resolve(args.schema);
    if (!existsSync(sp) || !statSync(sp).isFile()) throw bad(`cannot read schema ${args.schema}`);
    const parsed = lib.parseSchema(readFileSync(sp, 'utf8'));
    if (!parsed.schema) throw bad(`${args.schema}: ${parsed.errors.join(' ')}`);
    schema = parsed.schema;
  }

  // provider and calibration
  const key = env.XRAY_JEV_KEY || null;
  let provider = null;
  let modelId = null;
  if (kind === 'mock') {
    provider = lib.createMockProvider();
    modelId = 'mock-1';
  } else if (kind === 'jev') {
    let url;
    try { url = new URL(args.endpoint); } catch { throw bad(`--endpoint is not a URL: ${lib.redact(args.endpoint, key)}`); }
    if (!/^https?:$/.test(url.protocol)) throw bad('--endpoint must be an http or https URL');
    if (url.username || url.password) throw bad('--endpoint must not carry a user name or password; the key comes from XRAY_JEV_KEY');
    modelId = args.model ?? 'jev-1.13.0';
    provider = lib.createJevProvider({ endpoint: args.endpoint, model: modelId, apiKey: () => key, timeoutMs: 30000 });
  }
  const temps = provider ? lib.chooseTemperatures({ mode: calibration, manual: {}, shipped: null, fitted: null }).temperatures : undefined;

  // interruption: Ctrl-C stops after the request in flight; the cache keeps what was decided
  const ctl = new AbortController();
  const onSigint = () => { say('interrupted: finishing the request in flight'); ctl.abort(); };
  process.on('SIGINT', onSigint);
  process.on('SIGTERM', onSigint);

  const parts = [];
  let aborted = false;
  const errors = [];
  try {
    for (const file of inputs) {
      const name = basename(file);
      const bytes = new Uint8Array(readFileSync(file));
      say(`reading ${name} (${(bytes.length / 1048576).toFixed(1)} MB)`);
      const { convertIfcFiles } = await import(pathToFileURL(join(webRoot, 'tools', 'pack', 'convert.mjs')).href);
      let res;
      try {
        res = await convertIfcFiles([{ name, bytes }]);
      } catch (e) {
        throw bad(`cannot read ${name}: ${String(e?.message ?? e).split('\n')[0]}`);
      }
      const sc = res.sidecar;
      const elements = sc.elements.map((r, i) => lib.normaliseRecord(r, i));
      const model = lib.createModelSource(elements, { storeys: sc.storeys ?? [], relations: lib.normaliseRelations(sc.relations) });
      say(`${name}: ${elements.length} elements, ${res.files[0]?.schema ?? '?'}`);

      // decision caches: only when a model is used, or when a directory is named
      let cache;
      let facetCache;
      let stores = [];
      if (provider || args.cache) {
        const dir = resolve(args.cache ?? dirname(outPath));
        const path = join(dir, `${name.replace(/\.(ifczip|ifc)$/i, '')}.xrc-cache.json`);
        if (!args.resume && existsSync(path)) rmSync(path);
        const store = lib.createFileCacheStore(path, fs);
        const mid = `${kind}:${modelId ?? ''}`;
        cache = new lib.StorageCache(store, lib.cacheKey(name, lib.schemaHash(schema), mid));
        facetCache = new lib.StorageFacetCache(store, lib.facetCacheKey(name, lib.facetsHash(schema), mid));
        stores = [cache, facetCache];
        if (args.resume && cache.size) say(`resuming with ${cache.size} cached decisions`);
      }

      let last = 0;
      const batch = await lib.classifyModel(model, {
        schema,
        ...(facets ? { facets } : {}),
        provider,
        ...(cache ? { cache, facetCache } : {}),
        ...(temps ? { temperatures: temps } : {}),
        ...(args.workers ? { concurrency: args.workers } : provider ? { concurrency: 4 } : {}),
        geometry: lib.createGlbGeometry(res.glb),
        originShift: sc.originShift,
        ...(args['max-calls'] !== undefined ? { maxCalls: args['max-calls'] } : {}),
        signal: ctl.signal,
        onProgress: (p) => {
          const now = performance.now();
          if (args.quiet || (now - last < 2000 && p.done < p.total)) return;
          last = now;
          io.err(`xray-classify: ${p.step} ${p.done}/${p.total}, ${p.calls} calls, ${fmtS(now - t0)}`);
        },
      });
      for (const s of stores) s.flush();
      errors.push(...batch.stats.errors.filter((e) => !errors.includes(e)));
      aborted ||= batch.stats.aborted;
      parts.push({ model: { file: name, sha256: sha256(bytes), ifcSchema: res.files[0]?.schema ?? '', elements: elements.length }, batch });
    }
  } finally {
    process.off('SIGINT', onSigint);
    process.off('SIGTERM', onSigint);
  }

  if (aborted) {
    throw new CliError(`stopped after ${parts.reduce((n, p) => n + p.batch.stats.calls, 0)} calls; nothing written. Run again with --resume to continue from the cache`, EXIT_INTERRUPTED);
  }
  const answered = parts.some((p) => Object.keys(p.batch.stats.models).length > 0);
  if (provider && !answered && errors.length) {
    throw new CliError(`provider ${kind} unavailable: ${lib.redact(errors[0], key)}`, EXIT_PROVIDER);
  }
  for (const e of errors) io.err(`xray-classify: warning: ${lib.redact(e, key)}`);

  const seconds = (performance.now() - t0) / 1000;
  const pkg = lib.buildPackage({
    tool: `xray-classify ${releaseNumber() ?? '0'}`,
    ...(created === 'none' ? {} : { created: created ?? new Date().toISOString().replace(/\.\d+Z$/, 'Z') }),
    ...(reproducible ? {} : { seconds }),
    schema,
    provider: { kind, model: modelId, calibration },
    config: { hash: cfg.hash, identityResolution: resolution },
    scope,
    parts,
  });
  const text = lib.serializePackage(pkg);
  // privacy (section 10): no key, token or name leaves the process in the package
  if (key && text.includes(key)) throw bad('internal error: the API key would appear in the package; nothing written');
  if (lib.findSecrets(pkg).length) throw bad('internal error: a secret-like field would appear in the package; nothing written');
  fs.mkdirSync(dirname(outPath), { recursive: true });
  const tmp = `${outPath}.tmp-${process.pid}`;
  writeFileSync(tmp, outPath.endsWith('.gz') ? gzipSync(text) : text);
  renameSync(tmp, outPath);
  say(`wrote ${outPath} (${(Buffer.byteLength(text) / 1024).toFixed(0)} KB, ${pkg.elements.length} elements) in ${fmtS(seconds * 1000)}`);

  io.out(JSON.stringify({
    schema: 'xray-classify-run/1',
    output: outPath,
    models: pkg.models.map((m) => ({ file: m.file, elements: m.elements })),
    provider: pkg.provider,
    facets: pkg.facets,
    scope,
    elements: pkg.elements.length,
    signatures: pkg.signatures.length,
    calls: pkg.stats.calls,
    needsReview: pkg.stats.needsReview,
    configHash: pkg.config.hash,
    identityResolution: pkg.identity.resolution,
  }, null, 2));
  return EXIT_OK;
}

if (process.argv[1] && import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href) {
  process.exitCode = await run(process.argv.slice(2));
}
