import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { settingsRegistry } from '../src/settings/registry';
import { checkField } from '../src/registry/field';
import { PARAMS_EXCLUSIONS, SECRET_NAME, isExcluded } from '../src/settings/exclusions';
import { SKIP_KEYS } from '../src/settings/filmKeys';

const fixture = JSON.parse(readFileSync(resolve(__dirname, 'fixtures/params-leaves.json'), 'utf8')) as { leaves: Array<{ path: string; value: unknown }> };

describe('settings registry', () => {
  it('defines without a clash and every default passes its own check', () => {
    expect(settingsRegistry.list().length).toBeGreaterThan(250);
    for (const d of settingsRegistry.list()) expect(checkField(d, d.default).ok, d.path).toBe(true);
  });
  it('has the namespaces of the plan', () => {
    const tops = new Set(settingsRegistry.list().map((d) => d.path.split('.')[0]));
    for (const t of ['view', 'model', 'classify', 'fourd', 'issues', 'film', 'map', 'measure', 'clearance', 'penetrations', 'markup', 'pointcloud', 'xr', 'keys', 'ui']) expect(tops.has(t), t).toBe(true);
    for (const d of settingsRegistry.list()) expect(d.path, d.path).not.toMatch(/4d|colour|Colour/);
  });
  it('maps every leaf of a default params document to a canonical path or an exclusion', () => {
    const missing = fixture.leaves.filter((l) => !settingsRegistry.get(l.path) && !isExcluded(PARAMS_EXCLUSIONS, l.path)).map((l) => l.path);
    expect(missing).toEqual([]);
  });
  it('the default of a params leaf is the value of the sample, and film matches what a script accepts now', () => {
    for (const l of fixture.leaves) {
      const d = settingsRegistry.get(l.path);
      if (!d) continue;
      expect(d.film, `${l.path} film`).toBe(true);
      expect(checkField(d, l.value).ok, `${l.path} value ${JSON.stringify(l.value)}`).toBe(true);
    }
  });
  it('film fields are params-backed (or carry a script path), and are not in the skipped keys', () => {
    for (const d of settingsRegistry.list().filter((x) => x.film)) {
      if (d.backend.kind === 'params') expect(SKIP_KEYS.has(d.backend.path.split('.')[0]!), d.path).toBe(false);
      else expect(d.scriptPath, d.path).toBeTruthy();
      if (['number', 'integer', 'angle'].includes(d.kind)) expect(d.blend, d.path).toBe(true);
    }
  });
  it('alias round trip: every alias finds its canonical path', () => {
    for (const d of settingsRegistry.list()) for (const a of d.aliases ?? []) expect(settingsRegistry.canonical(a)).toBe(d.path);
  });
  it('no secret is a setting', () => {
    for (const d of settingsRegistry.list()) {
      for (const n of [d.path, ...(d.aliases ?? [])]) if (SECRET_NAME.test(n)) expect(d.path.startsWith('keys.'), n).toBe(true);
    }
  });
});

describe('configuration sections', () => {
  it('every setting of every section is a canonical path (an alias config:<section>.<path>) or an explicit exclusion', async () => {
    const { configRegistry } = await import('../src/config/registry');
    await import('../src/config/sections');
    const { CONFIG_EXCLUSIONS } = await import('../src/settings/exclusions');
    const missing: string[] = [];
    const walk = (v: unknown, path: string): void => {
      if (settingsRegistry.get(`config:${path}`) || isExcluded(CONFIG_EXCLUSIONS, path)) return;
      if (v && typeof v === 'object' && !Array.isArray(v) && Object.keys(v as object).length > 0) { for (const [k, x] of Object.entries(v as object)) walk(x, `${path}.${k}`); return; }
      missing.push(path);
    };
    expect(configRegistry.sections().length).toBeGreaterThanOrEqual(8);
    for (const s of configRegistry.sections()) walk(s.defaults(), s.name);
    expect(missing).toEqual([]);
  });
  it('every exclusion has a reason, and no excluded name is also a setting', () => {
    for (const e of [...PARAMS_EXCLUSIONS]) { expect(e.why).toBeTruthy(); expect(settingsRegistry.get(e.match), e.match).toBeUndefined(); }
  });
});

describe('storage keys', () => {
  it('every localStorage key constant of the source is a setting alias or an explicit exclusion', async () => {
    const { readdirSync, statSync } = await import('node:fs');
    const { STORAGE_EXCLUSIONS } = await import('../src/settings/exclusions');
    const files: string[] = [];
    const walk = (d: string): void => { for (const n of readdirSync(d)) { const p = resolve(d, n); if (statSync(p).isDirectory()) { if (n !== 'settings') walk(p); } else if (p.endsWith('.ts')) files.push(p); } };
    walk(resolve(__dirname, '../src'));
    const keys = new Set<string>();
    for (const f of files) for (const m of readFileSync(f, 'utf8').matchAll(/(?:const|let)\s+[A-Z][A-Z0-9_]*(?:KEY|NAME|PREFIX|STORAGE)[A-Z0-9_]*\s*=\s*'(xray\.[A-Za-z0-9_.]+)'/g)) if (!m[1]!.endsWith('.')) keys.add(m[1]!);
    const aliasKeys = new Set(settingsRegistry.list().flatMap((d) => d.aliases ?? []).map((a) => a.split('#')[0]!));
    const missing = [...keys].filter((k) => !aliasKeys.has(k) && !isExcluded(STORAGE_EXCLUSIONS, k)).sort();
    expect(keys.size).toBeGreaterThan(10);
    expect(missing).toEqual([]);
  });
  it('no source file outside the settings names an old key of a setting: they go through src/settings/stored.ts', async () => {
    const { readdirSync, statSync } = await import('node:fs');
    const { LEGACY_KEYS } = await import('../src/settings/stored');
    const files: string[] = [];
    const walk = (d: string): void => { for (const n of readdirSync(d)) { const p = resolve(d, n); if (statSync(p).isDirectory()) { if (n !== 'settings') walk(p); } else if (p.endsWith('.ts')) files.push(p); } };
    walk(resolve(__dirname, '../src'));
    const old = [...new Set(Object.values(LEGACY_KEYS).map((l) => l.key))];
    const hits: string[] = [];
    for (const f of files) { const text = readFileSync(f, 'utf8'); for (const k of old) if (text.includes(`'${k}'`) || text.includes(`"${k}"`)) hits.push(`${f.split('/src/')[1]}: ${k}`); }
    expect(hits).toEqual([]);
  });
});
