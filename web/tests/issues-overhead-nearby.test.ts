// Nearby: the maths (sort, radius, same level, hysteresis, the wrap, the bearing text) in TypeScript, held to the plain JavaScript that the exported
// page runs (GPS_MATH_JS); the page and the viewer's plan carry the controls; the privacy of the Nearby code; and the `nearby` export option.
import { describe, expect, it } from 'vitest';
import { GPS_MATH_JS } from '../src/issues/overheadGps';
import { buildOverhead, plainIssueSet } from '../src/issues/overheadModel';
import type { OverheadSource } from '../src/issues/overheadModel';
import { buildOverheadHtml } from '../src/issues/overheadSvg';
import { issuesOverhead } from '../src/issues/overheadOpImpl';
import { parseJobs } from '../src/issues/issueSubset';
import { parseCli } from '../src/ops/cliArgs';
import { georefFromSite } from '../src/map/geo';
import { centreOn } from '../src/issues/splitMath';
import {
  NEARBY_HYST, bearingOf, compass8, nearbyAnchor, nearbyCount, nearbyDir, nearbyList, nearbyRadii, nearbySameDefault, nearbyStep, parseNearPin, parseNearby, planEnu, priorityRank,
} from '../src/issues/overheadNearby';
import type { NearbyItem, NearbyOptions } from '../src/issues/overheadNearby';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { ElementRecord, SceneModel } from '../src/types';
import { topic } from './field-helpers-a';

interface Tr { lat: number; lon: number; rot: number; sc: number; sx: number; sy: number }
const XG = new Function(`${GPS_MATH_JS}; return XG;`)() as {
  NB_HYST: number;
  nbRadii(d: number): number[]; nbList(i: NearbyItem[], o: NearbyOptions): NearbyItem[]; nbStep(l: number, a: number, d: number): number;
  nbDir(d: number, b: number): string; nbCount(n: number, r: number): string; nbAnchor(p: string | null, f: boolean, i: boolean): string | null; nbSameDefault(m: string | null, lv: string): boolean;
  centreOn(v: { cx: number; cy: number; s: number }, x: number, y: number, w: number, h: number): { cx: number; cy: number; s: number };
  vecToEnu(T: Tr, x: number, y: number): [number, number]; bearing(e: number, n: number): number; prank(p: string): number;
};

const mk = (n: number, d: number, p = 2, lv = 'L1'): NearbyItem => ({ n, d, p, lv });
const ns = (l: NearbyItem[]): number[] => l.map((x) => x.n);

describe('nearbyList: the issues within the radius, nearest first', () => {
  const items = [mk(1, 40), mk(2, 12), mk(3, 24.9), mk(4, 25), mk(5, 25.1), mk(6, 3), mk(7, -1), mk(8, NaN)];
  it('keeps what is within the radius (the edge included), sorted by distance, and leaves out unknown distances', () => {
    expect(ns(nearbyList(items, { r: 25 }))).toEqual([6, 2, 3, 4]);
    expect(ns(nearbyList(items, { r: 10 }))).toEqual([6]);
    expect(ns(nearbyList(items, { r: 50 }))).toEqual([6, 2, 3, 4, 5, 1]);
    expect(nearbyList(items, { r: 5 })).toHaveLength(1);
  });
  it('breaks ties by priority (critical first), then by number', () => {
    const l = nearbyList([mk(9, 10, 2), mk(4, 10, 2), mk(7, 10, 0), mk(2, 10, 3), mk(5, 9.5, 9)], { r: 25 });
    expect(ns(l)).toEqual([5, 7, 4, 9, 2]);
    expect(ns(nearbyList([{ n: 3, d: 1 }, { n: 1, d: 1 }], { r: 5 }))).toEqual([1, 3]); // no priority: by number
  });
  it('leaves the anchor issue out of its own list', () => {
    expect(ns(nearbyList(items, { r: 25, ex: 6 }))).toEqual([2, 3, 4]);
  });
  it('same level: only the anchor\'s level, and only when the anchor has one', () => {
    const l = [mk(1, 5, 2, 'Deck'), mk(2, 6, 2, 'Roof'), mk(3, 7, 2, ''), mk(4, 8, 2, 'Deck')];
    expect(ns(nearbyList(l, { r: 25, same: true, lv: 'Deck' }))).toEqual([1, 4]);
    expect(ns(nearbyList(l, { r: 25, same: false, lv: 'Deck' }))).toEqual([1, 2, 3, 4]);
    expect(ns(nearbyList(l, { r: 25, same: true, lv: '' }))).toEqual([1, 2, 3, 4]);
  });
  it('the radius chips: 10, 25, 50, 100 and the default joins them', () => {
    expect(nearbyRadii(25)).toEqual([10, 25, 50, 100]);
    expect(nearbyRadii(40)).toEqual([10, 25, 40, 50, 100]);
    expect(nearbyRadii(5)).toEqual([5, 10, 25, 50, 100]);
  });
  it('parses the nearby parameter: 5 to 500 m', () => {
    expect(parseNearby(5)).toBe(5);
    expect(parseNearby(500)).toBe(500);
    expect(parseNearby(37.26)).toBe(37.3);
    for (const bad of [4.9, 501, 0, -3, NaN, Infinity, '25', null, undefined]) expect(parseNearby(bad)).toBeNull();
  });
  it('ranks priorities by name', () => {
    expect(['Critical', 'High', 'Medium', 'Low', '', 'Whatever'].map(priorityRank)).toEqual([0, 1, 2, 3, 9, 9]);
  });
});

describe('hysteresis: walking does not make the list jump', () => {
  const at = (ds: number[]): NearbyItem[] => ds.map((d, i) => mk(i + 1, d));
  it('keeps the shown order while the new order differs by less than 3 m', () => {
    const first = nearbyList(at([10, 12, 14]), { r: 25, hyst: NEARBY_HYST });
    expect(ns(first)).toEqual([1, 2, 3]);
    // 1 and 2 swap places by 1.5 m: not a real change
    const next = nearbyList(at([12.5, 11, 14]), { r: 25, hyst: NEARBY_HYST, prev: ns(first) });
    expect(ns(next)).toEqual([1, 2, 3]);
    expect(next[0]!.d).toBe(12.5); // with the new distance
    // 1 is now 4 m farther than 2: a real change
    expect(ns(nearbyList(at([15.5, 11, 14]), { r: 25, hyst: NEARBY_HYST, prev: ns(first) }))).toEqual([2, 3, 1]);
  });
  it('compares against every earlier item, not only the neighbour (three small swaps do not add up to a jump)', () => {
    const prev = [1, 2, 3];
    // d = 6, 3, 0: each neighbour is 3 m off (allowed), but 1 is 6 m past 3
    expect(ns(nearbyList(at([6, 3, 0]), { r: 25, hyst: NEARBY_HYST, prev }))).toEqual([3, 2, 1]);
  });
  it('an issue stays in the list up to 3 m past the radius, and joins only inside it', () => {
    const prev = [1, 2];
    const l = [mk(1, 12), mk(2, 26.5), mk(3, 26.5)];
    expect(ns(nearbyList(l, { r: 25, hyst: NEARBY_HYST, prev }))).toEqual([1, 2]);
    expect(ns(nearbyList(l, { r: 25, hyst: NEARBY_HYST, prev: null }))).toEqual([1]);
    expect(ns(nearbyList([mk(1, 12), mk(2, 29), mk(3, 26.5)], { r: 25, hyst: NEARBY_HYST, prev }))).toEqual([1]);
  });
  it('a new member sorts the list fresh, a member that left is just dropped', () => {
    expect(ns(nearbyList(at([10, 12, 8]), { r: 25, hyst: NEARBY_HYST, prev: [1, 2] }))).toEqual([3, 1, 2]);
    expect(ns(nearbyList(at([10, 40, 14]), { r: 25, hyst: NEARBY_HYST, prev: [1, 2, 3] }))).toEqual([1, 3]);
  });
  it('without the hysteresis it is a plain sort (a radius or anchor change)', () => {
    expect(ns(nearbyList(at([12.5, 11, 14]), { r: 25, prev: null, hyst: NEARBY_HYST }))).toEqual([2, 1, 3]);
  });
});

describe('the wrap', () => {
  it('steps and wraps at both ends; from an issue not in the list Next goes to the first and Prev to the last', () => {
    expect(nearbyStep(7, 2, 1)).toBe(3);
    expect(nearbyStep(7, 6, 1)).toBe(0);
    expect(nearbyStep(7, 0, -1)).toBe(6);
    expect(nearbyStep(1, 0, 1)).toBe(0);
    expect(nearbyStep(1, 0, -1)).toBe(0);
    expect(nearbyStep(7, -1, 1)).toBe(0);
    expect(nearbyStep(7, -1, -1)).toBe(6);
    expect(nearbyStep(0, -1, 1)).toBe(-1);
  });
  it('seven Next steps from the first come back to it', () => {
    let at = 0;
    for (let i = 0; i < 7; i++) at = nearbyStep(7, at, 1);
    expect(at).toBe(0);
  });
});

describe('the text: distance and compass direction, the count', () => {
  it('"18 m NE" from the distance and the bearing', () => {
    expect(nearbyDir(18, 45)).toBe('18 m NE');
    expect(nearbyDir(18.4, 44)).toBe('18 m NE');
    expect(nearbyDir(3, 0)).toBe('3 m N');
    expect(nearbyDir(3, 359)).toBe('3 m N');
    expect(nearbyDir(99.6, 200)).toBe('100 m S');
    expect(nearbyDir(1500, 270)).toBe('1.5 km W');
    expect(['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'].map((_, i) => compass8(i * 45))).toEqual(['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW']);
  });
  it('"7 within 25 m"', () => {
    expect(nearbyCount(7, 25)).toBe('7 within 25 m');
    expect(nearbyCount(0, 100)).toBe('0 within 100 m');
  });
  it('the bearing from a plan vector follows the turn of the plan', () => {
    // a plan turned 0 degrees: +Y is north
    expect(nearbyDir(10, bearingOf(...planEnu(0, 1, 0, 10)))).toBe('10 m N');
    expect(nearbyDir(10, bearingOf(...planEnu(0, 1, 10, 0)))).toBe('10 m E');
    // the plan's +Y is 90 degrees clockwise from north (it points east): a step along +Y is east
    expect(nearbyDir(10, bearingOf(...planEnu(90, 1, 0, 10)))).toBe('10 m E');
    // and the scale is metres per plan unit
    expect(Math.hypot(...planEnu(30, 2, 3, 4))).toBeCloseTo(10, 9);
  });
});

describe('the anchor', () => {
  it('is the device with a fix, else the issue; the user can pick; nothing without either', () => {
    expect(nearbyAnchor(null, true, true)).toBe('me');
    expect(nearbyAnchor(null, false, true)).toBe('this');
    expect(nearbyAnchor(null, false, false)).toBeNull();
    expect(nearbyAnchor('this', true, true)).toBe('this');
    expect(nearbyAnchor('me', true, true)).toBe('me');
    expect(nearbyAnchor('me', false, true)).toBe('this'); // no fix to measure from
    expect(nearbyAnchor('this', true, false)).toBe('me');
    expect(nearbyAnchor('me', false, false)).toBeNull();
  });
  it('same level starts on for an issue with a level only', () => {
    expect(nearbySameDefault('this', 'Deck')).toBe(true);
    expect(nearbySameDefault('this', '')).toBe(false);
    expect(nearbySameDefault('me', 'Deck')).toBe(false);
    expect(nearbySameDefault(null, 'Deck')).toBe(false);
  });
});

describe('the page\'s JavaScript is the TypeScript maths', () => {
  let seed = 7;
  const rnd = (): number => { seed = (Math.imul(seed, 1103515245) + 12345) >>> 0; return seed / 4294967296; };
  it('nbList: random lists, radii, levels, hysteresis and previous lists give the same answer', () => {
    for (let k = 0; k < 300; k++) {
      const items: NearbyItem[] = Array.from({ length: 1 + Math.floor(rnd() * 14) }, (_, i) => ({ n: i + 1, d: rnd() < 0.08 ? -1 : Math.round(rnd() * 600) / 10, ...(rnd() < 0.9 ? { p: Math.floor(rnd() * 4) } : {}), lv: ['A', 'B', ''][Math.floor(rnd() * 3)]! }));
      const prev = rnd() < 0.6 ? items.filter(() => rnd() < 0.7).map((x) => x.n).sort(() => rnd() - 0.5) : null;
      const o: NearbyOptions = { r: [10, 25, 50, 100, 40][Math.floor(rnd() * 5)]!, same: rnd() < 0.5, lv: ['A', 'B', ''][Math.floor(rnd() * 3)]!, ex: rnd() < 0.3 ? 1 : null, prev, hyst: rnd() < 0.7 ? NEARBY_HYST : 0 };
      expect(XG.nbList(items, o).map((x) => x.n), JSON.stringify([items, o])).toEqual(ns(nearbyList(items, o)));
    }
  });
  it('nbStep, nbDir, nbCount, nbAnchor, nbSameDefault, nbRadii, centreOn', () => {
    expect(XG.NB_HYST).toBe(NEARBY_HYST);
    for (let len = 0; len < 6; len++) for (let at = -1; at < len; at++) for (const d of [1, -1]) expect(XG.nbStep(len, at, d)).toBe(nearbyStep(len, at, d));
    for (let k = 0; k < 200; k++) {
      const d = rnd() * (k % 5 === 0 ? 20000 : 300), b = rnd() * 360;
      expect(XG.nbDir(d, b)).toBe(nearbyDir(d, b));
    }
    expect(XG.nbCount(7, 25)).toBe(nearbyCount(7, 25));
    for (const pref of [null, 'me', 'this']) for (const f of [true, false]) for (const i of [true, false]) expect(XG.nbAnchor(pref, f, i)).toBe(nearbyAnchor(pref as 'me' | 'this' | null, f, i));
    for (const m of ['me', 'this', null]) for (const lv of ['', 'Deck']) expect(XG.nbSameDefault(m, lv)).toBe(nearbySameDefault(m as 'me' | 'this' | null, lv));
    for (const d of [25, 40, 5, 500]) expect(XG.nbRadii(d)).toEqual(nearbyRadii(d));
    for (let k = 0; k < 100; k++) {
      const v = { cx: rnd() * 100 - 50, cy: rnd() * 100 - 50, s: 0.05 + rnd() }, x = rnd() * 200 - 100, y = rnd() * 200 - 100;
      expect(XG.centreOn(v, x, y, 800, 500)).toEqual(centreOn(v, x, y, 800, 500));
    }
  });
  it('the vector to a distance and bearing is the page\'s vecToEnu and bearing', () => {
    for (let k = 0; k < 100; k++) {
      const rot = rnd() * 360 - 180, sc = 0.9 + rnd() * 0.2, vx = rnd() * 80 - 40, vy = rnd() * 80 - 40;
      const T: Tr = { lat: 49, lon: 8, rot, sc, sx: 0, sy: 0 };
      const a = XG.vecToEnu(T, vx, vy), b = planEnu(rot, sc, vx, vy);
      expect(b[0]).toBeCloseTo(a[0], 9);
      expect(b[1]).toBeCloseTo(a[1], 9);
      expect(bearingOf(...b)).toBeCloseTo(XG.bearing(...a), 9);
    }
  });
  it('centreOn keeps the zoom unless the issue was off the view, then widens it so that the old middle stays in view', () => {
    const v = { cx: 0, cy: 0, s: 0.1 };
    expect(centreOn(v, 10, -5, 800, 500)).toEqual({ cx: 10, cy: 5, s: 0.1 });
    const far = centreOn(v, 100, 0, 800, 500);
    expect(far.cx).toBe(100);
    expect(far.s).toBeGreaterThan(0.1);
    expect(far.s * 800 / 2).toBeGreaterThanOrEqual(100);
  });
});

// ---------------------------------------------------------------- the page

const el = (id: number): ElementRecord => ({ id, globalId: `G${String(id).padStart(21, '0')}`, ifcClass: 'IfcSlab', name: `E${id}`, storey: null, color: [1, 1, 1, 1], bounds: [0, 0, -30, 40, 0.3, 0] } as unknown as ElementRecord);
function sceneOf(): SceneModel {
  const els = [el(0)];
  return { schema: 'xray-model/1', units: 'm', originShift: [20, 15, 0], storeys: [{ id: 0, name: 'Grade', elevation: 0 }], elements: els, relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map(els.map((e) => [e.globalId, e])) } as unknown as SceneModel;
}
const pin = (n: number, x: number, y: number, priority: string, level: string): FieldTopic => ({
  ...topic({ pinNumber: n, title: `Issue ${n}`, topicType: 'Punch', topicStatus: 'Open', priority, pin: { position: [x, y, 1] } }),
  ...(level ? { field: { level: { name: level } } } : {}),
} as unknown as FieldTopic);
function dataOf() {
  const sc = sceneOf();
  const topics = [pin(1, 5, 5, 'High', 'Deck'), pin(2, 30, 20, 'Low', 'Roof'), pin(3, 38, 10, '', '')];
  const g = georefFromSite({ lat: 49.1, lon: 8.43, trueNorth: 12 }, [20, 15, 0])!;
  const src: OverheadSource = { modelName: 'Haus.ifc', scene: sc, partition: null, box: null, issues: () => plainIssueSet(topics, sc), isPrivate: () => false, people: false, numberOf: (t) => t.pinNumber ?? 0, georef: g, geoStatus: 'From IfcSite' };
  return buildOverhead(src, { region: { kind: 'model' }, filter: false, payload: true, date: new Date('2026-12-04T10:00:00Z') });
}
const blockOf = (html: string) => JSON.parse(/<script type="application\/json" id="xray-issues"[^>]*>([\s\S]*?)<\/script>/.exec(html)![1]!);
const jsonOf = (html: string) => JSON.parse(/<script type="application\/json" id="xo-geo">([\s\S]*?)<\/script>/.exec(html)![1]!);

describe('the GPS page: Nearby', () => {
  const d = dataOf();
  const html = buildOverheadHtml(d, { gps: true });
  it('has the Nearby button, the anchor switch, the radius chips (25 m the default), same level, the count and big Prev and Next', () => {
    for (const id of ['xo-nb-btn', 'xo-nb', 'xo-nb-me', 'xo-nb-this', 'xo-nb-anchor', 'xo-nb-same', 'xo-nb-count', 'xo-nb-prev', 'xo-nb-next', 'xo-nb-pos', 'xo-nb-dir', 'xo-nb-turn', 'xo-nb-sel']) expect(html).toContain(`id="${id}"`);
    expect([...html.matchAll(/class="xg-chip" data-r="(\d+)"/g)].map((m) => Number(m[1]))).toEqual([10, 25, 50, 100]);
    expect(jsonOf(html).nb).toBe(25);
    expect(html).toContain('@media (max-width:700px)');
    expect(html).toMatch(/\.xg-nb button\{[^}]*min-height:44px;min-width:44px/);
  });
  it('the pins carry their level and priority in the public block, the page derives the rank; a pin with none has none', () => {
    const pins = blockOf(html).issues as Array<{ n: number; priority?: string; level?: string }>;
    expect(pins.map((p) => [p.n, XG.prank(p.priority ?? ''), p.level])).toEqual([[1, 1, 'Deck'], [2, 3, 'Roof'], [3, 9, undefined]]);
    expect(jsonOf(html).pins).toBeUndefined();
  });
  it('the nearby option sets the starting radius and adds its chip; the page keeps working on a bad one (25)', () => {
    const h = buildOverheadHtml(d, { gps: true, nearby: 40 });
    expect(jsonOf(h).nb).toBe(40);
    expect([...h.matchAll(/class="xg-chip" data-r="(\d+)"/g)].map((m) => Number(m[1]))).toEqual([10, 25, 40, 50, 100]);
    expect(jsonOf(buildOverheadHtml(d, { gps: true, nearby: 9999 })).nb).toBe(25);
  });
  it('nearPin starts the page on that anchor; a bad or absent one starts with none', () => {
    expect(jsonOf(buildOverheadHtml(d, { gps: true, nearPin: 2 })).np).toBe(2);
    for (const bad of [0, -3, 1.5, Number.NaN, 2e9]) expect(jsonOf(buildOverheadHtml(d, { gps: true, nearPin: bad })).np).toBeUndefined();
    expect(jsonOf(html).np).toBeUndefined();
  });
  it('has the Near # field, the Work near this menu on a long press and right-click, and a distinct anchor ring', () => {
    for (const id of ['xo-nb-pin', 'xo-nb-menu', 'xo-nb-menu-go']) expect(html).toContain(`id="${id}"`);
    expect(html).toContain("addEventListener('contextmenu'");
    expect(html).toContain('function nbAnchorTo');
    expect(html).toMatch(/<circle r="26"/);
  });
  it('the panel steps through Nearby when it is on, the keys and swipe are wired, and the panel has a line for it', () => {
    const withPanel = buildOverheadHtml(dataOfDetail(), { gps: true, layout: { panes: 'plan', panel: 'open' } });
    expect(withPanel).toContain('window.XO_NB&&window.XO_NB.on()');
    expect(withPanel).toContain('id="xo-pp-nb"');
    expect(withPanel).toContain("swipe($('xo-nb'));swipe($('xo-pp-body'));swipe($('xo-nav'))");
    expect(withPanel).toContain("e.key==='ArrowLeft'||e.key==='['");
    expect(withPanel).toContain("e.key==='ArrowRight'||e.key===']'");
  });
  it('is not in the plain table page', () => {
    expect(buildOverheadHtml(d)).not.toMatch(/xo-nb|XO_NB/);
  });
});

function dataOfDetail() {
  const sc = sceneOf();
  const topics = [pin(1, 5, 5, 'High', 'Deck'), pin(2, 30, 20, 'Low', 'Roof')];
  const g = georefFromSite({ lat: 49.1, lon: 8.43, trueNorth: 12 }, [20, 15, 0])!;
  const src: OverheadSource = { modelName: 'Haus.ifc', scene: sc, partition: null, box: null, issues: () => plainIssueSet(topics, sc), isPrivate: () => false, people: false, numberOf: (t) => t.pinNumber ?? 0, georef: g, geoStatus: 'From IfcSite' };
  return buildOverhead(src, { region: { kind: 'model' }, filter: false, detail: true, date: new Date('2026-12-04T10:00:00Z') });
}

describe('Nearby without GPS: the panel of the table page', () => {
  const html = buildOverheadHtml(dataOfDetail(), { layout: { panes: 'plan', panel: 'open' } });
  const block = blockOf(html);
  it('takes the plan places, priority, level, title and type of every pin from the public block; the scale and the turn of the plan are on the layout', () => {
    expect(html).not.toContain('"nb":');
    expect(block.issues.map((i: { n: number }) => i.n)).toEqual([1, 2]);
    expect(block.issues[0]).toMatchObject({ n: 1, priority: 'High', level: 'Deck', title: 'Issue 1', type: 'Punch' });
    expect(typeof block.issues[0].position.x).toBe('number');
    expect(XG.prank(block.issues[1].priority)).toBe(3);
    expect(html).toContain(`data-north="${dataOfDetail().northDeg}"`);
    expect(html).toMatch(/data-sc="[\d.]+"/);
  });
  it('runs the same Nearby maths as the live page (GPS_MATH_JS, once) and has What\'s nearby, the radius chips, rows and Re-centre here', () => {
    expect(html.split('var XG=(function(){').length - 1).toBe(1);
    for (const w of ["What's nearby", 'xo-nb-recentre', 'xo-nb-rows', 'xo-nb-all', 'XG.nbList', 'XG.nbDir', 'XG.nbStep', 'XG.nbCount']) expect(html).toContain(w);
    expect(html).toContain('Show all ');
  });
  it('the live page does not get the maths twice and its panel only has the button that hands over to its own Nearby', () => {
    const g = buildOverheadHtml(dataOfDetail(), { gps: true, layout: { panes: 'plan', panel: 'open' } });
    expect(g.split('var XG=(function(){').length - 1).toBe(1);
    expect(g).toContain('window.XO_NB.here(cur)');
    expect(g).toContain("here:function(n){if(nbAnchorTo(n))nbPan(n)}");
  });
  it('a page without the panel has neither the data nor the maths', () => {
    const plain = buildOverheadHtml(dataOfDetail(), { layout: { panes: 'plan', panel: 'none' } });
    expect(plain).not.toMatch(/"nb":\{|var XG=|xo-nb-go/);
  });
  it('the 3D picture rings the anchor (a class the panel sets through one hook) and the table page has no network and no storage in it', () => {
    const sh = buildOverheadHtml(dataOfDetail(), { layout: { panes: 'both', panel: 'open' }, shots: { area: { src: 'data:image/png;base64,AAAA', w: 10, h: 10, pins: [[1, 0.2, 0.2], [2, 0.5, 0.5]] } } });
    expect(sh).toContain('window.XO_SHOTMARK=mark');
    expect(sh).toContain('.xo-q.nba circle');
    expect(sh).toContain('window.XO_NBA');
  });
});

describe('privacy: the Nearby code keeps no position', () => {
  const html = buildOverheadHtml(dataOf(), { gps: true });
  const script = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]).join('\n');
  const a = script.indexOf('// ---- Nearby');
  const b = script.indexOf('// ---- calibration');
  const nearby = script.slice(a, b);
  it('the section is there', () => {
    expect(a).toBeGreaterThan(0);
    expect(b).toBeGreaterThan(a);
    expect(nearby.length).toBeGreaterThan(1500);
  });
  it('uses no storage, no URL, no network and no history: the radius, the anchor and the list live in memory', () => {
    expect(nearby).not.toMatch(/localStorage|sessionStorage|indexedDB|document\.cookie|history\.|location\.|navigator\.|fetch|XMLHttpRequest|sendBeacon|WebSocket|postMessage|new Image|https?:|geo:/);
  });
  it('never reads the device position itself: only through the distance from info(), and never writes it to an attribute, a class or an id', () => {
    expect(nearby).not.toMatch(/\bme\.(lat|lon|raw|acc)\b|coords|latitude|longitude/);
    const attrs = [...nearby.matchAll(/setAttribute\('([^']+)'/g)].map((m) => m[1]);
    // what it sets: the state of the buttons, the mode word, the anchor ring's own place (an issue's, never the device's), the radius circle
    const me = nearby.slice(nearby.indexOf('function drawNb'), nearby.indexOf('function nbPan'));
    expect(me).toContain('me.plan[0]'); // the radius circle is drawn around the dot, as the accuracy circle is: a drawing, not a stored value
    for (const k of attrs) expect(['aria-pressed', 'data-mode', 'id', 'cx', 'cy', 'r', 'fill', 'stroke', 'stroke-width', 'stroke-dasharray', 'vector-effect', 'transform', 'data-n']).toContain(k);
    expect(nearby).not.toMatch(/dataset|setAttribute\('data-(x|y|lat|lon|pos)/);
  });
  it('the only localStorage of the page is still the calibration, in try/catch', () => {
    const uses = script.match(/localStorage\.\w+/g) ?? [];
    expect(uses.length).toBeGreaterThan(0);
    for (const m of script.matchAll(/localStorage\./g)) expect(script.slice(Math.max(0, m.index! - 60), m.index!)).toMatch(/try\{/);
  });
  it('the export carries issue places only: the file has no device position and the script no network API', () => {
    expect(script).not.toMatch(/\b(fetch|XMLHttpRequest|sendBeacon|WebSocket|EventSource|importScripts|indexedDB|document\.cookie|new Image)\b/);
  });
});

describe('the nearby export option', () => {
  const run = (p: Record<string, unknown>) => issuesOverhead.execute({ model: { scene: sceneOf(), files: [{ name: 'Haus.ifc' }] }, issues: null, io: { write: async () => undefined }, services: new Map() } as never, p as never);
  it('is refused outside 5 to 500 m, naming the range', async () => {
    for (const bad of [4, 501, -1, 'x']) expect(await run({ format: 'html', nearby: bad })).toMatchObject({ ok: false, error: { code: 'bad_params', message: expect.stringMatching(/nearby: a radius in metres from 5 to 500/) } });
  });
  it('nearPin is refused unless it is a pin number, is a job key and a --near-pin flag', async () => {
    for (const bad of [0, -1, 1.5, 'x']) expect(await run({ format: 'html', gps: true, nearPin: bad })).toMatchObject({ ok: false, error: { code: 'bad_params', message: expect.stringMatching(/nearPin/) } });
    expect(parseJobs('[{"name":"a","gps":true,"format":"html","nearPin":12}]')[0]).toMatchObject({ nearPin: 12 });
    expect(() => parseJobs('[{"name":"a","nearPin":"x"}]')).toThrow(/nearPin/);
    const c = parseCli(['run', 'issues.overhead', 'model.ifc', '--param', 'gps=true', '--near-pin', '12']);
    expect((c as { params: Array<[string, string]> }).params).toContainEqual(['nearPin', '12']);
    expect(parseNearPin(12)).toBe(12);
    expect(parseNearPin(0)).toBeNull();
    expect(parseNearPin(2.5)).toBeNull();
  });
  it('is a job key and a --nearby flag', () => {
    expect(parseJobs('[{"name":"a","gps":true,"format":"html","nearby":40}]')[0]).toMatchObject({ nearby: 40 });
    expect(() => parseJobs('[{"name":"a","nearby":"far"}]')).toThrow(/nearby/);
    const c = parseCli(['run', 'issues.overhead', 'model.ifc', '--param', 'gps=true', '--nearby', '40']);
    expect(c).toMatchObject({ cmd: 'run', op: 'issues.overhead' });
    expect((c as { params: Array<[string, string]> }).params).toContainEqual(['nearby', '40']);
    const bc = parseCli(['batch', 'jobs.json', 'model.ifc', '--nearby', '60']);
    expect((bc as { params: Array<[string, string]> }).params).toContainEqual(['nearby', '60']);
  });
});
