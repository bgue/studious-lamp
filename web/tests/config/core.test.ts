import { createHash } from 'node:crypto';
import { describe, expect, it } from 'vitest';
import { canonicalConfig, canonicalJson, configHash, createRegistry, parseConfigText, parseYaml, resolveConfig, sha256Hex, stringifyConfig, stringifyYaml, unknownKeyIssues, type ConfigSection } from '../../src/config';

const demo: ConfigSection<{ a: number; list: string[] }> = {
  name: 'demo', version: 2,
  defaults: () => ({ a: 1, list: ['x'] }),
  validate: (v, p) => unknownKeyIssues(v as Record<string, unknown>, ['a', 'list'], p),
  migrations: { 1: (old) => { const o = old as { b?: number }; return { a: o.b ?? 1 }; } },
};
const reg = () => { const r = createRegistry(); r.register(demo); return r; };
const files = (m: Record<string, string>) => async (p: string) => { const t = m[p]; if (t === undefined) throw new Error('missing'); return t; };

describe('sha256 and canonical json', () => {
  it('matches known vectors and node crypto', () => {
    expect(sha256Hex('')).toBe('e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855');
    expect(sha256Hex('abc')).toBe('ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad');
    for (const n of [55, 56, 63, 64, 65, 119, 1000]) { const s = 'é'.repeat(n); expect(sha256Hex(s)).toBe(createHash('sha256').update(s).digest('hex')); }
  });
  it('sorts keys, fixes numbers', () => {
    expect(canonicalJson({ b: 1, a: [1.5, -0, 1e21, { z: null, y: undefined }] })).toBe('{"a":[1.5,0,1e+21,{"z":null}],"b":1}');
    expect(() => canonicalJson({ a: NaN })).toThrow();
  });
  it('golden vectors', () => {
    const cfg = { identity: { resolution: 10 }, classify: { minConfidence: 0.6, facets: { Trade: { on: true } }, seed: 1 }, meta: { name: 'ignored' } };
    expect(canonicalConfig(cfg)).toBe('{"classify":{"facets":{"Trade":{"on":true}},"minConfidence":0.6,"seed":1},"identity":{"resolution":10}}');
    expect(configHash(cfg)).toBe('06ab200c956a3f2c28827bac943b28afdcd2e1818002f6ff00d1a326f5b6a148');
    expect(configHash({ identity: { resolution: 10 } })).toBe('32125368f7cda13081e7e9b2d66359628be32b510132024ef3b273dc57a4c9b5');
    expect(configHash({ identity: { resolution: 10 }, b: { auth: { env: 'X' }, v: 1 } })).toBe(configHash({ b: { v: 1 }, identity: { resolution: 10 } }));
  });
});

describe('yaml', () => {
  const spec = `schema: xray-config/2
meta:
  name: Process plant checks, phase 2   # comment
extends:
  - ../org/base.xray.yaml
classify:
  schema: { ref: ./classification-schema.json, sha256: 9f2c }
  provider: decision
  models:
    decision: { id: Moritz/deberta-v3, revision: 3c1a2b0 }
    jev:      { id: jev-1.13.0, endpoint: https://jev.example.org/v1, auth: { env: XRAY_JEV_KEY } }
  minConfidence: 0.6
  writePset: true
  facets:
    Trade:       { on: true,  reviewBelow: 0.7 }
  batch: { batchSize: 32, learn: { on: true } }
list:
- a
- b: 1
  c: [1, 2]
-   - nested
text: |
  line one
  line two
folded: >-
  a
  b
nothing:
q: "a\\tb: c"
`;
  it('reads the spec example', () => {
    const v = parseYaml(spec) as any;
    expect(v.meta.name).toBe('Process plant checks, phase 2');
    expect(v.classify.models.decision.revision).toBe('3c1a2b0');
    expect(v.classify.models.jev.endpoint).toBe('https://jev.example.org/v1');
    expect(v.classify.batch.learn.on).toBe(true);
    expect(v.list).toEqual(['a', { b: 1, c: [1, 2] }, ['nested']]);
    expect(v.text).toBe('line one\nline two\n');
    expect(v.folded).toBe('a b');
    expect(v.nothing).toBeNull();
    expect(v.q).toBe('a\tb: c');
  });
  it('anchors, merge keys; refuses tags, duplicates, multi docs', () => {
    expect(parseYaml('a: &x {p: 1, q: 2}\nb:\n  <<: *x\n  q: 3\n')).toEqual({ a: { p: 1, q: 2 }, b: { p: 1, q: 3 } });
    expect(() => parseYaml('a: !!str 1')).toThrow(/tags/);
    expect(() => parseYaml('a: 1\na: 2')).toThrow(/duplicate/);
    expect(() => parseYaml('a: 1\n---\nb: 2')).toThrow();
    expect(() => parseYaml('a: .inf')).toThrow();
  });
  it('round-trips and matches the JSON form', () => {
    const v = { a: '123', b: 'true', c: '3c1a2b0', d: '9e10', e: 'x: y', f: '', g: [], h: {}, i: [[1, 2], { k: [1] }], j: 'two words', k: 1.5, 'we ird': null, l: 'line\nbreak' };
    expect(parseYaml(stringifyYaml(v))).toEqual(v);
    expect(parseConfigText(stringifyConfig(v, { format: 'yaml' }), 'x.yaml')).toEqual(v);
    const doc = parseYaml(spec);
    expect(configHash(doc as any)).toBe(configHash(JSON.parse(JSON.stringify(doc))));
  });
});

describe('resolver', () => {
  it('layers defaults, files, overrides with origins; null falls back to default', async () => {
    const r = await resolveConfig({
      registry: reg(),
      files: [{ name: 'main.yaml', text: 'extends: [base.yaml]\ndemo:\n  a: 5\n' }],
      reader: files({ 'base.yaml': 'demo:\n  a: 2\n  list: [p, q]\nother: { v: 1 }\n' }),
      overrides: { demo: { list: null } },
    });
    expect(r.ok).toBe(true);
    expect((r.config.demo as any)).toEqual({ a: 5, list: ['x'] });
    expect(r.origins['demo.a']).toBe('file:main.yaml');
    expect(r.origins['demo.list']).toBe('default');
    expect(r.origins['other.v']).toBe('file:base.yaml');
    expect(r.issues.map((i) => i.path)).toContain('other');
    const r2 = await resolveConfig({ registry: reg(), files: [{ name: 'm.json', text: '{"demo":{"a":2}}' }], overrides: { demo: { a: 9 } } });
    expect(r2.origins['demo.a']).toBe('override');
  });
  it('refs, pins, cycles, nested extends paths', async () => {
    const body = '{"x":1}';
    const reader = files({ 'dir/p.json': body, 'dir/a.yaml': 'extends: [b.yaml]', 'dir/b.yaml': 'extends: [a.yaml]' });
    const ok = await resolveConfig({ registry: reg(), files: [{ name: 'dir/m.yaml', text: `z: { ref: ./p.json, sha256: ${sha256Hex(body)} }` }], reader });
    expect(ok.config.z).toEqual({ x: 1 });
    const bad = await resolveConfig({ registry: reg(), files: [{ name: 'dir/m.yaml', text: 'z: { ref: ./p.json, sha256: 00 }' }], reader });
    expect(bad.ok).toBe(false);
    const cyc = await resolveConfig({ registry: reg(), files: [{ name: 'dir/a.yaml', text: 'extends: [b.yaml]' }], reader });
    expect(cyc.issues.some((i) => /cycle/.test(i.message))).toBe(true);
  });
  it('same hash for JSON and YAML and key order', async () => {
    const a = await resolveConfig({ registry: reg(), files: [{ name: 'a.yaml', text: 'demo: { list: [1], a: 3 }\n' }] });
    const b = await resolveConfig({ registry: reg(), files: [{ name: 'b.json', text: '{"demo":{"a":3,"list":[1]}}' }] });
    expect(a.hash).toBe(b.hash);
    expect(a.hash).toMatch(/^[0-9a-f]{64}$/);
  });
  it('migrates, reports unknown keys with a hint, refuses newer', async () => {
    const m = await resolveConfig({ registry: reg(), files: [{ name: 'm.json', text: '{"versions":{"demo":1},"demo":{"b":7}}' }] });
    expect((m.config.demo as any).a).toBe(7);
    const u = await resolveConfig({ registry: reg(), files: [{ name: 'm.json', text: '{"demo":{"lst":[]}}' }] });
    expect(u.issues.find((i) => i.path === 'demo.lst')?.message).toMatch(/did you mean list/);
    const n = await resolveConfig({ registry: reg(), files: [{ name: 'm.json', text: '{"versions":{"demo":9},"demo":{}}' }] });
    expect(n.ok).toBe(false);
  });
  it('reads xray-config/1 as viewer sections', async () => {
    const r = await resolveConfig({ registry: reg(), files: [{ name: 'xray.config.json', text: '{"schema":"xray-config/1","classStyles":{"Steel":{"alphaMax":0.8}}}' }] });
    expect((r.config.viewer as any).classStyles.Steel.alphaMax).toBe(0.8);
  });
});
