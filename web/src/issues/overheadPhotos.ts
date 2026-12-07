// The photos of an issue in an exported overhead page (the `photos` export parameter, default false). Only with it on does a page carry
// pictures: each is a JPEG of at most 1024 px on the long side as a data URL, with its caption, time and (when it has one) its own position. The picture is the flattened one
// (markup burned in) with the minimal EXIF block of the photo (time, position). Nothing of a photo is read when the parameter is off.
// Never the device or owner (photos/exif.ts). This is the position of the picture, not the live position of the GPS device page.

import type { OverheadData } from './overheadModel';

/** One picture on the page: `s` the data URL, `w` and `h` its size, `c` the caption, `t` the time it was taken, `g` [lat, lon]. */
export interface PagePhoto { s: string; w: number; h: number; c?: string; t?: string; g?: [number, number] }

/** Photos by issue guid: what the source hands over (the viewer: the photos service; the command line: the photos of `--issues`). */
export type PhotoShots = ReadonlyMap<string, readonly PagePhoto[]>;

/** The most pictures one issue carries on a page. */
export const MAX_PAGE_PHOTOS = 12;

const b64 = (b: Uint8Array): string => {
  let s = '';
  for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode(...b.subarray(i, i + 0x8000));
  return btoa(s);
};

/** A page picture from JPEG bytes. */
export function pagePhoto(jpeg: Uint8Array, w: number, h: number, caption: string, takenAt: string, lat?: number, lon?: number): PagePhoto {
  const t = !Number.isNaN(Date.parse(takenAt)) ? `${takenAt.slice(0, 10)} ${takenAt.slice(11, 16)} UTC` : '';
  return { s: `data:image/jpeg;base64,${b64(jpeg)}`, w, h, ...(caption ? { c: caption.slice(0, 500) } : {}), ...(t ? { t } : {}), ...(lat !== undefined && lon !== undefined ? { g: [Math.round(lat * 1e6) / 1e6, Math.round(lon * 1e6) / 1e6] as [number, number] } : {}) };
}

/** Put the photos into the panel data of the pins of `d` (only the pins it has, and only when it carries details). Returns how many pictures went in. */
export function attachPhotos(d: OverheadData, shots: PhotoShots): number {
  if (!d.details) return 0;
  let n = 0;
  for (const p of d.pins) {
    const list = shots.get(p.guid);
    const det = d.details[p.n];
    if (!list?.length || !det) continue;
    det.ph = list.slice(0, MAX_PAGE_PHOTOS).map((x) => ({ ...x }));
    n += det.ph.length;
  }
  return n;
}
