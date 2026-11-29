// The spatial element id, `xr-uid/1`, and the shape key, `xr-shape/1` (docs/design/concrete-v2.md sections 2.1 to 2.3). Pure: no DOM, no
// three.js. These rules are the scheme. Changing any of them is a new scheme with a new prefix (concrete-v2.md section 5); the golden
// vectors of docs/design/concrete-acceptance.md (A1 to A3) are in tests/identity-scheme.test.ts.
//
//   um(v)     = floor(v * 1e6 + 0.5)                 integer micrometres, no half-rounding anywhere else
//   cell(v)   = floorDiv(um(v) - 370, R * 1000)      R whole mm, 1 to 1000; the 370 um phase keeps every modelled mm and inch value off a cell edge
//   Uid       = "XR1-" + 13 Crockford characters of the first 8 bytes of SHA-256("xr-uid/1|R|x0|y0|z0|x1|y1|z1")
//   ShapeKey  = "S1-" + 8 Crockford characters of the first 5 bytes of SHA-256("xr-shape/1|R|closed|V|A|cx|cy|cz|mmm")

import { sha256HexSync } from '../ledger/sha256';

export const UID_SCHEME = 'xr-uid/1';
export const SHAPE_SCHEME = 'xr-shape/1';
export const UID_PREFIX = 'XR1-';
export const SHAPE_PREFIX = 'S1-';
/** The phase of the cell grid in micrometres. Fixed by the scheme. */
export const PHASE_UM = 370;
export const DEFAULT_RESOLUTION_MM = 10;
export const MIN_RESOLUTION_MM = 1;
export const MAX_RESOLUTION_MM = 1000;

const CROCKFORD = '0123456789ABCDEFGHJKMNPQRSTVWXYZ';

/** Integer micrometres of a length in metres. */
export const um = (v: number): number => Math.floor(v * 1e6 + 0.5);

/** Floor division of integers (rounds toward minus infinity), exact for the safe-integer range. */
export function floorDiv(a: number, b: number): number {
  let q = Math.floor(a / b);
  const r = a - q * b;
  if (r < 0) q--;
  else if (r >= b) q++;
  return q;
}

/** The cell of an integer micrometre value. */
export const cellOfUm = (u: number, resolutionMm: number): number => floorDiv(u - PHASE_UM, resolutionMm * 1000);

/** The cell of a length in metres. */
export const cell = (v: number, resolutionMm: number): number => cellOfUm(um(v), resolutionMm);

/** True for a whole number of millimetres from 1 to 1000. */
export const validResolution = (r: unknown): r is number => typeof r === 'number' && Number.isInteger(r) && r >= MIN_RESOLUTION_MM && r <= MAX_RESOLUTION_MM;

/** The resolution as a number, or an Error with a plain message for 0, 0.5, 1001, text and the like. */
export function parseResolution(v: unknown): number {
  const n = typeof v === 'string' && v.trim() !== '' ? Number(v.trim()) : v;
  if (!validResolution(n)) throw new Error(`The resolution must be a whole number of millimetres from ${MIN_RESOLUTION_MM} to ${MAX_RESOLUTION_MM}.`);
  return n;
}

/** The scheme text of the `XR_Identity.Scheme` property. */
export const schemeText = (resolutionMm: number): string => `${UID_SCHEME} bbox ${resolutionMm} mm`;

export type Cells6 = [number, number, number, number, number, number];
export type Box6Um = [number, number, number, number, number, number];

export const cellsOfBoxUm = (box: readonly number[], resolutionMm: number): Cells6 => box.map((u) => cellOfUm(u, resolutionMm)) as Cells6;

/** `xr-uid/1|R|x0|y0|z0|x1|y1|z1`: decimal cells, `-` for negatives, no `+`, no leading zeros, no `-0`. */
export function uidHashInput(resolutionMm: number, cells: readonly number[]): string {
  return `${UID_SCHEME}|${resolutionMm}|${cells.map((c) => String(c === 0 ? 0 : c)).join('|')}`;
}

/** Hash function of the text, 64 hex characters. Injectable so a test can force a collision (acceptance A18). */
export type HashFn = (text: string) => string;
export const sha256Text: HashFn = sha256HexSync;

/** The first `bytes` bytes of a SHA-256 hex digest as one unsigned integer in base 32, most significant digit first, `ceil(bits / 5)` digits. */
export function crockford(hex: string, bytes: number): string {
  let v = 0n;
  for (let i = 0; i < bytes; i++) v = (v << 8n) | BigInt(parseInt(hex.slice(i * 2, i * 2 + 2), 16));
  const digits = Math.ceil((bytes * 8) / 5);
  let out = '';
  for (let i = digits - 1; i >= 0; i--) out += CROCKFORD[Number((v >> BigInt(i * 5)) & 31n)];
  return out;
}

export const uidOfCells = (resolutionMm: number, cells: readonly number[], hash: HashFn = sha256Text): string => UID_PREFIX + crockford(hash(uidHashInput(resolutionMm, cells)), 8);

/** The Uid of an exact box in micrometres. */
export const uidOfBoxUm = (resolutionMm: number, box: readonly number[], hash: HashFn = sha256Text): string => uidOfCells(resolutionMm, cellsOfBoxUm(box, resolutionMm), hash);

export interface ShapeFacts {
  /** The mesh is a closed surface. */
  closed: boolean;
  /** Volume in m3 (ignored when not closed). */
  volume: number;
  /** Surface area in m2. */
  area: number;
  /** Area-weighted surface centroid minus the exact box minimum, metres. */
  centroid: readonly [number, number, number];
  /** Signs of Cxy, Cxz, Cyz: `-`, `0` or `+` each. */
  signs: string;
}

/** `xr-shape/1|R|closed|V|A|cx|cy|cz|mmm`. */
export function shapeHashInput(resolutionMm: number, f: ShapeFacts): string {
  const litres = f.closed ? Math.floor(f.volume * 1000 + 0.5) : 0;
  const a = Math.floor(f.area * 100 + 0.5);
  const c = f.centroid.map((v) => cell(v, resolutionMm));
  return `${SHAPE_SCHEME}|${resolutionMm}|${f.closed ? 1 : 0}|${litres}|${a}|${c.join('|')}|${f.signs}`;
}

export const shapeKeyOf = (resolutionMm: number, f: ShapeFacts, hash: HashFn = sha256Text): string => SHAPE_PREFIX + crockford(hash(shapeHashInput(resolutionMm, f)), 5);

/** The body of a ShapeKey without its prefix. */
export const shapeBody = (key: string): string => (key.startsWith(SHAPE_PREFIX) ? key.slice(SHAPE_PREFIX.length) : key);

/** `-`, `0` or `+` for the covariance cij of a pair: zero when below 0.001 of sqrt(cii * cjj). */
export function covSign(cij: number, cii: number, cjj: number): string {
  const lim = 0.001 * Math.sqrt(Math.max(0, cii) * Math.max(0, cjj));
  return Math.abs(cij) < lim ? '0' : cij < 0 ? '-' : '+';
}
