// Photos on issues: the data (pure, no DOM). A photo belongs to an issue (BcfTopic.photos). The pixels are NOT here: the JPEG bytes live in
// IndexedDB (store.ts) next to the issue store, the topic holds only this small record. The markup is a vector layer over the photo, kept
// apart from it (the photo stays intact), as fractions of the picture (x right, y down, 0..1), so it fits any size of the same picture.
//
// Privacy: no author, no device, no owner in a record. The place and time the camera knew are read while a photo is added, offered to
// the person ("Place the pin where the photo was taken") and kept with the photo as its own metadata: time, lat, lon, alt, heading (exif.ts). Everything else the
// camera wrote (owner, serial numbers, maker notes, software, thumbnail, XMP) is dropped. Pictures never go into params, share links,
// saved views, presets or packed pages.

import { newGuid, nowIso } from '../bcf/model';

export const PHOTO_MAX_SIDE = 2048;
export const PHOTO_THUMB_SIDE = 320;
export const PHOTO_QUALITY = 0.82;
/** The size embedded in an exported HTML page. */
export const PHOTO_PAGE_SIDE = 1024;
export const PHOTO_CAPTION_MAX = 500;
export const MAX_SHAPES = 400;
export const MAX_POINTS = 2000;

export const SHAPE_KINDS = ['arrow', 'circle', 'pen', 'text'] as const;
export type ShapeKind = (typeof SHAPE_KINDS)[number];

/** One mark. arrow: points [tail, head]. circle: [centre, a point on the rim]. pen: the stroke. text: [anchor] and `text`. */
export interface PhotoShape {
  kind: ShapeKind;
  /** `#rrggbb`. */
  colour: string;
  points: Array<[number, number]>;
  text?: string;
}

export type PhotoOrigin = 'camera' | 'gallery' | 'file' | 'paste' | 'drop' | 'viewpoint' | 'document' | 'operator';

export interface IssuePhoto {
  /** A guid; the key of the bytes in the store. */
  id: string;
  caption: string;
  /** ISO time (UTC) the picture was taken: the time the camera wrote (DateTimeOriginal), else when it was added. */
  takenAt: string;
  /** The photo's own position, from the camera's EXIF (degrees WGS 84, metres, degrees from north). Kept with the photo and written back into its JPEG.
   *  Not the live position of the GPS device page. Absent for a picture without one. */
  lat?: number;
  lon?: number;
  alt?: number;
  heading?: number;
  /** The GPS date and time of the fix, ISO UTC. */
  gpsAt?: string;
  /** Pixels of the stored picture (after orientation and downscale). */
  width: number;
  height: number;
  mime: 'image/jpeg' | 'image/png';
  /** The vector layer. Absent: no marks. */
  markup?: PhotoShape[];
  origin?: PhotoOrigin;
  /** Session only (a file just read, or about to be written): the bytes. `base` is the picture without marks, `flat` the picture with them. Never saved with the topic. */
  data?: { base: Uint8Array; flat?: Uint8Array };
}

export const PALETTE: ReadonlyArray<[string, string]> = [
  ['Red', '#e5392d'], ['Orange', '#f08a1c'], ['Yellow', '#f5d321'], ['Green', '#2eaa4a'], ['Blue', '#2f7de1'], ['White', '#ffffff'], ['Black', '#111111'],
];
export const DEFAULT_COLOUR = '#e5392d';

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const clamp01 = (n: number): number => Math.min(1, Math.max(0, n));
const round4 = (n: number): number => Math.round(n * 1e4) / 1e4;

export function cleanShape(v: unknown): PhotoShape | null {
  if (!isObj(v)) return null;
  const kind = SHAPE_KINDS.find((k) => k === v['kind']);
  if (!kind) return null;
  const colour = typeof v['colour'] === 'string' && /^#[0-9a-fA-F]{6}$/.test(v['colour']) ? v['colour'].toLowerCase() : DEFAULT_COLOUR;
  const raw = v['points'];
  if (!Array.isArray(raw)) return null;
  const points: Array<[number, number]> = [];
  for (const p of raw.slice(0, MAX_POINTS)) {
    if (!Array.isArray(p) || p.length !== 2 || !fin(p[0]) || !fin(p[1])) return null;
    points.push([round4(clamp01(p[0])), round4(clamp01(p[1]))]);
  }
  const need = kind === 'arrow' || kind === 'circle' ? 2 : kind === 'text' ? 1 : 2;
  if (points.length < need) return null;
  const s: PhotoShape = { kind, colour, points: kind === 'arrow' || kind === 'circle' ? points.slice(0, 2) : kind === 'text' ? points.slice(0, 1) : points };
  if (kind === 'text') {
    const t = typeof v['text'] === 'string' ? v['text'].trim().slice(0, 200) : '';
    if (!t) return null;
    s.text = t;
  }
  return s;
}

export function cleanMarkup(v: unknown): PhotoShape[] | undefined {
  if (!Array.isArray(v)) return undefined;
  const out: PhotoShape[] = [];
  for (const s of v.slice(0, MAX_SHAPES)) {
    const c = cleanShape(s);
    if (c) out.push(c);
  }
  return out.length ? out : undefined;
}

/** A stored record, cleaned; null when it is not one. `data` is never read from a record. */
export function cleanPhoto(v: unknown): IssuePhoto | null {
  if (!isObj(v) || typeof v['id'] !== 'string' || !v['id'] || v['id'].length > 80) return null;
  const w = v['width'];
  const h = v['height'];
  if (!fin(w) || !fin(h) || w < 1 || h < 1 || w > 20000 || h > 20000) return null;
  const takenAt = typeof v['takenAt'] === 'string' && !Number.isNaN(Date.parse(v['takenAt'])) ? v['takenAt'] : nowIso();
  const p: IssuePhoto = {
    id: v['id'],
    caption: typeof v['caption'] === 'string' ? v['caption'].slice(0, PHOTO_CAPTION_MAX) : '',
    takenAt,
    width: Math.round(w),
    height: Math.round(h),
    mime: v['mime'] === 'image/png' ? 'image/png' : 'image/jpeg',
  };
  const lat = v['lat'];
  const lon = v['lon'];
  if (fin(lat) && fin(lon) && Math.abs(lat) <= 90 && Math.abs(lon) <= 180) {
    p.lat = lat; p.lon = lon;
    if (fin(v['alt']) && Math.abs(v['alt']) < 100000) p.alt = v['alt'];
    if (fin(v['heading']) && v['heading'] >= 0 && v['heading'] <= 360) p.heading = v['heading'] === 360 ? 0 : v['heading'];
    if (typeof v['gpsAt'] === 'string' && !Number.isNaN(Date.parse(v['gpsAt']))) p.gpsAt = v['gpsAt'];
  }
  const m = cleanMarkup(v['markup']);
  if (m) p.markup = m;
  const o = v['origin'];
  if (typeof o === 'string' && ['camera', 'gallery', 'file', 'paste', 'drop', 'viewpoint', 'document', 'operator'].includes(o)) p.origin = o as PhotoOrigin;
  return p;
}

/** The record as it is saved and written to the side file: no bytes. */
export function portablePhoto(p: IssuePhoto): IssuePhoto {
  const { data: _d, ...rest } = p;
  return { ...rest, ...(p.markup ? { markup: p.markup.map(cloneShape) } : {}) };
}

export function cloneShape(s: PhotoShape): PhotoShape {
  return { kind: s.kind, colour: s.colour, points: s.points.map((q) => [q[0], q[1]] as [number, number]), ...(s.text !== undefined ? { text: s.text } : {}) };
}

export function newPhoto(o: { width: number; height: number; takenAt?: string; caption?: string; origin?: PhotoOrigin; mime?: 'image/jpeg' | 'image/png'; markup?: PhotoShape[]; lat?: number; lon?: number; alt?: number; heading?: number; gpsAt?: string }): IssuePhoto {
  const p: IssuePhoto = { id: newGuid(), caption: (o.caption ?? '').slice(0, PHOTO_CAPTION_MAX), takenAt: o.takenAt ?? nowIso(), width: o.width, height: o.height, mime: o.mime ?? 'image/jpeg' };
  if (o.origin) p.origin = o.origin;
  if (o.lat !== undefined && o.lon !== undefined) { p.lat = o.lat; p.lon = o.lon; if (o.alt !== undefined) p.alt = o.alt; if (o.heading !== undefined) p.heading = o.heading; if (o.gpsAt) p.gpsAt = o.gpsAt; }
  if (o.markup?.length) p.markup = o.markup.map(cloneShape);
  return p;
}

/** The photos in the order they were taken (a copy). */
export const byTaken = (list: readonly IssuePhoto[] | undefined): IssuePhoto[] => [...(list ?? [])].sort((a, b) => Date.parse(a.takenAt) - Date.parse(b.takenAt));

/** File names of a photo in a BCF archive. */
export const photoFileName = (p: Pick<IssuePhoto, 'id' | 'mime'>): string => `photo-${p.id.slice(0, 8)}${p.mime === 'image/png' ? '.png' : '.jpg'}`;
export const photoBaseName = (p: Pick<IssuePhoto, 'id' | 'mime'>): string => `xray-photo-${p.id}-base${p.mime === 'image/png' ? '.png' : '.jpg'}`;

/** Sniff image bytes: JPEG or PNG. */
export function sniffMime(b: Uint8Array): 'image/jpeg' | 'image/png' | null {
  if (b.length > 3 && b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff) return 'image/jpeg';
  if (b.length > 8 && b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4e && b[3] === 0x47) return 'image/png';
  return null;
}
