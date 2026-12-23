// Resolver (spec 3): defaults, then files (each with its `extends` parents first), then overrides. References are inlined.
// Every resolved leaf records where it came from. Never throws for bad input: problems come back as issues.

import { canonicalConfig, configHash } from './canonical';
import { parseConfigText } from './io';
import { type ConfigIssue, type SectionRegistry, RESERVED_KEYS, isPlainObject } from './registry';
import { type GuardOptions, secretIssues } from './secrets';
import { sha256Hex } from './sha256';

export const CONFIG_FORMAT_ID = 'xray-config/2';
export const LEGACY_FORMAT_ID = 'xray-config/1';

/** Where a value came from: `default`, `file:<name>` (the file that holds it; for a ref, the referenced file) or `override`. */
export type Origin = string;

export type ConfigSource = { name: string; text: string } | { name: string; data: unknown };

/** Reads a file by path (already made relative to the file that names it). Rejects when it cannot. */
export type ConfigReader = (path: string) => Promise<string>;

export interface ResolveOptions {
  registry: SectionRegistry;
  /** Files from lowest to highest precedence. Each may carry `extends` (needs `reader`) and refs. */
  files?: readonly ConfigSource[];
  /** Highest layer: command-line flags, or changes made after loading. `null` removes a key. */
  overrides?: Record<string, unknown>;
  reader?: ConfigReader;
  /** Extra paths exempt from the secret guard, added to those the sections declare. */
  guard?: GuardOptions;
}

export interface ResolvedConfig {
  ok: boolean;
  issues: ConfigIssue[];
  /** Resolved settings by section (plus `meta` when a file gave one). No `schema`, `extends` or `versions`. */
  config: Record<string, unknown>;
  /** Origin of every leaf (scalars, arrays, empty objects) by dotted path. */
  origins: Record<string, Origin>;
  /** sha256 of the canonical JSON; undefined when not ok. */
  hash: string | undefined;
  canonical: string | undefined;
}

type Obj = Record<string, unknown>;

// ---------- paths ----------

export function resolveRelative(base: string, rel: string): string {
  if (/^[a-z][a-z0-9+.-]*:\/\//i.test(rel)) return rel;
  if (/^[a-z][a-z0-9+.-]*:\/\//i.test(base)) return new URL(rel, base).href;
  const parts = (rel.startsWith('/') ? rel : base.replace(/[^/]*$/, '') + rel).split('/');
  const out: string[] = [];
  for (const p of parts) {
    if (p === '..') { if (out.length && out[out.length - 1] !== '..') out.pop(); else out.push('..'); }
    else if (p !== '.' && !(p === '' && out.length)) out.push(p);
  }
  return (rel.startsWith('/') || base.startsWith('/') ? '/' : '') + out.join('/').replace(/^\//, ''); // an absolute base keeps its root
}

// ---------- merge ----------

const hasOwn = (o: object, k: string): boolean => Object.prototype.hasOwnProperty.call(o, k);
const clone = <T>(v: T): T => (v === undefined ? v : (JSON.parse(JSON.stringify(v)) as T));

const joinPath = (p: string, k: string): string => (p ? `${p}.${k}` : k);

function dropOrigins(origins: Record<string, Origin>, path: string): void {
  for (const k of Object.keys(origins)) if (k === path || k.startsWith(path + '.')) delete origins[k];
}

function setLeafOrigins(v: unknown, path: string, origin: (leafPath: string) => Origin, origins: Record<string, Origin>): void {
  if (isPlainObject(v) && Object.keys(v).length > 0) for (const [k, x] of Object.entries(v)) setLeafOrigins(x, joinPath(path, k), origin, origins);
  else origins[path] = origin(path);
}

/** Merge `src` into `target`: objects deeply, arrays and scalars replace, `null` removes. */
function mergeInto(target: Obj, src: Obj, path: string, origin: (leafPath: string) => Origin, origins: Record<string, Origin>): void {
  for (const [k, v] of Object.entries(src)) {
    if (k === '__proto__') continue;
    const p = joinPath(path, k);
    if (v === null) { delete target[k]; dropOrigins(origins, p); continue; }
    if (isPlainObject(v)) {
      const cur = target[k];
      if (isPlainObject(cur)) {
        delete origins[p]; // an empty object may have been a leaf
        mergeInto(cur, v, p, origin, origins);
        if (Object.keys(v).length === 0 && Object.keys(cur).length === 0) origins[p] = origin(p);
      } else {
        dropOrigins(origins, p);
        const fresh: Obj = {};
        target[k] = fresh;
        if (Object.keys(v).length === 0) origins[p] = origin(p);
        else mergeInto(fresh, v, p, origin, origins);
      }
    } else {
      dropOrigins(origins, p);
      target[k] = clone(v);
      origins[p] = origin(p);
    }
  }
}

/** Public merge for callers that layer plain objects themselves. */
export function mergeLayers(...layers: Obj[]): Obj {
  const out: Obj = {};
  const o: Record<string, Origin> = {};
  for (const l of layers) mergeInto(out, l, '', () => 'layer', o);
  return out;
}

// ---------- loading ----------

interface Loaded { data: Obj; origin: Origin }

class Loader {
  issues: ConfigIssue[] = [];
  constructor(private o: ResolveOptions) {}
  err(path: string, message: string): void { this.issues.push({ severity: 'error', path, message }); }
  warn(path: string, message: string): void { this.issues.push({ severity: 'warning', path, message }); }

  /** Load one file with its parents. Returns layers lowest first (parents, then the file). */
  async file(src: ConfigSource, stack: string[]): Promise<Loaded[]> {
    const { name } = src;
    if (stack.includes(name)) { this.err('extends', `cycle: ${[...stack, name].join(' -> ')}`); return []; }
    let data: unknown;
    try { data = 'text' in src ? parseConfigText(src.text, name) : clone(src.data); }
    catch (e) { this.err(name, `cannot read: ${e instanceof Error ? e.message : 'parse error'}`); return []; }
    if (!isPlainObject(data)) { this.err(name, 'a configuration must be a map'); return []; }
    return this.layer(data, name, stack);
  }

  async layer(raw: Obj, name: string, stack: string[]): Promise<Loaded[]> {
    let data = raw;
    const origin = `file:${name}`;
    if (data.schema === LEGACY_FORMAT_ID || (data.schema === undefined && ('classStyles' in data || 'materialAliases' in data) && !('extends' in data))) {
      const viewer: Obj = {};
      if (data.classStyles !== undefined) viewer.classStyles = data.classStyles;
      if (data.materialAliases !== undefined) viewer.materialAliases = data.materialAliases;
      data = { schema: CONFIG_FORMAT_ID, viewer };
    } else if (data.schema !== undefined && data.schema !== CONFIG_FORMAT_ID) { this.err(`${name}`, `schema must be ${CONFIG_FORMAT_ID}`); return []; }

    const out: Loaded[] = [];
    if (data.extends !== undefined) {
      const ext = Array.isArray(data.extends) ? data.extends : [data.extends];
      for (const e of ext) {
        if (typeof e !== 'string') { this.err('extends', 'extends entries must be paths'); continue; }
        const parent = resolveRelative(name, e);
        const text = await this.read(parent, 'extends');
        if (text !== undefined) out.push(...await this.file({ name: parent, text }, [...stack, name]));
      }
    }
    const body: Obj = {};
    for (const [k, v] of Object.entries(data)) if (k !== 'schema' && k !== 'extends' && k !== 'versions') body[k] = v;
    const inlined = await this.inlineRefs(body, name, [name], '');
    const guardIssues = secretIssues(inlined, this.o.guard);
    for (const i of guardIssues) this.issues.push({ ...i, path: `${name}: ${i.path}` });
    if (guardIssues.length) return out;
    const migrated = this.migrate(inlined, data.versions, name);
    out.push({ data: migrated, origin });
    return out;
  }

  async read(path: string, at: string): Promise<string | undefined> {
    if (!this.o.reader) { this.err(at, `cannot read ${path}: no reader given`); return undefined; }
    try { return await this.o.reader(path); } catch { this.err(at, `cannot read ${path}`); return undefined; }
  }

  async inlineRefs(v: unknown, file: string, stack: string[], path: string): Promise<unknown> {
    if (Array.isArray(v)) return Promise.all(v.map((x, i) => this.inlineRefs(x, file, stack, `${path}[${i}]`)));
    if (!isPlainObject(v)) return v;
    const keys = Object.keys(v);
    if (typeof v.ref === 'string' && keys.every((k) => k === 'ref' || k === 'sha256')) {
      const target = resolveRelative(file, v.ref);
      if (stack.includes(target)) { this.err(path, `ref cycle: ${[...stack, target].join(' -> ')}`); return null; }
      const text = await this.read(target, path);
      if (text === undefined) return null;
      if (v.sha256 !== undefined && typeof v.sha256 !== 'string') { this.err(path, 'sha256 must be text (quote an all-digit pin)'); return null; }
      if (typeof v.sha256 === 'string' && sha256Hex(text) !== v.sha256.toLowerCase()) { this.err(path, `${target} does not match its sha256 pin`); return null; }
      let data: unknown;
      try { data = parseConfigText(text, target); } catch (e) { this.err(path, `cannot read ${target}: ${e instanceof Error ? e.message : 'parse error'}`); return null; }
      return this.inlineRefs(data, target, [...stack, target], path);
    }
    const out: Obj = {};
    for (const [k, x] of Object.entries(v)) out[k] = await this.inlineRefs(x, file, stack, joinPath(path, k));
    return out;
  }

  migrate(body: unknown, versions: unknown, name: string): Obj {
    const out = body as Obj;
    const vs = isPlainObject(versions) ? versions : {};
    for (const s of this.o.registry.sections()) {
      if (!hasOwn(out, s.name) || out[s.name] === null) continue;
      let v = vs[s.name] === undefined ? s.version : vs[s.name];
      if (typeof v !== 'number' || !Number.isInteger(v) || v < 1) { this.err(`${name}: versions.${s.name}`, 'must be a whole number of 1 or more'); continue; }
      if (v > s.version) { this.err(`${name}: ${s.name}`, `content version ${v} is newer than this tool understands (${s.version})`); continue; }
      let content = out[s.name];
      try {
        while (v < s.version) {
          const m = s.migrations?.[v];
          if (!m) throw new Error(`no migration from version ${v}`);
          content = m(content);
          v++;
        }
      } catch (e) { this.err(`${name}: ${s.name}`, e instanceof Error ? e.message : 'migration failed'); continue; }
      out[s.name] = content;
    }
    return out;
  }
}

// ---------- resolve ----------

export async function resolveConfig(opts0: ResolveOptions): Promise<ResolvedConfig> {
  const opts: ResolveOptions = { ...opts0, guard: { allowPaths: [...opts0.registry.secretAllowPaths(), ...(opts0.guard?.allowPaths ?? [])] } };
  const loader = new Loader(opts);
  const layers: Loaded[] = [];
  for (const f of opts.files ?? []) layers.push(...await loader.file(f, []));
  if (opts.overrides) {
    const g = secretIssues(opts.overrides, opts.guard);
    for (const i of g) loader.issues.push({ ...i, path: `overrides: ${i.path}` });
    if (!g.length) layers.push({ data: clone(opts.overrides), origin: 'override' });
  }

  // files and overrides first (null removes within them), then laid over the defaults: a removed key falls back to its default
  const user: Obj = {};
  const userOrigins: Record<string, Origin> = {};
  for (const l of layers) mergeInto(user, l.data, '', () => l.origin, userOrigins);

  const config: Obj = {};
  const origins: Record<string, Origin> = {};
  for (const s of opts.registry.sections()) {
    // an optional section that says nothing is left out, so it does not change the hash
    if (s.optional && (user[s.name] === undefined || JSON.stringify(user[s.name]) === JSON.stringify(s.defaults()))) { delete user[s.name]; continue; }
    const d = s.defaults();
    config[s.name] = clone(d);
    setLeafOrigins(d, s.name, () => 'default', origins);
  }
  mergeInto(config, user, '', (p) => userOrigins[p] ?? 'file', origins);

  const issues = loader.issues;
  for (const s of opts.registry.sections()) {
    if (!isPlainObject(config[s.name]) && config[s.name] === undefined) continue;
    issues.push(...s.validate(config[s.name], s.name));
  }
  for (const k of Object.keys(config)) {
    if (k !== 'meta' && !opts.registry.get(k) && !RESERVED_KEYS.includes(k)) issues.push({ severity: 'warning', path: k, message: 'unknown section, kept (a newer tool may know it)' });
  }
  const ok = !issues.some((i) => i.severity === 'error');
  return {
    ok, issues, config, origins,
    hash: ok ? configHash(config, opts.guard) : undefined,
    canonical: ok ? canonicalConfig(config, opts.guard) : undefined,
  };
}
