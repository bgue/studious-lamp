// The identity runtime: what joins the pure modules of this folder to the open model (geometry, concrete results, sources, ledger).
// DOM-free apart from the Blob and file helpers the callers pass in. The panel is `plugins/identityPanel.ts`.

import { record } from '../ledger/recorder';
import { hashSource } from '../ledger/files';
import { sha256Blob } from '../ledger/sha256';
import { concreteSetProperties } from '../classify/concrete/write';
import type { ConcreteSet } from '../classify/concrete/defs';
import { defaultSchema } from '../classify/schema';
import type { ClassificationSchema } from '../classify/types';
import { WEB_IFC_VERSION } from '../model/ifcBuild';
import type { LoadedModel } from '../model/loader';
import { sourcesOf } from '../ifcsave/source';
import type { IfcSource } from '../ifcsave/source';
import type { Computed, ElementLike } from './compute';
import { computeIdentities, dataSignature, referenceOf } from './compute';
import { buildExport } from './export';
import type { ExportOutput, SaveFn } from './export';
import { preExportChecks, needsConfirmation } from './checks';
import type { Finding } from './checks';
import { validateManifest } from './manifest';
import type { ConcreteManifest } from './manifest';
import { applyReturn, ImportRefused } from './mapping';
import type { Coverage, CurrentElement, ParsedReturn } from './mapping';
import { DEFAULT_REFERENCE_NAMES, parseMappingCsv, parseReturnedIfc, parseReturnedIfcStream } from './returned';
import { coverageOfRestored, recordsOfCoverage, restore } from './mappingStore';
import type { MappingPersistence } from './mappingStore';
import { identityResolution } from './settings';
import { identitySets } from './props';
import { baseName } from './manifest';
import type { PropSpec } from '../ifcsave/families';
import { closedFlagsOf } from './measure';

export const KERNEL = { name: 'web-ifc', version: WEB_IFC_VERSION } as const;

export interface ClassifyLike {
  concrete?: { enabled(): boolean; results(): Record<string, Record<string, unknown>> };
  facets?: { results(): Record<string, unknown> };
  schema?(): unknown;
}

export interface RuntimeHost {
  loaded(): LoadedModel | null;
  classify(): ClassifyLike | undefined;
  /** The revision matcher's pairs (GlobalId now -> GlobalId before) of the open session, when there is one. */
  revisionPairs?(): ReadonlyMap<string, string> | undefined;
  ledgerHead?(): Promise<string>;
  save?: SaveFn;
  now?(): Date;
  /** Where the mapping status is kept between sessions (see mappingStore.ts). Left out: it lives in the session only. */
  mappings?: MappingPersistence;
}

export interface ExportSummary {
  exportId: string;
  elements: number;
  files: Array<{ name: string; bytes: number }>;
  manifestName: string;
  findings: Finding[];
}

const roleOf = (set: ConcreteSet | undefined): string => set?.ConcreteElement?.code ?? '';

export class IdentityRuntime {
  /** The manifests of this session's exports, by export id. */
  readonly exports = new Map<string, ConcreteManifest>();
  lastExport: ConcreteManifest | null = null;
  coverage: Coverage | null = null;
  lastReturn: { kind: 'ifc' | 'csv'; name: string; rows: number } | null = null;
  readonly none = new Map<string, string>();
  referenceNames: string[] = [...DEFAULT_REFERENCE_NAMES];
  private lastComputed: { key: string; computed: Computed } | null = null;

  constructor(private readonly host: RuntimeHost) {}

  private concreteResults(): ReadonlyMap<string, ConcreteSet> {
    const r = this.host.classify()?.concrete?.results() ?? {};
    return new Map(Object.entries(r).filter(([, set]) => !!(set as ConcreteSet).ConcreteElement) as Array<[string, ConcreteSet]>);
  }

  /** How many elements have a concrete role now. */
  concreteCount(): number { return this.host.loaded() ? this.concreteResults().size : 0; }

  sources(): IfcSource[] { const l = this.host.loaded(); return l ? sourcesOf.get(l) ?? [] : []; }

  private elements(): ElementLike[] {
    const l = this.host.loaded();
    return l ? l.model.elements.map((e) => ({ index: e.id, globalId: e.globalId, ifcClass: e.ifcClass, ...(e.file !== undefined ? { file: e.file } : {}), storey: e.storey })) : [];
  }

  /** Ids for the concrete elements of the open model (or any element filter). */
  async compute(o: { resolutionMm?: number; previous?: ConcreteManifest; include?: (e: ElementLike) => boolean; onProgress?(done: number, total: number): void } = {}): Promise<Computed> {
    const l = this.host.loaded();
    if (!l) throw new Error('No model is open.');
    const sets = this.concreteResults();
    const g = l.geometry;
    const position = g.geometry.getAttribute('position').array as ArrayLike<number>;
    const index = (g.geometry.getIndex()?.array ?? new Uint32Array(0)) as ArrayLike<number>;
    const files = this.fileNames();
    const aggregateParents = new Map<string, Set<string>>();
    for (const s of this.sources()) if (s.aggregates) aggregateParents.set(s.fileName, new Set(s.aggregates.map(([p]) => p)));
    const resolutionMm = o.resolutionMm ?? identityResolution();
    const pairs = this.host.revisionPairs?.();
    return computeIdentities({
      mesh: { position, index, ranges: g.ranges, vertexRanges: g.vertexRanges },
      shift: l.model.originShift,
      elements: this.elements(),
      files,
      aggregateParents,
      include: o.include ?? ((e) => sets.has(e.globalId)),
      data: (e) => {
        const set = sets.get(e.globalId);
        if (!set) return undefined;
        const flat = concreteSetProperties(set);
        const mark = set.ConcreteElement?.fields['Mark'];
        return { role: roleOf(set), ...(mark !== undefined ? { mark: String(mark) } : {}), signature: dataSignature(e.ifcClass, flat) };
      },
    }, resolutionMm, { ...(o.previous ? { previous: o.previous } : {}), ...(pairs ? { pairs } : {}), ...(o.onProgress ? { onProgress: o.onProgress } : {}) });
  }

  private fileNames(): string[] {
    const srcs = this.sources();
    if (srcs.length) return srcs.map((s) => s.fileName);
    const l = this.host.loaded();
    return l ? [...new Set(l.model.elements.map((e) => e.file ?? ''))] : [];
  }

  /** Findings of the pre-export checks for a computed set. */
  checks(c: Computed): Finding[] { return preExportChecks(c); }

  /** The typed `XR_Identity` sets for Save IFC (with no export id). */
  async typedSets(o: { onProgress?(done: number, total: number): void } = {}): Promise<{ sets: Map<string, Record<string, PropSpec[]>>; count: number }> {
    const c = await this.compute(o);
    return { sets: identitySets(c.records, c.resolutionMm), count: c.records.length };
  }

  private async hashes(): Promise<void> { for (const s of this.sources()) await hashSource(s); }

  /** The whole export: ids, checks, the IFC and the manifest. `confirmed` is required when a finding asks for it. */
  async exportRebar(o: { confirmed?: boolean; previous?: ConcreteManifest; onProgress?(done: number, total: number): void; schema?: ClassificationSchema } = {}): Promise<ExportOutput & { findings: Finding[]; computed: Computed }> {
    const l = this.host.loaded();
    if (!l) throw new Error('No model is open.');
    if (this.sources().length === 0) throw new Error('This model was not opened from an IFC file in this session, so there is no file to add the ids to. Attach the source IFC first.');
    const computed = await this.compute({ ...(o.previous ? { previous: o.previous } : {}), ...(o.onProgress ? { onProgress: o.onProgress } : {}) });
    const findings = this.checks(computed);
    if (computed.records.length === 0) throw new Error('No element has a concrete role yet. Classify with the Concrete switch on first.');
    if (needsConfirmation(findings) && !o.confirmed) throw new Error('The pre-export checks found problems that need your confirmation.');
    await this.hashes();
    const sets = this.concreteResults();
    const facets = new Map<string, Record<string, string | number | boolean>>();
    for (const [gid, set] of sets) facets.set(gid, concreteSetProperties(set));
    const model = l.model;
    const storeyName = new Map(model.storeys.map((s) => [s.id, s.name]));
    const levels = new Map<string, string>(), references = new Map<string, string>();
    const files = this.fileNames();
    const byGid = new Map(model.elements.map((e) => [e.globalId, e] as const));
    for (const r of computed.records) {
      const e = byGid.get(r.globalId);
      if (!e) continue;
      const k = `${files.indexOf(e.file ?? '') < 0 ? 0 : files.indexOf(e.file ?? '')}|${r.globalId}`;
      const lv = e.storey === null ? undefined : storeyName.get(e.storey);
      if (lv) levels.set(k, lv);
      const ref = referenceOf(e.props, this.referenceNames);
      if (ref) references.set(k, ref);
    }
    const schema = o.schema ?? ((this.host.classify()?.schema?.() as ClassificationSchema | undefined) ?? defaultSchema());
    const ledgerHead = (await this.host.ledgerHead?.()) ?? '';
    const out = await buildExport({
      computed, model, sources: this.sources(), schema, classificationScheme: schema.version ?? schema.title, ledgerHead,
      exportedAt: (this.host.now?.() ?? new Date()).toISOString().replace(/\.\d+Z$/, 'Z'), kernel: KERNEL,
      facets, levels, references, ...(this.host.save ? { save: this.host.save } : {}),
    });
    this.exports.set(out.manifest.exportId, out.manifest);
    this.lastExport = out.manifest;
    return { ...out, findings, computed };
  }

  /** Ledger event for a written export. Never throws. */
  async recordExport(out: ExportOutput, blobs: ReadonlyArray<{ name: string; blob: Blob }>, findings: readonly Finding[]): Promise<void> {
    try {
      const outputs: Array<{ name: string; bytes: number; sha256: string }> = [];
      for (const b of blobs) outputs.push({ name: b.name, bytes: b.blob.size, sha256: await sha256Blob(b.blob) });
      record({ kind: 'export.concrete', data: {
        exportId: out.manifest.exportId, scheme: out.manifest.identity.scheme, resolutionMm: out.manifest.identity.resolutionMm, elements: out.manifest.elements.length,
        sources: out.manifest.sources.map((s) => ({ name: s.file, sha256: s.sha256 })), warnings: findings.filter((f) => f.confirm).map((f) => ({ kind: f.kind, count: f.count })), outputs,
      } });
    } catch (e) { console.info('[ledger] could not record the export:', e instanceof Error ? e.message : String(e)); }
  }

  /** The elements of the model now, with the ids they have now, for the stale check of an import. */
  async currentElements(): Promise<CurrentElement[]> {
    const l = this.host.loaded();
    if (!l) return [];
    const c = await this.compute({ ...(this.lastExport ? { previous: this.lastExport } : {}) });
    const files = this.fileNames();
    const byGid = new Map(l.model.elements.map((e) => [e.globalId, e] as const));
    const names = new Map(l.model.storeys.map((s) => [s.id, s.name]));
    return c.records.map((r, i) => {
      const e = byGid.get(r.globalId)!;
      return { uid: r.uid, previousUid: r.previousUid, file: files[r.source] ?? '', globalId: r.globalId, ifcClass: r.ifcClass, shapeKey: r.shapeKey, signature: r.signature, role: r.role, level: e.storey === null ? '' : names.get(e.storey) ?? '', index: c.indexOf[i]! };
    });
  }

  /** Read a returned file and apply it against the manifest of its export. Refuses (throws `ImportRefused`) before anything is changed. */
  async importMapping(file: { name: string; text?: string; blob?: Blob }, manifest: ConcreteManifest | undefined = this.lastExport ?? undefined, o: { current?: boolean } = {}): Promise<Coverage> {
    if (!manifest) throw new ImportRefused('There is no export to match against. Export for rebar mapping first, or open the manifest (.xray-concrete.json) of the export.');
    const bad = validateManifest(manifest);
    if (bad.length) throw new ImportRefused(`The manifest is not valid: ${bad[0]}`);
    // A Blob or File is read in chunks (the returned IFC may be hundreds of megabytes); text is for CSV and callers that have only text.
    const first = file.text !== undefined ? file.text.slice(0, 4096) : new TextDecoder().decode(new Uint8Array(await file.blob!.slice(0, 4096).arrayBuffer()));
    const isCsv = /\.csv$/i.test(file.name) || (!/ISO-10303-21/i.test(first) && /,|;/.test(first.split('\n', 1)[0] ?? ''));
    const ifcOpts = { referenceNames: this.referenceNames, source: baseName(file.name) };
    const ret: ParsedReturn = isCsv ? parseMappingCsv(file.text ?? (await file.blob!.text()))
      : file.blob && file.text === undefined ? await parseReturnedIfcStream(file.blob, ifcOpts) : parseReturnedIfc(file.text!, ifcOpts);
    if (ret.rows.length === 0 && ret.notes.length) throw new ImportRefused(ret.notes[0]!);
    const current = o.current === false || !this.host.loaded() ? undefined : await this.currentElements();
    const cov = applyReturn(manifest, ret, { ...(current ? { current } : {}), none: this.none, kernel: KERNEL });
    this.coverage = cov;
    this.exports.set(manifest.exportId, manifest);
    this.lastReturn = { kind: ret.kind, name: baseName(file.name), rows: ret.rows.length };
    await this.saveMapping(manifest);
    record({ kind: 'import.rebar-mapping', data: { exportId: manifest.exportId, input: ret.kind, file: baseName(file.name), rows: ret.rows.length, counts: cov.counts, resolutionMm: manifest.identity.resolutionMm } });
    return cov;
  }

  /** Mark elements as intentionally without rebar, with a reason; re-applies the last import when there is one. */
  markNone(uids: readonly string[], reason: string): void {
    for (const u of uids) this.none.set(u, reason);
    if (this.coverage) for (const it of this.coverage.items) if (uids.includes(it.uid) && it.status === 'unmapped') { it.status = 'none'; it.reason = reason || 'Marked intentionally without rebar'; this.coverage.counts.unmapped--; this.coverage.counts.none++; }
    if (this.coverage) this.reindex();
    void this.saveMapping();
    record({ kind: 'import.rebar-mapping', data: { exportId: this.coverage?.exportId ?? '', mark: 'none', count: uids.length, reason } });
  }

  /** The hash of each source file of the open model, by file name (streamed once, then remembered on the source). */
  private async sourceHashes(): Promise<Map<string, string>> {
    const out = new Map<string, string>();
    for (const src of this.sources()) out.set(src.fileName, await hashSource(src));
    return out;
  }

  /** Keep the coverage with the review decisions' kind of store. A store that fails does not fail the import: the status stays in the session. */
  async saveMapping(manifest: ConcreteManifest | undefined = this.coverage ? this.exports.get(this.coverage.exportId) : undefined): Promise<boolean> {
    const store = this.host.mappings;
    if (!store || !this.coverage || !manifest) return false;
    try {
      await store.put(recordsOfCoverage(this.coverage, { manifest, sourceHashes: await this.sourceHashes(), lastReturn: this.lastReturn, ...(this.host.now ? { now: this.host.now() } : {}) }));
      return true;
    } catch (e) { console.info('[identity] could not save the mapping status:', e instanceof Error ? e.message : String(e)); return false; }
  }

  /** Load the saved status of an export back as the coverage, marking what no longer applies as stale. Null when nothing is saved. */
  async restoreMapping(exportId: string): Promise<Coverage | null> {
    const store = this.host.mappings;
    if (!store || !this.host.loaded()) return null;
    const records = await store.loadAll();
    const r = restore(records, { current: await this.currentElements(), sourceHashes: await this.sourceHashes() }, exportId);
    if (r.items.length === 0) return null;
    this.coverage = coverageOfRestored(exportId, r);
    for (const it of this.coverage.items) if (it.status === 'none') this.none.set(it.uid, it.reason);
    this.reindex();
    return this.coverage;
  }

  private reindex(): void {
    const c = this.coverage!;
    for (const lv of c.byLevelRole.values()) for (const m of lv.values()) for (const k of Object.keys(m) as Array<keyof typeof m>) m[k] = 0;
    for (const it of c.items) {
      const lv = it.level || '(no level)', rl = it.role || '(no role)';
      let m = c.byLevelRole.get(lv);
      if (!m) c.byLevelRole.set(lv, (m = new Map()));
      let r = m.get(rl);
      if (!r) m.set(rl, (r = { mapped: 0, unmapped: 0, stale: 0, conflict: 0, orphan: 0, none: 0 }));
      r[it.status]++;
    }
  }
}

export { closedFlagsOf };
