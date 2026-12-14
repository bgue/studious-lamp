// Real models in the overhead view and the studio: the main body of a model (strays left out of the framing and the plan), the plan of a model built from
// proxies (light outlines when the usual classes leave the footprint bare), the labels of a whole-model plan, the level of a pin, and the model name as a title.
import { describe, expect, it } from 'vitest';
import { mainBody } from '../src/cleanup/mainBody';
import { displayModelName } from '../src/issues/modelTitle';
import { contextGroup, needsContext, shapesExtent } from '../src/issues/overheadContext';
import { looksLikeElementName, pickStorey, tidyOutlines } from '../src/issues/overheadLabels';
import { buildOverhead, overheadFileName, plainIssueSet } from '../src/issues/overheadModel';
import type { OverheadSource } from '../src/issues/overheadModel';
import { buildOverheadHtml } from '../src/issues/overheadSvg';
import { defaultTitle } from '../src/issues/fieldExport';
import { prepareFootprints } from '../src/issues/overheadFootprints';
import { resolveRegion } from '../src/issues/overheadRegion';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { ElementRecord, SceneModel } from '../src/types';
import { topic } from './field-helpers-a';

const flat = (boxes: number[][]): Float64Array => Float64Array.from(boxes.flat());
/** A grid of small elements 0..60 by 0..30 m, 4 m high. */
const building = (): number[][] => {
  const out: number[][] = [];
  for (let i = 0; i < 12; i++) for (let j = 0; j < 6; j++) out.push([i * 5, j * 5, 0, i * 5 + 1, j * 5 + 1, 4]);
  return out;
};

describe('main body', () => {
  it('leaves out one stray 190 m away and keeps the building', () => {
    const b = [...building(), [250, 10, 0, 252, 15, 2.5]];
    const r = mainBody(flat(b), b.length);
    expect(r.strays).toBe(1);
    expect(r.box![3]).toBeLessThan(70);
    expect(r.all![3]).toBe(252);
    expect(r.keep[b.length - 1]).toBe(0);
  });
  it('keeps a real detached annex: a group of elements that lie together stays in', () => {
    const b = [...building()];
    for (let i = 0; i < 20; i++) b.push([200 + (i % 5) * 3, 10 + Math.floor(i / 5) * 3, 0, 201 + (i % 5) * 3, 11 + Math.floor(i / 5) * 3, 3]);
    const r = mainBody(flat(b), b.length);
    expect(r.strays).toBe(0);
    expect(r.box![3]).toBeGreaterThan(210);
  });
  it('trims nothing from a model with no clear main body, a few boxes, or no boxes', () => {
    expect(mainBody(flat([[0, 0, 0, 1, 1, 1], [900, 0, 0, 901, 1, 1]]), 2).strays).toBe(0);
    expect(mainBody(new Float64Array(0), 0).box).toBeNull();
    const spread = Array.from({ length: 40 }, (_, i) => [i * 100, 0, 0, i * 100 + 1, 1, 1]);
    expect(mainBody(flat(spread), 40).strays).toBe(0);
  });
  it('ignores boxes that are not finite or are inverted', () => {
    const b = [...building(), [NaN, 0, 0, 1, 1, 1], [5, 5, 5, 1, 1, 1]];
    const r = mainBody(flat(b), b.length);
    expect(r.keep[b.length - 1]).toBe(0);
    expect(r.keep[b.length - 2]).toBe(0);
    expect(r.box![3]).toBe(56);
  });
});

// ---------------------------------------------------------------- a model with a stray and a proxy facade

const el = (id: number, ifcClass: string, b: [number, number, number, number, number, number]): ElementRecord =>
  ({ id, globalId: `G${String(id).padStart(21, '0')}`, ifcClass, name: `E${id}`, storey: null, color: [0.7, 0.7, 0.7, 1], bounds: b, ...{} } as ElementRecord);
/** Viewer frame bounds for an IFC box: [x, z, -y]. */
const vb = (x0: number, y0: number, z0: number, x1: number, y1: number, z1: number): [number, number, number, number, number, number] => [x0, z0, -y1, x1, z1, -y0];

function proxyModel(): SceneModel {
  const els: ElementRecord[] = [];
  let id = 0;
  // the basement: a few walls in a 12 x 6 m box
  for (const [x0, y0, x1, y1] of [[0, 0, 12, 0.3], [0, 5.7, 12, 6], [0, 0, 0.3, 6], [11.7, 0, 12, 6]]) els.push(el(id++, 'IfcWall', vb(x0!, y0!, -3, x1!, y1!, -0.2)));
  // the facade above: proxies and parts round a 53 x 23 m building, ground and first floor
  for (let i = 0; i < 40; i++) { els.push(el(id++, 'IfcBuildingElementProxy', vb(i * 1.3, 0, 0, i * 1.3 + 1.2, 0.2, 7))); els.push(el(id++, 'IfcBuildingElementPart', vb(i * 1.3, 23, 0, i * 1.3 + 1.2, 23.2, 7))); }
  for (let j = 0; j < 17; j++) { els.push(el(id++, 'IfcBuildingElementProxy', vb(0, j * 1.3, 0, 0.2, j * 1.3 + 1.2, 7))); els.push(el(id++, 'IfcMember', vb(52, j * 1.3, 0, 52.2, j * 1.3 + 1.2, 7))); }
  // furniture and ducts: never context
  for (let i = 0; i < 10; i++) els.push(el(id++, 'IfcFurniture', vb(10 + i, 10, 0, 10.5 + i, 10.5, 1)));
  els.push(el(id++, 'IfcDuctSegment', vb(5, 5, 3, 45, 5.3, 3.3)));
  // an origin marker 190 m away
  els.push(el(id++, 'IfcBuildingElementProxy', vb(250, 10, 0, 252, 15, 2.5)));
  const storeys = [{ id: 0, name: 'Basement', elevation: -3 }, { id: 1, name: 'Ground', elevation: 0 }, { id: 2, name: 'First', elevation: 3.5 }];
  return { schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys, elements: els, relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map(els.map((e) => [e.globalId, e.id])) } as unknown as SceneModel;
}
const pin = (n: number, x: number, y: number, z: number): FieldTopic => topic({ pinNumber: n, title: `Issue ${n}`, topicType: 'Punch', pin: { position: [x, y, z] } });
const src = (sc: SceneModel, topics: FieldTopic[], name = 'file:S_Office.ifc'): OverheadSource => ({ modelName: name, scene: sc, partition: null, box: null, issues: () => plainIssueSet(topics, sc), isPrivate: () => false, people: false, numberOf: (t) => t.pinNumber ?? 0 });
const topics = (): FieldTopic[] => [pin(1, 5, 3, -1.5), pin(2, 20, 10, 1), pin(3, 30, 12, 1.2), pin(4, 40, 15, 4.5)];

describe('the plan extent', () => {
  it('leaves the stray out of the plan rectangle, the elements drawn and the heights', () => {
    const sc = proxyModel();
    const d = buildOverhead(src(sc, topics()), { region: { kind: 'model' }, filter: false, look: 'solid' });
    expect(d.bounds[2]).toBeLessThan(70);
    expect(d.bounds[0]).toBeLessThan(0);
    const r = resolveRegion({ kind: 'model' }, { scene: sc, partition: null, box: null }, prepareFootprints(sc.elements, [0, 0, 0]));
    expect(r.footprint![2]).toBeLessThan(60);
  });
  it('keeps the area a person drew (bbox) as it is', () => {
    const sc = proxyModel();
    const r = resolveRegion({ kind: 'bbox', rect: [0, 0, 300, 30] }, { scene: sc, partition: null, box: null }, prepareFootprints(sc.elements, [0, 0, 0]));
    expect(r.footprint).toEqual([0, 0, 300, 30]);
  });
});

describe('the cutaway plan of a model built from proxies', () => {
  const build = (): ReturnType<typeof buildOverhead> => buildOverhead(src(proxyModel(), topics()), { region: { kind: 'model' }, filter: false, look: 'cutaway' });
  it('draws the proxies, parts and members as light outlines under the level, and never furniture or ducts', () => {
    const d = build();
    expect(d.levels!.length).toBe(3);
    const ctx = d.levels![0]!.shapes.groups.find((g) => g.ctx);
    expect(ctx).toBeTruthy();
    expect(ctx!.count).toBe(40 * 2 + 17 * 2);
    const ex = shapesExtent(d.levels![0]!.shapes, false)!;
    expect(ex[2] - ex[0]).toBeGreaterThan(50);
    expect(d.footStats.context).toBe(ctx!.count);
    expect(d.footNote).toContain('light outlines');
  });
  it('shows first the level with most issues, and says it in the page style', () => {
    const d = build();
    expect(d.levels!.map((l) => l.level)).toEqual(['Basement', 'Ground', 'First']);
    expect(d.levelFirst).toBe(1);
    const html = buildOverheadHtml(d);
    expect(html).toContain('xo-f-ctx');
    expect(html).toMatch(/<g class="xo-lv" data-lv="0" data-level="Basement" display="none">/);
    expect(html).toMatch(/<g class="xo-lv" data-lv="1" data-level="Ground">/);
  });
  it('names the storey of every pin from its height when the issue has no level (Nearby still compares only a level the issue has)', () => {
    const d = build();
    expect(d.pins.map((p) => p.level)).toEqual(['', '', '', '']);
    expect(d.pins.map((p) => p.levelAt)).toEqual(['Basement', 'Ground', 'Ground', 'First']);
  });
  it('puts a small level tag in the title cell when the issues are on several levels, and none when on one', () => {
    const d = build();
    expect(buildOverheadHtml(d)).toMatch(/<td class="xo-lvc" data-lvt="Basement" data-v="Issue 1">Issue 1<\/td>/);
    const one = buildOverhead(src(proxyModel(), topics().slice(1, 3)), { region: { kind: 'model' }, filter: false, look: 'cutaway' });
    expect(buildOverheadHtml(one)).not.toContain('data-lvt=');
  });
  it('adds nothing when the usual classes already cover the footprint', () => {
    const sc = proxyModel();
    const els = sc.elements.filter((e) => e.ifcClass !== 'IfcBuildingElementProxy' && e.ifcClass !== 'IfcBuildingElementPart' && e.ifcClass !== 'IfcMember');
    els.push(el(900, 'IfcSlab', vb(0, 0, -0.3, 53, 23, 0)));
    const d = buildOverhead(src({ ...sc, elements: els } as SceneModel, topics().slice(1, 3)), { region: { kind: 'model' }, filter: false, look: 'cutaway' });
    expect(d.footStats.context).toBeUndefined();
  });
});

describe('a crowded whole-model plan', () => {
  it('leaves out the outlines whose label had to go', () => {
    const storeys = [{ id: 0, name: 'Grade', elevation: 0 }];
    const o = Array.from({ length: 14 }, (_, i) => ({ kind: 'unit' as const, label: i < 3 ? `U${i}` : i < 12 ? 'Basic Wall:A:1' : `V${i - 11}`, rect: [i * 20, 40, i * 20 + 15, 80] as [number, number, number, number] }));
    const r = tidyOutlines(o, { whole: true, bounds: [0, 0, 300, 100], storeys, pinZ: [] });
    expect(r.every((x) => !!x.label)).toBe(true);
    expect(r.length).toBe(5);
    expect(tidyOutlines(o, { whole: false, bounds: [0, 0, 300, 100], storeys, pinZ: [] }).length).toBe(14);
  });
});

describe('the context helpers', () => {
  it('says a plan is bare when the drawn rectangle covers under half the footprint or a pin lies outside it', () => {
    expect(needsContext([0, 0, 12, 6], [0, 0, 53, 23], [])).toBe(true);
    expect(needsContext([0, 0, 50, 22], [0, 0, 53, 23], [])).toBe(false);
    expect(needsContext([0, 0, 50, 22], [0, 0, 53, 23], [{ x: 80, y: 5 }])).toBe(true);
    expect(needsContext(null, [0, 0, 5, 5], [])).toBe(true);
    expect(needsContext(null, null, [])).toBe(false);
  });
  it('joins the context groups into one group with no fill', () => {
    expect(contextGroup([])).toBeNull();
    const g = contextGroup([{ band: 1, fill: '#fff', stroke: '', alpha: 1, kind: 2, anchor: false, polys: [3, 0, 0, 1, 0, 1, 1], count: 1 }, { band: 2, fill: '#fff', stroke: '', alpha: 1, kind: 2, anchor: false, polys: [3, 5, 5, 6, 5, 6, 6], count: 1 }])!;
    expect(g.ctx).toBe(true);
    expect(g.count).toBe(2);
    expect(g.polys.length).toBe(14);
  });
});

// ---------------------------------------------------------------- labels

describe('labels of a whole-model plan', () => {
  const storeys = [{ id: 0, name: 'Grade', elevation: 0 }, { id: 1, name: 'L1', elevation: 4 }, { id: 2, name: 'L2', elevation: 8 }];
  it('reads element names as not places', () => {
    expect(looksLikeElementName('Basic Wall:YV 21.1:4090343')).toBe(true);
    expect(looksLikeElementName('Wall - Exterior')).toBe(true);
    expect(looksLikeElementName('Curtain Wall')).toBe(true);
    expect(looksLikeElementName('1C12')).toBe(false);
    expect(looksLikeElementName('Classroom')).toBe(false);
  });
  it('picks the storey with most issues, else the lowest above grade', () => {
    expect(pickStorey(storeys, [4.1, 4.2, 8.1])!.name).toBe('L1');
    expect(pickStorey(storeys, [])!.name).toBe('Grade');
    expect(pickStorey([{ id: 0, name: 'B', elevation: -3 }, { id: 1, name: 'G', elevation: 0.2 }], [])!.name).toBe('G');
    expect(pickStorey([], [1])).toBeNull();
  });
  const box = (i: number, z: [number, number], label = `S${i}`): { kind: 'cell'; label: string; rect: [number, number, number, number]; z: [number, number] } => ({ kind: 'cell', label, rect: [i * 40, 50, i * 40 + 30, 80], z });
  it('keeps the cells of one storey, and a cell that spans several', () => {
    const o = [box(0, [0, 3.5]), box(1, [4, 7.5]), box(2, [8, 11.5]), box(3, [0, 12], 'Bay A')];
    const r = tidyOutlines(o, { whole: true, bounds: [0, 0, 200, 100], storeys, pinZ: [4.5, 4.6] });
    expect(r.map((x) => x.rect[0])).toEqual([40, 120]);
    expect(r.every((x) => !!x.label)).toBe(true);
  });
  it('drops element names as labels but keeps the outline, only in a whole-model plan', () => {
    const o = [{ kind: 'unit' as const, label: 'Basic Wall:YV 21.1:4090343', rect: [0, 0, 100, 100] as [number, number, number, number] }];
    expect(tidyOutlines(o, { whole: true, bounds: [0, 0, 200, 200], storeys, pinZ: [] })[0]!.label).toBe('');
    expect(tidyOutlines(o, { whole: false, bounds: [0, 0, 200, 200], storeys, pinZ: [] })[0]!.label).toBe('Basic Wall:YV 21.1:4090343');
  });
  it('drops a label that collides with another, and one under the scale bar, but keeps the outlines', () => {
    const a = { kind: 'cell' as const, label: 'Classroom 1', rect: [0, 100, 40, 140] as [number, number, number, number] };
    const b = { kind: 'cell' as const, label: 'Classroom 2', rect: [1, 100, 41, 130] as [number, number, number, number] };
    const bar = { kind: 'unit' as const, label: 'Site / utilities', rect: [0, 0, 100, 20] as [number, number, number, number] };
    const r = tidyOutlines([a, b, bar], { whole: false, bounds: [0, 0, 400, 200], storeys, pinZ: [] });
    expect(r.length).toBe(3);
    expect(r[0]!.label).toBe('Classroom 1');
    expect(r[1]!.label).toBe('');
    expect(r[2]!.label).toBe('');
  });
});

// ---------------------------------------------------------------- the model name

describe('the model name as a title', () => {
  it('has no file: prefix and no extension', () => {
    expect(displayModelName('file:dental_clinic.ifc')).toBe('dental_clinic');
    expect(displayModelName('file:S_Office_Integrated Design Archi.ifc')).toBe('S_Office_Integrated Design Archi');
    expect(displayModelName('file:a.ifc +2 more')).toBe('a +2 more');
    expect(displayModelName('a.ifc, b.ifc')).toBe('a, b');
    expect(displayModelName('fzk-haus')).toBe('fzk-haus');
  });
  it('is used by the export title, the page title and the file name', () => {
    expect(defaultTitle('file:dental_clinic.ifc', new Date(2026, 11, 14))).toBe('dental_clinic walk 2026-12-14');
    expect(overheadFileName('file:dental_clinic.ifc', 'model', 'html')).toBe('dental_clinic-issues-model.html');
    const d = buildOverhead(src(proxyModel(), topics()), { region: { kind: 'model' }, filter: false, look: 'solid' });
    expect(d.modelName).toBe('S_Office');
    expect(buildOverheadHtml(d)).toContain('<title>S_Office: issues');
  });
});
