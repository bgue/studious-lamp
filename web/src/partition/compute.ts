// The core (design sections 3 to 5, 8): profile, role choice, orchestration, slices. Pure, deterministic, no DOM.
//
// `computeSteps` is a generator that yields between steps and inside the long loops (every 10,000 elements), so that the viewer can run it
// on the main thread in slices; `compute` drives it to the end. File-stated schemes (spatial tree, grid bays, chainage) come from P1 through
// `FileSchemeProviders`; `registerFileProviders` replaces the defaults, which are the three P1 modules (`P1_PROVIDERS`).

import { sha256HexSync } from '../ledger/sha256';
import { chainageScheme } from './chainage';
import { elevationBandsSteps } from './elevationBands';
import type { UnitGrouping } from './elevationBands';
import { gridBaySchemes } from './gridBays';
import { spatialTreeSchemes } from './spatialTree';
import { assignKeysSteps, draftsFromAssign, fnvTable, memberHashOf, nextNumberFor, sketchOf } from './stableKeys';
import type { CellDraft } from './stableKeys';
import { tagPrefixSteps } from './tagPrefix';
import type { TagSuggestion } from './tagPrefix';
import { toStored } from './store';
import { fillAreaNames, xyClustersSteps } from './xyClusters';
import type { ClusterCounts } from './xyClusters';
import { PARTITION_SCHEMA, ROLE_OF_KIND } from './types';
import type { PartitionCell, PartitionInput, PartitionParams, PartitionProfile, PartitionReport, PartitionScheme, PartitionSet, SchemeKind, SchemeRole, SkippedScheme, StoredPartitions } from './types';

export const STRONG_COVERAGE = 0.8;

export interface FileSchemeResult { schemes: PartitionScheme[]; skipped: SkippedScheme[] }

/**
 * What P1 supplies. Each returns finished schemes with `origin: 'file'` (the core sets `inPath`, recounts coverage and cell counts):
 *   spatial: facility (when the file has two or more), storey, facilityPart, space, zone, system  (spatialTree.ts)
 *   gridBays: one `gridBay:n` scheme per usable grid, or fewer                                    (gridBays.ts)
 *   chainage: one `chainage` scheme                                                               (chainage.ts)
 */
export interface FileSchemeProviders {
  spatial?(input: PartitionInput, params: PartitionParams): FileSchemeResult;
  gridBays?(input: PartitionInput, params: PartitionParams): FileSchemeResult;
  chainage?(input: PartitionInput, params: PartitionParams): FileSchemeResult;
}

/** The P1 modules; `registerFileProviders` replaces them (the tests of the core register stubs and put these back with `P1_PROVIDERS`). */
export const P1_PROVIDERS: FileSchemeProviders = {
  spatial: (input) => spatialTreeSchemes(input),
  gridBays: (input) => gridBaySchemes(input),
  chainage: (input, params) => chainageScheme(input, params),
};

let registered: FileSchemeProviders = P1_PROVIDERS;
export const registerFileProviders = (p: FileSchemeProviders): void => { registered = p; };

export interface ComputeOptions {
  /** The stored partitions of the last run, for stable keys, user names and overrides. Ignored when `modelSetId` differs. */
  prior?: StoredPartitions | null;
  providers?: FileSchemeProviders;
}

/** A set as `compute` returns it: the tag rule is the regular expression behind the tag prefix (configured or suggested). */
export type ComputedSet = PartitionSet & { tagRule: string | null };

/** The kinds of `PartitionParams.on`. */
const DERIVED_ROLE: Partial<Record<SchemeKind, SchemeRole>> = { tagPrefix: 'unit', xyCluster: 'unit', elevationBand: 'part' };

export interface ComputeExtras {
  /** The inferred tag-prefix pattern waiting for the user's confirmation (null when a pattern is configured or none fits). */
  tagSuggestion: TagSuggestion | null;
  tagSkipped: string | null;
  /** Cluster counts at half, at and at twice the gap. */
  clusterCounts: ClusterCounts | null;
  interconnecting: number;
}

export interface ComputeResult {
  set: ComputedSet;
  /** What goes to `xray-partitions.json`. */
  stored: StoredPartitions;
  nextNumber: Record<string, number>;
  report: PartitionReport;
  extras: ComputeExtras;
}

const now = (): number => (typeof performance !== 'undefined' ? performance.now() : Date.now());

// ------------------------------------------------------------------ profile

function storeyShare(input: PartitionInput): { storeys: number; share: number } {
  const n = input.globalIds.length;
  if (n === 0) return { storeys: 0, share: 0 };
  const sp = input.spatial;
  if (sp && sp.nodes.length > 0) {
    const isStorey = (k: number): boolean => /storey/i.test(sp.nodes[k]!.ifcClass);
    const storeys = sp.nodes.filter((_x, k) => isStorey(k)).length;
    const memo = new Map<number, boolean>();
    const inStorey = (k: number): boolean => {
      let c = k;
      for (let hops = 0; c >= 0 && hops < 32; hops++) { const m = memo.get(c); if (m !== undefined) return m; if (isStorey(c)) { memo.set(k, true); return true; } c = sp.nodes[c]!.parent; }
      memo.set(k, false);
      return false;
    };
    let hit = 0;
    for (const g of input.globalIds) { const c = sp.containers.get(g); if (c && c.how !== 'referenced' && inStorey(c.node)) hit++; }
    return { storeys, share: hit / n };
  }
  let hit = 0;
  for (let i = 0; i < n; i++) if (input.storeyOf[i]! >= 0) hit++;
  return { storeys: input.storeys.length, share: hit / n };
}

/** Length and width of the model in plan along its main axis (principal axis of the element centres), metres. */
export function planExtent(input: PartitionInput): { length: number; width: number } {
  const n = input.globalIds.length;
  const b = input.boxes;
  let sx = 0; let sy = 0; let m = 0;
  for (let i = 0; i < n; i++) { const o = i * 6; const x = (b[o]! + b[o + 3]!) / 2; const y = (b[o + 1]! + b[o + 4]!) / 2; if (Number.isFinite(x + y)) { sx += x; sy += y; m++; } }
  if (m === 0) return { length: 0, width: 0 };
  const mx = sx / m; const my = sy / m;
  let cxx = 0; let cxy = 0; let cyy = 0;
  for (let i = 0; i < n; i++) { const o = i * 6; const x = (b[o]! + b[o + 3]!) / 2 - mx; const y = (b[o + 1]! + b[o + 4]!) / 2 - my; if (Number.isFinite(x + y)) { cxx += x * x; cxy += x * y; cyy += y * y; } }
  const th = 0.5 * Math.atan2(2 * cxy, cxx - cyy);
  const ux = Math.cos(th); const uy = Math.sin(th);
  let lo = Infinity; let hi = -Infinity; let wlo = Infinity; let whi = -Infinity;
  for (let i = 0; i < n; i++) {
    const o = i * 6;
    for (const [x, y] of [[b[o]!, b[o + 1]!], [b[o + 3]!, b[o + 4]!], [b[o]!, b[o + 4]!], [b[o + 3]!, b[o + 1]!]] as const) {
      if (!Number.isFinite(x + y)) continue;
      const p = x * ux + y * uy; const q = -x * uy + y * ux;
      if (p < lo) lo = p; if (p > hi) hi = p; if (q < wlo) wlo = q; if (q > whi) whi = q;
    }
  }
  return { length: Math.max(0, hi - lo), width: Math.max(0, whi - wlo) };
}

/** Process equipment and the runs between it. Ducts are not process: a building has them. */
const PROCESS_EQUIPMENT = /^ifc(pump|tank|heatexchanger|compressor|boiler|chiller|turbine|evaporator|condenser|coolingtower|filter|furnace|burner|unitaryequipment)$/i;
const PROCESS_RUN = /^ifc(pipesegment|pipefitting|valve)$/i;
/** Fabric of an occupied building: what a plant has only a few of (a control room, a shelter). */
const BUILDING_FABRIC = /^ifc(wall|wallstandardcase|curtainwall|roof|door|window|stair|stairflight|space|covering|furniture)$/i;

/** What the model is made of: the shares of process equipment, pipe runs and building fabric among its elements. */
export function contentMix(input: PartitionInput): { equipment: number; runs: number; fabric: number; n: number } {
  let equipment = 0; let runs = 0; let fabric = 0;
  for (const c of input.classes) {
    if (PROCESS_EQUIPMENT.test(c)) equipment++;
    else if (PROCESS_RUN.test(c)) runs++;
    else if (BUILDING_FABRIC.test(c) && !/covering$/i.test(c)) fabric++;
  }
  return { equipment, runs, fabric, n: input.classes.length };
}

/**
 * A plant is recognised by what it holds, not by an IfcBuilding in the file (a plant file has one, for its control room):
 * process equipment and pipe runs make at least a fifth of the elements, or at least a tenth with some equipment and several
 * times more of them than building fabric (walls, doors, windows, roofs, stairs). A control building inside a plant is a building within it.
 */
export function isPlantContent(input: PartitionInput): boolean {
  const m = contentMix(input);
  if (m.n === 0) return false;
  const process = m.equipment + m.runs;
  if (process >= 0.2 * m.n) return true;
  return m.equipment >= 5 && process >= 0.1 * m.n && process >= 5 * m.fabric;
}

/**
 * `plant`: process content (see `isPlantContent`). `building`: at least two storeys and 80 % of the elements file-contained in one, or else any
 * stated storey (a small building has one, and its elements often sit in the building itself). `linear`: an alignment, at least 200 m long and five times longer than wide.
 * Otherwise `plant`, the profile of the rest (infrastructure, loose parts).
 */
export function detectProfile(input: PartitionInput, params: PartitionParams): PartitionProfile {
  if (params.profile) return params.profile;
  if (isPlantContent(input)) return 'plant';
  const s = storeyShare(input);
  if (s.storeys >= 2 && s.share >= 0.8) return 'building';
  if ((input.spatial?.alignments.length ?? 0) > 0) {
    const e = planExtent(input);
    if (e.length >= 200 && e.length >= 5 * e.width) return 'linear';
  }
  if (s.storeys >= 1) return 'building'; // not a plant, and the file states a storey: a small building, a shell, its services
  return 'plant';
}

// ------------------------------------------------------------------ role choice

const RANK: Record<PartitionProfile, Record<SchemeRole, SchemeKind[]>> = {
  building: { unit: ['facility', 'tagPrefix', 'xyCluster'], part: ['storey', 'facilityPart', 'elevationBand'], cell: ['space', 'gridBay', 'chainage'], facet: [] },
  plant: { unit: ['facility', 'tagPrefix', 'xyCluster'], part: ['storey', 'elevationBand', 'facilityPart'], cell: ['gridBay', 'space', 'chainage'], facet: [] },
  linear: { unit: ['facility', 'xyCluster', 'tagPrefix'], part: ['facilityPart', 'storey', 'elevationBand'], cell: ['chainage', 'gridBay', 'space'], facet: [] },
};

const coverageOf = (cellOf: Int32Array): number => {
  let c = 0;
  for (let i = 0; i < cellOf.length; i++) if (cellOf[i]! >= 0) c++;
  return cellOf.length ? c / cellOf.length : 0;
};

/** The scheme of a role for the path: a file scheme with 80 % coverage first (by profile rank), else the best coverage. `eligible` filters. */
export function chooseForRole(schemes: readonly PartitionScheme[], role: SchemeRole, profile: PartitionProfile, eligible: (s: PartitionScheme) => boolean = () => true): PartitionScheme | null {
  const rank = RANK[profile][role];
  const r = (s: PartitionScheme): number => { const k = rank.indexOf(s.kind); return k < 0 ? 99 : k; };
  const cands = schemes.filter((s) => ROLE_OF_KIND[s.kind] === role && s.id !== 'tagPrefix:area' && s.cells.some((c) => !c.retired) && s.coverage > 0 && eligible(s));
  if (cands.length === 0) return null;
  const strong = cands.filter((s) => s.origin === 'file' && s.coverage >= STRONG_COVERAGE);
  if (strong.length) return [...strong].sort((a, b) => r(a) - r(b) || b.coverage - a.coverage || (a.id < b.id ? -1 : 1))[0]!;
  return [...cands].sort((a, b) => b.coverage - a.coverage || (a.origin === 'file' ? 0 : 1) - (b.origin === 'file' ? 0 : 1) || r(a) - r(b) || (a.id < b.id ? -1 : 1))[0]!;
}

// ------------------------------------------------------------------ helpers

function prepareFile(s: PartitionScheme, n: number, prior: StoredPartitions | null | undefined): PartitionScheme {
  const out: PartitionScheme = { ...s, role: ROLE_OF_KIND[s.kind], origin: 'file', inPath: false };
  if (out.cellOf.length !== n) out.cellOf = new Int32Array(n).fill(-1);
  const stored = prior?.schemes.find((x) => x.id === s.id);
  if (stored) {
    const user = new Map(stored.cells.filter((c) => c.naming === 'user').map((c) => [c.key, c] as const));
    if (user.size) out.cells = out.cells.map((c) => (user.has(c.key) ? { ...c, name: user.get(c.key)!.name, naming: 'user' as const } : c));
  }
  return out;
}

function recount(s: PartitionScheme): void {
  const counts = new Int32Array(s.cells.length);
  for (let i = 0; i < s.cellOf.length; i++) { const c = s.cellOf[i]!; if (c >= 0 && c < counts.length) counts[c]!++; }
  if (s.more) for (const list of s.more.values()) for (const c of list) if (c >= 0 && c < counts.length) counts[c]!++;
  s.cells = s.cells.map((c, k) => (c.count === counts[k] ? c : { ...c, count: counts[k]! }));
  s.coverage = coverageOf(s.cellOf);
}

function setHash(schemes: readonly PartitionScheme[], fnv: Uint32Array, modelSetId: string): string {
  const parts: string[] = [PARTITION_SCHEMA, modelSetId];
  for (const s of schemes) {
    const xor = new Int32Array(s.cells.length);
    const sum = new Int32Array(s.cells.length);
    const cnt = new Int32Array(s.cells.length);
    for (let i = 0; i < s.cellOf.length; i++) {
      const c = s.cellOf[i]!;
      if (c < 0 || c >= xor.length) continue;
      xor[c] = xor[c]! ^ fnv[i]!; sum[c] = (sum[c]! + fnv[i]!) | 0; cnt[c]!++;
    }
    parts.push(`#${s.id}`);
    s.cells.forEach((c, k) => { if (!c.retired) parts.push(`${c.key}:${cnt[k]}:${(xor[k]! >>> 0).toString(16)}:${(sum[k]! >>> 0).toString(16)}`); });
  }
  return sha256HexSync(parts.join('|'));
}

function applyOverrides(set: PartitionScheme[], input: PartitionInput, overrides: Record<string, Record<string, string>> | undefined, fnv: Uint32Array): void {
  if (!overrides) return;
  const byGid = new Map<string, number>();
  input.globalIds.forEach((g, i) => { if (!byGid.has(g)) byGid.set(g, i); });
  const touched = new Set<PartitionScheme>();
  for (const gid of Object.keys(overrides).sort()) {
    const i = byGid.get(gid);
    if (i === undefined) continue;
    for (const [sid, key] of Object.entries(overrides[gid]!)) {
      const s = set.find((x) => x.id === sid);
      const k = s?.cells.findIndex((c) => c.key === key && !c.retired) ?? -1;
      if (!s || k < 0) continue;
      s.cellOf[i] = k;
      touched.add(s);
    }
  }
  for (const s of touched) {
    recount(s);
    if (s.origin !== 'derived') continue;
    const members = s.cells.map(() => [] as number[]);
    for (let i = 0; i < s.cellOf.length; i++) if (s.cellOf[i]! >= 0) members[s.cellOf[i]!]!.push(i);
    s.cells = s.cells.map((c, k) => (c.retired ? c : { ...c, memberHash: memberHashOf(input.globalIds, members[k]!), sketch: sketchOf(fnv, members[k]!) }));
  }
}

function cellOfFromDrafts(n: number, assign: Int32Array, draftIndex: Int32Array): Int32Array {
  const out = new Int32Array(n).fill(-1);
  for (let i = 0; i < n; i++) { const a = assign[i]!; if (a >= 0) out[i] = draftIndex[a]!; }
  return out;
}

function derivedScheme(id: string, kind: SchemeKind, label: string, cells: PartitionCell[], cellOf: Int32Array, confidence: number): PartitionScheme {
  return { id, kind, role: ROLE_OF_KIND[kind], origin: 'derived', label, exclusive: true, inPath: false, cells, cellOf, confidence, coverage: coverageOf(cellOf) };
}

// ------------------------------------------------------------------ orchestration

export function* computeSteps(input: PartitionInput, params: PartitionParams, opts: ComputeOptions = {}): Generator<void, ComputeResult> {
  const t0 = now();
  const n = input.globalIds.length;
  const prior = opts.prior && opts.prior.modelSetId === input.modelSetId ? opts.prior : null;
  const providers = opts.providers ?? registered;
  const skipped: SkippedScheme[] = [];
  const perScheme: PartitionReport['perScheme'] = [];
  const nextNumber: Record<string, number> = { ...(prior?.nextNumber ?? {}) };
  const off = new Set(params.off);
  const on = new Set(params.on.filter((k) => !off.has(k)));
  const fnv = fnvTable(input.globalIds);
  const schemes: PartitionScheme[] = [];
  const track = (s: PartitionScheme, t: number, matched = 0, added = 0, retired = 0): void => {
    perScheme.push({ id: s.id, kind: s.kind, cells: s.cells.filter((c) => !c.retired).length, coverage: s.coverage, ms: now() - t, matched, added, retired });
  };
  const extras: ComputeExtras = { tagSuggestion: null, tagSkipped: null, clusterCounts: null, interconnecting: 0 };
  yield;

  // ---- file-stated schemes
  for (const p of [providers.spatial, providers.gridBays, providers.chainage]) {
    if (!p) continue;
    const t = now();
    const r = p(input, params);
    for (const s of r.schemes) {
      if (off.has(s.kind)) { skipped.push({ kind: s.kind, reason: 'turned off' }); continue; }
      const f = prepareFile(s, n, prior);
      recount(f);
      schemes.push(f);
      track(f, t);
    }
    for (const k of r.skipped) skipped.push(k);
    yield;
  }
  const profile = detectProfile(input, params);
  const strongFile = (role: SchemeRole): boolean => schemes.some((s) => s.origin === 'file' && ROLE_OF_KIND[s.kind] === role && s.coverage >= STRONG_COVERAGE);

  // ---- derived unit schemes: only when no file-stated unit scheme covers 80 %
  let confirmedTag = false;
  let tagUnit: { assign: Int32Array; names: readonly string[] } | undefined;
  let tagged: Uint8Array | undefined;
  let tagRule: string | null = null;
  const unitOpen = !strongFile('unit');
  if (n > 0 && (unitOpen || on.has('tagPrefix') || on.has('xyCluster'))) {
    if (!off.has('tagPrefix') && (unitOpen || on.has('tagPrefix'))) {
      const t = now();
      const r = yield* tagPrefixSteps(input, params);
      tagged = r.tagged;
      tagRule = r.rule;
      extras.tagSuggestion = r.suggestion;
      extras.tagSkipped = r.skipped;
      if (r.unit) {
        const { drafts, draftOfValue } = draftsFromAssign(r.unit.assign, r.unit.names, 'tag', (v) => r.unit!.names[v]);
        const stored = prior?.schemes.find((x) => x.id === 'tagPrefix');
        const a = yield* assignKeysSteps(input.globalIds, fnv, drafts, stored, nextNumberFor(stored, nextNumber.tagPrefix));
        nextNumber.tagPrefix = a.next;
        const assign = new Int32Array(n);
        for (let i = 0; i < n; i++) { const v = r.unit.assign[i]!; assign[i] = v >= 0 ? draftOfValue[v]! : -1; }
        const s = derivedScheme('tagPrefix', 'tagPrefix', 'Unit', a.cells, cellOfFromDrafts(n, assign, a.draftIndex), r.unit.confidence);
        confirmedTag = r.unit.confirmed || on.has('tagPrefix');
        tagUnit = { assign: r.unit.assign, names: r.unit.names };
        schemes.push(s);
        track(s, t, a.matched, a.added, a.retired);
        if (r.area) {
          const t2 = now();
          const ad = draftsFromAssign(r.area.assign, r.area.names, 'tag', (v) => r.area!.names[v]);
          const st2 = prior?.schemes.find((x) => x.id === 'tagPrefix:area');
          const a2 = yield* assignKeysSteps(input.globalIds, fnv, ad.drafts, st2, nextNumberFor(st2, nextNumber['tagPrefix:area']));
          nextNumber['tagPrefix:area'] = a2.next;
          const asg = new Int32Array(n);
          for (let i = 0; i < n; i++) { const v = r.area.assign[i]!; asg[i] = v >= 0 ? ad.draftOfValue[v]! : -1; }
          const s2 = derivedScheme('tagPrefix:area', 'tagPrefix', 'Area', a2.cells, cellOfFromDrafts(n, asg, a2.draftIndex), 1);
          schemes.push(s2);
          track(s2, t2, a2.matched, a2.added, a2.retired);
        }
      } else skipped.push({ kind: 'tagPrefix', reason: r.skipped ?? 'no tag prefix found' });
      yield;
    } else if (off.has('tagPrefix')) skipped.push({ kind: 'tagPrefix', reason: 'turned off' });

    if (!off.has('xyCluster') && (unitOpen || on.has('xyCluster'))) {
      const t = now();
      const r = yield* xyClustersSteps(input, params, { tagged, tagUnit });
      extras.clusterCounts = r.counts;
      extras.interconnecting = r.interconnecting;
      if (r.skipped) skipped.push({ kind: 'xyCluster', reason: r.skipped });
      else {
        const stored = prior?.schemes.find((x) => x.id === 'xyCluster');
        const a = yield* assignKeysSteps(input.globalIds, fnv, r.drafts, stored, nextNumberFor(stored, nextNumber.xyCluster));
        nextNumber.xyCluster = a.next;
        fillAreaNames(a.cells);
        const s = derivedScheme('xyCluster', 'xyCluster', 'Unit', a.cells, cellOfFromDrafts(n, r.assign, a.draftIndex), r.confidence);
        schemes.push(s);
        track(s, t, a.matched, a.added, a.retired);
      }
      yield;
    } else if (off.has('xyCluster')) skipped.push({ kind: 'xyCluster', reason: 'turned off' });
  }

  // ---- elevation bands: only when no file-stated part scheme covers 80 %
  if (n > 0 && (!strongFile('part') || on.has('elevationBand'))) {
    if (!off.has('elevationBand')) {
      const t = now();
      const unit = (confirmedTag ? schemes.find((s) => s.id === 'tagPrefix') : undefined) ?? chooseForRole(schemes, 'unit', profile, (s) => s.kind !== 'tagPrefix' || confirmedTag);
      const grouping: UnitGrouping | null = unit ? { schemeId: unit.id, cellOf: unit.cellOf, keys: unit.cells.map((c) => c.key) } : null;
      const r = yield* elevationBandsSteps(input, params, grouping);
      if (r.skipped) skipped.push({ kind: 'elevationBand', reason: r.skipped });
      else {
        const stored = prior?.schemes.find((x) => x.id === 'elevationBand');
        const a = yield* assignKeysSteps(input.globalIds, fnv, r.drafts, stored, nextNumberFor(stored, nextNumber.elevationBand), { levelMatch: true });
        nextNumber.elevationBand = a.next;
        const s = derivedScheme('elevationBand', 'elevationBand', 'Deck', a.cells, cellOfFromDrafts(n, r.assign, a.draftIndex), r.confidence);
        schemes.push(s);
        track(s, t, a.matched, a.added, a.retired);
      }
      yield;
    } else skipped.push({ kind: 'elevationBand', reason: 'turned off' });
  }

  // ---- manual overrides, then the path
  applyOverrides(schemes, input, prior?.overrides, fnv);
  yield;
  for (const role of ['unit', 'part', 'cell'] as const) {
    // a tag prefix the user confirmed is a deliberate choice: it takes the unit role unless a file scheme covers 80 %
    const confirmed = role === 'unit' && confirmedTag && !strongFile('unit') ? schemes.find((s) => s.id === 'tagPrefix' && s.coverage > 0) : undefined;
    // a derived kind the user turned on takes its role even when a file scheme covers it
    const forced = chooseForRole(schemes, role, profile, (s) => on.has(s.kind) && DERIVED_ROLE[s.kind] === role && (s.kind !== 'tagPrefix' || (s.id === 'tagPrefix' && confirmedTag)));
    const pick = forced ?? confirmed ?? chooseForRole(schemes, role, profile, (s) => s.kind !== 'tagPrefix' || (s.id === 'tagPrefix' && confirmedTag));
    if (pick) pick.inPath = true;
  }
  const hash = setHash(schemes, fnv, input.modelSetId);
  const set: ComputedSet = { schema: PARTITION_SCHEMA, modelSetId: input.modelSetId, profile, params: { ...params, off: [...params.off] }, schemes, skipped, hash, tagRule };
  const stored = toStored(set, nextNumber, prior?.overrides);
  return { set, stored, nextNumber, report: { elements: n, ms: now() - t0, perScheme }, extras };
}

/** Run `computeSteps` to the end. */
export function compute(input: PartitionInput, params: PartitionParams, opts: ComputeOptions = {}): ComputeResult {
  const g = computeSteps(input, params, opts);
  for (;;) { const r = g.next(); if (r.done) return r.value; }
}
