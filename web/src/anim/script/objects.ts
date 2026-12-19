// The objects of a model for the script language (docs-features/animation-script.md, "Objects and relations"): what `storey "Level 2"`,
// `the host of it`, `the elements of the type of it` and the other object forms ask the model. Pure: it reads a SceneModel (and the query
// table of it for the full property index), no DOM. The compiler sees only the `ObjectSource` interface; the viewer and the tests make one
// with `objectSourceOf`.
//
// Everything here works on GlobalIds (text), the form an element has in the language. The relations come from `model.relations`:
//   host      [filler, host] of `hosts`            fillers   the same pairs, the other way
//   parent    [part, parent] of `parts`            parts     the same pairs, the other way
//   connected the elements the ports of an element connect to (either way round)
//   systems   `systems`: the named systems an element belongs to
//   openings  the openings that void an element: from `voids`, else from `openings`

import type { ElementId, SceneModel } from '../../types';
import { fieldText } from '../hud/fields';
import type { ModelTable } from '../../query/table';
import { UNKNOWN } from './values';
import type { VUnknown } from './values';

/** A type of the model as the language knows it: the class of its instances and its name (the `type` fact of an element). */
export interface TypeRef {
  cls: string;
  name: string;
}
export const typeKey = (t: TypeRef): string => `${t.cls}|${t.name}`;
export function typeOfKey(key: string): TypeRef {
  const i = key.indexOf('|');
  return { cls: key.slice(0, i), name: key.slice(i + 1) };
}

export type ElementRelation = 'host' | 'fillers' | 'parent' | 'parts' | 'connected';
export type GroupKind = 'storey' | 'type' | 'system' | 'file' | 'view' | 'model';

export type { NodeSource } from '../../sourcetree/nodeSource';
import type { NodeSource } from '../../sourcetree/nodeSource';

/** What the compiler asks of the model to name objects and follow relations. */
export interface ObjectSource {
  /** The name of the open model. */
  modelName(): string;
  hasElement(gid: string): boolean;
  /** The storeys, lowest first. */
  storeys(): Array<{ name: string; elevation: number }>;
  /** The source files (a federation has several), in order. */
  files(): Array<{ name: string; schema: string }>;
  /** The file an element comes from; null when the model has no files to tell apart. */
  fileOf(gid: string): string | null;
  /** The type of an element: the class and the type text; null when it has no type text. */
  typeOf(gid: string): TypeRef | null;
  /** The types of the model (class and name), most instances first. */
  types(): TypeRef[];
  /** A property of the type object (the sets of the type, from the full property index): the value, null when the type has none, UNKNOWN when the index cannot tell. */
  typeProperty(t: TypeRef, prop: string): string | number | boolean | null | VUnknown;
  /** The GlobalIds of the elements of a storey (by name), type (by key), system, file, saved view (null: no such view, or it stores no visibility) or the model. */
  elements(kind: GroupKind, key: string): string[] | null;
  /** The names of the systems of the model. */
  systems(): string[];
  systemsOf(gid: string): string[];
  related(gid: string, rel: ElementRelation): string[];
  /** How many openings void the element. */
  openings(gid: string): number;
  /** The linked source trees; null when none is loaded. */
  nodes(): NodeSource | null;
}

/** The hides a saved view stores (src/views/model.ts ViewHides): the hidden ids, or in `show` mode the only visible ones. */
export interface ViewHidesLike {
  mode: 'hide' | 'show';
  ids: readonly string[];
}

export interface ObjectSourceOptions {
  modelName?: string;
  /** The files of the model with their IFC schema (a federation). Absent: the files named by the element records. */
  files?: ReadonlyArray<{ name: string; schema?: string }> | (() => ReadonlyArray<{ name: string; schema?: string }>);
  /** The saved views: the hides of the view called `name`; `undefined` for a view that hides nothing, null when there is no such view. */
  viewHides?(name: string): ViewHidesLike | undefined | null;
  /** The query table of the model, for the full property index behind `property "X" of the type of it`. Absent: type properties are unknown. */
  table?: ModelTable | null;
  /** The linked source trees (absent or returning null: none loaded). */
  nodes?: () => NodeSource | null;
}

const bump = (m: Map<ElementId, ElementId[]>, k: ElementId, v: ElementId): void => {
  const l = m.get(k);
  if (l) l.push(v);
  else m.set(k, [v]);
};

/** An `ObjectSource` over a model. Indexes are built when first needed and kept for the life of the source. */
export function objectSourceOf(model: SceneModel, o: ObjectSourceOptions = {}): ObjectSource {
  const els = model.elements;
  const gidOf = (id: ElementId): string | null => els[id]?.globalId || null;
  const idOf = (gid: string): ElementId | undefined => model.byGlobalId.get(gid);
  const toGids = (ids: readonly ElementId[] | undefined): string[] => {
    const out: string[] = [];
    for (const id of ids ?? []) {
      const g = gidOf(id);
      if (g) out.push(g);
    }
    return out;
  };

  // ---- relations, indexed once
  let rel: { host: Map<ElementId, ElementId[]>; fillers: Map<ElementId, ElementId[]>; parent: Map<ElementId, ElementId[]>; parts: Map<ElementId, ElementId[]>; connected: Map<ElementId, ElementId[]>; openings: Map<ElementId, number> } | null = null;
  const index = (): NonNullable<typeof rel> => {
    if (rel) return rel;
    const r = model.relations;
    const host = new Map<ElementId, ElementId[]>();
    const fillers = new Map<ElementId, ElementId[]>();
    for (const [filler, h] of r.hosts) {
      bump(host, filler, h);
      bump(fillers, h, filler);
    }
    const parent = new Map<ElementId, ElementId[]>();
    const parts = new Map<ElementId, ElementId[]>();
    for (const [part, par] of r.parts ?? []) {
      bump(parent, part, par);
      bump(parts, par, part);
    }
    const connected = new Map<ElementId, ElementId[]>();
    for (const [a, b] of r.ports) {
      if (a === b) continue;
      bump(connected, a, b);
      bump(connected, b, a);
    }
    const openings = new Map<ElementId, number>();
    if (r.voids.length > 0) for (const [h] of r.voids) openings.set(h, (openings.get(h) ?? 0) + 1);
    else for (const op of r.openings ?? []) openings.set(op.host, (openings.get(op.host) ?? 0) + 1);
    rel = { host, fillers, parent, parts, connected, openings };
    return rel;
  };

  // ---- storeys
  let storeyIdx: Map<string, string[]> | null = null;
  const byStorey = (): Map<string, string[]> => {
    if (storeyIdx) return storeyIdx;
    storeyIdx = new Map();
    const names = new Map(model.storeys.map((s) => [s.id, s.name]));
    for (const e of els) {
      if (e.storey === null || !e.globalId) continue;
      const n = names.get(e.storey);
      if (n === undefined) continue;
      const l = storeyIdx.get(n);
      if (l) l.push(e.globalId);
      else storeyIdx.set(n, [e.globalId]);
    }
    return storeyIdx;
  };

  // ---- types
  const typeText = (id: ElementId): string => {
    const e = els[id];
    return e ? fieldText({ ifcClass: e.ifcClass, globalId: e.globalId, props: e.props }, 'type') : '';
  };
  let typeIdx: Map<string, { t: TypeRef; ids: ElementId[] }> | null = null;
  const byType = (): Map<string, { t: TypeRef; ids: ElementId[] }> => {
    if (typeIdx) return typeIdx;
    typeIdx = new Map();
    for (let id = 0; id < els.length; id++) {
      const name = typeText(id);
      if (name === '') continue;
      const t = { cls: els[id]!.ifcClass, name };
      const k = typeKey(t);
      const hit = typeIdx.get(k);
      if (hit) hit.ids.push(id);
      else typeIdx.set(k, { t, ids: [id] });
    }
    return typeIdx;
  };
  const typeProps = new Map<string, string | number | boolean | null | VUnknown>();

  // ---- systems
  let sysIdx: { names: string[]; of: Map<ElementId, string[]>; ids: Map<string, ElementId[]> } | null = null;
  const systemIndex = (): NonNullable<typeof sysIdx> => {
    if (sysIdx) return sysIdx;
    const names: string[] = [];
    const of = new Map<ElementId, string[]>();
    const ids = new Map<string, ElementId[]>();
    for (const s of model.relations.systems) {
      if (!names.includes(s.name)) names.push(s.name);
      const l = ids.get(s.name) ?? [];
      for (const id of s.elements) {
        if (!l.includes(id)) l.push(id);
        const mine = of.get(id);
        if (!mine) of.set(id, [s.name]);
        else if (!mine.includes(s.name)) mine.push(s.name);
      }
      ids.set(s.name, l);
    }
    sysIdx = { names, of, ids };
    return sysIdx;
  };

  // ---- files
  const given = (): ReadonlyArray<{ name: string; schema?: string }> => (typeof o.files === 'function' ? o.files() : o.files ?? []);
  let fileList: string[] | null = null;
  const fileNames = (): string[] => {
    if (fileList) return fileList;
    fileList = fileNames1();
    return fileList;
  };
  const fileNames1 = (): string[] => {
    const g = given();
    if (g.length > 0) return g.map((f) => f.name);
    const seen: string[] = [];
    for (const e of els) if (e.file && !seen.includes(e.file)) seen.push(e.file);
    return seen;
  };

  return {
    modelName: () => o.modelName ?? 'building',
    hasElement: (gid) => model.byGlobalId.has(gid),
    storeys: () => [...model.storeys].sort((a, b) => a.elevation - b.elevation).map((s) => ({ name: s.name, elevation: s.elevation })),
    files: () => {
      const schemas = new Map(given().map((f) => [f.name, f.schema ?? '']));
      return fileNames().map((name) => ({ name, schema: schemas.get(name) ?? '' }));
    },
    fileOf: (gid) => {
      const id = idOf(gid);
      if (id === undefined) return null;
      const f = els[id]!.file;
      if (f) return f;
      const names = fileNames();
      return names.length === 1 ? names[0]! : null;
    },
    typeOf: (gid) => {
      const id = idOf(gid);
      if (id === undefined) return null;
      const name = typeText(id);
      return name === '' ? null : { cls: els[id]!.ifcClass, name };
    },
    types: () => [...byType().values()].sort((a, b) => b.ids.length - a.ids.length).map((x) => x.t),
    typeProperty: (t, prop) => {
      const ck = `${typeKey(t)}\u0000${prop}`;
      if (typeProps.has(ck)) return typeProps.get(ck)!;
      let out: string | number | boolean | null | VUnknown = UNKNOWN;
      const full = o.table?.fullIndex ?? null;
      const group = byType().get(typeKey(t));
      if (full && group) {
        let covered = false;
        out = null;
        for (const id of group.ids) {
          if (!full.covers(id)) continue;
          covered = true;
          if (full.sourceAt(id, prop) === 'type') {
            const v = full.get(id, prop);
            if (v !== undefined) {
              out = v;
              break;
            }
          }
        }
        if (!covered) out = UNKNOWN;
      }
      typeProps.set(ck, out);
      return out;
    },
    elements: (kind, key) => {
      switch (kind) {
        case 'model':
          return els.map((e) => e.globalId).filter(Boolean);
        case 'storey':
          return byStorey().get(key) ?? [];
        case 'type':
          return toGids(byType().get(key)?.ids);
        case 'system':
          return toGids(systemIndex().ids.get(key));
        case 'file': {
          const only = fileNames().length === 1;
          return els.filter((e) => (e.file ?? (only ? key : '')) === key).map((e) => e.globalId).filter(Boolean);
        }
        case 'view': {
          const h = o.viewHides?.(key);
          if (h === null || o.viewHides === undefined) return null;
          const all = els.map((e) => e.globalId).filter(Boolean);
          if (!h) return all;
          const ids = new Set(h.ids);
          return h.mode === 'hide' ? all.filter((g) => !ids.has(g)) : all.filter((g) => ids.has(g));
        }
      }
    },
    systems: () => systemIndex().names,
    systemsOf: (gid) => {
      const id = idOf(gid);
      return id === undefined ? [] : [...(systemIndex().of.get(id) ?? [])];
    },
    related: (gid, r) => {
      const id = idOf(gid);
      if (id === undefined) return [];
      return toGids(index()[r].get(id));
    },
    nodes: () => o.nodes?.() ?? null,
    openings: (gid) => {
      const id = idOf(gid);
      return id === undefined ? 0 : (index().openings.get(id) ?? 0);
    },
  };
}
