// Acceptance B2/B4/B7 (IFC2X3 export and byte-identical re-export), G1 to G3 (scale and slicing).
import { beforeAll, describe, expect, it, vi } from 'vitest';
import type { IfcAPI } from 'web-ifc';
import { defaultSchema } from '../../src/classify/schema';
import { buildExport } from '../../src/identity/export';
import { computeIdentities } from '../../src/identity/compute';
import { buildManifest } from '../../src/identity/manifest';
import { applyReturn } from '../../src/identity/mapping';
import { parseMappingCsv } from '../../src/identity/returned';
import { measureAll } from '../../src/identity/measure';
import { assignIdentities } from '../../src/identity/assign';
import type { IdentityInput } from '../../src/identity/assign';
import { buildMergedData } from '../../src/model/ifcBuild';
import { createIfcApi, extractIfc } from '../../src/model/ifcRaw';
import { makeSource } from '../../src/ifcsave/source';
import { scanStep } from '../../src/ifcsave/stepScan';
import { rangesOfPairs } from '../../src/revision/geomSig';
import { blobOf, fileBytes, fxIfc, latin1, modelIfc, wasmPath } from '../ifcsave-helpers';
import { box, build } from './helpers';

vi.setConfig({ testTimeout: 180000 });
let api: IfcAPI;
beforeAll(async () => { api = await createIfcApi({ url: wasmPath }); }, 60000);

async function exportOf(path: string, name: string, now: string): Promise<{ text: string; max: number; n: number; schema: string; manifest: ReturnType<typeof buildManifest> }> {
  const raw = await extractIfc(api, fileBytes(path), name);
  const built = buildMergedData([raw]);
  const a = built.arrays;
  const elements = built.records.map((r) => ({ index: r.id, globalId: r.globalId, ifcClass: r.ifcClass, file: name, storey: r.storey }));
  const blob = blobOf(path);
  const info = await scanStep(blob);
  const source = makeSource(name, blob, info.schema, { maxExpressId: info.maxExpressId, ownerHistoryId: info.ownerHistoryId, classifications: info.classifications, blockBase: info.block?.base ?? null }, 1);
  source.sha256 = 'a'.repeat(64);
  const computed = await computeIdentities({ mesh: { position: a.position, index: a.index, ranges: rangesOfPairs(a.ranges), vertexRanges: rangesOfPairs(a.vertexRanges) }, shift: built.head.originShift, elements, files: [name], include: () => true }, 10);
  const model = { elements: built.records.map((r) => ({ globalId: r.globalId, expressId: r.expressId!, file: name, ifcClass: r.ifcClass })) };
  const out = await buildExport({ computed, model: model as never, sources: [source], schema: defaultSchema(), classificationScheme: 't', ledgerHead: '', exportedAt: now, kernel: { name: 'web-ifc', version: '0.0.78' } });
  return { text: latin1(new Uint8Array(await new Blob(out.files[0]!.parts).arrayBuffer())), max: info.maxExpressId, n: computed.records.length, schema: info.schema, manifest: out.manifest };
}

describe('IFC2X3 and IFC4 exports (B2, B4, B7)', () => {
  it('IFC2X3: new entities carry an owner history, ids start above the file maximum, GlobalIds are 22 valid characters', async () => {
    const o = await exportOf(fxIfc('ports-ifc2x3.ifc'), 'ports-ifc2x3.ifc', '2026-11-29T10:00:00Z');
    expect(o.schema).toMatch(/IFC2X3/);
    expect(o.n).toBeGreaterThan(0);
    const block = o.text.slice(o.text.indexOf('XRAY-BEGIN'));
    const ids = [...block.matchAll(/^#(\d+)=/gm)].map((m) => Number(m[1]));
    expect(Math.min(...ids)).toBeGreaterThan(o.max);
    expect(o.text).toMatch(/#5=IFCOWNERHISTORY/); // the file's own owner history is reused
    const rels = [...block.matchAll(/IFCRELDEFINESBYPROPERTIES\('([^']*)',(#\d+|\$)/g)];
    expect(rels.length).toBe(o.n);
    for (const r of rels) { expect(r[1]).toHaveLength(22); expect(r[2]).toBe('#5'); }
    expect(new Set(rels.map((r) => r[1])).size).toBe(rels.length);
    expect(block).toMatch(/IFCIDENTIFIER\('XR1-/);
    expect(block).not.toMatch(/'Pset_/);
  });
  it('IFC4: owner history may be empty', async () => {
    const o = await exportOf(fxIfc('ports-ifc4.ifc'), 'ports-ifc4.ifc', '2026-11-29T10:00:00Z');
    expect(o.n).toBeGreaterThan(0);
  });
  it('exporting twice with the same time gives byte-identical IFC and manifest; another time changes only the export id (B7)', async () => {
    const a = await exportOf(modelIfc('AC20-FZK-Haus.ifc'), 'AC20-FZK-Haus.ifc', '2026-11-29T10:00:00Z');
    const b = await exportOf(modelIfc('AC20-FZK-Haus.ifc'), 'AC20-FZK-Haus.ifc', '2026-11-29T10:00:00Z');
    expect(a.text).toBe(b.text);
    expect(JSON.stringify(a.manifest)).toBe(JSON.stringify(b.manifest));
    const c = await exportOf(modelIfc('AC20-FZK-Haus.ifc'), 'AC20-FZK-Haus.ifc', '2026-11-29T11:00:00Z');
    expect(c.manifest.exportId).not.toBe(a.manifest.exportId);
    expect(c.manifest.elements).toEqual(a.manifest.elements);
  });
});

describe('scale (G1 to G3)', () => {
  const solids = (n: number): ReturnType<typeof box>[] => Array.from({ length: n }, (_, i) => box([(i % 300) * 1.1, Math.floor(i / 300) * 1.1, 0], [(i % 300) * 1.1 + 0.3, Math.floor(i / 300) * 1.1 + 0.3, 3]));

  it('5,000 elements: ids and shape keys in well under 2 s; import of 5,000 pairs and the coverage in under 1 s (G1)', async () => {
    const b = build(solids(5000));
    const t0 = performance.now();
    const c = await computeIdentities({ mesh: b.mesh, shift: [0, 0, 0], elements: b.elements, files: ['a.ifc'], include: () => true }, 10);
    const ms = performance.now() - t0;
    expect(ms).toBeLessThan(2000);
    const m = buildManifest({ exportedAt: '2026-11-29T00:00:00Z', classificationScheme: 't', ledgerHead: '', resolutionMm: 10, kernel: { name: 'k', version: '1' }, sources: [{ file: 'a.ifc', sha256: 'b'.repeat(64), schema: 'IFC4', unitToMetre: 1 }], records: c.records });
    const csv = `Uid,DetailRef,ExportId\n${c.records.map((r) => `${r.uid},D,${m.exportId}`).join('\n')}\n`;
    const t1 = performance.now();
    const cov = applyReturn(m, parseMappingCsv(csv));
    expect(performance.now() - t1).toBeLessThan(1000);
    expect(cov.counts.mapped).toBe(5000);
  });

  // a garbage collection pause on a loaded machine can add to one slice: two retries before it counts
  it('100,000 elements: ids in well under 30 s, never more than 100 ms without giving the page back (G2)', { retry: 2 }, async () => {
    const b = build(solids(100000));
    let last = performance.now(), worst = 0;
    const t0 = last;
    const ms = await measureAll(b.mesh, [0, 0, 0], { yieldNow: async () => { const now = performance.now(); worst = Math.max(worst, now - last); await new Promise((r) => setTimeout(r, 0)); last = performance.now(); } });
    worst = Math.max(worst, performance.now() - last);
    expect(performance.now() - t0).toBeLessThan(30000);
    expect(ms.filter(Boolean)).toHaveLength(100000);
    expect(worst).toBeLessThan(100);
    const inputs: IdentityInput[] = ms.map((m, i) => ({ source: 0, globalId: `G${i}`, ifcClass: 'IfcColumn', boxUm: m!.boxUm, facts: m!.facts }));
    const t1 = performance.now();
    const r = assignIdentities(inputs, 10);
    expect(performance.now() - t1).toBeLessThan(30000);
    expect(new Set(r.records.map((x) => x.uid)).size).toBe(100000);
  });

  it('duplicate detection is not quadratic: 100,000 within 30 times the time of 5,000 (G3)', () => {
    const mk = (n: number): IdentityInput[] => Array.from({ length: n }, (_, i) => ({ source: 0, globalId: `G${i}`, ifcClass: 'IfcColumn', boxUm: [(i % 500) * 1_000_000, Math.floor(i / 500) * 1_000_000, 0, (i % 500) * 1_000_000 + 300_000, Math.floor(i / 500) * 1_000_000 + 300_000, 3_000_000] as IdentityInput['boxUm'], facts: { closed: true, volume: 0.27, area: 3.78, centroid: [0.15, 0.15, 1.5], signs: '000' } }));
    const time = (n: number): number => { const inp = mk(n); const t = performance.now(); assignIdentities(inp, 10); return performance.now() - t; };
    time(1000);
    const t5 = time(5000), t100 = time(100000);
    expect(t100).toBeLessThan(Math.max(30 * t5, 4000));
  });
});
