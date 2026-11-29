// Ids for a set of elements (concrete-v2.md section 2.4): the bare Uid for a leaf alone in its cell box, `<Uid>-<D>` for every member of a
// shared box (D = the first 4 characters of the ShapeKey body), `-2`, `-3` only for true duplicates (same box and same ShapeKey), by
// ascending GlobalId, flagged. Two different cell boxes with one Uid stop the export. Pure.

import { cellsOfBoxUm, schemeText, shapeBody, shapeKeyOf, sha256Text, uidOfCells } from './scheme';
import type { Box6Um, Cells6, HashFn, ShapeFacts } from './scheme';

export interface IdentityInput {
  /** Index of the source file (the key is (source file hash, Uid)). */
  source: number;
  globalId: string;
  ifcClass: string;
  boxUm: Box6Um;
  facts: ShapeFacts;
  /** Short digest of the data that can make a mapping stale (classification, strength class, role). */
  signature?: string;
  mark?: string;
  role?: string;
}

export interface IdentityRecord {
  uid: string;
  baseUid: string;
  source: number;
  globalId: string;
  ifcClass: string;
  cells: Cells6;
  boxUm: Box6Um;
  shapeKey: string;
  signature: string;
  mark: string;
  role: string;
  duplicateOf: string;
  previousUid: string;
}

export type IdentityWarning =
  | { kind: 'duplicate'; uid: string; duplicateOf: string; globalId: string }
  | { kind: 'discriminator-clash'; baseUid: string; globalIds: string[] }
  | { kind: 'open-mesh'; globalId: string };

export class UidCollisionError extends Error {
  constructor(readonly uid: string, readonly a: Cells6, readonly b: Cells6) {
    super(`Two different boxes have the same id ${uid} (${a.join(',')} and ${b.join(',')}). The export stops: this is a 64-bit hash collision. Change the resolution and export again.`);
    this.name = 'UidCollisionError';
  }
}

export interface AssignResult {
  /** Same order as the inputs. */
  records: IdentityRecord[];
  warnings: IdentityWarning[];
  resolutionMm: number;
}

/** Ids of `inputs`. `hash` is the SHA-256 of a text as hex (tests replace it to force a collision). */
export function assignIdentities(inputs: readonly IdentityInput[], resolutionMm: number, hash: HashFn = sha256Text): AssignResult {
  const warnings: IdentityWarning[] = [];
  const records: IdentityRecord[] = new Array(inputs.length);
  // groups by (source, base Uid), in input order
  const groups = new Map<string, number[]>();
  const cellsAt: Cells6[] = new Array(inputs.length);
  const baseAt: string[] = new Array(inputs.length);
  const shapeAt: string[] = new Array(inputs.length);
  const seenCells = new Map<string, Cells6>();
  for (let i = 0; i < inputs.length; i++) {
    const inp = inputs[i]!;
    const cells = cellsOfBoxUm(inp.boxUm, resolutionMm);
    const base = uidOfCells(resolutionMm, cells, hash);
    cellsAt[i] = cells;
    baseAt[i] = base;
    shapeAt[i] = shapeKeyOf(resolutionMm, inp.facts, hash);
    const key = `${inp.source}|${base}`;
    const prior = seenCells.get(key);
    if (prior && prior.some((c, k) => c !== cells[k])) throw new UidCollisionError(base, prior, cells);
    if (!prior) seenCells.set(key, cells);
    let g = groups.get(key);
    if (!g) groups.set(key, (g = []));
    g.push(i);
    if (!inp.facts.closed) warnings.push({ kind: 'open-mesh', globalId: inp.globalId });
  }
  for (const members of groups.values()) {
    if (members.length === 1) {
      const i = members[0]!;
      records[i] = record(inputs[i]!, baseAt[i]!, baseAt[i]!, cellsAt[i]!, shapeAt[i]!, '');
      continue;
    }
    // every member gets <Uid>-<D>; the same D and the same ShapeKey are true duplicates, numbered by GlobalId
    const byD = new Map<string, number[]>();
    for (const i of members) {
      const d = shapeBody(shapeAt[i]!).slice(0, 4);
      let l = byD.get(d);
      if (!l) byD.set(d, (l = []));
      l.push(i);
    }
    for (const [d, list] of byD) {
      const sorted = [...list].sort((a, b) => (inputs[a]!.globalId < inputs[b]!.globalId ? -1 : inputs[a]!.globalId > inputs[b]!.globalId ? 1 : a - b));
      const first = `${baseAt[sorted[0]!]!}-${d}`;
      if (new Set(sorted.map((i) => shapeAt[i]!)).size > 1) warnings.push({ kind: 'discriminator-clash', baseUid: baseAt[sorted[0]!]!, globalIds: sorted.map((i) => inputs[i]!.globalId) });
      sorted.forEach((i, n) => {
        const uid = n === 0 ? first : `${first}-${n + 1}`;
        const dup = n === 0 ? '' : first;
        records[i] = record(inputs[i]!, uid, baseAt[i]!, cellsAt[i]!, shapeAt[i]!, dup);
        if (dup) warnings.push({ kind: 'duplicate', uid, duplicateOf: dup, globalId: inputs[i]!.globalId });
      });
    }
  }
  return { records, warnings, resolutionMm };
}

function record(inp: IdentityInput, uid: string, baseUid: string, cells: Cells6, shapeKey: string, duplicateOf: string): IdentityRecord {
  return {
    uid, baseUid, source: inp.source, globalId: inp.globalId, ifcClass: inp.ifcClass, cells, boxUm: inp.boxUm, shapeKey,
    signature: inp.signature ?? '', mark: inp.mark ?? '', role: inp.role ?? '', duplicateOf, previousUid: '',
  };
}

/** The text of `XR_Identity.Bbox`: the six cells, readable. */
export const bboxText = (c: readonly number[]): string => `${c[0]} ${c[1]} ${c[2]} .. ${c[3]} ${c[4]} ${c[5]}`;

export { schemeText };
