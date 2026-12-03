// Replay of a ledger, RE-APPLY mode: the recorded outcomes are applied as recorded (settings, classification runs from their stored rows,
// decisions as made); nothing is run again, no model is downloaded, no provider is contacted, no key is written.
//
// RE-DERIVE mode (`rederiveLedger`, pieces in derive.ts) computes the results again from the model files and the recorded configuration,
// instead of putting recorded results in, and reports each derived event as same, differs (short diff) or cannot re-derive (reason). It
// takes a `DeriveEnv` (models, optional configuration to derive with) and no `ReplayHost`: human decisions are inputs there, not results.
// The same engine runs `xray-replay <ledger> <files...> --mode reapply|rederive` on the command line (tools/xray-replay.mjs).
//
// The engine works against a `ReplayHost` (the viewer implements it in plugins/ledger.ts; tests use a plain object). No DOM.

import { configHash } from '../config/canonical';
import { verifyLedger, readLedger } from './jsonl';
import { DERIVED_KINDS, OUTPUT_KINDS, deriveClassify, deriveIdentity } from './derive';
import type { DeriveEntry, DeriveEnv, DerivedInput } from './derive';
import { decodeSig } from './sig';
import type { ElementSignature } from '../classify/decisionSig';
import type { LedgerEvent, LedgerHeader, ModelSetEntry } from './types';

export type FileStatus = 'same' | 'revision' | 'missing';

export interface FileCheck {
  /** The file of the ledger. */
  file: string;
  sha256: string;
  status: FileStatus;
  /** For 'revision': the open file that stands in for it (same name, other content). */
  openFile?: string;
  openSha256?: string;
}

export type SigCheck = 'ok' | 'changed' | 'gone';

export interface ReplayHost {
  /** The files of the open model. */
  files(): Array<{ name: string; sha256: string }>;
  /** Do two file names belong to one model (the revision walk's name stem rule)? Without it only the same name and the one file left over count. */
  sameStem?(a: string, b: string): boolean;
  /** Does the open model have an element with this GlobalId (federation suffix aside)? */
  hasElement(gid: string): boolean;
  /** Is the element still the one the decision was made on? 'gone' when the element is not in the model. */
  checkSignature(gid: string, sig: ElementSignature | undefined): Promise<SigCheck>;
  /** The element of the open model that an element with this signature became when its GlobalId is gone (a revision that re-keyed it); null when there is none or it is not unique. */
  rematch?(gid: string, sig: ElementSignature | undefined): Promise<string | null>;
  /** Apply the header's settings. Returns the messages of the parts that could not be applied. */
  applySettings(settings: LedgerHeader['settings']): Promise<string[]>;
  /** Apply a settings change event: `path` and the new value (dotted path of the params document). Returns a problem text or null. */
  applySettingChange(path: string, value: unknown): Promise<string | null>;
  /** Put the stored rows of a run in as results. Returns how many were taken and the problems. */
  adoptRun(rows: readonly unknown[]): Promise<{ taken: number; problems: string[] }>;
  /** Put the stored facet and concrete results of a run in. Returns how many elements were taken. */
  adoptFacets(rows: readonly unknown[], concrete: readonly unknown[]): Promise<number>;
  /** Propose a decision (pending). Returns a problem text, or null when it is pending now. */
  propose(d: DecisionStep): Promise<string | null>;
  /** Commit what is pending, with the id and time the ledger recorded (so the replayed state is the same, down to the commit ids). Returns the new commit id, or a problem text. */
  commit(note: string, as: { id: string; time: string }): Promise<{ id: string } | { problem: string }>;
  /** Revert a commit made by this replay (the reversal gets the recorded id and time). */
  revert(commitId: string, as: { id: string; time: string }): Promise<string | null>;
  cleanupApply(rules: unknown): Promise<{ digest: string; elements: number } | { problem: string }>;
  cleanupRevert(): Promise<string | null>;
  /** The digest of the decisions in force now (decisionDigest). */
  digest(): string;
  /** Run a recorded `op.run` again (ops/registry.ts `replayRecord`). Without it the event is counted as noted. `digest` is the digest of the new facts. */
  runOp?(record: Record<string, unknown>): Promise<{ digest?: string; same: boolean } | { noted: true } | { problem: string }>;
}

export interface DecisionStep {
  gid: string;
  facet?: string;
  action: 'confirm' | 'correct';
  before: Record<string, unknown>;
  after: Record<string, unknown>;
  unsure: boolean;
  via?: 'runner-up' | 'candidate';
  note?: string;
}

export interface ReplayOptions {
  mode?: 'reapply' | 'rederive';
  /** Re-derive mode: the models and the configuration to derive with. Without it the mode is refused (the viewer has no such environment yet). */
  derive?: DeriveEnv;
  /** The differing files that the person accepted as revisions (by ledger file name). 'all': every one of them. */
  acceptRevisions?: readonly string[] | 'all';
  onProgress?(done: number, total: number): void;
}

export interface SkipReason { reason: string; count: number }

/** The result of re-derive mode. */
export interface RederiveReport {
  /** The configuration of the ledger (its header) and the one derived with; `same` is false when their hashes differ. */
  config: { recorded: string | null; used: string | null; same: boolean };
  counts: { same: number; differs: number; cannot: number; inputs: number };
  /** The derived events, in order (classification runs, id exports, and the events that cannot be derived). */
  events: DeriveEntry[];
}

export interface ReplayReport {
  mode?: 'reapply' | 'rederive';
  rederive?: RederiveReport;
  ok: boolean;
  /** Set when nothing was applied: the chain is broken, the mode is not available, a file is missing and not accepted. */
  refused?: string;
  chain: { ok: boolean; events: number; head: string; badLine?: number; problem?: string };
  files: FileCheck[];
  total: number;
  applied: number;
  /** Events that are history, not actions (model changes). */
  noted: number;
  skipped: SkipReason[];
  /** The first skipped events, with kind and element, for the report. */
  skippedList: Array<{ seq: number; kind: string; gid?: string; reason: string }>;
  settings: { applied: number; problems: string[] };
  differing: Array<{ seq: number; kind: string; what: string }>;
  commits: number;
  /** Decisions on elements whose GlobalId changed in the revision and that were found again by signature: old GlobalId, new one. */
  rematched: Array<{ seq: number; from: string; to: string }>;
  /** The decisions digest of the final state, and the digest the ledger ends with (its last review.commit or save.ifc). */
  digest: { final: string; recorded: string | null; match: boolean | null; source: 'review.commit' | 'save.ifc' | null };
}

const gidOf = (e: LedgerEvent): string | undefined => e.target?.gid;
const isDecision = (k: string): boolean => k === 'review.confirm' || k === 'review.correct' || k === 'review.candidate' || k === 'review.unsure';

/**
 * Which files of the ledger are in the open model: same hash; else a file of the same name or the same name stem (revision/snapshot.ts, "v2",
 * "rev B" and dates left out) with another hash, which is a revision; else, when exactly one file of the ledger and one open file are left
 * over, those two (a revision under a new name); else nothing.
 */
export function checkFiles(set: readonly ModelSetEntry[], open: ReadonlyArray<{ name: string; sha256: string }>, sameStem: (a: string, b: string) => boolean = () => false): FileCheck[] {
  const byHash = new Map(open.map((f) => [f.sha256, f]));
  const used = new Set<string>();
  const out: FileCheck[] = set.map((m) => {
    const same = byHash.get(m.sha256);
    if (same) { used.add(same.name); return { file: m.file, sha256: m.sha256, status: 'same' as const, openFile: same.name, openSha256: same.sha256 }; }
    return { file: m.file, sha256: m.sha256, status: 'missing' as const };
  });
  const free = (): Array<{ name: string; sha256: string }> => open.filter((f) => !used.has(f.name));
  const pair = (c: FileCheck, f: { name: string; sha256: string }): void => { used.add(f.name); c.status = 'revision'; c.openFile = f.name; c.openSha256 = f.sha256; };
  for (const c of out) {
    if (c.status !== 'missing') continue;
    const f = free().find((x) => x.name.toLowerCase() === c.file.toLowerCase()) ?? free().find((x) => sameStem(x.name, c.file));
    if (f) pair(c, f);
  }
  const left = out.filter((c) => c.status === 'missing');
  if (left.length === 1 && free().length === 1) pair(left[0]!, free()[0]!);
  return out;
}

/** Set a value in a nested object by dotted path (`a.b.c`); arrays are replaced whole. */
export function nest(path: string, value: unknown): Record<string, unknown> {
  const parts = path.split('.');
  const root: Record<string, unknown> = {};
  let cur = root;
  parts.forEach((p, i) => { if (i === parts.length - 1) cur[p] = value; else { const n: Record<string, unknown> = {}; cur[p] = n; cur = n; } });
  return root;
}

export async function replayLedger(text: string, host: ReplayHost, o: ReplayOptions = {}): Promise<ReplayReport> {
  const empty = (refused: string, chain: ReplayReport['chain'], files: FileCheck[] = []): ReplayReport => ({
    ok: false, refused, chain, files, total: 0, applied: 0, noted: 0, skipped: [], skippedList: [], settings: { applied: 0, problems: [] }, differing: [], commits: 0, rematched: [],
    digest: { final: host.digest(), recorded: null, match: null, source: null },
  });
  const v = await verifyLedger(text);
  const chain = { ok: v.ok, events: v.events, head: v.head, ...(v.badLine ? { badLine: v.badLine } : {}), ...(v.problem ? { problem: v.problem } : {}) };
  if (!v.ok) return empty(`The ledger does not verify: line ${v.badLine}: ${v.problem}`, chain);
  if (o.mode === 'rederive') {
    if (!o.derive) return empty('Re-derive needs the model files and a classifier core, which this viewer session does not offer. Use re-apply here, or xray-replay --mode rederive on the command line.', chain);
    return rederiveFrom(text, o.derive, o, chain);
  }
  const { header, events } = readLedger(text);
  if (!header) return empty('The file has no ledger header.', chain);

  const files = checkFiles(header.modelSet, host.files(), host.sameStem);
  const accept = (f: FileCheck): boolean => o.acceptRevisions === 'all' || (o.acceptRevisions ?? []).includes(f.file);
  const missing = files.filter((f) => f.status === 'missing');
  const unaccepted = files.filter((f) => f.status === 'revision' && !accept(f));
  if (unaccepted.length) return { ...empty(`${unaccepted.map((f) => f.file).join(', ')} differ${unaccepted.length === 1 ? 's' : ''} from the open file. Accept it as a revision to replay on it.`, chain, files) };
  const status = new Map(files.map((f) => [f.sha256, f.status]));
  const missingHashes = new Set(missing.map((f) => f.sha256));

  const report: ReplayReport = {
    mode: 'reapply', ok: true, chain, files, total: events.length, applied: 0, noted: 0, skipped: [], skippedList: [], settings: { applied: 0, problems: [] }, differing: [], commits: 0, rematched: [],
    digest: { final: '', recorded: null, match: null, source: null },
  };
  const skipReasons = new Map<string, number>();
  const skip = (e: LedgerEvent, reason: string): void => {
    skipReasons.set(reason, (skipReasons.get(reason) ?? 0) + 1);
    if (report.skippedList.length < 200) report.skippedList.push({ seq: e.seq, kind: e.kind, ...(gidOf(e) ? { gid: gidOf(e)! } : {}), reason });
  };

  const sp = await host.applySettings(header.settings);
  report.settings.problems.push(...sp);
  report.settings.applied += sp.length ? 0 : 1;

  const commitMap = new Map<string, string>();
  /** The latest stored result row of each element, to give a re-matched element the result its decision was made on. */
  const runRows = new Map<string, unknown[]>();
  let pending = 0;
  const pendingEvents: LedgerEvent[] = [];
  let done = 0;
  for (const e of events) {
    o.onProgress?.(done++, events.length);
    const k = e.kind;
    const d = (e.data ?? {}) as Record<string, unknown>;
    const fileHash = e.target?.file;
    if (k.startsWith('model.') || k === 'replay') { report.noted++; continue; }
    if (fileHash && missingHashes.has(fileHash)) { skip(e, 'file missing'); continue; }
    switch (true) {
      case k === 'settings.change': {
        const p = await host.applySettingChange(String(d['path'] ?? ''), d['after']);
        if (p) { report.settings.problems.push(p); skip(e, 'setting could not be applied'); } else { report.applied++; report.settings.applied++; }
        break;
      }
      case k === 'classify.run': {
        const rows = d['results'];
        if (!Array.isArray(rows)) { skip(e, 'results of the run were not stored (too many elements)'); break; }
        for (const row of rows) if (Array.isArray(row)) runRows.set(String(row[0]), row);
        const r = await host.adoptRun(rows);
        report.applied++;
        if (r.problems.length) report.differing.push({ seq: e.seq, kind: k, what: `${r.problems.length} result rows could not be put in: ${r.problems.slice(0, 2).join('; ')}` });
        if (r.taken < rows.length) report.differing.push({ seq: e.seq, kind: k, what: `${rows.length - r.taken} of ${rows.length} results are for elements that are not in the model` });
        break;
      }
      case isDecision(k): {
        let gid = gidOf(e)!;
        const asRevision = !!fileHash && status.get(fileHash) === 'revision';
        if (!host.hasElement(gid)) {
          const to = asRevision && host.rematch ? await host.rematch(gid, decodeSig(e.sig)) : null;
          if (!to) { skip(e, 'element gone'); break; }
          report.rematched.push({ seq: e.seq, from: gid, to });
          const row = runRows.get(gid);
          if (row) await host.adoptRun([[to, ...row.slice(1)]]);
          gid = to;
        } else if (asRevision) {
          const c = await host.checkSignature(gid, decodeSig(e.sig));
          if (c === 'gone') { skip(e, 'element gone'); break; }
          if (c === 'changed') { skip(e, 'element changed'); break; }
        }
        const p = await host.propose({
          gid, ...(typeof d['facet'] === 'string' ? { facet: d['facet'] } : {}), action: d['action'] === 'correct' ? 'correct' : 'confirm',
          before: (d['before'] ?? {}) as Record<string, unknown>, after: (d['after'] ?? {}) as Record<string, unknown>,
          unsure: d['unsure'] === true || k === 'review.unsure', ...(d['via'] === 'runner-up' || d['via'] === 'candidate' ? { via: d['via'] } : {}),
          ...(typeof d['note'] === 'string' ? { note: d['note'] } : {}),
        });
        if (p) { skip(e, p); break; }
        pending++;
        pendingEvents.push(e);
        break;
      }
      case k === 'review.revert': {
        // the commit event that follows does the work; the per-element line is counted there
        pendingEvents.push(e);
        break;
      }
      case k === 'review.commit': {
        const oldId = String(d['commitId'] ?? '');
        const reverts = typeof d['reverts'] === 'string' ? d['reverts'] : null;
        const group = pendingEvents.splice(0);
        if (reverts) {
          const target = commitMap.get(reverts);
          if (!target) { for (const g of group) skip(g, 'the reverted commit was not replayed'); skip(e, 'the reverted commit was not replayed'); break; }
          const p = await host.revert(target, { id: oldId, time: String(d['time'] ?? '') });
          if (p) { for (const g of group) skip(g, p); skip(e, p); break; }
          report.applied += group.length + 1;
          report.commits++;
          break;
        }
        if (pending === 0) { skip(e, 'no decision of this commit could be applied'); break; }
        const r = await host.commit(typeof d['note'] === 'string' ? d['note'] : '', { id: oldId, time: String(d['time'] ?? '') });
        pending = 0;
        if ('problem' in r) { for (const g of group) skip(g, r.problem); skip(e, r.problem); break; }
        commitMap.set(oldId, r.id);
        report.applied += group.length + 1;
        report.commits++;
        break;
      }
      case k === 'cleanup.apply': {
        const r = await host.cleanupApply(d['rules']);
        if ('problem' in r) { skip(e, r.problem); break; }
        report.applied++;
        if (typeof d['digest'] === 'string' && d['digest'] !== r.digest) report.differing.push({ seq: e.seq, kind: k, what: `cleanup found ${r.elements} elements, the ledger had ${String(d['elements'])}` });
        break;
      }
      case k === 'cleanup.revert': {
        const p = await host.cleanupRevert();
        if (p) skip(e, p); else report.applied++;
        break;
      }
      case k === 'facets.run': {
        const rows = d['results'];
        if (!Array.isArray(rows)) { skip(e, 'facet results of the run were not stored (too many elements)'); break; }
        const taken = await host.adoptFacets(rows, Array.isArray(d['concrete']) ? d['concrete'] : []);
        report.applied++;
        if (taken < rows.length) report.differing.push({ seq: e.seq, kind: k, what: `${rows.length - taken} of ${rows.length} facet results are for elements that are not in the model` });
        break;
      }
      case k === 'review.import': report.noted++; break;
      case k === 'op.run': {
        // one case for every operator: a `rerun` operator is run again and its facts digest compared; the others are history
        if (!host.runOp || typeof d['op'] !== 'string') { report.noted++; break; }
        const r = await host.runOp(d);
        if ('problem' in r) { skip(e, r.problem); break; }
        if ('noted' in r) { report.noted++; break; }
        report.applied++;
        if (!r.same) report.differing.push({ seq: e.seq, kind: k, what: `${String(d['op'])} gave another result than the ledger (digest ${String(r.digest).slice(0, 12)}, recorded ${String(d['digest']).slice(0, 12)})` });
        break;
      }
      // outputs and their inputs of the audit: the files were written, the mapping was read; re-apply puts no file back
      case k === 'save.ifc' || k.startsWith('export.') || k.startsWith('import.'): report.noted++; break;
      default: skip(e, 'recorded for the audit, not re-applied yet'); break;
    }
  }
  // decisions that never got their commit event (a ledger cut by a filter): leave them pending, say so
  if (pending > 0) for (const g of pendingEvents) if (isDecision(g.kind)) skip(g, 'no commit event followed (left pending)');
  report.skipped = [...skipReasons].map(([reason, count]) => ({ reason, count })).sort((a, b) => b.count - a.count);
  report.digest.final = host.digest();
  for (let i = events.length - 1; i >= 0; i--) {
    const e = events[i]!;
    if ((e.kind === 'review.commit' || e.kind === 'save.ifc') && typeof (e.data as Record<string, unknown> | undefined)?.['digest'] === 'string') {
      report.digest.recorded = (e.data as Record<string, string>)['digest']!;
      report.digest.source = e.kind;
      break;
    }
  }
  report.digest.match = report.digest.recorded === null ? null : report.digest.recorded === report.digest.final;
  return report;
}

/**
 * Re-derive mode: the classification runs and the id exports of the ledger are computed again from `env.models` and the configuration (the
 * header's, or `env.config`), and each is reported as same, differs or cannot re-derive. Never applies anything, never contacts a provider.
 */
export async function rederiveLedger(text: string, env: DeriveEnv, o: ReplayOptions = {}): Promise<ReplayReport> {
  const v = await verifyLedger(text);
  const chain = { ok: v.ok, events: v.events, head: v.head, ...(v.badLine ? { badLine: v.badLine } : {}), ...(v.problem ? { problem: v.problem } : {}) };
  const none = (refused: string, files: FileCheck[] = []): ReplayReport => ({
    mode: 'rederive', ok: false, refused, chain, files, total: 0, applied: 0, noted: 0, skipped: [], skippedList: [], settings: { applied: 0, problems: [] }, differing: [], commits: 0, rematched: [],
    digest: { final: '', recorded: null, match: null, source: null },
  });
  if (!v.ok) return none(`The ledger does not verify: line ${v.badLine}: ${v.problem}`);
  return rederiveFrom(text, env, o, chain);
}

async function rederiveFrom(text: string, env: DeriveEnv, o: ReplayOptions, chain: ReplayReport['chain']): Promise<ReplayReport> {
  const { header, events } = readLedger(text);
  const base = (over: Partial<ReplayReport>): ReplayReport => ({
    mode: 'rederive', ok: false, chain, files: [], total: events.length, applied: 0, noted: 0, skipped: [], skippedList: [], settings: { applied: 0, problems: [] }, differing: [], commits: 0, rematched: [],
    digest: { final: '', recorded: null, match: null, source: null }, ...over,
  });
  if (!header) return base({ refused: 'The file has no ledger header.' });
  const files = checkFiles(header.modelSet, env.models.map((m) => ({ name: m.name, sha256: m.sha256 })));
  const accept = (f: FileCheck): boolean => o.acceptRevisions === 'all' || (o.acceptRevisions ?? []).includes(f.file);
  const unaccepted = files.filter((f) => f.status === 'revision' && !accept(f));
  if (unaccepted.length) return base({ files, refused: `${unaccepted.map((f) => f.file).join(', ')} differ${unaccepted.length === 1 ? 's' : ''} from the file given. Accept it as a revision to derive on it.` });

  // models by the ledger's file hash (a revision stands in for its file)
  const byName = new Map(env.models.map((m) => [m.name, m]));
  const cache = new Map<string, Promise<DerivedInput>>();
  const input = (m: { name: string; load(): Promise<DerivedInput> }): Promise<DerivedInput> => { let p = cache.get(m.name); if (!p) { p = m.load(); cache.set(m.name, p); } return p; };
  const byHash = new Map<string, { name: string; input: () => Promise<DerivedInput> }>();
  const missing: string[] = [];
  for (const f of files) {
    const m = f.openFile ? byName.get(f.openFile) : undefined;
    if (m) byHash.set(f.sha256, { name: m.name, input: () => input(m) }); else missing.push(f.file);
  }

  // configuration: the header's, unless one is given
  const recorded = header.configHash ?? (header.config ? configHash(header.config) : null);
  const config = env.config ?? header.config;
  const used = config ? configHash(config) : null;
  const sameConfig = recorded === used;
  const cfg: RederiveReport['config'] = { recorded, used, same: sameConfig };

  const entries: DeriveEntry[] = [];
  const counts = { same: 0, differs: 0, cannot: 0, inputs: 0 };
  let done = 0;
  for (const e of events) {
    o.onProgress?.(done++, events.length);
    const d = (e.data ?? {}) as Record<string, unknown>;
    const isDerived = (DERIVED_KINDS as readonly string[]).includes(e.kind);
    if (!isDerived && !OUTPUT_KINDS.has(e.kind)) { counts.inputs++; continue; }
    const entry: DeriveEntry = { seq: e.seq, kind: e.kind, status: 'cannot' };
    const evHash = typeof d['configHash'] === 'string' ? d['configHash'] : null;
    try {
      if (OUTPUT_KINDS.has(e.kind)) {
        entry.reason = 'the bytes of a saved or exported file come from the save pipeline, which a Node run does not repeat';
      } else if (missing.length) {
        entry.reason = `the model file ${missing[0]} was not given`;
      } else if (e.kind === 'facets.run') {
        entry.reason = 'facets and concrete results need the viewer\'s ray casting and geometry service, which Node does not have here';
      } else {
        const r = e.kind === 'classify.run'
          ? await deriveClassify(e, header, await Promise.all([...byHash.values()].map((m) => m.input())), env)
          : await deriveIdentity(e, byHash, config);
        Object.assign(entry, r);
      }
    } catch (err) {
      entry.status = 'cannot';
      entry.reason = `could not be derived: ${err instanceof Error ? err.message : String(err)}`;
    }
    if (evHash && used && evHash !== used) {
      entry.configHash = { recorded: evHash, used };
      if (entry.status === 'differs') entry.diff = [`configuration hash ${evHash.slice(0, 12)} -> ${used.slice(0, 12)}`, ...(entry.diff ?? [])];
    }
    counts[entry.status]++;
    entries.push(entry);
  }
  const differing: ReplayReport['differing'] = entries.filter((x) => x.status === 'differs').map((x) => ({ seq: x.seq, kind: x.kind, what: (x.diff ?? []).join('; ') }));
  if (!sameConfig) differing.unshift({ seq: 0, kind: 'config', what: `the configuration differs: recorded hash ${recorded ? recorded.slice(0, 12) : 'none'}, derived with ${used ? used.slice(0, 12) : 'none'}` });
  return base({
    ok: true, files, applied: counts.same, noted: counts.inputs, differing,
    skipped: counts.cannot ? [{ reason: 'cannot re-derive', count: counts.cannot }] : [],
    skippedList: entries.filter((x) => x.status === 'cannot').slice(0, 200).map((x) => ({ seq: x.seq, kind: x.kind, reason: x.reason ?? '' })),
    rederive: { config: cfg, counts, events: entries },
  });
}
