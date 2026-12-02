// The By element review (docs/design/classification-consensus.md, part A): items, orders, filters, row states, the card rows, the evidence
// host, Accept as one pending item (1 change + n facet changes, undone as a whole), verified, the walk keys and the time limits.

import { describe, expect, it } from 'vitest';
import { ClassifyService } from '../src/classify';
import type { KeyValueStorage, ReviewCommit, ReviewPersistence } from '../src/classify';
import { acceptCardRows, answersKey, autoFoldText, buildElementItems, cardRowsOf, classRowState, elementOrderOf, facetRowState, firstFocus, getEvidenceHost, isVerifiedRows, setEvidenceHost, whoSaid } from '../src/classify/elementWalk';
import type { CardEdit, ElementSource } from '../src/classify/elementWalk';
import type { Evidence, EvidenceHost } from '../src/classify/evidenceTypes';
import { WALK_KINDS, WALK_KIND_LABEL } from '../src/classify/facetWalk';
import type { FacetEntry, FacetLike } from '../src/classify/facetWalk';
import type { WalkElement } from '../src/classify/reviewWalk';
import { walkKeyAction } from '../src/classify/walkKeys';
import type { FacetResult } from '../src/classify/facets/defs';
import type { ClassifyResult } from '../src/classify/types';
import { MemoryStorage } from '../src/selectionSets';
import { offFacets, sidecarModel } from './classify-helpers';

const el = (i: number, o: Partial<WalkElement> = {}): WalkElement => ({ id: i, globalId: `G${i}`, ifcClass: 'IfcWall', name: `W${i}`, tag: '', storey: 0, storeyName: 'L0', elevation: 0, system: '', signature: 's', bounds: [i, 0, 0, i + 1, 1, 1], ...o });
const res = (id: string, o: { conf?: number; needsReview?: boolean; source?: ClassifyResult['source']; unsure?: boolean } = {}): ClassifyResult => ({
  id,
  discipline: { code: 'ARC', label: 'Architecture', confidence: o.conf ?? 0.9, probabilities: { ARC: o.conf ?? 0.9, STR: 0.05 } },
  subDiscipline: null,
  masterformat: null,
  buildingElement: 1,
  source: o.source ?? 'rules',
  needsReview: o.needsReview ?? false,
  ...(o.unsure ? { unsure: true } : {}),
});
const fr = (o: Partial<FacetLike> & { facet: string; code: string }): FacetLike => ({ label: o.code, confidence: 0.9, source: 'rule', needsReview: false, ...o });
const entry = (id: string, r: FacetLike, family: 'facet' | 'concrete' = 'facet'): FacetEntry => ({ ref: { id, family }, result: r });

function source(results: Record<string, ClassifyResult>, facets: Record<string, FacetEntry[]> = {}, stale: Record<string, string[]> = {}): ElementSource {
  return { resultOf: (g) => results[g], facetsOf: (g) => facets[g] ?? [], staleOf: (g) => stale[g] };
}

describe('row states', () => {
  it('classification: doubt, auto, decided; a guess and a stale decision stay in doubt', () => {
    expect(classRowState(res('a', { needsReview: true }), false)).toBe('doubt');
    expect(classRowState(res('a'), false)).toBe('auto');
    expect(classRowState(res('a', { source: 'confirmed' }), false)).toBe('decided');
    expect(classRowState(res('a', { source: 'corrected' }), false)).toBe('decided');
    expect(classRowState(res('a', { source: 'confirmed', unsure: true, needsReview: true }), false)).toBe('doubt');
    expect(classRowState(res('a', { source: 'confirmed' }), true)).toBe('doubt');
  });
  it('facets: needs review is doubt, a person is decided, a person unsure is doubt', () => {
    expect(facetRowState(fr({ facet: 'Trade', code: 'X', needsReview: true }), false)).toBe('doubt');
    expect(facetRowState(fr({ facet: 'Trade', code: 'X' }), false)).toBe('auto');
    expect(facetRowState(fr({ facet: 'Trade', code: 'X', source: 'human', confidence: 1 }), false)).toBe('decided');
    expect(facetRowState(fr({ facet: 'Trade', code: 'X', source: 'human', confidence: 0.75, needsReview: true }), false)).toBe('doubt');
    expect(facetRowState(fr({ facet: 'Trade', code: 'X', source: 'human', confidence: 1 }), true)).toBe('doubt');
  });
});

describe('element items', () => {
  const els = [el(0), el(1), el(2), el(3)];
  const results = { G0: res('G0'), G1: res('G1', { needsReview: true, conf: 0.6 }), G2: res('G2', { needsReview: true, conf: 0.3 }), G3: res('G3') };
  const facets = {
    G0: [entry('Material', fr({ facet: 'Material', code: 'CONC', needsReview: true, confidence: 0.2 }))],
    G1: [entry('Trade', fr({ facet: 'Trade', code: 'CONC', needsReview: true, confidence: 0.5 })), entry('Material', fr({ facet: 'Material', code: 'CONC', needsReview: true, confidence: 0.5 }))],
  };

  it('are one item per classified element with the key el:<globalId>, the rows and elements: [e]', () => {
    const items = buildElementItems({ ...source(results, facets), elements: els, order: 'location' });
    expect(items.map((i) => i.key)).toEqual(['el:G0', 'el:G1', 'el:G2', 'el:G3']);
    expect(items[1]!.elements).toEqual([els[1]]);
    expect(items[1]!.rows!.map((r) => `${r.question}:${r.family}:${r.state}`)).toEqual(['Classification:class:doubt', 'Trade:facet:doubt', 'Material:facet:doubt']);
    expect(items[3]!.rows).toEqual([{ question: 'Classification', family: 'class', state: 'auto' }]);
    expect(buildElementItems({ ...source({ G0: results.G0 }), elements: els, order: 'location' }).map((i) => i.key)).toEqual(['el:G0']); // no result, no item
  });

  it('order review: the lowest confidence over the doubt rows first, then more doubt rows, then the sweep; no doubt last', () => {
    const items = buildElementItems({ ...source(results, facets), elements: els, order: 'review' });
    // G2 0.3 (class), G0 0.2 (Material only), G1 min(0.6,0.5,0.5)=0.5 ... G0 first by 0.2
    expect(items.map((i) => i.key)).toEqual(['el:G0', 'el:G2', 'el:G1', 'el:G3']);
    const tie = buildElementItems({ ...source({ G1: res('G1', { needsReview: true, conf: 0.5 }), G2: res('G2', { needsReview: true, conf: 0.5 }) }, { G2: [entry('Trade', fr({ facet: 'Trade', code: 'X', needsReview: true, confidence: 0.9 }))] }), elements: els, order: 'review' });
    expect(tie.map((i) => i.key)).toEqual(['el:G2', 'el:G1']); // equal minimum: more rows in doubt first
  });

  it('a stale row counts as confidence 0', () => {
    const items = buildElementItems({ ...source(results, facets, { G3: [''] }), elements: els, order: 'review' });
    expect(items[0]!.key).toBe('el:G3');
    expect(items[0]!.rows![0]!.state).toBe('doubt');
  });

  it('type is not an order of this kind: it falls back to review; location and systems work', () => {
    expect(elementOrderOf('type')).toBe('review');
    expect(elementOrderOf('systems')).toBe('systems');
    const sys = [el(0, { system: 'B' }), el(1, { system: 'A' }), el(2, { system: '' })];
    const r = { G0: res('G0'), G1: res('G1'), G2: res('G2') };
    expect(buildElementItems({ ...source(r), elements: sys, order: 'systems' }).map((i) => i.key)).toEqual(['el:G1', 'el:G0', 'el:G2']);
  });

  it('is deterministic whatever the input order', () => {
    for (const order of ['review', 'location', 'systems'] as const) {
      const a = buildElementItems({ ...source(results, facets), elements: els, order });
      const b = buildElementItems({ ...source(results, facets), elements: [...els].reverse(), order });
      expect(a.map((i) => i.key), order).toEqual(b.map((i) => i.key));
    }
  });

  it('filters: needs review = any doubt row; unconfirmed = not verified; discipline; unsure; skipped', () => {
    const base = { ...source(results, facets), elements: els, order: 'location' as const };
    expect(buildElementItems({ ...base, filters: { needsReview: true } }).map((i) => i.key)).toEqual(['el:G0', 'el:G1', 'el:G2']);
    const done = { ...results, G3: res('G3', { source: 'confirmed' }) };
    expect(buildElementItems({ ...base, ...source(done, facets), filters: { unconfirmed: true } }).map((i) => i.key)).toEqual(['el:G0', 'el:G1', 'el:G2']);
    expect(buildElementItems({ ...base, filters: { discipline: 'STR' } })).toEqual([]);
    expect(buildElementItems({ ...base, filters: { onlySkipped: true }, skipped: { has: (g) => g === 'G2' } }).map((i) => i.key)).toEqual(['el:G2']);
    const guess = { ...results, G3: res('G3', { source: 'confirmed', unsure: true, needsReview: true }) };
    expect(buildElementItems({ ...base, ...source(guess, facets), filters: { unsure: true } }).map((i) => i.key)).toEqual(['el:G3']);
  });

  it('adds the By element kind to the walk kinds', () => {
    expect(WALK_KINDS).toEqual(['classification', 'facets', 'both', 'elements']);
    expect(WALK_KIND_LABEL.elements).toBe('By element');
  });
});

describe('the card', () => {
  const placement = { ...fr({ facet: 'Placement', code: 'EXT', needsReview: true, confidence: 0.4, rationale: 'IsExternal' }), fields: { LoadBearing: true, LoadBearingSource: 'property' } } as FacetLike;
  const facets: FacetEntry[] = [
    entry('ConcreteMethod', fr({ facet: 'ConcreteMethod', code: 'CIP' }), 'concrete'),
    entry('Placement', placement),
    entry('Trade', fr({ facet: 'Trade', code: 'CONC', label: 'Concrete works' })),
    entry('Material', fr({ facet: 'Material', code: 'CONCRETE', source: 'human', confidence: 1 })),
  ];
  const s = source({ G1: { ...res('G1', { needsReview: true }), rationale: 'class IfcWall' } }, { G1: facets });

  it('lists the classification, then the facets in REVIEWED_FACETS order with LoadBearing under Placement, then the concrete rows', () => {
    const rows = cardRowsOf(s, 'G1');
    expect(rows.map((r) => `${r.question}:${r.family}:${r.state}`)).toEqual(['Classification:class:doubt', 'Trade:facet:auto', 'Placement:facet:doubt', 'LoadBearing:field:auto', 'Material:facet:decided', 'ConcreteMethod:concrete:auto']);
    expect(rows[0]!.answer).toBe('ARC Architecture');
    expect(rows[0]!.rationale).toBe('class IfcWall');
    expect(rows[3]!).toMatchObject({ answer: 'Load-bearing', source: 'property', confidence: null });
    expect(rows[5]!.name).toBe('Concrete Method');
    expect(firstFocus(rows)).toBe('Classification');
    expect(firstFocus(cardRowsOf(source({ G1: res('G1') }, { G1: [entry('Trade', fr({ facet: 'Trade', code: 'X', needsReview: true }))] }), 'G1'))).toBe('Trade');
    expect(autoFoldText(rows)).toBe('2 automatic: CONC, CIP');
    expect(cardRowsOf(s, 'nope')).toEqual([]);
  });

  it('is verified when the classification is decided and no row is in doubt', () => {
    const ok = source({ G1: res('G1', { source: 'confirmed' }) }, { G1: [entry('Trade', fr({ facet: 'Trade', code: 'X' }))] });
    expect(isVerifiedRows(cardRowsOf(ok, 'G1'))).toBe(true);
    expect(isVerifiedRows(cardRowsOf(s, 'G1'))).toBe(false);
    expect(isVerifiedRows(cardRowsOf(source({ G1: res('G1', { source: 'confirmed' }) }, {}, { G1: ['Trade'] }), 'G1'))).toBe(true); // a stale facet that is not shown does not count
    expect(isVerifiedRows(cardRowsOf(source({ G1: res('G1', { source: 'confirmed' }) }, { G1: [entry('Trade', fr({ facet: 'Trade', code: 'X' }))] }, { G1: ['Trade'] }), 'G1'))).toBe(false);
  });

  it('answersKey is the same for two cards with the same answers on every row', () => {
    const a = cardRowsOf(s, 'G1');
    expect(answersKey(a)).toBe(answersKey(cardRowsOf(source({ G2: res('G2') }, { G2: facets }), 'G2')));
    expect(answersKey(a)).not.toBe(answersKey(cardRowsOf(source({ G2: res('G2') }, { G2: facets.slice(1) }), 'G2')));
  });
});

describe('who said', () => {
  const ev = (o: Partial<Evidence>): Evidence => ({ question: 'Placement', kind: 'ifc-property', code: 'EXT', label: 'True', weight: 0.9, origin: 'Pset_WallCommon.IsExternal', ...o });
  it('is empty without a host, and reads the host when one is registered', () => {
    expect(getEvidenceHost()).toBeNull();
    expect(whoSaid('G1', 'Placement')).toBe('');
    const host: EvidenceHost = {
      evidenceOf: (_g, q) => (q === 'Placement' ? [ev({}), ev({ kind: 'rule', origin: 'rule: class IfcWall', label: 'INT' }), ev({ origin: 'a' }), ev({ origin: 'b' })] : []),
      consensusOf: () => ({ question: 'Placement', code: 'EXT', confidence: 0.4, support: { EXT: 0.9, INT: 0.6 }, conflict: true, evidence: [] }),
    };
    setEvidenceHost(host);
    try {
      expect(getEvidenceHost()).toBe(host);
      expect(whoSaid('G1', 'Placement')).toBe('Pset_WallCommon.IsExternal: True; rule: class IfcWall: INT; a: True +1 [conflict]');
      expect(whoSaid('G1', 'Trade')).toBe('');
      setEvidenceHost({ evidenceOf: () => { throw new Error('x'); }, consensusOf: () => null });
      expect(whoSaid('G1', 'Placement')).toBe(''); // a host that fails never breaks the card
    } finally {
      setEvidenceHost(null);
    }
  });
});

describe('walk keys of the card', () => {
  it('the up and down arrows move between rows; the old keys are unchanged', () => {
    expect(walkKeyAction({ key: 'ArrowUp' })).toEqual({ action: 'row-prev' });
    expect(walkKeyAction({ key: 'ArrowDown' })).toEqual({ action: 'row-next' });
    expect(walkKeyAction({ key: 'a' })).toEqual({ action: 'scope' }); // the card reads it as "accept all like this"
    expect(walkKeyAction({ key: 'ArrowRight' })).toEqual({ action: 'skip' });
    expect(walkKeyAction({ key: 'ArrowLeft' })).toEqual({ action: 'back' });
  });
});

// ---------------------------------------------------------------- the service: accept, undo, commit, verified

function memoryPersistence(): ReviewPersistence {
  const saved = new Map<string, ReviewCommit[]>();
  return {
    load: async (fp) => JSON.parse(JSON.stringify(saved.get(fp) ?? [])) as ReviewCommit[],
    save: async (fp, _i, commits) => { saved.set(fp, JSON.parse(JSON.stringify(commits)) as ReviewCommit[]); return { where: 'indexeddb' as const }; },
  };
}

async function setup() {
  const kv = (m: MemoryStorage): KeyValueStorage => m as unknown as KeyValueStorage;
  const svc = new ClassifyService({ storage: kv(new MemoryStorage()), keyStorages: { session: kv(new MemoryStorage()), local: kv(new MemoryStorage()) }, reviewPersistence: memoryPersistence() });
  const model = sidecarModel('process-plant');
  svc.setModel(model, 'process-plant');
  offFacets(svc);
  await svc.classify('all');
  svc.review.setReviewer('RF');
  const g = model.elements.find((e) => svc.store.get(e.globalId))!.globalId;
  const trade: FacetResult = { facet: 'Trade', code: 'MECH', label: 'Mechanical (HVAC)', confidence: 0.55, source: 'model', model: 'm1', needsReview: true, fields: {}, probabilities: { MECH: 0.55, PLUMB: 0.3 } };
  const mat: FacetResult = { facet: 'Material', code: 'STEEL', label: 'Steel', confidence: 0.95, source: 'rule', needsReview: false, fields: {} };
  const phase: FacetResult = { facet: 'Phase', code: 'NEW', label: 'New', confidence: 0.4, source: 'model', needsReview: true, fields: {} };
  svc.facetStore.set(g, { Trade: trade, Material: mat, Phase: phase });
  const src: ElementSource = { resultOf: (x) => svc.store.get(x), facetsOf: (x) => Object.entries(svc.facetsOf(x)).map(([id, r]) => entry(id, r as FacetLike)), staleOf: (x) => svc.review.staleFor(x)?.facets };
  return { svc, g, src, model };
}

describe('Accept card', () => {
  it('one accept is one commit: 1 change and n facet changes; auto rows are not committed; U takes the card back', async () => {
    const { svc, g, src } = await setup();
    svc.store.get(g)!.needsReview = true;
    const rows = cardRowsOf(src, g);
    expect(rows.filter((r) => r.state === 'doubt').map((r) => r.question)).toEqual(['Classification', 'Trade', 'Phase']);
    expect(rows.find((r) => r.question === 'Material')!.state).toBe('auto');
    const n = acceptCardRows(svc.review, g, rows, new Map());
    expect(n).toBe(3);
    expect(svc.review.pending()).toHaveLength(1);
    expect(svc.review.pendingFacets().map((p) => p.facet).sort()).toEqual(['Phase', 'Trade']);
    expect(svc.review.pending()[0]!.item).toBe(`el:${g}`);
    expect(svc.review.pendingFacets().every((p) => p.item === `el:${g}`)).toBe(true);
    // U: the whole card goes back
    expect(svc.review.lastPendingItem()).toBe(`el:${g}`);
    expect(svc.review.undoPending(`el:${g}`)).toBe(3);
    expect(svc.review.pendingCount()).toBe(0);
    // again, and commit
    acceptCardRows(svc.review, g, cardRowsOf(src, g), new Map());
    const c = svc.review.commit('card');
    expect(c.changes).toHaveLength(1);
    expect(c.facetChanges).toHaveLength(2);
    expect(c.facetChanges!.map((x) => x.facet).sort()).toEqual(['Phase', 'Trade']);
    expect(svc.facetsOf(g).Material!.source).toBe('rule'); // the auto row keeps its provenance
    expect(svc.facetsOf(g).Trade!.source).toBe('human');
    expect(svc.store.get(g)!.source).toBe('confirmed');
  });

  it('an edited row, auto or not, is committed with the new code; an invalid code leaves nothing pending', async () => {
    const { svc, g, src } = await setup();
    const edits = new Map<string, CardEdit>([['Material', { code: 'TIMBER', text: 'TIMBER' }], ['Trade', { code: 'PLUMB', via: 'runner-up', text: 'PLUMB' }]]);
    acceptCardRows(svc.review, g, cardRowsOf(src, g), edits, { comment: 'site', unsure: false });
    const c = svc.review.commit();
    expect(c.facetChanges!.find((x) => x.facet === 'Material')).toMatchObject({ action: 'correct', after: { code: 'TIMBER', source: 'human' }, comment: 'site' });
    expect(c.facetChanges!.find((x) => x.facet === 'Trade')).toMatchObject({ action: 'correct', via: 'runner-up', after: { code: 'PLUMB' } });
    const g2 = [...svc.facetResults().keys()][0]!;
    svc.facetStore.set(g, { ...svc.facetsOf(g), Phase: { ...svc.facetsOf(g).Phase!, source: 'model' } });
    expect(() => acceptCardRows(svc.review, g2, cardRowsOf(src, g2), new Map([['Trade', { code: 'NOPE', text: 'NOPE' }]]))).toThrow(/not a Trade code/);
    expect(svc.review.pendingFor(g2)).toBeUndefined();
  });

  it('a class edit is a correction of the classification', async () => {
    const { svc, g, src } = await setup();
    const other = svc.schema.disciplines.find((d) => d.code !== svc.store.get(g)!.discipline.code)!.code;
    acceptCardRows(svc.review, g, cardRowsOf(src, g), new Map([['Classification', { codes: { discipline: other }, text: other }]]));
    const c = svc.review.commit();
    expect(c.changes[0]).toMatchObject({ action: 'correct', after: { discipline: other, source: 'corrected' } });
  });

  it('verified is derived: decided class, no row in doubt, nothing stale; it is not stored', async () => {
    const { svc, g, src } = await setup();
    svc.store.get(g)!.needsReview = true;
    expect(svc.review.verified(g)).toBe(false);
    acceptCardRows(svc.review, g, cardRowsOf(src, g), new Map());
    expect(svc.review.verified(g)).toBe(false); // pending is not verified
    const c = svc.review.commit();
    expect(svc.review.verified(g)).toBe(true);
    expect(isVerifiedRows(cardRowsOf(src, g))).toBe(true);
    // the commit holds no verified flag: its shape is the one of before
    expect(Object.keys(c).sort()).toEqual(['author', 'changes', 'facetChanges', 'id', 'modelFingerprint', 'modelName', 'note', 'schemaEdition', 'time']);
    // a facet back in doubt (the runs went again) takes it back
    svc.facetStore.set(g, { ...svc.facetsOf(g), Phase: { ...svc.facetsOf(g).Phase!, source: 'model', needsReview: true, confidence: 0.3 } });
    expect(svc.review.verified(g)).toBe(false);
  });
});

describe('time limits on 20 000 elements', () => {
  const N = 20000;
  const els: WalkElement[] = Array.from({ length: N }, (_, i) => el(i, { storey: i % 8, storeyName: `L${i % 8}`, elevation: (i % 8) * 3, signature: `s${i % 50}`, system: i % 5 === 0 ? `S${i % 17}` : '', bounds: [(i * 7) % 300, 0, (i * 13) % 200, ((i * 7) % 300) + 1, 1, ((i * 13) % 200) + 1] }));
  const results: Record<string, ClassifyResult> = {};
  const facets: Record<string, FacetEntry[]> = {};
  for (const e of els) {
    const i = e.id;
    results[e.globalId] = res(e.globalId, { needsReview: i % 3 === 0, conf: 0.4 + (i % 50) / 100, source: i % 11 === 0 ? 'confirmed' : 'rules' });
    facets[e.globalId] = ['Trade', 'Placement', 'Material', 'Phase', 'Orientation', 'ClassRepair'].map((id, k) => entry(id, fr({ facet: id, code: 'C', needsReview: (i + k) % 4 === 0, confidence: 0.3 + ((i + k) % 60) / 100 })));
    facets[e.globalId]!.push(entry('ConcreteElement', fr({ facet: 'ConcreteElement', code: 'BEAM', needsReview: i % 7 === 0 }), 'concrete'));
  }
  const src = source(results, facets, {});
  const median = (a: number[]): number => [...a].sort((x, y) => x - y)[Math.floor(a.length / 2)]!;

  it('buildElementItems runs in under 200 ms in every order', () => {
    const t: Record<string, number> = {};
    for (const order of ['review', 'location'] as const) {
      const runs: number[] = [];
      for (let k = 0; k < 7; k++) {
        const t0 = performance.now();
        const items = buildElementItems({ ...src, elements: els, order });
        runs.push(performance.now() - t0);
        expect(items).toHaveLength(N);
      }
      t[order] = Math.min(...runs); // the best of 7: a loaded machine (the whole suite runs in parallel) only adds time
    }
    console.log(`buildElementItems 20k: review ${t['review']!.toFixed(1)} ms, location ${t['location']!.toFixed(1)} ms (best of 7)`);
    expect(t['review']!).toBeLessThan(200);
    expect(t['location']!).toBeLessThan(200);
  });

  it('the rows of a card are made in under 16 ms (the DOM part is timed in the smoke)', () => {
    const runs: number[] = [];
    for (let k = 0; k < 200; k++) {
      const g = `G${(k * 97) % N}`;
      const t0 = performance.now();
      const rows = cardRowsOf(src, g);
      whoSaid(g, 'Trade');
      autoFoldText(rows);
      answersKey(rows);
      runs.push(performance.now() - t0);
      expect(rows.length).toBeGreaterThan(5);
    }
    const p95 = [...runs].sort((a, b) => a - b)[Math.floor(runs.length * 0.95)]!;
    console.log(`card rows: median ${median(runs).toFixed(3)} ms, p95 ${p95.toFixed(3)} ms, worst ${Math.max(...runs).toFixed(3)} ms`);
    expect(p95).toBeLessThan(16);
  });
});
