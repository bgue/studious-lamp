// One data source per page: the scripts of an issue page (the properties panel, Nearby, the live map, the 3D picture, what is new) read the
// public block `xray-issues`; the blocks of their own hold only what no other app can use and nothing the public block has. A browser (Playwright)
// opens the pages and checks that they show what they showed when each had its own copy.
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';
import { georefFromSite } from '../src/map/geo';
import { buildOverhead, plainIssueSet } from '../src/issues/overheadModel';
import type { OverheadData, OverheadSource } from '../src/issues/overheadModel';
import { buildOverheadHtml } from '../src/issues/overheadSvg';
import { attachPhotos, pagePhoto } from '../src/issues/overheadPhotos';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { ElementRecord, SceneModel } from '../src/types';
import { topic } from './field-helpers-a';
// @ts-expect-error plain .mjs without types
import { loadPlaywright } from '../tools/xray/render.mjs';

// globals of the page, used inside `page.evaluate`
declare const XP: any;
declare const XG: any;

vi.setConfig({ testTimeout: 120000 });

const el = (id: number, ifcClass: string, b: [number, number, number, number, number, number]): ElementRecord =>
  ({ id, globalId: `G${String(id).padStart(21, '0')}`, ifcClass, name: `E${id}`, storey: null, color: [1, 1, 1, 1], bounds: b } as ElementRecord);
const sc = { schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [{ id: 0, name: 'Grade', elevation: 0 }], elements: [el(0, 'IfcSlab', [0, 0, -10, 20, 0.3, 0]), el(1, 'IfcPump', [4, 0.3, -4, 6, 2, -2])], relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map() } as unknown as SceneModel;
const JPEG = new Uint8Array(readFileSync(join(__dirname, 'fixtures/photo-exif-gps.jpg')));
const IMG = 'data:image/webp;base64,UklGRg==';

const t1 = topic({ pinNumber: 1, title: 'Leaking seal', topicType: 'Punch', topicStatus: 'Open', priority: 'High', stage: 'Commissioning', description: 'Seal on pump P-101 drips.', dueDate: '2027-01-15T00:00:00Z', pin: { position: [4.5, 3, 1.25] } }, { level: { name: 'Grade', source: 'manual' }, psets: { Field: { Specialty: 'Mechanical', Done: false, Cost: 12.5 } } });
const t2 = topic({ pinNumber: 2, title: 'Loose bolt', topicType: 'RFI', topicStatus: 'Open', priority: 'Low', pin: { position: [8, 2, 0.5] } }, { level: { name: 'Grade', source: 'manual' } });
const t3 = topic({ pinNumber: 3, title: 'Cracked sill', topicType: 'Punch', topicStatus: 'Closed', priority: 'Medium', pin: { position: [9, 2, 0.5] } });
const topics = [t1, t2, t3] as FieldTopic[];
const geo = georefFromSite({ lat: 49.1, lon: 8.43, trueNorth: 12 }, [0, 0, 0])!;
const source = (withGeo: boolean): OverheadSource => ({ modelName: 'Plant.ifc', scene: sc, partition: null, box: null, issues: () => plainIssueSet(topics, sc), isPrivate: () => false, people: false, numberOf: (t) => t.pinNumber ?? 0, ...(withGeo ? { georef: geo, geoStatus: 'From IfcSite' } : {}) });
const build = (o: { withGeo?: boolean; photos?: boolean; since?: boolean; captions?: boolean } = {}): OverheadData => {
  const d = buildOverhead(source(!!o.withGeo), { region: { kind: 'model' }, filter: true, grid: false, detail: true, payload: true, date: new Date('2026-12-04T10:00:00Z') });
  if (o.photos) attachPhotos(d, new Map([[t1.guid, [pagePhoto(JPEG, 240, 120, 'Seal photo', '2026-11-20T08:30:15.000Z', 52.52, 13.405)]]]));
  if (o.since) d.since = { date: '2026-12-01', counts: { new: 1, changed: 1, gone: 0 }, marks: { 1: 'new', 2: 'changed' }, was: { 2: 'Closed' }, gone: [] };
  if (o.captions) d.pins = d.pins.map((p) => ({ ...p, caption: `#${p.n} ${p.title}`, capRank: 4 - p.n }));
  return d;
};
const shots = { area: { src: IMG, w: 1280, h: 800, pins: [[1, 0.2, 0.3], [2, 0.5, 0.5], [3, 0.8, 0.4]] as Array<[number, number, number]> }, shots: { 2: { src: `${IMG}AAAA`, w: 640, h: 400, pins: [[2, 0.5, 0.5]] as Array<[number, number, number]>, own: 2 } }, areaNote: '3D view of the region.' };

const jsonBlocks = (html: string): Map<string, string> => new Map([...html.matchAll(/<script type="application\/json" id="([^"]+)"[^>]*>([\s\S]*?)<\/script>/g)].map((m) => [m[1]!, m[2]!]));

describe('no data twice: the blocks of their own hold nothing the public block has', () => {
  const pages: Array<[string, string]> = [
    ['table page with the panel and photos', buildOverheadHtml(build({ photos: true }))],
    ['table page with the panel, 3D pictures and captions', buildOverheadHtml(build({ captions: true }), { shots })],
    ['live page with the panel and 3D pictures', buildOverheadHtml(build({ withGeo: true, captions: true, photos: true }), { gps: true, shots })],
  ];
  for (const [name, html] of pages) {
    it(`${name}: the issues, their places, the georeference and the titles are in the public block only`, () => {
      const blocks = jsonBlocks(html);
      expect(blocks.has('xray-issues')).toBe(true);
      for (const [id, text] of blocks) {
        if (id === 'xray-issues') continue;
        for (const w of ['Leaking seal', 'Loose bolt', 'Cracked sill', 'Seal on pump', 'Mechanical', t1.guid, t2.guid, 'Seal photo', 'Open', 'Closed']) expect(text, `${id} holds ${w}`).not.toContain(w);
      }
      const pp = blocks.get('xo-pp-data');
      if (pp) {
        // photo bytes only: the key the public block's `ref` points at
        const o = JSON.parse(pp);
        expect(Object.keys(o)).toEqual(['pins']);
        for (const v of Object.values(o.pins) as Array<{ ph: Array<Record<string, unknown>> }>) { expect(Object.keys(v)).toEqual(['ph']); for (const x of v.ph) expect(Object.keys(x)).toEqual(['s']); }
        expect(o.nb).toBeUndefined();
      }
      const geoBlock = blocks.get('xo-geo');
      if (geoBlock) for (const k of ['T', 'pins', 'gps', 'source', 'north', 'ex']) expect(JSON.parse(geoBlock), k).not.toHaveProperty(k);
      const sh = blocks.get('xo-shots');
      if (sh) {
        const o = JSON.parse(sh);
        expect(Object.keys(o).sort()).toEqual(['area', 'shots']);
        for (const im of [o.area, ...Object.values(o.shots)] as Array<Record<string, unknown>>) for (const k of ['w', 'h', 'src']) expect(im, k).not.toHaveProperty(k);
      }
      // each title occurs once in the page's data (the table cell and the pin tooltip are markup, not data)
      expect((html.match(/"title":"Leaking seal"/g) ?? []).length).toBe(1);
    });
  }
  it('the page with photos: the public block points at the bytes, the bytes are once in the page', () => {
    const html = buildOverheadHtml(build({ photos: true }));
    const b64 = /data:image\/jpeg;base64,([A-Za-z0-9+/=]{40})/.exec(html)![1]!;
    expect(html.split(b64).length - 1).toBe(1);
    const block = JSON.parse(jsonBlocks(html).get('xray-issues')!);
    expect(block.issues[0].images[0]).toMatchObject({ id: 'p1', kind: 'photo', ref: '#xo-pp-data/pins/1/ph/0/s', caption: 'Seal photo', takenAt: '2026-11-20T08:30:00Z', lat: 52.52, lon: 13.405 });
  });
});

describe('the pages in a browser, with the data from the public block', () => {
  const pw = loadPlaywright();
  let browser: { newContext(o?: unknown): Promise<{ newPage(): Promise<any>; close(): Promise<void> }>; close(): Promise<void> } | null = null;
  beforeAll(async () => {
    if (!pw) return;
    try { browser = await pw.chromium.launch({ args: ['--disable-gpu'] }); } catch { browser = null; }
  });
  afterAll(async () => { await browser?.close(); });
  const open = async (html: string, viewport = { width: 1400, height: 900 }): Promise<{ page: any; errors: string[]; close(): Promise<void> }> => {
    const ctx = await browser!.newContext({ viewport });
    const page = await ctx.newPage();
    const errors: string[] = [];
    page.on('pageerror', (e: Error) => errors.push(e.message));
    page.on('console', (m: { type(): string; text(): string }) => { if (m.type() === 'error') errors.push(m.text()); });
    await page.setContent(html);
    return { page, errors, close: () => ctx.close() };
  };
  const clickPin = (page: any, n: number) => page.evaluate((k: number) => document.getElementById(`xo-p${k}`)!.dispatchEvent(new MouseEvent('click', { bubbles: true })), n);

  it('a pin click opens the panel on that issue, with its groups from the block, and Next goes on in the table order', async () => {
    if (!browser) return;
    const p = await open(buildOverheadHtml(build(), { layout: { panes: 'plan', panel: 'closed' } }));
    try {
      expect(await p.page.textContent('#xo-pp-h')).toBe('Properties');
      await clickPin(p.page, 1);
      expect(await p.page.textContent('#xo-pp-h')).toBe('#1 Leaking seal');
      const text = (await p.page.innerText('#xo-pp-c')) as string;
      for (const w of ['Punch', 'Open', 'High', 'Commissioning', 'Grade', 'x 4.5 y 3 z 1.25 m', 'Seal on pump P-101 drips.', '2027-01-15', 'Specialty', 'Mechanical', 'Done', 'No', '12.5']) expect(text, w).toContain(w);
      await p.page.click('#xo-pp-next');
      expect(await p.page.textContent('#xo-pp-h')).toBe('#2 Loose bolt');
      await clickPin(p.page, 3);
      expect(await p.page.textContent('#xo-pp-h')).toBe('#3 Cracked sill');
      expect(p.errors).toEqual([]);
    } finally { await p.close(); }
  });

  it('Nearby on the table page: the anchor, the issues around it nearest first, a row picks that issue', async () => {
    if (!browser) return;
    const p = await open(buildOverheadHtml(build(), { layout: { panes: 'plan', panel: 'open' } }));
    try {
      await clickPin(p.page, 1);
      await p.page.click('#xo-nb-go');
      expect(await p.page.textContent('#xo-nb-anchor')).toBe('Near #1 Leaking seal');
      const rows = () => p.page.$$eval('#xo-nb-rows li', (l: Element[]) => l.map((x) => x.querySelector('button')!.getAttribute('data-n')));
      expect(await rows()).toEqual(['2']); // "same level" starts on for an issue with a level, and #3 has none
      await p.page.click('#xo-nb-same');
      expect(await rows()).toEqual(['2', '3']);
      expect(await p.page.textContent('#xo-nb-count')).toContain('2');
      const row = await p.page.innerText('#xo-nb-rows li:first-child');
      expect(row).toContain('#2 Loose bolt');
      expect(row).toMatch(/\d/); // a distance and a bearing from the plan places in the block
      await p.page.click('#xo-nb-rows li:first-child button');
      expect(await p.page.textContent('#xo-pp-h')).toBe('#2 Loose bolt');
      expect(p.errors).toEqual([]);
    } finally { await p.close(); }
  });

  it('the photos: the thumbnail is the embedded picture, its caption and time come from the block', async () => {
    if (!browser) return;
    const p = await open(buildOverheadHtml(build({ photos: true }), { layout: { panes: 'plan', panel: 'open' } }));
    try {
      await clickPin(p.page, 1);
      expect(await p.page.$eval('.xo-tb img', (i: HTMLImageElement) => [i.getAttribute('src')!.slice(0, 23), i.alt, i.getAttribute('data-issue'), i.getAttribute('data-image-kind')])).toEqual(['data:image/jpeg;base64,', 'Seal photo', '1', 'photo']);
      await p.page.click('.xo-tb');
      expect(await p.page.textContent('.xo-big .xo-bc')).toBe('Seal photo \u00b7 2026-11-20 08:30 UTC \u00b7 52.52000, 13.40500');
      expect(p.errors).toEqual([]);
    } finally { await p.close(); }
  });

  it("what is new: the marks, the checkbox that keeps the new and changed only, and nothing else of the page changes", async () => {
    if (!browser) return;
    const p = await open(buildOverheadHtml(build({ since: true }), { layout: { panes: 'plan', panel: 'closed' } }));
    try {
      expect(await p.page.isVisible('#xo-r3')).toBe(true);
      await p.page.check('#xo-newonly');
      expect(await p.page.isVisible('#xo-r3')).toBe(false);
      expect(await p.page.isVisible('#xo-r1')).toBe(true);
      expect(await p.page.evaluate(() => getComputedStyle(document.getElementById('xo-p3')!).display)).toBe('none');
      // the panel still opens on a marked issue
      await p.page.uncheck('#xo-newonly');
      await clickPin(p.page, 2);
      expect(await p.page.textContent('#xo-pp-h')).toBe('#2 Loose bolt');
      expect(p.errors).toEqual([]);
    } finally { await p.close(); }
  });

  it('the live page: the pins of the script are the block\'s issues with the colour and caption of the pin on the plan; the panel works there too', async () => {
    if (!browser) return;
    const p = await open(buildOverheadHtml(build({ withGeo: true, captions: true }), { gps: true, layout: { panes: 'plan', panel: 'closed' } }), { width: 1400, height: 900 });
    try {
      const pins = await p.page.evaluate(() => (window as any).XO.pins);
      expect(pins.map((x: { n: number; t: string; s: string; o: number; p: number; lv?: string; cap?: string }) => [x.n, x.t, x.s, x.o, x.p, x.lv, x.cap])).toEqual([
        [1, 'Leaking seal', 'Open', 1, 1, 'Grade', '#1 Leaking seal'], [2, 'Loose bolt', 'Open', 1, 3, 'Grade', '#2 Loose bolt'], [3, 'Cracked sill', 'Closed', 0, 2, undefined, '#3 Cracked sill'],
      ]);
      for (const x of pins) expect(x.c).toBe(await p.page.getAttribute(`#xo-p${x.n}`, 'data-c'));
      expect((await p.page.evaluate(() => (window as any).XO.page)).ex).toBe('2026-12-04T10:00:00.000Z');
      // a pin picked on the map opens the panel; the block's georeference is what the page maps with
      await p.page.evaluate(() => (window as any).XO.select(1));
      expect(await p.page.textContent('#xo-pp-h')).toBe('#1 Leaking seal');
      const [ll, lat] = await p.page.evaluate(() => { const g = XP.page.frame.georef; return [XG.planToLL({ lat: g.lat, lon: g.lon, rot: g.rotation, sc: g.scale, sx: g.shift[0], sy: g.shift[1] }, 4.5, 3), XP.by[1].lat]; });
      expect(ll[0]).toBeCloseTo(lat, 5);
      expect(p.errors).toEqual([]);
    } finally { await p.close(); }
  });

  it('the 3D picture: the size comes from the block\'s image entries, the pin colour and title from the page, its own picture swaps in for an issue that has one', async () => {
    if (!browser) return;
    const p = await open(buildOverheadHtml(build({ captions: true }), { shots, layout: { panes: 'both', panel: 'closed' } }));
    try {
      expect(await p.page.textContent('#xo-shot-title')).toBe('3D view of the area');
      expect(await p.page.getAttribute('#xo-3dsvg', 'viewBox')).toBe('0 0 1280 800');
      expect(await p.page.$$eval('#xo-3dsvg .xo-q', (q: Element[]) => q.map((x) => x.getAttribute('data-n')))).toEqual(['1', '2', '3']);
      // the colours are the colours of the pins of the plan
      const same = await p.page.evaluate(() => [1, 2, 3].every((n) => document.querySelector(`#xo-q${n} circle`)!.getAttribute('fill') === document.getElementById(`xo-p${n}`)!.getAttribute('data-c')));
      expect(same).toBe(true);
      expect(await p.page.textContent('#xo-q2 title')).toBe('#2 Loose bolt');
      await clickPin(p.page, 2);
      expect(await p.page.textContent('#xo-shot-title')).toBe('#2 Loose bolt');
      expect(await p.page.getAttribute('#xo-3dsvg', 'viewBox')).toBe('0 0 640 400');
      expect(await p.page.getAttribute('#xo-img', 'src')).toBe(`${IMG}AAAA`);
      expect(await p.page.isVisible('#xo-back')).toBe(true);
      // the captions of the picture are the captions of the pins
      expect(await p.page.$$eval('#xo-3dcaps .xg-cap', (c: Element[]) => c.map((x) => x.textContent))).toContain('#2 Loose bolt');
      expect(p.errors.filter((e) => !/ERR_INVALID_URL/.test(e))).toEqual([]); // the test pictures are not real images
    } finally { await p.close(); }
  });
});
