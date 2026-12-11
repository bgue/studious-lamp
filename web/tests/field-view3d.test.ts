// The camera of the interactive 3D view of a field page (src/field/view3d.ts): how far it stands from an issue so that the room stays in view.
import { describe, expect, it } from 'vitest';
import { ISSUE_RADIUS, cameraFor, framingDistance, ringScale } from '../src/field/view3d';

describe('framing an issue with its room', () => {
  const half = (fov: number): number => Math.tan((fov * Math.PI) / 360);
  it('stands far enough that a 5 m room fits the narrower side of the pane', () => {
    for (const aspect of [0.38, 0.8, 1, 1.6]) {
      const d = framingDistance(ISSUE_RADIUS, aspect, 45, 1, 1000);
      const seen = d * half(45) * Math.min(1, aspect); // metres seen to each side of the pin, on the narrow side, at the distance d (a close estimate)
      expect(seen).toBeGreaterThan(ISSUE_RADIUS * 0.9);
    }
  });
  it('a tall narrow pane stands further back than a wide one, and never closer than the minimum', () => {
    expect(framingDistance(5, 0.38, 45, 8, 100)).toBeGreaterThan(framingDistance(5, 1.6, 45, 8, 100));
    expect(framingDistance(1, 2, 45, 8, 100)).toBe(8);
  });
  it('never goes past the maximum, and survives a pane without a size', () => {
    expect(framingDistance(50, 0.2, 45, 8, 30)).toBe(30);
    expect(Number.isFinite(framingDistance(5, 0, 45, 8, 100))).toBe(true);
  });
  it('keeps the camera on the chosen side and height', () => {
    const [x, y, z] = cameraFor([1, 2, 3], 10, 30, 90);
    expect(x).toBeCloseTo(1 + 10 * Math.cos((30 * Math.PI) / 180), 6);
    expect(y).toBeCloseTo(2, 6);
    expect(z).toBeCloseTo(3 + 5, 6);
  });
  it('keeps the ring about the same size on the screen', () => {
    expect(ringScale(8)).toBe(1);
    expect(ringScale(32)).toBe(2);
    expect(ringScale(500)).toBe(3);
  });
});
