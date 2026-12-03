// A `ReplayHost` with no viewer: the review manager and the result store of the classification core, held in memory, over the elements of
// the model files given. It is what `xray-replay --mode reapply` runs the engine against. Re-apply under Node covers what the engine does
// to results and decisions (runs from their stored rows, decisions, commits, reverts); parameter changes are kept as state only, there is no
// parameter panel; cleanup needs the viewer's geometry and is reported as skipped; a revision (a file that differs) needs the geometry
// signatures of the viewer and is refused by the CLI. No DOM.

import type { ModelSource } from '../classify/ports';
import { ResultStore } from '../classify/results';
import { schemaHash, defaultSchema } from '../classify/schema';
import type { ClassificationSchema } from '../classify/types';
import { ReviewManager } from '../classify/reviewService';
import type { SceneModel } from '../types';
import { decisionDigest, unpackResult } from './digest';
import type { FacetDecisionLike } from './digest';
import { nest } from './replay';
import type { DecisionStep, ReplayHost } from './replay';
import type { LedgerHeader } from './types';

export interface HeadlessFile { name: string; sha256: string; model: ModelSource }

export function createHeadlessReplayHost(files: readonly HeadlessFile[], schema: ClassificationSchema = defaultSchema(), runOp?: ReplayHost['runOp']): ReplayHost & { settings: Record<string, unknown> } {
  // one model over every file: the first element with a GlobalId wins
  const elements: SceneModel['elements'] = [];
  const byGlobalId = new Map<string, number>();
  for (const f of files) for (const e of f.model.elements) {
    if (byGlobalId.has(e.globalId)) continue;
    byGlobalId.set(e.globalId, elements.length);
    elements.push({ ...e, id: elements.length });
  }
  const model: SceneModel = { schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [], elements, relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId };
  const store = new ResultStore(null, '');
  const hash = schemaHash(schema);
  const review = new ReviewManager(
    { schema: () => schema, schemaHash: () => hash, model: () => model, modelName: () => files[0]?.name ?? 'model', store: () => store, write: () => undefined, emit: () => undefined, includeReviewers: () => false },
    null,
    { load: async () => [], save: async () => ({ where: 'localstorage' as const }) },
    { loadAll: async () => [], append: async () => ({ where: 'localstorage' as const }) },
  );
  review.reload();
  const settings: Record<string, unknown> = {};
  let reviewerWas: string | null = null;
  const withReviewer = <T,>(f: () => T): T => {
    if (review.reviewer().trim() === '') { reviewerWas = ''; review.setReviewer('ledger replay'); }
    try { return f(); } finally { if (reviewerWas !== null) { review.setReviewer(reviewerWas); reviewerWas = null; } }
  };
  const commitAs = (as: { id: string; time: string }): { id?: string; now?: Date } => ({ ...(as.id ? { id: as.id } : {}), ...(as.time && !Number.isNaN(Date.parse(as.time)) ? { now: new Date(as.time) } : {}) });
  const facetDecisions = (): FacetDecisionLike[] => [...review.facetEffective().values()].map(({ change }) => ({ globalId: change.globalId, facet: change.facet, code: change.after.code, source: change.after.source, ...(change.unsure ? { unsure: true } : {}) }));
  const err = (e: unknown): string => (e instanceof Error ? e.message : String(e));
  return {
    settings,
    ...(runOp ? { runOp } : {}),
    files: () => files.map((f) => ({ name: f.name, sha256: f.sha256 })),
    hasElement: (gid) => byGlobalId.has(gid),
    checkSignature: async (gid) => (byGlobalId.has(gid) ? 'ok' : 'gone'),
    async applySettings(s: LedgerHeader['settings']) { Object.assign(settings, JSON.parse(JSON.stringify(s.params ?? {}))); return []; },
    async applySettingChange(path, value) { Object.assign(settings, nest(path, value)); return null; },
    async adoptRun(rows) {
      const problems: string[] = [];
      const results = [];
      for (const r of rows) {
        const gid = String((r as unknown[])[0]);
        if (!byGlobalId.has(gid)) continue;
        try { results.push(unpackResult(r as unknown[], schema)); } catch (e) { problems.push(`${gid}: ${err(e)}`); }
      }
      if (results.length) store.merge(results);
      return { taken: results.length, problems };
    },
    async adoptFacets(rows) { return rows.filter((r) => byGlobalId.has(String((r as unknown[])[0]))).length; },
    async propose(d: DecisionStep) {
      try {
        await review.ready;
        if (d.facet) return 'facet decisions need the viewer';
        const after = d.after as { discipline?: string; subDiscipline?: string | null; division?: string | null };
        review.propose([d.gid], {
          action: 'correct', codes: { discipline: after.discipline ?? '', subDiscipline: after.subDiscipline ?? null, masterformat: after.division ?? null }, item: `replay:${d.gid}`,
          ...(d.note ? { comment: d.note } : {}), unsure: d.unsure, ...(d.via ? { via: d.via } : {}),
        });
        return null;
      } catch (e) { return err(e); }
    },
    async commit(note, as) {
      await review.ready;
      if (review.pendingCount() === 0) return { problem: 'the decisions were in force already' };
      try { return withReviewer(() => ({ id: review.commit(note, commitAs(as)).id })); } catch (e) { return { problem: err(e) }; }
    },
    async revert(commitId, as) {
      try { withReviewer(() => review.revert(commitId, undefined, commitAs(as))); return null; } catch (e) { return err(e); }
    },
    cleanupApply: async () => ({ problem: 'cleanup needs the viewer geometry' }),
    cleanupRevert: async () => 'cleanup needs the viewer geometry',
    digest: () => decisionDigest(store.committed.values(), facetDecisions()),
  };
}
