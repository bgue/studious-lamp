// The viewer's configuration session (spec section 5): load files (with their refs and parents), apply the sections, report what was
// skipped, keep a status (name, version, short hash, modified), save a chosen set of sections as JSON or YAML, reset to defaults.
// No DOM here: the Settings panel (plugins/configuration.ts) and the tests drive it. Secrets never pass: the resolver refuses them on
// load and the writer removes them on save.

import { configHash, shortHash, canonicalJson } from './canonical';
import { type ConfigFormat, parseConfigText, stringifyConfig } from './io';
import { type ConfigIssue, type SectionRegistry, isPlainObject } from './registry';
import { CONFIG_FORMAT_ID, resolveConfig, resolveRelative } from './resolver';

export interface PickedFile { /** Path as picked: the relative path inside a folder, else the file name. */ name: string; text: string }

export interface StorageLike { getItem(k: string): string | null; setItem(k: string, v: string): void; removeItem(k: string): void }

export interface SkippedSection { section: string; reason: string }

export interface LoadReport {
  ok: boolean;
  /** The main file. */
  file: string;
  name: string;
  version: number | null;
  hash: string | undefined;
  applied: string[];
  skipped: SkippedSection[];
  issues: ConfigIssue[];
  /** Set when nothing was applied (a problem the whole file has, or no configuration file among the picked ones). */
  message?: string;
}

export interface StatusInfo {
  loaded: boolean;
  name: string;
  version: number | null;
  hash: string;
  short: string;
  modified: boolean;
  text: string;
}

export interface SaveOptions {
  /** Section names; default: every section the session knows and the loaded file held. */
  sections?: readonly string[];
  format?: ConfigFormat;
  /** "As one file": every ref and parent is inlined. Off: sections not changed since loading keep their refs and `extends`. */
  inline?: boolean;
  name?: string;
  version?: number;
  description?: string;
}

export interface SaveResult { text: string; fileName: string; format: ConfigFormat; sections: string[] }

export interface SessionOptions {
  storage?: StorageLike | null;
  /** Replaces `apply(defaults)` for a section on reset (for example the viewer, whose factory state is not its section defaults). */
  resetSection?: Record<string, () => void | Promise<void>>;
  /** Top-level keys of a section the file did not give are left alone (a section made of independent maps). */
  pruneSections?: readonly string[];
  /** Issues a feature noted while applying (keys it could not apply), asked once after each apply. */
  extraIssues?: () => ConfigIssue[];
}

export const LAST_KEY = 'xray.config.last';
const LAST_MAX = 1_500_000;

type Obj = Record<string, unknown>;

interface Loaded {
  main: string;
  name: string;
  version: number | null;
  /** Resolved content (defaults laid under the files). */
  config: Obj;
  /** The main file as written (refs and `extends` unresolved), for a save that keeps them. */
  raw: Obj | null;
  /** `canonicalJson` of each live section right after the load. */
  liveBase: Record<string, string>;
  hash: string;
  files: PickedFile[];
}

const clone = <T>(v: T): T => (v === undefined ? v : (JSON.parse(JSON.stringify(v)) as T));

function referencedBy(file: PickedFile, data: unknown, out: Set<string>): void {
  const walk = (v: unknown): void => {
    if (Array.isArray(v)) v.forEach(walk);
    else if (isPlainObject(v)) {
      if (typeof v.ref === 'string') out.add(resolveRelative(file.name, v.ref));
      for (const x of Object.values(v)) walk(x);
    }
  };
  if (isPlainObject(data) && data.extends !== undefined) for (const e of Array.isArray(data.extends) ? data.extends : [data.extends]) if (typeof e === 'string') out.add(resolveRelative(file.name, e));
  walk(data);
}

const norm = (p: string): string => resolveRelative('', p).replace(/^\.\//, '');

/** Find the file a path names among the picked ones: exact, then by ending, then by a unique file name. */
function lookup(files: readonly PickedFile[], path: string): PickedFile | undefined {
  const want = norm(path);
  const exact = files.find((f) => norm(f.name) === want);
  if (exact) return exact;
  const tail = want.replace(/^(\.\.\/)+/, '');
  const ends = files.filter((f) => norm(f.name).endsWith('/' + tail) || tail.endsWith('/' + norm(f.name)));
  if (ends.length === 1) return ends[0];
  const base = tail.split('/').pop() ?? tail;
  const same = files.filter((f) => (norm(f.name).split('/').pop() ?? '') === base);
  return same.length === 1 ? same[0] : undefined;
}

export class ConfigSession {
  private loaded: Loaded | null = null;
  private baseline = '';
  private baselineSet = false;

  constructor(private readonly registry: SectionRegistry, private readonly o: SessionOptions = {}) {}

  private guard() { return { allowPaths: this.registry.secretAllowPaths() }; }

  private defaultsConfig(): Obj {
    const out: Obj = {};
    for (const s of this.registry.sections()) if (!s.optional) out[s.name] = s.defaults();
    return out;
  }

  /** The settings now: the loaded content (or the defaults) with every live section read from the viewer. No `meta`. */
  effective(): Obj {
    const base = clone(this.loaded?.config ?? this.defaultsConfig());
    delete base.meta;
    return { ...base, ...clone(this.registry.collect()) };
  }

  private hashNow(): string {
    try { return configHash(this.effective(), this.guard()); } catch { return ''; }
  }

  private liveCanonical(): Record<string, string> {
    const out: Record<string, string> = {};
    for (const [k, v] of Object.entries(this.registry.collect())) { try { out[k] = canonicalJson(v); } catch { out[k] = ''; } }
    return out;
  }

  /** Take the settings now as "unchanged" (after the first model, a load or a reset). */
  markBaseline(): void { this.baseline = this.hashNow(); this.baselineSet = true; }

  status(): StatusInfo {
    const hash = this.hashNow();
    const modified = this.baselineSet && hash !== this.baseline;
    const loaded = this.loaded !== null;
    const name = this.loaded?.name ?? '';
    const version = this.loaded?.version ?? null;
    const short = hash ? shortHash(hash) : '--------';
    const head = loaded ? `${name || this.loaded!.main}${version !== null ? ` v${version}` : ''}` : 'No configuration loaded';
    return { loaded, name, version, hash, short, modified, text: `${head} · ${short}${modified ? ' · modified' : ''}` };
  }

  // ---------------------------------------------------------------- load

  private mainOf(files: readonly PickedFile[]): { file: PickedFile; raw: Obj } | string {
    const parsed: Array<{ file: PickedFile; data: Obj }> = [];
    let firstError = '';
    for (const f of files) {
      try {
        const d = parseConfigText(f.text, f.name);
        if (isPlainObject(d)) parsed.push({ file: f, data: d });
      } catch (e) { if (!firstError) firstError = `${f.name}: ${e instanceof Error ? e.message : 'cannot read'}`; }
    }
    const refd = new Set<string>();
    for (const p of parsed) referencedBy(p.file, p.data, refd);
    const looksLikeConfig = (d: Obj): boolean => d.schema === CONFIG_FORMAT_ID || d.schema === 'xray-config/1' || this.registry.sections().some((s) => s.name in d) || 'meta' in d || 'extends' in d;
    const free = parsed.filter((p) => looksLikeConfig(p.data) && !refd.has(norm(p.file.name)) && ![...refd].some((r) => lookup([p.file], r) === p.file));
    const pick = free.find((p) => /\.xray\.(ya?ml|json)$/i.test(p.file.name)) ?? free.find((p) => p.data.schema === CONFIG_FORMAT_ID) ?? free[0];
    if (pick) return { file: pick.file, raw: pick.data };
    return firstError || 'No configuration file among the picked files.';
  }

  async load(files: readonly PickedFile[]): Promise<LoadReport> {
    const fail = (message: string, file = ''): LoadReport => ({ ok: false, file, name: '', version: null, hash: undefined, applied: [], skipped: [], issues: [], message });
    if (!files.length) return fail('No file picked.');
    const m = this.mainOf(files);
    if (typeof m === 'string') return fail(m);
    const reader = async (path: string): Promise<string> => {
      const f = lookup(files, path);
      if (!f) throw new Error('not among the picked files');
      return f.text;
    };
    const r = await resolveConfig({ registry: this.registry, files: [{ name: m.file.name, text: m.file.text }], reader });
    const meta = isPlainObject(r.config.meta) ? r.config.meta : {};
    const name = typeof meta.name === 'string' ? meta.name : '';
    const version = typeof meta.version === 'number' ? meta.version : null;
    const report: LoadReport = { ok: r.ok, file: m.file.name, name, version, hash: r.hash, applied: [], skipped: [], issues: [...r.issues] };
    if (!r.ok) { report.message = 'The configuration has errors; nothing was applied.'; return report; }

    // sections the files gave (a leaf that does not come from the defaults)
    const given = new Set<string>();
    for (const [p, origin] of Object.entries(r.origins)) if (origin !== 'default') given.add(p.split(/[.[]/)[0]!);
    const toApply: Obj = {};
    for (const k of Object.keys(r.config)) {
      if (k === 'meta') continue;
      const s = this.registry.get(k);
      if (!s) { report.skipped.push({ section: k, reason: 'unknown section, kept when you save' }); continue; }
      if (!given.has(k)) continue;
      if (!s.apply) { report.skipped.push({ section: k, reason: 'the viewer has no live settings for it' }); continue; }
      let v: unknown = r.config[k];
      if (this.o.pruneSections?.includes(k) && isPlainObject(v)) {
        const keep: Obj = {};
        for (const key of Object.keys(v)) if (Object.entries(r.origins).some(([p, o]) => o !== 'default' && (p === `${k}.${key}` || p.startsWith(`${k}.${key}.`) || p.startsWith(`${k}.${key}[`)))) keep[key] = v[key];
        v = keep;
      }
      toApply[k] = v;
    }
    const applyIssues = this.registry.apply(toApply);
    report.issues.push(...applyIssues, ...(this.o.extraIssues?.() ?? []));
    report.applied = Object.keys(toApply).filter((k) => !applyIssues.some((i) => i.path === k));

    this.loaded = { main: m.file.name, name, version, config: clone(r.config), raw: m.raw, liveBase: this.liveCanonical(), hash: '', files: files.map((f) => ({ ...f })) };
    this.markBaseline();
    this.loaded.hash = this.baseline;
    report.hash = this.baseline || r.hash;
    this.remember();
    return report;
  }

  async loadText(text: string, name = 'config.xray.yaml'): Promise<LoadReport> { return this.load([{ name, text }]); }

  // ---------------------------------------------------------------- last loaded (browser storage, a convenience)

  private remember(): void {
    const st = this.o.storage;
    if (!st || !this.loaded) return;
    try {
      const text = JSON.stringify({ name: this.loaded.name || this.loaded.main, files: this.loaded.files });
      if (text.length <= LAST_MAX) st.setItem(LAST_KEY, text); else st.removeItem(LAST_KEY);
    } catch { /* storage full or blocked: not needed */ }
  }

  /** The name of the last loaded configuration kept in this browser, or null. */
  lastName(): string | null {
    try {
      const v = JSON.parse(this.o.storage?.getItem(LAST_KEY) ?? 'null') as { name?: unknown } | null;
      return v && typeof v.name === 'string' ? v.name : null;
    } catch { return null; }
  }

  async restoreLast(): Promise<LoadReport | null> {
    try {
      const v = JSON.parse(this.o.storage?.getItem(LAST_KEY) ?? 'null') as { files?: PickedFile[] } | null;
      const files = v?.files;
      if (!Array.isArray(files) || !files.every((f) => f && typeof f.name === 'string' && typeof f.text === 'string')) return null;
      return await this.load(files);
    } catch { return null; }
  }

  // ---------------------------------------------------------------- reset

  async reset(): Promise<ConfigIssue[]> {
    const issues: ConfigIssue[] = [];
    for (const s of this.registry.sections()) {
      const hook = this.o.resetSection?.[s.name];
      try {
        if (hook) await hook();
        else if (s.apply) s.apply(s.defaults());
      } catch (e) { issues.push({ severity: 'error', path: s.name, message: e instanceof Error ? e.message : 'could not reset' }); }
    }
    issues.push(...(this.o.extraIssues?.() ?? []));
    this.loaded = null;
    try { this.o.storage?.removeItem(LAST_KEY); } catch { /* ignore */ }
    this.markBaseline();
    return issues;
  }

  // ---------------------------------------------------------------- save

  /** Sections a save can offer: the ones with live settings and the ones the loaded file held. */
  sectionNames(): string[] {
    const names = new Set<string>();
    for (const s of this.registry.sections()) if (s.collect) names.add(s.name);
    if (this.loaded) for (const k of Object.keys(this.loaded.config)) if (k !== 'meta' && this.registry.get(k)) names.add(k);
    return [...names];
  }

  save(opts: SaveOptions = {}): SaveResult {
    const format = opts.format ?? 'yaml';
    const eff = this.effective();
    const names = (opts.sections ?? this.sectionNames()).filter((n) => n in eff || this.registry.get(n));
    const live = this.liveCanonical();
    const L = this.loaded;
    const keepRefs = !opts.inline && !!L?.raw;
    const doc: Obj = { schema: CONFIG_FORMAT_ID };
    const meta: Obj = {};
    const nm = opts.name ?? L?.name;
    const ver = opts.version ?? L?.version;
    const desc = opts.description ?? (isPlainObject(L?.config.meta) ? (L!.config.meta as Obj).description : undefined);
    if (nm) meta.name = nm;
    if (typeof ver === 'number') meta.version = ver;
    if (typeof desc === 'string' && desc) meta.description = desc;
    if (Object.keys(meta).length) doc.meta = meta;
    if (keepRefs && L!.raw!.extends !== undefined) doc.extends = clone(L!.raw!.extends);
    const written: string[] = [];
    for (const n of names) {
      const s = this.registry.get(n);
      const unchanged = s?.collect ? live[n] === L?.liveBase[n] : true;
      if (keepRefs && unchanged && n in L!.raw!) doc[n] = clone(L!.raw![n]);
      else if (keepRefs && unchanged && L!.raw!.extends !== undefined && s?.collect) continue; // a parent holds it
      else if (n in eff) doc[n] = eff[n];
      else continue;
      written.push(n);
    }
    if (!keepRefs) {
      // unknown sections of the loaded file travel with it
      if (!opts.sections && L) for (const k of Object.keys(L.config)) if (k !== 'meta' && !this.registry.get(k)) { doc[k] = clone(L.config[k]); written.push(k); }
    }
    const versions: Record<string, number> = {};
    for (const n of written) { const s = this.registry.get(n); if (s) versions[n] = s.version; }
    if (Object.keys(versions).length) doc.versions = versions;
    const text = stringifyConfig(doc, { format, registry: this.registry });
    const slug = String(nm ?? 'xray-config').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'xray-config';
    return { text, fileName: `${slug}.xray.${format === 'json' ? 'json' : 'yaml'}`, format, sections: written };
  }
}
