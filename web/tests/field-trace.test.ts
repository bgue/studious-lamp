// The recorded walk (src/field/trace.ts) on simulated walks whose length is known, with fixes that wander as those of a phone do.
import { describe, expect, it } from 'vitest';
import { Trace, turn, wayText, wayTo } from '../src/field/trace';

/** The same numbers every time. */
const random = (seed: number) => () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 2 ** 32; };
const gauss = (r: () => number): number => Math.sqrt(-2 * Math.log(1 - r())) * Math.cos(2 * Math.PI * r());
const LAT = 49.1, LON = 8.43, KY = 111209, KX = 73000;

/** Walk through the corners at 1.25 m/s, standing still for `stop` seconds at each; a fix each second that is off by about `sigma`, wandering slowly. */
export function walk(corners: Array<[number, number]>, o: { sigma: number; seed: number; stop?: number; heading?: number }): { trace: Trace; plain: number; length: number; moving: number; end: number } {
  const r = random(o.seed), trace = new Trace();
  let ex = o.sigma * gauss(r), ey = o.sigma * gauss(r), t = 1e12, plain = 0, length = 0, moving = 0, px = NaN, py = NaN;
  const keep = Math.exp(-1 / 30), push = o.sigma * Math.sqrt(1 - keep * keep);
  const fix = (x: number, y: number, dir: number | null): void => {
    ex = ex * keep + push * gauss(r); ey = ey * keep + push * gauss(r);
    const qx = x + ex + 0.3 * gauss(r), qy = y + ey + 0.3 * gauss(r);
    if (Number.isFinite(px)) plain += Math.hypot(qx - px, qy - py);
    px = qx; py = qy;
    trace.add({ lat: LAT + qy / KY, lon: LON + qx / KX, acc: Math.max(3, o.sigma * 1.5), t: (t += 1000) }, dir === null || o.heading === undefined ? null : dir + o.heading + 8 * gauss(r));
  };
  for (let i = 0; i < corners.length; i++) {
    const [x, y] = corners[i]!;
    for (let k = 0; k < (o.stop ?? 0); k++) fix(x, y, null);
    const next = corners[i + 1];
    if (!next) break;
    const d = Math.hypot(next[0] - x, next[1] - y), dir = (Math.atan2(next[0] - x, next[1] - y) * 180) / Math.PI;
    for (let s = 1.25; s <= d; s += 1.25) fix(x + ((next[0] - x) * s) / d, y + ((next[1] - y) * s) / d, dir);
    length += d; moving += d / 1.25;
  }
  return { trace, plain, length, moving, end: t };
}
const LOOP: Array<[number, number]> = [[0, 0], [100, 0], [100, 60], [40, 60], [40, 20], [0, 20], [0, 0]];

describe('a recorded walk', () => {
  it('measures a site walk with stops, where the plain sum of the fixes does not', () => {
    const rows = [2, 3, 5].flatMap((sigma) => [1, 2, 3, 4, 5, 6].map((seed) => { const w = walk(LOOP, { sigma, seed, stop: 60 }), s = w.trace.stats(w.end); return { sigma, d: s.distance / w.length, m: s.moving / w.moving, plain: w.plain / w.length, v: s.speed }; }));
    if (process.env.SHOW) for (const r of rows) console.log(r.sigma, r.d.toFixed(2), r.m.toFixed(2), r.plain.toFixed(2), r.v?.toFixed(2));
    for (const r of rows) { expect(Math.abs(r.d - 1)).toBeLessThan(0.2); if (r.sigma === 5) expect(r.v).toBeNull(); else { expect(r.v!).toBeGreaterThan(1); expect(r.v!).toBeLessThan(1.4); } }
    expect(rows.filter((r) => r.sigma === 5).every((r) => r.plain > 1.4)).toBe(true);
  });
  it('hardly counts standing still', () => {
    for (const seed of [1, 2, 3, 4]) { const w = walk([[0, 0]], { sigma: 3, seed, stop: 600 }), s = w.trace.stats(w.end); if (process.env.SHOW) console.log('still', s.distance, w.plain); expect(s.distance).toBeLessThan(w.plain * 0.2); }
  });
  it('compares the compass with the direction of walking, also around north', () => {
    const s = (heading: number) => { const w = walk([[0, 0], [0, 200], [150, 200], [150, 0]], { sigma: 2, seed: 7, heading }); return w.trace.stats(w.end); };
    expect(Math.abs(s(3).compass! - 3)).toBeLessThan(5);
    expect(Math.abs(turn(170, s(170).compass!))).toBeLessThan(6);
    expect(s(3).compassSpread!).toBeLessThan(12);
    expect(new Trace().stats(0).compass).toBeNull();
  });
  const fix = (x: number, s: number, acc = 4) => ({ lat: LAT, lon: LON + x / KX, acc, t: 1e12 + s * 1000 });
  it('breaks the line at a hole and does not count the metres across it; a phone that says nothing while it lies still is no hole', () => {
    const t = new Trace();
    for (let s = 0; s <= 10; s++) t.add(fix(s * 1.2, s));
    const before = t.stats(1e12 + 10000).distance;
    t.add(fix(80, 70));
    expect(t.parts).toHaveLength(2);
    expect(t.stats(1e12 + 70000)).toMatchObject({ distance: before, gaps: 1, longestGap: 60 });
    t.add(fix(81, 130));
    expect(t.stats(1e12 + 130000).gaps).toBe(1);
  });
  it('leaves out a jump and a poor fix, and believes a jump that stays', () => {
    const t = new Trace();
    for (let s = 0; s <= 10; s++) t.add(fix(s * 1.2, s));
    const d = t.stats(0).distance;
    t.add(fix(300, 11)); t.add(fix(900, 12, 120)); t.add(fix(14, 13));
    expect(t.stats(0)).toMatchObject({ jumps: 1, poor: 1, gaps: 0 });
    expect(t.stats(0).distance - d).toBeLessThan(8);
    for (let s = 14; s < 17; s++) t.add(fix(300, s));
    expect(t.stats(0)).toMatchObject({ jumps: 4, gaps: 1 });
    expect(t.stats(0).distance).toBeLessThan(25);
  });
  it('does not count while paused', () => {
    const t = new Trace();
    for (let s = 0; s <= 10; s++) t.add(fix(s * 1.2, s));
    t.pause(1e12 + 10000);
    const a = t.stats(1e12 + 99000);
    t.add(fix(40, 60)); t.resume(1e12 + 100000); t.add(fix(90, 101)); t.add(fix(90, 111));
    const b = t.stats(1e12 + 111000);
    expect(b.distance).toBe(a.distance);
    expect([a.elapsed, b.elapsed, b.gaps, t.parts.length]).toEqual([10, 21, 0, 2]);
  });
  it('says how far and which way', () => {
    expect(wayText(wayTo({ x: 0, y: 0 }, { x: 9.3, y: -9.4 }))).toBe('13.2 m SE');
    expect(wayText(wayTo({ x: 0, y: 0 }, { x: -1, y: 150 }))).toBe('150 m N');
    const t = new Trace();
    for (let s = 0; s < 5; s++) t.add(fix(s % 2 ? 2 : 0, s));
    expect(t.here()!.x).toBeCloseTo(0.8, 1);
  });
  it('gives the distance by the speed the phone tells, when it tells one', () => {
    const t = new Trace();
    for (let s = 0; s <= 100; s++) t.add({ ...fix(s * 1.2, s), speed: 1.2 });
    expect(t.stats(0).bySpeed).toBeCloseTo(120, 0);
    expect(walk(LOOP, { sigma: 2, seed: 1 }).trace.stats(0).bySpeed).toBeNull();
  });
  it('gives out no place on Earth', () => {
    const { trace, end } = walk(LOOP, { sigma: 2, seed: 1 });
    expect(JSON.stringify([trace, trace.parts, trace.now, trace.stats(end)])).not.toMatch(/"(lat|lon)"|\b49\.1|\b8\.43/);
  });
});
