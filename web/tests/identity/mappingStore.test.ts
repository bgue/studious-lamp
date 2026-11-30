// The saved rebar mapping status: saved per element (GlobalId + file), survives a reload, goes stale when the source hash or the element's
// Uid or ShapeKey changes, and never reaches share links, saved views, presets or packed pages.
import { describe, expect, it } from 'vitest';
import { applyReturn } from '../../src/identity/mapping';
import type { Coverage, CurrentElement, ParsedReturn } from '../../src/identity/mapping';
import { MANIFEST_FORMAT } from '../../src/identity/manifest';
import type { ConcreteManifest, ManifestElement } from '../../src/identity/manifest';
import {
  MAPPING_LOCAL_KEY, coverageOfRestored, createMappingPersistence, createMemoryMappingPersistence, mappingKey, parseRecords, recordsOfCoverage, restore,
} from '../../src/identity/mappingStore';
import { MemoryStorage } from '../../src/selectionSets';
import { collectParams, encodeShare, paramSectionNames, shareSubset, shareUrl } from '../../src/ui/params';
import { captureView } from '../../src/views/capture';
import type { ViewsApp } from '../../src/views/capture';
import { encodeViewShare } from '../../src/views/model';
import { capturePreset } from '../../src/presets/engine';
import { buildBoot, injectTemplate, injectionScript, parseArgs, INJECT_BEGIN, INJECT_END } from '../../tools/pack/lib.mjs';
import { fakeApp } from '../presets-helpers';

const FILE = 'Haus.ifc';
const HASH = 'a'.repeat(64);
const MARK = 'LEAKMARK-DETAIL-7731';
const EXPORT = 'XE1-TEST0001';

const el = (n: number, o: Partial<ManifestElement> = {}): ManifestElement => ({
  uid: `U${n}`, baseUid: `U${n}`, source: 0, globalId: `GID${String(n).padStart(19, '0')}`, ifcClass: 'IfcWall', cells: [0, 0, 0, 1, 1, 1], boxUm: [0, 0, 0, 1, 1, 1],
  shapeKey: `S${n}`, signature: `D${n}`, mark: '', role: 'WALL', duplicateOf: '', previousUid: '', level: 'L0', ...o,
});
const manifest = (): ConcreteManifest => ({
  format: MANIFEST_FORMAT, exportId: EXPORT, exportedAt: '2026-01-01T00:00:00Z', classificationScheme: 's', ledgerHead: '',
  identity: { scheme: 'u', resolutionMm: 10, phaseUm: 0, frame: 'ifc-project', shapeScheme: 's', kernel: { name: 'web-ifc', version: '1' } },
  sources: [{ file: FILE, sha256: HASH, schema: 'IFC4', unitToMetre: 1 }], elements: [el(1), el(2), el(3)], aggregates: [], warnings: [],
});
const current = (m: ConcreteManifest, o: Partial<Record<string, Partial<CurrentElement>>> = {}): CurrentElement[] => m.elements.map((e, i) => ({
  uid: e.uid, previousUid: '', file: FILE, globalId: e.globalId, ifcClass: e.ifcClass, shapeKey: e.shapeKey, signature: e.signature, role: e.role, level: e.level ?? '', index: i, ...o[e.uid],
}));
const returned = (m: ConcreteManifest): ParsedReturn => ({ kind: 'ifc', hadIdentity: true, notes: [], rows: [
  { uid: 'U1', exportId: EXPORT, detail: MARK, globalId: m.elements[0]!.globalId, source: FILE },
  { uid: 'U9', exportId: EXPORT, detail: 'nowhere', source: FILE },
] });
function coverage(m = manifest()): Coverage { return applyReturn(m, returned(m), { current: current(m), none: new Map([['U3', 'no rebar']]) }); }
const ctx = (m: ConcreteManifest, hash = HASH) => ({ manifest: m, sourceHashes: new Map([[FILE, hash]]), lastReturn: { kind: 'ifc' as const, name: 'back.ifc', rows: 2 }, now: new Date('2026-02-03T04:05:06Z') });

describe('saved mapping status', () => {
  it('turns a coverage into one record per element and one for the import', () => {
    const m = manifest();
    const recs = recordsOfCoverage(coverage(m), ctx(m));
    const els = recs.filter((r) => r.kind === 'element');
    expect(els.map((r) => r.kind === 'element' && [r.uid, r.status])).toEqual([['U1', 'mapped'], ['U2', 'unmapped'], ['U3', 'none']]);
    expect(els[0]).toMatchObject({ key: mappingKey(m.elements[0]!.globalId, FILE), sourceHash: HASH, shapeKey: 'S1', details: [MARK], exportId: EXPORT });
    const imp = recs.find((r) => r.kind === 'import')!;
    expect(imp).toMatchObject({ fileName: 'back.ifc', rows: 2, orphans: [{ uid: 'U9' }] });
    expect(mappingKey('GID~2', 'Haus.IFC')).toBe(mappingKey('GID', 'haus.ifc')); // federation suffix and file case do not matter, as for decisions
  });

  it('survives a reload (IndexedDB-less fallback to the injected localStorage) and replaces by key', async () => {
    const m = manifest();
    const local = new MemoryStorage();
    const a = createMappingPersistence({ indexedDB: null, local });
    expect((await a.put(recordsOfCoverage(coverage(m), ctx(m)))).where).toBe('localstorage');
    const b = createMappingPersistence({ indexedDB: null, local }); // a new page, the same storage
    const loaded = await b.loadAll();
    expect(loaded).toHaveLength(4);
    const r = restore(loaded, { current: current(m), sourceHashes: new Map([[FILE, HASH]]) }, EXPORT);
    expect(r.items.every((x) => !x.stale && x.present)).toBe(true);
    const cov = coverageOfRestored(EXPORT, r);
    expect(cov.counts).toMatchObject({ mapped: 1, unmapped: 1, none: 1, orphan: 1, stale: 0 });
    expect(cov.items.find((i) => i.uid === 'U1')!.details).toEqual([MARK]);
    // the latest status of an element wins
    const edited = recordsOfCoverage(applyReturn(m, returned(m), { current: current(m), none: new Map([['U2', 'x']]) }), ctx(m));
    await b.put(edited);
    const again = await createMappingPersistence({ indexedDB: null, local }).loadAll();
    expect(again).toHaveLength(4);
    expect(again.find((x) => x.kind === 'element' && x.uid === 'U2')).toMatchObject({ status: 'none' });
    await b.clear(EXPORT);
    expect(await createMappingPersistence({ indexedDB: null, local }).loadAll()).toEqual([]);
  });

  it('reads nothing usable from a broken store and never throws', async () => {
    expect(parseRecords('not json')).toEqual([]);
    expect(parseRecords({ records: [{ kind: 'element' }, 7, null] })).toEqual([]);
    const bad = new MemoryStorage();
    bad.setItem(MAPPING_LOCAL_KEY, '{{');
    expect(await createMappingPersistence({ indexedDB: null, local: bad }).loadAll()).toEqual([]);
    await expect(createMappingPersistence({ indexedDB: null, local: null }).put(recordsOfCoverage(coverage(), ctx(manifest())))).rejects.toThrow(/could not be stored/);
  });

  it('is stale when the source hash, the Uid or the ShapeKey changed', () => {
    const m = manifest();
    const recs = recordsOfCoverage(coverage(m), ctx(m));
    const staleOf = (cur: CurrentElement[], hash = HASH): Record<string, string> =>
      Object.fromEntries(restore(recs, { current: cur, sourceHashes: new Map([[FILE, hash]]) }, EXPORT).items.filter((x) => x.stale).map((x) => [x.record.uid, x.reasons.join('+')]));
    expect(staleOf(current(m))).toEqual({});
    expect(staleOf(current(m), 'b'.repeat(64))).toEqual({ U1: 'source', U2: 'source', U3: 'source' });
    expect(staleOf(current(m, { U1: { shapeKey: 'MOVED' } }))).toEqual({ U1: 'shape' });
    expect(staleOf(current(m, { U2: { uid: 'U2b' } }))).toEqual({ U2: 'uid' });
    expect(staleOf(current(m, { U1: { uid: 'X', shapeKey: 'Y' } }), 'c'.repeat(64))).toMatchObject({ U1: 'source+uid+shape' });
    // no hash known now: the source is not compared; an element that is gone is not applied
    expect(restore(recs, { current: current(m) }, EXPORT).items.some((x) => x.stale)).toBe(false);
    const gone = restore(recs, { current: current(m).slice(1) }, EXPORT).items.find((x) => x.record.uid === 'U1')!;
    expect(gone.present).toBe(false);
    // another export's records are left alone
    expect(restore(recs, { current: current(m) }, 'XE1-OTHER').items).toEqual([]);
  });

  it('a stale mapped element comes back as stale, not as mapped', () => {
    const m = manifest();
    const recs = recordsOfCoverage(coverage(m), ctx(m));
    const r = restore(recs, { current: current(m, { U1: { shapeKey: 'MOVED' } }), sourceHashes: new Map([[FILE, HASH]]) }, EXPORT);
    const cov = coverageOfRestored(EXPORT, r);
    const u1 = cov.items.find((i) => i.uid === 'U1')!;
    expect(u1.status).toBe('stale');
    expect(u1.reason).toMatch(/shape key changed/);
    expect(cov.counts).toMatchObject({ mapped: 0, stale: 1, unmapped: 1, none: 1 });
  });
});

describe('the saved status is not shared', () => {
  it('is in no params document, share link, saved view, preset or packed page', async () => {
    const m = manifest();
    const local = new MemoryStorage();
    await createMappingPersistence({ indexedDB: null, local }).put(recordsOfCoverage(coverage(m), ctx(m)));
    expect(JSON.stringify([...local.map.entries()])).toContain(MARK); // it is here, on this device
    const leaks = (t: string): boolean => [MARK, MAPPING_LOCAL_KEY, 'back.ifc', 'rebar-mapping-status'].some((k) => t.includes(k) || t.includes(btoa(k).replace(/=+$/, '')) || t.includes(encodeURIComponent(k)));

    const f = fakeApp();
    const doc = collectParams(f.app, f.env);
    expect(paramSectionNames().some((n) => /mapping|rebar/i.test(n))).toBe(false); // there is no section for it
    expect(leaks(JSON.stringify(doc))).toBe(false);
    const url = shareUrl(doc, { origin: 'https://x.test', pathname: '/viewer' });
    expect(leaks(url) || leaks(encodeShare(shareSubset(doc)))).toBe(false);

    const cap = capturePreset(f.app as never, paramSectionNames(), { name: 'p' } as never, f.env as never);
    expect(leaks(JSON.stringify(cap.preset))).toBe(false);

    const va = f.app as ViewsApp;
    (va.controller as unknown as { selection: Set<number> }).selection = new Set();
    const cam = va.renderer.camera as unknown as Record<string, unknown>;
    cam['up'] = { x: 0, y: 1, z: 0, set() {} };
    cam['fov'] = 45;
    const view = captureView(va, 'v', { paramsEnv: f.env });
    expect(leaks(JSON.stringify(view)) || leaks(encodeViewShare('building', view, null))).toBe(false);

    const { options } = parseArgs(['a.glb', '-o', 'x.html']);
    const boot = buildBoot('m', options, doc, [view]);
    const page = injectTemplate(`<!doctype html><html><head><title>old</title></head><body><script>\n${INJECT_BEGIN}\n${INJECT_END}\n</script></body></html>`, { models: {}, boot, title: 't' });
    expect(leaks(page) || leaks(injectionScript({}, boot))).toBe(false);
  });
});

describe('the memory persistence', () => {
  it('behaves like the stored one', async () => {
    const m = manifest();
    const p = createMemoryMappingPersistence();
    await p.put(recordsOfCoverage(coverage(m), ctx(m)));
    expect(await p.loadAll()).toHaveLength(4);
    await p.clear(EXPORT);
    expect(await p.loadAll()).toEqual([]);
  });
});
