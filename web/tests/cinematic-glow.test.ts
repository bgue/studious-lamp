import { describe, expect, it } from 'vitest';
import { DEFAULT_GLOW_SCOPE, GLOW_SCOPES, glowIds, glowScopeFromLegacy, isGlowScope } from '../src/cinematic/glow';
import type { Classification } from '../src/types';
import { defaultConfig } from '../src/plugins/cinematic';
import {
  DEFAULT_HIDDEN_OUTLINE, DEFAULT_OCC_EDGES, FALL_FLOOR, HIDDEN_OUTLINE_MODES, OCC_EDGE_COLOUR, OCC_EDGE_LEVELS, OCC_EDGE_PEAK,
  isHiddenOutlineMode, isOccEdgeLevel, occEdgeAlpha,
} from '../src/cinematic/occluderEdges';

const cls: Classification = {
  focus: new Set([0, 1]),
  host: new Set([2]),
  near: new Set([3, 4]),
  far: new Set([5, 6, 7]),
  proximityWeight: new Map(),
  bufferRadius: new Map(),
};
const sorted = (s: Set<number>): number[] => [...s].sort((a, b) => a - b);

describe('edge glow scope', () => {
  it('focus glows the focus set only', () => {
    expect(sorted(glowIds('focus', cls, 8))).toEqual([0, 1]);
  });

  it('near glows focus, host and near', () => {
    expect(sorted(glowIds('near', cls, 8))).toEqual([0, 1, 2, 3, 4]);
  });

  it('all glows every element, less the hidden ones when given', () => {
    expect(sorted(glowIds('all', cls, 8))).toEqual([0, 1, 2, 3, 4, 5, 6, 7]);
    expect(sorted(glowIds('all', cls, 8, new Set([6, 1])))).toEqual([0, 2, 3, 4, 5, 7]);
  });

  it('defaults to focus and maps the old glowNear switch', () => {
    expect(DEFAULT_GLOW_SCOPE).toBe('focus');
    expect(defaultConfig().glowScope).toBe('focus');
    expect('glowNear' in defaultConfig()).toBe(false);
    expect(glowScopeFromLegacy(true)).toBe('near');
    expect(glowScopeFromLegacy(false)).toBe('focus');
    expect(GLOW_SCOPES).toEqual(['focus', 'near', 'all']);
    expect(isGlowScope('near')).toBe(true);
    expect(isGlowScope('host')).toBe(false);
  });
});

describe('glow mode depth cues', () => {
  it('has the setting values and defaults off for every other mode', () => {
    expect(OCC_EDGE_LEVELS).toEqual(['off', 'faint', 'strong']);
    expect(HIDDEN_OUTLINE_MODES).toEqual(['dashed', 'dim', 'off']);
    expect(defaultConfig().occEdges).toBe(DEFAULT_OCC_EDGES);
    expect(defaultConfig().hiddenOutline).toBe(DEFAULT_HIDDEN_OUTLINE);
    expect(DEFAULT_OCC_EDGES).toBe('off');
    expect(isOccEdgeLevel('faint')).toBe(true);
    expect(isOccEdgeLevel('bold')).toBe(false);
    expect(isHiddenOutlineMode('dashed')).toBe(true);
    expect(isHiddenOutlineMode('on')).toBe(false);
  });

  it('occEdgeAlpha: off is 0, crisp near the focus, nearly gone far away, monotone, strong above faint', () => {
    expect(occEdgeAlpha(0, 2, 'off')).toBe(0);
    const near = occEdgeAlpha(0, 2, 'faint');
    expect(near).toBeCloseTo(OCC_EDGE_PEAK.faint, 6);
    const far = occEdgeAlpha(100, 2, 'faint');
    expect(far).toBeCloseTo(OCC_EDGE_PEAK.faint * FALL_FLOOR, 6);
    expect(far).toBeLessThan(0.06);
    let prev = Infinity;
    for (let d = 0; d <= 8; d += 0.25) {
      const a = occEdgeAlpha(d, 2, 'faint');
      expect(a).toBeLessThanOrEqual(prev + 1e-12);
      prev = a;
    }
    for (const d of [0, 1, 3, 10]) expect(occEdgeAlpha(d, 2, 'strong')).toBeGreaterThan(occEdgeAlpha(d, 2, 'faint'));
    // scales with the buffer: the same relative distance gives the same opacity
    expect(occEdgeAlpha(1, 2, 'strong')).toBeCloseTo(occEdgeAlpha(2, 4, 'strong'), 9);
    expect(occEdgeAlpha(-1, 2, 'faint')).toBe(near);
  });

  it('the cool colour is a desaturated blue-grey of middle brightness', () => {
    const [r, g, b] = OCC_EDGE_COLOUR;
    expect(b).toBeGreaterThan(g);
    expect(g).toBeGreaterThan(r);
    expect(b - r).toBeLessThan(0.35);
    const lum = 0.299 * r + 0.587 * g + 0.114 * b;
    expect(lum).toBeGreaterThan(0.3);
    expect(lum).toBeLessThan(0.65);
  });
});
