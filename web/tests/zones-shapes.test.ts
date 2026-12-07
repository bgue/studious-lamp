// Zone geometry (docs/design/script-extensions.md D.3): disc, sector with inner radius, route ribbon, and the tests behind `inside zone`.
import { describe, expect, it } from 'vitest';
import { arcSegments, contains, containsPlan, distanceToPolyline, inCorridor, planAngle, planArea, routeRibbon, sweepOf, zoneMesh } from '../src/anim/zones/shapes';
import { currentShift, ifcToViewer, setShiftReader } from '../src/anim/zones/frame';

const top = (m: { positions: Float32Array }, y: number): Float32Array => {
  const out: number[] = [];
  const f = Math.fround(y);
  for (let i = 0; i + 8 < m.positions.length; i += 9) if (m.positions[i + 1] === f && m.positions[i + 4] === f && m.positions[i + 7] === f) out.push(...m.positions.subarray(i, i + 9));
  return new Float32Array(out);
};
const bbox = (a: Float32Array): number[] => {
  const lo = [Infinity, Infinity, Infinity];
  const hi = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < a.length; i += 3) for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k]!, a[i + k]!); hi[k] = Math.max(hi[k]!, a[i + k]!); }
  return [...lo, ...hi];
};

describe('the sweep of a swing', () => {
  it('has no sweep for a full circle and reads the long way round', () => {
    expect(sweepOf({})).toBeNull();
    expect(sweepOf({ from: 0, to: 360 })).toBeNull();
    expect(sweepOf({ from: 20, to: 200 })).toEqual([20, 200]);
    expect(sweepOf({ from: 200, to: 20 })).toEqual([200, 380]);
    expect(sweepOf({ from: 90, to: 90 })).toBeNull();
  });
});

describe('plan angles follow IFC: counter-clockwise from +x, y north, viewer z = -y', () => {
  it('reads the four directions', () => {
    expect(planAngle(0, 0, 1, 0)).toBeCloseTo(0);
    expect(planAngle(0, 0, 0, -1)).toBeCloseTo(90);
    expect(planAngle(0, 0, -1, 0)).toBeCloseTo(180);
    expect(planAngle(0, 0, 0, 1)).toBeCloseTo(270);
  });
});

describe('zoneMesh', () => {
  it('a disc covers pi r^2 (to the polygon\'s accuracy) on top and at the bottom, and is as high as asked', () => {
    const m = zoneMesh({ radius: 3 }, 0.2);
    const area = planArea(top(m, Math.fround(0.2)));
    expect(area).toBeGreaterThan(Math.PI * 9 * 0.99);
    expect(area).toBeLessThanOrEqual(Math.PI * 9 + 1e-6);
    expect(planArea(top(m, 0))).toBeCloseTo(area, 4);
    const b = bbox(m.positions);
    expect(b[1]).toBe(0);
    expect(b[4]).toBeCloseTo(0.2, 5);
    expect(b[0]).toBeCloseTo(-3, 5);
    expect(b[3]).toBeCloseTo(3, 5);
    expect(m.triangles * 9).toBe(m.positions.length);
  });

  it('a sector of 90 degrees is a quarter of the disc and stays in its quadrant (angles run counter-clockwise, z is -y)', () => {
    const m = zoneMesh({ radius: 4, from: 0, to: 90 }, 1);
    expect(planArea(top(m, 1))).toBeGreaterThan(Math.PI * 16 / 4 * 0.99);
    const b = bbox(m.positions);
    expect(b[0]).toBeGreaterThanOrEqual(-1e-6); // x >= 0
    expect(b[5]).toBeLessThanOrEqual(1e-6); // viewer z <= 0 (y north)
    expect(b[2]).toBeCloseTo(-4, 5);
    expect(b[3]).toBeCloseTo(4, 5);
  });

  it('a sector with an inner radius has the area of the ring sector and closes its walls', () => {
    const m = zoneMesh({ radius: 5, inner: 2, from: 20, to: 200 }, 12);
    const want = (Math.PI * (25 - 4) * 180) / 360;
    const area = planArea(top(m, 12));
    expect(area).toBeGreaterThan(want * 0.99);
    expect(area).toBeLessThanOrEqual(want + 1e-6);
    // outer wall + inner wall + two radial walls exist: vertical triangles
    let walls = 0;
    for (let i = 0; i + 8 < m.positions.length; i += 9) {
      const ys = [m.positions[i + 1]!, m.positions[i + 4]!, m.positions[i + 7]!];
      if (Math.min(...ys) === 0 && Math.max(...ys) === 12) walls++;
    }
    expect(walls).toBeGreaterThan(2 * arcSegments(180) * 2);
    expect(m.outline.length).toBeGreaterThan(0);
  });

  it('a full ring has the area of the annulus', () => {
    const m = zoneMesh({ radius: 5, inner: 3 }, 0.5);
    expect(planArea(top(m, 0.5))).toBeGreaterThan(Math.PI * 16 * 0.99);
  });
});

describe('routeRibbon', () => {
  it('one piece is a rectangle of length x width', () => {
    const r = routeRibbon([[0, 0], [10, 0]], 3, 0.05);
    expect(planArea(r.positions)).toBeCloseTo(30, 5);
    expect(r.triangles).toBe(2);
    const b = bbox(r.positions);
    expect(b[2]).toBeCloseTo(-1.5, 5);
    expect(b[5]).toBeCloseTo(1.5, 5);
    expect(b[1]).toBeCloseTo(0.05, 6);
  });

  it('a right-angle corner is mitred: no gap and no spike', () => {
    const r = routeRibbon([[0, 0], [10, 0], [10, 10]], 2, 0);
    const a = planArea(r.positions);
    expect(a).toBeGreaterThan(2 * 20 - 3);
    expect(a).toBeLessThan(2 * 20 + 3);
    const b = bbox(r.positions);
    expect(b[3]).toBeLessThanOrEqual(11 + 1e-6);
  });

  it('a single point or repeated points give nothing', () => {
    expect(routeRibbon([[1, 1]], 2, 0).triangles).toBe(0);
    expect(routeRibbon([[1, 1], [1, 1]], 2, 0).triangles).toBe(0);
  });
});

describe('inside', () => {
  const box = (cx: number, cz: number, y0 = 0, y1 = 1): [number, number, number, number, number, number] => [cx - 0.5, y0, cz - 0.5, cx + 0.5, y1, cz + 0.5];
  const frame = { x: 0, z: 0, base: 0, height: 3, bounded: true };

  it('a disc takes the boxes whose centre is within the radius', () => {
    expect(contains({ radius: 3 }, frame, box(2, 0))).toBe(true);
    expect(contains({ radius: 3 }, frame, box(3.4, 0))).toBe(false);
    expect(contains({ radius: 3 }, frame, box(0, -2.9))).toBe(true);
  });

  it('a ring leaves the hole out', () => {
    expect(contains({ radius: 5, inner: 2 }, frame, box(1, 0))).toBe(false);
    expect(contains({ radius: 5, inner: 2 }, frame, box(3, 0))).toBe(true);
  });

  it('a swing takes the sector: 20 to 200 degrees', () => {
    const g = { radius: 10, from: 20, to: 200 };
    expect(contains(g, frame, box(0, -5))).toBe(true); // 90 degrees: y north is viewer -z
    expect(contains(g, frame, box(-5, 0))).toBe(true); // 180 degrees
    expect(contains(g, frame, box(0, 5))).toBe(false); // 270 degrees
    expect(contains(g, frame, box(5, 0))).toBe(false); // 0 degrees
    expect(containsPlan({ radius: 10, from: 350, to: 30 }, frame, 5, 0)).toBe(true); // across 0
  });

  it('a given height bounds the test: a box above the prism is not inside; without one only the plan counts', () => {
    expect(contains({ radius: 3 }, frame, box(1, 0, 5, 6))).toBe(false);
    expect(contains({ radius: 3 }, frame, box(1, 0, 2, 6))).toBe(true);
    expect(contains({ radius: 3 }, { ...frame, bounded: false }, box(1, 0, 50, 60))).toBe(true);
  });

  it('a route is a corridor of half its width on each side', () => {
    const pts: Array<[number, number]> = [[0, 0], [10, 0], [10, 10]];
    expect(distanceToPolyline(pts, 5, 1)).toBeCloseTo(1);
    expect(distanceToPolyline(pts, 12, 5)).toBeCloseTo(2);
    expect(inCorridor(pts, 3, box(5, 1))).toBe(true);
    expect(inCorridor(pts, 3, box(5, 2))).toBe(false);
  });
});

describe('the frame of IFC points', () => {
  it('maps x, y, z of the IFC to the viewer: (x - sx, z - sz, -(y - sy))', () => {
    expect(ifcToViewer([10, -8, 2], [1, 2, 3])).toEqual([9, -1, 10]);
  });
  it('reads the shift through the reader the host sets, zero by default and when it throws', () => {
    expect(currentShift()).toEqual([0, 0, 0]);
    const undo = setShiftReader(() => [5, 6, 7]);
    expect(currentShift()).toEqual([5, 6, 7]);
    undo();
    const undo2 = setShiftReader(() => { throw new Error('no model'); });
    expect(currentShift()).toEqual([0, 0, 0]);
    undo2();
  });
});
