// The signature of one element for the decision store: what a decision was made on. A stored decision applies only while the element
// still has this signature. It reuses the revision comparison on purpose (revision/geomSig.ts for the geometry numbers, revision/match.ts
// compareShape for the geometry and placement test, revision/diff.ts rules for the properties: Attr.*, Xray_ and XR_ keys are not
// compared, storeys compare by name and elevation), so "changed" means the same here as in the revision walk. Pure, no DOM.
//
//   a    hash of class, type, predefined type, name, tag, description, material and systems
//   p    hash of the properties that every props mode reads (Pset_*Common and the base quantities), numbers to 4 digits; null when the
//        element has no loaded properties (then properties are not compared: a model opened without them must not call everything stale)
//   st   storey name and elevation
//   g    area, volume, world centroid (x y z), the three moments and the extent (x y z): the 11 numbers of geomSig.ts, centroid in the
//        IFC frame plus the origin shift, so a federated load (other shift) compares in metres. Absent when no signatures were computed.

import { COMMON_QTY_NAMES, isBaseQtoSet, isCommonPset } from '../model/ifcProps';
import { frameOf } from '../revision/match';
import type { Frame } from '../revision/match';
import { compareShape } from '../revision/match';
import { hash32 } from '../revision/snapshot';
import { DEFAULT_REVISION_OPTIONS, SIG_STRIDE } from '../revision/types';
import type { RevisionOptions } from '../revision/types';
import type { ElementRecord, SceneModel } from '../types';

export const SIGNATURE_VERSION = 1;

export interface ElementSignature {
  v: number;
  a: string;
  p: string | null;
  st: { name: string; elevation: number } | null;
  g?: number[];
}

export type ChangeReason = 'attributes' | 'properties' | 'storey' | 'geometry' | 'placement';

/** What each reason says in the walk. */
export const REASON_TEXT: Record<ChangeReason, string> = {
  attributes: 'its class, type, name, material or systems',
  properties: 'its properties',
  storey: 'its storey',
  geometry: 'its shape',
  placement: 'its position',
};

const wide = (s: string): string => `${hash32(s).toString(16).padStart(8, '0')}${hash32(`${s}#`).toString(16).padStart(8, '0')}`;
const str = (v: unknown): string => (typeof v === 'string' ? v : v === undefined || v === null ? '' : String(v));
const four = (v: string | number | boolean): string => (typeof v === 'number' ? (Number.isFinite(v) ? Number(v.toPrecision(4)).toString() : 'NaN') : String(v));

/** Is the property one that every props mode reads, and that the revision comparison compares? */
export function stableProp(key: string, o: Pick<RevisionOptions, 'ignoreProps'> = DEFAULT_REVISION_OPTIONS): boolean {
  if (key.startsWith('Attr.') || o.ignoreProps.some((p) => key.startsWith(p))) return false;
  const dot = key.indexOf('.');
  if (dot <= 0) return false;
  const set = key.slice(0, dot);
  return isCommonPset(set) || (isBaseQtoSet(set) && COMMON_QTY_NAMES.has(key.slice(dot + 1)));
}

/** Builds signatures for the elements of one model (the systems and storeys are indexed once). */
export class SignatureContext {
  private readonly systems = new Map<number, string[]>();
  private readonly storeys: Map<number, { name: string; elevation: number }>;

  /** @param sig geomSig.ts signatures of the model, 11 floats per element in element order (null: no geometry numbers yet). */
  constructor(private readonly model: Pick<SceneModel, 'elements' | 'storeys' | 'relations' | 'originShift'>, private readonly sig: Float32Array | null = null) {
    for (const s of model.relations.systems) for (const id of s.elements) (this.systems.get(id) ?? this.systems.set(id, []).get(id)!).push(s.name);
    this.storeys = new Map(model.storeys.map((s) => [s.id, { name: s.name, elevation: s.elevation }]));
  }

  get hasGeometry(): boolean {
    return this.sig !== null;
  }

  of(e: ElementRecord): ElementSignature {
    const props = e.props;
    const a = wide([e.ifcClass, str(props?.['Attr.ObjectType']), str(props?.['Attr.PredefinedType']), e.name ?? '', str(props?.['Attr.Tag']), str(props?.['Attr.Description']), e.material ?? '', [...(this.systems.get(e.id) ?? [])].sort().join('+')].join('\u0001'));
    let p: string | null = null;
    if (props && Object.keys(props).length > 0) {
      const keys = Object.keys(props).filter((k) => stableProp(k)).sort();
      p = wide(keys.map((k) => `${k}=${four(props[k]!)}`).join('\u0001'));
    }
    const sig: ElementSignature = { v: SIGNATURE_VERSION, a, p, st: e.storey === null ? null : this.storeys.get(e.storey) ?? null };
    const g = this.sig ? this.geometryOf(e.id) : undefined;
    if (g) sig.g = g;
    return sig;
  }

  private geometryOf(index: number): number[] | undefined {
    const s = this.sig!;
    const o = index * SIG_STRIDE;
    if (o + SIG_STRIDE > s.length || !(s[o]! > 0)) return undefined;
    const sh = this.model.originShift;
    const r = (x: number): number => Number(x.toPrecision(8));
    return [s[o]!, s[o + 1]!, s[o + 2]! + sh[0], s[o + 3]! + sh[1], s[o + 4]! + sh[2], s[o + 5]!, s[o + 6]!, s[o + 7]!, s[o + 8]!, s[o + 9]!, s[o + 10]!].map(r);
  }
}

function frameOfG(g: readonly number[]): Frame {
  const f = (v: number): Float64Array => Float64Array.of(v);
  return { n: 1, area: f(g[0]!), vol: f(g[1]!), cx: f(g[2]!), cy: f(g[3]!), cz: f(g[4]!), m1: f(g[5]!), m2: f(g[6]!), m3: f(g[7]!), ex: f(g[8]!), ey: f(g[9]!), ez: f(g[10]!), diag: f(Math.hypot(g[8]!, g[9]!, g[10]!)) };
}

/**
 * What differs between the signature a decision was made on and the element now. Empty: unchanged, the decision applies. A part that one
 * side does not have (no geometry numbers yet, no loaded properties) is not compared.
 */
export function compareSignatures(then: ElementSignature, now: ElementSignature, o: RevisionOptions = DEFAULT_REVISION_OPTIONS): ChangeReason[] {
  const out: ChangeReason[] = [];
  if (then.a !== now.a) out.push('attributes');
  if (then.p !== null && now.p !== null && then.p !== now.p) out.push('properties');
  const sa = then.st, sb = now.st;
  if (sa || sb) {
    if (!sa || !sb || sa.name !== sb.name || Math.abs(sa.elevation - sb.elevation) > o.elevationTol) out.push('storey');
  }
  if (then.g && now.g) {
    const shape = compareShape(frameOfG(then.g), 0, frameOfG(now.g), 0, o);
    for (const f of shape.flags) if (f === 'geometry' || f === 'placement') out.push(f);
  }
  return out;
}

/** Plain-language list: "its shape and its position". */
export function reasonsText(r: readonly ChangeReason[]): string {
  const t = r.map((x) => REASON_TEXT[x]);
  return t.length < 2 ? (t[0] ?? '') : `${t.slice(0, -1).join(', ')} and ${t[t.length - 1]}`;
}

/**
 * Whether a stored decision may be applied now. `checking`: the decision was made on an element whose shape was signed (`g`), and the
 * geometry signatures of this load are not computed yet, so the shape cannot be compared: the decision must not apply as certified
 * until they exist. `changed`: the comparison found reasons (or the shape was signed then and the element has no geometry numbers now,
 * although the signatures are computed). `ok`: the decision applies.
 */
export type SignatureCheck = { state: 'ok' } | { state: 'checking' } | { state: 'changed'; reasons: ChangeReason[] };

export function checkSignature(then: ElementSignature | undefined, now: () => ElementSignature, geometryReady: boolean, o: RevisionOptions = DEFAULT_REVISION_OPTIONS): SignatureCheck {
  if (!then) return { state: 'ok' };
  if (then.g && !geometryReady) return { state: 'checking' };
  const cur = now();
  const reasons = compareSignatures(then, cur, o);
  if (then.g && !cur.g && !reasons.includes('geometry')) reasons.push('geometry');
  return reasons.length ? { state: 'changed', reasons } : { state: 'ok' };
}
