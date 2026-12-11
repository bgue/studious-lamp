import { describe, expect, it } from 'vitest';
import { SHOT_CUT, SHOT_MIN_DISTANCE, issueShotFrame, localBox, plateNormal, shotCutZ, standDistance } from '../src/issues/shotFrame';
import type { Box6 } from '../src/issues/splitMath';

const dist = (a: readonly number[], b: readonly number[]): number => Math.hypot(a[0]! - b[0]!, a[1]! - b[1]!, a[2]! - b[2]!);

describe('per-issue picture framing', () => {
  it('cuts 1.2 m over the issue floor, never under the pin', () => {
    expect(shotCutZ(0.5, 0)).toBeCloseTo(SHOT_CUT);
    expect(shotCutZ(3, 0)).toBeCloseTo(3.3);
    expect(shotCutZ(2, null)).toBe(3.5);
  });
  it('stands at least 8 m away and further for a narrow picture', () => {
    expect(standDistance(1, 1.6, 45)).toBe(SHOT_MIN_DISTANCE);
    expect(standDistance(5, 0.5, 45)).toBeGreaterThan(standDistance(5, 1.6, 45));
  });
  it('cuts a long element down to the room round the pin', () => {
    const wall: Box6 = [-20, 0, 0, 20, 3, 0.3];
    const b = localBox([2, 1, 0.1], wall);
    expect(b[0]).toBe(-4);
    expect(b[3]).toBe(8);
  });
  it('knows a wall from a slab', () => {
    expect(plateNormal([0, 0, 0, 6, 3, 0.3])).toEqual([0, 1]);
    expect(plateNormal([0, 0, 0, 0.3, 3, 6])).toEqual([1, 0]);
    expect(plateNormal([0, 0, 0, 8, 0.3, 8])).toBeNull();
  });
  it('looks at a wall from the building side when cut, from outside when not, and centres on it', () => {
    const wall: Box6 = [4, 0, -0.15, 10, 3, 0.15]; // a wall along x at z = 0, the building is at z < 0
    const pin: [number, number, number] = [7, 1.2, 0];
    const inside = issueShotFrame({ pin, element: wall, centre: [7, 1, -6], cut: true, fovDeg: 45, aspect: 1.6 });
    const outside = issueShotFrame({ pin, element: wall, centre: [7, 1, -6], cut: false, fovDeg: 45, aspect: 1.6 });
    expect(inside.side[1]).toBeLessThan(0);
    expect(outside.side[1]).toBeGreaterThan(0);
    expect(inside.target).toEqual([7, 1.5, 0]);
    expect(dist(inside.position, inside.target)).toBeGreaterThanOrEqual(SHOT_MIN_DISTANCE);
    expect(inside.position[1]).toBeGreaterThan(inside.target[1]);
    // three-quarter, not head-on
    expect(Math.abs(inside.side[0])).toBeGreaterThan(0.2);
  });
  it('keeps the context between 4 and 6 m, for a bare pin too', () => {
    const f = issueShotFrame({ pin: [0, 0, 0], element: null, cut: false, fovDeg: 45, aspect: 1 });
    expect(f.radius).toBe(4);
    expect(f.target).toEqual([0, 0, 0]);
    const big = issueShotFrame({ pin: [0, 0, 0], element: [-50, -1, -50, 50, 1, 50], cut: false, fovDeg: 45, aspect: 1 });
    expect(big.radius).toBe(6);
  });
});
