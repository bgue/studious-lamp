// The interactive 3D of the field export: the choice (off by default, remembered, gated on GPS), the operator parameters (none when off, so an
// export without it is the export it always was), the estimate, and the page that carries the model (the CSP and the requests stay as they were).
import { describe, expect, it } from 'vitest';
import { applyReasons, buildPlan, defaultChoice, estimate, exportParams, preconditions, restoreChoice, storable, MODEL3D_RADII } from '../src/issues/fieldExport';
import type { FieldIssue } from '../src/issues/fieldExport';
import { choiceOfParams } from '../src/issues/fieldExportOpImpl';
import { FIELD_EXPORT_OPS } from '../src/issues/fieldExportOps';
import { checkParams } from '../src/ops/schema';
import { model3dBytes, model3dTriangles, PAGE_BUDGET_3D, MODEL3D_PAGE_BYTES } from '../src/issues/overheadShots';
import { contentSecurityPolicy } from '../src/issues/overheadGps';
import { buildOverhead, plainIssueSet } from '../src/issues/overheadModel';
import type { OverheadSource } from '../src/issues/overheadModel';
import { buildOverheadHtml } from '../src/issues/overheadSvg';
import { modelPart } from '../src/issues/overheadOpImpl';
import { georefFromSite } from '../src/map/geo';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { ElementRecord, SceneModel } from '../src/types';
import type { GeometrySource } from '../src/cleanup/simplify/types';
import { topic } from './field-helpers-a';

const issue = (n: number, level = 'L1', pin = true): FieldIssue => ({ guid: `g${n}`, n, title: `Issue ${n}`, level, open: true, pin });
const many = (k: number): FieldIssue[] => Array.from({ length: k }, (_, i) => issue(i + 1));
const facts = { located: true, has4d: false };

describe('the choice', () => {
  it('is off by default, at 5 m, and an export without it has no 3D parameter at all', () => {
    const c = defaultChoice();
    expect(c.html.model3d).toBe(false);
    expect(c.html.model3dRadius).toBe(5);
    expect(Object.keys(exportParams(c, many(3))).filter((k) => /model3d/.test(k))).toEqual([]);
    const p = buildPlan(c, many(3), { located: true });
    expect(JSON.stringify(p.html)).not.toMatch(/model3d/);
    expect(estimate(p, { elements: 5000, triangles: 185_000, area: 9000, storeys: 2 }).html).toBe(estimate(buildPlan(restoreChoice(storable(c)), many(3), { located: true }), { elements: 5000 }).html);
  });

  it('on: the operator is asked for the model near each issue, and the overview picture it opens from', () => {
    const c = defaultChoice();
    c.html.model3d = true; c.html.model3dRadius = 10;
    expect(exportParams(c, many(3))).toMatchObject({ model3d: 'near', model3dRadius: 10 });
    expect(buildPlan(c, many(3), { located: true }).html!.params).toMatchObject({ model3d: 'near', model3dRadius: 10, render: true });
    // no pictures asked for: the model brings the overview, because it opens from a picture
    c.html.area = false; c.html.perIssue = false;
    expect(buildPlan(c, many(3), { located: true }).html!.params).toMatchObject({ model3d: 'near', render: true, area: true, shots: false });
    // the PDF alone has none
    c.format = 'pdf';
    expect(Object.keys(exportParams(c, many(3)))).not.toContain('model3d');
    // one page per level: the batch carries it
    const d = defaultChoice();
    d.html.model3d = true; d.perLevel = true;
    const b = buildPlan(d, [...many(2), issue(3, 'L2')], { located: true }).html!;
    expect(b.op).toBe('issues.overheadBatch');
    expect(b.params).toMatchObject({ model3d: 'near', model3dRadius: 5 });
  });

  it('needs the live page: no location or no GPS switches it off, with the reason', () => {
    const c = defaultChoice();
    c.html.model3d = true;
    expect(preconditions(c, many(2), facts).model3d).toBeUndefined();
    expect(preconditions(c, many(2), { located: false, has4d: false }).model3d).toMatch(/location/);
    c.html.gps = false;
    expect(preconditions(c, many(2), facts).model3d).toMatch(/GPS/);
    expect(applyReasons(c, preconditions(c, many(2), facts)).html.model3d).toBe(false);
    expect(c.html.model3d).toBe(true); // the stored choice keeps what the person ticked
  });

  it('is remembered, and a bad radius falls back to 5', () => {
    const c = defaultChoice();
    c.html.model3d = true; c.html.model3dRadius = 3;
    const back = restoreChoice(JSON.parse(JSON.stringify(storable(c))));
    expect(back.html).toMatchObject({ model3d: true, model3dRadius: 3 });
    const bad = restoreChoice({ html: { model3d: true, model3dRadius: 7 } });
    expect(bad.html.model3dRadius).toBe(5);
    expect(MODEL3D_RADII).toEqual([3, 5, 10]);
  });
});

describe('the operator parameters', () => {
  const op = FIELD_EXPORT_OPS.find((o) => o.id === 'issues.exportField')!;
  it('are in the manifest and checked', () => {
    expect(checkParams(op.params, { model3d: 'near', model3dRadius: 5 }).ok).toBe(true);
    expect(checkParams(op.params, { model3d: 'all' }).ok).toBe(false);
    expect(checkParams(op.params, { model3dRadius: 0 }).ok).toBe(false);
  });
  it('make the choice, and none make today\'s choice', () => {
    expect(choiceOfParams({ model3d: 'near', model3dRadius: 10 }).html).toMatchObject({ model3d: true, model3dRadius: 10 });
    expect(choiceOfParams({}).html.model3d).toBe(false);
    expect(choiceOfParams({ model3d: 'none' }).html.model3d).toBe(false);
  });
});

describe('the estimate', () => {
  // the process plant of the review: 185,000 triangles, 20 issues
  const plant = { elements: 5200, triangles: 185_000, area: 7000, storeys: 1 };
  it('adds the viewer code and the model, and the page stays inside 2.5 MB', () => {
    const c = defaultChoice();
    const off3 = estimate(buildPlan(c, many(3), { located: true }), { ...plant, photos: 0 });
    const off = estimate(buildPlan(c, many(20), { located: true }), { ...plant, photos: 0 });
    c.html.model3d = true;
    const on3 = estimate(buildPlan(c, many(3), { located: true }), { ...plant, photos: 0 });
    const on = estimate(buildPlan(c, many(20), { located: true }), { ...plant, photos: 0 });
    expect(on3.html - off3.html).toBeGreaterThan(MODEL3D_PAGE_BYTES);
    // the pictures step down to keep the page inside 2.5 MB
    expect(on.html).toBeLessThanOrEqual(PAGE_BUDGET_3D + 1);
    expect(on.html).toBeLessThan(off.html);
  });
  it('is the viewer code alone for a model without triangles, and never more than 1 MB of model', () => {
    expect(model3dBytes({}, 20, 5)).toBe(MODEL3D_PAGE_BYTES + 2000);
    expect(model3dBytes({ triangles: 5e6, area: 100, storeys: 1 }, 60, 10)).toBeLessThanOrEqual(MODEL3D_PAGE_BYTES + 1024 * 1024);
    expect(model3dTriangles({ triangles: 5e6, area: 100 }, 60, 10)).toBe(150_000);
    expect(model3dTriangles(plant, 20, 10)).toBeGreaterThan(model3dTriangles(plant, 20, 3));
  });
});

// ---------------------------------------------------------------- the page

const el = (id: number, b: number[]): ElementRecord => ({ id, globalId: `G${String(id).padStart(21, '0')}`, ifcClass: 'IfcWall', name: `E${id}`, storey: null, color: [0.8, 0.8, 0.8, 1], bounds: b } as unknown as ElementRecord);
function world(): { src: OverheadSource; sc: SceneModel; topics: FieldTopic[] } {
  const els = [el(0, [0, 0, -30, 40, 3, 0]), el(1, [10, 0, -12, 11, 3, -10])];
  const sc = { schema: 'xray-model/1', units: 'm', originShift: [20, 15, 0], storeys: [{ id: 0, name: 'Grade', elevation: 0 }], elements: els, relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map(els.map((e) => [e.globalId, e.id])) } as unknown as SceneModel;
  // two boxes: a slab 40 x 30 and a wall
  const box = (x0: number, y0: number, z0: number, x1: number, y1: number, z1: number): { p: number[]; i: number[] } => {
    const p = [x0, y0, z0, x1, y0, z0, x1, y1, z0, x0, y1, z0, x0, y0, z1, x1, y0, z1, x1, y1, z1, x0, y1, z1];
    const i = [0, 2, 1, 0, 3, 2, 4, 5, 6, 4, 6, 7, 0, 1, 5, 0, 5, 4, 1, 2, 6, 1, 6, 5, 2, 3, 7, 2, 7, 6, 3, 0, 4, 3, 4, 7];
    return { p, i };
  };
  const a = box(0, 0, -30, 40, 3, 0), b = box(10, 0, -12, 11, 3, -10);
  const geometry: GeometrySource = { position: Float32Array.from([...a.p, ...b.p]), normal: new Float32Array(0), index: Uint32Array.from([...a.i, ...b.i.map((x) => x + 8)]), ranges: [{ start: 0, count: 36 }, { start: 36, count: 36 }], vertexRanges: [{ start: 0, count: 8 }, { start: 8, count: 8 }] };
  const topics = [1, 2, 3].map((n) => topic({ pinNumber: n, title: `Issue ${n}`, topicType: 'Punch', topicStatus: 'Open', pin: { position: [5 + n * 8, 5 + n * 3, 1], elementGuid: n === 1 ? el(1, []).globalId : undefined } }));
  const g = georefFromSite({ lat: 49.1, lon: 8.43, trueNorth: 12 }, [20, 15, 0])!;
  const src: OverheadSource = { modelName: 'Haus.ifc', scene: sc, partition: null, box: null, issues: () => plainIssueSet(topics, sc), isPrivate: () => false, people: false, numberOf: (t) => t.pinNumber ?? 0, georef: g, geoStatus: 'From IfcSite', geometry: () => geometry };
  return { src, sc, topics };
}

describe('the page', () => {
  const { src } = world();
  const d = buildOverhead(src, { region: { kind: 'model' }, filter: false, date: new Date('2026-12-04T10:00:00Z') });
  const ctx = { progress: () => undefined, log: () => undefined } as never;

  it('makes the model of an output file from the pins, anchored element included, and says what it holds', async () => {
    const r = await modelPart(ctx, src, src, d, false, true, 5, new AbortController().signal);
    expect(r.part).not.toBeNull();
    expect(r.part!.elements).toBeGreaterThanOrEqual(2);
    expect(r.part!.triangles).toBeGreaterThan(0);
    expect(r.part!.text).toMatch(/^[A-Za-z0-9+/=]+$/);
    expect(r.part!.runtime.length).toBeGreaterThan(100_000);
    expect(r.notes.join(' ')).toMatch(/model3d: \d+ parts/);
  });

  it('says why there is none: a page without the live map, a source without triangles', async () => {
    expect((await modelPart(ctx, src, src, d, false, false, 5, new AbortController().signal)).notes.join(' ')).toMatch(/live page/);
    const bare: OverheadSource = { ...src };
    delete bare.geometry;
    expect((await modelPart(ctx, bare, bare, d, false, true, 5, new AbortController().signal)).notes.join(' ')).toMatch(/no triangles/);
  });

  it('without the model the page is the page it was: no blocks, same bytes with an empty option', () => {
    const plain = buildOverheadHtml(d, { gps: true });
    expect(plain).not.toMatch(/id="xo-(m3d|f3d)"/);
    expect(buildOverheadHtml(d, { gps: true, model3d: undefined })).toBe(plain);
  });

  it('with the model: two text blocks after the runtime, the same CSP, nothing from the web', async () => {
    const r = await modelPart(ctx, src, src, d, false, true, 5, new AbortController().signal);
    const html = buildOverheadHtml(d, { gps: true, model3d: { text: r.part!.text, runtime: r.part!.runtime } });
    expect(html).toContain(`<meta http-equiv="Content-Security-Policy" content="${contentSecurityPolicy()}">`);
    expect(html).toContain("default-src 'none'");
    expect(html).toContain("connect-src 'none'");
    expect(html).not.toContain('wasm-unsafe-eval');
    const i = html.indexOf('id="xf-runtime"');
    expect(html.indexOf('id="xo-m3d"')).toBeGreaterThan(i);
    expect(html.indexOf('id="xo-f3d"')).toBeGreaterThan(i);
    expect(html).toMatch(/<script type="text\/plain" id="xo-m3d">[A-Za-z0-9+/=]+<\/script>/);
    // nothing that makes the browser fetch (the Directions links are <a>, a tap opens the maps app)
    expect(html.replace(/<a [^>]*>/g, '<a>')).not.toMatch(/\b(src|href)\s*=\s*["']https?:|(?<![A-Za-z])url\(|@import|<link|<img|<iframe|<object|<embed/i);
    expect(html.replace(/<script type="text\/plain" id="xo-(m3d|f3d)">[^<]*<\/script>/g, '')).toBe(buildOverheadHtml(d, { gps: true }));
  });
});
