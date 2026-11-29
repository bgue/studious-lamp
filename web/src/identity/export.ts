// "Export for rebar mapping" (concrete-export.md sections 5 and 9): the IFC with `XR_Identity` and the concrete facets, plus the sidecar
// manifest. Pure orchestration over the save pipeline (`src/ifcsave`); the dialog and the file writing are in `plugins/identityExport.ts`.

import type { ClassificationSchema } from '../classify/types';
import { planOf } from '../ifcsave/collect';
import { DEFAULT_SAVE_OPTIONS } from '../ifcsave/plan';
import type { SaveOptions } from '../ifcsave/plan';
import { runSave } from '../ifcsave/run';
import type { SaveJob, SavedFile } from '../ifcsave/run';
import type { IfcSource } from '../ifcsave/source';
import type { SceneModel } from '../types';
import type { Computed } from './compute';
import { buildManifest, manifestName, warningLines } from './manifest';
import type { ConcreteManifest, ManifestAggregate } from './manifest';
import { identitySets } from './props';

export type SaveFn = (jobs: readonly SaveJob[], schema: ClassificationSchema, o: SaveOptions) => Promise<SavedFile[]>;

export interface ExportRequest {
  computed: Computed;
  model: Pick<SceneModel, 'elements'>;
  sources: readonly IfcSource[];
  schema: ClassificationSchema;
  classificationScheme: string;
  ledgerHead: string;
  exportedAt: string;
  kernel: { name: string; version: string };
  /** Flat `XR_<Set>.<Field>` properties by GlobalId, written beside the ids (concrete facets). */
  facets?: ReadonlyMap<string, Readonly<Record<string, string | number | boolean>>>;
  levels?: ReadonlyMap<string, string>;
  references?: ReadonlyMap<string, string>;
  toolVersion?: string;
  save?: SaveFn;
}

export interface ExportOutput {
  manifest: ConcreteManifest;
  manifestText: string;
  manifestName: string;
  files: SavedFile[];
}

/** Properties that the first rebar export does not write (pours and host groups wait for the 4D side). */
export const WITHHELD_FIELDS = /\.(PourId|HostGroup)$/;

/** The facet properties of the elements that have an id, without the withheld fields. */
export function exportFacets(all: ReadonlyMap<string, Readonly<Record<string, string | number | boolean>>>, uidGids: ReadonlySet<string>): Map<string, Record<string, string | number | boolean>> {
  const out = new Map<string, Record<string, string | number | boolean>>();
  for (const [gid, flat] of all) {
    if (!uidGids.has(gid)) continue;
    const keep: Record<string, string | number | boolean> = {};
    for (const [k, v] of Object.entries(flat)) if (!WITHHELD_FIELDS.test(k)) keep[k] = v;
    if (Object.keys(keep).length) out.set(gid, keep);
  }
  return out;
}

export async function buildExport(r: ExportRequest): Promise<ExportOutput> {
  const c = r.computed;
  const aggregates: ManifestAggregate[] = [];
  const uidOfGid = new Map<string, string>();
  for (const rec of c.records) uidOfGid.set(`${rec.source}|${rec.globalId}`, rec.uid);
  r.sources.forEach((s, si) => {
    for (const [parent, kids] of s.aggregates ?? []) {
      const ch = kids.map((k) => uidOfGid.get(`${si}|${k}`)).filter((u): u is string => !!u);
      if (ch.length) aggregates.push({ globalId: parent, source: si, children: ch });
    }
  });
  const manifest = buildManifest({
    exportedAt: r.exportedAt, classificationScheme: r.classificationScheme, ledgerHead: r.ledgerHead, resolutionMm: c.resolutionMm, kernel: r.kernel,
    sources: r.sources.map((s) => ({ file: s.fileName, sha256: s.sha256 ?? '', schema: s.schema, unitToMetre: s.unitToMetre ?? 1 })),
    records: c.records, ...(r.levels ? { levels: r.levels } : {}), ...(r.references ? { references: r.references } : {}), aggregates, warnings: warningLines(c.warnings),
  });
  const gids = new Set(c.records.map((x) => x.globalId));
  const facets = r.facets ? exportFacets(r.facets, gids) : new Map();
  const o: SaveOptions = { ...DEFAULT_SAVE_OPTIONS, includeCleanupMarks: false, includeFacets: facets.size > 0, includeIdentity: true, scope: 'all', toolVersion: r.toolVersion ?? 'xray-viewer' };
  const plans = planOf({
    model: r.model, sources: r.sources, results: [], schema: r.schema, options: o,
    ...(facets.size ? { facets } : {}), typedSets: identitySets(c.records, c.resolutionMm, manifest.exportId),
  });
  const jobs: SaveJob[] = plans.map((plan) => {
    const s = r.sources.find((x) => x.fileName === plan.fileName);
    if (!s) throw new Error(`No source file for ${plan.fileName}. Attach the source IFC first.`);
    return { plan, blob: s.blob };
  });
  const save = r.save ?? ((j, sc, op) => runSave(j, sc, op));
  const saved = await save(jobs, r.schema, o);
  return { manifest, manifestText: `${JSON.stringify(manifest, null, 1)}\n`, manifestName: manifestName(r.sources[0]?.fileName ?? 'model.ifc'), files: saved };
}
