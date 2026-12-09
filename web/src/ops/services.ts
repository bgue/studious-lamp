// `app.services`: typed seams between features (docs/design/operators.md section 2). `when` resolves on a later `provide`, so install order
// does not matter. The `window.__xray*` globals stay as thin aliases, set in this one place (`SERVICE_ALIASES`). No DOM at import.

import type { ServiceMap, ServiceName, ServiceRegistry } from './types';

/** The typed entries. Types come from the existing global declarations, so no feature file is imported here. */
declare module './types' {
  interface ServiceMap {
    views: NonNullable<Window['__xrayViews']>;
    presets: NonNullable<Window['__xrayPresets']>;
    issues: NonNullable<Window['__xrayIssues']>;
    bcf: NonNullable<Window['__xrayBcf']>;
    section: NonNullable<Window['__xraySection']>;
    flythrough: NonNullable<Window['__xrayFlythrough']>;
    script: NonNullable<Window['__xrayScript']>;
    /** The video recorder behind the Record dialog (plugins/record.ts). */
    record: NonNullable<Window['__xrayRecord']>;
    config: NonNullable<Window['__xrayConfig']>;
    /** The selection sets of the left sidebar (plugins/sidebar.ts). Members are GlobalIds. */
    sets: {
      list(): Array<{ name: string; members: number; criteria: string | null }>;
      members(name: string): readonly string[] | null;
      saveIds(name: string, ids: readonly number[]): string | null;
      saveCriteria(name: string, query: string): { name: string; members: number } | { error: string };
      /** The panel's update, rename, duplicate, delete and import (src/setsEdit.ts). `before` is the list to give `restore` to undo it. */
      manage(edit: import('../setsEdit').SetEdit): import('../setsEdit').SetEditResult & { before?: import('../selectionSets').SelectionSet[] };
      restore(sets: readonly import('../selectionSets').SelectionSet[]): void;
    };
    /** The measure tool's scripting object (plugins/measure.ts). */
    /** The field issues (plugins/fieldIssues.ts): the host, the state, the panel. */
    field: NonNullable<Window['__xrayField']>;
    /** The photos of issues (plugins/photos.ts). */
    photos: import('../photos/api').PhotosApi;
    /** The partitions of the loaded model, computed on first use (plugins/partitions.ts). */
    partitions: { runtime(): import('../partition/runtime').PartitionRuntime | null; open(): void; close(): void; onChange(cb: () => void): () => void };
    measure: { readonly list: readonly unknown[]; clear(): void; snapshot(): unknown[]; restore(list: readonly unknown[]): void };
  }
}

/** Service name to the global it is still reachable by. */
export const SERVICE_ALIASES: Readonly<Record<string, string>> = {
  views: '__xrayViews',
  presets: '__xrayPresets',
  issues: '__xrayIssues',
  bcf: '__xrayBcf',
  section: '__xraySection',
  flythrough: '__xrayFlythrough',
  script: '__xrayScript',
  record: '__xrayRecord',
  config: '__xrayConfig',
  measure: '__xrayMeasure',
  field: '__xrayField',
  photos: '__xrayPhotos',
  partitions: '__xrayPartitions',
};

/** Where the aliases are written; the viewer passes `window`, tests nothing or a plain object. */
export type AliasTarget = Record<string, unknown>;

export function createServices(aliases?: AliasTarget): ServiceRegistry {
  const map = new Map<string, unknown>();
  const waiting = new Map<string, Array<(api: never) => void>>();
  return {
    provide<K extends ServiceName>(name: K, api: ServiceMap[K]): () => void {
      map.set(name, api);
      const alias = SERVICE_ALIASES[name];
      if (aliases && alias) aliases[alias] = api;
      const w = waiting.get(name);
      if (w) { waiting.delete(name); for (const r of w) r(api as never); }
      return () => {
        if (map.get(name) !== api) return;
        map.delete(name);
        if (aliases && alias && aliases[alias] === api) delete aliases[alias];
      };
    },
    get<K extends ServiceName>(name: K): ServiceMap[K] | undefined { return map.get(name) as ServiceMap[K] | undefined; },
    when<K extends ServiceName>(name: K): Promise<ServiceMap[K]> {
      if (map.has(name)) return Promise.resolve(map.get(name) as ServiceMap[K]);
      return new Promise((res) => { const l = waiting.get(name) ?? []; l.push(res as never); waiting.set(name, l); });
    },
    has: (name) => map.has(name),
  };
}
