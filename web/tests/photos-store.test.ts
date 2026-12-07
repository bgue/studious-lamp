// Photos on issues: the photo store, the references on the issue, delete with undo, the storage line and the quota warning.
import { describe, expect, it } from 'vitest';
import type { BcfTopic } from '../src/bcf/model';
import { PhotoService } from '../src/photos/service';
import { MemoryPhotoStore, formatBytes, quotaWarning } from '../src/photos/store';
import { cleanMarkup, cleanPhoto, portablePhoto } from '../src/photos/model';
import type { PhotoShape } from '../src/photos/model';
import { isMinimalExif, readExif, stripJpeg } from '../src/photos/exif';
import { nodeMod } from './bcf-helpers';
import { topic } from './field-helpers-a';

const fs = nodeMod('node:fs');
const FIXTURE = new Uint8Array(fs.readFileSync(decodeURIComponent(new URL('./fixtures/photo-exif-gps.jpg', import.meta.url).pathname)));
const CLEAN = stripJpeg(FIXTURE);

function setup() {
  const t = topic({ title: 'Cracked sill' }) as unknown as BcfTopic;
  let touched = 0;
  const store = new MemoryPhotoStore();
  const svc = new PhotoService(
    { topic: (g) => (g === t.guid ? t : undefined), touch: () => { touched++; } },
    store,
    { async decode(_b, o) { return { width: o >= 5 ? 120 : 240, height: o >= 5 ? 240 : 120, async encode() { return CLEAN; } }; } },
    async (base) => base,
  );
  return { t, store, svc, touched: () => touched };
}
const ARROW: PhotoShape = { kind: 'arrow', colour: '#e5392d', points: [[0.1, 0.1], [0.6, 0.7]] };

describe('the references on an issue', () => {
  it('a photo is a small record on the topic; the bytes are in the store, not in the JSON', async () => {
    const { t, store, svc } = setup();
    const r = await svc.add(t.guid, [await svc.prepare(FIXTURE)], { markups: [[ARROW]] });
    expect(r.photos).toHaveLength(1);
    const json = JSON.stringify(t);
    expect(t.photos).toHaveLength(1);
    expect(json).toContain(r.photos[0]!.id);
    expect(json).not.toContain('/9j/');
    expect(json.length).toBeLessThan(1500);
    const row = await store.get(r.photos[0]!.id);
    expect(row?.issue).toBe(t.guid);
    expect(row?.base.size).toBeGreaterThan(100);
    expect(row?.flat).toBeTruthy();
    expect(r.photos[0]!.markup).toEqual([ARROW]);
  });
  it('every photo has a caption (empty by default) and a taken-at time', async () => {
    const { t, svc } = setup();
    const { photos } = await svc.add(t.guid, [await svc.prepare(FIXTURE)]);
    expect(photos[0]!.caption).toBe('');
    expect(Number.isNaN(Date.parse(photos[0]!.takenAt))).toBe(false);
    expect(svc.setCaption(t.guid, photos[0]!.id, 'Crack at the sill')).toBe(true);
    expect(svc.find(t.guid, photos[0]!.id)?.caption).toBe('Crack at the sill');
  });
  it('the record carries the photo\'s own time and position, and nothing of the device or the owner', async () => {
    const { t, svc } = setup();
    await svc.add(t.guid, [await svc.prepare(FIXTURE)]);
    const ph = t.photos![0]!;
    expect(ph.takenAt).toBe('2026-11-20T08:30:15.000Z');
    expect(ph.lat).toBeCloseTo(52.52, 4);
    expect(ph.lon).toBeCloseTo(13.405, 4);
    expect(ph.alt).toBeCloseTo(34.5, 2);
    expect(ph.heading).toBeCloseTo(123.5, 2);
    const keys = Object.keys(ph).sort();
    expect(keys.every((k) => ['id', 'caption', 'takenAt', 'lat', 'lon', 'alt', 'heading', 'gpsAt', 'width', 'height', 'mime', 'markup', 'origin', 'data'].includes(k))).toBe(true);
    const json = JSON.stringify(t.photos);
    for (const w of ['ExampleCam', 'Jane Owner', 'SERIAL', 'MAKERNOTE']) expect(json).not.toContain(w);
    // the stored picture has the minimal block with the same values
    const bytes = new Uint8Array(await (await svc.store.get(ph.id))!.base.arrayBuffer());
    expect(isMinimalExif(bytes)).toBe(true);
    expect(readExif(bytes).gps?.lat).toBeCloseTo(52.52, 4);
    expect(readExif(bytes).takenAt).toBe(ph.takenAt);
  });
  it('the flattened copy of a marked photo keeps the time and position too', async () => {
    const { t, svc } = setup();
    const { photos } = await svc.add(t.guid, [await svc.prepare(FIXTURE)], { markups: [[ARROW]] });
    const row = (await svc.store.get(photos[0]!.id))!;
    const flat = new Uint8Array(await row.flat!.arrayBuffer());
    expect(readExif(flat).gps?.lon).toBeCloseTo(13.405, 4);
    expect(isMinimalExif(flat)).toBe(true);
  });
  it('lists the photos in the order they were taken', async () => {
    const { t, svc } = setup();
    const a = (await svc.add(t.guid, [await svc.prepare(FIXTURE)], { takenAt: '2026-12-02T00:00:00.000Z' })).photos[0]!;
    const b = (await svc.add(t.guid, [await svc.prepare(FIXTURE)], { takenAt: '2026-12-01T00:00:00.000Z' })).photos[0]!;
    expect(svc.photosOf(t.guid).map((x) => x.id)).toEqual([b.id, a.id]);
    expect(t.photos!.map((x) => x.id)).toEqual([a.id, b.id]);
  });
  it('the stored work copy of a photo carries no picture bytes', async () => {
    const { t, svc } = setup();
    const { photos } = await svc.add(t.guid, [await svc.prepare(FIXTURE)]);
    const withData = { ...photos[0]!, data: { base: CLEAN } };
    expect('data' in portablePhoto(withData)).toBe(false);
  });
  it('cleans what a stored or imported record says', () => {
    expect(cleanPhoto({ id: 'x' })).toBeNull();
    const p = cleanPhoto({ id: 'abc', caption: 'c'.repeat(900), takenAt: '2026-01-01T00:00:00Z', width: 10, height: 20, mime: 'image/jpeg', lat: 1, lon: 2, alt: 3, heading: 400, markup: [{ kind: 'arrow', colour: 'red', points: [[2, 2], [0.5, 0.5]] }, { kind: 'nope', colour: '#000000', points: [] }] });
    expect(p?.caption.length).toBe(500);
    expect(p && 'gps' in p).toBe(false);
    expect(p?.lat).toBe(1);
    expect(p?.lon).toBe(2);
    expect(p?.alt).toBe(3);
    expect(p && 'heading' in p).toBe(false);
    expect(p?.markup?.length ?? 0).toBeLessThanOrEqual(1);
    expect(cleanMarkup([{ kind: 'circle', colour: '#00ff00', points: [[0.5, 0.5], [0.7, 0.5]] }])).toHaveLength(1);
  });
});

describe('delete and undo', () => {
  it('delete is a tombstone: the bytes are kept until the store is purged, undo puts the record back in place', async () => {
    const { t, store, svc } = setup();
    const { photos } = await svc.add(t.guid, [await svc.prepare(FIXTURE), await svc.prepare(FIXTURE)]);
    const [a, b] = photos as [typeof photos[0], typeof photos[0]];
    const undo = await svc.remove(t.guid, a.id);
    expect(undo).toBeTruthy();
    expect(t.photos!.map((p) => p.id)).toEqual([b.id]);
    expect(await store.ids()).toEqual([b.id]);
    expect((await store.get(a.id))?.deleted).toBe(true);
    await undo!();
    expect(t.photos!.map((p) => p.id)).toEqual([a.id, b.id]);
    expect(await store.ids()).toHaveLength(2);
  });
  it('purging at the next open drops deleted bytes for good', async () => {
    const { t, store, svc } = setup();
    const { photos } = await svc.add(t.guid, [await svc.prepare(FIXTURE)]);
    await svc.remove(t.guid, photos[0]!.id);
    expect(await store.purgeDeleted()).toBe(1);
    expect(await store.get(photos[0]!.id)).toBeNull();
  });
  it('removing the last photo leaves the topic without the field, and an unknown id is refused', async () => {
    const { t, svc } = setup();
    const { photos } = await svc.add(t.guid, [await svc.prepare(FIXTURE)]);
    expect(await svc.remove(t.guid, 'nope')).toBeNull();
    await svc.remove(t.guid, photos[0]!.id);
    expect('photos' in t).toBe(false);
  });
  it('the undo of an add takes the photos away again', async () => {
    const { t, svc } = setup();
    const r = await svc.add(t.guid, [await svc.prepare(FIXTURE)]);
    r.undo();
    await new Promise((x) => setTimeout(x, 0));
    expect(t.photos).toBeUndefined();
  });
});

describe('the storage line', () => {
  it('counts photos and bytes', async () => {
    const { t, svc } = setup();
    await svc.add(t.guid, [await svc.prepare(FIXTURE)]);
    const u = await svc.usage();
    expect(u.count).toBe(1);
    expect(u.bytes).toBeGreaterThan(200);
  });
  it('formats sizes and warns near the quota', () => {
    expect(formatBytes(900)).toBe('900 B');
    expect(formatBytes(6 * 1024)).toBe('6 KB');
    expect(formatBytes(3.5 * 1048576)).toBe('3.5 MB');
    expect(quotaWarning(null)).toBe('');
    expect(quotaWarning({ usage: 10, quota: 100 })).toBe('');
    expect(quotaWarning({ usage: 85, quota: 100 })).toMatch(/running low/);
    expect(quotaWarning({ usage: 97, quota: 100 })).toMatch(/nearly full/);
  });
});
