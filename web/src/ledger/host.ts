// The viewer side of the ledger: the digest of the decisions in force, the model set entries, and the `ReplayHost` that re-apply mode runs
// against. Reads the app and the classify service; no DOM.

import type { ViewerApp } from '../app';
import { classifierOf } from '../classify/manifest';
import type { ClassifyService } from '../classify/service';
import { sourcesOf } from '../ifcsave/source';
import { statsOf } from '../model/modelSetApp';
import { unpackResult, decisionDigest } from './digest';
import type { FacetDecisionLike } from './digest';
import { entriesOf } from './files';
import { opRegistry } from '../ops/default';
import { replayRecord } from '../ops/registry';
import type { OpRunRecord } from '../ops/types';
import { viewerContext } from '../ops/viewerContext';
import { registerBuiltinOps } from '../ops/builtin';
import { nest } from './replay';
import type { DecisionStep, ReplayHost } from './replay';
import type { LedgerHeader, ModelSetEntry } from './types';

/** Params keys that are the state of the moment, not settings: left out of the header and of the change watch. */
export const VOLATILE_PARAMS = ['schema', 'exportedAt', 'camera', 'selectionSets', 'keymap', 'model', 'viewer'] as const;

/** The params document without the volatile keys and without the user's hides and pins (those are decisions of the moment, not settings). */
export function settingsParams(doc: Record<string, unknown>): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(doc)) {
    if ((VOLATILE_PARAMS as readonly string[]).includes(k)) continue;
    if (k === 'overrides' && v && typeof v === 'object') {
      const { userPins: _p, userHides: _h, projectPins: _pp, ...rest } = v as Record<string, unknown>;
      out[k] = rest;
      continue;
    }
    out[k] = v;
  }
  return out;
}

export function facetDecisions(svc: ClassifyService): FacetDecisionLike[] {
  const out: FacetDecisionLike[] = [];
  for (const { change } of svc.review.facetEffective().values()) out.push({ globalId: change.globalId, facet: change.facet, code: change.after.code, source: change.after.source, ...(change.unsure ? { unsure: true } : {}) });
  return out;
}

/** Digest of the decisions in force now (committed classification results and human facet decisions). */
export const currentDigest = (svc: ClassifyService): string => decisionDigest(svc.store.committed.values(), facetDecisions(svc));

/** The classifier part of the header settings: the effective settings without keys (the settings object never has any) and without endpoints' credentials. */
export function classifySettingsOf(svc: ClassifyService): Record<string, unknown> {
  return JSON.parse(JSON.stringify(svc.settings())) as Record<string, unknown>;
}

export function modelSetOf(app: ViewerApp): ModelSetEntry[] {
  const l = app.loaded;
  const src = l ? sourcesOf.get(l) : undefined;
  if (!src) return [];
  const counts = new Map(statsOf(app).map((s) => [s.name, s.elements]));
  return entriesOf(src, (f) => counts.get(f) ?? 0);
}

export function providerInfo(svc: ClassifyService): Record<string, unknown> {
  const s = svc.settings();
  const c = classifierOf(s);
  const o = s as unknown as Record<string, unknown>;
  const rev = typeof o['hfRevision'] === 'string' ? o['hfRevision'] : typeof o['revision'] === 'string' ? o['revision'] : null;
  return { provider: c.provider, modelIds: c.modelIds, revision: rev, decisionMode: c.decisionMode, rulesMode: s.rulesMode, minConfidence: svc.minConfidence(), calibration: s.calibration, seed: null };
}

/** The id and time of the recorded commit, when they are usable. */
const commitAs = (as: { id: string; time: string }): { id?: string; now?: Date } => ({ ...(as.id ? { id: as.id } : {}), ...(as.time && !Number.isNaN(Date.parse(as.time)) ? { now: new Date(as.time) } : {}) });

const CONCRETE = new Set(['ConcreteElement', 'ConcreteMethod', 'ConcreteReinforcement']);

export interface ParamsApi {
  apply(params: unknown): string[];
}

export function createReplayHost(app: ViewerApp, svc: ClassifyService, params: () => ParamsApi | undefined, cleanup: () => Window['__xrayCleanup'], sameStem?: (a: string, b: string) => boolean, runOp?: ReplayHost['runOp']): ReplayHost {
  registerBuiltinOps(opRegistry);
  let reviewerWas: string | null = null;
  const withReviewer = <T,>(f: () => T): T => {
    if (svc.review.reviewer().trim() === '') { reviewerWas = ''; svc.review.setReviewer('ledger replay'); }
    try { return f(); } finally { if (reviewerWas !== null) { svc.review.setReviewer(reviewerWas); reviewerWas = null; } }
  };
  return {
    ...(sameStem ? { sameStem } : {}),
    runOp: runOp ?? ((rec) => replayRecord(opRegistry, viewerContext(app, 'replay'), rec as unknown as OpRunRecord)),
    files: () => (app.loaded ? sourcesOf.get(app.loaded) ?? [] : []).map((s) => ({ name: s.fileName, sha256: s.sha256 ?? '' })),
    hasElement: (gid) => !!svc.model && svc.model.byGlobalId.has(gid),
    checkSignature: (gid, sig) => svc.review.signatureCheck(gid, sig),
    rematch: (_gid, sig) => svc.review.findBySignature(sig),
    async applySettings(settings: LedgerHeader['settings']): Promise<string[]> {
      const problems: string[] = [];
      const p = params();
      if (p && settings.params && Object.keys(settings.params).length) {
        try { problems.push(...p.apply({ schema: 'xray-params/1', ...settingsParams(settings.params) })); } catch (e) { problems.push(`params: ${e instanceof Error ? e.message : String(e)}`); }
      }
      if (settings.classify && Object.keys(settings.classify).length) {
        try {
          const c = svc.applySettings(settings.classify);
          problems.push(...c.errors);
        } catch (e) { problems.push(`classifier settings: ${e instanceof Error ? e.message : String(e)}`); }
      }
      return problems;
    },
    async applySettingChange(path, value) {
      const p = params();
      if (!p) return 'the parameters are not available';
      try {
        const r = p.apply({ schema: 'xray-params/1', ...nest(path, value) });
        return r.length ? `${path}: ${r[0]}` : null;
      } catch (e) { return `${path}: ${e instanceof Error ? e.message : String(e)}`; }
    },
    async adoptRun(rows) {
      const problems: string[] = [];
      const results = [];
      for (const r of rows) {
        const gid = String((r as unknown[])[0]);
        if (!svc.model?.byGlobalId.has(gid)) continue;
        try { results.push(unpackResult(r as unknown[], svc.schema)); } catch (e) { problems.push(`${gid}: ${e instanceof Error ? e.message : String(e)}`); }
      }
      if (results.length) svc.adoptResults(results);
      return { taken: results.length, problems };
    },
    async adoptFacets(rows, concrete) {
      const f = new Map<string, unknown>();
      const c = new Map<string, unknown>();
      for (const r of rows) { const [gid, set] = r as [string, unknown]; if (svc.model?.byGlobalId.has(gid)) f.set(gid, set); }
      for (const r of concrete) { const [gid, set] = r as [string, unknown]; if (svc.model?.byGlobalId.has(gid)) c.set(gid, set); }
      svc.adoptFacetResults(f as never, c as never);
      return f.size;
    },
    async propose(d: DecisionStep) {
      try {
        const after = d.after as { discipline?: string; subDiscipline?: string | null; division?: string | null; code?: string };
        const item = `replay:${d.gid}${d.facet ? `:${d.facet}` : ''}`;
        if (d.facet) {
          svc.review.proposeFacet({ id: d.facet, family: CONCRETE.has(d.facet) ? 'concrete' : 'facet' } as never, d.gid, { action: 'correct', code: String(after.code ?? ''), item, ...(d.note ? { comment: d.note } : {}), unsure: d.unsure, ...(d.via ? { via: d.via } : {}) });
        } else {
          svc.review.propose([d.gid], {
            action: 'correct', codes: { discipline: after.discipline ?? '', subDiscipline: after.subDiscipline ?? null, masterformat: after.division ?? null }, item,
            ...(d.note ? { comment: d.note } : {}), unsure: d.unsure, ...(d.via ? { via: d.via } : {}),
          });
        }
        return null;
      } catch (e) { return e instanceof Error ? e.message : String(e); }
    },
    async commit(note, as) {
      if (svc.review.pendingCount() === 0) return { problem: 'the decisions were in force already' };
      try { return withReviewer(() => ({ id: svc.review.commit(note, commitAs(as)).id })); } catch (e) { return { problem: e instanceof Error ? e.message : String(e) }; }
    },
    async revert(commitId, as) {
      try { withReviewer(() => svc.review.revert(commitId, undefined, commitAs(as))); return null; } catch (e) { return e instanceof Error ? e.message : String(e); }
    },
    async cleanupApply(rules) {
      const c = cleanup();
      if (!c) return { problem: 'cleanup is not available' };
      try {
        c.setRules(rules);
        const r = c.hide();
        if (!r) return { problem: 'cleanup found nothing to analyse' };
        const els = app.controller.model.elements;
        const gids = r.matches.map((m) => els[m.id]?.globalId ?? '').filter(Boolean);
        const { digestLines } = await import('./digest');
        return { digest: digestLines(gids), elements: gids.length };
      } catch (e) { return { problem: e instanceof Error ? e.message : String(e) }; }
    },
    async cleanupRevert() {
      const c = cleanup();
      if (!c) return 'cleanup is not available';
      c.restore();
      return null;
    },
    digest: () => currentDigest(svc),
  };
}
