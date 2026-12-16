// The full property index of a model on screen: a PropTable (read.ts) bound to the element records. Compact: element row -> object, then a
// binary search in the object's sorted entries. Never serialised: not in params, share links, views, presets, packed pages or the ledger.
// Pure: no DOM.

import type { PropValue } from '../model/ifcProps';
import { entriesOfObject } from './read';
import type { PropSource, PropTable } from './read';

/** What the index needs of an element record. */
export interface BindElement { globalId: string; expressId?: number; file?: string }

export type KeyKind = 'string' | 'number' | 'boolean' | 'mixed';

export interface KeyStat { name: string; count: number; kind: KeyKind }

export class FullPropIndex {
  /** Element row -> object index of the table, or -1. */
  private readonly rowObj: Int32Array;
  /** Element row -> its file was read (the index can answer for it, a missing key is really missing). */
  private readonly covered: Uint8Array;
  private readonly keyIds = new Map<string, number>();
  private stats: KeyStat[] | null = null;

  /**
   * `elements`: the records of the model. `readFiles`: the file names that were read in full (a file that was skipped covers nothing).
   * Elements are matched by (file, express id); a record without an express id by its GlobalId (without a `~n` suffix) in its file.
   */
  constructor(readonly table: PropTable, elements: ReadonlyArray<BindElement>, readFiles: readonly string[]) {
    const n = elements.length;
    this.rowObj = new Int32Array(n).fill(-1);
    this.covered = new Uint8Array(n);
    table.keys.forEach((k, i) => this.keyIds.set(k, i));
    const fileIdx = new Map<string, number>(table.files.map((f, i) => [f, i]));
    const ok = new Set(readFiles);
    const single = table.files.length === 1 ? table.files[0]! : null;
    const byExpress: Array<Map<number, number>> = table.files.map(() => new Map());
    const byGuid: Array<Map<string, number>> = table.files.map(() => new Map());
    for (let o = 0; o < table.objExpress.length; o++) {
      const f = table.objFile[o]!;
      byExpress[f]!.set(table.objExpress[o]!, o);
      if (table.objGuid[o]) byGuid[f]!.set(table.objGuid[o]!, o);
    }
    for (let r = 0; r < n; r++) {
      const e = elements[r]!;
      const name = e.file ?? single;
      if (name === null) continue;
      if (!ok.has(name)) continue;
      this.covered[r] = 1;
      const f = fileIdx.get(name);
      if (f === undefined) continue;
      let o = e.expressId !== undefined ? byExpress[f]!.get(e.expressId) : undefined;
      if (o === undefined && e.expressId === undefined) o = byGuid[f]!.get(e.globalId.replace(/~\d+$/, ''));
      if (o !== undefined) this.rowObj[r] = o;
    }
  }

  /** The element can be answered for: its file was read. A property it does not have is empty, not unknown. */
  covers(row: number): boolean {
    return this.covered[row] === 1;
  }

  /** The id of a key in this index, or undefined. */
  keyId(name: string): number | undefined {
    return this.keyIds.get(name);
  }

  /** The value of key id `k` for an element row, or undefined. */
  valueAt(row: number, k: number): PropValue | undefined {
    const o = this.rowObj[row]!;
    if (o < 0) return undefined;
    const t = this.table;
    let lo = t.start[o]!;
    let hi = t.start[o + 1]! - 1;
    while (lo <= hi) {
      const mid = (lo + hi) >>> 1;
      const kk = t.entKey[mid]! >>> 1;
      if (kk === k) return t.vals[t.entVal[mid]!];
      if (kk < k) lo = mid + 1;
      else hi = mid - 1;
    }
    return undefined;
  }

  get(row: number, key: string): PropValue | undefined {
    const k = this.keyIds.get(key);
    return k === undefined ? undefined : this.valueAt(row, k);
  }

  /** Where the value came from, or undefined when the element has no such key. */
  sourceAt(row: number, key: string): PropSource | undefined {
    const k = this.keyIds.get(key);
    const o = this.rowObj[row]!;
    if (k === undefined || o < 0) return undefined;
    const t = this.table;
    for (let e = t.start[o]!; e < t.start[o + 1]!; e++) if (t.entKey[e]! >>> 1 === k) return t.entKey[e]! & 1 ? 'type' : 'instance';
    return undefined;
  }

  /** Every entry of an element row, in key order. */
  entries(row: number): Array<{ key: string; value: PropValue; source: PropSource }> {
    const o = this.rowObj[row]!;
    return o < 0 ? [] : entriesOfObject(this.table, o);
  }

  /** How many entries the element has. */
  sizeAt(row: number): number {
    const o = this.rowObj[row]!;
    return o < 0 ? 0 : this.table.start[o + 1]! - this.table.start[o]!;
  }

  /** Every key with the number of bound elements that have it and the kind of its values. Computed once. */
  keyStats(): KeyStat[] {
    if (this.stats) return this.stats;
    const t = this.table;
    const count = new Uint32Array(t.keys.length);
    const kind = new Uint8Array(t.keys.length); // bit 1 string, 2 number, 4 boolean
    const bit = (v: PropValue): number => (typeof v === 'string' ? 1 : typeof v === 'number' ? 2 : 4);
    for (let r = 0; r < this.rowObj.length; r++) {
      const o = this.rowObj[r]!;
      if (o < 0) continue;
      for (let e = t.start[o]!; e < t.start[o + 1]!; e++) {
        const k = t.entKey[e]! >>> 1;
        count[k]!++;
        kind[k]! |= bit(t.vals[t.entVal[e]!]!);
      }
    }
    const out: KeyStat[] = [];
    for (let k = 0; k < t.keys.length; k++) {
      if (count[k] === 0) continue;
      const b = kind[k]!;
      out.push({ name: t.keys[k]!, count: count[k]!, kind: b === 1 ? 'string' : b === 2 ? 'number' : b === 4 ? 'boolean' : 'mixed' });
    }
    this.stats = out;
    return out;
  }
}
