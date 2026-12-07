// Photos in BCF: each photo is written flattened as a document with the file in the zip, the vector markup rides in the sidecar and comes
// back as the same markup; pictures from other tools (image documents, extra viewpoint snapshots) become photos.
import { describe, expect, it } from 'vitest';
import { parseBcf } from '../src/bcf/parse';
import { writeBcf } from '../src/bcf/write';
import { emptyProject } from '../src/bcf/model';
import type { BcfProject, BcfTopic, BcfVersion } from '../src/bcf/model';
import { SIDECAR_NAME } from '../src/bcf/sidecar';
import { readZip, writeZip } from '../src/bcf/zip';
import { isMinimalExif, readExif, stripJpeg, writeExif } from '../src/photos/exif';
import type { IssuePhoto, PhotoShape } from '../src/photos/model';
import { nodeMod } from './bcf-helpers';
import { topic } from './field-helpers-a';

const fs = nodeMod('node:fs');
const FIXTURE = new Uint8Array(fs.readFileSync(decodeURIComponent(new URL('./fixtures/photo-exif-gps.jpg', import.meta.url).pathname)));
const LOC = { takenAt: '2026-11-20T08:30:15.000Z', lat: 52.52, lon: 13.405, alt: 34.5, heading: 123.5 };
const BASE = writeExif(stripJpeg(FIXTURE), LOC);
// a different "flattened" picture: the same JPEG with a trailing byte (the bytes differ, the metadata is the same minimal block)
const FLAT = (() => { const out = new Uint8Array(BASE.length + 1); out.set(BASE, 0); return out; })();

const ARROW: PhotoShape = { kind: 'arrow', colour: '#e5392d', points: [[0.1, 0.2], [0.6, 0.7]] };
const TEXT: PhotoShape = { kind: 'text', colour: '#ffffff', points: [[0.3, 0.3]], text: 'Crack here' };

function photo(id: string, caption: string, o: Partial<IssuePhoto> = {}): IssuePhoto {
  return { id, caption, takenAt: '2026-11-20T09:30:15.000Z', width: 240, height: 120, mime: 'image/jpeg', origin: 'camera', ...o };
}
function project(version: BcfVersion): BcfProject {
  const p = emptyProject(version);
  const a = topic({ title: 'Cracked sill', pinNumber: 1 }) as unknown as BcfTopic;
  a.photos = [
    { ...photo('11111111-aaaa-4aaa-8aaa-000000000001', 'Crack at the sill', { markup: [ARROW, TEXT], ...LOC }), data: { base: BASE, flat: FLAT } },
    { ...photo('22222222-bbbb-4bbb-8bbb-000000000002', ''), data: { base: BASE } },
  ];
  const b = topic({ title: 'No photos here', pinNumber: 2 }) as unknown as BcfTopic;
  p.topics.push(a, b);
  return p;
}
const summary = (t: BcfTopic | undefined) => (t?.photos ?? []).map((p) => ({ id: p.id, caption: p.caption, takenAt: p.takenAt, lat: p.lat ?? null, lon: p.lon ?? null, alt: p.alt ?? null, heading: p.heading ?? null, w: p.width, h: p.height, markup: p.markup ?? null }));

describe.each(['2.1', '3.0'] as const)('BCF %s round trip', (version) => {
  it('writes each photo as a document with the file in the zip and reads back the same photos and markup', async () => {
    const src = project(version);
    const before = summary(src.topics[0]);
    const bytes = await writeBcf(src, version);
    // the flattened picture (marked) and the plain one are both files in the zip, and the sidecar says where the vector markup is
    const inZip: string[] = [];
    for (const e of readZip(bytes)) if (!e.isDirectory) inZip.push(Array.from(await e.read()).join(','));
    expect(inZip).toContain(Array.from(FLAT).join(','));
    expect(inZip.filter((x) => x === Array.from(BASE).join(',')).length).toBeGreaterThanOrEqual(2);
    expect(readZip(bytes).some((e) => e.name.endsWith(SIDECAR_NAME))).toBe(true);
    const back = await parseBcf(bytes);
    const t = back.topics.find((x) => x.title === 'Cracked sill')!;
    expect(summary(t)).toEqual(before);
    // the picture bytes: the marked one comes back as the flattened copy beside the unmarked base
    expect(Array.from(t.photos![0]!.data!.flat!)).toEqual(Array.from(FLAT));
    expect(Array.from(t.photos![0]!.data!.base)).toEqual(Array.from(BASE));
    expect(Array.from(t.photos![1]!.data!.base)).toEqual(Array.from(BASE));
    expect(back.topics.find((x) => x.title === 'No photos here')!.photos).toBeUndefined();
  });
  it('does not leave the photo documents behind as documents of the project', async () => {
    const back = await parseBcf(await writeBcf(project(version), version));
    expect(back.documents.filter((d) => /photo-/.test(d.filename))).toHaveLength(0);
  });
  it('a second round trip changes nothing', async () => {
    const once = await parseBcf(await writeBcf(project(version), version));
    const twice = await parseBcf(await writeBcf(once, version));
    expect(summary(twice.topics.find((x) => x.title === 'Cracked sill'))).toEqual(summary(once.topics.find((x) => x.title === 'Cracked sill')));
  });
  it('a file with no photos writes no photo files', async () => {
    const p = emptyProject(version);
    p.topics.push(topic({ title: 'Plain' }) as unknown as BcfTopic);
    const names = readZip(await writeBcf(p, version)).map((e) => e.name);
    expect(names.some((n) => /photo-/.test(n))).toBe(false);
    expect(names.some((n) => /documents?\//i.test(n))).toBe(false);
  });
  it('keeps the position and time of a photo in the photo and in its file, and writes nothing of a device or an owner', async () => {
    const back = await parseBcf(await writeBcf(project(version), version));
    const ph = back.topics.find((x) => x.title === 'Cracked sill')!.photos![0]!;
    expect(ph).toMatchObject({ takenAt: LOC.takenAt, lat: LOC.lat, lon: LOC.lon, alt: LOC.alt, heading: LOC.heading });
    // the file in the zip is self-describing
    expect(readExif(ph.data!.flat!).gps?.lat).toBeCloseTo(52.52, 4);
    expect(readExif(ph.data!.base).takenAt).toBe(LOC.takenAt);
    expect(isMinimalExif(ph.data!.flat!)).toBe(true);
    expect(back.topics.find((x) => x.title === 'Cracked sill')!.photos![1]!.lat).toBeUndefined();
    const bytes = await writeBcf(project(version), version);
    for (const e of readZip(bytes)) {
      if (e.isDirectory) continue;
      const s = Array.from(await e.read()).map((c) => String.fromCharCode(c)).join('');
      for (const w of ['ExampleCam', 'Jane Owner', 'SERIAL', 'MAKERNOTE']) expect(s, e.name).not.toContain(w);
    }
  });
});

describe('pictures from other tools', () => {
  it('an image document from another tool (no side file) becomes a photo with the size of its picture and no markup', async () => {
    const bytes = await writeBcf(project('2.1'), '2.1');
    const files = [];
    for (const e of readZip(bytes)) if (!e.isDirectory && !e.name.endsWith(SIDECAR_NAME) && !/xray-photo-/.test(e.name)) files.push({ name: e.name, data: await e.read() });
    const other = await parseBcf(await writeZip(files));
    const t = other.topics.find((x) => x.title === 'Cracked sill')!;
    expect(t.photos).toHaveLength(2);
    for (const ph of t.photos!) {
      expect([ph.width, ph.height]).toEqual([240, 120]);
      expect(ph.markup).toBeUndefined();
      expect(ph.origin).toBe('document');
      expect(ph.data?.base.length).toBeGreaterThan(100);
    }
    expect(other.documents.filter((d) => /photo-/.test(d.filename))).toHaveLength(0);
  });
  it('the sidecar of a file with the photo documents removed warns instead of failing', async () => {
    const bytes = await writeBcf(project('2.1'), '2.1');
    const files = [];
    for (const e of readZip(bytes)) if (!e.isDirectory && !/photo-[0-9a-f]{8}\.jpg$/.test(e.name) && !/xray-photo-/.test(e.name)) files.push({ name: e.name, data: await e.read() });
    const back = await parseBcf(await writeZip(files));
    expect(back.topics.find((x) => x.title === 'Cracked sill')!.photos ?? []).toHaveLength(0);
  });
});
