// Stored partitions (`xray-partitions.json`): write and tolerant read (design section 6). Pure, no DOM.
//
// What is stored: params, `nextNumber`, overrides, and the cells that cannot be recomputed: every cell of a derived scheme (keys, names,
// hashes, sketches) and, for the file-stated schemes, only the cells the user renamed. Assignments and file cells are recomputed; so the file
// stays under 60 KB (at most MAX_STORED_CELLS cells in all; over that the smallest chainage and bay cells go first).

import { SECRET_NAME } from '../ledger/privacy';
import { DEFAULT_PARTITION_PARAMS, PARTITION_SCHEMA } from './types';
import type { PartitionCell, PartitionParams, PartitionProfile, PartitionScheme, PartitionSet, SchemeKind, SchemeOrigin, SchemeRole, StoredPartitions, StoredScheme } from './types';
import { ROLE_OF_KIND } from './types';

export const MAX_STORED_CELLS = 2000;
export const TAG_PATTERN_MAX = 200;

const KINDS: readonly SchemeKind[] = ['facility', 'storey', 'facilityPart', 'space', 'zone', 'system', 'tagPrefix', 'gridBay', 'chainage', 'elevationBand', 'xyCluster'];
const PROFILES: readonly PartitionProfile[] = ['building', 'plant', 'linear'];
const ORIGINS: readonly SchemeOrigin[] = ['file', 'derived', 'user'];
const NAMINGS = ['file', 'tag', 'grid', 'auto', 'user'] as const;

/** The tag pattern as it may go to a ledger or a file: cut to 200 characters, dropped when it looks like a secret name. */
export function safeTagPattern(p: string | null | undefined): string | null {
  if (typeof p !== 'string' || p === '') return null;
  const t = p.slice(0, TAG_PATTERN_MAX);
  return SECRET_NAME.test(t) ? null : t;
}

export function toStoredScheme(s: PartitionScheme | StoredScheme): StoredScheme {
  const { cellOf: _c, more: _m, ...rest } = s as PartitionScheme;
  return rest;
}

/** Build the stored form of a computed set. */
export function toStored(set: PartitionSet, nextNumber: Record<string, number>, overrides?: Record<string, Record<string, string>>): StoredPartitions {
  const schemes: StoredScheme[] = set.schemes.map((s) => {
    const base = toStoredScheme(s);
    const cells = s.origin === 'derived' ? base.cells : base.cells.filter((c) => c.naming === 'user');
    return { ...base, cells };
  });
  // the cap: drop the smallest chainage and bay cells first
  let total = schemes.reduce((a, s) => a + s.cells.length, 0);
  if (total > MAX_STORED_CELLS) {
    const pool: Array<{ s: StoredScheme; c: PartitionCell }> = [];
    for (const s of schemes) if (s.kind === 'chainage' || s.kind === 'gridBay') for (const c of s.cells) pool.push({ s, c });
    pool.sort((a, b) => a.c.count - b.c.count || (a.c.key < b.c.key ? -1 : 1));
    for (const { s, c } of pool) {
      if (total <= MAX_STORED_CELLS) break;
      s.cells = s.cells.filter((x) => x !== c);
      total--;
    }
  }
  const out: StoredPartitions = {
    schema: PARTITION_SCHEMA, modelSetId: set.modelSetId, profile: set.profile, params: { ...set.params, tagPattern: safeTagPattern(set.params.tagPattern) },
    schemes, nextNumber: { ...nextNumber }, hash: set.hash,
  };
  if (overrides && Object.keys(overrides).length > 0) out.overrides = overrides;
  return out;
}

export const serializeStored = (s: StoredPartitions): string => JSON.stringify(s);

const isObj = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v);
const num = (v: unknown, d: number, lo = -Infinity, hi = Infinity): number => (typeof v === 'number' && Number.isFinite(v) ? Math.min(hi, Math.max(lo, v)) : d);
const str = (v: unknown): string | undefined => (typeof v === 'string' ? v : undefined);

const DERIVED_KINDS: readonly SchemeKind[] = ['tagPrefix', 'xyCluster', 'elevationBand'];

export function parseParams(v: unknown): PartitionParams {
  const d = DEFAULT_PARTITION_PARAMS;
  if (!isObj(v)) return { ...d, off: [], on: [] };
  const profile = PROFILES.includes(v.profile as PartitionProfile) ? (v.profile as PartitionProfile) : null;
  return {
    profile,
    clusterGap: num(v.clusterGap, d.clusterGap, 0.5, 1000),
    seedMaxLength: num(v.seedMaxLength, d.seedMaxLength, 1, 1000),
    chainageBin: v.chainageBin === null || v.chainageBin === undefined ? null : num(v.chainageBin, 100, 1, 100000),
    corridor: num(v.corridor, d.corridor, 1, 100000),
    bandMinGap: num(v.bandMinGap, d.bandMinGap, 0.1, 100),
    tagPattern: safeTagPattern(str(v.tagPattern)),
    off: Array.isArray(v.off) ? v.off.filter((k): k is SchemeKind => KINDS.includes(k as SchemeKind)) : [],
    on: Array.isArray(v.on) ? v.on.filter((k): k is SchemeKind => DERIVED_KINDS.includes(k as SchemeKind)) : [],
  };
}

function parseBox(v: unknown): PartitionCell['box'] | undefined {
  return Array.isArray(v) && v.length === 6 && v.every((x) => typeof x === 'number' && Number.isFinite(x)) ? (v as PartitionCell['box']) : undefined;
}

function parseCell(v: unknown): PartitionCell | null {
  if (!isObj(v)) return null;
  const key = str(v.key);
  if (key === undefined || key === '') return null;
  const naming = NAMINGS.includes(v.naming as (typeof NAMINGS)[number]) ? (v.naming as PartitionCell['naming']) : 'auto';
  const c: PartitionCell = { key, name: str(v.name) ?? key, naming, count: Math.max(0, Math.floor(num(v.count, 0))) };
  if (isObj(v.parent) && typeof v.parent.scheme === 'string' && typeof v.parent.key === 'string') c.parent = { scheme: v.parent.scheme, key: v.parent.key };
  const box = parseBox(v.box);
  if (box) c.box = box;
  if (typeof v.elevation === 'number' && Number.isFinite(v.elevation)) c.elevation = v.elevation;
  if (Array.isArray(v.station) && v.station.length === 2 && v.station.every((x) => typeof x === 'number' && Number.isFinite(x))) c.station = [v.station[0] as number, v.station[1] as number];
  if (typeof v.memberHash === 'string' && /^[0-9a-f]{16}$/.test(v.memberHash)) c.memberHash = v.memberHash;
  if (Array.isArray(v.sketch) && v.sketch.length <= 16 && v.sketch.every((x) => typeof x === 'string' && /^[0-9a-f]{8}$/.test(x))) c.sketch = v.sketch as string[];
  if (v.retired === true) c.retired = true;
  return c;
}

function parseScheme(v: unknown): StoredScheme | null {
  if (!isObj(v)) return null;
  const kind = v.kind as SchemeKind;
  const id = str(v.id);
  if (!KINDS.includes(kind) || !id) return null;
  const cells: PartitionCell[] = [];
  const seen = new Set<string>();
  if (Array.isArray(v.cells)) for (const raw of v.cells) { const c = parseCell(raw); if (c && !seen.has(c.key)) { seen.add(c.key); cells.push(c); } }
  const s: StoredScheme = {
    id, kind, role: ROLE_OF_KIND[kind] as SchemeRole,
    origin: ORIGINS.includes(v.origin as SchemeOrigin) ? (v.origin as SchemeOrigin) : 'derived',
    label: str(v.label) ?? kind, exclusive: v.exclusive !== false, inPath: v.inPath === true, cells,
    coverage: num(v.coverage, 0, 0, 1),
  };
  if (typeof v.confidence === 'number' && Number.isFinite(v.confidence)) s.confidence = v.confidence;
  return s;
}

export interface ParsedStored { value: StoredPartitions | null; problems: string[] }

/**
 * Tolerant reader: JSON text or an object. A different schema, a broken JSON or a non-object gives `value: null` and a reason; broken schemes
 * and cells are dropped one by one with a note; unknown keys are ignored.
 */
export function parseStored(input: unknown): ParsedStored {
  const problems: string[] = [];
  let v: unknown = input;
  if (typeof input === 'string') {
    try { v = JSON.parse(input); } catch { return { value: null, problems: ['the partitions file is not valid JSON'] }; }
  }
  if (!isObj(v)) return { value: null, problems: ['the partitions file is not an object'] };
  if (v.schema !== PARTITION_SCHEMA) return { value: null, problems: [`unknown partitions schema ${typeof v.schema === 'string' ? v.schema : '(none)'}`] };
  const modelSetId = str(v.modelSetId);
  if (!modelSetId) return { value: null, problems: ['the partitions file has no model set id'] };
  const schemes: StoredScheme[] = [];
  if (Array.isArray(v.schemes)) for (const raw of v.schemes) { const s = parseScheme(raw); if (s) schemes.push(s); else problems.push('a scheme was dropped'); }
  const nextNumber: Record<string, number> = {};
  if (isObj(v.nextNumber)) for (const [k, n] of Object.entries(v.nextNumber)) if (typeof n === 'number' && Number.isInteger(n) && n >= 1) nextNumber[k] = n;
  let overrides: Record<string, Record<string, string>> | undefined;
  if (isObj(v.overrides)) {
    overrides = {};
    for (const [gid, m] of Object.entries(v.overrides)) {
      if (!isObj(m)) continue;
      const one: Record<string, string> = {};
      for (const [sid, key] of Object.entries(m)) if (typeof key === 'string') one[sid] = key;
      if (Object.keys(one).length) overrides[gid] = one;
    }
    if (Object.keys(overrides).length === 0) overrides = undefined;
  }
  const out: StoredPartitions = {
    schema: PARTITION_SCHEMA, modelSetId, profile: PROFILES.includes(v.profile as PartitionProfile) ? (v.profile as PartitionProfile) : 'plant',
    params: parseParams(v.params), schemes, nextNumber, hash: str(v.hash) ?? '',
  };
  if (overrides) out.overrides = overrides;
  return { value: out, problems };
}

/**
 * Merge a stored form that arrived from a file (a BCF zip) into the local one of the same model set: the file wins on params, on the
 * tag rule, on a cell it names (renames) and on an override; local schemes, cells and overrides it does not name stay. Null local: the file.
 */
export function mergeStored(local: StoredPartitions | null, incoming: StoredPartitions): StoredPartitions {
  if (!local) return incoming;
  const schemes = local.schemes.map((s) => {
    const inc = incoming.schemes.find((x) => x.id === s.id);
    if (!inc) return s;
    const cells = [...s.cells];
    for (const c of inc.cells) {
      const i = cells.findIndex((x) => x.key === c.key);
      if (i >= 0) cells[i] = c; else cells.push(c);
    }
    return { ...inc, cells };
  });
  for (const s of incoming.schemes) if (!schemes.some((x) => x.id === s.id)) schemes.push(s);
  const nextNumber = { ...local.nextNumber };
  for (const [k, n] of Object.entries(incoming.nextNumber)) nextNumber[k] = Math.max(nextNumber[k] ?? 1, n);
  const overrides = { ...(local.overrides ?? {}), ...(incoming.overrides ?? {}) };
  const out: StoredPartitions = { ...incoming, schemes, nextNumber };
  if (Object.keys(overrides).length) out.overrides = overrides; else delete out.overrides;
  return out;
}
