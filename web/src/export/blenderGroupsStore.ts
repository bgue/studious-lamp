// The saved settings groups of "Export to Blender" (the setting `export.blender.groups`): one list, kept here and
// mirrored to this browser's storage so a reload brings it back; the settings registry reads and writes it through `savedGroups` / `saveGroups`.
// No DOM at import. The export reads it when a request names no groups of its own.

import { cleanGroups, defaultGroups } from './blenderGroups';
import type { BlenderGroup, GroupProblem } from './blenderGroups';

const KEY = 'xray.exportBlender.groups';
const clone = <T>(v: T): T => JSON.parse(JSON.stringify(v)) as T;

let current: BlenderGroup[] | null = null;
const listeners = new Set<() => void>();

function storage(): Storage | null {
  try { return typeof localStorage !== 'undefined' ? localStorage : null; } catch { return null; }
}

function load(): BlenderGroup[] {
  try {
    const t = storage()?.getItem(KEY);
    if (t) {
      const r = cleanGroups(JSON.parse(t) as unknown);
      if (r.problems.length === 0 || r.groups.length > 0) return r.groups;
    }
  } catch { /* unreadable: the built-in list */ }
  return defaultGroups();
}

/** The saved list (a copy). The built-in groups until something was saved. */
export function savedGroups(): BlenderGroup[] {
  if (!current) current = load();
  return clone(current);
}

/** Replace the saved list. Returns what was wrong with it (nothing is changed then). */
export function saveGroups(list: unknown): GroupProblem[] {
  const r = cleanGroups(list);
  if (r.problems.length) return r.problems;
  current = r.groups;
  try { storage()?.setItem(KEY, JSON.stringify(current)); } catch { /* storage full or blocked: the list lives for the session */ }
  for (const l of listeners) l();
  return [];
}

export function onGroupsChange(cb: () => void): () => void {
  listeners.add(cb);
  return () => { listeners.delete(cb); };
}

/** Tests: forget the list (and the stored copy). */
export function resetGroups(): void {
  current = null;
  try { storage()?.removeItem(KEY); } catch { /* none */ }
}
