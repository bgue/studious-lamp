// xray-classify run on FZK-Haus, rules only: the review package against a golden file, the classification against the headless
// classify golden, determinism (two runs, byte for byte), configuration, exit codes and privacy. Plain Node, no browser.
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { afterAll, describe, expect, it, vi } from 'vitest';
import { modelIfc } from './ifcsave-helpers';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray-classify.mjs';

vi.setConfig({ testTimeout: 240000 });
const FZK = modelIfc('AC20-FZK-Haus.ifc');
const GOLDEN = fileURLToPath(new URL('./fixtures/xray-classify-fzk-rules.xrc.json', import.meta.url));
const CLASSIFY_GOLDEN = fileURLToPath(new URL('./fixtures/classify-fzk-rules-golden.json', import.meta.url));
const dir = mkdtempSync(join(tmpdir(), 'xray-classify-'));
const p = (n: string): string => join(dir, n);
afterAll(() => rmSync(dir, { recursive: true, force: true }));

async function cli(argv: string[], env: Record<string, string> = {}): Promise<{ code: number; out: string; err: string }> {
  let out = '';
  let err = '';
  const code = (await run(argv, { out: (s: string) => (out += s + '\n'), err: (s: string) => (err += s + '\n') }, { ...process.env, ...env })) as number;
  return { code, out, err };
}
const text = (f: string): string => readFileSync(f, 'utf8');
const json = (f: string): any => JSON.parse(text(f));
/** The release number in `tool` moves with every release; everything else is fixed. */
const stable = (t: string): string => t.replace(/"tool": "xray-classify \d+"/, '"tool": "xray-classify N"');
const base = ['run', FZK, '--created', 'none', '--quiet'];

describe('xray-classify run, rules only, on FZK-Haus', () => {
  it('writes the review package that matches the golden file', async () => {
    const r = await cli([...base, '-o', p('a.xrc.json')]);
    expect(r.code).toBe(0);
    const got = stable(text(p('a.xrc.json')));
    if (process.env['UPDATE_GOLDEN'] === '1' || !existsSync(GOLDEN)) writeFileSync(GOLDEN, got);
    expect(got).toBe(readFileSync(GOLDEN, 'utf8'));
    const pkg = JSON.parse(got);
    expect(pkg.schema).toBe('xray-classify-results/1');
    expect(pkg.models[0]).toMatchObject({ file: 'AC20-FZK-Haus.ifc', ifcSchema: 'IFC4', elements: 82 });
    expect(pkg.provider).toEqual({ kind: 'rules', model: null, calibration: 'auto' });
    expect(pkg.identity).toEqual({ resolution: 10 });
    expect(pkg.config.hash).toMatch(/^[0-9a-f]{64}$/);
    expect(pkg.stats.calls).toBe(0);
    expect(pkg.created).toBeUndefined();
    const summary = JSON.parse(r.out);
    expect(summary).toMatchObject({ schema: 'xray-classify-run/1', elements: 82, calls: 0, identityResolution: 10 });
  });

  it('classifies the same as the headless classify golden (the browser path)', () => {
    const pkg = json(p('a.xrc.json'));
    const golden = JSON.parse(readFileSync(CLASSIFY_GOLDEN, 'utf8')) as { elements: Array<Record<string, any>> };
    expect(pkg.elements.length).toBe(golden.elements.length);
    const by = new Map(pkg.elements.map((e: any) => [e.globalId, e]));
    for (const g of golden.elements) {
      const d = (by.get(g.id) as any)?.facets.Discipline;
      expect(d, g.id).toBeTruthy();
      expect({ code: d.code, source: d.source, confidence: d.confidence, needsReview: d.needsReview, sub: d.fields.SubDiscipline ?? null, mf: d.fields.MasterFormatDivision ?? null })
        .toEqual({ code: g.discipline, source: g.source, confidence: g.confidence, needsReview: g.needsReview, sub: g.subDiscipline, mf: g.masterformat });
    }
  });

  it('gives byte-identical packages on two runs, also with a fixed timestamp', async () => {
    await cli([...base, '-o', p('b.xrc.json')]);
    expect(text(p('b.xrc.json'))).toBe(text(p('a.xrc.json')));
    const stamp = ['run', FZK, '--created', '2026-12-01T09:00:00Z', '--quiet'];
    await cli([...stamp, '-o', p('c1.xrc.json')]);
    await cli([...stamp, '-o', p('c2.xrc.json')]);
    expect(text(p('c1.xrc.json'))).toBe(text(p('c2.xrc.json')));
    expect(json(p('c1.xrc.json')).created).toBe('2026-12-01T09:00:00Z');
    // without a fixed time only `created` and `stats.seconds` differ
    await cli(['run', FZK, '--quiet', '-o', p('d1.xrc.json')]);
    await cli(['run', FZK, '--quiet', '-o', p('d2.xrc.json')]);
    const strip = (f: string): string => { const o = json(f); expect(typeof o.created).toBe('string'); delete o.created; delete o.stats.seconds; return JSON.stringify(o); };
    expect(strip(p('d1.xrc.json'))).toBe(strip(p('d2.xrc.json')));
    expect(strip(p('d1.xrc.json'))).toBe(JSON.stringify((() => { const o = json(p('a.xrc.json')); return o; })()));
  });

  it('writes a gzipped package that reads back to the same text', async () => {
    await cli([...base, '-o', p('g.xrc.json.gz')]);
    const { gunzipSync } = (await import('node:zlib')) as unknown as { gunzipSync(b: Uint8Array): { toString(enc: string): string } };
    expect(gunzipSync(readFileSync(p('g.xrc.json.gz'))).toString('utf8')).toBe(text(p('a.xrc.json')));
  });

  it('lists a facet subset and the needs-review scope', async () => {
    await cli([...base, '--facets', 'trade,orientation', '-o', p('f.xrc.json')]);
    const f = json(p('f.xrc.json'));
    expect(f.facets).toEqual(['Discipline', 'Trade', 'Orientation']);
    await cli([...base, '--scope', 'needs-review', '-o', p('n.xrc.json')]);
    const n = json(p('n.xrc.json'));
    expect(n.elements.length).toBeGreaterThan(0);
    expect(n.elements.length).toBeLessThan(82);
    for (const e of n.elements) expect(Object.values(e.facets).some((v: any) => v.needsReview)).toBe(true);
  });
});

describe('configuration and exit codes', () => {
  it('records the config hash and identity.resolution from a YAML file, through the config core', async () => {
    writeFileSync(p('c.yaml'), 'schema: xray-config/2\nidentity:\n  resolution: 25\n');
    const r = await cli([...base, '--config', p('c.yaml'), '--facets', 'trade', '-o', p('y.xrc.json')]);
    expect(r.code).toBe(0);
    const y = json(p('y.xrc.json'));
    expect(y.identity.resolution).toBe(25);
    expect(y.config.hash).not.toBe(json(p('a.xrc.json')).config.hash);
    writeFileSync(p('c.json'), JSON.stringify({ schema: 'xray-config/2', identity: { resolution: 25 } }));
    await cli([...base, '--config', p('c.json'), '--facets', 'trade', '-o', p('y2.xrc.json')]);
    expect(json(p('y2.xrc.json')).config.hash).toBe(y.config.hash);
  });

  it('exits 1 for bad input', async () => {
    writeFileSync(p('bad.yaml'), 'identity:\n  resolution: 0\n');
    writeFileSync(p('secret.yaml'), 'identity:\n  resolution: 10\nviewer:\n  apiKey: sk-abcdefghijklmnopqrstuv\n');
    writeFileSync(p('notifc.ifc'), 'this is not an IFC file');
    for (const argv of [
      ['run'], ['run', p('missing.ifc')], ['run', p('notifc.ifc'), '-o', p('x.json')], ['run', FZK, '--config', p('bad.yaml'), '-o', p('x.json')],
      ['run', FZK, '--config', p('secret.yaml'), '-o', p('x.json')], ['run', FZK, '--config', p('nope.yaml'), '-o', p('x.json')], ['run', FZK, '--facets', 'nope', '-o', p('x.json')],
      ['run', FZK, '--bogus'], ['run', FZK, '--schema', p('nope.json'), '-o', p('x.json')], ['run', FZK, '-o', FZK], ['run', FZK, '--provider', 'jev', '-o', p('x.json')],
      ['run', FZK, '--prior', p('d.xrd.json'), '-o', p('x.json')], ['nope'],
    ]) {
      const r = await cli([...argv, '--quiet']);
      expect(r.code, argv.join(' ')).toBe(1);
      expect(r.err).toMatch(/^xray-classify: /);
    }
    expect(existsSync(p('x.json'))).toBe(false);
    expect((await cli(['run', FZK, '--config', p('secret.yaml'), '-o', p('x.json')])).err).not.toContain('sk-abcdefghijklmnopqrstuv');
  });

  it('exits 2 for a provider that is not usable under Node, with a clear message', async () => {
    for (const k of ['decision', 'embed', 'd3', 'webllm']) {
      const r = await cli(['run', FZK, '--provider', k, '-o', p('x.json'), '--quiet']);
      expect(r.code).toBe(2);
      expect(r.err).toMatch(new RegExp(`provider ${k}: .* (not available under Node|only in a browser)`));
    }
    expect(existsSync(p('x.json'))).toBe(false);
  });
});

describe('model-backed runs (mock provider) and privacy', () => {
  it('stops at --max-calls with exit 3, resumes from the cache, and gives the same package as one run', async () => {
    const args = ['run', FZK, '--created', 'none', '--quiet', '--provider', 'mock', '--facets', 'discipline,trade'];
    const one = await cli([...args, '-o', p('m1/m.xrc.json')]);
    expect(one.code).toBe(0);
    expect(JSON.parse(one.out).calls).toBeGreaterThan(2);
    const stopped = await cli([...args, '--max-calls', '2', '-o', p('m2/m.xrc.json')]);
    expect(stopped.code).toBe(3);
    expect(stopped.err).toMatch(/--resume/);
    expect(existsSync(p('m2/m.xrc.json'))).toBe(false);
    expect(existsSync(p('m2/AC20-FZK-Haus.xrc-cache.json'))).toBe(true);
    const resumed = await cli([...args, '--resume', '-o', p('m2/m.xrc.json')]);
    expect(resumed.code).toBe(0);
    expect(JSON.parse(resumed.out).calls).toBeLessThan(JSON.parse(one.out).calls);
    const a = json(p('m1/m.xrc.json'));
    const b = json(p('m2/m.xrc.json'));
    // the work done (requests, signatures asked) depends on the cache; the results do not
    for (const x of [a, b]) { delete x.stats.calls; delete x.stats.signatures; }
    expect(b).toEqual(a);
    expect(a.provider).toEqual({ kind: 'mock', model: 'mock-1', calibration: 'auto' });
    expect(a.elements.some((e: any) => e.facets.Discipline.alternatives.length > 0)).toBe(true);
  });

  it('keeps keys and tokens out of the package, the cache, stderr and stdout', async () => {
    const key = 'xk-super-secret-value-0123456789';
    const r = await cli(['run', FZK, '--provider', 'jev', '--endpoint', 'http://127.0.0.1:1/v1', '--facets', 'discipline', '-o', p('j/j.xrc.json')], { XRAY_JEV_KEY: key });
    expect(r.code).toBe(2);
    expect(r.err).toMatch(/provider jev unavailable/);
    for (const s of [r.err, r.out]) expect(s).not.toContain(key);
    expect(existsSync(p('j/j.xrc.json'))).toBe(false);
    const m = await cli(['run', FZK, '--provider', 'mock', '--quiet', '-o', p('k/k.xrc.json')], { XRAY_JEV_KEY: key, XRAY_D3_KEY: key, USER: 'someone-private', LOGNAME: 'someone-private' });
    expect(m.code).toBe(0);
    for (const f of ['k/k.xrc.json', 'k/AC20-FZK-Haus.xrc-cache.json']) {
      const t = text(p(f));
      expect(t).not.toContain(key);
      expect(t).not.toContain('someone-private');
      expect(t).not.toMatch(/reviewer|apiKey|token/i);
    }
    expect((await cli(['run', FZK, '--provider', 'jev', '--endpoint', 'https://user:pw@example.invalid/x', '-o', p('x.json'), '--quiet'])).code).toBe(1);
  });
});
