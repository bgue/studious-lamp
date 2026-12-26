// The GPS part of the overhead HTML: the transform that goes into the page (plan metres <-> latitude and longitude, evaluated from the very
// text the page runs), distance and bearing, the calibration with one and two pins, the builder (nothing external, a CSP that allows no host), the privacy of the script, and the operator params.
import { describe, expect, it } from 'vitest';
import { enuOf, georefFromMapConversion, georefFromSite, projectToLatLon, utmForward, viewerToEnu, latLonOfEnu } from '../src/map/geo';
import type { Georef } from '../src/map/geo';
import { GPS_MATH_JS, contentSecurityPolicy, geoOf, isOpenIssue, planToLatLon } from '../src/issues/overheadGps';
import { priorityRank } from '../src/issues/overheadNearby';
import { buildOverhead, plainIssueSet } from '../src/issues/overheadModel';
import type { OverheadSource } from '../src/issues/overheadModel';
import { buildOverheadHtml } from '../src/issues/overheadSvg';
import { issuesOverhead } from '../src/issues/overheadOpImpl';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { ElementRecord, MapConversion, SceneModel } from '../src/types';
import { topic } from './field-helpers-a';

interface Tr { lat: number; lon: number; rot: number; sc: number; sx: number; sy: number }
type P = [number, number];
interface Cal { ox: number; oy: number; rot: number; px: number; py: number }
// the page's own maths, as the page evaluates it
const XG = new Function(`${GPS_MATH_JS}; return XG;`)() as {
  planToLL(T: Tr, x: number, y: number): P; llToPlan(T: Tr, lat: number, lon: number): P; vecToEnu(T: Tr, x: number, y: number): P;
  bearing(e: number, n: number): number; compass(b: number): string; fmtDist(m: number): string; haversine(a: number, b: number, c: number, d: number): number;
  initialBearing(a: number, b: number, c: number, d: number): number; CAL0: Cal; calApply(c: Cal, p: P): P; calInvert(c: Cal, p: P): P;
  cal1(r: P, p: P): Cal; cal2(r1: P, p1: P, r2: P, p2: P): Cal | null;
  isOpen(status: string): boolean; prank(priority: string): number;
};
const trOf = (g: Georef, shift: [number, number]): Tr => ({ lat: g.lat, lon: g.lon, rot: g.rotation, sc: g.scale, sx: shift[0], sy: shift[1] });
const mc = (e: number, n: number, a = 1, o = 0, scale = 1): MapConversion => ({ eastings: e, northings: n, height: 0, xAxisAbscissa: a, xAxisOrdinate: o, scale, crs: { epsg: 25832 } });

describe('the transform embedded in the page', () => {
  const [E, N] = utmForward(49.1, 8.43, 32, false);
  const shift: [number, number] = [6, 5];
  const rotated = (deg: number): MapConversion => mc(E, N, Math.cos((deg * Math.PI) / 180), Math.sin((deg * Math.PI) / 180));

  it('round-trips latitude/longitude and plan points within 0.1 m over 1 km, for any rotation', () => {
    for (const deg of [0, 30, -75, 180]) {
      const g = georefFromMapConversion(rotated(deg), [shift[0], shift[1], 0])!;
      const T = trOf(g, shift);
      for (const [dx, dy] of [[0, 0], [1000, 0], [0, 1000], [-700, 700], [500, -900]] as P[]) {
        const x = shift[0] + dx, y = shift[1] + dy;
        const [lat, lon] = XG.planToLL(T, x, y);
        const [bx, by] = XG.llToPlan(T, lat, lon);
        expect(Math.hypot(bx - x, by - y)).toBeLessThan(0.1);
      }
    }
  });

  it('takes its rotation from IfcMapConversion: project +X lands where the map conversion puts it', () => {
    for (const deg of [0, 30, -75]) {
      const m = rotated(deg);
      const g = georefFromMapConversion(m, [shift[0], shift[1], 0])!;
      const T = trOf(g, shift);
      for (const [x, y] of [[shift[0] + 300, shift[1]], [shift[0] - 120, shift[1] + 450], [shift[0] + 800, shift[1] - 400]] as P[]) {
        const [lat, lon] = XG.planToLL(T, x, y);
        const want = projectToLatLon(m, x, y)!;
        const [e, n] = enuOf(lat, lon, want[0], want[1]);
        expect(Math.hypot(e, n)).toBeLessThan(0.1);
      }
    }
    // the rotation is the model's +Y bearing from true north, clockwise: 30 degrees of project X means -30 degrees of rotation
    // (plus the grid convergence of zone 32 at 8.43 E, a little under half a degree)
    expect(Math.abs(georefFromMapConversion(rotated(30), [0, 0, 0])!.rotation + 30)).toBeLessThan(0.6);
  });

  it('is the same maths as src/map/geo.ts (and the TypeScript twin planToLatLon)', () => {
    const g = georefFromSite({ lat: 49.1, lon: 8.43, trueNorth: 20 }, [shift[0], shift[1], 0])!;
    const T = trOf(g, shift);
    const geo = geoOf(g, shift, 'From IfcSite');
    for (const [x, y] of [[0, 0], [40, -13], [-600, 250]] as P[]) {
      const [lat, lon] = XG.planToLL(T, x, y);
      const [e, n] = viewerToEnu(g, x - shift[0], -(y - shift[1]));
      const [lat2, lon2] = latLonOfEnu(e, n, g.lat, g.lon);
      expect(lat).toBeCloseTo(lat2, 10);
      expect(lon).toBeCloseTo(lon2, 10);
      expect(planToLatLon(geo, x, y)[0]).toBeCloseTo(lat, 10);
    }
  });

  it('has the viewer origin at the middle of the model: the shift point is the Georef point', () => {
    const g = georefFromSite({ lat: 49.1, lon: 8.43 }, [0, 0, 0])!;
    const [lat, lon] = XG.planToLL(trOf(g, [6, 5]), 6, 5);
    expect(lat).toBeCloseTo(g.lat, 12);
    expect(lon).toBeCloseTo(g.lon, 12);
  });
});

describe('distance and bearing', () => {
  const T: Tr = { lat: 49, lon: 8, rot: 0, sc: 1, sx: 0, sy: 0 };
  it('says 38 m NE for a 27 m east, 27 m north offset', () => {
    const [e, n] = XG.vecToEnu(T, 27, 27);
    expect(XG.fmtDist(Math.hypot(e, n))).toBe('38 m');
    expect(XG.bearing(e, n)).toBeCloseTo(45, 6);
    expect(XG.compass(XG.bearing(e, n))).toBe('NE');
  });
  it('names the eight points and wraps at north', () => {
    expect([0, 44, 90, 135, 180, 225, 270, 315, 359].map((b) => XG.compass(b))).toEqual(['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW', 'N']);
  });
  it('turns with the model: with +Y pointing east, plan north is true east', () => {
    const [e, n] = XG.vecToEnu({ ...T, rot: 90 }, 0, 10);
    expect(XG.bearing(e, n)).toBeCloseTo(90, 6);
    expect(Math.hypot(e, n)).toBeCloseTo(10, 6);
  });
  it('formats metres and kilometres', () => {
    expect(XG.fmtDist(7.4)).toBe('7 m');
    expect(XG.fmtDist(999)).toBe('999 m');
    expect(XG.fmtDist(1234)).toBe('1.2 km');
    expect(XG.fmtDist(23456)).toBe('23 km');
  });
  it('measures far positions on the sphere (a degree of latitude is 111.2 km) with the bearing to it', () => {
    expect(XG.haversine(48, 8, 49, 8)).toBeGreaterThan(111000);
    expect(XG.haversine(48, 8, 49, 8)).toBeLessThan(111400);
    expect(XG.initialBearing(48, 8, 49, 8)).toBeCloseTo(0, 6);
    expect(XG.initialBearing(0, 0, 0, 1)).toBeCloseTo(90, 6);
  });
});

describe('calibration', () => {
  const near = (a: P, b: P, tol = 1e-9): void => { expect(Math.hypot(a[0] - b[0], a[1] - b[1])).toBeLessThan(tol); };
  it('is the identity until a pin is used', () => {
    near(XG.calApply(XG.CAL0, [12, -7]), [12, -7]);
  });
  it('one pin shifts by the offset: the position at the pin becomes the pin', () => {
    const raw: P = [100.4, 52.9], pin: P = [96, 50];
    const c = XG.cal1(raw, pin);
    near(XG.calApply(c, raw), pin);
    near(XG.calApply(c, [110, 60]), [110 - 4.4, 60 - 2.9]);
    expect(c.rot).toBe(0);
    near(XG.calInvert(c, XG.calApply(c, [33, 21])), [33, 21]);
  });
  it('two pins fix the rotation too: both positions land on their pins, other points turn by the same angle', () => {
    // the ground truth is a plan turned by 7 degrees about (0,0) and shifted by (5,-3); the raw positions come from that
    const rot = (7 * Math.PI) / 180;
    const toRaw = (p: P): P => [Math.cos(-rot) * p[0] - Math.sin(-rot) * p[1] - 5, Math.sin(-rot) * p[0] + Math.cos(-rot) * p[1] + 3];
    const p1: P = [20, 10], p2: P = [80, 40], p3: P = [10, 90];
    const c = XG.cal2(toRaw(p1), p1, toRaw(p2), p2)!;
    expect(c).not.toBeNull();
    near(XG.calApply(c, toRaw(p1)), p1);
    near(XG.calApply(c, toRaw(p2)), p2, 1e-6);
    near(XG.calApply(c, toRaw(p3)), p3, 1e-6);
    expect(c.rot).toBeCloseTo(rot, 9);
    near(XG.calInvert(c, p3), toRaw(p3), 1e-6);
  });
  it('two pins closer than 5 m cannot fix a rotation', () => {
    expect(XG.cal2([0, 0], [1, 1], [2, 1], [3, 2])).toBeNull();
    expect(XG.cal2([0, 0], [0, 0], [40, 0], [2, 0])).toBeNull(); // the pins
    expect(XG.cal2([0, 0], [0, 0], [2, 0], [40, 0])).toBeNull(); // the positions
  });
});

// ---------------------------------------------------------------- the builder

const el = (id: number): ElementRecord => ({ id, globalId: `G${String(id).padStart(21, '0')}`, ifcClass: 'IfcSlab', name: `E${id}`, storey: null, color: [1, 1, 1, 1], bounds: [0, 0, -30, 40, 0.3, 0] } as unknown as ElementRecord);
function sceneOf(): SceneModel {
  const els = [el(0)];
  return { schema: 'xray-model/1', units: 'm', originShift: [20, 15, 0], storeys: [{ id: 0, name: 'Grade', elevation: 0 }], elements: els, relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map(els.map((e) => [e.globalId, e.id])) } as unknown as SceneModel;
}
function pinTopic(n: number, x: number, y: number, status = 'Open'): FieldTopic {
  return topic({ pinNumber: n, title: `Issue ${n} <b>`, topicType: 'Punch', topicStatus: status, pin: { position: [x, y, 1] } });
}
function dataOf(withGeo: boolean) {
  const sc = sceneOf();
  const topics = [pinTopic(1, 5, 5), pinTopic(2, 30, 20), pinTopic(3, 38, 10, 'Closed')];
  const g = georefFromSite({ lat: 49.1, lon: 8.43, trueNorth: 12 }, [20, 15, 0])!;
  const src: OverheadSource = {
    modelName: 'Haus.ifc', scene: sc, partition: null, box: null, issues: () => plainIssueSet(topics, sc), isPrivate: () => false, people: false, numberOf: (t) => t.pinNumber ?? 0,
    ...(withGeo ? { georef: g, geoStatus: 'From IfcSite' } : {}),
  };
  return { d: buildOverhead(src, { region: { kind: 'model' }, filter: false, payload: true, date: new Date('2026-12-04T10:00:00Z') }), g, src };
}

describe('overhead data with a location', () => {
  it('has the transform and each pin\'s latitude and longitude, and north from the location', () => {
    const { d, g } = dataOf(true);
    expect(d.geo).toMatchObject({ lat: g.lat, lon: g.lon, rotation: 12, scale: 1, shift: [20, 15], source: 'site', status: 'From IfcSite' });
    expect(d.northDeg).toBe(12);
    for (const p of d.pins) {
      const [lat, lon] = XG.planToLL(trOf(g, [20, 15]), p.x, p.y);
      expect(p.lat).toBeCloseTo(lat, 6);
      expect(p.lon).toBeCloseTo(lon, 6);
    }
  });
  it('has none without one', () => {
    const { d } = dataOf(false);
    expect(d.geo).toBeUndefined();
    expect(d.pins[0]!.lat).toBeUndefined();
  });
});

// anything that makes the browser fetch: the Directions links are <a> (a tap opens the maps app), not fetches
const ext = /\b(src|href)\s*=\s*["']https?:|(?<![A-Za-z])url\(|@import|<link|<img|<iframe|<object|<embed|<image\b/i;
const noAnchors = (h: string): string => h.replace(/<a [^>]*>/g, '<a>');

describe('what the page computes from the public block, as the TypeScript twins do', () => {
  it('open or closed from the status text, and the priority rank', () => {
    for (const st of ['Open', 'open', ' Closed ', 'Resolved', 'Done', 'In Review', 'Cancelled', 'canceled', 'Fixed', 'Verified', 'Rejected', '', 'New']) expect(XG.isOpen(st)).toBe(isOpenIssue(st));
    for (const p of ['Critical', 'urgent', 'P0', '1', 'High', 'major', 'Medium', 'Normal', 'Low', 'trivial', '4', '', 'whatever']) expect(XG.prank(p)).toBe(priorityRank(p));
    expect(XG.prank(undefined as unknown as string)).toBe(9);
  });
});

describe('the HTML builder', () => {
  it('without gps is the plain table page, with a CSP that allows no host', () => {
    const { d } = dataOf(true);
    const html = buildOverheadHtml(d);
    expect(html).not.toMatch(/xo-geo|geolocation/);
    expect(html).toContain(`<meta http-equiv="Content-Security-Policy" content="${contentSecurityPolicy()}">`);
    expect(html).toContain("img-src data:;");
    expect(html).toContain("connect-src 'none'");
    expect(html).not.toMatch(/https?:/);
  });

  it('with gps: the transform and the pins\' places, the buttons, no request of any kind, no host in the CSP', () => {
    const { d } = dataOf(true);
    const html = buildOverheadHtml(d, { gps: true });
    // the page's script reads the places from the public block, not from a block of its own
    const block = JSON.parse(/id="xray-issues"[^>]*>([\s\S]*?)<\/script>/.exec(html)![1]!);
    expect(block.frame.georef).toMatchObject({ lat: d.geo!.lat, lon: d.geo!.lon, rotation: 12, scale: 1, shift: [20, 15] });
    expect(block.issues.map((p: { n: number; lat: number }) => [p.n, typeof p.lat])).toEqual([[1, 'number'], [2, 'number'], [3, 'number']]);
    expect(block.issues.map((p: { status: string }) => XG.isOpen(p.status))).toEqual([true, true, false]); // the closed one is not an open issue
    const json = JSON.parse(/<script type="application\/json" id="xo-geo">([\s\S]*?)<\/script>/.exec(html)![1]!);
    for (const k of ['T', 'pins', 'gps', 'source', 'north', 'ex', 'tiles']) expect(k in json).toBe(false);
    expect(json.bounds).toHaveLength(4);
    for (const id of ['xo-gps-btn', 'xo-follow', 'xo-next', 'xo-here', 'xo-calreset', 'xo-nav-dir', 'xo-compass', 'xo-hup', 'xo-nav-turn', 'xo-rose', 'xo-face', 'xo-cl', 'xo-cl-list']) expect(html).toContain(`id="${id}"`);
    expect(html).toContain("img-src data:;");
    expect(noAnchors(html)).not.toMatch(ext);
    // a crew reads what to do, not how the page works: that is in the manual
    const seen = html.replace(/<style>[\s\S]*?<\/style>|<script type="application\/json"[\s\S]*?<\/script>|<meta[^>]*>/g, '');
    for (const w of [/(this|the) (browser|device)\b(?! (loses|runs))/i, /in memory/i, /network/i, /https\)|plain http/i, /nothing from the web/i, /IfcMapConversion|From IfcSite|EPSG:/, /elements drawn as/, /calibrat(ed|ion:)/i, /position fix/i, /bcf\b(?!zip)/i]) {
      const strings = [...seen.replace(/<script[\s\S]*?<\/script>/g, '').matchAll(/>([^<]+)<|(?:title|aria-label|placeholder)="([^"]*)"/g)].map((m) => m[1] ?? m[2]!).concat([...seen.matchAll(/msg\('[a-z]+','([^']*)'/g)].map((m) => m[1]!));
      expect(strings.filter((s) => w.test(s))).toEqual([]);
    }
    expect(html).not.toContain('<b>Issue 1'); // titles are escaped in the table
    expect(html).toContain('Issue 1 &lt;b&gt;');
  });

  it('refuses gps for a model with no location, naming where to set one', () => {
    expect(() => buildOverheadHtml(dataOf(false).d, { gps: true })).toThrow(/no location.*Align manually/);
  });

  it('marks on site are on by default and off with marks:false (the page data says so)', () => {
    const d = dataOf(true).d;
    expect(buildOverheadHtml(d, { gps: true })).toMatch(/"mk":1/);
    expect(buildOverheadHtml(d, { gps: true, marks: false })).not.toMatch(/"mk":1/);
  });

  it('the script of the page sends nothing: no network API, no position in any URL it builds', () => {
    const html = buildOverheadHtml(dataOf(true).d, { gps: true });
    const scripts = [...html.matchAll(/<script(?: id="xf-runtime")?>([\s\S]*?)<\/script>/g)].map((m) => m[1]).join('\n');
    expect(scripts).not.toMatch(/\b(fetch|XMLHttpRequest|sendBeacon|WebSocket|EventSource|importScripts|postMessage|document\.cookie)\b/);
    // `new Image` stays out of the page's own script; the field runtime draws photos on a canvas and may decode one (src/field/photo.ts)
    const own = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]).join('\n');
    expect(own).not.toMatch(/\b(indexedDB|new Image)\b/);
    // IndexedDB (the photos of the field marks) is the runtime's only: the position is never put there (nothing in src/field reads it)
    const rt = /<script id="xf-runtime">([\s\S]*?)<\/script>/.exec(html)![1]!;
    expect(rt).not.toMatch(/geolocation|watchPosition|getCurrentPosition|latitude|longitude/);
    // the only URLs the script builds: the maps-app links (the issue's place)
    const urls = [...scripts.matchAll(/['"](geo:|https?:\/\/)[^'"]*['"]/g)].map((m) => m[0]);
    expect(urls.length).toBeGreaterThan(2);
    for (const u of urls) expect(u).not.toMatch(/me\.|lat\b.*me|coords|latitude|longitude/);
    // the only storage is localStorage for the calibration, wrapped in try/catch
    const uses = scripts.match(/localStorage\.\w+/g) ?? [];
    expect(uses.length).toBeGreaterThan(0);
    for (const m of scripts.matchAll(/localStorage\./g)) expect(scripts.slice(Math.max(0, m.index! - 60), m.index!)).toMatch(/try\{/);
    // the device position is only ever stored in `me` (memory) and, as offsets, in the calibration
    expect(scripts).not.toMatch(/localStorage\.setItem\([^)]*\bme\b/);
  });
});

describe('issues.overhead params', () => {
  it('has gps with a clear refusal for a model with no location, and for SVG', async () => {
    const { src } = dataOf(false);
    const run = (p: Record<string, unknown>) => issuesOverhead.execute({ model: { scene: src.scene, files: [{ name: 'Haus.ifc' }] }, issues: null, io: { write: async () => undefined }, services: new Map() } as never, p as never);
    expect(await run({ format: 'html', gps: true })).toMatchObject({ ok: false, error: { code: 'bad_params', message: expect.stringMatching(/no location/) } });
    expect(await run({ format: 'svg', gps: true })).toMatchObject({ ok: false, error: { code: 'bad_params', message: expect.stringMatching(/format html/) } });
  });
});

describe('issues.overhead headless with a located model (FZK-Haus: IfcSite latitude and longitude)', () => {
  it('writes the live page with the place of the site; a model with no location is refused, and the CLI path is the same', async () => {
    const { readFileSync } = await import('node:fs');
    const { createHeadlessContext } = await import('../src/ops/headlessContext');
    const { registerBuiltinOps } = await import('../src/ops/builtin');
    const { createRegistry } = await import('../src/ops/registry');
    const { modelIfc, wasmPath } = await import('./ifcsave-helpers');
    const reg = createRegistry();
    registerBuiltinOps(reg);
    const writes = new Map<string, string>();
    const io = { read: async () => { throw new Error('no read'); }, write: async (n: string, d: string | Uint8Array) => { writes.set(n, typeof d === 'string' ? d : new TextDecoder().decode(d)); } };
    const open = (name: string) => createHeadlessContext({ files: [{ name, bytes: new Uint8Array(readFileSync(modelIfc(name))) }], wasmPath, io });
    const fzk = await open('AC20-FZK-Haus.ifc');
    const r = await reg.run('issues.overhead', { format: 'html', gps: true }, fzk.ctx);
    expect(r).toMatchObject({ ok: true, value: { file: 'AC20-FZK-Haus-issues-model.html' } });
    const html = writes.get('AC20-FZK-Haus-issues-model.html')!;
    const blockGeo = (t: string) => JSON.parse(/id="xray-issues"[^>]*>([\s\S]*?)<\/script>/.exec(t)![1]!).frame.georef;
    expect(blockGeo(html).lat).toBeCloseTo(49.1, 1);
    expect(blockGeo(html).lon).toBeCloseTo(8.44, 1);
    expect(html).toContain('id="xo-geo"');
    // the Process-Plant sample has a (fictional) location too: UTM 14N, turned 12 degrees
    const pp = await open('Process-Plant.ifc');
    expect(await reg.run('issues.overhead', { format: 'html', gps: true }, pp.ctx)).toMatchObject({ ok: true });
    const ppGeo = blockGeo(writes.get('Process-Plant-issues-model.html')!);
    expect(ppGeo.lat).toBeCloseTo(34.206, 2);
    expect(ppGeo.lon).toBeCloseTo(-101.903, 2);
    // a model with no location is refused
    const bs = await open('Linear-Bridge.ifc');
    expect(await reg.run('issues.overhead', { format: 'html', gps: true }, bs.ctx)).toMatchObject({ ok: false, error: { code: 'bad_params', message: expect.stringMatching(/no location.*Align manually/) } });
    expect(await reg.run('issues.overhead', { format: 'html' }, bs.ctx)).toMatchObject({ ok: true });
  });
});
