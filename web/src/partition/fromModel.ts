// The adapter from a loaded model to the input of the pure core: `SceneModel` to `PartitionInput` (docs/design/partitions.md, 8).
// Element bounds of the model are in the viewer frame (y up, shifted by `originShift`); the core works in the IFC project frame
// (metres, Z up), so every box is converted once here with `viewerToIfc`. No DOM, no three.js.

import { viewerToIfc } from '../bcf/model';
import type { SceneModel } from '../types';
import type { PartitionInput } from './types';

export interface FromModelOptions {
  /** Id of the model set; the empty text for a single model. */
  modelSetId?: string;
  /** Property key of the engineering tag confirmed in a field-issue import (`Pset.Prop`); default `Attr.Tag`. */
  tagKey?: string;
}

/** The text of a property value, or undefined for an absent, empty or non-text-like value. */
function textOf(v: unknown): string | undefined {
  if (typeof v === 'string') { const t = v.trim(); return t === '' ? undefined : t; }
  if (typeof v === 'number' && Number.isFinite(v)) return String(v);
  return undefined;
}

/** `Attr.Tag` is the IFC Tag attribute; a key remembered from a field-issue import wins when the element has it. */
export function tagOfProps(props: Record<string, string | number | boolean> | undefined, tagKey?: string): string | undefined {
  if (!props) return undefined;
  return (tagKey ? textOf(props[tagKey]) : undefined) ?? textOf(props['Attr.Tag']);
}

/** The partition input of a model: struct of arrays over its elements in index order. */
export function partitionInputFromModel(model: Pick<SceneModel, 'elements' | 'storeys' | 'originShift'> & Partial<Pick<SceneModel, 'spatial'>>, opts: FromModelOptions = {}): PartitionInput {
  const els = model.elements;
  const n = els.length;
  const boxes = new Float64Array(n * 6);
  const globalIds: string[] = new Array(n);
  const classes: string[] = new Array(n);
  const names: Array<string | undefined> = new Array(n);
  const tags: Array<string | undefined> = new Array(n);
  const storeyOf = new Int32Array(n);
  const shift = model.originShift;
  for (let i = 0; i < n; i++) {
    const e = els[i]!;
    globalIds[i] = e.globalId;
    classes[i] = e.ifcClass;
    names[i] = e.name;
    tags[i] = tagOfProps(e.props, opts.tagKey);
    storeyOf[i] = e.storey ?? -1;
    const b = e.bounds;
    const o = i * 6;
    if (!b || b.length !== 6 || !b.every(Number.isFinite) || b.every((v) => v === 0)) { boxes.fill(NaN, o, o + 6); continue; } // no geometry: no position
    // the two opposite corners of the viewer-frame box, converted, then ordered (the y-up to z-up rotation flips the sign of one axis)
    const lo = viewerToIfc([b[0], b[1], b[2]], shift);
    const hi = viewerToIfc([b[3], b[4], b[5]], shift);
    for (let k = 0; k < 3; k++) { boxes[o + k] = Math.min(lo[k]!, hi[k]!); boxes[o + 3 + k] = Math.max(lo[k]!, hi[k]!); }
  }
  return {
    modelSetId: opts.modelSetId ?? '',
    globalIds, classes, names, tags, boxes,
    spatial: model.spatial ?? null,
    storeys: model.storeys.map((s) => ({ id: s.id, name: s.name, elevation: s.elevation, ...(s.guid ? { guid: s.guid } : {}) })),
    storeyOf,
  };
}
