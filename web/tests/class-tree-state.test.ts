import { describe, expect, it } from 'vitest';
import { addLevel, breadcrumb, moveLevel, normalizeState, presetFor, removeLevel, reorderLevel, unusedFields } from '../src/ui/classTreeState';

describe('class tree state', () => {
  it('matches presets exactly, else custom', () => {
    expect(presetFor(['Phase', 'Trade', 'IfcClass'])).toBe('construction');
    expect(presetFor(['UF1', 'UF2', 'UF3'])).toBe('uniformat');
    expect(presetFor(['Trade', 'Phase', 'IfcClass'])).toBe('custom');
  });
  it('loads old stored state, keeping the custom preset', () => {
    expect(normalizeState({ mode: 'class', preset: 'custom', levels: ['Storey', 'Trade'] })).toEqual({ mode: 'class', preset: 'custom', levels: ['Storey', 'Trade'] });
    expect(normalizeState({ mode: 'x', levels: [] }).levels).toEqual(['Phase', 'Trade', 'IfcClass']);
    expect(normalizeState(null).mode).toBe('model');
    expect(normalizeState({ levels: ['A', 'B', 'C', 'D', 'E'] }).levels).toHaveLength(4);
  });
  it('builds the breadcrumb', () => {
    expect(breadcrumb(['Phase', 'Trade', 'IfcClass'])).toBe('Phase › Trade › IFC class');
  });
  it('edits levels within limits', () => {
    expect(moveLevel(['a', 'b', 'c'], 0, 1)).toEqual(['b', 'a', 'c']);
    expect(moveLevel(['a', 'b'], 0, -1)).toEqual(['a', 'b']);
    expect(reorderLevel(['a', 'b', 'c'], 0, 2)).toEqual(['b', 'c', 'a']);
    expect(removeLevel(['a'], 0)).toEqual(['a']);
    expect(removeLevel(['a', 'b'], 0)).toEqual(['b']);
    expect(addLevel(['Phase'], 'Trade')).toEqual(['Phase', 'Trade']);
    expect(addLevel(['Phase'], 'Phase')).toEqual(['Phase']);
    expect(addLevel(['Phase', 'Trade', 'Storey', 'IfcClass'], 'Material')).toHaveLength(4);
    expect(unusedFields(['Phase', 'Trade', 'Storey', 'IfcClass'])).toEqual([]);
    expect(unusedFields(['Phase']).some((f) => f.id === 'Phase')).toBe(false);
  });
});
