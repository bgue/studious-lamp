// Re-derive mode of the ledger replay: the derived results of a recorded event (classification, element ids) are computed again from the model
// files and the recorded configuration, and compared with what the ledger holds. The pieces here are pure and Node-safe: models come in
// through the `DeriveModel` port (the CLI loads IFC files with `nodeModels.ts`; a test can hand over any ModelSource). No DOM.
//
// What is derived: `classify.run` (discipline, sub-discipline, division, source, confidence, review flags of every recorded element, with the
// rules, or the mock provider) and `export.concrete` (the element ids of the recorded elements at the identity resolution of the
// configuration). What cannot be: a model-backed provider (decision, d3, webllm, jev), `facets.run` (needs the viewer's ray casting), and the
// bytes of saved or exported files. Everything else in a ledger (decisions, settings, model changes) is an input, not a result.

import { classifyModel } from '../classify/batch';
import type { BatchOptions } from '../classify/batch';
import { defaultSchema } from '../classify/schema';
import type { GeometrySource, ModelSource } from '../classify/ports';
import { createMockProvider } from '../classify/providers/mock';
import type { ClassificationSchema, ClassifyResult, DecisionModel } from '../classify/types';
import { computeIdentities } from '../identity/compute';
import type { ElementLike } from '../identity/compute';
import type { MeshSource } from '../identity/measure';
import { DEFAULT_RESOLUTION_MM, validResolution } from '../identity/scheme';
import { digestLines, packResult, resultsDigest } from './digest';
import type { LedgerEvent, LedgerHeader } from './types';

/** What a model file gives the derivations. */
export interface DerivedInput {
  /** The classifier's view of the file. */
  model: ModelSource;
  geometry?: GeometrySource;
  /** The arrays the element ids are measured on; null when the file has no geometry. */
  identity: { mesh: MeshSource; shift: [number, number, number]; elements: ElementLike[]; aggregateParents?: ReadonlySet<string> } | null;
}

export interface DeriveModel {
  name: string;
  sha256: string;
  load(): Promise<DerivedInput>;
}

export interface DeriveEnv {
  models: readonly DeriveModel[];
  /** The configuration to derive with. Default: the ledger header's own, so that nothing changes unless a person changes it. */
  config?: Record<string, unknown>;
  schema?: ClassificationSchema;
}

export type DeriveStatus = 'same' | 'differs' | 'cannot';

export interface DeriveEntry {
  seq: number;
  kind: string;
  status: DeriveStatus;
  /** For 'differs': short lines, the summary first. */
  diff?: string[];
  /** For 'cannot': why. */
  reason?: string;
  /** The configuration hash recorded on the event, when it is not the one derived with. */
  configHash?: { recorded: string; used: string };
}

/** The kinds that are results of a run; the others are inputs (decisions, settings, model changes) or files (see `OUTPUT_KINDS`). */
export const DERIVED_KINDS = ['classify.run', 'facets.run', 'export.concrete'] as const;
/** Saved and exported files: their bytes come from the save pipeline, which a Node run does not repeat. */
export const OUTPUT_KINDS: ReadonlySet<string> = new Set(['save.ifc', 'export.cleaned-ifc', 'export.manifest']);

const stripFederation = (gid: string): string => (gid.indexOf('~') < 0 ? gid : gid.replace(/~\d+$/, ''));
const short = (h: string): string => h.slice(0, 12);
const MAX_LINES = 5;

/** Lines of a diff: `summary`, then at most five element lines and a count of the rest. */
export function diffLines(summary: string, lines: readonly string[]): string[] {
  const out = [summary, ...lines.slice(0, MAX_LINES)];
  if (lines.length > MAX_LINES) out.push(`... and ${lines.length - MAX_LINES} more`);
  return out;
}

// ---------------------------------------------------------------- classification

type Row = readonly unknown[];

/** The fields of a result row that count as the result (the text fields, rationale and model, are not compared). */
function rowDiff(rec: Row, now: Row): string[] {
  const out: string[] = [];
  const f = (name: string, i: number, num = false): void => {
    const a = rec[i], b = now[i];
    if (num ? Math.abs(Number(a) - Number(b)) > 1e-9 : a !== b) out.push(`${name} ${String(a || '-')} -> ${String(b || '-')}`);
  };
  f('discipline', 1); f('sub-discipline', 3); f('division', 5); f('source', 8); f('confidence', 2, true);
  f('needs review', 9); f('unsure', 10);
  return out;
}

export interface DerivedRun { rows: Map<string, Row>; errors: string[] }

/** Compare recorded rows with derived rows. `scoped`: the recorded rows are the scope, so derived elements outside them do not count. */
export function compareRows(recorded: readonly Row[], derived: ReadonlyMap<string, Row>): { same: boolean; diff: string[] } {
  const lines: string[] = [];
  const seen = new Set<string>();
  let differing = 0;
  for (const r of recorded) {
    const gid = stripFederation(String(r[0]));
    seen.add(gid);
    const d = derived.get(gid);
    if (!d) { differing++; lines.push(`${gid}: not in the derived result`); continue; }
    const df = rowDiff(r, d);
    if (df.length) { differing++; lines.push(`${gid}: ${df.join(', ')}`); }
  }
  return differing === 0 ? { same: true, diff: [] } : { same: false, diff: diffLines(`${differing} of ${recorded.length} elements differ`, lines) };
}

const asRows = (v: unknown): Row[] | null => (Array.isArray(v) ? (v as Row[]) : null);

/** Providers that this core can run again. */
function providerOf(kind: string): { provider: DecisionModel | null } | { reason: string } {
  if (kind === 'off' || kind === 'rules') return { provider: null };
  if (kind === 'mock') return { provider: createMockProvider() };
  return { reason: `the provider "${kind}" is model-backed and cannot run under Node here (re-derive handles rules and mock runs)` };
}

export async function deriveClassify(e: LedgerEvent, header: LedgerHeader, models: readonly DerivedInput[], env: DeriveEnv): Promise<Pick<DeriveEntry, 'status' | 'diff' | 'reason'>> {
  const d = (e.data ?? {}) as Record<string, unknown>;
  const p = providerOf(String(d['provider'] ?? 'off'));
  if ('reason' in p) return { status: 'cannot', reason: p.reason };
  const settings = header.settings.classify as { schemaUrl?: unknown; answerMode?: unknown };
  if (typeof settings.schemaUrl === 'string' && settings.schemaUrl !== '' && !env.schema) return { status: 'cannot', reason: `the classification schema came from ${settings.schemaUrl}, which the ledger does not hold` };
  if (d['rulesMode'] === 'off') return { status: 'cannot', reason: 'the run had the rules switched off, which the batch core does not support' };
  const rows = asRows(d['results']);
  const scope = (d['scope'] as { kind?: string } | undefined)?.kind ?? 'all';
  if (!rows && scope !== 'all') return { status: 'cannot', reason: 'the run covered a part of the model and its rows were not stored' };
  const only = scope !== 'all' && rows ? new Set(rows.map((r) => stripFederation(String(r[0])))) : null;
  const schema = env.schema ?? defaultSchema();
  const derived = new Map<string, Row>();
  const results: ClassifyResult[] = [];
  const errors: string[] = [];
  for (const m of models) {
    const o: BatchOptions = {
      schema, facets: ['discipline'], provider: p.provider,
      // the answer mode of the recorded settings (absent: `first`), so that a run that was made by consensus is derived by consensus
      ...(settings.answerMode === 'consensus' || settings.answerMode === 'first' ? { answerMode: settings.answerMode } : {}),
      ...(typeof d['minConfidence'] === 'number' ? { minConfidence: d['minConfidence'] } : {}),
      ...(only ? { only: [...only].filter((g) => m.model.byGlobalId.has(g)) } : {}),
    };
    const r = await classifyModel(m.model, o);
    // a rules-only run reports that elements without a final rule were left unclassified; that is the run, not a failure
    if (p.provider) errors.push(...r.stats.errors);
    for (const res of r.results) { derived.set(stripFederation(res.id), packResult(res)); results.push(res); }
  }
  if (errors.length) return { status: 'cannot', reason: `the classifier reported: ${errors[0]}` };
  if (rows) {
    const c = compareRows(rows, derived);
    return c.same ? { status: 'same' } : { status: 'differs', diff: c.diff };
  }
  // no rows stored (a very large run): only the digest can be compared
  if (typeof d['digest'] !== 'string') return { status: 'cannot', reason: 'the run stored neither its rows nor a digest' };
  const now = resultsDigest(results);
  return now === d['digest'] ? { status: 'same' } : { status: 'differs', diff: [`the digest of the results differs (${short(d['digest'])} -> ${short(now)}); the rows were not stored, so the elements cannot be named`] };
}

// ---------------------------------------------------------------- element ids

/** The recorded part of an id export: for each source file hash, the elements that got an id. */
export interface IdentityRows { [sha256: string]: Array<[string, string]> }

/** Rows for the event: `[globalId, uid]` per source file hash (the hash of the file that the element is in). */
export function identityRows(records: ReadonlyArray<{ source: number; globalId: string; uid: string }>, sourceHashes: readonly string[]): IdentityRows {
  const out: IdentityRows = {};
  for (const r of records) (out[sourceHashes[r.source] ?? ''] ??= []).push([r.globalId, r.uid]);
  return out;
}

/** The digest of an export's ids: sorted `hash|globalId|uid` lines. */
export function identityDigest(rows: IdentityRows): string {
  const lines: string[] = [];
  for (const [h, list] of Object.entries(rows)) for (const [g, u] of list) lines.push(`${h}|${g}|${u}`);
  return digestLines(lines);
}

/** The identity resolution (mm) of a configuration; undefined when it has none. */
export function resolutionOf(config: Record<string, unknown> | undefined): number | undefined {
  const r = (config?.['identity'] as { resolution?: unknown } | undefined)?.resolution;
  return validResolution(r) ? r : undefined;
}

export async function deriveIdentity(e: LedgerEvent, byHash: ReadonlyMap<string, { name: string; input: () => Promise<DerivedInput> }>, config: Record<string, unknown> | undefined): Promise<Pick<DeriveEntry, 'status' | 'diff' | 'reason'>> {
  const d = (e.data ?? {}) as Record<string, unknown>;
  const rec = d['identity'] as { rows?: IdentityRows } | undefined;
  const rows = rec?.rows;
  if (!rows || typeof rows !== 'object') return { status: 'cannot', reason: 'the export did not store which elements got an id (older ledger, or too many elements)' };
  const recordedRes = typeof d['resolutionMm'] === 'number' ? d['resolutionMm'] : undefined;
  const res = resolutionOf(config) ?? recordedRes ?? DEFAULT_RESOLUTION_MM;
  const lines: string[] = [];
  let total = 0, differing = 0;
  for (const [hash, list] of Object.entries(rows)) {
    const m = byHash.get(hash);
    if (!m) return { status: 'cannot', reason: `the source file ${short(hash)} is not among the files given` };
    const input = await m.input();
    if (!input.identity) return { status: 'cannot', reason: `${m.name} has no geometry to measure` };
    const want = new Set(list.map(([g]) => g));
    const c = await computeIdentities({ mesh: input.identity.mesh, shift: input.identity.shift, elements: input.identity.elements, files: [m.name], include: (el) => want.has(el.globalId), ...(input.identity.aggregateParents ? { aggregateParents: new Map([[m.name, input.identity.aggregateParents]]) } : {}) }, res);
    const now = new Map(c.records.map((r) => [r.globalId, r.uid]));
    for (const [g, uid] of list) {
      total++;
      const n = now.get(g);
      if (n === uid) continue;
      differing++;
      lines.push(`${g}: ${uid} -> ${n ?? 'no id (no geometry or not an element now)'}`);
    }
  }
  const head: string[] = [];
  if (recordedRes !== undefined && recordedRes !== res) head.push(`identity resolution ${recordedRes} mm -> ${res} mm`);
  if (differing === 0 && head.length === 0) return { status: 'same' };
  return { status: 'differs', diff: [...head, ...diffLines(`${differing} of ${total} element ids differ`, lines)] };
}

/** The `identity` part of an `export.concrete` event: the ids of the export, per source file hash, with their digest (what re-derive compares). */
export function identityEventData(manifest: { sources: ReadonlyArray<{ sha256: string }>; elements: ReadonlyArray<{ source: number; globalId: string; uid: string }> }, max = 20000): { digest: string; count: number; rows?: IdentityRows } {
  const rows = identityRows(manifest.elements, manifest.sources.map((s) => s.sha256));
  const count = manifest.elements.length;
  return { digest: identityDigest(rows), count, ...(count <= max ? { rows } : {}) };
}
