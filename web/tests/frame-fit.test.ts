import { describe, expect, it } from 'vitest';
import { insetFit } from '../src/render/frameFit';

const fov = (45 * Math.PI) / 180;

describe('insetFit', () => {
  it('with no insets is the plain fit, centred', () => {
    const w = 1600, h = 900;
    const f = insetFit(fov, w / h, w, h, null);
    expect(f.fit).toBeCloseTo(Math.min(fov, 2 * Math.atan(Math.tan(fov / 2) * (w / h))), 9);
    expect(f.cx).toBe(0);
    expect(f.cy).toBe(0);
  });

  it('phone portrait with rails left and right: narrower fit, centre moved right', () => {
    const w = 390, h = 664;
    const plain = insetFit(fov, w / h, w, h, null);
    const f = insetFit(fov, w / h, w, h, { top: 0, right: 28, bottom: 0, left: 72 });
    expect(f.fit).toBeLessThan(plain.fit);
    // the visible width is 290 of 390 px
    expect(Math.tan(f.fit / 2)).toBeCloseTo(Math.tan(fov / 2) * (w / h) * (290 / 390), 9);
    expect(f.cx).toBeCloseTo((72 - 28) / 390, 9);
    expect(f.cx).toBeGreaterThan(0);
    expect(f.cy).toBe(0);
  });

  it('a top bar moves the centre down', () => {
    const f = insetFit(fov, 1600 / 900, 1600, 900, { top: 32, right: 0, bottom: 0, left: 0 });
    expect(f.cy).toBeCloseTo(-32 / 900, 9);
  });

  it('ignores insets that would leave too little (a drawer over most of the canvas)', () => {
    const w = 390, h = 664;
    const f = insetFit(fov, w / h, w, h, { top: 0, right: 0, bottom: 0, left: 300 });
    expect(f.cx).toBe(0);
    expect(f.fit).toBeCloseTo(insetFit(fov, w / h, w, h, null).fit, 9);
  });

  it('ignores bad values', () => {
    const f = insetFit(fov, 1, 100, 100, { top: Number.NaN, right: -5, bottom: Infinity, left: 0 });
    expect(f.cx).toBe(0);
    expect(f.cy).toBe(0);
  });
});
