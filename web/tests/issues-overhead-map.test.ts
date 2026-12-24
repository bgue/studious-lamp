// The overhead plan as the model seen from above, and the walk on the live page: the hull of an element and its simplification, the painter
// order and shading, the caps, the course from successive fixes (jitter, smoothing), the direction funnel (width, inside or not, wraparound at 0 and 360),
// the pin clusters, and a page that makes no network request. The page's own maths is evaluated from the very text it runs.
import { funnelHalf, funnelSvg, inFunnel } from '../src/field/funnel';
import { wayText } from '../src/field/trace';
import { describe, expect, it } from 'vitest';
import { convexHull, hullsFromVertices, outlineOf, simplifyHull } from '../src/issues/overheadHull';
import { prepareFootprints } from '../src/issues/overheadFootprints';
import { buildShapes, SHAPE_BANDS } from '../src/issues/overheadShapes';
import { GPS_MATH_JS, contentSecurityPolicy, geoOf } from '../src/issues/overheadGps';
import { buildOverhead, plainIssueSet } from '../src/issues/overheadModel';
import type { OverheadSource } from '../src/issues/overheadModel';
import { buildOverheadHtml, buildOverheadSvg } from '../src/issues/overheadSvg';
import { georefFromSite } from '../src/map/geo';
import type { ElementRecord, SceneModel } from '../src/types';
import { topic } from './field-helpers-a';

const area = (p: readonly number[]): number => {
  let a = 0;
  for (let i = 0; i < p.length; i += 2) { const j = (i + 2) % p.length; a += p[i]! * p[j + 1]! - p[j]! * p[i + 1]!; }
  return Math.abs(a) / 2;
};
const disc = (cx: number, cy: number, r: number, n = 64): number[] => Array.from({ length: n * 2 }, (_, k) => (k % 2 ? cy + r * Math.sin(((k >> 1) / n) * 2 * Math.PI) : cx + r * Math.cos(((k >> 1) / n) * 2 * Math.PI)));

describe('hull and simplification', () => {
  it('takes the convex hull, counter-clockwise, and drops interior and collinear points', () => {
    const h = convexHull([0, 0, 4, 0, 4, 4, 0, 4, 2, 2, 2, 0, 1, 3]);
    expect(h.length).toBe(8);
    expect(area(h)).toBeCloseTo(16, 9);
    // counter-clockwise: the signed area is positive
    let s = 0;
    for (let i = 0; i < h.length; i += 2) { const j = (i + 2) % h.length; s += h[i]! * h[j + 1]! - h[j]! * h[i + 1]!; }
    expect(s).toBeGreaterThan(0);
  });

  it('turns a cylinder into a disc of at most 24 points that keeps its area', () => {
    const c = disc(10, 20, 3, 96);
    const o = outlineOf(c);
    expect(o.length / 2).toBeLessThanOrEqual(24);
    expect(o.length / 2).toBeGreaterThanOrEqual(12);
    expect(area(o) / (Math.PI * 9)).toBeGreaterThan(0.95);
    // every point is still on the circle
    for (let i = 0; i < o.length; i += 2) expect(Math.hypot(o[i]! - 10, o[i + 1]! - 20)).toBeCloseTo(3, 6);
    expect(simplifyHull(c, 8).length / 2).toBe(8);
    expect(simplifyHull([0, 0, 1, 0, 1, 1, 0, 1], 24)).toEqual([0, 0, 1, 0, 1, 1, 0, 1]);
  });

  it('keeps a rotated pipe as a thin strip and the corners of a box', () => {
    const a = Math.PI / 6;
    const pts: number[] = [];
    for (const [x, y] of [[0, 0], [10, 0], [10, 0.2], [0, 0.2], [5, 0.1]] as const) pts.push(x * Math.cos(a) - y * Math.sin(a), x * Math.sin(a) + y * Math.cos(a));
    const o = outlineOf(pts);
    expect(o.length).toBe(8);
    expect(area(o)).toBeCloseTo(2, 6);
  });

  it('has no outline for points on a line, and thins big meshes without losing the hull', () => {
    expect(outlineOf([0, 0, 1, 1, 2, 2, 3, 3])).toEqual([]);
    const many: number[] = [];
    for (let i = 0; i < 20000; i++) many.push(Math.cos(i) * 5 * Math.sqrt((i % 97) / 97), Math.sin(i) * 5 * Math.sqrt((i % 97) / 97));
    many.push(...disc(0, 0, 5, 200));
    const o = outlineOf(many);
    expect(o.length / 2).toBeLessThanOrEqual(24);
    expect(area(o) / (Math.PI * 25)).toBeGreaterThan(0.93);
  });

  it('reads vertices in the viewer frame: the plan point is (x, -z), one outline per element', () => {
    // element 0: a box from x 0..4, z 0..-2 (plan y 0..2) at height 0..1; element 1: no vertices
    const pos: number[] = [];
    for (const [x, z] of [[0, 0], [4, 0], [4, -2], [0, -2]] as const) pos.push(x, 0, z, x, 1, z);
    const h = hullsFromVertices(pos, [0, 8, 8, 0]);
    expect(h.n).toBe(2);
    expect([...h.start]).toEqual([0, 4, 4]);
    expect(area([...h.pts])).toBeCloseTo(8, 5);
    expect([...h.pts].filter((_, i) => i % 2 === 1).every((y) => y >= -1e-6 && y <= 2 + 1e-6)).toBe(true);
  });
});

// ---------------------------------------------------------------- shapes

const el = (id: number, ifcClass: string, b: [number, number, number, number, number, number], color: [number, number, number, number] = [0.5, 0.6, 0.7, 1]): ElementRecord =>
  ({ id, globalId: `G${String(id).padStart(21, '0')}`, ifcClass, name: `E${id}`, storey: null, color, bounds: b } as unknown as ElementRecord);
/** Viewer bounds for an IFC box (x0, y0, z0, x1, y1, z1), zero shift. */
const vb = (x0: number, y0: number, z0: number, x1: number, y1: number, z1: number): [number, number, number, number, number, number] => [x0, z0, -y1, x1, z1, -y0];
const lum = (hex: string): number => { const n = parseInt(hex.slice(1), 16); return ((n >> 16) & 255) + ((n >> 8) & 255) + (n & 255); };

describe('the shapes of the plan', () => {
  const els = [
    el(0, 'IfcSlab', vb(0, 0, -0.3, 100, 100, 0)), // paving at grade
    el(1, 'IfcPump', vb(10, 10, 0, 14, 14, 1)),
    el(2, 'IfcTank', vb(40, 40, 0, 50, 50, 8)), // high
    el(3, 'IfcRoof', vb(8, 8, 3, 30, 30, 3.3)), // a roof over the pump, drawn later although it comes after in id order only by height
    el(4, 'IfcWall', vb(60, 60, 0, 61, 80, 3)),
    el(5, 'IfcWall', vb(60, 60, 0, 61, 80, 3)), // equal outline
    el(6, 'IfcPump', vb(70, 70, 0, 70.001, 70.001, 1)), // under a pixel
  ];
  const plan = prepareFootprints(els, [0, 0, 0]);
  const r = buildShapes(plan, null, [0, 0, 0], [0, 0, 100, 100], () => true);

  it('paints from the lowest top to the highest, so that higher things cover lower ones', () => {
    const bands = r.shapes.groups.map((g) => g.band);
    expect(bands).toEqual([...bands].sort((a, b) => a - b));
    expect(bands[0]).toBe(-1); // grade paving first
    const tank = r.shapes.groups.findIndex((g) => g.polys.join().includes('40,40,50,40'));
    const pump = r.shapes.groups.findIndex((g) => g.polys.join().includes('10,10,14,10'));
    expect(tank).toBeGreaterThan(pump);
    expect(r.shapes.groups[tank]!.band).toBeGreaterThan(r.shapes.groups[pump]!.band);
  });

  it('shades by height (higher is lighter), outlines darker than the fill, and draws paving at grade very light without an outline', () => {
    const same = buildShapes(prepareFootprints([el(0, 'IfcPump', vb(0, 0, 0, 5, 5, 1)), el(1, 'IfcPump', vb(10, 0, 0, 15, 5, 9))], [0, 0, 0]), null, [0, 0, 0], [0, 0, 20, 5], () => true).shapes;
    expect(same.groups.length).toBe(2);
    expect(lum(same.groups[1]!.fill)).toBeGreaterThan(lum(same.groups[0]!.fill));
    for (const g of same.groups) expect(lum(g.stroke)).toBeLessThan(lum(g.fill));
    const grade = r.shapes.groups[0]!;
    expect(grade.stroke).toBe('');
    expect(grade.alpha).toBeLessThan(1);
    expect(lum(grade.fill)).toBeGreaterThan(lum(r.shapes.groups[1]!.fill));
  });

  it('draws equal outlines once, leaves out what is under a pixel, and counts what it did', () => {
    expect(r.stats).toMatchObject({ input: 7, tiny: 1, duplicate: 1, drawn: 5, small: 0 });
    expect(r.shapes.groups.reduce((a, g) => a + g.count, 0)).toBe(5);
    expect(SHAPE_BANDS).toBeGreaterThan(8);
  });

  it('uses the hull of an element when there is one and the bounds rectangle when not', () => {
    const e = [el(0, 'IfcColumn', vb(0, 0, 0, 4, 4, 3))];
    const pl = prepareFootprints(e, [100, 200, 0]);
    const circle = outlineOf(disc(2, -2, 2, 48)); // viewer frame (x, -z): z = 2 -> y = -2 ... the plan y is +z flipped, shift adds (100, 200)
    const h = { n: 1, start: Uint32Array.from([0, circle.length / 2]), pts: Float32Array.from(circle) };
    const withHull = buildShapes(pl, h, [100, 200, 0], [100, 200, 104, 204], () => true).shapes.groups[0]!;
    expect(withHull.polys[0]).toBe(circle.length / 2);
    expect(withHull.polys[1]).toBeCloseTo(circle[0]! + 100, 3);
    const rect = buildShapes(pl, null, [100, 200, 0], [100, 200, 104, 204], () => true).shapes.groups[0]!;
    expect(rect.polys.slice(0, 9)).toEqual([4, 100, 200, 104, 200, 104, 204, 100, 204]);
  });

  it('keeps the cap: the smallest parts go first, and the largest stay', () => {
    const many: ElementRecord[] = [];
    for (let i = 0; i < 3000; i++) many.push(el(i, 'IfcPump', vb((i % 60) * 10, Math.floor(i / 60) * 10, 0, (i % 60) * 10 + 1 + (i % 7), Math.floor(i / 60) * 10 + 2, 1 + (i % 5))));
    many.push(el(3000, 'IfcTank', vb(0, 0, 0, 300, 300, 2)));
    const pl = prepareFootprints(many, [0, 0, 0]);
    const out = buildShapes(pl, null, [0, 0, 0], [0, 0, 600, 500], () => true, { maxRects: 500 });
    expect(out.stats.drawn).toBeLessThanOrEqual(500);
    expect(out.stats.small).toBeGreaterThan(2000);
    expect(out.shapes.groups.some((g) => g.polys.join().includes('300'))).toBe(true);
  });
});

// ---------------------------------------------------------------- the page's maths
interface Course { ax: number; ay: number; vx: number; vy: number; brg: number | null; t: number; n: number }
interface Cl { x: number; y: number; ns: number[]; same: boolean }
const XG = new Function(`${GPS_MATH_JS}; return XG;`)() as {
  angDiff(a: number, b: number): number; fmtWay(m: number): string; funnelHalf(a: number | null): number; inFunnel(h: number, b: number, half: number): boolean; funnelSvg(half: number, inside: boolean): string; smoothHeading(h: number | null, to: number, ms: number): number; courseStep(s: Course | null, e: number, n: number, acc: number, t: number): Course;
  upRotation(h: number, north: number): number; easeAngle(c: number, t: number, k: number): number;
  cluster(ps: Array<{ n: number; x: number; y: number }>, r: number, ex: number | null): { clusters: Cl[]; singles: number[] };
  pie(cols: string[], r: number): string;
};

describe('the course from successive fixes', () => {
  const walk = (pts: Array<[number, number, number]>): Course | null => pts.reduce<Course | null>((s, [e, n, acc], i) => XG.courseStep(s, e, n, acc, i * 1000), null);

  it('has no course from one fix, and ignores jitter under 2.5 m and under the accuracy radius', () => {
    expect(walk([[0, 0, 4]])!.brg).toBeNull();
    const jit = walk([[0, 0, 3], [1, 1, 3], [-1, 1.5, 3], [1.2, -1, 3], [0.5, 2, 3]]);
    expect(jit!.brg).toBeNull();
    // 6 m of movement with an accuracy radius of 10 m is still noise
    expect(walk([[0, 0, 10], [4, 4, 10]])!.brg).toBeNull();
    // 6 m with 4 m accuracy is a step
    expect(walk([[0, 0, 4], [0, 6, 4]])!.brg).toBeCloseTo(0, 6);
  });

  it('gives the bearing of a straight walk (north, east, south-west)', () => {
    expect(walk([[0, 0, 3], [0, 4, 3], [0, 8, 3]])!.brg).toBeCloseTo(0, 6);
    expect(walk([[0, 0, 3], [5, 0, 3]])!.brg).toBeCloseTo(90, 6);
    expect(walk([[0, 0, 3], [-4, -4, 3]])!.brg).toBeCloseTo(225, 6);
  });

  it('smooths: a sharp turn moves the course part of the way, then settles; a jittery fix does not move it', () => {
    let s: Course | null = walk([[0, 0, 3], [0, 4, 3], [0, 8, 3]]);
    s = XG.courseStep(s, 4, 8, 3, 5000); // one step east
    expect(s.brg!).toBeGreaterThan(10);
    expect(s.brg!).toBeLessThan(80);
    const turned = s.brg!;
    s = XG.courseStep(s, 4.5, 8.5, 3, 6000); // jitter: ignored
    expect(s.brg).toBe(turned);
    for (let i = 1; i <= 5; i++) s = XG.courseStep(s, 4 + 4 * i, 8, 3, 6000 + i * 1000);
    expect(s.brg!).toBeGreaterThan(80);
    expect(s.brg!).toBeLessThanOrEqual(90.0001);
  });

  it('smooths across north without going the long way round (350 then 10 stays near 0)', () => {
    const a = Math.PI / 18;
    let s = walk([[0, 0, 3], [-4 * Math.sin(a), 4 * Math.cos(a), 3]]);
    expect(s!.brg!).toBeCloseTo(350, 4);
    s = XG.courseStep(s, -4 * Math.sin(a) + 4 * Math.sin(a), 4 * Math.cos(a) + 4 * Math.cos(a), 3, 3000);
    const b = s.brg!;
    expect(b > 340 || b < 20).toBe(true);
  });
});

describe('the direction funnel', () => {
  it('is the signed angle from the way you face to the target, wrapping at 0 and 360', () => {
    expect(XG.angDiff(350, 10)).toBeCloseTo(20, 9);
    expect(XG.angDiff(10, 350)).toBeCloseTo(-20, 9);
    expect(XG.angDiff(0, 180)).toBe(180);
    expect(XG.angDiff(180, 0)).toBe(180);
    expect(XG.angDiff(90, 90)).toBe(0);
    expect(XG.angDiff(359, 1)).toBeCloseTo(2, 9);
    expect(XG.angDiff(720 + 5, 20)).toBeCloseTo(15, 9);
  });

  it('is as wide as the compass is unsure, and knows what is inside, also across north', () => {
    expect([null, -1, 5, 30, 90].map((a) => XG.funnelHalf(a))).toEqual([25, 25, 18, 30, 45]);
    expect(XG.inFunnel(350, 10, 25)).toBe(true);
    expect(XG.inFunnel(10, 350, 18)).toBe(false);
    expect(XG.inFunnel(0, 180, 45)).toBe(false);
  });
  it('is the same as on the phone test page', () => {
    for (const half of [18, 25, 45]) for (const inside of [true, false]) expect(XG.funnelSvg(half, inside)).toBe(funnelSvg(half, inside));
    for (const a of [null, -1, 0, 18, 33.3, 60]) expect(XG.funnelHalf(a)).toBe(funnelHalf(a));
    for (let h = 0; h < 360; h += 13) for (let b = 0; b < 360; b += 17) expect(XG.inFunnel(h, b, 25)).toBe(inFunnel(h, b, 25));
    for (const m of [0, 13.24, 99.94, 100, 640]) expect(XG.fmtWay(m)).toBe(wayText({ d: m, b: 0 }).replace(/ N$/, ''));
  });
  it('steadies the compass: a first reading at once, a trembling damped, the short way round north', () => {
    expect(XG.smoothHeading(null, 300, 0)).toBe(300);
    expect(XG.smoothHeading(90, 100, 16)).toBeLessThan(92);
    expect(XG.smoothHeading(90, 100, 2000)).toBeCloseTo(100, 3);
    // two thirds of the ten degrees over north
    expect(XG.smoothHeading(355, 5, 120)).toBeCloseTo(1.3, 1);
  });

  it('turns the map so that the heading is up (north up at heading 0 and no true-north offset)', () => {
    expect(XG.upRotation(0, 0)).toBe(0);
    expect(XG.upRotation(90, 0)).toBeCloseTo(-90, 9); // facing east: the map turns anticlockwise by 90
    expect(XG.upRotation(270, 0)).toBeCloseTo(90, 9);
    expect(XG.upRotation(10, 20)).toBeCloseTo(10, 9); // the plan's up is 20 degrees from north
    expect(XG.easeAngle(350, 10, 0.5)).toBeCloseTo(360, 9);
  });
});

describe('pin clusters', () => {
  const pins = [
    { n: 1, x: 0, y: 0 }, { n: 2, x: 3, y: 0 }, { n: 3, x: 0, y: 4 }, // close: one cluster of 3
    { n: 4, x: 100, y: 100 }, // alone
    { n: 5, x: 200, y: 0 }, { n: 6, x: 200, y: 0 }, // at one point
  ];
  it('merges pins closer than the radius, with the counts, and leaves the far ones alone', () => {
    const r = XG.cluster(pins, 10, null);
    expect(r.clusters.map((c) => c.ns)).toEqual([[1, 2, 3], [5, 6]]);
    expect(r.singles).toEqual([4]);
    expect(r.clusters[0]!.x).toBeCloseTo(1, 9);
    expect(r.clusters[0]!.y).toBeCloseTo(4 / 3, 9);
    expect(r.clusters.reduce((a, c) => a + c.ns.length, 0) + r.singles.length).toBe(pins.length);
  });
  it('flags pins at one point, which share a list rather than a zoom', () => {
    const r = XG.cluster(pins, 10, null);
    expect(r.clusters.map((c) => c.same)).toEqual([false, true]);
    expect(XG.cluster(pins, 0.01, null).clusters.map((c) => c.ns)).toEqual([[5, 6]]);
  });
  it('zooming in (a smaller radius) splits them', () => {
    expect(XG.cluster(pins, 3.5, null).clusters.map((c) => c.ns)).toEqual([[1, 2], [5, 6]]);
    expect(XG.cluster(pins, 1, null).clusters.map((c) => c.ns)).toEqual([[5, 6]]);
    expect(XG.cluster(pins, 1, null).singles).toEqual([1, 2, 3, 4]);
  });
  it('keeps the selected pin out of every cluster', () => {
    const r = XG.cluster(pins, 10, 2);
    expect(r.clusters.map((c) => c.ns)).toEqual([[1, 3], [5, 6]]);
    expect(r.singles).not.toContain(2);
    expect(r.clusters.every((c) => !c.ns.includes(2))).toBe(true);
    // a pair that loses its partner is no cluster
    expect(XG.cluster([{ n: 1, x: 0, y: 0 }, { n: 2, x: 1, y: 0 }], 10, 2).clusters).toEqual([]);
  });
  it('draws a pie by colour: one disc for one colour, slices for several, the majority first', () => {
    expect(XG.pie(['#111111', '#111111'], 15)).toBe('<circle r="15" fill="#111111"/>');
    const p = XG.pie(['#111111', '#222222', '#222222'], 15);
    expect(p.match(/<path/g)!.length).toBe(2);
    expect(p.indexOf('#222222')).toBeLessThan(p.indexOf('#111111'));
    expect(XG.pie(['#1', '#2', '#3', '#4', '#5', '#6'], 15).match(/<path/g)!.length).toBe(4);
  });
});

// ---------------------------------------------------------------- no network

describe('a page that makes no network request', () => {
  const sc = { schema: 'xray-model/1', units: 'm', originShift: [20, 15, 0], storeys: [], elements: [el(0, 'IfcSlab', vb(0, 0, 0, 40, 30, 0.3)), el(1, 'IfcPump', vb(5, 5, 0.3, 8, 8, 2))], relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map() } as unknown as SceneModel;
  const topics = [topic({ pinNumber: 1, title: 'A', topicType: 'Punch', pin: { position: [5, 5, 1] } }), topic({ pinNumber: 2, title: 'B', topicType: 'RFI', pin: { position: [5.1, 5, 1] } })];
  const g = georefFromSite({ lat: 49.1, lon: 8.43, trueNorth: 12 }, [20, 15, 0])!;
  const src: OverheadSource = { modelName: 'Haus.ifc', scene: sc, partition: null, box: null, issues: () => plainIssueSet(topics, sc), isPrivate: () => false, people: false, numberOf: (t) => t.pinNumber ?? 0, georef: g, geoStatus: 'From IfcSite' };
  const d = buildOverhead(src, { region: { kind: 'model' }, filter: false, date: new Date('2026-12-04T10:00:00Z') });
  const html = buildOverheadHtml(d, { gps: true });

  it('has a CSP that allows nothing from outside and no basemap', () => {
    const csp = contentSecurityPolicy();
    expect(csp).toContain("default-src 'none'");
    expect(csp).toContain("connect-src 'none'");
    expect(csp).toContain('img-src data:');
    expect(csp).not.toMatch(/https?:|\*/);
    expect(html).toContain(`content="${csp}"`);
    expect(html).not.toMatch(/xo-tiles|tile\.openstreetmap|arcgisonline|basemap/i);
  });

  it('names no http(s) address except the SVG namespace and the maps-app links that open only when tapped', () => {
    const urls = new Set((html.match(/https?:\/\/[^\s"'<>)]+/g) ?? []).map((u) => new URL(u).host));
    expect([...urls].sort()).toEqual(['maps.apple.com', 'www.google.com', 'www.w3.org']);
    // none of them is loaded: no src, no url(), no import, no fetch
    // the field runtime decodes the user's own photo from a data: URL (n.src); its network ban is in field-runtime.test.ts
    const bare = html.replace(/<script id="xf-runtime">[\s\S]*?<\/script>/, '').replace(/<a [^>]*>/g, '<a>');
    expect(bare).not.toMatch(/(?<![\w-])src\s*=|(?<![A-Za-z])url\(|@import|<link|<img|<iframe|<image\b|\bfetch\(|XMLHttpRequest|sendBeacon/);
    const standalone = buildOverheadSvg(d);
    expect(standalone.replace(/xmlns="http:\/\/www\.w3\.org\/2000\/svg"/, '')).not.toMatch(/https?:/);
    expect(geoOf(g, [20, 15], 'x').lat).toBe(g.lat);
  });

  it('puts the plan, the compass, the trail and the clusters in the page', () => {
    for (const id of ['xo-rose', 'xo-hup', 'xo-compass', 'xo-nav-turn', 'xo-cl']) expect(html).toContain(`id="${id}"`);
    expect(html).toContain('class="xo-f');
    expect(html).toMatch(/TRAIL_MAX=30/);
    expect(html).toContain('memory only');
  });
});
