// Pure state helpers of the Group by control of the "By classification" tree: stored state, preset matching, the breadcrumb
// text and the level edits (move, add, remove). No DOM, so they are unit tested (tests/class-tree-state.test.ts).

import { LEVEL_CHOICES, MAX_LEVELS, PRESETS, levelLabel } from '../classify/classTree';

export interface ClassTreeState {
  mode: 'model' | 'class' | 'source';
  /** A preset id, or 'custom' when the levels match no preset (stored as before; the UI shows no chip selected). */
  preset: string;
  levels: string[];
}

export const DEFAULT_STATE: ClassTreeState = { mode: 'model', preset: 'construction', levels: PRESETS[0]!.levels.slice() };

export const sameLevels = (a: readonly string[], b: readonly string[]): boolean => a.length === b.length && a.every((x, i) => x === b[i]);

/** The preset whose levels are exactly these, else 'custom'. */
export function presetFor(levels: readonly string[]): string {
  return PRESETS.find((p) => sameLevels(p.levels, levels))?.id ?? 'custom';
}

/** Read a stored value (any older shape): bad parts fall back to the defaults, the custom preset is kept. */
export function normalizeState(v: unknown): ClassTreeState {
  const o = (v && typeof v === 'object' ? v : {}) as Partial<ClassTreeState>;
  const levels = Array.isArray(o.levels) ? o.levels.filter((x): x is string => typeof x === 'string' && x !== '').slice(0, MAX_LEVELS) : [];
  return {
    mode: o.mode === 'class' || o.mode === 'source' ? o.mode : 'model',
    preset: typeof o.preset === 'string' ? o.preset : DEFAULT_STATE.preset,
    levels: levels.length > 0 ? levels : DEFAULT_STATE.levels.slice(),
  };
}

/** "Phase › Trade › IFC class". */
export const breadcrumb = (levels: readonly string[]): string => levels.map(levelLabel).join(' › ');

/** Fields not yet used as a level, in the menu order; none once 4 levels are used. */
export function unusedFields(levels: readonly string[]): Array<{ id: string; label: string }> {
  if (levels.length >= MAX_LEVELS) return [];
  return LEVEL_CHOICES.filter((l) => !levels.includes(l.id));
}

/** Move level i by dir (-1 up, +1 down). Returns the same array contents when the move is impossible. */
export function moveLevel(levels: readonly string[], i: number, dir: -1 | 1): string[] {
  const out = levels.slice();
  const j = i + dir;
  if (i < 0 || i >= out.length || j < 0 || j >= out.length) return out;
  [out[i], out[j]] = [out[j]!, out[i]!];
  return out;
}

/** Move level `from` to position `to` (drag and drop). */
export function reorderLevel(levels: readonly string[], from: number, to: number): string[] {
  const out = levels.slice();
  if (from < 0 || from >= out.length || to < 0 || to >= out.length || from === to) return out;
  out.splice(to, 0, out.splice(from, 1)[0]!);
  return out;
}

/** Remove level i; the last remaining level cannot be removed. */
export function removeLevel(levels: readonly string[], i: number): string[] {
  if (levels.length <= 1 || i < 0 || i >= levels.length) return levels.slice();
  return levels.filter((_, k) => k !== i);
}

/** Append a field that is unused, while there are fewer than 4 levels. */
export function addLevel(levels: readonly string[], id: string): string[] {
  if (levels.length >= MAX_LEVELS || levels.includes(id)) return levels.slice();
  return [...levels, id];
}
