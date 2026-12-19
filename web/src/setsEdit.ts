// The edits of the Sets panel as plain functions over the list of sets: update (members from the selection, a new query, or evaluate the
// query again), rename, duplicate, delete and import. Pure: the panel and the sets operators both call this, so a set changed by an
// operator is the same as one changed by hand. Tested in tests/ops-stores.test.ts.

import { splitUnknown } from './query/unknown';
import { runQuery } from './query';
import { duplicateSet, globalIdsToIds, idsToGlobalIds, isCriteria, mergeImported, parseImport, removeSet, renameSet, setQuery, updateSet } from './selectionSets';
import type { SelectionSet } from './selectionSets';
import type { ElementId, SceneModel } from './types';


export type SetEdit =
  | { kind: 'update'; name: string; query?: string }
  | { kind: 'rename'; name: string; to: string }
  | { kind: 'duplicate'; name: string }
  | { kind: 'delete'; name: string }
  | { kind: 'import'; text: string };

export type SetEditResult =
  | { ok: true; sets: SelectionSet[]; message: string; name: string; members: number; count: number }
  | { ok: false; message: string };

const bad = (message: string): SetEditResult => ({ ok: false, message });

/** Re-run the query of a criteria set; the set as it was when the query fails or the members are the same. */
export function evaluateSet(model: SceneModel, s: SelectionSet): SelectionSet {
  if (!isCriteria(s)) return s;
  const r = runQuery(model, s.query);
  if (r.error) return s;
  if (splitUnknown(model, r.unknown).needsTree) return s; // `source.*` without the source tree: the members stay
  const gids = idsToGlobalIds(model, r.ids);
  return gids.length === s.globalIds.length && gids.every((g, i) => g === s.globalIds[i]) ? s : { ...s, globalIds: gids };
}

export function findSetIndex(sets: readonly SelectionSet[], name: string): number {
  const i = sets.findIndex((s) => s.name === name);
  if (i >= 0) return i;
  const l = name.trim().toLowerCase();
  const hits = sets.map((s, k) => (s.name.toLowerCase() === l ? k : -1)).filter((k) => k >= 0);
  return hits.length === 1 ? hits[0]! : -1;
}

export function listNames(sets: readonly SelectionSet[]): string {
  return sets.length ? sets.slice(0, 8).map((s) => `"${s.name}"`).join(', ') : 'none yet';
}

/** Apply one edit. `selection` is what the viewer has selected now (the members of an update of a plain set). */
export function editSets(sets: readonly SelectionSet[], model: SceneModel, edit: SetEdit, selection: readonly ElementId[]): SetEditResult {
  if (edit.kind === 'import') {
    const parsed = parseImport(edit.text);
    if (!parsed) return bad('This is not a sets file (an xray-sets export, or a list of sets).');
    const next = mergeImported(sets, parsed).map((s) => evaluateSet(model, s));
    return { ok: true, sets: next, message: `Imported ${parsed.length} set${parsed.length === 1 ? '' : 's'}`, name: '', members: 0, count: parsed.length };
  }
  const i = findSetIndex(sets, edit.name);
  if (i < 0) return bad(`No set called "${edit.name}". The sets are ${listNames(sets)}.`);
  const set = sets[i]!;
  switch (edit.kind) {
    case 'update': {
      if (edit.query !== undefined) {
        const r = runQuery(model, edit.query);
        if (r.error) return bad(`query: ${r.error.message}`);
        const next = setQuery(sets, i, edit.query, idsToGlobalIds(model, r.ids));
        return { ok: true, sets: next, message: `Set "${set.name}" now uses the query (${r.ids.length})`, name: set.name, members: r.ids.length, count: 1 };
      }
      if (isCriteria(set)) {
        const s = evaluateSet(model, set);
        return { ok: true, sets: sets.map((x, k) => (k === i ? s : x)), message: `Evaluated "${set.name}" again: ${s.globalIds.length}`, name: set.name, members: s.globalIds.length, count: 1 };
      }
      if (!selection.length) return bad('Nothing is selected to update the set from. Select elements, or give query.');
      const gids = idsToGlobalIds(model, [...selection]);
      return { ok: true, sets: updateSet(sets, i, gids), message: `Updated "${set.name}" from the selection (${gids.length})`, name: set.name, members: gids.length, count: 1 };
    }
    case 'rename': {
      if (!edit.to.trim()) return bad('to: give the new name.');
      const next = renameSet(sets, i, edit.to);
      return { ok: true, sets: next, message: `Renamed "${set.name}" to "${next[i]!.name}"`, name: next[i]!.name, members: set.globalIds.length, count: 1 };
    }
    case 'duplicate': {
      const next = duplicateSet(sets, i);
      return { ok: true, sets: next, message: `Copied "${set.name}" to "${next[i + 1]!.name}"`, name: next[i + 1]!.name, members: set.globalIds.length, count: 1 };
    }
    case 'delete':
      return { ok: true, sets: removeSet(sets, i), message: `Deleted "${set.name}"`, name: set.name, members: set.globalIds.length, count: 1 };
  }
}

/** How many of a set's members are in the loaded model (a set made for another model resolves fewer). */
export const resolvedMembers = (model: SceneModel, s: SelectionSet): number => globalIdsToIds(model, s.globalIds).length;
