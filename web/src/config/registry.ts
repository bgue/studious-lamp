// Section registry (seam 2). A feature registers one `ConfigSection` per configuration section, from one adapter file.
// Keep this interface small and stable: adapters depend on it.

export interface ConfigIssue {
  severity: 'error' | 'warning';
  /** Dotted path, e.g. `identity.resolution`. */
  path: string;
  /** Plain message. Never contains a value that could be a secret. */
  message: string;
}

export interface ConfigSection<T = unknown> {
  /** Top-level key in the file, e.g. `identity`. Not `schema`, `meta`, `extends` or `versions`. */
  readonly name: string;
  /** Current content version of this section (whole number, 1 or more). */
  readonly version: number;
  /** Left out of a resolved or collected configuration while it holds only its defaults: a section added later then leaves every existing hash as it was. */
  readonly optional?: boolean;
  /** Fresh built-in defaults (a new object on every call). */
  readonly defaults: () => T;
  /** Validate resolved (defaults merged) content. Report unknown keys as errors with their path. `path` is the section name. */
  readonly validate: (value: unknown, path: string) => ConfigIssue[];
  /** `migrations[n]` turns content of version n into version n + 1. */
  readonly migrations?: Readonly<Record<number, (old: unknown) => unknown>>;
  /** Read the live settings of the feature as section content. */
  readonly collect?: () => T;
  /** Push resolved, validated section content into the feature. */
  readonly apply?: (value: T) => void;
  /** Full dotted paths whose content is exempt from the secret guard (for example `viewer.keymap`, whose `key` fields are key names). */
  readonly secretAllowPaths?: readonly string[];
  /** Optional JSON Schema of the section, for documentation and external tools. The core does not interpret it. */
  readonly schema?: Readonly<Record<string, unknown>>;
}

export interface SectionRegistry {
  /** Idempotent for the same object; throws for a second, different section with the same name. */
  register(section: ConfigSection<any>): void;
  get(name: string): ConfigSection<any> | undefined;
  sections(): readonly ConfigSection<any>[];
  /** Live settings of every section that has `collect`, keyed by section name. */
  /** Secret-guard exemptions declared by all sections. */
  secretAllowPaths(): string[];
  collect(): Record<string, unknown>;
  /** Apply every section present in a resolved config that has `apply`. A throwing apply becomes an error issue. */
  apply(config: Record<string, unknown>): ConfigIssue[];
}

export const RESERVED_KEYS: readonly string[] = ['schema', 'meta', 'extends', 'versions'];

export function createRegistry(): SectionRegistry {
  const map = new Map<string, ConfigSection<any>>();
  return {
    register(section) {
      if (RESERVED_KEYS.includes(section.name)) throw new Error(`Section name "${section.name}" is reserved.`);
      if (!Number.isInteger(section.version) || section.version < 1) throw new Error(`Section "${section.name}": version must be a whole number of 1 or more.`);
      const have = map.get(section.name);
      if (have && have !== section) throw new Error(`Section "${section.name}" is already registered.`);
      map.set(section.name, section);
    },
    get: (name) => map.get(name),
    sections: () => [...map.values()],
    secretAllowPaths: () => [...map.values()].flatMap((s) => s.secretAllowPaths ?? []),
    collect() {
      const out: Record<string, unknown> = {};
      for (const s of map.values()) {
        if (!s.collect) continue;
        const v = s.collect();
        if (!s.optional || JSON.stringify(v) !== JSON.stringify(s.defaults())) out[s.name] = v;
      }
      return out;
    },
    apply(config) {
      const issues: ConfigIssue[] = [];
      for (const s of map.values()) {
        if (!s.apply || !Object.prototype.hasOwnProperty.call(config, s.name)) continue;
        try { s.apply(config[s.name]); } catch (e) { issues.push({ severity: 'error', path: s.name, message: e instanceof Error ? e.message : 'could not apply' }); }
      }
      return issues;
    },
  };
}

/** The registry the viewer uses. Adapter files register into it on import. Tests make their own with `createRegistry`. */
export const configRegistry: SectionRegistry = createRegistry();

/** Helper for adapters: errors for keys not in `allowed`, with a did-you-mean hint. */
export function unknownKeyIssues(value: Record<string, unknown>, allowed: readonly string[], path: string): ConfigIssue[] {
  const out: ConfigIssue[] = [];
  for (const k of Object.keys(value)) {
    if (allowed.includes(k)) continue;
    const near = allowed.map((a) => [a, distance(k.toLowerCase(), a.toLowerCase())] as const).sort((a, b) => a[1] - b[1])[0];
    const hint = near && near[1] <= Math.max(1, Math.floor(k.length / 3)) ? `, did you mean ${near[0]}?` : '';
    out.push({ severity: 'error', path: `${path}.${k}`, message: `unknown key${hint}` });
  }
  return out;
}

function distance(a: string, b: string): number {
  let prev = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const cur = [i];
    for (let j = 1; j <= b.length; j++) cur[j] = Math.min((prev[j] ?? 0) + 1, (cur[j - 1] ?? 0) + 1, (prev[j - 1] ?? 0) + (a[i - 1] === b[j - 1] ? 0 : 1));
    prev = cur;
  }
  return prev[b.length] ?? 0;
}

export const isPlainObject = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v);
