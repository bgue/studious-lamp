// EXIF of a JPEG (pure, no DOM). A photo keeps its own position and time, and nothing else the camera wrote.
//   READ before the picture is re-encoded: orientation (1..8, to turn the picture upright), the time (DateTimeOriginal with
//   OffsetTimeOriginal, else the GPS date and time), the position (GPS latitude, longitude, altitude) and the direction (GPSImgDirection).
//   KEPT: those values go into the photo's record (takenAt, lat, lon, alt, heading) and `writeExif` writes them back into the re-encoded
//   JPEG as a minimal EXIF block: Orientation = 1 and those tags only, so the file stays self-describing when it leaves (BCF, download).
//   DROPPED: everything else, because it can identify a person or a device: Artist, Copyright, owner names, body and lens serial numbers,
//   maker notes, software, the thumbnail, XMP and IPTC (`stripJpeg`, `isMinimalExif`).
// This is the position of the PICTURE. It has nothing to do with the live position of the GPS device page, which never leaves that page.
// A TIFF header inside APP1 "Exif\0\0" is parsed with both byte orders.

export interface ExifInfo {
  /** 1 (upright) .. 8. 1 when there is none. */
  orientation: number;
  /** Degrees, WGS 84. */
  gps?: { lat: number; lon: number };
  /** Metres above the ellipsoid (negative below sea level). */
  alt?: number;
  /** Compass direction the camera pointed, degrees from north, 0..360. */
  heading?: number;
  /** The time the camera wrote, as an ISO string in UTC: with OffsetTimeOriginal exact, else the camera's local time taken as UTC. */
  takenAt?: string;
  /** The GPS date and time, ISO UTC. */
  gpsAt?: string;
}

/** What a photo keeps of its EXIF. All optional; none for a picture that never had any. */
export interface ExifMeta {
  takenAt?: string;
  lat?: number;
  lon?: number;
  alt?: number;
  heading?: number;
  gpsAt?: string;
}

const u16 = (b: Uint8Array, o: number, le: boolean): number => (le ? b[o]! | (b[o + 1]! << 8) : (b[o]! << 8) | b[o + 1]!);
const u32 = (b: Uint8Array, o: number, le: boolean): number => (le ? (b[o]! | (b[o + 1]! << 8) | (b[o + 2]! << 16) | (b[o + 3]! << 24)) >>> 0 : ((b[o]! << 24) | (b[o + 1]! << 16) | (b[o + 2]! << 8) | b[o + 3]!) >>> 0);

interface Entry { tag: number; type: number; count: number; valueAt: number }

function readIfd(b: Uint8Array, tiff: number, off: number, le: boolean): Entry[] {
  const out: Entry[] = [];
  const at = tiff + off;
  if (at + 2 > b.length) return out;
  const n = Math.min(u16(b, at, le), 200);
  for (let i = 0; i < n; i++) {
    const e = at + 2 + i * 12;
    if (e + 12 > b.length) break;
    const type = u16(b, e + 2, le);
    const count = u32(b, e + 4, le);
    const size = ({ 1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8 } as Record<number, number>)[type] ?? 1;
    // a value of 4 bytes or less sits in the entry; a longer one is at an offset from the TIFF header
    const valueAt = size * count <= 4 ? e + 8 : tiff + u32(b, e + 8, le);
    out.push({ tag: u16(b, e, le), type, count, valueAt });
  }
  return out;
}

function rational(b: Uint8Array, o: number, le: boolean): number {
  const d = u32(b, o + 4, le);
  return d === 0 ? 0 : u32(b, o, le) / d;
}

function ascii(b: Uint8Array, o: number, n: number): string {
  let s = '';
  for (let i = 0; i < n && o + i < b.length; i++) { const c = b[o + i]!; if (c === 0) break; s += String.fromCharCode(c); }
  return s;
}

/** The APP1 Exif segments of a JPEG: [start of TIFF header, end]. */
function exifSegment(b: Uint8Array): { tiff: number; end: number } | null {
  if (b.length < 4 || b[0] !== 0xff || b[1] !== 0xd8) return null;
  let p = 2;
  while (p + 4 <= b.length) {
    if (b[p] !== 0xff) return null;
    const m = b[p + 1]!;
    if (m === 0xff) { p++; continue; }
    if (m === 0xda || m === 0xd9) return null;
    const len = (b[p + 2]! << 8) | b[p + 3]!;
    if (m === 0xe1 && ascii(b, p + 4, 4) === 'Exif') return { tiff: p + 10, end: Math.min(b.length, p + 2 + len) };
    p += 2 + len;
  }
  return null;
}

/** Read orientation, position and time. Never throws: a broken block reads as "nothing". */
export function readExif(b: Uint8Array): ExifInfo {
  const out: ExifInfo = { orientation: 1 };
  try {
    const seg = exifSegment(b);
    if (!seg) return out;
    const { tiff } = seg;
    const le = b[tiff] === 0x49;
    if (u16(b, tiff + 2, le) !== 42) return out;
    const ifd0 = readIfd(b, tiff, u32(b, tiff + 4, le), le);
    const ori = ifd0.find((e) => e.tag === 0x0112);
    if (ori) { const v = u16(b, ori.valueAt, le); if (v >= 1 && v <= 8) out.orientation = v; }
    const exifPtr = ifd0.find((e) => e.tag === 0x8769);
    if (exifPtr) {
      const sub = readIfd(b, tiff, u32(b, exifPtr.valueAt, le), le);
      const dt = sub.find((e) => e.tag === 0x9003) ?? sub.find((e) => e.tag === 0x9004);
      if (dt) {
        const m = /^(\d{4}):(\d{2}):(\d{2}) (\d{2}):(\d{2}):(\d{2})/.exec(ascii(b, dt.valueAt, dt.count));
        if (m) {
          let t = Date.UTC(+m[1]!, +m[2]! - 1, +m[3]!, +m[4]!, +m[5]!, +m[6]!);
          // OffsetTimeOriginal ("+02:00"): the camera's local time minus the offset is UTC
          const off = sub.find((e) => e.tag === 0x9011);
          const om = off ? /^([+-])(\d{2}):(\d{2})/.exec(ascii(b, off.valueAt, off.count)) : null;
          if (om) t -= (om[1] === '-' ? -1 : 1) * (+om[2]! * 60 + +om[3]!) * 60000;
          if (Number.isFinite(t)) out.takenAt = new Date(t).toISOString();
        }
      }
    }
    const gpsPtr = ifd0.find((e) => e.tag === 0x8825);
    if (gpsPtr) {
      const g = readIfd(b, tiff, u32(b, gpsPtr.valueAt, le), le);
      const get = (tag: number): Entry | undefined => g.find((e) => e.tag === tag);
      const deg = (e: Entry | undefined): number | null => (e && e.count === 3 ? rational(b, e.valueAt, le) + rational(b, e.valueAt + 8, le) / 60 + rational(b, e.valueAt + 16, le) / 3600 : null);
      const lat = deg(get(2));
      const lon = deg(get(4));
      if (lat !== null && lon !== null) {
        const ns = get(1) ? ascii(b, get(1)!.valueAt, 1) : 'N';
        const ew = get(3) ? ascii(b, get(3)!.valueAt, 1) : 'E';
        const la = ns === 'S' ? -lat : lat;
        const lo = ew === 'W' ? -lon : lon;
        if (Math.abs(la) <= 90 && Math.abs(lo) <= 180 && !(la === 0 && lo === 0)) out.gps = { lat: la, lon: lo };
      }
      if (out.gps) {
        const alt = get(6);
        if (alt && alt.count === 1) { const v = rational(b, alt.valueAt, le) * (get(5) && b[get(5)!.valueAt] === 1 ? -1 : 1); if (Number.isFinite(v) && Math.abs(v) < 100000) out.alt = v; }
        const dir = get(17);
        if (dir && dir.count === 1) { const v = rational(b, dir.valueAt, le); if (Number.isFinite(v) && v >= 0 && v <= 360) out.heading = v === 360 ? 0 : v; }
      }
      // the GPS date and time: used when the camera wrote no DateTimeOriginal
      const ts = get(7);
      const ds = get(29);
      if (ts && ts.count === 3 && ds) {
        const m = /^(\d{4}):(\d{2}):(\d{2})/.exec(ascii(b, ds.valueAt, ds.count));
        if (m) {
          const t = Date.UTC(+m[1]!, +m[2]! - 1, +m[3]!, 0, 0, 0) + (rational(b, ts.valueAt, le) * 3600 + rational(b, ts.valueAt + 8, le) * 60 + rational(b, ts.valueAt + 16, le)) * 1000;
          if (Number.isFinite(t)) out.gpsAt = new Date(Math.round(t)).toISOString();
        }
      }
    }
  } catch {
    /* nothing readable */
  }
  return out;
}

/** The size of a JPEG from its start-of-frame marker, or null. */
export function jpegSize(b: Uint8Array): { width: number; height: number } | null {
  if (b.length < 4 || b[0] !== 0xff || b[1] !== 0xd8) return null;
  let p = 2;
  while (p + 4 <= b.length) {
    if (b[p] !== 0xff) return null;
    const m = b[p + 1]!;
    if (m === 0xff) { p++; continue; }
    if (m === 0xd8 || (m >= 0xd0 && m <= 0xd7) || m === 0x01) { p += 2; continue; }
    const len = (b[p + 2]! << 8) | b[p + 3]!;
    if ((m >= 0xc0 && m <= 0xcf) && m !== 0xc4 && m !== 0xc8 && m !== 0xcc) return { height: (b[p + 5]! << 8) | b[p + 6]!, width: (b[p + 7]! << 8) | b[p + 8]! };
    if (m === 0xda) return null;
    p += 2 + len;
  }
  return null;
}

/** The marker names of the segments before the scan, e.g. ['E0', 'E1']. */
function segments(b: Uint8Array): Array<{ marker: number; start: number; end: number }> {
  const out: Array<{ marker: number; start: number; end: number }> = [];
  if (b.length < 4 || b[0] !== 0xff || b[1] !== 0xd8) return out;
  let p = 2;
  while (p + 4 <= b.length) {
    if (b[p] !== 0xff) break;
    const m = b[p + 1]!;
    if (m === 0xff) { p++; continue; }
    if (m === 0xd9) break;
    const len = (b[p + 2]! << 8) | b[p + 3]!;
    out.push({ marker: m, start: p, end: Math.min(b.length, p + 2 + len) });
    if (m === 0xda) break;
    p += 2 + len;
  }
  return out;
}

/** Does the JPEG carry an EXIF, XMP, IPTC, maker note or comment segment (APP1..APP15, COM)? */
export function hasMetadata(b: Uint8Array): boolean {
  return segments(b).some((s) => (s.marker >= 0xe1 && s.marker <= 0xef) || s.marker === 0xfe);
}

/** A copy of the JPEG without APP1..APP15 and comment segments (position, time, device, owner, thumbnail, XMP). The picture is untouched. */
export function stripJpeg(b: Uint8Array): Uint8Array {
  const segs = segments(b);
  const drop = segs.filter((s) => (s.marker >= 0xe1 && s.marker <= 0xef) || s.marker === 0xfe);
  if (!drop.length) return b;
  const parts: Uint8Array[] = [];
  let at = 0;
  for (const s of drop) { parts.push(b.subarray(at, s.start)); at = s.end; }
  parts.push(b.subarray(at));
  const out = new Uint8Array(parts.reduce((n, x) => n + x.length, 0));
  let o = 0;
  for (const x of parts) { out.set(x, o); o += x.length; }
  return out;
}

/** The pixel size of a JPEG or PNG from its header, or null (no decoder needed). */
export function imageDimensions(b: Uint8Array): { width: number; height: number } | null {
  if (b.length > 24 && b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4e && b[3] === 0x47) return { width: u32(b, 16, false), height: u32(b, 20, false) };
  return jpegSize(b);
}

// ------------------------------------------------------------------ writing the minimal block

/** The metadata of a record or of a read, in the shape `writeExif` takes; undefined fields are left out. */
export function metaOf(x: { takenAt?: string; lat?: number; lon?: number; alt?: number; heading?: number; gpsAt?: string } | ExifInfo): ExifMeta {
  const m: ExifMeta = {};
  if ('gps' in x || 'orientation' in x) {
    const e = x as ExifInfo;
    if (e.takenAt) m.takenAt = e.takenAt;
    if (e.gps) { m.lat = e.gps.lat; m.lon = e.gps.lon; if (e.alt !== undefined) m.alt = e.alt; if (e.heading !== undefined) m.heading = e.heading; if (e.gpsAt) m.gpsAt = e.gpsAt; }
    else if (!m.takenAt && e.gpsAt) m.takenAt = e.gpsAt;
    return m;
  }
  const r = x as ExifMeta;
  if (r.takenAt) m.takenAt = r.takenAt;
  if (r.lat !== undefined && r.lon !== undefined) { m.lat = r.lat; m.lon = r.lon; if (r.alt !== undefined) m.alt = r.alt; if (r.heading !== undefined) m.heading = r.heading; if (r.gpsAt) m.gpsAt = r.gpsAt; }
  return m;
}

const le16 = (n: number): number[] => [n & 255, (n >> 8) & 255];
const le32 = (n: number): number[] => [n & 255, (n >>> 8) & 255, (n >>> 16) & 255, (n >>> 24) & 255];
const asc = (s: string): number[] => [...Array.from(s, (c) => c.charCodeAt(0) & 127), 0];
const rat = (n: number, d: number): number[] => [...le32(Math.round(n)), ...le32(d)];
const pad2 = (n: number): string => String(n).padStart(2, '0');

interface Ent { tag: number; type: number; count: number; bytes?: number[]; ptr?: 'exif' | 'gps' }

function ifdSize(n: number): number { return 2 + 12 * n + 4; }

/** TIFF bytes (little endian) with Orientation = 1 and only the tags of `m`. */
function buildTiff(m: ExifMeta): Uint8Array {
  const ifd0: Ent[] = [{ tag: 0x0112, type: 3, count: 1, bytes: [...le16(1), 0, 0] }];
  const exifIfd: Ent[] = [];
  const gpsIfd: Ent[] = [];
  if (m.takenAt && !Number.isNaN(Date.parse(m.takenAt))) {
    const d = new Date(m.takenAt);
    exifIfd.push({ tag: 0x9003, type: 2, count: 20, bytes: asc(`${d.getUTCFullYear()}:${pad2(d.getUTCMonth() + 1)}:${pad2(d.getUTCDate())} ${pad2(d.getUTCHours())}:${pad2(d.getUTCMinutes())}:${pad2(d.getUTCSeconds())}`) });
    exifIfd.push({ tag: 0x9011, type: 2, count: 7, bytes: asc('+00:00') });
    ifd0.push({ tag: 0x8769, type: 4, count: 1, ptr: 'exif' });
  }
  if (m.lat !== undefined && m.lon !== undefined && Number.isFinite(m.lat) && Number.isFinite(m.lon)) {
    const dms = (v: number): number[] => {
      const a = Math.abs(v);
      const d = Math.floor(a);
      const mm = Math.floor((a - d) * 60);
      const sec = ((a - d) * 60 - mm) * 60;
      return [...rat(d, 1), ...rat(mm, 1), ...rat(sec * 10000, 10000)];
    };
    gpsIfd.push({ tag: 0, type: 1, count: 4, bytes: [2, 3, 0, 0] });
    gpsIfd.push({ tag: 1, type: 2, count: 2, bytes: asc(m.lat < 0 ? 'S' : 'N') });
    gpsIfd.push({ tag: 2, type: 5, count: 3, bytes: dms(m.lat) });
    gpsIfd.push({ tag: 3, type: 2, count: 2, bytes: asc(m.lon < 0 ? 'W' : 'E') });
    gpsIfd.push({ tag: 4, type: 5, count: 3, bytes: dms(m.lon) });
    if (m.alt !== undefined && Number.isFinite(m.alt)) {
      gpsIfd.push({ tag: 5, type: 1, count: 1, bytes: [m.alt < 0 ? 1 : 0] });
      gpsIfd.push({ tag: 6, type: 5, count: 1, bytes: rat(Math.abs(m.alt) * 100, 100) });
    }
    if (m.gpsAt && !Number.isNaN(Date.parse(m.gpsAt))) {
      const d = new Date(m.gpsAt);
      gpsIfd.push({ tag: 7, type: 5, count: 3, bytes: [...rat(d.getUTCHours(), 1), ...rat(d.getUTCMinutes(), 1), ...rat(d.getUTCSeconds(), 1)] });
    }
    if (m.heading !== undefined && Number.isFinite(m.heading)) {
      gpsIfd.push({ tag: 16, type: 2, count: 2, bytes: asc('T') });
      gpsIfd.push({ tag: 17, type: 5, count: 1, bytes: rat((((m.heading % 360) + 360) % 360) * 100, 100) });
    }
    if (m.gpsAt && !Number.isNaN(Date.parse(m.gpsAt))) {
      const d = new Date(m.gpsAt);
      gpsIfd.push({ tag: 29, type: 2, count: 11, bytes: asc(`${d.getUTCFullYear()}:${pad2(d.getUTCMonth() + 1)}:${pad2(d.getUTCDate())}`) });
    }
    ifd0.push({ tag: 0x8825, type: 4, count: 1, ptr: 'gps' });
  }
  ifd0.sort((a, b) => a.tag - b.tag);
  const exifAt = 8 + ifdSize(ifd0.length);
  const gpsAt = exifAt + (exifIfd.length ? ifdSize(exifIfd.length) : 0);
  let dataAt = gpsAt + (gpsIfd.length ? ifdSize(gpsIfd.length) : 0);
  const data: number[] = [];
  const ser = (list: Ent[]): number[] => {
    const out = [...le16(list.length)];
    for (const e of list) {
      out.push(...le16(e.tag), ...le16(e.type), ...le32(e.count));
      if (e.ptr) out.push(...le32(e.ptr === 'exif' ? exifAt : gpsAt));
      else if (e.bytes!.length <= 4) { out.push(...e.bytes!); for (let k = e.bytes!.length; k < 4; k++) out.push(0); }
      else {
        out.push(...le32(dataAt + data.length));
        data.push(...e.bytes!);
        if (data.length % 2) data.push(0);
      }
    }
    out.push(0, 0, 0, 0);
    return out;
  };
  const body = [...ser(ifd0), ...(exifIfd.length ? ser(exifIfd) : []), ...(gpsIfd.length ? ser(gpsIfd) : [])];
  dataAt = 0; // (offsets were taken while serialising; nothing else uses it)
  return Uint8Array.from([0x49, 0x49, 42, 0, ...le32(8), ...body, ...data]);
}

/** Does the metadata have anything to write? */
export const hasMeta = (m: ExifMeta): boolean => m.takenAt !== undefined || (m.lat !== undefined && m.lon !== undefined);

/**
 * The JPEG with exactly one EXIF block: Orientation = 1 and the tags of `m` (time, position, altitude, direction), whatever it carried
 * before removed. Without any value in `m` the JPEG is only stripped.
 */
export function writeExif(jpeg: Uint8Array, m: ExifMeta): Uint8Array {
  const clean = stripJpeg(jpeg);
  if (!hasMeta(m) || clean.length < 4 || clean[0] !== 0xff || clean[1] !== 0xd8) return clean;
  const tiff = buildTiff(m);
  const len = 2 + 6 + tiff.length;
  if (len > 65535) return clean;
  const seg = Uint8Array.from([0xff, 0xe1, len >> 8, len & 255, 0x45, 0x78, 0x69, 0x66, 0, 0]);
  const out = new Uint8Array(2 + seg.length + tiff.length + clean.length - 2);
  out.set(clean.subarray(0, 2), 0);
  out.set(seg, 2);
  out.set(tiff, 2 + seg.length);
  out.set(clean.subarray(2), 2 + seg.length + tiff.length);
  return out;
}

const ALLOWED: Record<string, readonly number[]> = { ifd0: [0x0112, 0x8769, 0x8825], exif: [0x9003, 0x9011], gps: [0, 1, 2, 3, 4, 5, 6, 7, 16, 17, 29] };

/**
 * True when the JPEG holds nothing a person or device could be told from: no segment but at most one EXIF block, whose tags are only
 * Orientation, the time, the position, the altitude and the direction. The check on what is stored (and what the tests assert).
 */
export function isMinimalExif(b: Uint8Array): boolean {
  const segs = segments(b).filter((s) => (s.marker >= 0xe1 && s.marker <= 0xef) || s.marker === 0xfe);
  if (!segs.length) return true;
  if (segs.length > 1 || segs[0]!.marker !== 0xe1) return false;
  const seg = exifSegment(b);
  if (!seg) return false;
  try {
    const { tiff } = seg;
    const le = b[tiff] === 0x49;
    if (u16(b, tiff + 2, le) !== 42) return false;
    const ifd0 = readIfd(b, tiff, u32(b, tiff + 4, le), le);
    if (ifd0.some((e) => !ALLOWED['ifd0']!.includes(e.tag))) return false;
    for (const [name, ptrTag] of [['exif', 0x8769], ['gps', 0x8825]] as const) {
      const ptr = ifd0.find((e) => e.tag === ptrTag);
      if (!ptr) continue;
      const sub = readIfd(b, tiff, u32(b, ptr.valueAt, le), le);
      if (sub.some((e) => !ALLOWED[name]!.includes(e.tag))) return false;
    }
    // the block holds one IFD0, no chained IFD (the thumbnail's)
    const at = tiff + u32(b, tiff + 4, le);
    const n = u16(b, at, le);
    if (u32(b, at + 2 + 12 * n, le) !== 0) return false;
    return true;
  } catch {
    return false;
  }
}
