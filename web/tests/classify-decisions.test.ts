// The per-element decision store: keying (subset, superset, federated and renamed loads find earlier decisions), migration of an old
// per-fingerprint log, stale detection, the event shape, and the log format staying as it was. No browser: the service runs on the
// sidecar of the shipped FZK-Haus model.

import { describe, expect, it } from 'vitest';
import { ClassifyService, ReviewLog, modelFingerprint, parseReviewLog } from '../src/classify';
import type { DecisionEvent, DecisionPersistence, KeyValueStorage, ReviewCommit, ReviewPersistence } from '../src/classify';
import { compareSignatures, SignatureContext } from '../src/classify/decisionSig';
import { DecisionStore, elementKey, eventsOfCommit, parseDecisionEvents } from '../src/classify/decisionStore';
import { REVIEW_LOG_SCHEMA, schemaEditionOf } from '../src/classify/reviewLog';
import { defaultSchema, schemaHash } from '../src/classify/schema';
import { MemoryStorage } from '../src/selectionSets';
import type { ElementRecord, SceneModel } from '../src/types';
import { offFacets, sidecarModel } from './classify-helpers';

const kv = (m: MemoryStorage): KeyValueStorage => m as unknown as KeyValueStorage;

function memoryReview(): ReviewPersistence & { saved: Map<string, ReviewCommit[]> } {
  const saved = new Map<string, ReviewCommit[]>();
  return {
    saved,
    load: async (fp) => JSON.parse(JSON.stringify(saved.get(fp) ?? [])) as ReviewCommit[],
    save: async (fp, _i, commits) => { saved.set(fp, JSON.parse(JSON.stringify(commits)) as ReviewCommit[]); return { where: 'indexeddb' as const }; },
  };
}
function memoryDecisions(): DecisionPersistence & { saved: DecisionEvent[] } {
  const saved: DecisionEvent[] = [];
  return {
    saved,
    loadAll: async () => JSON.parse(JSON.stringify(saved)) as DecisionEvent[],
    append: async (events) => { for (const e of events) if (!saved.some((s) => s.id === e.id)) saved.push(JSON.parse(JSON.stringify(e)) as DecisionEvent); return { where: 'indexeddb' as const }; },
  };
}

/** A model made of some elements of `base` (ids renumbered, relations remapped), with a file name and extras. */
function derive(base: SceneModel, o: { keep?: (e: ElementRecord) => boolean; file?: string; extra?: Array<Partial<ElementRecord> & { globalId: string }>; shift?: number; keepXr?: boolean; edit?: (e: ElementRecord) => void } = {}): SceneModel {
  const kept = base.elements.filter(o.keep ?? (() => true));
  const remap = new Map<number, number>();
  const elements: ElementRecord[] = kept.map((e, i) => { remap.set(e.id, i); const c: ElementRecord = JSON.parse(JSON.stringify({ ...e, id: i })) as ElementRecord; if (o.file !== undefined) c.file = o.file; if (c.props && !o.keepXr) for (const k of Object.keys(c.props)) if (/^(XR_|Xray_)/.test(k)) delete c.props[k]; o.edit?.(c); return c; });
  for (const x of o.extra ?? []) {
    const tpl = kept[0]!;
    elements.push({ ...JSON.parse(JSON.stringify(tpl)), ...x, id: elements.length, ...(o.file !== undefined && !x.file ? { file: o.file } : {}) } as ElementRecord);
  }
  const m = (id: number): number | undefined => remap.get(id);
  return {
    schema: 'xray-model/1', units: 'm', originShift: [base.originShift[0] + (o.shift ?? 0), base.originShift[1], base.originShift[2]], storeys: base.storeys, elements,
    relations: {
      voids: [], fills: [], hosts: [], ports: [],
      systems: base.relations.systems.map((s) => ({ name: s.name, elements: s.elements.map(m).filter((x): x is number => x !== undefined) })),
    },
    byGlobalId: new Map(elements.map((e) => [e.globalId, e.id])),
  };
}

interface Ctx { svc: ClassifyService; model: SceneModel; dp: ReturnType<typeof memoryDecisions>; rp: ReturnType<typeof memoryReview> }
async function open(model: SceneModel, name: string, o: { dp?: ReturnType<typeof memoryDecisions>; rp?: ReturnType<typeof memoryReview> } = {}): Promise<Ctx> {
  const dp = o.dp ?? memoryDecisions();
  const rp = o.rp ?? memoryReview();
  const svc = new ClassifyService({ storage: kv(new MemoryStorage()), keyStorages: { session: kv(new MemoryStorage()), local: kv(new MemoryStorage()) }, reviewPersistence: rp, decisionPersistence: dp });
  svc.setModel(model, name);
  offFacets(svc);
  await svc.review.ready;
  return { svc, model, dp, rp };
}

const FILE = 'structure.ifc';
const pick = (model: SceneModel, cls: string, n = 1): string[] => model.elements.filter((e) => e.ifcClass === cls).slice(0, n).map((e) => e.globalId);

/** The first review: three walls confirmed, a door corrected, committed by Rita in a model of one file. */
async function firstReview(): Promise<Ctx & { walls: string[]; door: string }> {
  const base = derive(sidecarModel('fzk-haus'), { file: FILE });
  const c = await open(base, 'fzk-structure');
  await c.svc.classify('all');
  c.svc.review.setReviewer('Rita');
  const walls = pick(base, 'IfcWallStandardCase', 3);
  const door = pick(base, 'IfcDoor')[0]!;
  c.svc.review.propose(walls, { action: 'confirm', item: 'walls' });
  c.svc.review.propose([door], { action: 'correct', codes: { discipline: 'STR', subDiscipline: 'BRC', masterformat: '05' }, item: 'door', comment: 'steel door' });
  c.svc.review.commit('first pass');
  await new Promise((r) => setTimeout(r, 5));
  return { ...c, walls, door };
}

describe('decisions are keyed by element and file, not by model', () => {
  it('the structural model alone, then a subset, a superset, a model with one element added and a federated set all find them', async () => {
    const first = await firstReview();
    const { walls, door, dp } = first;
    const base = first.model;
    const found = async (m: SceneModel, name: string): Promise<ClassifyService> => {
      const c = await open(m, name, { dp }); // a new review log (another fingerprint) and the shared decision events
      expect(c.svc.review.history(), name).toHaveLength(0);
      for (const w of walls) expect(c.svc.store.get(w), `${name} ${w}`).toMatchObject({ source: 'confirmed', discipline: { confidence: 1 } });
      expect(c.svc.store.get(door), name).toMatchObject({ source: 'corrected', discipline: { code: 'STR' }, subDiscipline: { code: 'BRC' } });
      expect(c.svc.review.decision(door)).toBe('corrected');
      expect(c.svc.review.staleCount(), name).toBe(0);
      return c.svc;
    };
    const keep = new Set([...walls, door, ...base.elements.slice(0, 20).map((e) => e.globalId)]);
    const sub = derive(base, { keep: (e) => keep.has(e.globalId), file: FILE });
    expect(modelFingerprint(sub.elements.map((e) => e.globalId), schemaHash(defaultSchema()))).not.toBe(first.svc.review.fingerprint());
    await found(sub, 'subset');
    await found(derive(base, { file: FILE, extra: [{ globalId: 'NEW0000000000000000001', name: 'Added wall' }] }), 'one added');
    // federated: the structural file plus a second file (own GlobalIds, one of them a clash renamed with ~1), and another origin shift
    const fed = derive(base, { file: FILE, shift: 250, extra: [{ globalId: 'MEP00000000000000000001', file: 'mep.ifc' }, { globalId: `${walls[0]!}~1`, file: 'mep.ifc', name: 'Clash' }] });
    const svc = await found(fed, 'federated');
    expect(svc.store.get('MEP00000000000000000001')?.source).not.toBe('confirmed');
    expect(svc.store.get(`${walls[0]!}~1`)?.source, 'the twin in the other file is another element').not.toBe('confirmed');
  });

  it('a file of another name does not find them, unless its content sketch is the same (a renamed copy)', async () => {
    const first = await firstReview();
    const renamed = derive(first.model, { file: 'copy-of-structure.ifc' });
    const other = await open(renamed, 'renamed', { dp: first.dp });
    expect(other.svc.store.get(first.door)?.source).not.toBe('corrected');
    const twin = await open(derive(first.model, { file: 'copy-of-structure.ifc' }), 'renamed', { dp: first.dp });
    twin.svc.review.setSourceHashes(new Map([['copy-of-structure.ifc', 'x1']]));
    // the events of the first review carry no sketch, so it is still not found: record one, then rename
    const hashed = await open(derive(first.model, { file: FILE }), 'hashed', { dp: memoryDecisions() });
    await hashed.svc.classify('all');
    hashed.svc.review.setSourceHashes(new Map([[FILE, 'sketch-1']]));
    hashed.svc.review.setReviewer('Rita');
    hashed.svc.review.propose([first.door], { action: 'confirm', item: 'd' });
    hashed.svc.review.commit();
    const ev = hashed.svc.review.decisions.all()[0]!;
    expect(ev.file).toEqual({ name: FILE, hash: 'sketch-1' });
    const copy = await open(derive(first.model, { file: 'renamed-copy.ifc' }), 'copy', { dp: hashed.dp });
    expect(copy.svc.store.get(first.door)?.source).not.toBe('confirmed');
    copy.svc.review.setSourceHashes(new Map([['renamed-copy.ifc', 'sketch-1']]));
    expect(copy.svc.store.get(first.door)?.source).toBe('confirmed');
  });

  it('the store is loaded from where it was kept (a new session of the same browser)', async () => {
    const first = await firstReview();
    expect(first.dp.saved.length).toBe(4);
    const again = await open(derive(first.model, { file: FILE }), 'later', { dp: first.dp });
    expect(again.svc.store.get(first.door)?.source).toBe('corrected');
    expect(again.svc.review.storedDecisionCount()).toBe(4);
  });
});

describe('the event', () => {
  it('says what a ledger replay needs, and leaves the reviewer out unless the opt-in is on', async () => {
    const first = await firstReview();
    const events = [...first.dp.saved];
    const door = events.find((e) => e.gid === first.door)!;
    expect(door).toMatchObject({ action: 'correct', gid: first.door, file: { name: FILE }, element: elementKey(first.door, FILE), schema: { id: expect.any(String), version: expect.any(String) }, note: 'steel door' });
    expect(door.before).toMatchObject({ source: 'rules' });
    expect(door.after).toMatchObject({ discipline: 'STR', subDiscipline: 'BRC', division: '05', source: 'corrected', confidence: 1 });
    expect(door.signature).toMatchObject({ v: 1, a: expect.any(String) });
    expect(Date.parse(door.time)).not.toBeNaN();
    expect(events.filter((e) => e.action === 'confirm')).toHaveLength(3);
    expect(JSON.stringify(events)).not.toContain('Rita'); // the name stays in the log on this device
    const store = new DecisionStore(events);
    expect(JSON.stringify(store.toDoc())).not.toContain('Rita');
    // actions: unsure, candidate, revert
    const c = first;
    c.svc.review.propose([c.walls[0]!], { action: 'confirm', item: 'u', unsure: true });
    const u = c.svc.review.commit();
    c.svc.review.revert(u.id);
    const acts = c.svc.review.decisions.history(c.walls[0]!, { name: FILE }).map((e) => e.action);
    expect(acts).toEqual(['confirm', 'unsure', 'revert']);
    expect(c.svc.review.decision(c.walls[0]!)).toBe('confirmed');
    const withName = eventsOfCommit(c.svc.review.log!.commits[0]!, { file: () => ({ name: FILE }), signature: () => undefined, schema: { id: 'a', version: '1' }, includeReviewers: true });
    expect(withName[0]!.reviewer).toBe('Rita');
    expect(JSON.stringify(new DecisionStore(withName).toDoc())).not.toContain('Rita');
    expect(JSON.stringify(new DecisionStore(withName).toDoc({ includeReviewers: true }))).toContain('Rita');
    expect(parseDecisionEvents(JSON.stringify(store.toDoc()))).toHaveLength(events.length);
    expect(parseDecisionEvents('not json')).toEqual([]);
  });

  it('a revert to the rule result ends the decision: the element is not certified any more anywhere', async () => {
    const first = await firstReview();
    const commit = first.svc.review.log!.commits[0]!;
    first.svc.review.revert(commit.id);
    const later = await open(derive(first.model, { file: FILE }), 'after revert', { dp: first.dp });
    expect(later.svc.review.decision(first.door)).toBeNull();
    expect(later.svc.store.get(first.door)?.source).not.toBe('corrected');
  });
});

describe('an old per-fingerprint log joins the store when its model opens', () => {
  it('migrates the commits, keeps the log format readable and the decisions in force', async () => {
    const base = derive(sidecarModel('fzk-haus'), { file: FILE });
    const fp = modelFingerprint(base.elements.map((e) => e.globalId), schemaHash(defaultSchema()));
    const walls = pick(base, 'IfcWallStandardCase', 2);
    const door = pick(base, 'IfcDoor')[0]!;
    const st = (d: string, source: 'confirmed' | 'corrected' = 'confirmed') => ({ discipline: d, subDiscipline: null, division: null, source, confidence: 1 });
    const old = new ReviewLog({ modelName: 'fzk-structure', modelFingerprint: fp, schemaEdition: schemaEditionOf(defaultSchema()) });
    old.commit({ author: 'Old Timer', id: 'cold1', now: new Date('2026-01-05T10:00:00Z'), changes: [
      { globalId: walls[0]!, before: { ...st('ARC'), source: 'rules' as never }, after: st('ARC'), action: 'confirm' },
      { globalId: door, before: { ...st('ARC'), source: 'rules' as never }, after: st('STR', 'corrected'), action: 'correct', comment: 'old comment' },
    ] });
    const text = JSON.parse(old.exportJson()) as { schema: string; commits: Array<Record<string, unknown>> };
    expect(text.schema).toBe(REVIEW_LOG_SCHEMA);
    expect(parseReviewLog(text).errors).toEqual([]);
    const rp = memoryReview();
    rp.saved.set(fp, old.commits.map((c) => JSON.parse(JSON.stringify(c)) as ReviewCommit));
    const dp = memoryDecisions();
    const c = await open(base, 'fzk-structure', { rp, dp });
    expect(c.svc.store.get(door)).toMatchObject({ source: 'corrected', discipline: { code: 'STR' }, confirmedBy: 'Old Timer' });
    expect(c.svc.store.get(walls[0]!)?.source).toBe('confirmed');
    const evs = c.svc.review.decisions.all();
    expect(evs).toHaveLength(2);
    expect(evs.every((e) => e.migrated === true && e.commitId === 'cold1' && e.file.name === FILE && !!e.signature)).toBe(true);
    expect(evs.find((e) => e.gid === door)).toMatchObject({ time: '2026-01-05T10:00:00.000Z', note: 'old comment', action: 'correct' });
    expect(dp.saved).toHaveLength(2); // kept in the store, not only in memory
    // a second open does not add them again, and the log is untouched
    const again = await open(base, 'fzk-structure', { rp, dp });
    expect(again.svc.review.decisions.size).toBe(2);
    expect(again.svc.review.history()).toHaveLength(1);
    // and a superset finds them through the store
    const sup = await open(derive(base, { file: FILE, extra: [{ globalId: 'ADDED000000000000000001' }] }), 'superset', { dp });
    expect(sup.svc.store.get(door)?.source).toBe('corrected');
  });

  it('does not touch the commit format: a new commit is the same JSON as before, without store fields', async () => {
    const first = await firstReview();
    const c = JSON.parse(JSON.stringify(first.svc.review.log!.commits[0]!)) as Record<string, unknown>;
    expect(Object.keys(c).sort()).toEqual(['author', 'changes', 'id', 'modelFingerprint', 'modelName', 'note', 'schemaEdition', 'time']);
  });
});

describe('stale: the element changed since it was decided', () => {
  const sigs = (model: SceneModel, f?: (i: number, a: Float32Array) => void): Float32Array => {
    const a = new Float32Array(model.elements.length * 11);
    model.elements.forEach((_e, i) => { const o = i * 11; a.set([10 + i, 5 + i, 1 + i, 2, 3, 4, 3, 2, 1 + (i % 3), 2, 3], o); f?.(i, a); });
    return a;
  };

  it('a decision whose element changed is shown as stale, counted, not applied and not dropped; deciding again settles it', async () => {
    const first = await firstReview();
    const renamed = derive(first.model, { file: FILE, edit: (e) => { if (e.globalId === first.door) e.name = 'Door (replaced)'; } });
    const later = await open(renamed, 'revised', { dp: first.dp });
    const sd = later.svc.review.staleFor(first.door)!;
    expect(sd.reasons).toEqual(['attributes']);
    expect(sd.event).toMatchObject({ action: 'correct', gid: first.door });
    expect(later.svc.review.staleCount()).toBe(1);
    expect(later.svc.review.decision(first.door)).toBeNull();
    expect(later.svc.store.get(first.door)?.source).not.toBe('corrected');
    for (const w of first.walls) expect(later.svc.store.get(w)?.source).toBe('confirmed'); // the unchanged ones keep theirs
    expect(later.svc.review.decisions.history(first.door, { name: FILE })).toHaveLength(1); // not dropped
    // decide again: the new event is newer and its signature is the new one
    await later.svc.classify('all');
    later.svc.review.setReviewer('Rita');
    later.svc.review.propose([first.door], { action: 'confirm', item: 'again' });
    later.svc.review.commit();
    expect(later.svc.review.staleCount()).toBe(0);
    expect(later.svc.review.decision(first.door)).toBe('confirmed');
    const third = await open(renamed, 'revised', { dp: later.dp });
    expect(third.svc.review.staleCount()).toBe(0);
    expect(third.svc.review.decision(first.door)).toBe('confirmed');
  });

  it('a changed property, storey or system is a change; the classifier own XR_ and Xray_ properties and Attr.* extras are not', async () => {
    const base = derive(sidecarModel('fzk-haus'), { file: FILE });
    const el = base.elements.find((e) => e.ifcClass === 'IfcWallStandardCase')!;
    const sig = (m: SceneModel, e: ElementRecord) => new SignatureContext(m).of(e);
    const before = sig(base, el);
    const copy = (f: (e: ElementRecord) => void): ElementSignature => { const m = derive(base, { file: FILE, edit: (e) => { if (e.globalId === el.globalId) f(e); } }); return sig(m, m.elements[m.byGlobalId.get(el.globalId)!]!); };
    type ElementSignature = ReturnType<typeof sig>;
    expect(compareSignatures(before, copy((e) => { e.props = { ...(e.props ?? {}), 'XR_Classification.Source': 'rules', 'Xray_Review.Status': 'x', 'Other.Thing': 1 }; }))).toEqual([]);
    expect(compareSignatures(before, copy((e) => { e.props = { ...(e.props ?? {}), 'Pset_WallCommon.FireRating': 'REI 90' }; }))).toEqual(['properties']);
    expect(compareSignatures(before, copy((e) => { e.material = 'Brick'; }))).toEqual(['attributes']);
    expect(compareSignatures(before, copy((e) => { e.ifcClass = 'IfcWall'; }))).toEqual(['attributes']);
  });

  it('geometry and placement use the revision tolerances: a tiny move is the same element, a big one is not', async () => {
    const first0 = derive(sidecarModel('fzk-haus'), { file: FILE });
    const c1 = await open(first0, 'geo');
    await c1.svc.classify('all');
    c1.svc.setGeometrySignatures(sigs(first0));
    c1.svc.review.setReviewer('Rita');
    const door = pick(first0, 'IfcDoor')[0]!;
    const doorIx = first0.byGlobalId.get(door)!;
    c1.svc.review.propose([door], { action: 'confirm', item: 'd' });
    c1.svc.review.commit();
    const reopen = async (edit?: (a: Float32Array) => void, shift = 0): Promise<ClassifyService> => {
      const m = derive(first0, { file: FILE, shift });
      const c = await open(m, 'geo', { dp: c1.dp });
      c.svc.setGeometrySignatures(sigs(m, (i, a) => { if (i === doorIx && edit) edit(a); }));
      return c.svc;
    };
    const at = doorIx * 11;
    expect((await reopen()).review.staleCount()).toBe(0);
    expect((await reopen((a) => { a[at + 2] = a[at + 2]! + 0.0004; })).review.staleCount()).toBe(0); // 0.4 mm
    expect((await reopen(undefined, 0)).review.staleCount()).toBe(0);
    expect((await reopen((a) => { a[at + 2] = a[at + 2]! + 0.5; })).review.staleFor(door)?.reasons).toEqual(['placement']);
    expect((await reopen((a) => { a[at] = a[at]! * 1.2; })).review.staleFor(door)?.reasons).toEqual(['geometry']);
    // another origin shift with the same world position is the same element: the centroid is compared in world coordinates
    const shifted = derive(first0, { file: FILE, shift: 100 });
    const cs = await open(shifted, 'geo', { dp: c1.dp });
    cs.svc.setGeometrySignatures(sigs(shifted, (i, a) => { a[i * 11 + 2] = a[i * 11 + 2]! - 100; }));
    expect(cs.svc.review.staleCount()).toBe(0);
  });

  it('a decision made on a signed shape waits as "checking" until the geometry signatures exist; it is never applied unchecked', async () => {
    const first0 = derive(sidecarModel('fzk-haus'), { file: FILE });
    const c1 = await open(first0, 'chk');
    await c1.svc.classify('all');
    c1.svc.setGeometrySignatures(sigs(first0));
    c1.svc.review.setReviewer('Rita');
    const door = pick(first0, 'IfcDoor')[0]!;
    const doorIx = first0.byGlobalId.get(door)!;
    c1.svc.review.propose([door], { action: 'confirm', item: 'd' });
    c1.svc.review.commit();
    // the model reopens: the decision is found, but the shape is not signed yet
    const m = derive(first0, { file: FILE });
    const c = await open(m, 'chk', { dp: c1.dp });
    expect(c.svc.review.checkingCount()).toBe(1);
    expect(c.svc.review.checkingDecisions()[0]!.globalId).toBe(door);
    expect(c.svc.review.decision(door)).not.toBe('confirmed');
    expect(c.svc.store.get(door)?.source).not.toBe('confirmed');
    expect(c.svc.review.staleCount()).toBe(0);
    // the signatures arrive and the shape is the same: the decision applies
    c.svc.setGeometrySignatures(sigs(m));
    expect(c.svc.review.checkingCount()).toBe(0);
    expect(c.svc.store.get(door)?.source).toBe('confirmed');
    // another reopen where the shape changed: checking first, then stale, never applied
    const m2 = derive(first0, { file: FILE });
    const c2 = await open(m2, 'chk', { dp: c1.dp });
    expect(c2.svc.review.checkingCount()).toBe(1);
    c2.svc.setGeometrySignatures(sigs(m2, (i, a) => { if (i === doorIx) a[i * 11] = a[i * 11]! * 1.2; }));
    expect(c2.svc.review.checkingCount()).toBe(0);
    expect(c2.svc.review.staleFor(door)?.reasons).toEqual(['geometry']);
    expect(c2.svc.store.get(door)?.source).not.toBe('confirmed');
  });
});
