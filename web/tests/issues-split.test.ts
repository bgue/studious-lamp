// The split screen of the overhead plan and the 3D view, the pin groups and the 3D pictures of the HTML export: layout state, camera glyph,
// framing, look-from-here, centring, the shared clustering (and its twin in the page), the size budget, the page with pictures, the operator.
import { storedKey } from '../src/settings/stored';
import { describe, expect, it } from 'vitest';
import { GPS_MATH_JS } from '../src/issues/overheadGps';
import { buildOverhead, plainIssueSet } from '../src/issues/overheadModel';
import type { OverheadSource } from '../src/issues/overheadModel';
import { buildOverheadHtml } from '../src/issues/overheadSvg';
import { bubbleRadius, groupPins, pieSvg } from '../src/issues/pinCluster';
import {
  AREA_BUDGET, SHOTS_BUDGET, SHOT_LADDER, ShotBudget, estimateShot, firstStep, planShots, sizeText,
} from '../src/issues/overheadShots';
import { hasShots } from '../src/issues/overheadShotsPage';
import {
  DEFAULT_RATIO, MAX_RATIO, MIN_RATIO, RATIO_PATH, cameraGlyph, centreOn, clampRatio, elementFrameRadius, frameDistance, framingBox, hfovOf,
  loadRatio, lookFromHere, orientationFor, planToViewer, ratioFromPointer, saveRatio, splitRects, viewerToPlan,
} from '../src/issues/splitMath';
import { issuesSplit } from '../src/issues/pinOpsImpl';
import { ISSUE_OPS } from '../src/issues/ops';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { ElementRecord, SceneModel } from '../src/types';
import type { OpContext } from '../src/ops/types';
import { createServices } from '../src/ops/services';
import { topic } from './field-helpers-a';

// ---------------------------------------------------------------- layout

describe('split layout state', () => {
  it('clamps the ratio to 0.2 .. 0.8 and falls back for rubbish', () => {
    expect(clampRatio(0.05)).toBe(MIN_RATIO);
    expect(clampRatio(0.95)).toBe(MAX_RATIO);
    expect(clampRatio(0.5)).toBe(0.5);
    expect(clampRatio(NaN)).toBe(DEFAULT_RATIO);
    expect(clampRatio(Infinity)).toBe(DEFAULT_RATIO);
  });
  it('is side by side on a desktop and stacked on a phone or a narrow window', () => {
    expect(orientationFor(1500)).toBe('side');
    expect(orientationFor(701)).toBe('side');
    expect(orientationFor(700)).toBe('stack');
    expect(orientationFor(390)).toBe('stack');
  });
  it('divides the stage: 3D left or top, a divider, the plan the rest, nothing lost or overlapping', () => {
    const a = splitRects(1000, 600, 0.6, 'side');
    expect(a.three).toMatchObject({ x: 0, y: 0, h: 600 });
    expect(a.three.w + a.divider.w + a.plan.w).toBe(1000);
    expect(a.plan.x).toBe(a.three.w + a.divider.w);
    const b = splitRects(390, 800, 0.5);
    expect(b.orientation).toBe('stack');
    expect(b.three.h + b.divider.h + b.plan.h).toBe(800);
    expect(b.plan.y).toBe(b.three.h + b.divider.h);
    expect(splitRects(1000, 600, 5, 'side').three.w).toBe(Math.round(992 * MAX_RATIO));
  });
  it('turns a pointer position into a ratio along the right axis', () => {
    expect(ratioFromPointer(300, 10, 1000, 600, 'side')).toBeCloseTo(0.3);
    expect(ratioFromPointer(10, 450, 1000, 600, 'stack')).toBeCloseTo(0.75);
    expect(ratioFromPointer(5, 5, 1000, 600, 'side')).toBe(MIN_RATIO);
  });
  it('remembers the ratio per browser and survives storage that throws or holds rubbish', () => {
    const mem = new Map<string, string>();
    const store = { getItem: (k: string) => mem.get(k) ?? null, setItem: (k: string, v: string) => void mem.set(k, v) };
    expect(loadRatio(store)).toBe(DEFAULT_RATIO);
    expect(saveRatio(store, 0.42)).toBe(true);
    expect(mem.get(storedKey(RATIO_PATH))).toBe('0.42');
    expect(loadRatio(store)).toBe(0.42);
    mem.set(storedKey(RATIO_PATH), '9');
    expect(loadRatio(store)).toBe(MAX_RATIO);
    mem.set(storedKey(RATIO_PATH), 'abc');
    expect(loadRatio(store)).toBe(DEFAULT_RATIO);
    const bad = { getItem: () => { throw new Error('blocked'); }, setItem: () => { throw new Error('blocked'); } };
    expect(loadRatio(bad)).toBe(DEFAULT_RATIO);
    expect(saveRatio(bad, 0.5)).toBe(false);
    expect(saveRatio(null, 0.5)).toBe(false);
  });
});

// ---------------------------------------------------------------- frames, glyph, framing

describe('frames and the camera glyph', () => {
  const shift = [100, 200, 5];
  it('maps the viewer frame to the plan and back', () => {
    const v = planToViewer(110, 230, 8, shift);
    expect(v).toEqual([10, 3, -30]);
    expect(viewerToPlan(v, shift)).toEqual([110, 230]);
  });
  it('puts the glyph at the eye and turns it to the way the camera looks (clockwise from north)', () => {
    // viewer -Z is IFC +Y (north): looking along -Z is heading 0, along +X is 90
    const north = cameraGlyph([0, 2, 0], [0, 0, -1], [0, 1, 0], 50, 1.6, [0, 0, 0], 10);
    expect(north.headingDeg).toBeCloseTo(0);
    expect([north.x, north.y]).toEqual([0, 0]);
    const east = cameraGlyph([5, 2, -5], [1, 0, 0], [0, 1, 0], 50, 1.6, [0, 0, 0], 10);
    expect(east.headingDeg).toBeCloseTo(90);
    expect([east.x, east.y]).toEqual([5, 5]);
    const south = cameraGlyph([0, 2, 0], [0, 0, 1], [0, 1, 0], 50, 1.6, [0, 0, 0], 10);
    expect(south.headingDeg).toBeCloseTo(180);
  });
  it('draws a cone of the horizontal field of view with the apex at the eye', () => {
    const g = cameraGlyph([0, 2, 0], [0, 0, -1], [0, 1, 0], 50, 1.6, [0, 0, 0], 10);
    expect(g.hfovDeg).toBeCloseTo(hfovOf(50, 1.6), 5);
    expect(g.hfovDeg).toBeGreaterThan(50);
    const [apex, l, r] = g.cone;
    expect(apex).toEqual([0, 0]);
    expect(Math.hypot(l[0], l[1])).toBeCloseTo(10);
    expect(Math.hypot(r[0], r[1])).toBeCloseTo(10);
    expect(l[0]).toBeLessThan(0);
    expect(r[0]).toBeGreaterThan(0);
    expect(l[1]).toBeGreaterThan(0);
  });
  it('takes the heading from the screen up when the camera looks straight down', () => {
    const down = cameraGlyph([0, 50, 0], [0, -1, 0], [1, 0, 0], 50, 1, [0, 0, 0], 10);
    expect(down.headingDeg).toBeCloseTo(90);
    const plan = cameraGlyph([0, 50, 0], [0, -1, 0], [0, 0, -1], 50, 1, [0, 0, 0], 10);
    expect(plan.headingDeg).toBeCloseTo(0);
  });
  it('honours the origin shift', () => {
    const g = cameraGlyph([1, 2, -3], [0, 0, -1], [0, 1, 0], 50, 1, shift, 5);
    expect([g.x, g.y]).toEqual([101, 203]);
  });
});

describe('framing', () => {
  it('sizes the distance from the element: half its diagonal with a margin, between 1.2 and 12 m', () => {
    expect(elementFrameRadius(0.1)).toBe(1.2);
    expect(elementFrameRadius(4)).toBeCloseTo(2.3);
    expect(elementFrameRadius(100)).toBe(12);
    expect(elementFrameRadius(null)).toBe(4);
  });
  it('frames a small element, and the pin point when the element is huge or absent', () => {
    const small = framingBox([5, 1, 5], [4, 0, 4, 6, 2, 6]);
    expect(small.radius).toBeCloseTo(elementFrameRadius(Math.hypot(2, 2, 2)));
    expect((small.box[0] + small.box[3]) / 2).toBeCloseTo(5);
    const slab = framingBox([5, 1, 5], [-100, 0, -100, 100, 1, 100]);
    expect(slab.radius).toBe(5);
    expect(slab.box).toEqual([0, -4, 0, 10, 6, 10]);
    const none = framingBox([5, 1, 5], null);
    expect(none.radius).toBe(4);
  });
  it('turns a radius into a distance for the field of view and the aspect', () => {
    const wide = frameDistance(2, 50, 2);
    const tall = frameDistance(2, 50, 0.5);
    expect(tall).toBeGreaterThan(wide);
    expect(frameDistance(4, 50, 1.6)).toBeCloseTo(2 * frameDistance(2, 50, 1.6));
  });
  it('puts the eye at the plan point, at eye height above the floor, looking at the pin', () => {
    const shift = [10, 20, 3];
    const r = lookFromHere([15, 28], 1, 1.6, [2, 3.5, -5], shift);
    expect(r.position).toEqual([5, 1 + 1.6 - 3, -8]);
    expect(r.target).toEqual([2, 3.5, -5]);
  });
});

describe('centring the plan', () => {
  it('centres on the pin without changing the zoom when it is in view', () => {
    const v = centreOn({ cx: 0, cy: 0, s: 0.1 }, 3, 2, 800, 600);
    expect(v).toEqual({ cx: 3, cy: -2, s: 0.1 });
  });
  it('widens the view only when the pin was outside it, so the old middle stays in sight', () => {
    const v = centreOn({ cx: 0, cy: 0, s: 0.1 }, 200, 0, 800, 600);
    expect(v.cx).toBe(200);
    expect(v.s).toBeGreaterThan(0.1);
    expect(Math.abs(v.cx - 0) / v.s).toBeLessThan(800 / 2);
  });
});

// ---------------------------------------------------------------- groups

const XG = new Function(`${GPS_MATH_JS}; return XG;`)() as {
  cluster(ps: Array<{ n: number; x: number; y: number }>, r: number, ex: number | null): { clusters: Array<{ x: number; y: number; ns: number[]; same: boolean }>; singles: number[] };
  pie(cols: string[], r: number): string;
};

describe('pin groups', () => {
  const pts = [
    { n: 1, x: 0, y: 0, c: '#a' }, { n: 2, x: 1, y: 0.5, c: '#a' }, { n: 3, x: 1.5, y: 1, c: '#b' }, // one chain
    { n: 4, x: 20, y: 20, c: '#a' }, // alone
    { n: 5, x: 40, y: 0, c: '#b' }, { n: 6, x: 40, y: 0, c: '#b' }, // the same point
  ];
  it('merges pins within the radius, singles stay alone, the biggest group comes first', () => {
    const g = groupPins(pts, 3);
    expect(g.groups.map((x) => x.ns)).toEqual([[1, 2, 3], [5, 6]]);
    expect(g.singles).toEqual([4]);
    expect(g.groups[0]!.same).toBe(false);
    expect(g.groups[1]!.same).toBe(true);
    expect(g.groups[0]!.x).toBeCloseTo((0 + 1 + 1.5) / 3);
  });
  it('zoomed in (a smaller radius) the groups split, zoomed out they join', () => {
    expect(groupPins(pts, 0.4).groups.map((x) => x.ns)).toEqual([[5, 6]]);
    expect(groupPins(pts, 100).groups.map((x) => x.ns)).toEqual([[1, 2, 3, 4, 5, 6]]);
  });
  it('never puts the selected pin in a group', () => {
    const g = groupPins(pts, 3, 2);
    expect(g.groups.flatMap((x) => x.ns)).not.toContain(2);
    expect(g.singles).not.toContain(2);
    expect(g.groups.map((x) => x.ns)).toEqual([[5, 6], [1, 3]].sort((a, b) => b.length - a.length || a[0]! - b[0]!));
  });
  it('gives the same groups as the code the exported page runs', () => {
    for (const r of [0.4, 1, 3, 12, 100]) {
      for (const ex of [null, 1, 5]) {
        const a = groupPins(pts, r, ex);
        const b = XG.cluster(pts, r, ex);
        expect(a.groups.map((x) => ({ ns: x.ns, same: x.same }))).toEqual(b.clusters.map((x) => ({ ns: x.ns, same: x.same })));
        expect(a.singles).toEqual(b.singles);
        for (let i = 0; i < a.groups.length; i++) {
          expect(a.groups[i]!.x).toBeCloseTo(b.clusters[i]!.x, 9);
          expect(a.groups[i]!.y).toBeCloseTo(b.clusters[i]!.y, 9);
        }
      }
    }
  });
  it('splits the bubble by colour like the page does', () => {
    for (const cols of [['#a'], ['#a', '#a', '#b'], ['#a', '#b', '#c', '#d', '#e', '#e']]) expect(pieSvg(cols, 12)).toBe(XG.pie(cols, 12));
    expect(bubbleRadius(3)).toBeLessThan(bubbleRadius(150));
  });
  it('handles many pins quickly', () => {
    const many = Array.from({ length: 3000 }, (_, i) => ({ n: i + 1, x: (i * 37) % 500, y: (i * 91) % 500 }));
    const t = Date.now();
    const g = groupPins(many, 8);
    expect(g.groups.reduce((s, x) => s + x.ns.length, 0) + g.singles.length).toBe(3000);
    expect(Date.now() - t).toBeLessThan(2000);
  });
});

// ---------------------------------------------------------------- the size budget

describe('3D picture budget', () => {
  it('estimates a picture from its size and quality, in the base64 the page carries', () => {
    expect(estimateShot(SHOT_LADDER[0]!)).toBeGreaterThan(estimateShot(SHOT_LADDER[2]!));
    expect(estimateShot(SHOT_LADDER[0]!, 0.2)).toBe(Math.ceil((960 * 600 * 0.2) / 3) * 4);
    expect(sizeText(512)).toBe('1 KB');
    expect(sizeText(2.5 * 1048576)).toBe('2.5 MB');
  });
  it('keeps the best settings while they fit, then lowers quality and size', () => {
    const few = planShots(10, 300_000);
    expect(few.reduced).toBe(false);
    expect(few.fits).toBe(true);
    const sixty = planShots(60, 400_000);
    expect(sixty.fits).toBe(true);
    expect(sixty.total + 400_000).toBeLessThanOrEqual(SHOTS_BUDGET);
    const many = planShots(600, 400_000);
    expect(many.reduced).toBe(true);
    expect(many.settings.w).toBeLessThan(640);
    const never = planShots(100_000, 400_000);
    expect(never.fits).toBe(false);
    expect(never.settings).toEqual(SHOT_LADDER[SHOT_LADDER.length - 1]);
  });
  it('draws 960 x 600 pictures for 20 issues or fewer and 640 x 400 above', () => {
    expect(planShots(20, 300_000).settings).toMatchObject({ w: 960, h: 600 });
    expect(planShots(21, 300_000).settings).toMatchObject({ w: 640, h: 400 });
    expect(new ShotBudget(20, 300_000, SHOTS_BUDGET, true).settings).toMatchObject({ w: 960, h: 600 });
    expect(firstStep(20)).toBe(0);
    expect(SHOT_LADDER[firstStep(21)]).toMatchObject({ w: 640, h: 400, quality: 0.78 });
    const big = new ShotBudget(20, 300_000, SHOTS_BUDGET, true);
    for (let i = 0; i < 6; i++) big.record(400_000); // 20 pictures of that size would be 8 MB
    expect(big.reduced).toBe(true);
  });
  it('scales the estimate by a measured size', () => {
    const light = planShots(60, 400_000, SHOTS_BUDGET, 0.05);
    const heavy = planShots(60, 400_000, SHOTS_BUDGET, 1.5);
    expect(heavy.settings.w).toBeLessThan(light.settings.w);
  });
  it('steps down while rendering when the real pictures are bigger than the estimate', () => {
    const b = new ShotBudget(60, 400_000, SHOTS_BUDGET);
    expect(b.settings).toMatchObject({ w: 640, h: 400 });
    for (let i = 0; i < 6; i++) b.record(150_000); // far above 3.6 MB / 60
    expect(b.reduced).toBe(true);
    expect(b.settings.w).toBeLessThan(640);
    const ok = new ShotBudget(60, 400_000, SHOTS_BUDGET);
    for (let i = 0; i < 60; i++) ok.record(30_000);
    expect(ok.reduced).toBe(false);
    expect(ok.fits()).toBe(true);
  });
  it('has the targets the owner asked for', () => {
    expect(AREA_BUDGET).toBeCloseTo(1.5 * 1048576);
    expect(SHOTS_BUDGET).toBe(4 * 1048576);
  });
});

// ---------------------------------------------------------------- the page with pictures

const el = (id: number, ifcClass: string, b: [number, number, number, number, number, number]): ElementRecord =>
  ({ id, globalId: `G${String(id).padStart(21, '0')}`, ifcClass, name: `E${id}`, storey: null, color: [1, 1, 1, 1], bounds: b } as ElementRecord);
const sc = { schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [{ id: 0, name: 'Grade', elevation: 0 }], elements: [el(0, 'IfcSlab', [0, 0, -10, 20, 0.3, 0]), el(1, 'IfcPump', [4, 0.3, -4, 6, 2, -2])], relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map() } as unknown as SceneModel;
const topics = [1, 2, 3].map((n) => topic({ pinNumber: n, title: `Issue ${n}`, topicType: 'Punch', pin: { position: [3 + n, 3, 1] } }));
const src: OverheadSource = { modelName: 'Plant.ifc', scene: sc, partition: null, box: null, issues: () => plainIssueSet(topics as FieldTopic[], sc), isPrivate: () => false, people: false, numberOf: (t) => t.pinNumber ?? 0 };
const data = buildOverhead(src, { region: { kind: 'model' }, filter: true, grid: false, date: new Date('2026-01-02T00:00:00Z') });
const IMG = 'data:image/webp;base64,UklGRg==';

describe('overhead data for the pictures', () => {
  it('holds the height of what is drawn and of the pins', () => {
    expect(data.zRange).toEqual([0, 2]);
    expect(Object.keys(data.pinZ)).toHaveLength(3);
  });
});

describe('the page with 3D pictures', () => {
  const shots = { area: { src: IMG, w: 1280, h: 800, pins: [[1, 0.2, 0.3], [2, 0.5, 0.5], [3, 0.8, 0.4]] as Array<[number, number, number]> }, shots: { 2: { src: IMG, w: 640, h: 400, pins: [[2, 0.5, 0.5]] as Array<[number, number, number]> } }, areaNote: '3D view of the region.' };
  it('has no picture side without pictures', () => {
    const html = buildOverheadHtml(data);
    expect(html).not.toContain('xo-shot');
    expect(hasShots({})).toBe(false);
  });
  it('puts the plan and the picture side by side in a pane, with the pin overlay, data and the buttons', () => {
    const html = buildOverheadHtml(data, { shots });
    expect(html).toContain('class="xo-pane"');
    expect(html).toContain('id="xo-3dsvg"');
    expect(html).toContain('id="xo-prev"');
    expect(html).toContain('id="xo-next"');
    expect(html).toContain('id="xo-back"'); // with a picture per issue and an area picture
    expect(html).toContain('id="xo-shots"');
    const json = JSON.parse(/<script type="application\/json" id="xo-shots">([\s\S]*?)<\/script>/.exec(html)![1]!);
    expect(json.area.pins).toHaveLength(3);
    expect(json.pc['1'][1]).toBe('Issue 1');
    // the plan and the picture are cells of one layout row, stacked on a phone
    expect(html).toContain('id="xo-c-plan"');
    expect(html).toContain('id="xo-c-3d"');
    expect(html).toContain('.xo-pane{flex-direction:column');
  });
  it('keeps the pixels out of the JSON: one block per picture, read when the picture is shown', () => {
    const html = buildOverheadHtml(data, { shots: { ...shots, shots: { 2: { ...shots.shots[2], src: IMG + 'AAAA', own: 2 } } } });
    const json = /<script type="application\/json" id="xo-shots">([\s\S]*?)<\/script>/.exec(html)![1]!;
    expect(json).not.toContain('data:image');
    expect(JSON.parse(json).shots['2'].own).toBe(2);
    expect(html).toContain(`<script type="text/plain" id="xo-im-a">${IMG}</script>`);
    expect(html).toContain(`<script type="text/plain" id="xo-im-2">${IMG}AAAA</script>`);
    expect(html).not.toMatch(/<img[^>]+src="data:/); // the page sets the picture; none is decoded before
    expect(html).toContain('window.XO_IMG=IMG');
  });
  it('has no Back button when there is no area picture to go back to, and none when there are no per-issue shots', () => {
    expect(buildOverheadHtml(data, { shots: { shots: shots.shots } })).not.toContain('id="xo-back"');
    expect(buildOverheadHtml(data, { shots: { area: shots.area } })).not.toContain('id="xo-back"');
  });
  it('stays offline and carries no private values: images are data URLs, nothing else is loaded', () => {
    const html = buildOverheadHtml(data, { shots });
    expect(html).not.toMatch(/<img[^>]+src="https?:/i);
    expect(html).not.toMatch(/fetch\(|XMLHttpRequest|sendBeacon|WebSocket/);
    expect(html).toContain("img-src data:");
    expect(html).not.toMatch(/assignee/i);
    expect(html).not.toContain('id="xo-pp-data"'); // no details in this data: no panel, nothing of the issues beyond the table
  });
  it('also works on the live map page', () => {
    const geo = { ...data, geo: { lat: 49, lon: 8, rotation: 0, scale: 1, shift: [0, 0] as [number, number], source: 'site' as const, status: 'Manual' } };
    const html = buildOverheadHtml(geo, { gps: true, shots });
    expect(html).toContain('id="xo-map"');
    expect(html).toContain('id="xo-3dsvg"');
    expect(html).toContain('window.XO_GPS=1');
    expect(html.indexOf('xo-pane')).toBeLessThan(html.indexOf('id="xo-map"'));
  });
  it('puts the captions of the pins on the picture, as the plan has them, and none when the export has none', () => {
    const cap = { ...data, pins: data.pins.map((p) => ({ ...p, caption: `#${p.n} ${p.title}`, capRank: p.n })) };
    const html = buildOverheadHtml(cap, { shots });
    expect(html).toContain('id="xo-3dcaps"');
    const json = JSON.parse(/<script type="application\/json" id="xo-shots">([\s\S]*?)<\/script>/.exec(html)![1]!);
    expect(json.cap['2']).toEqual(['#2 Issue 2', 2]);
    expect(html).toContain('var XCAP=');
    expect(html.indexOf('var XCAP=')).toBeLessThan(html.indexOf("getElementById('xo-shots')"));
    for (const sc of [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]!)) expect(() => new Function(sc)).not.toThrow();
    const plain = buildOverheadHtml(data, { shots });
    expect(plain).not.toContain('id="xo-3dcaps"');
    expect(JSON.parse(/<script type="application\/json" id="xo-shots">([\s\S]*?)<\/script>/.exec(plain)![1]!).cap).toEqual({});
  });
  it('the picture script is plain JavaScript that parses', () => {
    const html = buildOverheadHtml(data, { shots });
    const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]!);
    for (const s of scripts) expect(() => new Function(s)).not.toThrow();
  });
});

// ---------------------------------------------------------------- the operator

describe('issues.split operator', () => {
  const m = ISSUE_OPS.find((o) => o.id === 'issues.split')!;
  it('is a view operator for the palette and scripts with on and ratio', () => {
    expect(m.effect).toBe('view');
    expect(m.surfaces).toEqual(expect.arrayContaining(['palette', 'script']));
    expect(m.surfaces).not.toContain('cli');
    const props = (m.params as { properties: Record<string, { type: string }> }).properties;
    expect(props['on']!.type).toBe('boolean');
    expect(props['ratio']!.type).toBe('number');
  });
  const ctxWith = (split: unknown): OpContext => {
    const services = createServices();
    services.provide('field', { split } as never);
    return { host: 'viewer', via: 'script', model: null, selection: { get: () => [], set: () => undefined }, issues: null, partitions: null, services, io: { read: async () => { throw new Error('no'); }, write: async () => undefined }, viewer: null, signal: new AbortController().signal, progress: () => undefined } as OpContext;
  };
  it('turns the split on (the default) or off, passing the ratio on', async () => {
    const calls: Array<[boolean, number | undefined]> = [];
    const split = { set: async (on: boolean, ratio?: number) => { calls.push([on, ratio]); return { on, ratio: ratio ?? 0.55, orientation: 'side' }; } };
    const a = await issuesSplit.execute(ctxWith(split), { ratio: 0.4 });
    expect(a.ok).toBe(true);
    expect(calls[0]).toEqual([true, 0.4]);
    expect((a as { summary: string }).summary).toMatch(/Split screen on/);
    const b = await issuesSplit.execute(ctxWith(split), { on: false });
    expect(calls[1]).toEqual([false, undefined]);
    expect((b as { summary: string }).summary).toBe('Split screen off');
  });
  it('rejects a ratio out of range and a missing service', async () => {
    const split = { set: async () => ({ on: true, ratio: 0.5, orientation: 'side' }) };
    const bad = await issuesSplit.execute(ctxWith(split), { ratio: 0.95 });
    expect(bad.ok).toBe(false);
    const none = await issuesSplit.execute(ctxWith(undefined), {});
    expect(none.ok).toBe(false);
  });
});
