// Field issues: the level of an issue. Pure. Design section 3. Order: manual, import, element, z; the first that gives a value wins.
//
// FRAME (checked against public/models/fzk-haus.json): `StoreyRecord.elevation` is in the IFC PROJECT frame (metres, Z up), the frame
// of `BcfPin.position` and of IssueField coordinates. It is NOT in the viewer frame: fzk-haus has storeys at 0.0 and 2.7 and
// originShift z = 3.058846, while the element bounds (viewer frame, y up) of the ground floor start at y = -3.05885. So a pin z
// (IFC frame) is compared with elevations directly; a viewer y must first go through `viewerToIfc` (add originShift z).

import type { ElementRecord, SceneModel, StoreyRecord } from '../types';
import type { IssueLevel } from './fieldTypes';

/** A storey counts for a pin when its elevation is at most the pin height plus this (m): a pin on a slab edge belongs to the storey above. */
export const LEVEL_TOLERANCE = 0.3;

type Storeys = readonly StoreyRecord[];

function levelOf(s: StoreyRecord, source: IssueLevel['source']): IssueLevel {
  const out: IssueLevel = { name: s.name, elevation: s.elevation, source };
  if (s.guid) out.storeyGuid = s.guid;
  return out;
}

/** The storey of an element (by element record, viewer index or GlobalId), or null when it has none. */
export function levelOfElement(model: Pick<SceneModel, 'storeys' | 'elements' | 'byGlobalId'>, el: ElementRecord | number | string | undefined): IssueLevel | null {
  let rec: ElementRecord | undefined;
  if (typeof el === 'string') {
    const id = model.byGlobalId.get(el);
    rec = id === undefined ? undefined : model.elements[id];
  } else if (typeof el === 'number') rec = model.elements[el];
  else rec = el;
  if (!rec || rec.storey === null || rec.storey === undefined) return null;
  const s = model.storeys.find((x) => x.id === rec!.storey);
  return s ? levelOf(s, 'element') : null;
}

/**
 * The highest storey whose elevation is at most `z` + 0.3 m; below the lowest storey the lowest. `z` is in the IFC project frame
 * (see the top of this file). Null without storeys or for a non-finite z.
 */
export function levelOfZ(storeys: Storeys, z: number): IssueLevel | null {
  if (!storeys.length || !Number.isFinite(z)) return null;
  let best: StoreyRecord | undefined;
  let lowest = storeys[0]!;
  for (const s of storeys) {
    if (s.elevation < lowest.elevation) lowest = s;
    if (s.elevation <= z + LEVEL_TOLERANCE + 1e-9 && (!best || s.elevation > best.elevation)) best = s;
  }
  return levelOf(best ?? lowest, 'z');
}

/** Level text for matching: case, spaces, a leading `level` / `lvl` / `l` (before a number), leading zeros of a number. */
export function normaliseLevel(s: string): string {
  let t = s.trim().toLowerCase().replace(/[\s_]+/g, ' ');
  const m = /^(?:level|lvl|l)\s*[-.:]?\s*(.+)$/.exec(t);
  if (m && (/^(?:level|lvl)/.test(t) || /^[-+]?\d/.test(m[1]!))) t = m[1]!.trim();
  const n = /^([-+]?)0*(\d+)((?:[.,]\d+)?)$/.exec(t);
  if (n) t = `${n[1] === '-' ? '-' : ''}${n[2]}${n[3]!.replace(',', '.')}`;
  return t;
}

/** The storey a text names, or null. An exact name wins over a normalised match. */
export function levelOfText(storeys: Storeys, text: string, source: IssueLevel['source'] = 'import'): IssueLevel | null {
  const raw = text.trim();
  if (!raw) return null;
  const exact = storeys.find((s) => s.name === raw) ?? storeys.find((s) => s.name.toLowerCase() === raw.toLowerCase());
  if (exact) return levelOf(exact, source);
  const n = normaliseLevel(raw);
  if (!n) return null;
  const hit = storeys.find((s) => normaliseLevel(s.name) === n);
  return hit ? levelOf(hit, source) : null;
}

export interface LevelInput {
  /** The level the topic has now: `manual` is kept as it is. */
  current?: IssueLevel;
  /** Level text from a file. No match keeps the text without `storeyGuid`. */
  text?: string;
  /** GlobalId of the anchor element. */
  elementGuid?: string;
  /** Pin height, IFC project frame. */
  z?: number;
}

/** First of: manual (kept), import text, element storey, pin z. Undefined when none gives a value (also a model without storeys and no text). */
export function deriveLevel(model: Pick<SceneModel, 'storeys' | 'elements' | 'byGlobalId'> | null, o: LevelInput): IssueLevel | undefined {
  if (o.current?.source === 'manual') return o.current;
  const t = o.text?.trim();
  if (t) {
    const hit = model ? levelOfText(model.storeys, t) : null;
    return hit ?? { name: t.slice(0, 200), source: 'import' };
  }
  if (!model || !model.storeys.length) return undefined;
  if (o.elementGuid) {
    const e = levelOfElement(model, o.elementGuid);
    if (e) return e;
  }
  if (o.z !== undefined) return levelOfZ(model.storeys, o.z) ?? undefined;
  return undefined;
}
