// Photos on issues: the EXIF reader, the metadata strip, the downscale and the privacy of what is processed on import.
import { describe, expect, it } from 'vitest';
import { hasMetadata, imageDimensions, isMinimalExif, jpegSize, metaOf, readExif, stripJpeg, writeExif } from '../src/photos/exif';
import { PHOTO_MAX_SIDE, PHOTO_THUMB_SIDE } from '../src/photos/model';
import { fitSize, orientedSize, processPhoto } from '../src/photos/process';
import type { Decoded, PhotoCodec } from '../src/photos/process';
import { nodeMod } from './bcf-helpers';

const fs = nodeMod('node:fs');
const FIXTURE = new Uint8Array(fs.readFileSync(decodeURIComponent(new URL('./fixtures/photo-exif-gps.jpg', import.meta.url).pathname)));
const text = (b: Uint8Array): string => { let s = ''; for (let i = 0; i < b.length; i++) s += String.fromCharCode(b[i]!); return s; };

/** A codec that decodes nothing: it reports the size the picture has after the orientation and encodes a clean JPEG of the size asked. */
function fakeCodec(w: number, h: number, seen: { orientation?: number; sizes: Array<[number, number]> }): PhotoCodec {
  return {
    async decode(_b, orientation) {
      seen.orientation = orientation;
      const o = orientedSize(w, h, orientation);
      const d: Decoded = {
        width: o.width, height: o.height,
        async encode(ew, eh) { seen.sizes.push([ew, eh]); return stripJpeg(FIXTURE); },
      };
      return d;
    },
  };
}

const SECRETS = ['ExampleCam', 'EC-1', 'Jane Owner', 'SERIAL-BODY-123', 'SERIAL-LENS-456', 'LensModel X', 'MAKERNOTE-SECRET-BYTES', 'CamFirmware'];

describe('the fixture photo', () => {
  it('carries orientation, time, position, altitude, direction and device and owner fields, as a camera writes them', () => {
    const x = readExif(FIXTURE);
    expect(x.orientation).toBe(6);
    expect(x.gps?.lat).toBeCloseTo(52.52, 4);
    expect(x.gps?.lon).toBeCloseTo(13.405, 4);
    expect(x.alt).toBeCloseTo(34.5, 2);
    expect(x.heading).toBeCloseTo(123.5, 2);
    // DateTimeOriginal 09:30:15 with OffsetTimeOriginal +01:00 is 08:30:15 UTC
    expect(x.takenAt).toBe('2026-11-20T08:30:15.000Z');
    expect(x.gpsAt).toBe('2026-11-20T08:30:10.000Z');
    for (const w of SECRETS) expect(text(FIXTURE)).toContain(w);
    expect(jpegSize(FIXTURE)).toEqual({ width: 240, height: 120 });
    expect(hasMetadata(FIXTURE)).toBe(true);
    expect(isMinimalExif(FIXTURE)).toBe(false);
  });
});

describe('stripping', () => {
  const clean = stripJpeg(FIXTURE);
  it('leaves a JPEG of the same size with no metadata at all', () => {
    expect(clean[0]).toBe(0xff);
    expect(clean[1]).toBe(0xd8);
    expect(jpegSize(clean)).toEqual({ width: 240, height: 120 });
    expect(hasMetadata(clean)).toBe(false);
    expect(isMinimalExif(clean)).toBe(true);
    expect(readExif(clean)).toEqual({ orientation: 1 });
    expect(clean.length).toBeLessThan(FIXTURE.length);
  });
  it('reads the size of a PNG too', () => {
    const png = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 13, 0x49, 0x48, 0x44, 0x52, 0, 0, 1, 0, 0, 0, 0, 128, 8, 2, 0, 0, 0]);
    expect(imageDimensions(png)).toEqual({ width: 256, height: 128 });
  });
});

describe('the minimal EXIF block', () => {
  const meta = metaOf(readExif(FIXTURE));
  const out = writeExif(stripJpeg(FIXTURE), meta);
  it('keeps the time, position, altitude and direction, read back from the re-encoded JPEG', () => {
    const x = readExif(out);
    expect(x.orientation).toBe(1);
    expect(x.takenAt).toBe('2026-11-20T08:30:15.000Z');
    expect(x.gps?.lat).toBeCloseTo(52.52, 4);
    expect(x.gps?.lon).toBeCloseTo(13.405, 4);
    expect(x.alt).toBeCloseTo(34.5, 2);
    expect(x.heading).toBeCloseTo(123.5, 2);
    expect(x.gpsAt).toBe('2026-11-20T08:30:10.000Z');
    expect(jpegSize(out)).toEqual({ width: 240, height: 120 });
  });
  it('holds nothing else: no Artist, Copyright, owner, serial numbers, maker note, software, lens or camera', () => {
    expect(isMinimalExif(out)).toBe(true);
    const s = text(out);
    for (const w of SECRETS) expect(s, w).not.toContain(w);
    expect(s).toContain('Exif');
  });
  it('writes southern and western positions and below sea level', () => {
    const x = readExif(writeExif(stripJpeg(FIXTURE), { takenAt: '2026-01-02T03:04:05.000Z', lat: -33.8688, lon: -70.5, alt: -12.25, heading: 359.9 }));
    expect(x.gps?.lat).toBeCloseTo(-33.8688, 4);
    expect(x.gps?.lon).toBeCloseTo(-70.5, 4);
    expect(x.alt).toBeCloseTo(-12.25, 2);
    expect(x.heading).toBeCloseTo(359.9, 2);
  });
  it('a picture with nothing to keep gets no EXIF block, and writing replaces an older block', () => {
    expect(hasMetadata(writeExif(FIXTURE, {}))).toBe(false);
    const again = writeExif(out, { takenAt: '2027-05-06T07:08:09.000Z' });
    expect(readExif(again).takenAt).toBe('2027-05-06T07:08:09.000Z');
    expect(readExif(again).gps).toBeUndefined();
  });
});

describe('the size', () => {
  it('fits the long side into 2048 and never enlarges', () => {
    expect(fitSize(4096, 3072, PHOTO_MAX_SIDE)).toEqual({ width: 2048, height: 1536 });
    expect(fitSize(3000, 6000, PHOTO_MAX_SIDE)).toEqual({ width: 1024, height: 2048 });
    expect(fitSize(800, 600, PHOTO_MAX_SIDE)).toEqual({ width: 800, height: 600 });
    expect(fitSize(1, 5000, PHOTO_MAX_SIDE).width).toBe(1);
  });
  it('turns the size for the orientations that rotate by 90 degrees', () => {
    for (const o of [5, 6, 7, 8]) expect(orientedSize(200, 100, o)).toEqual({ width: 100, height: 200 });
    for (const o of [1, 2, 3, 4]) expect(orientedSize(200, 100, o)).toEqual({ width: 200, height: 100 });
  });
});

describe('processing a photo on import', () => {
  it('honours the orientation, downsizes to 2048 px and 320 px, and gives the hints apart from the pictures', async () => {
    const seen = { sizes: [] as Array<[number, number]> } as { orientation?: number; sizes: Array<[number, number]> };
    const r = await processPhoto(FIXTURE, fakeCodec(4000, 3000, seen));
    expect(seen.orientation).toBe(6);
    // 4000x3000 turned by orientation 6 is 3000x4000: 1536x2048, thumbnail 240x320
    expect([r.width, r.height]).toEqual([1536, 2048]);
    expect([r.thumbWidth, r.thumbHeight]).toEqual([240, PHOTO_THUMB_SIDE]);
    expect(seen.sizes).toEqual([[1536, 2048], [240, 320]]);
    expect(r.hints.gps?.lat).toBeCloseTo(52.52, 3);
    expect(r.hints.takenAt).toBe('2026-11-20T08:30:15.000Z');
  });
  it('keeps the photo\'s time and position in the pictures it returns, whatever the codec wrote, and nothing that names a person or a device', async () => {
    const dirty: PhotoCodec = { async decode() { return { width: 100, height: 50, async encode() { return FIXTURE; } }; } };
    const r = await processPhoto(FIXTURE, dirty);
    expect(isMinimalExif(r.base)).toBe(true);
    expect(readExif(r.base).takenAt).toBe('2026-11-20T08:30:15.000Z');
    expect(readExif(r.base).gps?.lat).toBeCloseTo(52.52, 4);
    expect(r.meta).toMatchObject({ takenAt: '2026-11-20T08:30:15.000Z', alt: 34.5, heading: 123.5 });
    for (const b of [r.base, r.thumb]) for (const w of SECRETS) expect(text(b), w).not.toContain(w);
    // the thumbnail carries no metadata at all
    expect(hasMetadata(r.thumb)).toBe(false);
  });
  it('refuses a file the codec cannot read, with a plain message', async () => {
    const bad: PhotoCodec = { async decode() { throw new Error('boom'); } };
    await expect(processPhoto(new Uint8Array([1, 2, 3]), bad)).rejects.toThrow('not a picture');
  });
});
