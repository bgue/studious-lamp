// The query view of a model: one flat row per element with the core columns and every property key.
// Rows are virtual: the accessors read the ElementRecord directly, so building the table costs one pass for the
// storey lookup and one for the property keys, and a query allocates nothing per element.

import { FACET_IDS } from '../classify/facets/defs';
import { CONCRETE_FACET_IDS } from '../classify/concrete/defs';
import type { PartitionScheme, PartitionSet, SchemeKind, SchemeRole } from '../partition/types';
import type { FullPropIndex } from '../fullprops/store';
import type { ElementRecord, SceneModel } from '../types';
import type { Accessor, QueryTable } from './compile';
import type { Value } from './parser';

export type ColumnKind = 'string' | 'number' | 'boolean' | 'mixed' | 'empty';

export interface ColumnInfo {
  /** Canonical name, as the builder writes it. */
  name: string;
  /** Core column (not a property). */
  core: boolean;
  /** Rows with a non-NULL value. */
  count: number;
  kind: ColumnKind;
  /** Short description for the builder (core columns only). */
  doc?: string;
}

/** Core columns: canonical name, description. Matching ignores case; ALIASES adds other spellings. */
export const CORE_COLUMNS: ReadonlyArray<[string, string]> = [
  ['class', 'IFC class, such as IfcWall'],
  ['name', 'Element name'],
  ['storey', 'Storey name'],
  ['storeyElevation', 'Storey elevation, m'],
  ['material', 'Material name'],
  ['globalId', 'IFC GlobalId'],
  ['id', 'Viewer element index'],
  ['xMin', 'Bounds, viewer x, m'],
  ['xMax', 'Bounds, viewer x, m'],
  ['yMin', 'Bounds, viewer y (up), m'],
  ['yMax', 'Bounds, viewer y (up), m'],
  ['zMin', 'Bounds, viewer z, m'],
  ['zMax', 'Bounds, viewer z, m'],
  ['sizeX', 'Bounds size along x, m'],
  ['sizeY', 'Bounds size along y (height), m'],
  ['sizeZ', 'Bounds size along z, m'],
  ['volume', 'Bounding box volume, m3'],
];

/**
 * Partition columns (docs/design/partitions.md): present once partitions are attached to the model (`setModelPartitions`).
 * `unit`, `part` and `cell` are the schemes the profile put in the path for that role; `facility`, `zone` and `system` are the
 * schemes of that kind (a facet scheme gives the first cell of an element that is in several). The value is the cell name; NULL
 * where the element has no cell. A core column or an exact property key of the same name wins.
 */
export const PARTITION_COLUMNS: ReadonlyArray<[string, string]> = [
  ['unit', 'Partition unit (facility, tag prefix or XY cluster): the cell name'],
  ['part', 'Partition part (storey, facility part or elevation band): the cell name'],
  ['cell', 'Partition cell (space, grid bay or chainage): the cell name'],
  ['facility', 'IfcBuilding, IfcBridge, ... of the file: name'],
  ['zone', 'IfcZone of the file: name'],
  ['system', 'IfcSystem of the file: name'],
];
const PARTITION_BY_LOWER = new Map<string, string>(PARTITION_COLUMNS.map(([n]) => [n, n]));
const PARTITION_KIND: Record<string, SchemeKind> = { facility: 'facility', zone: 'zone', system: 'system' };

/** The scheme behind a partition column, or null. */
function schemeOfColumn(set: PartitionSet, col: string): PartitionScheme | null {
  const kind = PARTITION_KIND[col];
  if (kind) return set.schemes.find((s) => s.kind === kind) ?? null;
  const role = col as SchemeRole;
  return set.schemes.find((s) => s.inPath && s.role === role) ?? null;
}

const ALIASES: Record<string, string> = {
  ifcclass: 'class',
  type: 'class',
  minx: 'xMin',
  maxx: 'xMax',
  miny: 'yMin',
  maxy: 'yMax',
  minz: 'zMin',
  maxz: 'zMax',
  globalid: 'globalId',
  guid: 'globalId',
  elevation: 'storeyElevation',
};

/** Bare facet names (`trade`, `phase`, `placement`, `orientation`, `classrepair`) stand for the code of the facet: `XR_Trade.Code`. `material` stays the core IFC material column. */
const FACET_CODE_ALIAS = new Map<string, string>([...FACET_IDS, ...CONCRETE_FACET_IDS].map((f) => [f.toLowerCase(), `XR_${f}.Code`]));

const CORE_BY_LOWER = new Map<string, string>(CORE_COLUMNS.map(([n]) => [n.toLowerCase(), n]));

/** Canonical core column for a name (any case, aliases too), or null. */
export function coreColumn(name: string): string | null {
  const l = name.toLowerCase();
  return CORE_BY_LOWER.get(l) ?? ALIASES[l] ?? null;
}

const partitionsOf = new WeakMap<SceneModel, PartitionSet>();
/** The full property index of a model (src/fullprops): every property of the source files, read in the background. Never serialised. */
const fullOf = new WeakMap<SceneModel, FullPropIndex>();

/** A column an extension adds (the same shape as ColumnDef of src/anim/script/ext/types.ts, which re-exports it). */
export interface ExtColumnDef {
  /** `percent` gives `fourd.percent`. */
  name: string;
  kind: 'text' | 'number' | 'yesno' | 'date';
  describe: string;
  /** Short name allowed in criteria and facts? Default true. */
  short?: boolean;
  get(globalId: string, data: object): string | number | boolean | null;
}

/** Columns of script extensions (src/anim/script/ext): `<ns>.<name>`, and the short name unless the column says `short: false`. */
interface ExtColumnSet {
  cols: ReadonlyArray<ExtColumnDef>;
  data: object;
}
const extColumnsOf = new WeakMap<SceneModel, Map<string, ExtColumnSet>>();
const EXT_KIND: Record<ExtColumnDef['kind'], ColumnKind> = { text: 'string', number: 'number', yesno: 'boolean', date: 'string' };

const kindOf = (v: Value): ColumnKind => (v === null ? 'empty' : (typeof v as ColumnKind));
const merge = (a: ColumnKind, b: ColumnKind): ColumnKind => (a === 'empty' ? b : b === 'empty' || a === b ? a : 'mixed');

export class ModelTable implements QueryTable {
  readonly size: number;
  private readonly els: readonly ElementRecord[];
  private readonly storeyName: Array<string | null>;
  private readonly storeyElev: Array<number | null>;
  /** Property key -> rows with it. */
  private readonly propCount = new Map<string, number>();
  private readonly propKind = new Map<string, ColumnKind>();
  private readonly propLower = new Map<string, string>();
  /** Lower-case property name after the set name -> its key, or null when two sets have it (ambiguous). */
  private readonly propShort = new Map<string, string | null>();
  private readonly distinctCache = new Map<string, Array<{ value: Value; count: number }>>();
  private columnsCache: ColumnInfo[] | null = null;
  private partitions: PartitionSet | null = null;
  /** Extension columns by lower-case key (`fourd.percent`, and `percent` when short). */
  private extKeys = new Map<string, { key: string; set: ExtColumnSet; def: ExtColumnDef }>();
  private extList: Array<{ key: string; set: ExtColumnSet; def: ExtColumnDef }> = [];
  private full: FullPropIndex | null = null;

  constructor(model: SceneModel) {
    this.els = model.elements;
    this.partitions = partitionsOf.get(model) ?? null;
    this.setExtColumns(extColumnsOf.get(model) ?? null);
    this.size = model.elements.length;
    this.full = fullOf.get(model) ?? null;
    const byId = new Map(model.storeys.map((s) => [s.id, s]));
    this.storeyName = new Array(this.size);
    this.storeyElev = new Array(this.size);
    for (let i = 0; i < this.size; i++) {
      const e = this.els[i]!;
      const s = e.storey === null ? undefined : byId.get(e.storey);
      this.storeyName[i] = s ? s.name : null;
      this.storeyElev[i] = s ? s.elevation : null;
    }
    this.indexProps();
  }

  /** The property keys of the model: those of the element records, and the full index when it is attached (its values win; see `accessor`). */
  private indexProps(): void {
    this.propCount.clear();
    this.propKind.clear();
    this.propLower.clear();
    this.propShort.clear();
    const full = this.full;
    for (let i = 0; i < this.size; i++) {
      const p = this.els[i]!.props;
      if (p) {
        for (const k in p) {
          // a key the full index holds for this element is counted with the index
          if (full && full.get(i, k) !== undefined) continue;
          this.propCount.set(k, (this.propCount.get(k) ?? 0) + 1);
          this.propKind.set(k, merge(this.propKind.get(k) ?? 'empty', kindOf(p[k]!)));
        }
      }
    }
    if (full) {
      for (const st of full.keyStats()) {
        this.propCount.set(st.name, (this.propCount.get(st.name) ?? 0) + st.count);
        this.propKind.set(st.name, merge(this.propKind.get(st.name) ?? 'empty', st.kind));
      }
    }
    for (const k of this.propCount.keys()) {
      const l = k.toLowerCase();
      if (!this.propLower.has(l)) this.propLower.set(l, k);
      const dot = k.indexOf('.');
      if (dot > 0) {
        const short = l.slice(dot + 1);
        this.propShort.set(short, this.propShort.has(short) ? null : k);
      }
    }
    // The facet sets repeat Confidence, Source, NeedsReview: a bare name that more than one set has stays the discipline's (XR_Classification.<name>).
    for (const [short, key] of this.propShort) {
      if (key !== null) continue;
      for (const k of this.propCount.keys()) if (k.startsWith('XR_Classification.') && k.slice(18).toLowerCase() === short) this.propShort.set(short, k);
    }
  }

  /** Attach the full property index (or detach with null): its keys become columns, its values win over the record's. */
  setFull(index: FullPropIndex | null): void {
    this.full = index;
    this.indexProps();
    this.columnsCache = null;
    this.distinctCache.clear();
  }

  /** The full property index behind this table, or null. */
  get fullIndex(): FullPropIndex | null {
    return this.full;
  }

  /** A core, partition or extension column: always known, a missing value is empty. Every other name is a property. */
  isPlainColumn(name: string): boolean {
    return coreColumn(name) !== null || this.partitionColumn(name) !== null || this.extColumn(name) !== null;
  }

  /**
   * The viewer can tell whether the element at `row` has no value for the property `name`: the full index covers its file. A name that is not a
   * property is always known. Without a source file, while the index is building, when it is off or failed, only the kept record is there.
   */
  propertyKnown(row: number, name: string): boolean {
    if (this.isPlainColumn(name)) return true;
    return this.full?.covers(row) === true;
  }

  /** Attach the computed partitions (or detach with null): the partition columns appear or go. */
  setPartitions(set: PartitionSet | null): void {
    this.partitions = set;
    this.columnsCache = null;
    this.distinctCache.clear();
  }

  /** Attach the columns of the script extensions (or detach with null). */
  setExtColumns(sets: Map<string, ExtColumnSet> | null): void {
    this.extKeys = new Map();
    this.extList = [];
    for (const [ns, set] of sets ?? []) {
      for (const def of set.cols) {
        const key = `${ns}.${def.name}`;
        const entry = { key, set, def };
        this.extList.push(entry);
        this.extKeys.set(key.toLowerCase(), entry);
        if (def.short !== false && !this.extKeys.has(def.name.toLowerCase())) this.extKeys.set(def.name.toLowerCase(), entry);
      }
    }
    this.columnsCache = null;
    this.distinctCache.clear();
  }

  /** The canonical key of an extension column behind a name (qualified first, then short), or null. */
  private extColumn(name: string): string | null {
    return this.extKeys.get(name.toLowerCase())?.key ?? null;
  }

  /** The partition column behind a name (any case), or null when none is attached for it. */
  private partitionColumn(name: string): string | null {
    const set = this.partitions;
    if (!set) return null;
    const col = PARTITION_BY_LOWER.get(name.toLowerCase());
    return col && schemeOfColumn(set, col) ? col : null;
  }

  /** Element id of a row. */
  idOf(row: number): number {
    return this.els[row]!.id;
  }

  /** The element record behind a row. */
  elementAt(row: number): ElementRecord {
    return this.els[row]!;
  }

  /** Storey name of a row, or null. */
  storeyOf(row: number): string | null {
    return this.storeyName[row]!;
  }

  /** Every property key of the model (insertion order). */
  propKeys(): string[] {
    return [...this.propCount.keys()];
  }

  /** Canonical column name (core or property key), or null when the model has no such column. */
  resolve(name: string): string | null {
    const core = coreColumn(name);
    if (core) return core;
    if (this.propCount.has(name)) return name;
    const l = name.toLowerCase();
    // `Trade` is the facet's code when the model has the facet written (XR_Trade.Code).
    const facet = FACET_CODE_ALIAS.get(l);
    if (facet && this.propCount.has(facet)) return facet;
    // A bare property name finds the property when only one set has it: `discipline` for `XR_Classification.Discipline`.
    const own = this.propLower.get(l);
    if (own) return own;
    return this.partitionColumn(name) ?? this.propShort.get(l) ?? this.extColumn(name);
  }

  accessor(name: string): Accessor | null {
    const col = this.resolve(name);
    if (col === null) return null;
    const els = this.els;
    const b = (k: number): Accessor => (r) => els[r]!.bounds[k]!;
    const ext = !this.propCount.has(col) ? this.extKeys.get(col.toLowerCase()) : undefined;
    if (ext) {
      const get = ext.def.get;
      const data = ext.set.data;
      return (r) => {
        const v = get(els[r]!.globalId, data);
        return v === undefined ? null : v;
      };
    }
    const pcol = this.partitions && !this.propCount.has(col) ? this.partitionColumn(col) : null;
    if (pcol) {
      const sc = schemeOfColumn(this.partitions!, pcol)!;
      const names = sc.cells.map((c) => c.name);
      const of = sc.cellOf;
      return (r) => { const k = of[r]; return k === undefined || k < 0 ? null : names[k]!; };
    }
    switch (col) {
      case 'id':
        return (r) => els[r]!.id;
      case 'globalId':
        return (r) => els[r]!.globalId;
      case 'class':
        return (r) => els[r]!.ifcClass;
      case 'name':
        return (r) => els[r]!.name || null;
      case 'material':
        return (r) => els[r]!.material || null;
      case 'storey': {
        const s = this.storeyName;
        return (r) => s[r]!;
      }
      case 'storeyElevation': {
        const s = this.storeyElev;
        return (r) => s[r]!;
      }
      case 'xMin':
        return b(0);
      case 'yMin':
        return b(1);
      case 'zMin':
        return b(2);
      case 'xMax':
        return b(3);
      case 'yMax':
        return b(4);
      case 'zMax':
        return b(5);
      case 'sizeX':
        return (r) => els[r]!.bounds[3] - els[r]!.bounds[0];
      case 'sizeY':
        return (r) => els[r]!.bounds[4] - els[r]!.bounds[1];
      case 'sizeZ':
        return (r) => els[r]!.bounds[5] - els[r]!.bounds[2];
      case 'volume':
        return (r) => {
          const x = els[r]!.bounds;
          return (x[3] - x[0]) * (x[4] - x[1]) * (x[5] - x[2]);
        };
      default: {
        const full = this.full;
        const k = full?.keyId(col);
        if (full && k !== undefined) {
          return (r) => {
            const v = full.valueAt(r, k);
            if (v !== undefined) return v;
            const w = els[r]!.props?.[col];
            return w === undefined ? null : w;
          };
        }
        return (r) => {
          const v = els[r]!.props?.[col];
          return v === undefined ? null : v;
        };
      }
    }
  }

  /** The flat row of an element (for display and tests; queries use the accessors). */
  rowOf(row: number): Record<string, Value> {
    const out: Record<string, Value> = {};
    for (const [n] of CORE_COLUMNS) out[n] = this.accessor(n)!(row);
    if (this.partitions) for (const [n] of PARTITION_COLUMNS) { const a = this.partitionColumn(n) ? this.accessor(n) : null; if (a) out[n] = a(row); }
    const p = this.els[row]!.props;
    if (p) for (const k in p) out[k] = p[k]!;
    if (this.full) for (const e of this.full.entries(row)) out[e.key] = e.value;
    return out;
  }

  /** Columns present in the model: the core columns, then the property keys in alphabetical order. */
  columns(): ColumnInfo[] {
    if (this.columnsCache) return this.columnsCache;
    const out: ColumnInfo[] = [];
    for (const [n, doc] of CORE_COLUMNS) {
      const acc = this.accessor(n)!;
      let count = 0;
      let kind: ColumnKind = 'empty';
      for (let r = 0; r < this.size; r++) {
        const v = acc(r);
        if (v !== null) {
          count++;
          if (kind === 'empty') kind = kindOf(v);
        }
      }
      if (count > 0 || n === 'storey' || n === 'name' || n === 'material') out.push({ name: n, core: true, count, kind, doc });
    }
    if (this.partitions) {
      for (const [n, doc] of PARTITION_COLUMNS) {
        const acc = this.partitionColumn(n) && !this.propCount.has(n) ? this.accessor(n) : null;
        if (!acc) continue;
        let count = 0;
        for (let r = 0; r < this.size; r++) if (acc(r) !== null) count++;
        if (count > 0) out.push({ name: n, core: true, count, kind: 'string', doc });
      }
    }
    for (const e of this.extList) {
      if (this.propCount.has(e.key)) continue;
      const acc = this.accessor(e.key);
      if (!acc) continue;
      let count = 0;
      for (let r = 0; r < this.size; r++) if (acc(r) !== null) count++;
      out.push({ name: e.key, core: true, count, kind: EXT_KIND[e.def.kind], doc: e.def.describe });
    }
    const keys = [...this.propCount.keys()].sort((a, b) => a.localeCompare(b));
    for (const k of keys) out.push({ name: k, core: false, count: this.propCount.get(k)!, kind: this.propKind.get(k) ?? 'empty' });
    this.columnsCache = out;
    return out;
  }

  /** Kind of the values of a column ('empty' for an unknown column). */
  kind(name: string): ColumnKind {
    const col = this.resolve(name);
    if (col === null) return 'empty';
    return this.columns().find((c) => c.name === col)?.kind ?? 'empty';
  }

  /** Distinct non-NULL values of a column, most frequent first (ties in value order), at most `limit`. */
  distinct(name: string, limit = 200): Array<{ value: Value; count: number }> {
    const col = this.resolve(name);
    if (col === null) return [];
    let all = this.distinctCache.get(col);
    if (!all) {
      const acc = this.accessor(col)!;
      const m = new Map<string, { value: Value; count: number }>();
      for (let r = 0; r < this.size; r++) {
        const v = acc(r);
        if (v === null) continue;
        const key = `${typeof v}:${String(v)}`;
        const hit = m.get(key);
        if (hit) hit.count++;
        else m.set(key, { value: v, count: 1 });
      }
      all = [...m.values()].sort((a, b) => b.count - a.count || String(a.value).localeCompare(String(b.value), undefined, { numeric: true }));
      this.distinctCache.set(col, all);
    }
    return all.slice(0, limit);
  }
}

const tables = new WeakMap<SceneModel, ModelTable>();

/** The partitions of a model for the query columns `unit`, `part`, `cell`, `facility`, `zone`, `system` (null: none). Survives `resetModelTable`. */
export function setModelPartitions(model: SceneModel, set: PartitionSet | null): void {
  if (set) partitionsOf.set(model, set);
  else partitionsOf.delete(model);
  tables.get(model)?.setPartitions(set);
}

/**
 * Make the columns of a script extension appear in the query table of a model (`<ns>.<name>`; the short name too unless `short: false`).
 * Called by the extension's host after its data is prepared; replaces the columns of the same namespace.
 */
export function registerExtColumns(model: SceneModel, ns: string, cols: ReadonlyArray<ExtColumnDef>, data: object): void {
  let m = extColumnsOf.get(model);
  if (!m) extColumnsOf.set(model, (m = new Map()));
  m.set(ns, { cols, data });
  tables.get(model)?.setExtColumns(m);
}

/** Remove the columns of an extension namespace from the query table of a model (`registerExtColumns` adds them). */
export function clearExtColumns(model: SceneModel, ns: string): void {
  const m = extColumnsOf.get(model);
  if (!m || !m.delete(ns)) return;
  tables.get(model)?.setExtColumns(m);
}

/** True when the query table of a model has the columns of an extension namespace (`source`, `fourd`, ...). */
export function hasExtColumns(model: SceneModel, ns: string): boolean {
  return extColumnsOf.get(model)?.has(ns) === true;
}

/**
 * Give the query table of a model the full property index (src/fullprops/host.ts calls this when it is ready, and with null when it is dropped):
 * every property key becomes a column, so `where "Pset_X.Y" = ...`, sets, the search bar and scripts see it.
 */
export function setModelFullProps(model: SceneModel, index: FullPropIndex | null): void {
  if (index) fullOf.set(model, index);
  else fullOf.delete(model);
  tables.get(model)?.setFull(index);
}

/** The full property index attached to a model, or null. */
export const fullPropsIndexOf = (model: SceneModel): FullPropIndex | null => fullOf.get(model) ?? null;

/** Forget the cached table of a model. Call after properties were added or changed (the classifier writes some). */
export function resetModelTable(model: SceneModel): void {
  tables.delete(model);
}

/** The (cached) query table of a model. */
export function modelTable(model: SceneModel): ModelTable {
  let t = tables.get(model);
  if (!t) {
    t = new ModelTable(model);
    tables.set(model, t);
  }
  return t;
}
