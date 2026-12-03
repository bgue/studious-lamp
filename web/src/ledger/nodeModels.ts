// Model files for re-derive under Node: an IFC file is read with web-ifc (the viewer's own reader and merge, `model/ifcRaw` and
// `model/ifcBuild`), then handed to `derive.ts` as a classifier source and as the arrays the element ids are measured on. Imported by the
// CLI bundle and the tests only: it needs the web-ifc wasm, so the viewer does not bundle it. No DOM.

import { createModelSource } from '../classify/ports';
import { buildMergedData } from '../model/ifcBuild';
import { createIfcApi, extractIfc } from '../model/ifcRaw';
import { spatialFromJson } from '../model/ifcSpatial';
import { authorRefMap, normaliseRecord, normaliseRelations } from '../model/loader';
import { rangesOfPairs } from '../revision/geomSig';
import type { DeriveModel, DerivedInput } from './derive';
import { sha256HexSync } from './sha256';

export interface NodeFile { name: string; bytes: Uint8Array }

/**
 * One file as a derivation input. The wasm file of web-ifc is named by `wasmPath`. Each file is read on its own, so the ids and the
 * classification of a file do not depend on the others of the set.
 */
export async function loadNodeModel(file: NodeFile, wasmPath: string): Promise<DerivedInput> {
  const api = await createIfcApi({ url: wasmPath });
  const raw = await extractIfc(api, file.bytes, file.name);
  const built = buildMergedData([raw], { edges: 'none' });
  const a = built.arrays;
  const elements = built.records.map((r, i) => normaliseRecord(r, i));
  const authorRefs = authorRefMap(built.head.authorRefs);
  const spatial = built.head.spatial ? spatialFromJson(built.head.spatial, elements.map((e) => e.globalId)) : undefined;
  const model = createModelSource(elements, { storeys: built.head.storeys ?? [], relations: normaliseRelations(built.head.relations), ...(authorRefs ? { authorRefs } : {}), ...(spatial ? { spatial } : {}) });
  const aggregates = raw.saveInfo?.aggregates;
  return {
    model,
    identity: {
      mesh: { position: a.position, index: a.index, ranges: rangesOfPairs(a.ranges), vertexRanges: rangesOfPairs(a.vertexRanges) },
      shift: built.head.originShift,
      elements: elements.map((e) => ({ index: e.id, globalId: e.globalId, ifcClass: e.ifcClass, file: file.name, storey: e.storey })),
      ...(aggregates?.length ? { aggregateParents: new Set(aggregates.map(([p]) => p)) } : {}),
    },
  };
}

/** The files as `DeriveModel`s: hashed now (`hash` may be node:crypto's, faster for big files), read when first asked. */
export function nodeModels(files: readonly NodeFile[], wasmPath: string, hash: (b: Uint8Array) => string = sha256HexSync): DeriveModel[] {
  return files.map((f) => ({ name: f.name, sha256: hash(f.bytes), load: () => loadNodeModel(f, wasmPath) }));
}
