// The decisions file (.xrd.json): build, serialize, parse, check and merge; stale detection when an element changes; applying to a package;
// the viewer side (a package opens as proposals, the walk's decisions export as a decisions file); privacy. No browser, no IFC reader: the
// sidecar of FZK-Haus and the golden review package of the CLI test.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { ClassifyService } from '../src/classify';
import type { DecisionEvent, DecisionPersistence, KeyValueStorage, ReviewCommit, ReviewPersistence } from '../src/classify';
import { SignatureContext } from '../src/classify/decisionSig';
import { ReviewPackageSession } from '../src/classify/reviewPackage';
import { applyToPackage, elementSigKey, packageFromDecisions } from '../src/classify/xrdApply';
import { buildXrd, checkXrd, mergeXrd, parseXrd, serializeXrd, XRD_SCHEMA_ID } from '../src/classify/xrdFile';
import type { XrdDecision } from '../src/classify/xrdFile';
import { checkPackage } from '../src/classify/xrcPackage';
import type { XrcPackage } from '../src/classify/xrcPackage';
import { disciplineResult, facetSets } from '../src/classify/xrcLoad';
import { defaultSchema } from '../src/classify/schema';
import { MemoryStorage } from '../src/selectionSets';
import type { SceneModel } from '../src/types';
import { offFacets, sidecarModel } from './classify-helpers';

const kv = (m: MemoryStorage): KeyValueStorage => m as unknown as KeyValueStorage;
const PKG_TEXT = readFileSync(fileURLToPath(new URL('./fixtures/xray-classify-fzk-rules.xrc.json', import.meta.url)), 'utf8');
const pkg = (): XrcPackage => JSON.parse(PKG_TEXT) as XrcPackage;
const FILE = 'AC20-FZK-Haus.ifc';
const T0 = '2026-12-01T09:00:00Z';

const dec = (o: Partial<XrdDecision> & Pick<XrdDecision, 'globalId' | 'facet' | 'action'>): XrdDecision => ({ at: T0, file: FILE, code: null, fields: {}, scope: 'element', note: null, ...o });
const needs = (p: XrcPackage, facet: string): XrcPackage['elements'] => p.elements.filter((e) => e.facets[facet]?.needsReview);

describe('the decisions file', () => {
  const base: XrdDecision[] = [
    dec({ globalId: 'B', facet: 'Trade', action: 'accept', code: 'CONC', at: '2026-12-01T09:00:02Z' }),
    dec({ globalId: 'A', facet: 'Trade', action: 'change', code: 'MASON', fields: { z: 1, a: 'x' }, at: '2026-12-01T09:00:01Z', note: 'brick', sig: { v: 1, a: 'abc', p: null, st: { name: 'EG', elevation: 0 } } }),
    dec({ globalId: 'A', facet: 'Discipline', action: 'unsure', at: '2026-12-01T09:00:03Z' }),
  ];
  const make = (decisions: readonly XrdDecision[], extra: object = {}) => buildXrd({ package: { sha256: 'p'.repeat(64), models: [{ file: FILE, sha256: 'm'.repeat(64) }] }, started: T0, tool: 'test', decisions, ...extra });

  it('round trips: build, serialize, parse, serialize gives the same bytes', () => {
    const text = serializeXrd(make(base));
    expect(text.endsWith('}\n')).toBe(true);
    const back = parseXrd(text);
    expect(back.errors).toEqual([]);
    expect(serializeXrd(back.file!)).toBe(text);
    expect(back.file!.schema).toBe(XRD_SCHEMA_ID);
    expect(back.file!.decisions[0]).toMatchObject({ globalId: 'A', facet: 'Trade', action: 'change', code: 'MASON', fields: { a: 'x', z: 1 }, note: 'brick', sig: { a: 'abc' } });
    expect(Object.keys(back.file!.decisions[0]!.fields)).toEqual(['a', 'z']);
  });

  it('gives byte-identical output for the same decisions in any order', () => {
    expect(serializeXrd(make([...base].reverse()))).toBe(serializeXrd(make(base)));
    expect(JSON.parse(serializeXrd(make(base))).session).toEqual({ started: T0, tool: 'test', reviewer: null });
  });

  it('checks the schema, the actions, the codes and the fields', () => {
    const ok = JSON.parse(serializeXrd(make(base)));
    expect(checkXrd(ok)).toEqual([]);
    expect(checkXrd(null)).toHaveLength(1);
    expect(checkXrd({ ...ok, schema: 'other/1' }).join()).toMatch(/schema/);
    const bad = (d: object) => checkXrd({ ...ok, decisions: [{ ...ok.decisions[0], ...d }] }).join();
    expect(bad({ action: 'maybe' })).toMatch(/action/);
    expect(bad({ code: null })).toMatch(/needs a "code"/);
    expect(bad({ at: 'yesterday' })).toMatch(/"at"/);
    expect(bad({ fields: { a: [1] } })).toMatch(/field "a"/);
    expect(bad({ scope: 'signature' })).toMatch(/needs "signature"/);
    expect(parseXrd('{nope').errors[0]).toMatch(/JSON/);
    expect(parseXrd({ ...ok, decisions: 3 }).file).toBeNull();
  });

  it('merges: the latest decision of an item wins in a file, equal ones merge, different ones conflict unless preferred', () => {
    const a = make([dec({ globalId: 'A', facet: 'Trade', action: 'accept', code: 'CONC', at: '2026-12-01T09:00:00Z' }), dec({ globalId: 'A', facet: 'Trade', action: 'change', code: 'MASON', at: '2026-12-01T09:05:00Z' }), dec({ globalId: 'B', facet: 'Trade', action: 'accept', code: 'ROOF' })]);
    const b = make([dec({ globalId: 'A', facet: 'Trade', action: 'change', code: 'MASON', at: '2026-12-01T09:07:00Z' }), dec({ globalId: 'B', facet: 'Trade', action: 'change', code: 'GLAZ' })]);
    const m = mergeXrd([a, b]);
    expect(m.decisions.map((d) => [d.globalId, d.code])).toEqual([['A', 'MASON']]);
    expect(m.decisions[0]!.at).toBe('2026-12-01T09:07:00Z');
    expect(m.conflicts).toHaveLength(1);
    expect(m.conflicts[0]).toMatchObject({ globalId: 'B', facet: 'Trade' });
    expect(m.conflicts[0]!.decisions.map((x) => x.from)).toEqual([0, 1]);
    const p = mergeXrd([a, b], { prefer: 1 });
    expect(p.conflicts).toEqual([]);
    expect(p.decisions.find((d) => d.globalId === 'B')!.code).toBe('GLAZ');
  });

  it('writes a reviewer only with the explicit opt-in, and parse keeps nothing else', () => {
    expect(make(base, { reviewer: 'Rita', includeReviewer: false }).session.reviewer).toBeNull();
    expect(make(base, { reviewer: 'Rita' }).session.reviewer).toBeNull();
    expect(serializeXrd(make(base, { reviewer: 'Rita' }))).not.toContain('Rita');
    expect(make(base, { reviewer: 'Rita', includeReviewer: true }).session.reviewer).toBe('Rita');
    const raw = JSON.parse(serializeXrd(make(base)));
    raw.apiKey = 'sk-secret-1234567890'; raw.decisions[0].token = 'secret';
    expect(serializeXrd(parseXrd(raw).file!)).not.toContain('secret');
  });
});

describe('stale decisions', () => {
  const model = sidecarModel('fzk-haus');
  const sigs = (m: Pick<SceneModel, 'elements' | 'storeys' | 'relations' | 'originShift'>, file = FILE): Map<string, ReturnType<SignatureContext['of']>> => {
    const c = new SignatureContext(m);
    return new Map(m.elements.map((e) => [elementSigKey(file, e.globalId), c.of(e)]));
  };

  it('applies a decision while the element is as it was and finds it stale after the element changes', () => {
    const p = pkg();
    const then = sigs(model);
    const [a, b, c] = needs(p, 'Trade');
    const mk = (gid: string, code: string) => dec({ globalId: gid, facet: 'Trade', action: 'change', code, sig: then.get(elementSigKey(FILE, gid)) });
    const decisions = [mk(a!.globalId, 'MASON'), mk(b!.globalId, 'MASON'), mk(c!.globalId, 'MASON')];

    const same = applyToPackage(p, decisions, [], { signatures: then });
    expect(same.report).toMatchObject({ decisions: 3, applied: 3, stale: 0, unknown: 0 });

    // the second element's name and the third element's storey property change
    const edited = JSON.parse(JSON.stringify(model, (_k, v) => (v instanceof Map ? undefined : v))) as SceneModel;
    edited.elements = edited.elements.map((e) => (e.globalId === b!.globalId ? { ...e, name: `${e.name ?? ''} renamed` } : e));
    const now = sigs(edited);
    const after = applyToPackage(p, decisions, [], { signatures: now });
    expect(after.report).toMatchObject({ applied: 2, stale: 1, unknown: 0 });
    expect(after.report.staleItems[0]).toMatchObject({ globalId: b!.globalId, facet: 'Trade' });
    expect(after.report.staleItems[0]!.reason).toMatch(/attributes/);
    expect(after.package.elements.find((e) => e.globalId === b!.globalId)!.facets['Trade']!.source).toBe('rule');
    expect(after.package.elements.find((e) => e.globalId === a!.globalId)!.facets['Trade']).toMatchObject({ code: 'MASON', source: 'manual', confidence: 1, needsReview: false });
  });

  it('an accept of a code that the package no longer proposes is stale; unknown elements, facets and signatures are counted', () => {
    const p = pkg();
    const [a] = needs(p, 'Trade');
    const cur = a!.facets['Trade']!.code;
    const r = applyToPackage(p, [
      dec({ globalId: a!.globalId, facet: 'Trade', action: 'accept', code: cur === 'GLAZ' ? 'ROOF' : 'GLAZ' }),
      dec({ globalId: 'NOPE0000000000000000A', facet: 'Trade', action: 'accept', code: 'ROOF' }),
      dec({ globalId: a!.globalId, facet: 'ClassRepair', action: 'accept', code: 'X', scope: 'element' }),
      dec({ globalId: a!.globalId, facet: 'Trade', action: 'accept', code: cur, scope: 'signature', signature: 's9999' }),
    ]);
    expect(r.report).toMatchObject({ decisions: 4, applied: 0, stale: 1, unknown: 3 });
  });

  it('applies unsure and reject as a flag that keeps the machine value, and sets values by signature', () => {
    const p = pkg();
    const multi = p.signatures.find((s) => s.elements > 1)!;
    const members = p.elements.filter((e) => e.signature === multi.id);
    const rep = members[0]!;
    const code = rep.facets['Discipline']!.code;
    const r = applyToPackage(p, [
      dec({ globalId: rep.globalId, facet: 'Discipline', action: 'accept', code, scope: 'signature', signature: multi.id }),
      dec({ globalId: needs(p, 'Trade')[0]!.globalId, facet: 'Trade', action: 'unsure' }),
    ]);
    expect(r.report).toMatchObject({ applied: 2, flagged: 1 });
    for (const m of members) expect(r.package.elements.find((e) => e.globalId === m.globalId)!.facets['Discipline']).toMatchObject({ source: 'manual', needsReview: false, confidence: 1 });
    const un = r.package.elements.find((e) => e.globalId === needs(p, 'Trade')[0]!.globalId)!.facets['Trade']!;
    expect(un).toMatchObject({ needsReview: true, flag: 'unsure' });
    expect(un.source).not.toBe('manual');
    expect(r.package.stats.needsReview).toBe(p.elements.filter((e) => Object.values(e.facets).some((v) => v.needsReview)).length - members.filter((m) => Object.values(m.facets).filter((v) => v.needsReview).length === 1 && m.facets['Discipline']!.needsReview).length);
    expect(checkPackage(r.package)).toEqual([]);
  });

  it('builds a package from the decisions alone', () => {
    const base = pkg();
    const d = [dec({ globalId: 'G1', facet: 'Trade', action: 'accept', code: 'CONC' }), dec({ globalId: 'G2', facet: 'Trade', action: 'unsure' })];
    const mini = packageFromDecisions(d, base.models, base);
    expect(mini.elements.map((e) => e.globalId)).toEqual(['G1']);
    const r = applyToPackage(mini, d);
    expect(r.report).toMatchObject({ applied: 1, unknown: 1 });
    expect(checkPackage(r.package)).toEqual([]);
  });
});

describe('a review package in the viewer', () => {
  function memoryReview(): ReviewPersistence {
    const saved = new Map<string, ReviewCommit[]>();
    return { load: async (fp) => JSON.parse(JSON.stringify(saved.get(fp) ?? [])) as ReviewCommit[], save: async (fp, _i, commits) => { saved.set(fp, JSON.parse(JSON.stringify(commits)) as ReviewCommit[]); return { where: 'indexeddb' as const }; } };
  }
  function memoryDecisions(): DecisionPersistence {
    const saved: DecisionEvent[] = [];
    return { loadAll: async () => saved, append: async (events) => { saved.push(...events); return { where: 'indexeddb' as const }; } };
  }
  async function open(): Promise<{ svc: ClassifyService; session: ReviewPackageSession; model: SceneModel }> {
    const model = sidecarModel('fzk-haus');
    const svc = new ClassifyService({ storage: kv(new MemoryStorage()), keyStorages: { session: kv(new MemoryStorage()), local: kv(new MemoryStorage()) }, reviewPersistence: memoryReview(), decisionPersistence: memoryDecisions() });
    svc.setModel(model, FILE);
    offFacets(svc);
    await svc.review.ready;
    return { svc, session: new ReviewPackageSession(svc, 'viewer test'), model };
  }

  it('loads as proposals: the package values are results that need review, not decisions', async () => {
    const { svc, session } = await open();
    const r = await session.open(PKG_TEXT, { modelHashes: new Map([[FILE, pkg().models[0]!.sha256]]), now: new Date(T0) });
    expect(r).toMatchObject({ ok: true, found: 82, notFoundCount: 0, unmapped: 0 });
    expect(r.proposals).toBeGreaterThan(82);
    expect(r.sha256).toMatch(/^[0-9a-f]{64}$/);
    const p = pkg();
    const e = needs(p, 'Discipline')[0]!;
    const res = svc.store.get(e.globalId)!;
    expect(res.discipline.code).toBe(e.facets['Discipline']!.code);
    expect(res.needsReview).toBe(true);
    expect(['confirmed', 'corrected', 'manual']).not.toContain(res.source);
    expect(svc.review.decision(e.globalId)).toBeNull();
    expect(svc.facetsOf(e.globalId)['Trade']?.code).toBe(e.facets['Trade']?.code);
    expect(session.current).toMatchObject({ elements: 82 });
    expect(session.buildDecisions()!.decisions).toEqual([]);
  });

  it('refuses a model with another hash unless forced, and counts the elements it does not find', async () => {
    const { svc, session } = await open();
    const other = new Map([[FILE, 'f'.repeat(64)]]);
    const r = await session.open(PKG_TEXT, { modelHashes: other });
    expect(r).toMatchObject({ ok: false, needsForce: true, mismatches: [{ file: FILE, actual: 'f'.repeat(64) }] });
    expect(svc.results()).toHaveLength(0);
    expect(session.current).toBeNull();
    const p = pkg();
    p.elements[0]!.globalId = 'GONE00000000000000000';
    const forced = await session.open(JSON.stringify(p), { modelHashes: other, force: true });
    expect(forced).toMatchObject({ ok: true, found: 81, notFoundCount: 1, notFound: [`${FILE} / GONE00000000000000000`] });
    expect((await session.open('{}')).ok).toBe(false);
    expect((await session.open('nope')).error).toMatch(/JSON/);
  });

  it('exports the decisions of the walk as the expected .xrd.json, with no reviewer name unless opted in', async () => {
    const { svc, session } = await open();
    await session.open(PKG_TEXT, { now: new Date(T0) });
    svc.review.setReviewer('Rita Reviewer');
    const p = pkg();
    const [first, third] = needs(p, 'Discipline');
    const second = p.elements.find((e) => e.facets['Discipline']!.code !== 'STR' && e !== first && e !== third)!;
    const trade = p.elements.find((e) => e.facets['Trade'] && e.facets['Trade'].code !== 'MASON')!;
    svc.review.propose([first!.globalId], { action: 'confirm', item: 'a' });
    svc.review.propose([second!.globalId], { action: 'correct', codes: { discipline: 'STR', subDiscipline: 'BRC', masterformat: '05' }, item: 'b', comment: 'steel' });
    svc.review.propose([third!.globalId], { action: 'confirm', item: 'c', unsure: true });
    svc.review.proposeFacet({ id: 'Trade', family: 'facet' }, trade.globalId, { action: 'correct', code: 'MASON', item: 'd' });
    svc.review.commit('walk', { id: 'c1', now: new Date('2026-12-01T09:10:00Z') });
    // a later change of the same item wins; a revert is no decision
    svc.review.propose([first!.globalId], { action: 'correct', codes: { discipline: 'ARC' }, item: 'e' });
    svc.review.commit('again', { id: 'c2', now: new Date('2026-12-01T09:20:00Z') });
    await new Promise((r) => setTimeout(r, 5));
    const before = new Map(parseXrd(session.exportDecisions()).file!.decisions.map((d) => [`${d.globalId}|${d.facet}`, d]));
    expect(before.get(`${third!.globalId}|Discipline`)).toMatchObject({ action: 'unsure', code: null, fields: {} });
    expect(before.get(`${trade.globalId}|Trade`)).toMatchObject({ action: 'change', code: 'MASON' });
    expect(before.get(`${second.globalId}|Discipline`)).toMatchObject({ action: 'change', code: 'STR' });
    svc.review.revert('c1', 'undo', { id: 'c3', now: new Date('2026-12-01T09:30:00Z') });
    svc.review.propose([second!.globalId], { action: 'correct', codes: { discipline: 'STR', subDiscipline: 'BRC', masterformat: '05' }, item: 'f', comment: 'steel' });
    svc.review.commit('redo', { id: 'c4', now: new Date('2026-12-01T09:40:00Z') });
    await new Promise((r) => setTimeout(r, 5));

    const text = session.exportDecisions();
    expect(text).toBe(session.exportDecisions());
    expect(text).not.toContain('Rita');
    const f = parseXrd(text).file!;
    expect(f.package).toEqual({ sha256: session.current!.sha256, models: [{ file: FILE, sha256: p.models[0]!.sha256 }] });
    expect(f.session).toEqual({ started: '2026-12-01T09:00:00.000Z', tool: 'viewer test', reviewer: null });
    const by = new Map(f.decisions.map((d) => [`${d.globalId}|${d.facet}`, d]));
    expect(by.get(`${first!.globalId}|Discipline`)).toMatchObject({ action: 'change', code: 'ARC', scope: 'element', file: FILE });
    expect(by.get(`${second!.globalId}|Discipline`)).toMatchObject({ action: 'change', code: 'STR', fields: { MasterFormatDivision: '05', SubDiscipline: 'BRC' }, note: 'steel' });
    expect(by.get(`${third!.globalId}|Discipline`)).toBeUndefined();
    expect(by.get(`${trade.globalId}|Trade`)).toBeUndefined();
    expect(f.decisions.every((d) => d.sig && d.sig.v === 1)).toBe(true);
    expect(parseXrd(session.exportDecisions({ reviewerNames: true })).file!.session.reviewer).toBe('Rita Reviewer');

    // the decisions apply to the package they were made on
    const r = applyToPackage(p, f.decisions);
    expect(r.report).toMatchObject({ decisions: f.decisions.length, applied: f.decisions.length, stale: 0, unknown: 0 });
  });

  it('turns a package element into the results the classifier and the IFC save use', () => {
    const p = pkg();
    const e = p.elements.find((x) => x.facets['Trade'] && x.facets['Orientation'])!;
    const r = disciplineResult(e, defaultSchema())!;
    expect(r.discipline.code).toBe(e.facets['Discipline']!.code);
    const sets = facetSets(e, sidecarFacetDefs());
    expect(sets.facets['Trade']!.label).not.toBe('');
    expect(sets.facets['Orientation']!.fields).toEqual(e.facets['Orientation']!.fields);
  });
});

import { facetDefs } from '../src/classify/schema';
function sidecarFacetDefs() { return facetDefs(defaultSchema()); }
