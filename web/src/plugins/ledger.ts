// Activity ledger plugin: records what is done to the model set (docs/design/activity-ledger.md, docs/manual/18c-ledger.md), exports it
// (Export ledger...) and replays it (Replay ledger..., re-apply mode).
//
//   window.__xrayLedger = { events(), summary(), text(opts?), exportFile(opts?), verify(text), replay(text, opts?), replayPicked(), digest(),
//                           sources(), flush(), lastReport }
//
// Change points call `record()` of ledger/recorder.ts themselves (cleanup, issues, views, 4D, Save IFC); this plugin hooks the rest: the model
// load (fileLoader raises `xray-ledger-model` after the sources are hashed), the classify service (runs), the review manager (decisions), the
// parameter panel (coalesced settings.change, selection set saves) and the manifest (event count and head hash).

import type { AppPlugin, ViewerApp } from '../app';
import { configRegistry } from '../config/sections';
import { BUILD_COMMIT, RELEASE } from '../whatsnew/release';
import type { ClassifyService } from '../classify/service';
import { sourcesOf } from '../ifcsave/source';
import { sameStem } from '../revision/snapshot';
import { createReplayHost, classifySettingsOf, currentDigest, facetDecisions, modelSetOf, providerInfo, settingsParams } from '../ledger/host';
import { MAX_STORED_RESULTS, packResult, resultsDigest, digestLines } from '../ledger/digest';
import { identityEventData } from '../ledger/derive';
import { hashSources } from '../ledger/files';
import { readLedger, verifyLedger, writeLedger } from '../ledger/jsonl';
import type { StoredEvent, WriteOptions } from '../ledger/jsonl';
import { privacyProblems } from '../ledger/privacy';
import { Ledger, createIdbLedgerStorage, installLedger } from '../ledger/recorder';
import { checkFiles, replayLedger } from '../ledger/replay';
import type { ReplayReport } from '../ledger/replay';
import { encodeSig } from '../ledger/sig';
import { LEDGER_EXT } from '../ledger/types';
import type { VerifyResult } from '../ledger/types';
import { askRevision, message, saveReportFile, showReport } from '../ledger/ui';
import { downloadText } from '../tools/csv';
import { VIEWER_VERSION } from '../ui/params';
import { classifyService } from './classify';

export interface LedgerApi {
  events(): ReadonlyArray<StoredEvent>;
  /** Event count and head hash of the whole session as it would be written now (the manifest carries these). */
  summary(): Promise<{ schema: string; events: number; head: string; modelSetId: string } | null>;
  text(o?: { filter?: 'classification'; includeReviewerNames?: boolean }): Promise<{ text: string; count: number; head: string }>;
  exportFile(o?: { filter?: 'classification'; includeReviewerNames?: boolean }): Promise<{ name: string; count: number; head: string }>;
  verify(text: string, expect?: { events?: number; head?: string }): Promise<VerifyResult>;
  replay(text: string, o?: { acceptRevisions?: readonly string[] | 'all' }): Promise<ReplayReport>;
  replayPicked(): void;
  digest(): string;
  sources(): Array<{ name: string; sha256: string; bytes: number }>;
  flush(): Promise<void>;
  readonly lastReport: ReplayReport | null;
}

declare global {
  interface Window {
    __xrayLedger?: LedgerApi;
  }
}

const POLL_MS = 700;
const COALESCE_MS = 600;
const QUIET_MS = 1500;

function flatten(v: unknown, prefix: string, out: Map<string, string>, depth = 0): void {
  if (v && typeof v === 'object' && !Array.isArray(v) && depth < 6) {
    for (const [k, x] of Object.entries(v as Record<string, unknown>)) flatten(x, prefix ? `${prefix}.${k}` : k, out, depth + 1);
    return;
  }
  const j = JSON.stringify(v);
  if (j !== undefined && j.length <= 4000) out.set(prefix, j);
}

export const ledgerPlugin: AppPlugin = (() => {
  let app: ViewerApp | null = null;
  let ledger: Ledger | null = null;
  let svc: ClassifyService | null = null;
  let hooked = false;
  let lastName = '';
  let lastReport: ReplayReport | null = null;
  // settings watch
  let base: Map<string, string> | null = null;
  let setsBase: Map<string, string> | null = null;
  let quietUntil = 0;
  const pending = new Map<string, { before: string | undefined; after: string; t: number }>();
  let pointerHeld = false;

  const params = (): { collect(): Record<string, unknown>; apply(p: unknown): string[] } | undefined => window.__xrayParams as never;

  const fileHash = (name: string | undefined): string | undefined => {
    if (!name || !app?.loaded) return undefined;
    return sourcesOf.get(app.loaded)?.find((s) => s.fileName === name)?.sha256;
  };

  // ------------------------------------------------------------ hooks

  function hookService(s: ClassifyService): void {
    s.onRun((n) => {
      if (!ledger) return;
      const info = providerInfo(s);
      if (n.kind === 'classify') {
        const results = n.results ?? [];
        const stats = n.stats as { bySource?: Record<string, number>; calls?: number; failed?: number; needsReview?: number; aborted?: boolean };
        const stored = results.length <= MAX_STORED_RESULTS;
        ledger.record({
          kind: 'classify.run',
          data: {
            ...info, rules: n.rules, scope: { kind: n.scope, elements: n.inputs },
            counts: { results: results.length, bySource: stats.bySource ?? {}, calls: stats.calls ?? 0, failed: stats.failed ?? 0, needsReview: stats.needsReview ?? 0, aborted: stats.aborted === true },
            digest: resultsDigest(results), resultsStored: stored, ...(stored ? { results: results.map(packResult) } : {}),
          },
        });
      } else {
        const lines: string[] = [];
        const per: Record<string, number> = {};
        for (const [gid, set] of n.facetResults ?? []) for (const [f, r] of Object.entries(set)) { const x = r as { code: string; source: string }; lines.push(`${gid}|${f}|${x.code}|${x.source}`); per[f] = (per[f] ?? 0) + 1; }
        const stats = n.stats as { calls?: number; models?: Record<string, number> };
        const stored = (n.facetResults?.size ?? 0) <= MAX_STORED_RESULTS;
        const concrete = [...(n.concreteResults ?? [])];
        for (const [gid, set] of concrete) for (const [f, r] of Object.entries(set)) lines.push(`${gid}|${f}|${(r as { code?: string }).code ?? ''}`);
        ledger.record({
          kind: 'facets.run',
          data: {
            ...info, facets: Object.keys(per), modelIds: Object.keys(stats.models ?? {}), counts: { elements: n.facetResults?.size ?? 0, byFacet: per, concrete: concrete.length, calls: stats.calls ?? 0 }, digest: digestLines(lines),
            resultsStored: stored, ...(stored ? { results: [...(n.facetResults ?? [])], concrete } : {}),
          },
        });
      }
    });
    s.review.onDecisions = ({ origin, commits, events }) => {
      if (!ledger) return;
      if (origin === 'import' || origin === 'carried') ledger.record({ kind: 'review.import', data: { origin, commits: commits.length, changes: commits.reduce((a, c) => a + c.changes.length + (c.facetChanges?.length ?? 0), 0) } });
      for (const c of commits) {
        for (const ev of events) {
          if (ev.commitId !== c.id) continue;
          const kind = `review.${ev.action}` as const;
          const data: Record<string, unknown> = { action: ev.action === 'revert' ? 'revert' : ev.before && ev.after && JSON.stringify(codesOf(ev.before)) === JSON.stringify(codesOf(ev.after)) ? 'confirm' : 'correct', before: ev.before, after: ev.after };
          if (ev.facet) data['facet'] = ev.facet;
          if (ev.note) data['note'] = ev.note;
          if (ev.via) data['via'] = ev.via;
          if (ev.unsure) data['unsure'] = true;
          const file = fileHash(ev.file.name);
          ledger.record({ kind, target: { gid: ev.gid, ...(file ? { file } : {}) }, ...(ev.signature ? { sig: encodeSig(ev.signature) } : {}), data });
        }
        ledger.record({
          kind: 'review.commit',
          data: {
            commitId: c.id, time: c.time, ...(c.note ? { note: c.note } : {}), changes: c.changes.length, facetChanges: c.facetChanges?.length ?? 0, origin,
            ...(c.reverts ? { reverts: c.reverts } : {}), ...(c.carriedFrom ? { carriedFrom: c.carriedFrom } : {}), digest: currentDigest(s),
          },
        });
      }
    };
  }

  const codesOf = (st: unknown): unknown => {
    const x = st as { discipline?: string; subDiscipline?: string | null; division?: string | null; code?: string };
    return x.discipline !== undefined ? [x.discipline, x.subDiscipline ?? null, x.division ?? null] : x.code;
  };

  async function onModelEvent(d: { mode: 'open' | 'add' | 'remove'; added: string[]; removed: string[] }): Promise<void> {
    if (!ledger || !app?.loaded) return;
    const entries = modelSetOf(app);
    await ledger.begin(entries, { keep: d.mode !== 'open' });
    const byName = new Map(entries.map((e) => [e.file, e]));
    const dup = 0;
    if (d.mode === 'open') for (const e of entries) ledger.record({ kind: 'model.load', data: { file: e.file, sha256: e.sha256, bytes: e.bytes, schema: e.schema, elements: e.elements, options: { duplicatesSkipped: dup } } });
    else {
      for (const n of d.added) { const e = byName.get(n); if (e) ledger.record({ kind: 'model.add', data: { file: e.file, sha256: e.sha256, bytes: e.bytes, schema: e.schema, elements: e.elements, options: { duplicatesSkipped: dup } } }); }
      for (const n of d.removed) ledger.record({ kind: 'model.remove', data: { file: n } });
    }
  }

  // ------------------------------------------------------------ settings watch

  function tick(): void {
    const a = app;
    if (!a?.loaded || !ledger) return;
    const now = performance.now();
    const p = params();
    if (!p) return;
    let doc: Record<string, unknown>;
    try { doc = p.collect(); } catch { return; }
    const cur = new Map<string, string>();
    flatten(settingsParams(doc), '', cur);
    const sets = new Map<string, string>();
    for (const s of (doc['selectionSets'] as Array<{ name: string }> | undefined) ?? []) sets.set(s.name, JSON.stringify(s));
    if (!base || !setsBase || now < quietUntil) { base = cur; setsBase = sets; pending.clear(); return; }
    for (const [path, v] of cur) {
      const was = base.get(path);
      if (was === v) continue;
      const q = pending.get(path);
      pending.set(path, { before: q ? q.before : was, after: v, t: now });
      base.set(path, v);
    }
    for (const [name, j] of sets) {
      if (setsBase.get(name) === j) continue;
      setsBase.set(name, j);
      const s = JSON.parse(j) as { kind?: string; query?: string; ids?: string[]; globalIds?: string[] };
      const gids = s.globalIds ?? s.ids ?? [];
      ledger.record({ kind: 'selection.set.save', data: { name, ...(s.kind ? { setKind: s.kind } : {}), ...(s.query ? { query: s.query } : {}), count: gids.length, elements: gids.slice(0, 2000) } });
    }
    for (const n of [...setsBase.keys()]) if (!sets.has(n)) setsBase.delete(n);
    for (const [path, q] of [...pending]) {
      if (pointerHeld || now - q.t < COALESCE_MS) continue;
      pending.delete(path);
      if (q.before === q.after) continue;
      ledger.record({ kind: 'settings.change', data: { path, before: q.before === undefined ? null : JSON.parse(q.before), after: JSON.parse(q.after) } });
    }
  }

  // ------------------------------------------------------------ export, replay

  const reviewerOf = (commitId: string): string | undefined => svc?.review.log?.get(commitId)?.author;

  async function build(o: { filter?: 'classification'; includeReviewerNames?: boolean } = {}): Promise<{ text: string; count: number; head: string }> {
    if (!ledger) throw new Error('The ledger is not running.');
    await ledger.ready();
    let events = [...ledger.events];
    if (o.includeReviewerNames) {
      events = events.map((e) => {
        if (e.kind !== 'review.commit') return e;
        const author = reviewerOf(String((e.data as Record<string, unknown> | undefined)?.['commitId'] ?? ''));
        return author ? { ...e, data: { ...e.data, author } } : e;
      });
    }
    const w: WriteOptions = o.filter ? { filter: o.filter } : {};
    const r = await writeLedger(ledger.header(), events, w);
    const bad = privacyProblems(r.text, { includeReviewers: o.includeReviewerNames === true, allowPaths: configRegistry.secretAllowPaths().map((x) => `config.${x}`) });
    if (bad.length) throw new Error(`The ledger was not saved: it would hold ${bad[0]}.`);
    return { text: r.text, count: r.count, head: r.head };
  }

  const fileBase = (): string => `${(app?.modelName ?? 'model').replace(/^file:/, '').replace(/[\\/:*?"<>|]+/g, '_')}${LEDGER_EXT}`;

  async function replay(text: string, o: { acceptRevisions?: readonly string[] | 'all' } = {}): Promise<ReplayReport> {
    if (!app || !svc) throw new Error('The viewer is not ready.');
    if (app.loaded) { const s = sourcesOf.get(app.loaded); if (s) await hashSources(s); }
    const host = createReplayHost(app, svc, () => params(), () => window.__xrayCleanup, sameStem);
    const r = await replayLedger(text, host, { mode: 'reapply', ...o });
    lastReport = r;
    ledger?.record({ kind: 'replay', data: { ok: r.ok, applied: r.applied, events: r.total, skipped: r.skipped.reduce((a, s) => a + s.count, 0), commits: r.commits, digest: r.digest.final, match: r.digest.match, ...(r.refused ? { refused: r.refused } : {}) } });
    return r;
  }

  async function replayFile(f: File): Promise<void> {
    try {
      const text = await f.text();
      if (app?.loaded) { const s = sourcesOf.get(app.loaded); if (s) await hashSources(s); }
      const v = await verifyLedger(text);
      const { header } = readLedger(text);
      if (!v.ok || !header) { showReport({ ok: false, refused: `The ledger does not verify: line ${v.badLine}: ${v.problem}`, chain: { ok: false, events: v.events, head: v.head }, files: [], total: 0, applied: 0, noted: 0, skipped: [], skippedList: [], settings: { applied: 0, problems: [] }, differing: [], commits: 0, rematched: [], digest: { final: '', recorded: null, match: null, source: null } }, () => undefined); return; }
      const files = checkFiles(header.modelSet, (app?.loaded ? sourcesOf.get(app.loaded) ?? [] : []).map((s) => ({ name: s.fileName, sha256: s.sha256 ?? '' })), sameStem);
      const revs = files.filter((x) => x.status === 'revision');
      let accept: 'all' | undefined;
      if (revs.length) { if (!(await askRevision(revs))) return; accept = 'all'; }
      const r = await replay(text, accept ? { acceptRevisions: accept } : {});
      showReport(r, () => saveReportFile(r));
    } catch (e) {
      message(e instanceof Error ? e.message : String(e), true);
    }
  }

  let picker: HTMLInputElement | null = null;
  function replayPicked(): void {
    if (!picker) {
      picker = document.createElement('input');
      picker.type = 'file';
      picker.accept = '.jsonl,.json,.xray-ledger.jsonl';
      picker.id = 'xray-ledger-replay-input';
      picker.style.display = 'none';
      picker.addEventListener('change', () => { const f = picker?.files?.[0]; if (picker) picker.value = ''; if (f) void replayFile(f); });
      document.body.appendChild(picker);
    }
    picker.click();
  }

  return {
    name: 'ledger',

    install(a) {
      app = a;
      ledger = new Ledger({
        storage: createIdbLedgerStorage(),
        viewer: { version: VIEWER_VERSION, release: RELEASE, commit: BUILD_COMMIT },
        config: () => configRegistry.collect(),
        settings: () => {
          let p: Record<string, unknown> = {};
          try { p = settingsParams(params()?.collect() ?? {}); } catch { /* the settings are left out */ }
          return { params: p, classify: svc ? classifySettingsOf(svc) : {} };
        },
      });
      installLedger(ledger);
      ledger.decorate = (i) => {
        if (i.kind === 'save.ifc' && svc) i.data = { ...(i.data ?? {}), digest: currentDigest(svc) };
        // an id export: its ids, so that re-derive can compute them again and compare
        if (i.kind === 'export.concrete') {
          const m = window.__xrayIdentity?.runtime?.().lastExport;
          if (m && m.exportId === i.data?.['exportId']) i.data = { ...(i.data ?? {}), identity: identityEventData(m) };
        }
      };
      window.addEventListener('xray-ledger-model', (ev) => { void onModelEvent((ev as CustomEvent).detail); });
      window.addEventListener('pointerdown', () => { pointerHeld = true; }, true);
      for (const ev of ['pointerup', 'pointercancel'] as const) window.addEventListener(ev, () => { pointerHeld = false; }, true);
      setInterval(tick, POLL_MS);
      window.addEventListener('pagehide', () => { void ledger?.flush(); });
      window.__xrayLedger = {
        events: () => ledger?.events ?? [],
        summary: async () => {
          if (!ledger) return null;
          const r = await build();
          return { schema: 'xray-activity-ledger/1', events: r.count, head: r.head, modelSetId: ledger.modelSetId };
        },
        text: build,
        exportFile: async (o = {}) => {
          const r = await build(o);
          const name = fileBase();
          downloadText(name, r.text, 'application/x-ndjson');
          return { name, count: r.count, head: r.head };
        },
        verify: (t, e) => verifyLedger(t, e),
        replay,
        replayPicked,
        digest: () => (svc ? currentDigest(svc) : ''),
        sources: () => (app?.loaded ? sourcesOf.get(app.loaded) ?? [] : []).map((s) => ({ name: s.fileName, sha256: s.sha256 ?? '', bytes: s.blob.size })),
        flush: () => ledger?.flush() ?? Promise.resolve(),
        get lastReport() { return lastReport; },
      };
    },

    onModel(a) {
      if (!ledger) return;
      if (!hooked) { svc = classifyService(); if (svc) { hookService(svc); hooked = true; } }
      const isIfc = !!(a.loaded && sourcesOf.get(a.loaded));
      if (!isIfc || a.modelName !== lastName) ledger.reset();
      lastName = a.modelName;
      base = null;
      setsBase = null;
      pending.clear();
      quietUntil = performance.now() + QUIET_MS;
    },
  };
})();

export { facetDecisions };
