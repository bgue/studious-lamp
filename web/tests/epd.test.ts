// EPD links: the library model, validation, the three linking levels, JSON and CSV exchange, the checks, and the XR_EPD set written to
// an IFC and read back (FZK-Haus, the style of ifcsave-facets.test.ts and classify-readback.test.ts).
import { readFileSync } from 'node:fs';
import { beforeAll, describe, expect, it, vi } from 'vitest';
import { ClassifyService } from '../src/classify';
import type { KeyValueStorage } from '../src/classify';
import { EpdBook } from '../src/classify/epd/book';
import {
  emptyEpdState, epdProperties, epdWarnings, exportEpdCsv, exportEpdJson, isExpired, makeEntry, normaliseUnit, parseEpdText, readEpdBack, resolveEpd, unitFit, validateEntry,
} from '../src/classify/epd/model';
import type { EpdState } from '../src/classify/epd/model';
import type { FacetResult } from '../src/classify/facets/defs';
import { planOf } from '../src/ifcsave/collect';
import { DEFAULT_SAVE_OPTIONS } from '../src/ifcsave/plan';
import type { SaveOptions } from '../src/ifcsave/plan';
import { runSave } from '../src/ifcsave/run';
import { makeSource } from '../src/ifcsave/source';
import { createIfcApi } from '../src/model/ifcRaw';
import { MemoryStorage } from '../src/selectionSets';
import { buildRows, facetRow } from '../src/classify/facetTable';
import { offFacets } from './classify-helpers';
import { blobOf, bytesOf, modelIfc, SCHEMA, wasmPath } from './ifcsave-helpers';

vi.setConfig({ testTimeout: 180000 });
vi.mock('../src/model/ifcRuntime', () => ({
  IFC_READER_AVAILABLE: true,
  createIfcWorker: () => { throw new Error('no worker in node'); },
  getWasmSource: async () => ({ url: wasmPath }),
  loadRawReader: () => import('../src/model/ifcRaw'),
}));
const { importIfc } = await import('../src/model/ifcImport');

const CONC = makeEntry({ id: 'S-P-01234', programme: 'EPD International (environdec)', name: 'Ready-mix C30/37', url: 'https://environdec.com/x', declaredUnit: 'm3', gwpA1A3: 285, validUntil: '2030-05-01', note: 'Hamburg, "plant" 2' });
const STEEL = makeEntry({ id: 'EC3-77', programme: 'EC3', name: 'Rebar', declaredUnit: 'kg', validUntil: '2024-01-01' });
const BRICK = makeEntry({ id: 'INIES-9', name: 'Brick' });
const state = (): EpdState => ({ entries: [CONC, STEEL, BRICK], materials: { CONCRETE: CONC.id, STEEL: STEEL.id }, sets: [{ name: 'Core walls', epdId: BRICK.id, members: ['g1', 'g2'] }], elements: { g1: STEEL.id } });

describe('EPD entries', () => {
  it('needs an id and checks url, number and date', () => {
    expect(validateEntry({})).toHaveLength(1);
    expect(validateEntry({ id: 'x', url: 'javascript:alert(1)' })).toHaveLength(1);
    expect(validateEntry({ id: 'x', url: 'file:///etc/passwd' })).toHaveLength(1);
    expect(validateEntry({ id: 'x', validUntil: '2030-02-30' })).toHaveLength(1);
    expect(validateEntry({ id: 'x', gwpA1A3: NaN })).toHaveLength(1);
    expect(validateEntry({ id: 'x', url: 'http://a.example/b', validUntil: '2030-02-28', gwpA1A3: -3.5 })).toEqual([]);
  });
  it('makeEntry trims, reads a decimal comma and throws plain sentences', () => {
    const e = makeEntry({ id: '  A-1 ', gwpA1A3: '12,5', validUntil: '', declaredUnit: ' m2 ' });
    expect(e).toEqual({ id: 'A-1', programme: '', name: '', url: '', declaredUnit: 'm2', note: '', gwpA1A3: 12.5 });
    expect(() => makeEntry({ id: '' })).toThrow(/needs an id/);
  });
  it('the EPD library of a book: add, edit (rename keeps the links), remove (drops the links)', () => {
    const b = new EpdBook(null);
    b.load('m');
    b.upsert({ id: 'A', name: 'a' });
    b.linkMaterial('CONCRETE', 'A');
    b.linkElements(['g1'], 'A');
    expect(() => b.linkMaterial('STEEL', 'nope')).toThrow(/no EPD/);
    b.upsert({ id: 'A2', name: 'a' }, 'A');
    expect(b.state.materials['CONCRETE']).toBe('A2');
    expect(b.state.elements['g1']).toBe('A2');
    b.upsert({ id: 'B' });
    expect(() => b.upsert({ id: 'B' }, 'A2')).toThrow(/already/);
    b.remove('A2');
    expect(b.state.materials).toEqual({});
    expect(b.state.elements).toEqual({});
  });
  it('keeps the book per model in storage and survives a broken entry', () => {
    const st = new MemoryStorage() as unknown as Storage;
    const a = new EpdBook(st);
    a.load('m1');
    a.upsert({ id: 'A', name: 'a' });
    a.linkMaterial('CONCRETE', 'A');
    const b = new EpdBook(st);
    b.load('m1');
    expect(b.state.entries).toHaveLength(1);
    expect(b.state.materials['CONCRETE']).toBe('A');
    b.load('m2');
    expect(b.hasData()).toBe(false);
    st.setItem('xray.classify.epd.v1.bad', '{not json');
    b.load('bad');
    expect(b.hasData()).toBe(false);
  });
});

describe('linking levels', () => {
  it('resolves element override, then set, then material', () => {
    const st = state();
    expect(resolveEpd(st, 'g1', 'CONCRETE')).toMatchObject({ level: 'element', via: 'g1', entry: { id: STEEL.id } });
    expect(resolveEpd(st, 'g2', 'CONCRETE')).toMatchObject({ level: 'set', via: 'Core walls', entry: { id: BRICK.id } });
    expect(resolveEpd(st, 'g3', 'CONCRETE')).toMatchObject({ level: 'material', via: 'CONCRETE', entry: { id: CONC.id } });
    expect(resolveEpd(st, 'g3', 'TIMBER')).toBeNull();
    expect(resolveEpd(st, 'g3')).toBeNull();
  });
  it('a link to an id that is not in the library is ignored', () => {
    const st = { ...state(), elements: { g3: 'gone' } };
    expect(resolveEpd(st, 'g3', 'CONCRETE')?.level).toBe('material');
  });
});

describe('JSON and CSV', () => {
  it('JSON round trip keeps entries and links', () => {
    const r = parseEpdText(exportEpdJson(state()));
    expect(r.problems).toEqual([]);
    expect(r.count).toBe(3);
    expect(r.state).toEqual(state());
  });
  it('CSV round trip keeps the fields, quotes and commas', () => {
    const csv = exportEpdCsv(state());
    expect(csv.split('\r\n')[0]).toBe('Id,Programme,Name,Url,DeclaredUnit,GwpA1A3,ValidUntil,Note');
    const r = parseEpdText(csv);
    expect(r.problems).toEqual([]);
    expect(r.state.entries).toEqual(state().entries);
    expect(r.state.materials).toEqual({});
  });
  it('an import merges by id and reports the bad rows without stopping', () => {
    const into: EpdState = { ...emptyEpdState(), entries: [{ ...CONC, name: 'old' }] };
    const r = parseEpdText('id;name;validuntil;url\nS-P-01234;New;2031-01-01;https://a.example\n;nothing;;\nBAD;x;31.12.2030;\nB2;y;;javascript:1', into);
    expect(r.count).toBe(1);
    expect(r.problems).toHaveLength(3);
    expect(r.state.entries.find((e) => e.id === 'S-P-01234')!.name).toBe('New');
  });
  it('refuses text that is neither', () => {
    expect(parseEpdText('{broken').problems[0]).toMatch(/JSON/);
    expect(parseEpdText('name,url\nx,y').problems[0]).toMatch(/Id/);
  });
  it('a formula in a cell is guarded on export', () => {
    const csv = exportEpdCsv({ ...emptyEpdState(), entries: [makeEntry({ id: 'A', name: '=HYPERLINK("x")' })] });
    expect(csv).toContain("'=HYPERLINK");
  });
});

describe('checks', () => {
  it('expired: the day itself is still valid', () => {
    expect(isExpired(STEEL, '2026-12-09')).toBe(true);
    expect(isExpired(CONC, '2026-12-09')).toBe(false);
    expect(isExpired({ validUntil: '2026-12-09' }, '2026-12-09')).toBe(false);
    expect(isExpired({ validUntil: '2026-12-08' }, '2026-12-09')).toBe(true);
    expect(isExpired(BRICK, '2026-12-09')).toBe(false);
  });
  it('units: volume for m3, missing and unknown flagged', () => {
    expect(normaliseUnit('m³')).toBe('m3');
    expect(normaliseUnit('1 kg')).toBe('kg');
    expect(normaliseUnit('bucket')).toBeNull();
    expect(unitFit('m3', ['Qto_WallBaseQuantities.NetVolume'])).toBe('ok');
    expect(unitFit('m2', ['Qto_WallBaseQuantities.NetSideArea'])).toBe('ok');
    expect(unitFit('m3', ['Qto_WallBaseQuantities.Length'])).toBe('no-quantity');
    expect(unitFit('kg', ['Qto_X.NetWeight'])).toBe('ok');
    expect(unitFit('pcs', [])).toBe('ok');
    expect(unitFit('', ['a.NetVolume'])).toBe('missing');
    expect(unitFit('bucket', [])).toBe('unknown');
  });
  it('warnings name the problem; a missing quantity list is not a warning', () => {
    expect(epdWarnings(STEEL, ['Qto.NetWeight'], '2026-12-09')).toEqual(['EPD EC3-77 expired on 2024-01-01.']);
    expect(epdWarnings(BRICK, ['Qto.NetVolume'])[0]).toMatch(/no declared unit/);
    expect(epdWarnings(CONC, ['Qto.Length'])[0]).toMatch(/no quantity in m3/);
    expect(epdWarnings(CONC, undefined)).toEqual([]);
    expect(epdWarnings(CONC, ['Qto.NetVolume'])).toEqual([]);
  });
});

describe('XR_EPD properties', () => {
  it('writes the entry and the level it came from; empty values are left out', () => {
    const p = epdProperties(resolveEpd(state(), 'g3', 'CONCRETE')!);
    expect(p).toMatchObject({ 'XR_EPD.Id': 'S-P-01234', 'XR_EPD.DeclaredUnit': 'm3', 'XR_EPD.GwpA1A3': 285, 'XR_EPD.ValidUntil': '2030-05-01', 'XR_EPD.Level': 'material', 'XR_EPD.Via': 'CONCRETE' });
    const b = epdProperties(resolveEpd(state(), 'g2')!);
    expect('XR_EPD.Url' in b).toBe(false);
    expect(epdProperties(resolveEpd(state(), 'g1')!)['XR_EPD.Via']).toBeUndefined();
  });
  it('reads back material, set and element links from element properties', () => {
    const st = state();
    const els = ['g1', 'g2', 'g3', 'g4'].map((g) => ({ globalId: g, props: epdProperties(resolveEpd(st, g, g === 'g4' ? 'STEEL' : 'CONCRETE')!) }));
    const back = readEpdBack(els);
    expect(back.materials).toEqual({ CONCRETE: CONC.id, STEEL: STEEL.id });
    expect(back.sets).toEqual([{ name: 'Core walls', epdId: BRICK.id, members: ['g2'] }]);
    expect(back.elements).toEqual({ g1: STEEL.id });
    expect(back.entries.map((e) => e.id).sort()).toEqual(['EC3-77', 'INIES-9', 'S-P-01234']);
    expect(back.entries.find((e) => e.id === CONC.id)).toEqual(CONC);
  });
  it('does nothing for elements without XR_EPD', () => {
    expect(readEpdBack([{ globalId: 'a', props: { 'XR_Trade.Code': 'CONC' } }, { globalId: 'b' }])).toEqual(emptyEpdState());
  });
});

describe('table rows', () => {
  const r = (code: string, source: FacetResult['source'] = 'rule'): FacetResult => ({ facet: 'Material', code, label: code, confidence: 0.9, source, needsReview: false, fields: {} });
  const el = (cls: string, mat: FacetResult | undefined, refs: Array<{ system: string; code: string; name: string }> = []) => ({ ifcClass: cls, props: { 'Attr.PredefinedType': 'STANDARD' }, refs, facets: mat ? { Material: mat } : {} });
  it('groups the model rows and the facet rows; a facet row has all columns', () => {
    const rows = buildRows([el('IfcWall', r('CONCRETE'), [{ system: 'Uniclass 2015', code: 'Ss_25', name: 'Walls' }])]);
    expect(rows.filter((x) => x.group === 'model').map((x) => x.key)).toEqual(['ifc-class', 'predefined', 'ref']);
    expect(rows.filter((x) => x.group === 'facets').map((x) => x.key)).toEqual(['Trade', 'Placement', 'Material', 'Phase', 'Orientation', 'ClassRepair']);
    expect(rows.find((x) => x.key === 'Material')).toMatchObject({ code: 'CONCRETE', source: '90% rule', mixed: false });
  });
  it('several elements: the common value, or mixed', () => {
    const rows = buildRows([el('IfcWall', r('CONCRETE')), el('IfcWall', r('CONCRETE', 'manual')), el('IfcSlab', r('STEEL'))]);
    expect(rows.find((x) => x.key === 'ifc-class')).toMatchObject({ code: 'mixed', mixed: true });
    expect(rows.find((x) => x.key === 'predefined')).toMatchObject({ code: 'STANDARD', mixed: false });
    expect(rows.find((x) => x.key === 'Material')).toMatchObject({ code: 'mixed', source: 'mixed' });
    expect(facetRow('Material', [r('CONCRETE'), r('CONCRETE', 'manual')])).toMatchObject({ code: 'CONCRETE', source: 'mixed', manual: false });
    expect(facetRow('Material', [r('CONCRETE', 'manual'), r('CONCRETE', 'manual')]).manual).toBe(true);
    expect(facetRow('Trade', [undefined, undefined]).code).toBe('(none)');
  });
});

describe('XR_EPD in the saved IFC (FZK-Haus)', () => {
  const NAME = 'AC20-FZK-Haus.ifc';
  const FZK = modelIfc(NAME);
  const OPTS: SaveOptions = { ...DEFAULT_SAVE_OPTIONS, includeFacets: true, toolVersion: 'test' };
  const kv = (m: MemoryStorage): KeyValueStorage => m as unknown as KeyValueStorage;
  const newService = () => new ClassifyService({ storage: kv(new MemoryStorage()), keyStorages: { session: kv(new MemoryStorage()), local: kv(new MemoryStorage()) } });
  let saved: ArrayBuffer;
  let wallIds: string[];
  let slabIds: string[];
  beforeAll(async () => {
    await createIfcApi({ url: wasmPath });
    const res = await importIfc([{ name: NAME, data: new Uint8Array(readFileSync(FZK)).buffer as ArrayBuffer }], { forceMainThread: true, edges: 'none' });
    const source = makeSource(res.raws[0]!.fileName, blobOf(FZK), res.raws[0]!.schema, res.raws[0]!.saveInfo);
    const model = res.loaded.model;
    const svc = newService();
    svc.setModel(model, NAME);
    offFacets(svc);
    wallIds = model.elements.filter((e) => e.ifcClass === 'IfcWallStandardCase').map((e) => e.globalId);
    slabIds = model.elements.filter((e) => e.ifcClass === 'IfcSlab').map((e) => e.globalId);
    const mat = (code: string): FacetResult => ({ facet: 'Material', code, label: code, confidence: 1, source: 'manual', needsReview: false, fields: {} });
    for (const g of wallIds) svc.facetStore.set(g, { Material: mat('CONCRETE') });
    svc.epd.upsert(CONC);
    svc.epd.upsert(STEEL);
    svc.epd.linkMaterial('CONCRETE', CONC.id);
    svc.epd.linkElements([wallIds[0]!], STEEL.id); // one wall has its own EPD
    svc.epd.linkSet('Slabs', STEEL.id, slabIds);
    // the model properties follow the book (the query engine sees XR_EPD)
    const w1 = model.elements.find((e) => e.globalId === wallIds[1])!;
    expect(w1.props?.['XR_EPD.Id']).toBe(CONC.id);
    const map = svc.epdPropertyMap();
    expect(map.size).toBe(wallIds.length + slabIds.length);
    const plan = planOf({ model, sources: [source], results: [], schema: SCHEMA, options: OPTS, facets: map });
    const [out] = await runSave([{ plan: plan[0]!, blob: source.blob }], SCHEMA, OPTS);
    saved = (await bytesOf(new Blob(out!.parts))).buffer.slice(0) as ArrayBuffer;
  });

  it('is in the file as a property set XR_EPD with typed values', async () => {
    const text = new TextDecoder().decode(new Uint8Array(saved));
    expect(text).toContain("'XR_EPD'");
    expect(text).toContain("IFCLABEL('S-P-01234')");
    expect(text).toMatch(/IFCREAL\(285\.?\)/);
  });

  it('reads back as the same library and links when the file is opened again', async () => {
    const res = await importIfc([{ name: NAME, data: saved.slice(0) }], { forceMainThread: true, edges: 'none' });
    const svc = newService();
    svc.setModel(res.loaded.model, NAME);
    expect(svc.epd.entries().map((e) => e.id).sort()).toEqual(['EC3-77', 'S-P-01234']);
    expect(svc.epd.get(CONC.id)).toEqual(CONC);
    expect(svc.epd.state.materials).toEqual({ CONCRETE: CONC.id });
    expect(svc.epd.state.elements).toEqual({ [wallIds[0]!]: STEEL.id });
    expect(svc.epd.state.sets).toEqual([{ name: 'Slabs', epdId: STEEL.id, members: slabIds }]);
    expect(svc.epdOf(wallIds[0]!)).toMatchObject({ level: 'element' });
    expect(svc.epdOf(slabIds[0]!)).toMatchObject({ level: 'set', via: 'Slabs' });
  });

  it('a stored book wins over the file', async () => {
    const res = await importIfc([{ name: NAME, data: saved.slice(0) }], { forceMainThread: true, edges: 'none' });
    const storage = new MemoryStorage();
    const first = new ClassifyService({ storage: kv(storage), keyStorages: { session: kv(new MemoryStorage()), local: kv(new MemoryStorage()) } });
    first.setModel(res.loaded.model, NAME);
    first.epd.remove(STEEL.id);
    const second = new ClassifyService({ storage: kv(storage), keyStorages: { session: kv(new MemoryStorage()), local: kv(new MemoryStorage()) } });
    second.setModel(res.loaded.model, NAME);
    expect(second.epd.entries().map((e) => e.id)).toEqual(['S-P-01234']);
  });

  it('the JSON export of the classification carries the EPD block', async () => {
    const res = await importIfc([{ name: NAME, data: saved.slice(0) }], { forceMainThread: true, edges: 'none' });
    const svc = newService();
    svc.setModel(res.loaded.model, NAME);
    const j = JSON.parse(svc.export('json')) as { epd?: { schema: string; epds: unknown[] } };
    expect(j.epd?.schema).toBe('xray-epd/1');
    expect(j.epd?.epds).toHaveLength(2);
  });
});
