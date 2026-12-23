// Field issues: the issues as a QueryTable, so src/query (parser, compiler) works on them unchanged. Pure. Design section 6.
// One row per topic. Core columns, every `<Set>.<Prop>`, and `element.<column>` for the element table column of the anchor element.
// A bare property name that only one set has resolves to it (`Specialty` for `Field.Specialty`). Names ignore case.
//
// Privacy: private properties are columns like the others (the viewer's own filter may use them); they are never listed in labels
// and the table is never written anywhere. `values()` serves filter chips: callers must not show private columns (see `isPrivateProp`).

import { modelTable, coreColumn } from '../query';
import type { Accessor, CallArg, ColumnInfo } from '../query';
import { relationCall } from './relations';
import type { Value } from '../query';
import { issuePath } from '../partition/path';
import type { LocationEntry } from '../partition/types';
import { ROLE_OF_KIND } from '../partition/types';
import type { SceneModel } from '../types';
import type { FieldTopic, FieldValue, IssueColumn, IssueTable } from './fieldTypes';
import { modelOfElement, sceneModels } from './modelFiles';
import { typeLabel } from './typeWords';

/** The type as it is stored, for filters (fieldFilter.ts). Never listed: the `type` column holds the word people see. */
export const STORED_TYPE = '\u0000type';

export const ISSUE_COLUMNS: ReadonlyArray<readonly [string, string]> = [
  ['type', 'Topic type'],
  ['status', 'Topic status'],
  ['priority', 'Priority'],
  ['title', 'Title'],
  ['number', 'Pin number'],
  ['guid', 'Topic guid'],
  ['level', 'Level name'],
  ['levelElevation', 'Level elevation, m (IFC frame)'],
  ['due', 'Due date'],
  ['created', 'Creation date'],
  ['modified', 'Modified date'],
  ['labels', 'Labels, joined with ", "'],
  ['source', 'Import source'],
  ['externalId', 'Id in the import source'],
  ['tag', 'Engineered tag the pin was found by'],
  ['placed', 'How the pin was placed: tag, tag+xyz, xyz, latlon, manual, none'],
  ['ambiguous', 'Tag matched several elements'],
  ['open', 'Status is not closed or resolved'],
  ['x', 'Pin x, IFC project coordinates, m'],
  ['y', 'Pin y, IFC project coordinates, m'],
  ['z', 'Pin z, IFC project coordinates, m'],
  ['unit', 'Location: unit (facility, tag prefix or XY cluster)'],
  ['part', 'Location: part (the level, else storey, facility part or elevation band)'],
  ['cell', 'Location: cell (space, grid bay or chainage)'],
  ['location', 'Location path, such as Unit 20 > EL +12.0 > Bay C-D / 3-4'],
  ['facility', 'Facility of the anchor element (IfcBuilding, IfcBridge, ...)'],
  ['zone', 'IfcZone of the anchor element'],
  ['system', 'IfcSystem of the anchor element'],
];


const CORE_LOWER = new Map<string, string>(ISSUE_COLUMNS.map(([n]) => [n.toLowerCase(), n]));
const ALIASES: Record<string, string> = { createdate: 'created', creationdate: 'created', duedate: 'due', storey: 'level', topictype: 'type', topicstatus: 'status', pin: 'number', id: 'guid', elevation: 'levelElevation' };
const CLOSED = /^(closed|resolved|done|completed|fixed|verified|cancel+ed)$/i;

export const isClosedStatus = (s: string): boolean => CLOSED.test(s.trim());

/** The entry of a role in the displayed path of an issue (the level counts as the part). */
function roleEntry(t: FieldTopic, role: 'unit' | 'part' | 'cell'): LocationEntry | undefined {
  return issuePath(t.field?.level?.name, t.field?.location).entries.find((e) => ROLE_OF_KIND[e.kind] === role);
}

class Table implements IssueTable {
  readonly size: number;
  private readonly psetKeys = new Map<string, number>(); // `Set.Prop` -> count
  private readonly lower = new Map<string, string>(); // lower `set.prop` -> key
  private readonly short = new Map<string, string | null>(); // lower prop -> key, null when ambiguous
  private readonly cache = new Map<string, Accessor | null>();
  private cols: IssueColumn[] | null = null;

  constructor(readonly topics: readonly FieldTopic[], private readonly model: SceneModel | null) {
    this.size = topics.length;
    for (const t of topics) {
      const ps = t.field?.psets;
      if (!ps) continue;
      for (const s in ps) for (const p in ps[s]!) {
        const k = `${s}.${p}`;
        this.psetKeys.set(k, (this.psetKeys.get(k) ?? 0) + 1);
      }
    }
    for (const k of this.psetKeys.keys()) {
      const l = k.toLowerCase();
      if (!this.lower.has(l)) this.lower.set(l, k);
      const sh = l.slice(l.indexOf('.') + 1);
      this.short.set(sh, this.short.has(sh) && this.short.get(sh) !== k ? null : k);
    }
  }

  private elementRow(t: FieldTopic): number | null {
    const m = this.model;
    const g = t.pin?.elementGuid ?? undefined;
    if (!m || !g) return null;
    const id = m.byGlobalId.get(g.replace(/~\d+$/, ''));
    return id === undefined || !m.elements[id] ? null : id;
  }

  /** Canonical column name or null. */
  resolve(name: string): string | null {
    const l = name.trim().toLowerCase();
    const core = CORE_LOWER.get(l) ?? ALIASES[l];
    if (core) return core;
    if (name === STORED_TYPE) return name;
    if (l === 'model' && this.model) return 'model';
    if (l.startsWith('element.')) {
      if (!this.model) return null;
      const c = coreColumn(name.trim().slice(8));
      if (c) return `element.${c}`;
      const mt = modelTable(this.model);
      const r = mt.resolve(name.trim().slice(8));
      return r ? `element.${r}` : null;
    }
    return this.lower.get(l) ?? (this.short.get(l) ?? null);
  }

  accessor(name: string): Accessor | null {
    const col = this.resolve(name);
    if (col === null) return null;
    let a = this.cache.get(col);
    if (a !== undefined) return a;
    a = this.build(col);
    this.cache.set(col, a);
    return a;
  }

  /** `sameLevel('ABC-123')`, `same(ref, key)`, `distance(ref)`, `planDistance(ref)` (docs/design/issue-relations.md). */
  call(name: string, args: readonly CallArg[], pos: number): Accessor {
    return relationCall(this, this.model, name, args, pos);
  }

  private build(col: string): Accessor {
    const T = this.topics;
    const s = (f: (t: FieldTopic) => string | undefined): Accessor => (r) => f(T[r]!) ?? null;
    switch (col) {
      case 'type': return s((t) => typeLabel(t.topicType) || undefined);
      case STORED_TYPE: return s((t) => t.topicType || undefined);
      case 'status': return s((t) => t.topicStatus || undefined);
      case 'priority': return s((t) => t.priority || undefined);
      case 'title': return s((t) => t.title || undefined);
      case 'number': return (r) => T[r]!.pinNumber ?? null;
      case 'guid': return (r) => T[r]!.guid;
      case 'level': return s((t) => t.field?.level?.name);
      case 'levelElevation': return (r) => T[r]!.field?.level?.elevation ?? null;
      case 'due': return s((t) => t.dueDate || undefined);
      case 'created': return s((t) => t.creationDate || undefined);
      case 'modified': return s((t) => t.modifiedDate || undefined);
      case 'labels': return (r) => (T[r]!.labels.length ? T[r]!.labels.join(', ') : null);
      case 'source': return s((t) => t.field?.source);
      case 'externalId': return s((t) => t.field?.externalId);
      case 'tag': return s((t) => t.field?.anchor?.tag);
      case 'placed': return (r) => T[r]!.field?.anchor?.how ?? (T[r]!.pin ? 'manual' : 'none');
      case 'ambiguous': return (r) => (T[r]!.field?.anchor?.candidates?.length ?? 0) > 1;
      case 'open': return (r) => !isClosedStatus(T[r]!.topicStatus);
      case 'x': return (r) => T[r]!.pin?.position[0] ?? null;
      case 'y': return (r) => T[r]!.pin?.position[1] ?? null;
      case 'z': return (r) => T[r]!.pin?.position[2] ?? null;
      case 'unit': return (r) => roleEntry(T[r]!, 'unit')?.name ?? null;
      case 'part': return (r) => roleEntry(T[r]!, 'part')?.name ?? null;
      case 'cell': return (r) => roleEntry(T[r]!, 'cell')?.name ?? null;
      case 'location': return (r) => issuePath(T[r]!.field?.level?.name, T[r]!.field?.location).text || null;
      case 'facility': case 'zone': case 'system': return this.facet(col);
      // the file of the anchor element (federated models): where model = 'Building-Hvac.ifc'
      case 'model': return (r) => modelOfElement(this.model!, T[r]!.pin?.elementGuid) ?? null;
    }
    if (col.startsWith('element.')) {
      const mt = modelTable(this.model!);
      const inner = mt.accessor(col.slice(8))!;
      return (r) => {
        const row = this.elementRow(T[r]!);
        return row === null ? null : inner(row);
      };
    }
    const dot = col.indexOf('.');
    const set = col.slice(0, dot);
    const prop = col.slice(dot + 1);
    return (r) => {
      const v = T[r]!.field?.psets?.[set]?.[prop];
      return v === undefined ? null : v;
    };
  }

  /** A facet column: the value of the anchor element in the partitions of the model (null without partitions or element). */
  private facet(col: string): Accessor {
    const T = this.topics;
    let inner: Accessor | null | undefined;
    return (r) => {
      if (inner === undefined) inner = this.model ? modelTable(this.model).accessor(col) : null;
      if (!inner) return null;
      const row = this.elementRow(T[r]!);
      return row === null ? null : inner(row);
    };
  }

  columns(): IssueColumn[] {
    if (this.cols) return this.cols;
    const out: IssueColumn[] = [];
    for (const [n] of ISSUE_COLUMNS) {
      const a = this.accessor(n)!;
      let count = 0;
      for (let r = 0; r < this.size; r++) if (a(r) !== null) count++;
      out.push({ name: n, source: 'core', count });
    }
    if (this.model && sceneModels(this.model).length > 1) {
      const a = this.accessor('model')!;
      let count = 0;
      for (let r = 0; r < this.size; r++) if (a(r) !== null) count++;
      out.push({ name: 'model', source: 'core', count });
    }
    for (const k of [...this.psetKeys.keys()].sort((a, b) => a.localeCompare(b))) out.push({ name: k, source: 'pset', count: this.psetKeys.get(k)! });
    if (this.model) {
      const mt = modelTable(this.model);
      const rows: number[] = [];
      for (let r = 0; r < this.size; r++) {
        const row = this.elementRow(this.topics[r]!);
        if (row !== null) rows.push(row);
      }
      if (rows.length) {
        const infos: ColumnInfo[] = mt.columns().filter((c) => c.core);
        for (const c of infos) {
          const a = mt.accessor(c.name)!;
          let count = 0;
          for (const row of rows) if (a(row) !== null) count++;
          if (count) out.push({ name: `element.${c.name}`, source: 'element', count });
        }
      }
    }
    this.cols = out;
    return out;
  }

  values(column: string, limit = 200): Array<{ value: FieldValue; count: number }> {
    const a = this.accessor(column);
    if (!a) return [];
    const m = new Map<string, { value: FieldValue; count: number }>();
    for (let r = 0; r < this.size; r++) {
      const v: Value = a(r);
      if (v === null) continue;
      const key = `${typeof v}:${String(v)}`;
      const h = m.get(key);
      if (h) h.count++;
      else m.set(key, { value: v, count: 1 });
    }
    return [...m.values()].sort((x, y) => y.count - x.count || String(x.value).localeCompare(String(y.value), undefined, { numeric: true })).slice(0, limit);
  }
}

/** The query view of `topics`. `model` is only needed for `element.<column>`; without it those columns are unknown. */
export function issueTable(topics: readonly FieldTopic[], model: SceneModel | null = null): IssueTable {
  return new Table(topics, model);
}
