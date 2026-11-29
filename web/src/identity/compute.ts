// Ids for the elements of the open model: which elements get one (leaf elements with body geometry, through any element filter), the exact
// measure of each, the ids, and PreviousUid against an earlier manifest. Pure apart from the page-yielding of `measureAll`.

import { assignIdentities } from './assign';
import type { IdentityInput, IdentityRecord, IdentityWarning } from './assign';
import { measureAll } from './measure';
import type { MeshSource } from './measure';
import type { ConcreteManifest } from './manifest';
import { matchPrevious } from './previous';
import type { PreviousResult } from './previous';
import type { HashFn } from './scheme';
import { crockford } from './scheme';
import { sha256HexSync } from '../ledger/sha256';

export interface ElementLike {
  index: number;
  globalId: string;
  ifcClass: string;
  file?: string;
  storey: number | null;
}

export interface ElementData {
  role?: string;
  mark?: string;
  /** Digest of the data that makes a mapping stale (see `dataSignature`). */
  signature?: string;
}

export interface ComputeInput {
  mesh: MeshSource;
  /** The model's origin shift (IFC frame). */
  shift: readonly [number, number, number];
  elements: readonly ElementLike[];
  /** File names in source order (the index in the manifest). */
  files: readonly string[];
  /** Per file name: GlobalIds of decomposed parents (they get no id). */
  aggregateParents?: ReadonlyMap<string, ReadonlySet<string>>;
  /** The element filter: which elements get an id. */
  include(e: ElementLike): boolean;
  data?(e: ElementLike): ElementData | undefined;
}

export interface ComputeOptions {
  hash?: HashFn;
  /** An earlier export, for PreviousUid. */
  previous?: ConcreteManifest;
  /** The revision matcher's pairs (GlobalId now -> GlobalId before). */
  pairs?: ReadonlyMap<string, string>;
  toleranceUm?: number;
  onProgress?(done: number, total: number): void;
  yieldNow?(): Promise<void>;
}

export interface Computed {
  records: IdentityRecord[];
  /** Model element index of each record. */
  indexOf: number[];
  warnings: IdentityWarning[];
  /** Elements that passed the filter but have no id, and why. */
  skipped: Array<{ index: number; globalId: string; reason: 'no-geometry' | 'aggregate' }>;
  previous?: PreviousResult;
  resolutionMm: number;
}

export async function computeIdentities(inp: ComputeInput, resolutionMm: number, o: ComputeOptions = {}): Promise<Computed> {
  const chosen = inp.elements.filter((e) => inp.include(e));
  const measured = await measureAll(inp.mesh, inp.shift, { only: chosen.map((e) => e.index), ...(o.onProgress ? { onProgress: o.onProgress } : {}), ...(o.yieldNow ? { yieldNow: o.yieldNow } : {}) });
  const inputs: IdentityInput[] = [];
  const indexOf: number[] = [];
  const skipped: Computed['skipped'] = [];
  for (const e of chosen) {
    const file = e.file ?? inp.files[0] ?? '';
    if (inp.aggregateParents?.get(file)?.has(e.globalId)) { skipped.push({ index: e.index, globalId: e.globalId, reason: 'aggregate' }); continue; }
    const m = measured[e.index];
    if (!m) { skipped.push({ index: e.index, globalId: e.globalId, reason: 'no-geometry' }); continue; }
    const d = inp.data?.(e);
    const src = Math.max(0, inp.files.indexOf(file));
    inputs.push({ source: src, globalId: e.globalId, ifcClass: e.ifcClass, boxUm: m.boxUm, facts: m.facts, ...(d?.signature ? { signature: d.signature } : {}), ...(d?.mark ? { mark: d.mark } : {}), ...(d?.role ? { role: d.role } : {}) });
    indexOf.push(e.index);
  }
  const { records, warnings } = assignIdentities(inputs, resolutionMm, o.hash);
  let previous: PreviousResult | undefined;
  if (o.previous) {
    previous = matchPrevious(records, o.previous, { ...(o.pairs ? { pairs: o.pairs } : {}), ...(o.toleranceUm !== undefined ? { toleranceUm: o.toleranceUm } : {}) });
    records.forEach((r, i) => { r.previousUid = previous!.previousUid[i]!; });
  }
  return { records, indexOf, warnings, skipped, ...(previous ? { previous } : {}), resolutionMm };
}

/** The data digest of one element: the concrete properties that change what a rebar detail has to say (role, method, reinforcement type, specification). */
export function dataSignature(ifcClass: string, flat: Readonly<Record<string, string | number | boolean>>): string {
  const skip = /\.(Confidence|Source|Model|NeedsReview|Label|SchemeVersion|Mark|MarkSource|HostGroup|PourId|Storey)$/;
  const lines = Object.keys(flat).filter((k) => k.startsWith('XR_Concrete') && !k.startsWith('XR_ConcreteGeometry.') && !skip.test(k)).sort().map((k) => `${k}=${String(flat[k])}`);
  return crockford(sha256HexSync(`xr-data/1|${ifcClass}|${lines.join('|')}`), 5);
}

/** The rebar reference an element already carries in the model (hover properties `<Set>.<Property>`): the first non-empty match of `names`. */
export function referenceOf(props: Readonly<Record<string, string | number | boolean>> | undefined, names: readonly string[]): string {
  if (!props) return '';
  for (const n of names) {
    const want = n.toLowerCase();
    for (const [k, v] of Object.entries(props)) {
      if (v === '' || v === undefined) continue;
      const kl = k.toLowerCase();
      if (n.includes('.') ? kl === want : kl.endsWith(`.${want}`) || kl === want) return String(v);
    }
  }
  return '';
}
