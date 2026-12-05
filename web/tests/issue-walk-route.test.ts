import { describe, expect, it } from 'vitest';
import { levelOrder, nearestPath, pathLength, planRoute, twoOpt } from '../src/issues/walkRoute';
import type { RouteItem } from '../src/issues/walkRoute';

let seed = 7;
const rnd = (): number => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
const mk = (n: number, x: number, y: number, level = 'L0', elevation: number | null = 0): RouteItem => ({ guid: `g${n}`, number: n, x, y, level, elevation });

describe('route planning', () => {
  it('2-opt is never longer than nearest neighbour, which is usually shorter than the number order', () => {
    let shorter = 0;
    for (let t = 0; t < 30; t++) {
      const pts: Array<[number, number]> = Array.from({ length: 40 }, () => [rnd() * 100, rnd() * 100]);
      const start: [number, number] = [0, 0];
      const input = pathLength(start, pts);
      const nn = nearestPath(start, pts);
      const nnLen = pathLength(start, nn.map((i) => pts[i]!));
      const opt = twoOpt(start, pts, nn);
      const optLen = pathLength(start, opt.map((i) => pts[i]!));
      expect(optLen).toBeLessThanOrEqual(nnLen + 1e-9);
      expect([...opt].sort((a, b) => a - b)).toEqual(pts.map((_, i) => i));
      if (optLen < input) shorter++;
    }
    expect(shorter).toBe(30);
  });

  it('the route is never worse than the input order, and is quick for 200 issues', () => {
    const items = Array.from({ length: 200 }, (_, i) => mk(i + 1, rnd() * 300, rnd() * 300));
    const t0 = performance.now();
    const r = planRoute(items, { start: [0, 0] });
    expect(performance.now() - t0).toBeLessThan(1500);
    expect(r.order).toHaveLength(200);
    expect(r.distance).toBeLessThanOrEqual(pathLength([0, 0], items.map((i): [number, number] => [i.x, i.y])) + 1e-9);
    expect(r.seconds).toBeCloseTo(r.distance / 1.4, 6);
  });

  it('groups by level: all of one level before the next, starting at the level you are on, else the lowest', () => {
    const items = [mk(1, 0, 0, 'Roof', 6), mk(2, 5, 5, 'Ground', 0), mk(3, 9, 1, 'Upper', 3), mk(4, 1, 8, 'Ground', 0), mk(5, 3, 3, 'Upper', 3), mk(6, 2, 2, 'Roof', 6)];
    const low = planRoute(items, { start: [0, 0] });
    expect(low.levels).toEqual(['Ground', 'Upper', 'Roof']);
    const seq = low.order.map((i) => i.level);
    expect(seq).toEqual(['Ground', 'Ground', 'Upper', 'Upper', 'Roof', 'Roof']);
    const up = planRoute(items, { start: [0, 0], startElevation: 3.2 });
    expect(up.levels[0]).toBe('Upper');
    expect(up.levels).toEqual(['Upper', 'Ground', 'Roof']);
  });

  it('goes by the nearest stair between levels', () => {
    const items = [mk(1, 0, 0, 'Ground', 0), mk(2, 10, 0, 'Ground', 0), mk(3, 12, 20, 'Upper', 3)];
    const r = planRoute(items, { start: [0, 0], stairs: [{ x: 50, y: 50 }, { x: 11, y: 5 }] });
    const change = r.legs.find((l) => l.levelChange)!;
    expect(change.via).toEqual([11, 5]);
    expect(change.metres).toBeCloseTo(Math.hypot(1, 5) + Math.hypot(1, 15), 6);
    const none = planRoute(items, { start: [0, 0] });
    expect(none.legs.find((l) => l.levelChange)!.via).toBeUndefined();
  });

  it('level order helper: unknown heights last', () => {
    expect(levelOrder([{ name: 'B', elevation: null }, { name: 'A', elevation: 0 }, { name: 'C', elevation: 3 }], null)).toEqual(['A', 'C', 'B']);
  });
});
