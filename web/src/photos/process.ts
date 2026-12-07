// Importing a picture (pure over a codec; the browser codec is in browser.ts). The steps:
//   1. read the EXIF (exif.ts): the orientation, and the position and time the camera wrote;
//   2. decode with the orientation honoured, so the picture is upright;
//   3. downscale to a 2048 px long side and re-encode as JPEG at 0.82; make a 320 px thumbnail;
//   4. the re-encoded bytes carry no EXIF: nothing of the original (its bytes, position, device, owner) is kept. A last pass drops any
//      metadata segment a codec might have written anyway.
// The position and time go back to the caller as `hints` only: the person is asked, locally, and they are not stored.

import { isMinimalExif, jpegSize, metaOf, readExif, stripJpeg, writeExif } from './exif';
import type { ExifInfo, ExifMeta } from './exif';
import { PHOTO_MAX_SIDE, PHOTO_QUALITY, PHOTO_THUMB_SIDE } from './model';

/** A decoded picture, upright. `encode` draws it at most `maxSide` pixels on the long side and returns JPEG bytes. */
export interface Decoded {
  width: number;
  height: number;
  encode(width: number, height: number, quality: number): Promise<Uint8Array>;
  close?(): void;
}

export interface PhotoCodec {
  /** `orientation` is the EXIF value (1..8) the codec must honour if the browser did not already. `size` is the size of the file's own picture before any turn, when known. */
  decode(bytes: Uint8Array, orientation: number, size: { width: number; height: number } | null): Promise<Decoded>;
}

export interface PhotoHints {
  /** Where the camera was, degrees (the photo's own position, kept in its record). Offered for "Place the pin where the photo was taken". */
  gps?: { lat: number; lon: number };
  /** When the camera took it (ISO, UTC). */
  takenAt?: string;
}

export interface ProcessedPhoto {
  /** The picture, upright, at most 2048 px on the long side, JPEG. */
  base: Uint8Array;
  thumb: Uint8Array;
  width: number;
  height: number;
  thumbWidth: number;
  thumbHeight: number;
  hints: PhotoHints;
  /** What the photo keeps of its EXIF (time, position, altitude, direction); the same values are written into `base`. */
  meta: ExifMeta;
}

/** Size that fits the long side into `max`, never larger than the picture, at least 1 px. */
export function fitSize(width: number, height: number, max: number): { width: number; height: number } {
  const s = Math.min(1, max / Math.max(width, height));
  return { width: Math.max(1, Math.round(width * s)), height: Math.max(1, Math.round(height * s)) };
}

/** The size of a picture after the EXIF orientation is applied: 5..8 turn it a quarter. */
export function orientedSize(width: number, height: number, orientation: number): { width: number; height: number } {
  return orientation >= 5 && orientation <= 8 ? { width: height, height: width } : { width, height };
}

/** The canvas transform [a, b, c, d, e, f] that draws an unturned picture of `w` x `h` upright for an EXIF orientation. */
export function orientMatrix(orientation: number, w: number, h: number): [number, number, number, number, number, number] {
  switch (orientation) {
    case 2: return [-1, 0, 0, 1, w, 0];
    case 3: return [-1, 0, 0, -1, w, h];
    case 4: return [1, 0, 0, -1, 0, h];
    case 5: return [0, 1, 1, 0, 0, 0];
    case 6: return [0, 1, -1, 0, h, 0];
    case 7: return [0, -1, -1, 0, h, w];
    case 8: return [0, -1, 1, 0, 0, w];
    default: return [1, 0, 0, 1, 0, 0];
  }
}

export function hintsOf(x: ExifInfo): PhotoHints {
  return { ...(x.gps ? { gps: { lat: x.gps.lat, lon: x.gps.lon } } : {}), ...(x.takenAt ? { takenAt: x.takenAt } : {}) };
}

/** Read, decode, downscale and re-encode. Throws an Error with a plain message when the file is not a picture the codec can read. */
export async function processPhoto(bytes: Uint8Array, codec: PhotoCodec, o: { maxSide?: number; thumbSide?: number; quality?: number } = {}): Promise<ProcessedPhoto> {
  const exif = readExif(bytes);
  const size = jpegSize(bytes);
  let dec: Decoded;
  try { dec = await codec.decode(bytes, exif.orientation, size); } catch { throw new Error('This file is not a picture the browser can read.'); }
  try {
    const q = o.quality ?? PHOTO_QUALITY;
    const full = fitSize(dec.width, dec.height, o.maxSide ?? PHOTO_MAX_SIDE);
    const th = fitSize(dec.width, dec.height, o.thumbSide ?? PHOTO_THUMB_SIDE);
    const meta = metaOf(exif);
    // the picture keeps one minimal EXIF block (Orientation = 1, time, position); the thumbnail keeps none
    const base = minimal(writeExif(await dec.encode(full.width, full.height, q), meta));
    const thumb = minimal(stripJpeg(await dec.encode(th.width, th.height, 0.7)));
    return { base, thumb, width: full.width, height: full.height, thumbWidth: th.width, thumbHeight: th.height, hints: hintsOf(exif), meta };
  } finally {
    dec.close?.();
  }
}

/** Whatever a codec wrote has been replaced by the minimal block; a picture that still holds anything else is refused. */
function minimal(b: Uint8Array): Uint8Array {
  if (!isMinimalExif(b)) throw new Error('The re-encoded picture still holds camera or owner data; it was not kept.');
  return b;
}
