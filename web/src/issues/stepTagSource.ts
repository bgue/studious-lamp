// Field import, the tag scan of the full IFC text (design 4.5). The in-memory scan sees at most 24 properties per element; a tag held in
// a custom property set can be missing there. When the bytes of the IFC are still available (ifcsave/source.ts) this reads them once,
// sliced, and adds hits to the same TagAccumulator, as `<Pset>.<Prop>` exactly like the in-memory scan:
//   pass 1  IFCPROPERTYSINGLEVALUE whose label, identifier, text or integer value is a key of the import's tag map
//   pass 2  IFCPROPERTYSET (which of the hit properties it holds) and the type objects (IFC...TYPE, HasPropertySets)
//   pass 3  IFCRELDEFINESBYPROPERTIES and IFCRELDEFINESBYTYPE: the element express ids; mapped to elements by express id
// The statement splitter is a byte state machine (strings and comments honoured, as in ifcsave/stepScan.ts); names and values are
// decoded with ifcsave/stepText.ts. Memory is bounded by the tag map and the hits, never by the file. Pure apart from Blob reads.

import { decodeString, parseStatement } from '../ifcsave/stepText';
import type { ElementId, SceneModel } from '../types';
import { yieldToUi } from './importParse';
import type { TagAccumulator } from './tagIndex';
import type { TagTier } from './fieldTypes';

export interface StepSourceFile {
  blob: Blob;
  /** The name the importer gave the file; used to tell federated files apart (`ElementRecord.file`). */
  fileName?: string;
}

export interface StepTagOptions {
  yielder?: () => Promise<void>;
  onProgress?: (doneBytes: number, totalBytes: number) => void;
  signal?: { cancelled: boolean };
  /** Bytes per read. Default 4 MB. */
  chunk?: number;
  /** Most single-value properties kept as hits (a tag like `1` would match thousands). Default 200,000. */
  maxHitProps?: number;
}

export interface StepTagStats {
  bytes: number;
  ms: number;
  /** Passes over the text actually made (1 when no property value matched a tag). */
  passes: number;
  /** Single-value properties that matched a tag. */
  hitProps: number;
  /** Hits recorded in the accumulator. */
  hits: number;
  mbPerSecond: number;
  truncated: boolean;
}

const latin1 = new TextDecoder('latin1');
const now = (): number => (typeof performance !== 'undefined' ? performance.now() : Date.now());

const bytes = (s: string): number[] => Array.from(s, (c) => c.charCodeAt(0));
const NAMES = {
  sv: bytes('IFCPROPERTYSINGLEVALUE'),
  pset: bytes('IFCPROPERTYSET'),
  relp: bytes('IFCRELDEFINESBYPROPERTIES'),
  relt: bytes('IFCRELDEFINESBYTYPE'),
};
const TYPE_END = bytes('TYPE');
const K_SV = 1, K_PSET = 2, K_RELP = 4, K_RELT = 8, K_TYPE = 16;

const up = (c: number): number => (c >= 97 && c <= 122 ? c - 32 : c);
function nameIs(b: Uint8Array, at: number, len: number, pat: number[]): boolean {
  if (len !== pat.length) return false;
  for (let i = 0; i < len; i++) if (up(b[at + i]!) !== pat[i]) return false;
  return true;
}

function kindOf(b: Uint8Array, at: number, len: number, mask: number): number {
  if (len < 9 || up(b[at]!) !== 73 || up(b[at + 1]!) !== 70 || up(b[at + 2]!) !== 67) return 0;
  if (mask & K_SV && nameIs(b, at, len, NAMES.sv)) return K_SV;
  if (mask & K_PSET && nameIs(b, at, len, NAMES.pset)) return K_PSET;
  if (mask & K_RELP && nameIs(b, at, len, NAMES.relp)) return K_RELP;
  if (mask & K_RELT && nameIs(b, at, len, NAMES.relt)) return K_RELT;
  if (mask & K_TYPE && len > 10) {
    for (let i = 0; i < 4; i++) if (up(b[at + len - 4 + i]!) !== TYPE_END[i]) return 0;
    return K_TYPE;
  }
  return 0;
}

/** Walk the statements of a blob, chunk by chunk; `on` gets the kind, the express id and the statement text of the wanted ones only. */
async function walk(blob: Blob, mask: number, on: (kind: number, id: number, text: string) => void, o: StepTagOptions, base: number, total: number): Promise<void> {
  const chunk = o.chunk ?? 4 * 1024 * 1024;
  const yielder = o.yielder ?? yieldToUi;
  let carry = new Uint8Array(0);
  let lastYield = now();
  for (let off = 0; off < blob.size; off += chunk) {
    if (o.signal?.cancelled) return;
    const fresh = new Uint8Array(await blob.slice(off, Math.min(blob.size, off + chunk)).arrayBuffer());
    let buf = fresh;
    if (carry.length) {
      buf = new Uint8Array(carry.length + fresh.length);
      buf.set(carry);
      buf.set(fresh, carry.length);
    }
    const n = buf.length;
    let i = 0;
    let keep = n;
    while (i < n) {
      const c0 = buf[i]!;
      if (c0 <= 32) { i++; continue; }
      if (c0 === 47) {
        if (i + 1 >= n) { keep = i; break; }
        if (buf[i + 1] === 42) {
          let k = i + 2;
          while (k + 1 < n && !(buf[k] === 42 && buf[k + 1] === 47)) k++;
          if (k + 1 >= n) { keep = i; break; }
          i = k + 2;
        } else i++;
        continue;
      }
      let j = i;
      let done = false;
      while (j < n) {
        const c = buf[j]!;
        if (c === 59) { done = true; break; }
        if (c === 39) {
          j++;
          while (j < n && buf[j] !== 39) j++;
          if (j >= n) break;
          j++;
        } else if (c === 47 && j + 1 < n && buf[j + 1] === 42) {
          let k = j + 2;
          while (k + 1 < n && !(buf[k] === 42 && buf[k + 1] === 47)) k++;
          if (k + 1 >= n) break;
          j = k + 2;
        } else j++;
      }
      if (!done) { keep = i; break; }
      if (buf[i] === 35) {
        let p = i + 1;
        let id = 0;
        while (p < j && buf[p]! >= 48 && buf[p]! <= 57) id = id * 10 + buf[p++]! - 48;
        while (p < j && (buf[p] === 32 || buf[p] === 61 || buf[p]! < 32)) p++;
        const t0 = p;
        while (p < j) {
          const c = buf[p]!;
          if ((c >= 65 && c <= 90) || (c >= 97 && c <= 122) || (c >= 48 && c <= 57) || c === 95) p++;
          else break;
        }
        const kind = kindOf(buf, t0, p - t0, mask);
        if (kind) on(kind, id, latin1.decode(buf.subarray(i, j + 1)));
      }
      i = j + 1;
    }
    carry = keep < n ? buf.slice(keep) : new Uint8Array(0);
    o.onProgress?.(base + Math.min(blob.size, off + chunk), total);
    if (now() - lastYield > 12) {
      await yielder();
      lastYield = now();
    }
  }
}

// ---------------------------------------------------------------- statement readers

const STR = "'((?:[^']|'')*)'";
const SV_RE = new RegExp(`^#\\d+\\s*=\\s*IFCPROPERTYSINGLEVALUE\\s*\\(\\s*${STR}\\s*,\\s*(?:\\$|'(?:[^']|'')*')\\s*,\\s*IFC(?:LABEL|IDENTIFIER|TEXT|INTEGER)\\s*\\(\\s*(?:${STR}|(-?\\d+))\\s*\\)`, 'i');
const PSET_RE = new RegExp(`^#\\d+\\s*=\\s*IFCPROPERTYSET\\s*\\(\\s*'(?:[^']|'')*'\\s*,\\s*(?:#\\d+|\\$)\\s*,\\s*(?:${STR}|\\$)\\s*,\\s*(?:'(?:[^']|'')*'|\\$)\\s*,\\s*\\(([^)]*)\\)`, 'i');
const REL_TAIL = /\(([^()]*)\)\s*,\s*#(\d+)\s*\)\s*;?\s*$/;
const REL_TARGET = /,\s*#(\d+)\s*\)\s*;?\s*$/;

const text = (s: string): string => decodeString(s.includes("''") ? s.replace(/''/g, "'") : s);
const refs = (list: string): number[] => {
  const out: number[] = [];
  const re = /#(\d+)/g;
  for (let m = re.exec(list); m; m = re.exec(list)) out.push(Number(m[1]));
  return out;
};

interface PropHit {
  name: string;
  hits: Array<[number, TagTier]>;
}

/** Express id -> element id of the source file: all elements for a single file, those with `file === fileName` for several. */
function elementsByExpress(model: SceneModel, fileName: string | undefined, several: boolean): Map<number, ElementId> {
  const m = new Map<number, ElementId>();
  for (const e of model.elements) {
    if (e.expressId === undefined) continue;
    if (several && fileName && e.file !== undefined && e.file !== fileName) continue;
    m.set(e.expressId, e.id);
  }
  return m;
}

/** Run the three passes over one file, adding to `acc`. Returns hits added and whether the hit property cap cut the scan. */
async function scanOne(file: StepSourceFile, several: boolean, acc: TagAccumulator, model: SceneModel, o: StepTagOptions, base: number, total: number, stat: StepTagStats): Promise<void> {
  const cap = o.maxHitProps ?? 200_000;
  const hitProps = new Map<number, PropHit>();
  const onSv = (_k: number, id: number, t: string): void => {
    const m = SV_RE.exec(t);
    if (!m) return;
    const raw = m[2] !== undefined ? text(m[2]) : m[3]!;
    let list: Array<[number, TagTier]> | null = null;
    acc.lookup(raw, (tag, tier) => (list ??= []).push([tag, tier]));
    if (!list) return;
    if (hitProps.size >= cap) { stat.truncated = true; return; }
    hitProps.set(id, { name: text(m[1]!), hits: list });
  };
  await walk(file.blob, K_SV, onSv, o, base, total);
  stat.passes++;
  stat.hitProps += hitProps.size;
  if (hitProps.size === 0 || o.signal?.cancelled) return;

  // pass 2: property sets holding hit properties, and every type object's property set list
  const psets = new Map<number, { name: string; props: number[] }>();
  const typeSets = new Map<number, number[]>();
  const onPset = (kind: number, id: number, t: string): void => {
    if (kind === K_PSET) {
      const m = PSET_RE.exec(t);
      if (!m) return;
      const props = refs(m[2]!).filter((p) => hitProps.has(p));
      if (props.length) psets.set(id, { name: m[1] !== undefined ? text(m[1]) : '', props });
    } else {
      let st;
      try { st = parseStatement(t); } catch { return; }
      const l = st?.args[5];
      if (l && l.t === 'list') {
        const ids = l.v.filter((v) => v.t === 'ref').map((v) => (v as { id: number }).id);
        if (ids.length) typeSets.set(id, ids);
      }
    }
  };
  await walk(file.blob, K_PSET | K_TYPE, onPset, o, base + file.blob.size, total);
  stat.passes++;
  const typeHits = new Map<number, number[]>();
  for (const [tid, ids] of typeSets) {
    const have = ids.filter((p) => psets.has(p));
    if (have.length) typeHits.set(tid, have);
  }
  if ((psets.size === 0 && typeHits.size === 0) || o.signal?.cancelled) return;

  // pass 3: the relations that give the property sets to elements
  const byExpress = elementsByExpress(model, file.fileName, several);
  const give = (psetIds: readonly number[], objects: readonly number[]): void => {
    for (const ps of psetIds) {
      const set = psets.get(ps)!;
      for (const pid of set.props) {
        const ph = hitProps.get(pid)!;
        const property = set.name ? `${set.name}.${ph.name}` : ph.name;
        for (const obj of objects) {
          const el = byExpress.get(obj);
          if (el === undefined) continue;
          for (const [tag, tier] of ph.hits) {
            acc.add(tag, property, el, tier);
            stat.hits++;
          }
        }
      }
    }
  };
  const onRel = (kind: number, _id: number, t: string): void => {
    const tail = REL_TARGET.exec(t);
    if (!tail) return;
    const target = Number(tail[1]);
    const sets = kind === K_RELP ? (psets.has(target) ? [target] : null) : typeHits.get(target) ?? null;
    if (!sets) return;
    const m = REL_TAIL.exec(t);
    if (m) give(sets, refs(m[1]!));
  };
  await walk(file.blob, K_RELP | K_RELT, onRel, o, base + 2 * file.blob.size, total);
  stat.passes++;
}

/**
 * Scan the IFC text of `files` for the tags in `acc`. Adds `<Pset>.<Prop>` hits for the elements of `model` (matched by express id).
 * One linear pass for the property values, and two more only when a value matched.
 */
export async function scanStepTags(files: readonly StepSourceFile[], acc: TagAccumulator, model: SceneModel, o: StepTagOptions = {}): Promise<StepTagStats> {
  const t0 = now();
  const total = files.reduce((s, f) => s + f.blob.size * 3, 0);
  const stat: StepTagStats = { bytes: files.reduce((s, f) => s + f.blob.size, 0), ms: 0, passes: 0, hitProps: 0, hits: 0, mbPerSecond: 0, truncated: false };
  if (acc.tags.length === 0) return stat;
  let base = 0;
  for (const f of files) {
    if (o.signal?.cancelled) break;
    await scanOne(f, files.length > 1, acc, model, o, base, total, stat);
    base += f.blob.size * 3;
  }
  stat.ms = Math.round(now() - t0);
  // throughput of the first pass, the one that reads every statement
  stat.mbPerSecond = stat.ms > 0 ? stat.bytes / 1048576 / (stat.ms / 1000) : 0;
  return stat;
}

/** For `scanTags({ extra })`: the STEP scan as a step run against the accumulator after the model scan. `done` gets the stats. */
export function stepExtra(files: readonly StepSourceFile[], model: SceneModel, o: StepTagOptions = {}, done?: (s: StepTagStats) => void): (acc: TagAccumulator) => Promise<void> {
  return async (acc) => {
    const s = await scanStepTags(files, acc, model, o);
    done?.(s);
  };
}
