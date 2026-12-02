// Consensus between the sources inside the file (docs/design/classification-consensus.md, part B, step 1): the vote, the author map, the
// author references of an IFC (and the exclusion of the ones our own save wrote), the conflict fields, the answer modes, and settings.
import { readFileSync } from 'node:fs';
import { beforeAll, describe, expect, it, vi } from 'vitest';
import type { IfcAPI } from 'web-ifc';
import { buildInputs } from '../src/classify/build';
import { applyToFacets, applyToResult, collectEvidence, conflictsOf, consensusFor } from '../src/classify/evidence/collect';
import type { ElementFacts } from '../src/classify/evidence/collect';
import { authorMapCoverage, authorRefsOf, DEFAULT_AUTHOR_MAP, isOwnRef, mapAuthorRef, normaliseCode, OWN_REL_NAME, ownDisciplineSystem, parseAuthorMap } from '../src/classify/evidence/authorMap';
import type { AuthorMap } from '../src/classify/evidence/authorMap';
import { consensusOf, supportOf } from '../src/classify/evidence/consensus';
import { getEvidenceHost, setEvidenceHost } from '../src/classify/evidence/host';
import type { Evidence } from '../src/classify/evidenceTypes';
import { classifyModel } from '../src/classify/batch';
import { classifyFacets } from '../src/classify/facets/engine';
import { facetProperties, facetSetProperties } from '../src/classify/facets/write';
import type { FacetResult } from '../src/classify/facets/defs';
import { classifyInputs } from '../src/classify/pipeline';
import { createModelSource } from '../src/classify/ports';
import { defaultSchema, facetDefs } from '../src/classify/schema';
import { defaultDraft, toSettings, validateSettings } from '../src/classify/settings';
import { SignatureContext } from '../src/classify/decisionSig';
import { XRAY_DEFAULTS } from '../src/ifcsave/plan';
import { systemMeta, elementProps, emitAdditions } from '../src/ifcsave/additions';
import { planSave } from '../src/ifcsave/plan';
import type { FileSavePlan, SaveOptions } from '../src/ifcsave/plan';
import { locateInsert, splice } from '../src/ifcsave/splice';
import { buildMergedData } from '../src/model/ifcBuild';
import { authorRefMap, normaliseRecord, normaliseRelations } from '../src/model/loader';
import { createIfcApi, extractIfc } from '../src/model/ifcRaw';
import type { SceneModel } from '../src/types';
import { blobOf, bytesOf, elementsOf, fileBytes, fxIfc, latin1, SCHEMA, sourceInfo, syntheticResult, wasmPath } from './ifcsave-helpers';

vi.setConfig({ testTimeout: 120000 });

const schema = defaultSchema();
const ev = (kind: Evidence['kind'], code: string | null, weight: number, extra: Partial<Evidence> = {}): Evidence => ({ question: 'Placement', kind, code, label: code ?? '', weight, origin: kind, ...extra });

describe('the vote', () => {
  it('agree: two sources on one code add up as 1 - (1-w1)(1-w2)', () => {
    const c = consensusOf('Placement', [ev('ifc-property', 'EXT', 0.9), ev('geometry', 'EXT', 0.8)]);
    expect(c.code).toBe('EXT');
    expect(c.support['EXT']).toBeCloseTo(0.98, 4);
    expect(c.confidence).toBeCloseTo(0.98, 4);
    expect(c.conflict).toBe(false);
  });
  it('disagree: confidence is S(win) x (1 - S(second)); a second of 0.5 or more is a conflict', () => {
    const c = consensusOf('Placement', [ev('ifc-property', 'INT', 0.9), ev('geometry', 'EXT', 0.6)]);
    expect(c.code).toBe('INT');
    expect(c.confidence).toBeCloseTo(0.9 * 0.4, 4);
    expect(c.conflict).toBe(true);
    const weak = consensusOf('Placement', [ev('ifc-property', 'INT', 0.9), ev('geometry', 'EXT', 0.4)]);
    expect(weak.conflict).toBe(false);
  });
  it('a single source gives its own weight', () => {
    const c = consensusOf('Placement', [ev('geometry', 'BOUNDARY', 0.77)]);
    expect(c).toMatchObject({ code: 'BOUNDARY', confidence: 0.77, conflict: false });
  });
  it('an unmapped value never votes', () => {
    const c = consensusOf('Classification', [ev('author-ref', null, 0, { unmapped: true }), ev('rule', 'ARC', 0.9)]);
    expect(supportOf(c.evidence)).toEqual({ ARC: 0.9 });
    expect(c.code).toBe('ARC');
    expect(consensusOf('Classification', [ev('author-ref', null, 0, { unmapped: true })]).code).toBeNull();
  });
});

describe('the author map', () => {
  it('normalises codes of the three systems', () => {
    expect(normaliseCode('Ss_25_10_30')).toBe('ss_25_10_30');
    expect(normaliseCode('21-02 10 20')).toBe('21_02_10_20');
    expect(normaliseCode('03 30 00')).toBe('03_30_00');
    expect(normaliseCode('033000')).toBe('03_30_00');
  });
  it('maps by the longest prefix; exact gives 0.8 and a prefix 0.5, each times the rule trust', () => {
    const exact = mapAuthorRef({ system: 'Uniclass 2015', code: 'Ss_25_10_30', name: '' });
    expect(exact.rule?.prefix).toBe('ss_25_10_30');
    expect(exact.exact).toBe(true);
    expect(exact.weight).toBeCloseTo(0.8 * 0.8, 3);
    const group = mapAuthorRef({ system: 'Uniclass 2015', code: 'Ss_25_10_99', name: '' });
    expect(group.rule?.prefix).toBe('ss_25');
    const pre = mapAuthorRef({ system: 'Uniclass 2015', code: 'Ss_65_40_10', name: '' });
    expect(pre.exact).toBe(false);
    expect(pre.weight).toBeCloseTo(0.5 * pre.rule!.trust, 3);
    expect(mapAuthorRef({ system: 'MasterFormat', code: '23 31 13', name: '' }).rule?.discipline).toBe('MEC');
    expect(mapAuthorRef({ system: 'OmniClass', code: '22-03 30 00', name: '' }).rule?.division).toBe('03');
  });
  it('an unknown system, or a code no rule names, is unmapped with weight 0', () => {
    expect(mapAuthorRef({ system: 'Some local list', code: 'A1', name: '' })).toMatchObject({ rule: null, weight: 0 });
    expect(mapAuthorRef({ system: 'Uniclass 2015', code: 'Zz_99', name: '' })).toMatchObject({ rule: null, weight: 0 });
  });
  it('the shipped file is valid and its codes are in the default schema', () => {
    const parsed = parseAuthorMap(JSON.parse(readFileSync(fxIfc('../../../public/classification/author-map.json'), 'utf8')));
    expect(parsed.problems).toEqual([]);
    const divisions = new Set(schema.masterformat.divisions.map((d) => d.division));
    const disciplines = new Map(schema.disciplines.map((d) => [d.code, new Set(d.subDisciplines.map((s) => s.code))]));
    for (const s of DEFAULT_AUTHOR_MAP.systems) {
      for (const r of s.rules) {
        if (r.discipline) expect(disciplines.has(r.discipline), `${s.id} ${r.prefix} discipline`).toBe(true);
        if (r.discipline && r.subDiscipline) expect(disciplines.get(r.discipline)!.has(r.subDiscipline), `${s.id} ${r.prefix} sub`).toBe(true);
        if (r.division) expect(divisions.has(r.division), `${s.id} ${r.prefix} division`).toBe(true);
        if (r.facet?.Trade) expect(facetDefs(schema).Trade.codes.some((c) => c.code === r.facet!.Trade), `${s.id} ${r.prefix} trade`).toBe(true);
        if (r.facet?.Material) expect(facetDefs(schema).Material.codes.some((c) => c.code === r.facet!.Material), `${s.id} ${r.prefix} material`).toBe(true);
      }
    }
    const cov = authorMapCoverage();
    expect(cov['uniclass-2015']).toBeGreaterThan(0);
    expect(cov['omniclass']).toBeGreaterThan(0);
    expect(cov['masterformat']).toBeGreaterThan(0);
  });
  it('the constants that mirror the IFC writer stay equal to it', () => {
    expect(OWN_REL_NAME).toBe(XRAY_DEFAULTS.relClassificationName);
    for (const s of [schema, { ...schema, codeList: undefined, systems: { discipline: { name: 'Acme list', source: 'Acme' } } }]) {
      const m = systemMeta(s as never, 'discipline');
      expect(ownDisciplineSystem(s as never)).toEqual({ name: m.name, source: m.source });
    }
  });
});

// ---------------------------------------------------------------- an IFC with author references

let api: IfcAPI;
beforeAll(async () => { api = await createIfcApi({ url: wasmPath }); }, 60000);

async function load(path: string, bytes: Uint8Array = fileBytes(path)): Promise<{ model: SceneModel; head: ReturnType<typeof buildMergedData>['head'] }> {
  const raw = await extractIfc(api, bytes, 'f.ifc');
  const built = buildMergedData([raw], { edges: 'none' });
  const elements = built.records.map((r, i) => normaliseRecord(r, i));
  const model: SceneModel = {
    schema: 'xray-model/1', units: 'm', originShift: built.head.originShift, storeys: built.head.storeys, elements,
    relations: normaliseRelations(built.head.relations), byGlobalId: new Map(elements.map((e) => [e.globalId, e.id])),
  };
  const ar = authorRefMap(built.head.authorRefs);
  if (ar) model.authorRefs = ar;
  return { model, head: built.head };
}
const FIX = fxIfc('uniclass-refs.ifc');
const gidOf = (m: SceneModel, cls: string): string => m.elements.find((e) => e.ifcClass === cls)!.globalId;

describe('author references of an IFC', () => {
  it('are read into a side table (never into props) with the author\'s own values; our own relation is left out', async () => {
    const { model } = await load(FIX);
    const wall = model.authorRefs!.get(gidOf(model, 'IfcWall'))!;
    expect(wall).toHaveLength(1);
    expect(wall[0]).toMatchObject({ system: 'Uniclass 2015', code: 'Ss_25_10_30', name: 'Timber framed wall systems', source: 'NBS' });
    expect(model.authorRefs!.get(gidOf(model, 'IfcDuctSegment'))![0]).toMatchObject({ code: 'Pr_65_70_26' });
    expect(model.authorRefs!.get(gidOf(model, 'IfcBeam'))![0]).toMatchObject({ system: 'OmniClass', code: '23-17 11 13' });
    // the column carries a MasterFormat reference by the relation that our save names: not the author's
    expect(model.authorRefs!.has(gidOf(model, 'IfcColumn'))).toBe(false);
    for (const e of model.elements) expect(Object.keys(e.props ?? {}).filter((k) => /classif|author/i.test(k))).toEqual([]);
  });

  it('do not change decisionSig: no stale decisions after the references load', async () => {
    const { model } = await load(FIX);
    const without: SceneModel = { ...model }; delete without.authorRefs;
    const a = new SignatureContext(model, null);
    const b = new SignatureContext(without, null);
    for (const e of model.elements) expect(a.of(e)).toEqual(b.of(e));
  });

  it('a file our save wrote carries no author references of ours when it is opened again', async () => {
    for (const path of [fxIfc('mini-ifc4x3.ifc'), FIX]) {
      const name = path.replace(/^.*\//, '');
      const orig = await load(path);
      const blob = blobOf(path);
      const info = await sourceInfo(name, blob);
      const m = api.OpenModel(fileBytes(path));
      const elems = elementsOf(api, m);
      api.CloseModel(m);
      const results = new Map(elems.map((e, i) => [e.globalId, syntheticResult(e.globalId, i)]));
      const opts: SaveOptions = { includeReviewers: false, includeCleanupMarks: false, scope: 'all', toolVersion: 'test' };
      const [plan] = planSave({ elements: elems.map((e) => ({ ...e, file: name })) } as never, results, SCHEMA, [info], opts, { cleanup: new Map() }) as [FileSavePlan];
      const add = emitAdditions(plan, SCHEMA, opts);
      const out = splice(blob, await locateInsert(blob), add.text);
      expect(add.lines).toBeGreaterThan(0);
      expect(latin1(await bytesOf(out))).toContain('Xray classification');
      const again = await load(path, await bytesOf(out));
      // exactly the author's own references, none of ours
      expect([...(again.model.authorRefs ?? new Map())].map(([g, r]) => [g, r.map((x: { code: string }) => x.code)])).toEqual([...(orig.model.authorRefs ?? new Map())].map(([g, r]) => [g, r.map((x: { code: string }) => x.code)]));
      for (const refs of again.model.authorRefs?.values() ?? []) for (const r of refs) expect(isOwnRef(r, SCHEMA)).toBe(false);
    }
  });

  it('are filtered by the schema\'s system when the relation and the block are gone (another tool re-wrote the file)', async () => {
    const path = fxIfc('mini-ifc4x3.ifc');
    const blob = blobOf(path);
    const info = await sourceInfo('mini', blob);
    const m = api.OpenModel(fileBytes(path));
    const elems = elementsOf(api, m);
    api.CloseModel(m);
    const results = new Map(elems.map((e, i) => [e.globalId, syntheticResult(e.globalId, i)]));
    const opts: SaveOptions = { includeReviewers: false, includeCleanupMarks: false, scope: 'all', toolVersion: 'test' };
    const [plan] = planSave({ elements: elems.map((e) => ({ ...e, file: 'mini' })) } as never, results, SCHEMA, [info], opts, { cleanup: new Map() }) as [FileSavePlan];
    const text = latin1(await bytesOf(splice(blob, await locateInsert(blob), emitAdditions(plan, SCHEMA, opts).text)))
      .replace(/\/\* XRAY-(BEGIN|END)[^*]*\*\//g, '').replace(new RegExp(`'${XRAY_DEFAULTS.relClassificationName}'`, 'g'), "'Renamed'");
    const again = await load(path, new TextEncoder().encode(text));
    const refs = [...(again.model.authorRefs?.values() ?? [])].flat();
    expect(refs.length).toBeGreaterThan(0);
    const kept = authorRefsOf(refs, SCHEMA);
    // the discipline system of the schema is recognised as ours by its name; MasterFormat, which an author may use too, is not guessed at
    expect(kept.every((r) => r.system.toLowerCase() === 'masterformat')).toBe(true);
    expect(kept.length).toBeLessThan(refs.length);
  });
});

// ---------------------------------------------------------------- the whole pipeline over the fixture

describe('rules, facets and the vote over the fixture', () => {
  async function run() {
    const { model } = await load(FIX);
    const inputs = buildInputs(model, model.elements.map((e) => e.id));
    const cls = await classifyInputs(inputs, { schema });
    const wall = gidOf(model, 'IfcWall');
    // the geometry says: the wall is on the envelope (the file says IsExternal = false)
    const info = (i: { id: string }) => (i.id === wall ? { placementGeo: { exposure: 'BOUNDARY' as const, confidence: 0.9, rationale: 'outside face is open' } } : {});
    const fr = await classifyFacets(inputs, { schema, info });
    return { model, inputs, cls, fr, wall, info };
  }
  const factsOf = (r: Awaited<ReturnType<typeof run>>, gid: string): ElementFacts => ({
    input: r.inputs.find((i) => i.id === gid)!, refs: authorRefsOf(r.model.authorRefs?.get(gid), schema),
    result: r.cls.results.find((x) => x.id === gid) ?? null, facets: r.fr.results.get(gid) ?? {}, info: r.info({ id: gid }),
  });

  it('first mode: our answer stays, the conflicts are marked in the facet sets (and so in the xrc fields and the written properties)', async () => {
    const r = await run();
    const f = factsOf(r, r.wall);
    const set = applyToFacets(f, { schema }, 'first');
    // answer as the chain gave it: the geometry won over the property
    expect(set.Placement).toMatchObject({ code: 'BOUNDARY', source: 'geometry' });
    expect(set.Placement!.fields).toMatchObject({ Conflict: true, AuthorValue: 'false', AuthorSource: 'Pset_WallCommon.IsExternal' });
    // the author's classification says timber, the IfcMaterial association says concrete: both kept, the conflict is on the Material set
    expect(set.Material).toMatchObject({ code: 'CONCRETE' });
    expect(set.Material!.fields).toMatchObject({ Conflict: true, AuthorValue: 'Ss_25_10_30 Timber framed wall systems', AuthorSource: 'Uniclass 2015 Ss_25_10_30' });
    const props = facetSetProperties(set);
    expect(props['XR_Placement.Conflict']).toBe(true);
    expect(props['XR_Placement.AuthorValue']).toBe('false');
    expect(props['XR_Material.AuthorSource']).toBe('Uniclass 2015 Ss_25_10_30');
    // a facet without a conflict has none of the fields
    expect(Object.keys(facetProperties(set.Orientation ?? set.Material!)).some((k) => /^XR_Orientation\.(Conflict|Author)/.test(k))).toBe(false);
    expect(set.Trade!.fields['Conflict']).toBe(true); // the author's classification says timber, the rules say concrete
  });

  it('consensus mode: the sources vote, a strong disagreement needs review; the answer of first mode is not touched by a vote that agrees', async () => {
    const r = await run();
    const f = factsOf(r, r.wall);
    const first = applyToFacets(f, { schema }, 'first');
    const cons = applyToFacets(f, { schema }, 'consensus');
    // the property (INT 0.9) and the geometry (BOUNDARY 0.9) tie: the file's own value, first voted, wins, and the facet needs review
    expect(first.Placement!.code).toBe('BOUNDARY');
    expect(cons.Placement).toMatchObject({ code: 'INT', needsReview: true });
    expect(cons.Placement!.rationale).toMatch(/^consensus of 2 sources/);
    // concrete (association 0.92) against timber (author 0.64): concrete, with a conflict
    expect(cons.Material).toMatchObject({ code: 'CONCRETE', needsReview: true });
    const c = consensusFor(f, { schema }, 'Material')!;
    expect(c.conflict).toBe(true);
    expect(c.support['CONCRETE']).toBeGreaterThan(c.support['TIMBER']!);
    // the loaded-bearing property and the rule agree: no conflict field for it
    expect(cons.Placement!.fields['LoadBearingConflict']).toBeUndefined();
  });

  it('the main code: an author reference that maps votes; it is recorded in both modes and changes the answer only in consensus mode', async () => {
    const r = await run();
    const wall = r.wall;
    const f = factsOf(r, wall);
    const first = applyToResult(f, { schema }, 'first')!;
    // the rules say STR for this concrete wall, the author's Uniclass code maps to ARC: recorded as a conflict, answer unchanged
    expect(f.result!.discipline.code).toBe('STR');
    expect(first.author).toEqual({ code: 'Ss_25_10_30', system: 'Uniclass 2015', conflict: true });
    expect(first.discipline.code).toBe('STR');
    // a reference that disagrees (a test map gives it the full exact weight)
    const map: AuthorMap = { schema: 'xray-classify-author-map/1', systems: [{ id: 't', match: 'testlist', rules: [{ prefix: 'e1', discipline: 'ELE', trust: 1 }] }] };
    const f2: ElementFacts = { ...f, refs: [{ system: 'testlist', code: 'E1', name: 'Switchgear' }] };
    const keep = applyToResult(f2, { schema, map }, 'first')!;
    expect(keep.discipline.code).toBe(f.result!.discipline.code);
    expect(keep.author).toMatchObject({ code: 'E1', conflict: true });
    const cons = applyToResult(f2, { schema, map }, 'consensus')!;
    expect(cons.needsReview).toBe(true);
    expect(cons.author!.conflict).toBe(true);
    expect(collectEvidence(f2, { schema, map }, ['Classification']).get('Classification')!.map((e) => e.kind)).toEqual(['author-ref', 'rule']);
  });

  it('an unmapped reference shows as text with weight 0 and does not change anything', async () => {
    const r = await run();
    const beam = gidOf(r.model, 'IfcBeam');
    const f = factsOf(r, beam);
    const e = collectEvidence(f, { schema }, ['Classification']).get('Classification')!.find((x) => x.kind === 'author-ref')!;
    expect(e).toMatchObject({ code: null, weight: 0, unmapped: true, label: '23-17 11 13 Some product' });
    expect(applyToResult(f, { schema }, 'consensus')).toBe(f.result);
  });

  it('a human decision is never voted on', async () => {
    const r = await run();
    const f = factsOf(r, r.wall);
    const human = { ...f.facets!.Placement!, code: 'EXT', label: 'Exterior', source: 'human', needsReview: false, fields: { ...f.facets!.Placement!.fields } } as FacetResult;
    const manual = { ...f.facets!.Material!, source: 'manual' } as FacetResult;
    const facets = { ...f.facets!, Placement: human, Material: manual };
    expect(applyToFacets({ ...f, facets }, { schema }, 'consensus').Placement).toBe(human);
    expect(applyToFacets({ ...f, facets }, { schema }, 'consensus').Material).toBe(manual);
    const confirmed = { ...f.result!, source: 'confirmed' as const };
    expect(applyToResult({ ...f, result: confirmed }, { schema }, 'consensus')).toBe(confirmed);
    // but the disagreement with the file is still reportable
    expect(conflictsOf({ ...f, facets }, { schema }).some((c) => c.question === 'Placement' && c.ourCode === 'EXT')).toBe(true);
  });

  it('the batch core takes the mode and the references (as the ledger re-derive does)', async () => {
    const { model } = await load(FIX);
    const src = createModelSource(model.elements, { storeys: model.storeys, relations: model.relations, authorRefs: model.authorRefs! });
    const a = await classifyModel(src, { schema, facets: ['discipline', 'Material'], answerMode: 'first' });
    const legacy = await classifyModel(src, { schema, facets: ['discipline', 'Material'] });
    const b = await classifyModel(src, { schema, facets: ['discipline', 'Material'], answerMode: 'consensus' });
    const wall = gidOf(model, 'IfcWall');
    expect(a.results.find((x) => x.id === wall)!.author?.code).toBe('Ss_25_10_30');
    expect(a.facets.get(wall)!.Material!.fields['Conflict']).toBe(true);
    expect(b.facets.get(wall)!.Material!.needsReview).toBe(true);
    // no mode given: the same as first, as in the viewer (so the command line, the viewer and a ledger re-derive agree)
    expect(legacy.results.find((x) => x.id === wall)!.author?.code).toBe('Ss_25_10_30');
    expect(legacy.facets.get(wall)!.Material!.fields['Conflict']).toBe(true);
    // without references nothing is added
    const plain = await classifyModel(createModelSource(model.elements, { storeys: model.storeys, relations: model.relations }), { schema, facets: ['discipline'] });
    expect(plain.results.every((x) => x.author === undefined)).toBe(true);
  });
});

describe('the answer mode setting', () => {
  it('first is the default and is left out of the settings, so that nothing recorded before changes', () => {
    expect('answerMode' in toSettings(defaultDraft())).toBe(false);
    const ok = validateSettings({ answerMode: 'consensus' });
    expect(ok.errors).toEqual([]);
    expect(ok.settings.answerMode).toBe('consensus');
    const back = validateSettings({ ...ok.settings, answerMode: 'first' });
    expect('answerMode' in back.settings).toBe(false);
    expect(validateSettings({ answerMode: 'bogus' }).errors.join(' ')).toMatch(/answerMode/);
  });
});

describe('the evidence host registry', () => {
  it('holds the registered host and gives back the one it replaced', () => {
    const h = { evidenceOf: () => [], consensusOf: () => null };
    const prev = setEvidenceHost(h);
    expect(getEvidenceHost()).toBe(h);
    setEvidenceHost(prev);
  });
});

describe('the writer', () => {
  it('writes AuthorCode, AuthorSystem and Conflict of the classification set only where the result has an author reference', () => {
    const base = syntheticResult('g1', 0);
    const plain = elementProps({ expressId: 1, globalId: 'g1', result: base } as never, SCHEMA, '4' as never, { includeReviewers: false, includeCleanupMarks: false, scope: 'all', toolVersion: 't' });
    expect(plain.classification.some((p) => p.name === 'AuthorCode')).toBe(false);
    const withAuthor = elementProps({ expressId: 1, globalId: 'g1', result: { ...base, author: { code: 'Ss_25_10_30', system: 'Uniclass 2015', conflict: true } } } as never, SCHEMA, '4' as never, { includeReviewers: false, includeCleanupMarks: false, scope: 'all', toolVersion: 't' });
    expect(withAuthor.classification.filter((p) => ['AuthorCode', 'AuthorSystem', 'Conflict'].includes(p.name)).map((p) => [p.name, p.value])).toEqual([['AuthorCode', 'Ss_25_10_30'], ['AuthorSystem', 'Uniclass 2015'], ['Conflict', true]]);
  });
});
