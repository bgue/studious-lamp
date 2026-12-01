// xray-classify apply, inspect and stats on FZK-Haus: decisions applied to a package and to the IFC (golden output, read back), stale
// elements after a change of the IFC, merge and conflicts, exit codes, hashes, and privacy. Plain Node, no browser.
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';
import { modelIfc } from './ifcsave-helpers';
// @ts-expect-error plain .mjs without types
import { ensureBundle, run } from '../tools/xray-classify.mjs';

vi.setConfig({ testTimeout: 240000 });
const FZK = modelIfc('AC20-FZK-Haus.ifc');
const GOLDEN = fileURLToPath(new URL('./fixtures/xray-classify-fzk-applied.xrc.json', import.meta.url));
const dir = mkdtempSync(join(tmpdir(), 'xray-classify-apply-'));
const p = (n: string): string => join(dir, n);
afterAll(() => rmSync(dir, { recursive: true, force: true }));

async function cli(argv: string[], env: Record<string, string> = {}): Promise<{ code: number; out: string; err: string }> {
  let out = '';
  let err = '';
  const code = (await run(argv, { out: (s: string) => (out += s + '\n'), err: (s: string) => (err += s + '\n') }, { ...process.env, ...env })) as number;
  return { code, out, err };
}
const fileUrl = (path: string): string => `file://${path}`;
const latin1 = (f: string): string => new TextDecoder('latin1').decode(readFileSync(f));
const text = (f: string): string => readFileSync(f, 'utf8');
const json = (f: string): any => JSON.parse(text(f));
// The release number is in the tool string, and through the package hash also in the decisions file's hash: mask both.
const stable = (t: string): string => t.replace(/"tool": "xray-classify \d+"/, '"tool": "xray-classify N"');
const maskPrior = (t: string): string => t.replace(/("file": "d1\.xrd\.json",\s*"sha256": ")[0-9a-f]{64}"/, '$1<sha256>"');
const T0 = '2026-12-01T09:00:00Z';
const REVIEWER = 'Rita Reviewer';
const KEY = 'xk-super-secret-value-0123456789';

let lib: any;
let sigs: Map<string, unknown>;
let pkg: any;
let decisions: any[];

/** The signatures of the elements of an IFC, read the way the CLI reads them. */
async function sigsOf(path: string, name: string): Promise<Map<string, unknown>> {
  const { convertIfcFiles } = await import(fileUrl(fileURLToPath(new URL('../tools/pack/convert.mjs', import.meta.url))));
  const res = await convertIfcFiles([{ name, bytes: new Uint8Array(readFileSync(path)) }]);
  const sc = res.sidecar;
  const elements = sc.elements.map((r: any, i: number) => lib.normaliseRecord(r, i));
  const c = new lib.SignatureContext({ elements, storeys: sc.storeys ?? [], relations: lib.normaliseRelations(sc.relations), originShift: sc.originShift ?? [0, 0, 0] });
  return new Map(elements.map((e: any) => [lib.elementSigKey(name, e.globalId), c.of(e)]));
}
const d = (o: Record<string, unknown>) => ({ at: T0, file: 'AC20-FZK-Haus.ifc', code: null, fields: {}, scope: 'element', note: null, ...o });
const writeXrd = (name: string, decs: any[], o: Record<string, unknown> = {}): string => {
  const f = lib.buildXrd({ package: { sha256: pkgHash, models: [{ file: 'AC20-FZK-Haus.ifc', sha256: pkg.models[0].sha256 }] }, started: T0, tool: 'test', decisions: decs, ...o });
  writeFileSync(p(name), lib.serializeXrd(f));
  return p(name);
};
let pkgHash = '';
let tradeEl: any;
let v2 = '';
let beam: any;

beforeAll(async () => {
  lib = await import(fileUrl(await ensureBundle() as string));
  expect((await cli(['run', FZK, '--created', 'none', '--quiet', '-o', p('a.xrc.json')])).code).toBe(0);
  pkg = json(p('a.xrc.json'));
  const { createHash } = await import('node:crypto');
  pkgHash = createHash('sha256').update(text(p('a.xrc.json'))).digest('hex');
  sigs = await sigsOf(FZK, 'AC20-FZK-Haus.ifc');
  const sig = (gid: string) => sigs.get(lib.elementSigKey('AC20-FZK-Haus.ifc', gid));
  tradeEl = pkg.elements.find((e: any) => e.facets.Trade?.needsReview && e.facets.Trade.code !== 'MASON');
  beam = pkg.elements.find((e: any) => e.globalId !== tradeEl.globalId && e.facets.Trade?.needsReview);
  const accept = pkg.elements.find((e: any) => e.globalId !== tradeEl.globalId && e.globalId !== beam.globalId && e.facets.Orientation);
  const multi = pkg.signatures.find((s: any) => s.elements > 1);
  const rep = pkg.elements.find((e: any) => e.signature === multi.id);
  decisions = [
    d({ globalId: tradeEl.globalId, facet: 'Trade', action: 'change', code: 'MASON', note: 'brick', sig: sig(tradeEl.globalId) }),
    d({ globalId: accept.globalId, facet: 'Orientation', action: 'accept', code: accept.facets.Orientation.code, sig: sig(accept.globalId) }),
    d({ globalId: beam.globalId, facet: 'Trade', action: 'unsure', sig: sig(beam.globalId) }),
    d({ globalId: rep.globalId, facet: 'Discipline', action: 'accept', code: rep.facets.Discipline.code, scope: 'signature', signature: multi.id, sig: sig(rep.globalId) }),
  ];
});

describe('xray-classify apply on FZK-Haus', () => {
  it('applies decisions to the package (golden output) and reports the counts', async () => {
    const x = writeXrd('d1.xrd.json', decisions, { reviewer: REVIEWER, includeReviewer: true });
    const r = await cli(['apply', x, '--to', p('a.xrc.json'), '--model', FZK, '-o', p('b.xrc.json'), '--quiet']);
    expect(r.code).toBe(0);
    const s = JSON.parse(r.out);
    expect(s).toMatchObject({ schema: 'xray-classify-apply/1', decisions: 4, applied: 4, stale: 0, unknown: 0, conflicts: 0, flagged: 1 });
    expect(s.values).toBeGreaterThan(4);
    const got = stable(text(p('b.xrc.json')));
    if (process.env['UPDATE_GOLDEN'] === '1' || !existsSync(GOLDEN)) writeFileSync(GOLDEN, maskPrior(got));
    expect(maskPrior(got)).toBe(readFileSync(GOLDEN, 'utf8'));
    const b = JSON.parse(got);
    const el = b.elements.find((e: any) => e.globalId === tradeEl.globalId);
    expect(el.facets.Trade).toMatchObject({ code: 'MASON', source: 'manual', confidence: 1, needsReview: false });
    expect(b.elements.find((e: any) => e.globalId === beam.globalId).facets.Trade).toMatchObject({ needsReview: true, flag: 'unsure' });
    expect(b.prior).toEqual([{ file: 'd1.xrd.json', sha256: expect.stringMatching(/^[0-9a-f]{64}$/) }]);
    expect(b.stats.needsReview).toBeLessThanOrEqual(pkg.stats.needsReview);
    // the input package is untouched, and a second apply gives the same bytes
    expect(text(p('a.xrc.json'))).toBe(JSON.stringify(pkg, null, 1) + '\n');
    await cli(['apply', x, '--to', p('a.xrc.json'), '--model', FZK, '-o', p('b2.xrc.json'), '--quiet']);
    expect(text(p('b2.xrc.json'))).toBe(text(p('b.xrc.json')));
  });

  it('writes the IFC with the decided values, which read back', async () => {
    const x = p('d1.xrd.json');
    const r = await cli(['apply', x, '--to', p('a.xrc.json'), '--model', FZK, '--write-ifc', p('out.ifc'), '--quiet']);
    expect(r.code).toBe(0);
    const ifc = latin1(p('out.ifc'));
    expect(ifc).toContain("'XR_Trade'");
    expect(ifc).toContain("'MASON'");
    expect(ifc).toContain("'manual'");
    const original = readFileSync(FZK);
    expect(readFileSync(p('out.ifc')).length).toBeGreaterThan(original.length);
    const { convertIfcFiles } = await import(fileUrl(fileURLToPath(new URL('../tools/pack/convert.mjs', import.meta.url))));
    const res = await convertIfcFiles([{ name: 'out.ifc', bytes: new Uint8Array(readFileSync(p('out.ifc'))) }]);
    const e = res.sidecar.elements.find((x: any) => x.globalId === tradeEl.globalId);
    expect(e.props['XR_Trade.Code']).toBe('MASON');
    expect(e.props['XR_Trade.Source']).toBe('manual');
    expect(e.props['XR_Trade.NeedsReview']).toBe(false);
    const u = res.sidecar.elements.find((x: any) => x.globalId === beam.globalId);
    expect(u.props['XR_Trade.NeedsReview']).toBe(true);
    // the input is never overwritten
    expect(readFileSync(FZK).length).toBe(original.length);
    expect(readFileSync(FZK).every((b, i) => b === original[i])).toBe(true);
    expect((await cli(['apply', x, '--model', FZK, '--write-ifc', FZK, '--quiet'])).code).toBe(1);
  });

  it('finds the elements that changed in the IFC as stale, and refuses another file unless forced', async () => {
    const src = latin1(FZK);
    expect(src).toContain("'Unterzug-1'");
    v2 = join(mkdtempSync(join(dir, 'v2-')), 'AC20-FZK-Haus.ifc');
    writeFileSync(v2, Uint8Array.from(src.replace("'Unterzug-1'", "'Unterzug-X'"), (c) => c.charCodeAt(0)));
    const target = pkg.elements.find((e: any) => e.facets.Discipline && e.facets.Trade && sigs.get(lib.elementSigKey('AC20-FZK-Haus.ifc', e.globalId)));
    const beamEl = (await (async () => {
      const m = /IFCBEAM\('([^']*)',#\d+,'Unterzug-1'/.exec(src)!;
      return m[1];
    })()) as string;
    const gid = pkg.elements.find((e: any) => e.globalId === beamEl)?.globalId ?? target.globalId;
    const sig = sigs.get(lib.elementSigKey('AC20-FZK-Haus.ifc', gid));
    const x = writeXrd('d-stale.xrd.json', [
      d({ globalId: gid, facet: 'Trade', action: 'change', code: 'MASON', sig }),
      ...decisions.slice(0, 2),
    ]);
    const bad = await cli(['apply', x, '--to', p('a.xrc.json'), '--model', v2, '--quiet']);
    expect(bad.code).toBe(1);
    expect(bad.err).toMatch(/differs from the file/);
    expect(bad.err).toMatch(/--force/);
    const r = await cli(['apply', x, '--to', p('a.xrc.json'), '--model', v2, '--force', '--quiet', '-o', p('stale.xrc.json')]);
    expect(r.code).toBe(0);
    const s = JSON.parse(r.out);
    expect(s).toMatchObject({ decisions: 3, applied: 2, stale: 1, unknown: 0 });
    expect(s.staleItems[0]).toMatchObject({ globalId: gid, facet: 'Trade' });
    expect(s.staleItems[0].reason).toMatch(/attributes/);
    expect(r.err).toMatch(/warning \(--force\)/);
    const same = await cli(['apply', x, '--to', p('a.xrc.json'), '--model', FZK, '--quiet']);
    expect(JSON.parse(same.out)).toMatchObject({ applied: 3, stale: 0 });
  });

  it('applies the decided values alone when there is no package, and counts what it cannot place', async () => {
    const r = await cli(['apply', p('d1.xrd.json'), '--model', FZK, '--write-ifc', p('alone.ifc'), '--quiet']);
    expect(r.code).toBe(0);
    expect(JSON.parse(r.out)).toMatchObject({ decisions: 4, applied: 2, unknown: 2, stale: 0 });
    expect(latin1(p('alone.ifc'))).toContain("'XR_Trade'");
  });

  it('lists conflicts between decisions files and leaves them undecided, unless a file is preferred', async () => {
    const other = writeXrd('d2.xrd.json', [d({ globalId: tradeEl.globalId, facet: 'Trade', action: 'change', code: 'ROOF', at: '2026-12-01T10:00:00Z', sig: decisions[0].sig }), decisions[1]]);
    const r = await cli(['apply', p('d1.xrd.json'), other, '--to', p('a.xrc.json'), '--model', FZK, '--quiet', '-o', p('c.xrc.json')]);
    expect(r.code).toBe(0);
    const s = JSON.parse(r.out);
    expect(s.conflicts).toBe(1);
    expect(s.conflictItems).toEqual([{ file: 'AC20-FZK-Haus.ifc', globalId: tradeEl.globalId, facet: 'Trade', scope: 'element' }]);
    expect(json(p('c.xrc.json')).elements.find((e: any) => e.globalId === tradeEl.globalId).facets.Trade.source).not.toBe('manual');
    expect(r.err).toMatch(/conflict:/);
    const pref = await cli(['apply', p('d1.xrd.json'), other, '--prefer', other, '--to', p('a.xrc.json'), '--model', FZK, '--quiet', '-o', p('c2.xrc.json')]);
    expect(JSON.parse(pref.out).conflicts).toBe(0);
    expect(json(p('c2.xrc.json')).elements.find((e: any) => e.globalId === tradeEl.globalId).facets.Trade.code).toBe('ROOF');
    expect((await cli(['apply', p('d1.xrd.json'), other, '--prefer', p('nope.xrd.json'), '--quiet'])).code).toBe(1);
  });

  it('exits 1 for bad input and for a decisions file made on another package', async () => {
    writeFileSync(p('bad.xrd.json'), '{"schema":"other/1"}');
    writeFileSync(p('notjson.xrd.json'), 'nope');
    for (const argv of [
      ['apply'], ['apply', p('missing.xrd.json')], ['apply', p('bad.xrd.json')], ['apply', p('notjson.xrd.json')],
      ['apply', p('d1.xrd.json'), '--to', p('missing.xrc.json')], ['apply', p('d1.xrd.json'), '--to', p('d1.xrd.json')],
      ['apply', p('d1.xrd.json'), '--write-ifc', p('x.ifc')], ['apply', p('d1.xrd.json'), '--bogus'], ['apply', p('d1.xrd.json'), '--to', p('a.xrc.json'), '-o', p('a.xrc.json')],
      ['inspect'], ['inspect', p('missing.xrc.json')], ['stats', p('a.xrc.json')], ['review'], ['review', p('missing.xrc.json')],
    ]) {
      const r = await cli([...argv, '--quiet']);
      expect(r.code, argv.join(' ')).toBe(1);
      expect(r.err).toMatch(/^xray-classify: /);
    }
    const wrong = writeXrd('wrong.xrd.json', decisions, { package: { sha256: '0'.repeat(64), models: [{ file: 'AC20-FZK-Haus.ifc', sha256: pkg.models[0].sha256 }] } });
    const refused = await cli(['apply', wrong, '--to', p('a.xrc.json'), '--quiet']);
    expect(refused.code).toBe(1);
    expect(refused.err).toMatch(/another package/);
    expect((await cli(['apply', wrong, '--to', p('a.xrc.json'), '--force', '--quiet'])).code).toBe(0);
    const help = await cli(['apply', '--help']);
    expect(help.code).toBe(0);
    expect(help.out).toMatch(/--write-ifc/);
  });

  it('keeps reviewer names, keys and tokens out of every output', async () => {
    expect(text(p('d1.xrd.json'))).toContain(REVIEWER);
    const r = await cli(['apply', p('d1.xrd.json'), '--to', p('a.xrc.json'), '--model', FZK, '-o', p('priv.xrc.json'), '--write-ifc', p('priv.ifc')], { XRAY_JEV_KEY: KEY, XRAY_D3_KEY: KEY });
    expect(r.code).toBe(0);
    for (const s of [r.out, r.err, text(p('priv.xrc.json')), latin1(p('priv.ifc')), text(p('b.xrc.json'))]) {
      expect(s).not.toContain(REVIEWER);
      expect(s).not.toContain('Rita');
      expect(s).not.toContain(KEY);
    }
    expect(text(p('priv.xrc.json'))).not.toMatch(/reviewer|apiKey|token/i);
    expect(lib.findSecrets(json(p('priv.xrc.json')))).toEqual([]);
  });
});

describe('xray-classify inspect and stats', () => {
  it('summarises a package: counts by facet and code, needs-review share, sources, provider, model hash', async () => {
    const r = await cli(['inspect', p('a.xrc.json')]);
    expect(r.code).toBe(0);
    const s = JSON.parse(r.out);
    expect(s).toMatchObject({ schema: 'xray-classify-inspect/1', elements: 82, needsReview: pkg.stats.needsReview, provider: { kind: 'rules' } });
    expect(s.package.sha256).toBe(pkgHash);
    expect(s.models[0]).toMatchObject({ file: 'AC20-FZK-Haus.ifc', sha256: pkg.models[0].sha256 });
    expect(s.facets.Discipline.elements).toBe(82);
    expect(Object.values(s.facets.Discipline.codes).reduce((a: number, b: any) => a + b, 0)).toBe(82);
    expect(s.needsReviewShare).toBeCloseTo(pkg.stats.needsReview / 82, 2);
    expect(Object.keys(s.sources)).toContain('rules');
    const after = JSON.parse((await cli(['inspect', p('b.xrc.json')])).out);
    expect(after.sources.manual).toBeGreaterThan(0);
    expect(after.flagged).toBe(1);
    expect(after.prior).toHaveLength(1);
  });

  it('scores the Discipline of a package against a truth file, alternatives included', async () => {
    const full = pkg.elements.filter((e: any) => e.facets.Discipline.fields.SubDiscipline && e.facets.Discipline.fields.MasterFormatDivision);
    const entry = (e: any) => ({ discipline: e.facets.Discipline.code, subDiscipline: e.facets.Discipline.fields.SubDiscipline, division: e.facets.Discipline.fields.MasterFormatDivision });
    const [a, b] = full;
    const c = full.find((e: any) => e.facets.Discipline.code !== a.facets.Discipline.code)!;
    // the truth for c is the entry of an element of another discipline
    const wrong = entry(a);
    writeFileSync(p('truth.json'), JSON.stringify({ format: 'xray-truth/1', elements: { [a.globalId]: entry(a), [b.globalId]: entry(b), [c.globalId]: wrong, GONE: entry(a) } }));
    const r = await cli(['stats', p('a.xrc.json'), '--truth', p('truth.json')]);
    expect(r.err).toBe('');
    expect(r.code).toBe(0);
    const s = JSON.parse(r.out);
    expect(s).toMatchObject({ schema: 'xray-classify-stats/1', truthEntries: 4, matched: 3, withoutElement: 1 });
    expect(s.discipline).toEqual({ right: 2, of: 3, accuracy: 0.667 });
    // an alternative makes the third right
    writeFileSync(p('truth2.json'), JSON.stringify({ format: 'xray-truth/1', elements: { [c.globalId]: { ...wrong, alt: { discipline: [c.facets.Discipline.code] } } } }));
    expect(JSON.parse((await cli(['stats', p('a.xrc.json'), '--truth', p('truth2.json')])).out).discipline).toEqual({ right: 1, of: 1, accuracy: 1 });
    writeFileSync(p('truth-bad.json'), JSON.stringify({ format: 'xray-truth/1', elements: { x: { discipline: 'ZZZ' } } }));
    expect((await cli(['stats', p('a.xrc.json'), '--truth', p('truth-bad.json')])).code).toBe(1);
  });
});
