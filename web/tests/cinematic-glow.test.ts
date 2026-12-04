import { describe, expect, it } from 'vitest';
import { DEFAULT_GLOW_SCOPE, GLOW_SCOPES, glowIds, glowScopeFromLegacy, isGlowScope } from '../src/cinematic/glow';
import type { Classification } from '../src/types';
import { defaultConfig } from '../src/plugins/cinematic';
import {
  DEFAULT_HIDDEN_OUTLINE, DEFAULT_OCC_EDGES, FALL_FLOOR, HIDDEN_OUTLINE_MODES, OCC_EDGE_DARK, OCC_EDGE_LEVELS, OCC_EDGE_LIGHT, OCC_EDGE_PEAK, FALL_MIN_SCALE, HIDDEN_BLOOM_SHARE, HIDDEN_DIM_SHARE, occEdgeTone,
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
    expect(occEdgeAlpha(0, 6, 'off')).toBe(0);
    const near = occEdgeAlpha(0, 6, 'faint');
    expect(near).toBeCloseTo(OCC_EDGE_PEAK.faint, 6);
    expect(OCC_EDGE_PEAK.faint).toBeGreaterThanOrEqual(0.7);
    const far = occEdgeAlpha(100, 6, 'faint');
    expect(far).toBeCloseTo(OCC_EDGE_PEAK.faint * FALL_FLOOR, 6);
    expect(far).toBeLessThan(0.12);
    let prev = Infinity;
    for (let d = 0; d <= 30; d += 0.5) {
      const a = occEdgeAlpha(d, 6, 'faint');
      expect(a).toBeLessThanOrEqual(prev + 1e-12);
      prev = a;
    }
    for (const d of [0, 1, 3, 10]) expect(occEdgeAlpha(d, 6, 'strong')).toBeGreaterThan(occEdgeAlpha(d, 6, 'faint') - 1e-12);
    expect(occEdgeAlpha(0, 6, 'strong')).toBeGreaterThan(occEdgeAlpha(0, 6, 'faint'));
  });

  it('occEdgeAlpha: edges within a few metres of the focus stay (almost) full, even with a small buffer', () => {
    for (const buffer of [0.2, 1, 2.9]) {
      expect(occEdgeAlpha(1.5, buffer, 'faint')).toBeGreaterThan(OCC_EDGE_PEAK.faint * 0.9);
      expect(occEdgeAlpha(2.5, buffer, 'faint')).toBeGreaterThan(OCC_EDGE_PEAK.faint * 0.7);
    }
    // the same relative distance gives the same opacity once the buffer is above the minimum scale
    expect(occEdgeAlpha(6, 6, 'strong')).toBeCloseTo(occEdgeAlpha(12, 12, 'strong'), 9);
    expect(FALL_MIN_SCALE).toBeGreaterThanOrEqual(3);
    expect(occEdgeAlpha(-1, 6, 'faint')).toBe(occEdgeAlpha(0, 6, 'faint'));
  });

  it('occEdgeTone picks the contrasting colour: light tint on a dark fill, dark slate on a light one', () => {
    expect(occEdgeTone(0.15)).toBe(0);
    expect(occEdgeTone(0.95)).toBe(1);
    const lum = (c: readonly number[]): number => 0.299 * c[0]! + 0.587 * c[1]! + 0.114 * c[2]!;
    expect(lum(OCC_EDGE_LIGHT) - 0.3).toBeGreaterThan(0.4); // clearly lighter than a mid-dark fill
    expect(0.5 - lum(OCC_EDGE_DARK)).toBeGreaterThan(0.3); // clearly darker than a light fill
    for (const c of [OCC_EDGE_LIGHT, OCC_EDGE_DARK]) {
      expect(c[2]).toBeGreaterThan(c[0]); // cool: blue above red
      expect(c[2] - c[0]).toBeLessThan(0.35); // desaturated
    }
  });

  it('the hidden part keeps a quarter of its halo and 40 % of its dim outline', () => {
    expect(HIDDEN_BLOOM_SHARE).toBe(0.25);
    expect(HIDDEN_DIM_SHARE).toBe(0.4);
  });
});
