// The full property reader: every property and quantity of every object of an IFC STEP file, from the STEP index alone (no WASM, no DOM).
// Docs: docs/design/script-objects-checks.md, Part A; docs-features/properties-full.md.
//
//   IfcRelDefinesByProperties -> IfcPropertySet (single, enumerated and list values) and IfcElementQuantity (length, area, volume, count, weight, time)
//   IfcRelDefinesByType       -> the type object's HasPropertySets
//
// Keys are `<SetName>.<PropName>`, as in the element record. Values are not cut and not rounded; measures are converted to SI (m, m2, m3, kg)
// with the file's unit assignment, yes/no values are booleans, text is decoded (\X2\ and friends). An instance value wins over a type value of the
// same key; each entry says where it came from. The sets of our own review save (`XR_*`, `Xray_Review`, `Xray_4D`) are left out: the element record
// owns them. The result is a compact table (typed arrays and two dictionaries) that can cross a worker boundary without a copy.

import { isDecisionPset, FOURD_PSET, normalizeNumber } from '../model/ifcProps';
import type { PropValue, UnitScales } from '../model/ifcProps';
import { indexStep } from '../ifcsave/stepIndex';
import type { StepIndex } from '../ifcsave/stepIndex';
import { parseStatement } from '../ifcsave/stepText';
import type { StepValue } from '../ifcsave/stepText';

/** Where a value came from. */
export type PropSource = 'instance' | 'type';

/** The properties of the objects of one or more files. Objects are in the order they were added; entries of an object are sorted by key id. */
export interface PropTable {
  /** File names, in the order the files were read; `objFile` indexes it. */
  files: string[];
  /** Key per key id: `Pset_WallCommon.FireRating`. */
  keys: string[];
  /** Distinct values per value id. */
  vals: PropValue[];
  objFile: Uint16Array;
  objExpress: Uint32Array;
  /** GlobalId as the file writes it (no federation suffix). */
  objGuid: string[];
  /** Entries of object i: `[start[i], start[i + 1])`. */
  start: Uint32Array;
  /** `keyId * 2 + 1` for a value of the type object, `keyId * 2` for the object's own. */
  entKey: Uint32Array;
  entVal: Uint32Array;
}

/** One property of an object, read back from a table. */
export interface PropEntry2 { key: string; value: PropValue; source: PropSource }

export const entryCount = (t: PropTable): number => t.entKey.length;

/** The entries of object `i`, in key order. */
export function entriesOfObject(t: PropTable, i: number): PropEntry2[] {
  const out: PropEntry2[] = [];
  for (let e = t.start[i]!; e < t.start[i + 1]!; e++) {
    const k = t.entKey[e]!;
    out.push({ key: t.keys[k >>> 1]!, value: t.vals[t.entVal[e]!]!, source: k & 1 ? 'type' : 'instance' });
  }
  return out;
}

/** Builds a table object by object. Dictionaries are shared by every file added. */
export class PropTableBuilder {
  readonly files: string[] = [];
  private readonly keys: string[] = [];
  private readonly keyId = new Map<string, number>();
  private readonly vals: PropValue[] = [];
  private readonly valId = new Map<PropValue, number>();
  private objFile: number[] = [];
  private objExpress: number[] = [];
  private readonly objGuid: string[] = [];
  private startList: number[] = [0];
  private entKey: number[] = [];
  private entVal: number[] = [];

  addFile(name: string): number {
    this.files.push(name);
    return this.files.length - 1;
  }

  key(k: string): number {
    let id = this.keyId.get(k);
    if (id === undefined) {
      id = this.keys.length;
      this.keys.push(k);
      this.keyId.set(k, id);
    }
    return id;
  }

  val(v: PropValue): number {
    let id = this.valId.get(v);
    if (id === undefined) {
      id = this.vals.length;
      this.vals.push(v);
      this.valId.set(v, id);
    }
    return id;
  }

  /** `entries`: key id, value id, from the type? Duplicate keys are dropped (the first wins), the rest are sorted by key id. */
  addObject(file: number, expressId: number, guid: string, entries: ReadonlyArray<readonly [number, number, boolean]>): void {
    const seen = new Set<number>();
    const keep: Array<readonly [number, number, boolean]> = [];
    for (const e of entries) {
      if (seen.has(e[0])) continue;
      seen.add(e[0]);
      keep.push(e);
    }
    if (keep.length === 0) return;
    keep.sort((a, b) => a[0] - b[0]);
    this.objFile.push(file);
    this.objExpress.push(expressId);
    this.objGuid.push(guid);
    for (const [k, v, t] of keep) {
      this.entKey.push(k * 2 + (t ? 1 : 0));
      this.entVal.push(v);
    }
    this.startList.push(this.entKey.length);
  }

  get objects(): number {
    return this.objExpress.length;
  }

  finish(): PropTable {
    const t: PropTable = {
      files: this.files,
      keys: this.keys,
      vals: this.vals,
      objFile: Uint16Array.from(this.objFile),
      objExpress: Uint32Array.from(this.objExpress),
      objGuid: this.objGuid,
      start: Uint32Array.from(this.startList),
      entKey: Uint32Array.from(this.entKey),
      entVal: Uint32Array.from(this.entVal),
    };
    this.objFile = [];
    this.objExpress = [];
    this.startList = [0];
    this.entKey = [];
    this.entVal = [];
    return t;
  }
}

// ---------------------------------------------------------------- STEP values

const latin1 = new TextDecoder('latin1');
const utf8 = new TextDecoder('utf-8', { fatal: true });

/** The text of a row. Files are ASCII with escapes; a raw high byte is read as UTF-8 when it is valid, else as Latin-1. */
function rowText(bytes: Uint8Array, ix: StepIndex, row: number, max = Infinity): string {
  const s = ix.offset[row]!;
  const e = Math.min(s + ix.length[row]!, s + max);
  const sub = bytes.subarray(s, e);
  const t = latin1.decode(sub);
  if (!/[\u0080-ÿ]/.test(t)) return t;
  try {
    return utf8.decode(sub);
  } catch {
    return t;
  }
}

const refOf = (v: StepValue | undefined): number | null => (v && v.t === 'ref' ? v.id : null);
const strOf = (v: StepValue | undefined): string => (v && v.t === 'str' ? v.v : '');
const refList = (v: StepValue | undefined): number[] => {
  if (!v) return [];
  if (v.t === 'ref') return [v.id];
  if (v.t === 'list') return v.v.flatMap((x) => (x.t === 'ref' ? [x.id] : []));
  return [];
};

const PREFIX: Record<string, number> = { EXA: 1e18, PETA: 1e15, TERA: 1e12, GIGA: 1e9, MEGA: 1e6, KILO: 1e3, HECTO: 1e2, DECA: 10, DECI: 0.1, CENTI: 0.01, MILLI: 0.001, MICRO: 1e-6, NANO: 1e-9, PICO: 1e-12, FEMTO: 1e-15, ATTO: 1e-18 };
const KIND_OF_UNIT: Record<string, keyof UnitScales> = { LENGTHUNIT: 'length', AREAUNIT: 'area', VOLUMEUNIT: 'volume', MASSUNIT: 'mass' };
const POWER: Record<keyof UnitScales, number> = { length: 1, area: 2, volume: 3, mass: 1 };

/**
 * SI factors of the file's unit assignment (project units): metres, square metres, cubic metres and kilograms per file unit. An SI unit
 * gives its prefix to the power of its dimension (milli metre 0.001, milli square metre 1e-6), GRAM counts 0.001; a conversion based unit
 * gives its factor times its base unit. A unit the file does not name stays 1.
 */
export function unitScalesOf(bytes: Uint8Array, ix: StepIndex): UnitScales {
  const out: UnitScales = { length: 1, area: 1, volume: 1, mass: 1 };
  let proj = -1;
  for (let r = 0; r < ix.count; r++) {
    if (ix.typeOf(r) === 'IFCPROJECT') { proj = r; break; }
  }
  if (proj < 0) return out;
  const args = (r: number): StepValue[] => parseStatement(rowText(bytes, ix, r))?.args ?? [];
  const siFactor = (row: number, kind: keyof UnitScales): number | null => {
    if (row < 0 || ix.typeOf(row) !== 'IFCSIUNIT') return null;
    const a = args(row);
    const pre = a[2]?.t === 'enum' ? PREFIX[a[2].v.toUpperCase()] ?? 1 : 1;
    const gram = a[3]?.t === 'enum' && a[3].v.toUpperCase() === 'GRAM' ? 0.001 : 1;
    return Math.pow(pre, POWER[kind]) * gram;
  };
  try {
    const ua = ix.rowOf(refOf(args(proj)[8]) ?? -1);
    if (ua < 0) return out;
    for (const uid of refList(args(ua)[0])) {
      const u = ix.rowOf(uid);
      if (u < 0) continue;
      const t = ix.typeOf(u);
      const a = args(u);
      if (t === 'IFCSIUNIT') {
        const kind = a[1]?.t === 'enum' ? KIND_OF_UNIT[a[1].v.toUpperCase()] : undefined;
        if (kind) out[kind] = siFactor(u, kind) ?? 1;
      } else if (t === 'IFCCONVERSIONBASEDUNIT') {
        const kind = a[1]?.t === 'enum' ? KIND_OF_UNIT[a[1].v.toUpperCase()] : undefined;
        if (!kind) continue;
        const mwu = ix.rowOf(refOf(a[3]) ?? -1);
        if (mwu < 0) continue;
        const m = args(mwu);
        const vc = m[0];
        const f = vc && vc.t === 'typed' && vc.args[0]?.t === 'num' ? Number(vc.args[0].v) : vc && vc.t === 'num' ? Number(vc.v) : 1;
        const base = siFactor(ix.rowOf(refOf(m[1]) ?? -1), kind);
        out[kind] = (Number.isFinite(f) ? f : 1) * (base ?? 1);
      }
    }
  } catch {
    /* SI defaults */
  }
  return out;
}

const yesNo = (b: boolean): string => (b ? 'yes' : 'no');

/** An IfcValue (`IFCLABEL('x')`, `IFCLENGTHMEASURE(1500.)`, `IFCBOOLEAN(.T.)`) as a property value, or null for nothing. */
export function valueOf(x: StepValue | undefined, scales: UnitScales): PropValue | null {
  if (!x) return null;
  if (x.t === 'typed') {
    const name = x.name;
    const a = x.args[0];
    if (!a) return null;
    if (a.t === 'enum') {
      if (name === 'IFCBOOLEAN' || name === 'IFCLOGICAL') {
        const c = a.v.toUpperCase();
        return c === 'T' ? true : c === 'F' ? false : null;
      }
      return a.v === '' ? null : a.v;
    }
    if (a.t === 'str') return a.v === '' ? null : a.v;
    if (a.t === 'num') {
      const n = Number(a.v);
      return Number.isFinite(n) ? normalizeNumber(name, n, scales, false) : null;
    }
    return null;
  }
  if (x.t === 'str') return x.v === '' ? null : x.v;
  if (x.t === 'num') {
    const n = Number(x.v);
    return Number.isFinite(n) ? n : null;
  }
  return null;
}

/** The text of a list of values, comma separated (enumerated and list values). */
function listText(items: StepValue[], scales: UnitScales): string | null {
  const parts: string[] = [];
  for (const it of items) {
    const v = valueOf(it, scales);
    if (v === null) continue;
    parts.push(typeof v === 'boolean' ? yesNo(v) : String(v));
  }
  return parts.length > 0 ? parts.join(', ') : null;
}

const QTY_TYPE: Record<string, string> = {
  IFCQUANTITYLENGTH: 'IFCLENGTHMEASURE',
  IFCQUANTITYAREA: 'IFCAREAMEASURE',
  IFCQUANTITYVOLUME: 'IFCVOLUMEMEASURE',
  IFCQUANTITYCOUNT: 'IFCCOUNTMEASURE',
  IFCQUANTITYNUMBER: 'IFCCOUNTMEASURE',
  IFCQUANTITYWEIGHT: 'IFCMASSMEASURE',
  IFCQUANTITYTIME: 'IFCTIMEMEASURE',
};
const PROP_TYPES = new Set(['IFCPROPERTYSINGLEVALUE', 'IFCPROPERTYENUMERATEDVALUE', 'IFCPROPERTYLISTVALUE']);

// ---------------------------------------------------------------- the reader

export interface ReadOptions {
  /** Only these express ids (and the type objects they share) are read. Absent: every object that has a definition. */
  wanted?: ReadonlySet<number> | Uint32Array;
  /** `done` is a share of the file, 0 to 1. */
  onProgress?: (done: number) => void;
  cancelled?: () => boolean;
  /** An index made earlier (the caller timed it), else made here. */
  index?: StepIndex;
}

export class ReadCancelled extends Error {
  constructor() {
    super('Reading properties was cancelled');
    this.name = 'ReadCancelled';
  }
}

/**
 * Read the properties of one file into `table`. Returns the number of objects that got at least one entry.
 */
export function readFileProps(bytes: Uint8Array, fileName: string, table: PropTableBuilder, o: ReadOptions = {}): number {
  const ix = o.index ?? indexStep(bytes);
  const file = table.addFile(fileName);
  const scales = unitScalesOf(bytes, ix);
  const wanted = o.wanted === undefined ? null : o.wanted instanceof Uint32Array ? new Set(o.wanted) : o.wanted;
  const total = ix.count;
  const check = (r: number): void => {
    if ((r & 0x3fff) === 0) {
      if (o.cancelled?.()) throw new ReadCancelled();
      o.onProgress?.(total === 0 ? 1 : r / total);
    }
  };

  // class kinds
  const kindOf = new Uint8Array(ix.typeNames.length);
  ix.typeNames.forEach((n, i) => {
    if (n === 'IFCRELDEFINESBYPROPERTIES') kindOf[i] = 1;
    else if (n === 'IFCRELDEFINESBYTYPE') kindOf[i] = 2;
  });

  // object -> definitions (rows of property sets), object -> type row
  const defsOf = new Map<number, number[]>();
  const typeOf = new Map<number, number>();
  for (let r = 0; r < total; r++) {
    check(r);
    const k = kindOf[ix.type[r]!]!;
    if (k === 0) continue;
    const st = parseStatement(rowText(bytes, ix, r));
    if (!st) continue;
    const objs = refList(st.args[4]);
    if (k === 1) {
      const defs = refList(st.args[5]).map((id) => ix.rowOf(id)).filter((x) => x >= 0);
      if (defs.length === 0) continue;
      for (const id of objs) {
        if (wanted && !wanted.has(id)) continue;
        const list = defsOf.get(id);
        if (list) list.push(...defs);
        else defsOf.set(id, [...defs]);
      }
    } else {
      const t = ix.rowOf(refOf(st.args[5]) ?? -1);
      if (t < 0) continue;
      for (const id of objs) {
        if (wanted && !wanted.has(id)) continue;
        if (!typeOf.has(id)) typeOf.set(id, t);
      }
    }
  }

  // one property set or quantity set: its entries (key id, value id), parsed once
  const setCache = new Map<number, Array<readonly [number, number]>>();
  const entriesOfSet = (row: number): Array<readonly [number, number]> => {
    const hit = setCache.get(row);
    if (hit) return hit;
    const out: Array<readonly [number, number]> = [];
    setCache.set(row, out);
    const t = ix.typeOf(row);
    if (t !== 'IFCPROPERTYSET' && t !== 'IFCELEMENTQUANTITY') return out;
    const st = parseStatement(rowText(bytes, ix, row));
    if (!st) return out;
    const setName = strOf(st.args[2]) || (t === 'IFCPROPERTYSET' ? 'Pset' : 'Qto');
    if (isDecisionPset(setName) || setName === FOURD_PSET) return out;
    for (const pid of refList(st.args[t === 'IFCPROPERTYSET' ? 4 : 5])) {
      const prow = ix.rowOf(pid);
      if (prow < 0) continue;
      const pt = ix.typeOf(prow);
      const isProp = PROP_TYPES.has(pt);
      const qtype = QTY_TYPE[pt];
      if (!isProp && !qtype) continue;
      const p = parseStatement(rowText(bytes, ix, prow));
      if (!p) continue;
      const name = strOf(p.args[0]);
      if (!name) continue;
      let value: PropValue | null = null;
      if (pt === 'IFCPROPERTYSINGLEVALUE') value = valueOf(p.args[2], scales);
      else if (pt === 'IFCPROPERTYENUMERATEDVALUE' || pt === 'IFCPROPERTYLISTVALUE') {
        const l = p.args[2];
        value = l && l.t === 'list' ? listText(l.v, scales) : null;
      } else if (qtype) {
        const a = p.args[3];
        const n = a && a.t === 'num' ? Number(a.v) : NaN;
        value = Number.isFinite(n) ? normalizeNumber(qtype, n, scales, false) : null;
      }
      if (value === null) continue;
      out.push([table.key(`${setName}.${name}`), table.val(value)] as const);
    }
    return out;
  };

  // the property sets of a type object (HasPropertySets is the sixth attribute of every IfcTypeObject)
  const typeSets = new Map<number, number[]>();
  const setsOfType = (row: number): number[] => {
    let hit = typeSets.get(row);
    if (!hit) {
      const st = parseStatement(rowText(bytes, ix, row));
      hit = st ? refList(st.args[5]).map((id) => ix.rowOf(id)).filter((x) => x >= 0) : [];
      typeSets.set(row, hit);
    }
    return hit;
  };

  const guidRe = /^#\d+\s*=\s*\w+\s*\(\s*'((?:[^']|'')*)'/;
  const ids = new Set<number>([...defsOf.keys(), ...typeOf.keys()]);
  const order = [...ids].sort((a, b) => a - b);
  let added = 0;
  let n = 0;
  for (const id of order) {
    if ((n++ & 0x3fff) === 0 && o.cancelled?.()) throw new ReadCancelled();
    const row = ix.rowOf(id);
    if (row < 0) continue;
    const entries: Array<readonly [number, number, boolean]> = [];
    for (const d of defsOf.get(id) ?? []) for (const [k, v] of entriesOfSet(d)) entries.push([k, v, false] as const);
    const t = typeOf.get(id);
    if (t !== undefined) for (const d of setsOfType(t)) for (const [k, v] of entriesOfSet(d)) entries.push([k, v, true] as const);
    if (entries.length === 0) continue;
    const m = guidRe.exec(rowText(bytes, ix, row, 160));
    const before = table.objects;
    table.addObject(file, id, m ? m[1]!.replace(/''/g, "'") : '', entries);
    if (table.objects > before) added++;
  }
  o.onProgress?.(1);
  return added;
}

/** Read one file into a new table (tests, tools). */
export function readProps(bytes: Uint8Array, fileName = 'model.ifc', o: ReadOptions = {}): PropTable {
  const b = new PropTableBuilder();
  readFileProps(bytes, fileName, b, o);
  return b.finish();
}

/** The properties of one object of a table by its GlobalId (tests, tools): key -> value and source. */
export function propsByGuid(t: PropTable, guid: string): Record<string, { value: PropValue; source: PropSource }> | null {
  const i = t.objGuid.indexOf(guid);
  if (i < 0) return null;
  const out: Record<string, { value: PropValue; source: PropSource }> = {};
  for (const e of entriesOfObject(t, i)) out[e.key] = { value: e.value, source: e.source };
  return out;
}
