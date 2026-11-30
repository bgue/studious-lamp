#!/usr/bin/env node
// xray-config: check, resolve, hash, diff, create and convert xray-config/2 configurations (JSON or YAML).
// Design: docs/design/configuration.md (sections 2, 3 and 6). The configuration core is TypeScript (src/config). It is bundled for
// node on first use into tools/xray-config/config.bundle.mjs (vite ssr, the way tools/xray-classify.mjs bundles its classifier) and
// rebuilt when its sources are newer.
//
//   xray-config validate FILE [FILE...] [--set PATH=VALUE] [--json]        (alias: check)
//   xray-config resolve [FILE...] [--origins] [--format json|yaml] [--set PATH=VALUE] [-o OUT]   (alias: print)
//   xray-config hash [FILE...] [--canonical] [--set PATH=VALUE]
//   xray-config diff A B
//   xray-config default [--section NAME[,NAME]] [--format json|yaml] [-o OUT]   (alias: init)
//   xray-config convert FILE --to json|yaml [-o OUT]
//   xray-config migrate FILE [FILE...] -o project.xray.yaml
//   xray-config sections
// Several FILEs are layered, later files win (as with `xray-classify run --config`). Without a FILE, resolve and hash use the defaults.
// Exit codes: 0 done; 1 bad input (usage, unreadable file, a configuration with errors); 70 internal error.
// Secrets: a literal key, token or password is refused when reading and never written; nothing here reads the environment.
import * as fs from 'node:fs';
import { existsSync, readFileSync, realpathSync, renameSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { basename, dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

export const EXIT_OK = 0;
export const EXIT_INPUT = 1;

const here = dirname(fileURLToPath(import.meta.url));
const webRoot = resolve(here, '..');
const bundleDir = join(here, 'xray-config');
const bundleFile = join(bundleDir, 'config.bundle.mjs');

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

/** The bundled configuration core: rebuilt when missing or older than its sources. Returns its path. */
export async function ensureBundle() {
  const sources = [join(webRoot, 'src'), join(bundleDir, 'entry.ts'), join(webRoot, 'package.json')];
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
        rollupOptions: { output: { format: 'es', entryFileNames: 'config.bundle.mjs', codeSplitting: false } },
      },
    });
    renameSync(join(tmp, 'config.bundle.mjs'), bundleFile);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
  return bundleFile;
}

const loadLib = async () => import(pathToFileURL(await ensureBundle()).href);

// ---------------------------------------------------------------- arguments

const SPEC = {
  '--set': 'list', '--format': 'string', '--to': 'string', '--section': 'string', '--origins': 'bool', '--canonical': 'bool', '--json': 'bool',
  '--inline': 'bool', '--exit-code': 'bool', '--help': 'bool',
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
    const value = eq >= 0 ? a.slice(eq + 1) : argv[++i];
    if (value === undefined) throw bad(`${name} needs a value`);
    if (kind === 'list') (out[key] ??= []).push(value);
    else out[key] = value;
  }
  return out;
}

const HELP = `xray-config: check, resolve, hash, diff, create and convert configurations (xray-config/2, JSON or YAML)

Usage:
  xray-config validate FILE [FILE...]     errors and warnings with paths; exit 1 on errors (alias: check)
  xray-config resolve [FILE...]           the effective configuration (alias: print)
  xray-config hash [FILE...]              the config hash (sha256 of the canonical JSON of the resolved configuration)
  xray-config diff A B                    keys that differ after resolving
  xray-config default                     a configuration with the built-in defaults of every section (alias: init)
  xray-config convert FILE --to json|yaml the same configuration in the other format (comments are not kept)
  xray-config migrate FILE [FILE...]      wrap old files (xray-config/1, xray-4d-config/1, xray-cleanup/1, xray-keymap/1,
                                          xray-params/1, xray-presets/1, a classification schema) into one configuration
  xray-config sections                    the sections this build knows, with their content version

Options:
  -o FILE                 write the result there instead of standard output (a name ending .yaml or .yml selects YAML)
  --format json|yaml      output format of resolve and default (default: json)
  --to json|yaml          target format of convert
  --origins               resolve: also list where every value came from (default, file:<path> or override)
  --canonical             hash: print the canonical JSON that is hashed, then the hash
  --section A,B           default: only these sections
  --set PATH=VALUE        a command-line override, e.g. --set identity.resolution=25 (VALUE is JSON, else text; repeatable)
  --json                  validate: the result as JSON
  --exit-code             diff: exit 1 when the configurations differ
  --inline                accepted for resolve; references are always inlined in its output

Several files are layered, later files win; "extends" and refs resolve relative to the file that names them.
Exit codes: 0 done; 1 bad input (usage, unreadable file, a configuration with errors).`;

// ---------------------------------------------------------------- helpers

const isMap = (v) => typeof v === 'object' && v !== null && !Array.isArray(v);

function overridesOf(sets = []) {
  if (!sets.length) return undefined;
  const out = {};
  for (const s of sets) {
    const eq = s.indexOf('=');
    if (eq < 1) throw bad(`--set needs PATH=VALUE, got "${s}"`);
    const parts = s.slice(0, eq).split('.');
    if (parts.some((p) => !p || p === '__proto__')) throw bad(`--set has a bad path "${s.slice(0, eq)}"`);
    let value;
    const raw = s.slice(eq + 1);
    try { value = JSON.parse(raw); } catch { value = raw; }
    let cur = out;
    for (const k of parts.slice(0, -1)) cur = isMap(cur[k]) ? cur[k] : (cur[k] = {});
    cur[parts.at(-1)] = value;
  }
  return out;
}

async function readFiles(files) {
  const sources = [];
  for (const f of files) {
    const p = resolve(f);
    if (!existsSync(p) || !statSync(p).isFile()) throw bad(`cannot read ${f}`);
    sources.push({ name: p, text: readFileSync(p, 'utf8') });
  }
  return sources;
}

async function resolveAll(lib, args, files = args._) {
  const res = await lib.resolveConfig({
    registry: lib.configRegistry,
    files: await readFiles(files),
    overrides: overridesOf(args.set),
    reader: async (path) => readFileSync(path, 'utf8'),
  });
  return res;
}

const issueLine = (i) => `${i.severity} ${i.path}: ${i.message}`;
/** Issue paths name files by their full path (the resolver's); show the file name only. */
const tidy = (res, files) => res.issues.map((i) => ({ ...i, path: files.reduce((p, f) => p.split(resolve(f)).join(basename(f)), i.path) }));

function formatOf(args, outPath, fallback = 'json') {
  const f = args.format ?? args.to;
  if (f !== undefined) {
    if (f !== 'json' && f !== 'yaml') throw bad(`the format is json or yaml, got "${f}"`);
    return f;
  }
  if (outPath && /\.ya?ml$/i.test(outPath)) return 'yaml';
  if (outPath && /\.json$/i.test(outPath)) return 'json';
  return fallback;
}

function emit(io, args, text) {
  if (args.out) writeFileSync(resolve(args.out), text);
  else io.out(text.replace(/\n$/, ''));
}

function requireOk(io, res, what) {
  for (const i of res.issues) io.err(`xray-config: ${issueLine(i)}`);
  if (!res.ok) throw bad(`${what} has errors (above)`);
}

/** Flat map of dotted path to value (leaves; empty maps and arrays are leaves). */
function flatten(v, path = '', out = {}) {
  if (isMap(v) && Object.keys(v).length > 0) for (const [k, x] of Object.entries(v)) flatten(x, path ? `${path}.${k}` : k, out);
  else out[path] = v;
  return out;
}

const short = (v) => {
  const t = JSON.stringify(v);
  return t === undefined ? 'undefined' : t.length > 80 ? `${t.slice(0, 77)}...` : t;
};

// ---------------------------------------------------------------- commands

async function cmdValidate(lib, args, io) {
  if (!args._.length) throw bad('validate needs a file: xray-config validate project.xray.yaml');
  const res = await resolveAll(lib, args);
  const issues = tidy(res, args._);
  const errors = issues.filter((i) => i.severity === 'error').length;
  const warnings = issues.length - errors;
  if (args.json) {
    io.out(JSON.stringify({ ok: res.ok, errors, warnings, issues, hash: res.hash ?? null }, null, 2));
  } else {
    for (const i of issues) io.out(issueLine(i));
    io.out(res.ok ? `ok: ${warnings} warning${warnings === 1 ? '' : 's'}, hash ${res.hash}` : `${errors} error${errors === 1 ? '' : 's'}, ${warnings} warning${warnings === 1 ? '' : 's'}`);
  }
  return res.ok ? EXIT_OK : EXIT_INPUT;
}

async function cmdResolve(lib, args, io) {
  const res = await resolveAll(lib, args);
  requireOk(io, res, 'the configuration');
  const format = formatOf(args, args.out);
  const doc = { schema: lib.CONFIG_FORMAT_ID, ...res.config };
  const body = args.origins ? { config: doc, hash: res.hash, origins: Object.fromEntries(Object.entries(res.origins).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)).map(([k, v]) => [k, v.replace(/^file:.*[\\/]/, 'file:')])) } : doc;
  emit(io, args, lib.stringifyConfig(body, { format, registry: lib.configRegistry }));
  return EXIT_OK;
}

async function cmdHash(lib, args, io) {
  const res = await resolveAll(lib, args);
  requireOk(io, res, 'the configuration');
  if (args.canonical) io.out(res.canonical);
  io.out(res.hash);
  return EXIT_OK;
}

async function cmdDiff(lib, args, io) {
  if (args._.length !== 2) throw bad('diff needs two files: xray-config diff a.xray.yaml b.xray.yaml');
  const [a, b] = await Promise.all(args._.map((f) => resolveAll(lib, { ...args, set: undefined }, [f])));
  requireOk(io, a, args._[0]);
  requireOk(io, b, args._[1]);
  const fa = flatten(JSON.parse(a.canonical));
  const fb = flatten(JSON.parse(b.canonical));
  const keys = [...new Set([...Object.keys(fa), ...Object.keys(fb)])].sort();
  let n = 0;
  for (const k of keys) {
    const inA = Object.hasOwn(fa, k);
    const inB = Object.hasOwn(fb, k);
    if (inA && inB && JSON.stringify(fa[k]) === JSON.stringify(fb[k])) continue;
    n++;
    io.out(inA && inB ? `~ ${k}: ${short(fa[k])} -> ${short(fb[k])}` : inA ? `- ${k}: ${short(fa[k])}` : `+ ${k}: ${short(fb[k])}`);
  }
  io.out(n === 0 ? `identical, hash ${a.hash}` : `${n} difference${n === 1 ? '' : 's'}: ${a.hash.slice(0, 8)} -> ${b.hash.slice(0, 8)}`);
  return n > 0 && args['exit-code'] ? EXIT_INPUT : EXIT_OK;
}

async function cmdDefault(lib, args, io) {
  const names = args.section === undefined ? undefined : args.section.split(',').map((s) => s.trim()).filter(Boolean);
  const known = lib.configRegistry.sections().map((s) => s.name);
  for (const n of names ?? []) if (!known.includes(n)) throw bad(`unknown section "${n}" (sections: ${known.join(', ')})`);
  const doc = { schema: lib.CONFIG_FORMAT_ID };
  for (const s of lib.configRegistry.sections()) if (!names || names.includes(s.name)) doc[s.name] = s.defaults();
  emit(io, args, lib.stringifyConfig(doc, { format: formatOf(args, args.out), registry: lib.configRegistry }));
  return EXIT_OK;
}

async function cmdConvert(lib, args, io) {
  if (args._.length !== 1) throw bad('convert needs one file: xray-config convert project.xray.yaml --to json');
  if (args.to === undefined && !args.out) throw bad('convert needs --to json|yaml (or -o with a .json, .yaml or .yml name)');
  const p = resolve(args._[0]);
  if (!existsSync(p) || !statSync(p).isFile()) throw bad(`cannot read ${args._[0]}`);
  const text = readFileSync(p, 'utf8');
  let data;
  try { data = lib.parseConfigText(text, p); } catch (e) { throw bad(`cannot read ${args._[0]}: ${e instanceof Error ? e.message : 'parse error'}`); }
  if (!isMap(data)) throw bad(`${args._[0]}: a configuration must be a map`);
  const from = lib.detectFormat(text, p);
  const to = formatOf(args, args.out, from === 'json' ? 'yaml' : 'json');
  // converted as it is, not resolved: `extends` and refs stay; the writer leaves out any secret
  emit(io, args, lib.stringifyConfig(data, { format: to, registry: lib.configRegistry }));
  return EXIT_OK;
}

/** Which section (and field) an old file's content becomes. */
const MIGRATIONS = [
  ['xray-config/1', (d) => ({ viewer: { ...(d.classStyles !== undefined ? { classStyles: d.classStyles } : {}), ...(d.materialAliases !== undefined ? { materialAliases: d.materialAliases } : {}) } })],
  ['xray-4d-config/1', (d) => ({ fourd: { config: d } })],
  ['xray-cleanup/1', (d) => ({ cleanup: { rules: d.rules ?? {} } })],
  ['xray-keymap/1', (d) => ({ viewer: { keymap: { bindings: d.bindings ?? {} } } })],
  ['xray-params/1', (d) => ({ viewer: { params: d } })],
  ['xray-presets/1', (d) => ({ viewer: { presets: d } })],
  ['xray-classification-schema/1', (d) => ({ classify: { schema: d } })],
];

async function cmdMigrate(lib, args, io) {
  if (!args._.length) throw bad('migrate needs the old files: xray-config migrate old.json ... -o project.xray.yaml');
  const merged = { schema: lib.CONFIG_FORMAT_ID };
  for (const f of args._) {
    const p = resolve(f);
    if (!existsSync(p) || !statSync(p).isFile()) throw bad(`cannot read ${f}`);
    let d;
    try { d = lib.parseConfigText(readFileSync(p, 'utf8'), p); } catch (e) { throw bad(`cannot read ${f}: ${e instanceof Error ? e.message : 'parse error'}`); }
    if (!isMap(d)) throw bad(`${f}: not a configuration file (expected a map)`);
    const m = MIGRATIONS.find(([id]) => d.schema === id);
    if (!m) throw bad(`${f}: unknown format${typeof d.schema === 'string' ? ` "${d.schema}"` : ' (no schema field)'}; known: ${MIGRATIONS.map(([id]) => id).join(', ')}`);
    const { schema: _s, ...body } = d;
    const piece = m[1](m[0] === 'xray-4d-config/1' || m[0] === 'xray-classification-schema/1' || m[0] === 'xray-params/1' || m[0] === 'xray-presets/1' ? d : body);
    for (const [sec, v] of Object.entries(piece)) {
      const cur = merged[sec] ??= {};
      for (const [k, x] of Object.entries(v)) {
        if (k in cur) throw bad(`${f}: ${sec}.${k} is already set by an earlier file`);
        cur[k] = x;
      }
    }
  }
  const res = await lib.resolveConfig({ registry: lib.configRegistry, files: [{ name: 'migrated', data: merged }] });
  requireOk(io, res, 'the migrated configuration');
  emit(io, args, lib.stringifyConfig(merged, { format: formatOf(args, args.out, 'yaml'), registry: lib.configRegistry }));
  io.err(`xray-config: migrated ${args._.length} file${args._.length === 1 ? '' : 's'}; hash ${res.hash}`);
  return EXIT_OK;
}

async function cmdSections(lib, args, io) {
  for (const s of lib.configRegistry.sections()) io.out(`${s.name}\tversion ${s.version}\t${s.collect ? 'live' : 'file only'}`);
  return EXIT_OK;
}

const COMMANDS = { validate: cmdValidate, check: cmdValidate, resolve: cmdResolve, print: cmdResolve, hash: cmdHash, diff: cmdDiff, default: cmdDefault, init: cmdDefault, convert: cmdConvert, migrate: cmdMigrate, sections: cmdSections };

export async function run(argv, io = { out: (s) => process.stdout.write(s + '\n'), err: (s) => process.stderr.write(s + '\n') }) {
  try {
    const [cmd, ...rest] = argv;
    if (cmd === undefined || cmd === '--help' || cmd === '-h' || cmd === 'help') {
      io.out(HELP);
      return cmd === undefined ? EXIT_INPUT : EXIT_OK;
    }
    const fn = COMMANDS[cmd];
    if (!fn) throw bad(`unknown command "${cmd}" (commands: validate, resolve, hash, diff, default, convert, migrate, sections)`);
    const args = parseArgs(rest);
    if (args.help) {
      io.out(HELP);
      return EXIT_OK;
    }
    return await fn(await loadLib(), args, io);
  } catch (e) {
    if (e instanceof CliError) {
      io.err(`xray-config: ${e.message}`);
      return e.code;
    }
    io.err(`xray-config: ${e?.stack ?? e}`);
    return 70;
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href) {
  process.exitCode = await run(process.argv.slice(2));
}
