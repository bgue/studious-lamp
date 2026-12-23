// The walking order of a dispatch sheet (overheadRoute.ts, overheadWalk.ts): the route, the level penalty, the work estimates and their basis, the
// clock and the time budget, the page markup and the public data, the parameters on the command line, the import field.
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, describe, expect, it, vi } from 'vitest';
import { LEVEL_STEP_PENALTY_M, PROFORMA_MINUTES, clockText, nearestNeighbour, orderStops, parseMinutes, pathCost, proformaFor, proformaTable, scheduleSheet, twoOpt } from '../src/issues/overheadRoute';
import type { RoutePoint, TimedPoint } from '../src/issues/overheadRoute';
import { estimateOf } from '../src/issues/overheadWalk';
import { planDispatch } from '../src/issues/overheadDispatch';
import { exportParamsOf } from '../src/issues/overheadExportParams';
import { buildOverhead, plainIssueSet } from '../src/issues/overheadModel';
import type { OverheadSource } from '../src/issues/overheadModel';
import { buildOverheadHtml, buildOverheadSvg } from '../src/issues/overheadSvg';
import { parseJobs } from '../src/issues/issueSubset';
import { parseIssueCsv, parseIssueJson } from '../src/issues/importParse';
import { georefFromSite } from '../src/map/geo';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { ElementRecord, SceneModel } from '../src/types';
import { modelIfc } from './ifcsave-helpers';
import { topic } from './field-helpers-a';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

vi.setConfig({ testTimeout: 300000 });
const dir = mkdtempSync(join(tmpdir(), 'xray-route-'));
afterAll(() => rmSync(dir, { recursive: true, force: true }));

const P = (n: number, x: number, y: number, level = 0): RoutePoint => ({ key: `k${n}`, n, x, y, level });
const T = (n: number, x: number, y: number, minutes: number, level = 0): TimedPoint => ({ ...P(n, x, y, level), estimate: { minutes, basis: 'proforma', rule: '*' } });
const ns = (l: readonly RoutePoint[]): number[] => l.map((p) => p.n);
/** A repeatable scatter. */
const scatter = (count: number, seed = 7): RoutePoint[] => {
  let s = seed;
  const rnd = (): number => (s = (s * 48271) % 2147483647) / 2147483647;
  return Array.from({ length: count }, (_, i) => P(i + 1, rnd() * 100, rnd() * 100));
};

describe('the order of the stops', () => {
  const start = P(100, 0, 0);
  it('a line and a corner are walked in order', () => {
    expect(ns(orderStops(start, [P(3, 9, 0), P(1, 3, 0), P(2, 6, 0)]))).toEqual([1, 2, 3]);
    expect(ns(orderStops(start, [P(1, 10, 10), P(2, 10, 0), P(3, 0, 10)]))).toEqual([2, 1, 3]);
    expect(orderStops(start, [])).toEqual([]);
  });
  it('2-opt is never longer than nearest neighbour, and shorter where nearest neighbour crosses itself', () => {
    let shorter = 0;
    for (let seed = 1; seed < 30; seed++) {
      const pts = scatter(25, seed);
      const a = nearestNeighbour(start, pts);
      const b = twoOpt(start, a);
      expect(pathCost(start, b)).toBeLessThanOrEqual(pathCost(start, a) + 1e-9);
      expect([...ns(b)].sort((x, y) => x - y)).toEqual(ns(pts));
      if (pathCost(start, b) < pathCost(start, a) - 1) shorter++;
    }
    expect(shorter).toBeGreaterThan(20);
  });
  it('is the same whatever order the stops come in; equal distances go to the lower number', () => {
    const pts = scatter(60);
    expect(ns(orderStops(start, [...pts].reverse()))).toEqual(ns(orderStops(start, pts)));
    expect(ns(orderStops(start, [P(2, -5, 0), P(1, 5, 0)]))).toEqual([1, 2]);
  });
  it('a change of level costs the penalty, so a level is finished before the walk moves on', () => {
    expect(LEVEL_STEP_PENALTY_M).toBe(30);
    // by plan distance alone the order would hop up and down; with the penalty the grade is done first
    const stops = [P(1, 2, 0, 1), P(2, 4, 0, 0), P(3, 6, 0, 1), P(4, 8, 0, 0)];
    expect(orderStops(start, stops).map((p) => p.level)).toEqual([0, 0, 1, 1]);
  });
  it('500 stops are ordered quickly', () => {
    const pts = scatter(500);
    const t0 = Date.now();
    const out = orderStops(start, pts);
    expect(Date.now() - t0).toBeLessThan(20000);
    expect(out).toHaveLength(500);
    expect(pathCost(start, out)).toBeLessThan(pathCost(start, nearestNeighbour(start, pts)));
  });
});

describe('work estimates', () => {
  it('minutes from numbers and ISO 8601 durations; anything else is not an estimate', () => {
    expect([45, '45', ' 7.5 ', 'PT45M', 'PT1H30M', 'P1DT1H', 'PT90S', 0].map(parseMinutes)).toEqual([45, 45, 7.5, 45, 90, 1500, 1.5, 0]);
    for (const bad of [-1, Number.NaN, 1e9, '', '45 min', 'P', 'PT', 'soon', '-3', true, null, undefined]) expect(parseMinutes(bad)).toBeNull();
  });
  it('the pro forma table, its overrides and what it refuses', () => {
    expect(PROFORMA_MINUTES).toEqual({ RFI: 10, Punch: 20, Inspection: 15, 'Work order': 45, Defect: 20, Clash: 15, '*': 15 });
    const t = proformaTable('punch:30, Work order:60; *:20,Fire damper:PT1H');
    expect(t).toMatchObject({ RFI: 10, Punch: 30, 'Work order': 60, '*': 20, 'Fire damper': 60 });
    expect(proformaFor('PUNCH', t)).toEqual({ minutes: 30, basis: 'proforma', rule: 'Punch' });
    expect(proformaFor('Snag', t)).toEqual({ minutes: 20, basis: 'proforma', rule: '*' });
    for (const bad of ['Punch', 'Punch:soon', ':5', 'Punch:-1']) expect(() => proformaTable(bad)).toThrow(/proforma:/);
  });
  it('the basis: estimateFrom wins over Issue.Estimate, which wins over pro forma; private and unreadable values are not used', () => {
    const t = (psets: Record<string, Record<string, string | number>>): FieldTopic => topic({ topicType: 'Punch' }, { psets });
    const s = { proforma: proformaTable(), estimateFrom: 'Work.Hours' };
    const open = (): boolean => false;
    expect(estimateOf(t({ Issue: { Estimate: 'PT40M' }, Work: { Hours: 55 } }), s, open).estimate).toEqual({ minutes: 55, basis: 'issue', rule: 'Work.Hours' });
    expect(estimateOf(t({ Issue: { Estimate: 'PT40M' } }), s, open).estimate).toEqual({ minutes: 40, basis: 'issue', rule: 'estimate' });
    expect(estimateOf(t({}), s, open).estimate).toEqual({ minutes: 20, basis: 'proforma', rule: 'Punch' });
    expect(estimateOf(t({ Issue: { Estimate: 'a while' } }), s, open)).toEqual({ estimate: { minutes: 20, basis: 'proforma', rule: 'Punch' }, unreadable: true });
    expect(estimateOf(t({ Issue: { Estimate: 99 } }), s, (set) => set === 'Issue').estimate.basis).toBe('proforma');
  });
});

describe('the clock', () => {
  // task at 0 (30 min), stops at 60 m (20 min) and 120 m (5 min); 1 m/s
  const route = { task: T(1, 0, 0, 30), stops: [T(3, 120, 0, 5), T(2, 60, 0, 20)] };
  it('adds walking and work, and totals them', () => {
    const w = scheduleSheet([route], { walkSpeed: 1 });
    expect(w.results.get('k1')).toEqual({ atMinute: 0 });
    expect(w.results.get('k2')).toEqual({ step: 1, leg: 60, walkMinutes: 1, atMinute: 31 });
    expect(w.results.get('k3')).toEqual({ step: 2, leg: 60, walkMinutes: 1, atMinute: 52 });
    expect(w.walk).toEqual([{ task: 1, stops: 2, metres: 120 }]);
    expect(w.time).toMatchObject({ taskMinutes: 30, walkMinutes: 2, ifTimeMinutes: 25, totalMinutes: 57, proformaMinutes: 55, issueMinutes: 0, stopsFitted: 2, stopsBeyond: 0 });
    expect(scheduleSheet([route], { walkSpeed: 0.5 }).time.walkMinutes).toBe(4);
    expect([0, 41, 125.4].map(clockText)).toEqual(['0:00', '0:41', '2:05']);
  });
  it('a stop that does not fit the budget is skipped and a later one still taken', () => {
    const w = scheduleSheet([route], { walkSpeed: 1, budget: 40 });
    expect(w.results.get('k2')).toEqual({ beyondBudget: true });
    expect(w.results.get('k3')).toEqual({ step: 1, leg: 120, walkMinutes: 2, atMinute: 32 });
    expect(w.order).toEqual(['k1', 'k3', 'k2']);
    expect(w.time).toMatchObject({ totalMinutes: 37, stopsFitted: 1, stopsBeyond: 1 });
    // exactly the budget fits
    expect(scheduleSheet([route], { walkSpeed: 1, budget: 57 }).time.stopsFitted).toBe(2);
  });
  it('the later tasks are reserved: an if-time stop never pushes a task out of the budget', () => {
    const two = [route, { task: T(9, 0, 60, 30), stops: [] }];
    const w = scheduleSheet(two, { walkSpeed: 1, budget: 70 });
    expect(w.time.stopsFitted).toBe(1);
    expect(w.results.get('k9')!.atMinute).toBeLessThanOrEqual(40);
    expect(w.time.totalMinutes).toBeLessThanOrEqual(70);
    const none = scheduleSheet(two, { walkSpeed: 1, budget: 10 });
    expect(none.time).toMatchObject({ taskMinutes: 60, stopsFitted: 0, stopsBeyond: 2 });
  });
});

// ---------------------------------------------------------------- the page

const el = (id: number): ElementRecord => ({ id, globalId: `G${String(id).padStart(21, '0')}`, ifcClass: 'IfcWall', name: `E${id}`, storey: 0, color: [1, 1, 1, 1], bounds: [0, 0, -2, 40, 3, 0] } as ElementRecord);
const scene: SceneModel = {
  schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [{ id: 0, name: 'Grade', elevation: 0 }, { id: 1, name: 'Deck', elevation: 4 }],
  elements: [el(0)], relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map([[el(0).globalId, 0]]),
} as unknown as SceneModel;
const mk = (n: number, type: string, x: number, y: number, psets?: Record<string, Record<string, string>>): FieldTopic =>
  topic({ pinNumber: n, title: `Issue ${n}`, topicType: type, pin: { position: [x, y, 0.5] } }, { level: { name: 'Grade', elevation: 0, source: 'import' }, ...(psets ? { psets } : {}) });
const topics = [mk(1, 'Inspection', 0, 0), mk(2, 'Punch', 12, 0), mk(3, 'RFI', 4, 0, { Issue: { Estimate: 'PT45M' } }), mk(4, 'Punch', 8, 0)];
const src: OverheadSource = { modelName: 'Plant.ifc', scene, partition: null, box: null, issues: () => plainIssueSet(topics, scene), isPrivate: () => false, people: false, numberOf: (t) => t.pinNumber ?? 0 };

function page(extra: { timeBudget?: number; walk?: boolean; georef?: boolean } = {}) {
  const plan = planDispatch(topics, scene, { dispatch: '1' });
  const source = extra.georef ? { ...src, georef: georefFromSite({ lat: 49.1, lon: 8.43, trueNorth: 0 }, [0, 0, 0])!, geoStatus: 'From IfcSite' } : src;
  return buildOverhead(source, { region: { kind: 'model' }, filter: false, payload: true, detail: true, dispatch: { roles: plan.sheet.roles, radius: 15, levels: 'same', ...(extra.walk === false ? {} : { walk: { walkSpeed: 1, proforma: proformaTable(), ...(extra.timeBudget ? { timeBudget: extra.timeBudget } : {}) } }) } });
}
const blockOf = (html: string): any => JSON.parse(/id="xray-issues"[^>]*>([\s\S]*?)<\/script>/.exec(html)![1]!.replace(/\\u003c/g, '<'));

describe('dispatchAll: every task first, then one walk through the rest', () => {
  const walk = { walkSpeed: 1, proforma: proformaTable() };
  it('two tasks come before every stop, the stops count on from the last task, and there is one line', () => {
    const plan = planDispatch(topics, scene, { dispatch: '1, 4', all: true });
    expect([plan.radius, plan.levels, plan.sheet.opportunistic.length, plan.text]).toEqual([0, 'all', 2, 'dispatch 1, 4: 2 tasks, 2 if time']);
    const d = buildOverhead(src, { region: { kind: 'model' }, filter: false, payload: true, detail: true, dispatch: { roles: plan.sheet.roles, radius: plan.radius, levels: plan.levels, walk } });
    expect(d.pins.map((p) => [p.n, p.role, p.walkStep])).toEqual([[1, 'task', undefined], [4, 'task', undefined], [2, 'opportunistic', 1], [3, 'opportunistic', 2]]);
    const svg = buildOverheadSvg(d);
    expect(svg.match(/class="xo-route"/g)).toHaveLength(1);
    expect(svg).toContain('points="0,0 8,0 12,0 4,0"');
    expect(svg).toContain('2 tasks first, the other 2 if time');
  });
  it('the rest goes by priority, the shortest walk within each, and closed issues come last', () => {
    const list = [mk(1, 'Punch', 0, 0), mk(2, 'Punch', 1, 0), mk(3, 'Punch', 50, 0), mk(4, 'Punch', 30, 0), mk(5, 'Punch', 2, 0), mk(6, 'Punch', 3, 0)];
    ['Critical', 'Low', 'High', 'High', undefined, 'High'].forEach((priority, i) => { if (priority) list[i]!.priority = priority; });
    list[5]!.topicStatus = 'Closed';
    const plan = planDispatch(list, scene, { dispatch: '1', all: true });
    const d = buildOverhead({ ...src, issues: () => plainIssueSet(list, scene) }, { region: { kind: 'model' }, filter: false, dispatch: { roles: plan.sheet.roles, radius: 0, levels: 'all', walk } });
    expect(d.pins.map((p) => p.n)).toEqual([1, 4, 3, 5, 2, 6]);
  });
  it('a given order is kept as it is, every issue is numbered, and nothing is left if time when all are tasks', () => {
    const given = (dispatch: string, order: number[]) => {
      const plan = planDispatch(topics, scene, { dispatch, all: true });
      return buildOverhead(src, { region: { kind: 'model' }, filter: false, payload: true, detail: true, dispatch: { roles: plan.sheet.roles, radius: 0, levels: 'all', walk: { ...walk, given: order.map((n) => topics[n - 1]!.guid) } } });
    };
    const mixed = given('3, 1', [3, 1, 2, 4]);
    expect(mixed.pins.map((p) => [p.n, p.role, p.walkStep])).toEqual([[3, 'task', 1], [1, 'task', 2], [2, 'opportunistic', 3], [4, 'opportunistic', 4]]);
    const all = given('1, 2, 3, 4', [4, 2, 1, 3]);
    expect(all.pins.map((p) => [p.n, p.walkStep])).toEqual([[4, 1], [2, 2], [1, 3], [3, 4]]);
    expect(all.dispatch!.order).toBe('given');
    expect(all.dispatch!.params).not.toHaveProperty('given');
    const html = buildOverheadHtml(all);
    expect(html).toContain('4 issues, in the order to do them');
    expect(html).toContain('4 stops, about 20 m walk');
    expect(html).toContain('points="8,0 12,0 0,0 4,0"');
    expect(html).toContain('>Stop 1</td>');
    // nothing is more urgent than the rest: no tasks, no if time
    expect(all.pins.every((p) => p.role === undefined)).toBe(true);
    const markup = html.replace(/<(script|style)[\s\S]*?<\/\1>/g, '');
    expect(/class="xo-task|If time|Do now/.test(markup)).toBe(false);
  });
  it('is not given with a radius or levels', () => {
    expect(() => planDispatch(topics, scene, { dispatch: '1', all: true, radius: 5 })).toThrow(/dispatchAll/);
    expect(() => planDispatch(topics, scene, { dispatch: '1', all: true, levels: 'same' })).toThrow(/dispatchAll/);
  });
});

describe('a page with the walking order', () => {
  const data = page();
  const html = buildOverheadHtml(data);
  it('the pins are in route order with their step, leg, clock and estimate', () => {
    expect(data.pins.map((p) => [p.n, p.walkStep, p.walkLeg, p.estimate?.minutes, p.estimate?.basis])).toEqual([
      [1, undefined, undefined, 15, 'proforma'], [3, 1, 4, 45, 'issue'], [4, 2, 4, 20, 'proforma'], [2, 3, 4, 20, 'proforma'],
    ]);
    expect(data.dispatch!.walk).toEqual([{ task: 1, stops: 3, metres: 12 }]);
    expect(data.dispatch!.time).toMatchObject({ taskMinutes: 15, ifTimeMinutes: 85, totalMinutes: 100.2, proformaMinutes: 55, issueMinutes: 45 });
  });
  it('the plan has a dashed route from the task through the stops, under the pins, with the step beside each stop', () => {
    for (const out of [buildOverheadSvg(data), html]) {
      expect(out).toMatch(/<g class="xo-route" data-task="1"><polyline points="0,0 4,0 8,0 12,0"[^>]*\/><polyline[^>]*class="xo-rl"[^>]*stroke-dasharray="2 6"\/>/);
      expect(out.match(/class="xo-ra"/g), 'an arrowhead on every leg').toHaveLength(3);
      expect(out.indexOf('xo-route')).toBeLessThan(out.indexOf('class="xo-pins"'));
      expect(out).toContain('>Stop 1</text>');
      expect(out).toContain('about 12 m walk (along the grid of the building, not round walls)');
      // the times are for the order and the budget: in the data block, not on the page
      expect(out.replace(/<script[\s\S]*?<\/script>/g, '')).not.toMatch(/pro forma|issue estimate|\d min\b/);
    }
    const live = buildOverheadHtml(page({ georef: true }), { gps: true });
    expect(live).toContain('class="xo-route"');
    expect(live).toContain('about 12 m walk');
  });
  it('the table has a Walk column, and the estimate with its basis is in the data block only', () => {
    expect(html).toContain('<button type="button">Walk</button>');
    expect(html).not.toContain('<button type="button">Work</button>');
    expect(html).toContain('>Stop 1 \u00b7 4 m</td>');
    expect(html).toContain('>Start</td>');
    expect(blockOf(html).issues.map((i: any) => i.estimate.basis)).toEqual(['proforma', 'issue', 'proforma', 'proforma']);
    expect(html).toContain("default-src 'none'");
    expect(html).toContain("connect-src 'none'");
  });
  it('a time budget marks what is beyond it, after a cut line, and off the route', () => {
    const d = page({ timeBudget: 45 });
    expect(d.pins.map((p) => [p.n, p.walkStep, !!p.beyondBudget])).toEqual([[1, undefined, false], [4, 1, false], [3, undefined, true], [2, undefined, true]]);
    const out = buildOverheadHtml(d);
    expect(out).toMatch(/<tr id="xo-r3"[^>]*class="xo-opp xo-cut"/);
    expect(out).toContain('>Beyond budget</td>');
    expect(out).toContain('0:45: 1 of 3 if-time stops fit');
    expect(out).toMatch(/<polyline points="0,0 8,0"/);
  });
  it('the public data has the estimate, the walk fields, the totals and the parameters', () => {
    const b = blockOf(html);
    expect(b.page.dispatch).toMatchObject({ order: 'walk', walk: [{ task: 1, stops: 3, metres: 12 }], time: { totalMinutes: 100.2 }, params: { walkSpeed: 1, levelStepPenaltyM: 30, proforma: { Punch: 20, '*': 15 } } });
    const by = Object.fromEntries(b.issues.map((i: any) => [i.n, i]));
    expect(by[3]).toMatchObject({ walkStep: 1, walkLeg: 4, walkMinutes: 0.1, atMinute: 15.1, estimate: { minutes: 45, basis: 'issue', rule: 'estimate' } });
    expect(by[1]).toMatchObject({ estimate: { minutes: 15, basis: 'proforma', rule: 'Inspection' }, atMinute: 0 });
    expect(blockOf(buildOverheadHtml(page({ timeBudget: 45 }))).issues.find((i: any) => i.n === 3)).toMatchObject({ beyondBudget: true });
  });
  it('distance order is as before: no route, no times', () => {
    const d = page({ walk: false });
    expect(d.pins.map((p) => p.n)).toEqual([1, 3, 4, 2]);
    const out = buildOverheadHtml(d);
    expect(out).not.toMatch(/class="xo-route"|class="xo-stop"|>Walk<|>Work</);
    expect(blockOf(out).page.dispatch).not.toHaveProperty('walk');
    for (const issue of blockOf(out).issues) { expect(issue).not.toHaveProperty('walkStep'); expect(issue).not.toHaveProperty('estimate'); }
  });
});

describe('the parameters', () => {
  it('the dialog sends the order only when it is by distance, and the budget only with the walk', () => {
    const choices = { region: 'model', filter: false, look: 'solid', grid: false, units: false, cells: false, rect: null, props: [], panes: 'both', panel: 'closed', gps: false, nearby: 25, photos: false, progress: false, area: false, shots: false } as any;
    const ctx = { captions: [], geo: false, render: false, plan: false, where: '', splitBy: '', dispatch: '1' };
    const p = (x: object): Record<string, unknown> => exportParamsOf(choices, { ...ctx, ...x }, 'html').params;
    expect(p({ dispatchOrder: 'walk' })).not.toHaveProperty('dispatchOrder');
    expect(p({ dispatchOrder: 'walk', timeBudget: 240 })).toMatchObject({ timeBudget: 240 });
    expect(p({ dispatchOrder: 'distance', timeBudget: 240 })).toMatchObject({ dispatchOrder: 'distance' });
    expect(p({ dispatchOrder: 'distance', timeBudget: 240 })).not.toHaveProperty('timeBudget');
  });
  it('are job keys and batch defaults', () => {
    const j = parseJobs({ defaults: { proforma: 'Punch:30', walkSpeed: 0.8 }, jobs: [{ dispatch: '1', dispatchOrder: 'walk', timeBudget: 240, estimateFrom: 'Work.Hours' }] });
    expect(j[0]).toMatchObject({ proforma: 'Punch:30', walkSpeed: 0.8, dispatchOrder: 'walk', timeBudget: 240, estimateFrom: 'Work.Hours' });
    expect(() => parseJobs([{ timeBudget: 'long' }])).toThrow(/timeBudget: expected number/);
  });
  it('on the command line: overrides apply, bad values are refused, an unreadable estimate is noted', async () => {
    const list = join(__dirname, '../public/samples/process-plant-punch.json');
    const model = modelIfc('Process-Plant.ifc');
    const cli = async (params: string[], issues = list, out = join(dir, 'c.html')): Promise<{ code: number; err: string }> => {
      let err = '';
      const code = (await run(['run', 'issues.overhead', '--param', 'format=html', ...params.flatMap((p) => ['--param', p]), '--issues', issues, '--out', out, model], { out: () => {}, err: (s: string) => (err += `${s}\n`) })) as number;
      return { code, err };
    };
    const ok = await cli(['dispatch=ids:PP-005', 'proforma=*:7,Punch:7', 'timeBudget=60', 'walkSpeed=2']);
    expect(ok.code).toBe(0);
    const b = blockOf(readFileSync(join(dir, 'c.html'), 'utf8'));
    expect(b.page.dispatch.params).toMatchObject({ walkSpeed: 2, timeBudget: 60, proforma: { '*': 7, Punch: 7, RFI: 10 } });
    expect(b.page.dispatch.time.totalMinutes).toBeLessThanOrEqual(60);
    for (const [p, why] of [['proforma=Punch', /proforma:/], ['walkSpeed=0', /walkSpeed/], ['timeBudget=-5', /timeBudget/], ['estimateFrom=Hours', /estimateFrom/], ['dispatchOrder=best', /dispatchOrder/]] as const) {
      const r = await cli(['dispatch=ids:PP-005', p]);
      expect(r.code, p).not.toBe(0);
      expect(r.err).toMatch(why);
    }
    const stray = await cli(['dispatchOrder=walk']);
    expect(stray.err).toMatch(/dispatchOrder: these are for dispatch mode/);
    const own = join(dir, 'own.json');
    writeFileSync(own, JSON.stringify({ format: 'xray-issue-import/2', source: { name: 'w' }, issues: [{ externalId: 'a', title: 'A', x: 0, y: 0, z: 1, estimate: 'PT25M' }, { externalId: 'b', title: 'B', x: 3, y: 0, z: 1, estimate: 'a while' }] }));
    const r = await cli(['dispatch=ids:a'], own, join(dir, 'own.html'));
    expect(r.code).toBe(0);
    expect(r.err).toMatch(/estimate of #2 could not be read/);
    expect(blockOf(readFileSync(join(dir, 'own.html'), 'utf8')).issues.map((i: any) => [i.estimate.basis, i.estimate.minutes])).toEqual([['issue', 25], ['proforma', 20]]);
  });
});

describe('the import field', () => {
  it('a top-level estimate and the CSV header issue.estimate become the property Issue.Estimate', () => {
    const j = parseIssueJson(JSON.stringify({ format: 'xray-issue-import/2', source: { name: 'w' }, issues: [{ title: 'A', estimate: 45 }, { title: 'B', estimate: 'PT1H' }, { title: 'C' }] }));
    expect(j.errors).toEqual([]);
    expect(j.rows.map((r) => r.props?.map((p) => [p.set, p.name, p.value]))).toEqual([[['Issue', 'Estimate', 45]], [['Issue', 'Estimate', 'PT1H']], undefined]);
    expect(j.columns).not.toContain('estimate');
    const c = parseIssueCsv('title,issue.estimate\nA,30\n');
    expect(c.rows[0]!.props).toMatchObject([{ set: 'Issue', name: 'Estimate', value: '30' }]);
    expect(c.rows[0]!.links).toBeUndefined();
  });
});
