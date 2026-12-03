// BCF project file (`xray-project.json`): joins the BCF controller to the field templates, the issue sets and the partitions, so that a
// BCF zip carries them to another machine (bcf/projectFile.ts). Wiring only. Installs after partitions and fieldIssues.
//
// Export: `collect` gives the templates, the issue sets of the loaded model, and the stored partitions of the loaded model (plus those that
// came in earlier zips for models not loaded yet: they travel on). Open: `apply` merges the file into the local state; the file wins on a
// name clash and nothing local is deleted. Partitions of the loaded model are applied and recomputed; those of another model are written to
// the per-model store, which the model's partitions runtime reads when that model loads.

import type { AppPlugin, ViewerApp } from '../app';
import { loadIssueSets, saveIssueSets } from '../issues/fieldStore';
import { mergeIssueSets, mergeTemplates, mergeWords } from '../bcf/projectFile';
import type { ModelIssueSets, ProjectFile } from '../bcf/projectFile';
import { PARTITIONS_KEY_PREFIX } from '../partition/runtime';
import { mergeStored, parseStored, serializeStored } from '../partition/store';
import type { StoredPartitions } from '../partition/types';
import type { StorageLike } from '../selectionSets';
import { bcfController } from './bcf';

export const CARRIED_KEY = 'xray.bcfProject.carried';

interface Carried { partitions: string[]; issueSets: string[] }

function safeStorage(): StorageLike | null {
  try {
    const s = window.localStorage;
    s.getItem('xray.probe');
    return s;
  } catch {
    return null;
  }
}

function readCarried(storage: StorageLike | null): Carried {
  try {
    const j: unknown = JSON.parse(storage?.getItem(CARRIED_KEY) ?? 'null');
    const o = (j && typeof j === 'object' ? j : {}) as Partial<Carried>;
    const list = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string').slice(0, 50) : []);
    return { partitions: list(o.partitions), issueSets: list(o.issueSets) };
  } catch {
    return { partitions: [], issueSets: [] };
  }
}
function writeCarried(storage: StorageLike | null, c: Carried): void {
  try { storage?.setItem(CARRIED_KEY, JSON.stringify(c)); } catch { /* storage full or blocked */ }
}

export const bcfProjectPlugin: AppPlugin = {
  name: 'bcfProject',

  install(app: ViewerApp): void {
    const bcf = bcfController();
    if (!bcf) return;
    const storage = safeStorage();
    const field = (): NonNullable<Window['__xrayField']> | undefined => window.__xrayField;
    const loadedId = (): string | null => app.services.get('partitions')?.runtime()?.modelSetId ?? null;

    bcf.projectHook = {
      collect() {
        const f = field();
        const carried = readCarried(storage);
        const issueSets: ModelIssueSets[] = [];
        const here = app.modelName;
        const own = f ? [...f.sets] : (loadIssueSets(storage, here) ?? []);
        if (here && own.length) issueSets.push({ model: here, sets: own.map((s) => ({ ...s, guids: [...s.guids] })) });
        for (const m of carried.issueSets) {
          if (m === here) continue;
          const sets = loadIssueSets(storage, m);
          if (sets?.length) issueSets.push({ model: m, sets });
        }
        const partitions: StoredPartitions[] = [];
        const rt = app.services.get('partitions')?.runtime();
        const own2 = rt?.stored();
        if (own2) partitions.push(own2);
        for (const id of carried.partitions) {
          if (id === rt?.modelSetId) continue;
          try {
            const raw = storage?.getItem(PARTITIONS_KEY_PREFIX + id);
            const p = raw ? parseStored(raw).value : null;
            if (p && p.modelSetId === id) partitions.push(p);
          } catch { /* skip */ }
        }
        return { templates: f ? f.templates() : [], issueSets, partitions };
      },

      async apply(pf: ProjectFile | undefined) {
        if (!pf) return;
        const took: string[] = [];
        const f = field();
        if (pf.templates.length && f) {
          const r = mergeTemplates(f.templates(), pf.templates);
          if (r.added || r.replaced) f.setTemplates(r.merged);
          took.push(`${pf.templates.length} template${pf.templates.length === 1 ? '' : 's'} (${r.added} new, ${r.replaced} replaced)`);
        }
        const x = pf.extensions;
        let types = 0;
        for (const k of ['topicTypes', 'topicStatuses', 'priorities', 'topicLabels'] as const) {
          const before = bcf.project.extensions[k].length;
          bcf.project.extensions[k] = mergeWords(bcf.project.extensions[k], x[k]);
          if (k === 'topicTypes') types = bcf.project.extensions[k].length - before;
        }
        if (x.topicTypes.length) took.push(`${x.topicTypes.length} issue type${x.topicTypes.length === 1 ? '' : 's'} (${types} new)`);
        const carried = readCarried(storage);
        let nsets = 0;
        for (const m of pf.issueSets) {
          const r = mergeIssueSets(loadIssueSets(storage, m.model) ?? [], m.sets);
          if (saveIssueSets(storage, m.model, r.merged) && m.model !== app.modelName && !carried.issueSets.includes(m.model)) carried.issueSets.push(m.model);
          nsets += m.sets.length;
          if (m.model === app.modelName) f?.state.loadSets();
        }
        if (nsets) took.push(`${nsets} issue set${nsets === 1 ? '' : 's'}`);
        let applied = 0;
        let pending = 0;
        const rt = app.services.get('partitions')?.runtime() ?? null;
        for (const p of pf.partitions) {
          if (rt && rt.modelSetId === p.modelSetId) {
            if (await rt.applyStored(p)) applied++;
            continue;
          }
          // another model (or none loaded): into the per-model store, read when that model loads
          try {
            const key = PARTITIONS_KEY_PREFIX + p.modelSetId;
            const raw = storage?.getItem(key);
            const old = raw ? parseStored(raw).value : null;
            storage?.setItem(key, serializeStored(mergeStored(old && old.modelSetId === p.modelSetId ? old : null, p)));
            if (!carried.partitions.includes(p.modelSetId)) carried.partitions.push(p.modelSetId);
            pending++;
          } catch { /* storage full or blocked: not kept */ }
        }
        writeCarried(storage, carried);
        if (pf.partitions.length) took.push(`partitions: ${applied} applied, ${pending} kept for another model`);
        console.log(`[bcf] project file: ${took.join('; ') || 'nothing to take'}${pf.problems.length ? ` (${pf.problems.length} note${pf.problems.length === 1 ? '' : 's'})` : ''}`);
      },
    };
  },
};
