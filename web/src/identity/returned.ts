// Readers of what comes back from the rebar tool (concrete-export.md section 6): a CSV `uid,detail[,exportId]` or an IFC with
// XR_Identity.Uid and a rebar reference on the element, or IfcReinforcingBar / IfcReinforcingMesh members aggregated under, nested in or
// assigned to it. Pure text in, rows out. The IFC reader is a STEP text scan (no web-ifc): only the statements it needs are parsed.

import { decodeString, parseStatement, scanStatements } from '../ifcsave/stepText';
import type { StepValue } from '../ifcsave/stepText';
import type { MappingRow, ParsedReturn } from './mapping';

/** The default names of a rebar reference property. A name with a dot is `<set>.<property>`, one without matches the property in any set. */
export const DEFAULT_REFERENCE_NAMES: readonly string[] = ['Reference', 'RebarDetail', 'XR_Rebar.Detail'];

/** Split a CSV text into rows of cells (RFC 4180 quoting, `,` or `;` separator, `\r\n` or `\n`). */
export function parseCsvRows(text: string): string[][] {
  const t = text.charCodeAt(0) === 0xfeff ? text.slice(1) : text;
  const sep = ((t.split('\n', 1)[0] ?? '').match(/;/g)?.length ?? 0) > ((t.split('\n', 1)[0] ?? '').match(/,/g)?.length ?? 0) ? ';' : ',';
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = '';
  let q = false;
  for (let i = 0; i < t.length; i++) {
    const c = t[i]!;
    if (q) {
      if (c === '"') { if (t[i + 1] === '"') { cell += '"'; i++; } else q = false; } else cell += c;
    } else if (c === '"' && cell === '') q = true;
    else if (c === sep) { row.push(cell); cell = ''; }
    else if (c === '\n' || c === '\r') {
      if (c === '\r' && t[i + 1] === '\n') i++;
      row.push(cell); cell = '';
      if (row.some((x) => x !== '')) rows.push(row);
      row = [];
    } else cell += c;
  }
  row.push(cell);
  if (row.some((x) => x !== '')) rows.push(row);
  return rows;
}

const norm = (s: string): string => s.toLowerCase().replace(/[^a-z0-9]/g, '');

/** A CSV with a header row: `uid` and one of `detail`, `detailref`, `reference`, `rebar`; optional `exportid`, `source`, `globalid`. */
export function parseMappingCsv(text: string): ParsedReturn {
  const rows = parseCsvRows(text);
  const notes: string[] = [];
  if (rows.length === 0) return { kind: 'csv', rows: [], hadIdentity: true, notes: ['The CSV is empty.'] };
  const head = rows[0]!.map(norm);
  const col = (...names: string[]): number => head.findIndex((h) => names.includes(h));
  const iu = col('uid', 'id'), id = col('detail', 'detailref', 'reference', 'rebar', 'rebardetail'), ie = col('exportid'), is = col('source', 'file'), ig = col('globalid');
  if (iu < 0 && ig < 0) return { kind: 'csv', rows: [], hadIdentity: true, notes: ['The CSV needs a header row with a uid column (and a detail column).'] };
  if (id < 0) return { kind: 'csv', rows: [], hadIdentity: true, notes: ['The CSV needs a detail column (detail, detailref or reference).'] };
  const out: MappingRow[] = [];
  for (const r of rows.slice(1)) {
    const uid = iu >= 0 ? (r[iu] ?? '').trim() : '';
    const detail = (r[id] ?? '').trim();
    const row: MappingRow = { detail };
    if (uid) row.uid = uid;
    if (ie >= 0 && (r[ie] ?? '').trim()) row.exportId = r[ie]!.trim();
    if (is >= 0 && (r[is] ?? '').trim()) row.source = r[is]!.trim();
    if (ig >= 0 && (r[ig] ?? '').trim()) row.globalId = r[ig]!.trim();
    if (uid || row.globalId) out.push(row);
  }
  return { kind: 'csv', rows: out, hadIdentity: true, notes };
}

/** The CSV the export offers as a template: one row per element, the detail empty. */
export function csvTemplate(rows: ReadonlyArray<{ uid: string; mark?: string; role?: string }>, exportId: string): string {
  const q = (s: string): string => (/[",\n;]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s);
  return ['Uid,DetailRef,ExportId,Mark,Role', ...rows.map((r) => [r.uid, '', exportId, r.mark ?? '', r.role ?? ''].map(q).join(','))].join('\n') + '\n';
}

// ---------------------------------------------------------------- returned IFC

const sv = (v: StepValue | undefined): string => (v && v.t === 'str' ? decodeString(v.v) : '');
const refId = (v: StepValue | undefined): number => (v && v.t === 'ref' ? v.id : -1);
const refs = (v: StepValue | undefined): number[] => (v && v.t === 'list' ? v.v.filter((x): x is { t: 'ref'; id: number } => x.t === 'ref').map((x) => x.id) : []);

function nominalText(v: StepValue | undefined): string {
  if (!v) return '';
  if (v.t === 'str') return decodeString(v.v);
  if (v.t === 'typed') return nominalText(v.args[0]);
  if (v.t === 'num') return v.v;
  return '';
}

const WANT = /^(IFCPROPERTYSINGLEVALUE|IFCPROPERTYSET|IFCRELDEFINESBYPROPERTIES|IFCRELAGGREGATES|IFCRELNESTS|IFCRELASSIGNSTOPRODUCT|IFCREINFORCINGBAR|IFCREINFORCINGMESH|IFCREINFORCINGELEMENT|IFCTENDON)$/;
const REBAR = new Set(['IFCREINFORCINGBAR', 'IFCREINFORCINGMESH', 'IFCREINFORCINGELEMENT']);
const ROOTED = /^#(\d+)\s*=\s*(IFC[A-Z0-9]+)\s*\(\s*'([0-9A-Za-z_$]{22})'/;

export interface ReturnedIfcOptions {
  /** Property names that carry the rebar reference (default `DEFAULT_REFERENCE_NAMES`). */
  referenceNames?: readonly string[];
  /** Source file name of the returned IFC, put on every row (the file the elements are in). */
  source?: string;
}

/**
 * The state of one returned-IFC read. Statements come in one at a time (`wants` looks at the start of a statement, `accept` takes the
 * whole text of a wanted one), from the text scan or from the chunked byte scan, so both give the same rows.
 */
class ReturnedCollector {
  readonly names: string[];
  readonly guid = new Map<number, string>();
  readonly singles = new Map<number, { name: string; value: string }>();
  readonly sets = new Map<number, { name: string; props: number[] }>();
  readonly defines: Array<{ objects: number[]; set: number }> = [];
  readonly members = new Map<number, number[]>(); // parent -> related objects
  readonly rebar = new Map<number, { cls: string; tag: string }>();

  constructor(private readonly o: ReturnedIfcOptions) {
    this.names = (o.referenceNames ?? DEFAULT_REFERENCE_NAMES).map((n) => n.trim()).filter(Boolean);
  }

  /** Look at the start of a statement (its first 200 characters at most): remember its GlobalId, say whether `accept` is needed. */
  wants(start: string): boolean {
    const g = ROOTED.exec(start.length > 200 ? start.slice(0, 200) : start);
    if (g) this.guid.set(Number(g[1]), g[3]!);
    const head = /^\s*#\d+\s*=\s*([A-Za-z0-9_]+)/.exec(start.length > 80 ? start.slice(0, 80) : start);
    if (!head) return false;
    return WANT.test(head[1]!.toUpperCase());
  }

  accept(text: string): void {
    const st = parseStatement(text);
    if (!st || st.id === undefined) return;
    const a = st.args;
    const { members } = this;
    switch (st.type) {
      case 'IFCPROPERTYSINGLEVALUE': this.singles.set(st.id, { name: sv(a[0]), value: nominalText(a[2]) }); break;
      case 'IFCPROPERTYSET': this.sets.set(st.id, { name: sv(a[2]), props: refs(a[4]) }); break;
      case 'IFCRELDEFINESBYPROPERTIES': this.defines.push({ objects: refs(a[4]), set: refId(a[5]) }); break;
      case 'IFCRELAGGREGATES': case 'IFCRELNESTS': {
        const p = refId(a[4]);
        if (p >= 0) members.set(p, [...(members.get(p) ?? []), ...refs(a[5])]);
        break;
      }
      case 'IFCRELASSIGNSTOPRODUCT': {
        // IFC4: (guid, owner, name, desc, RelatedObjects, RelatingProduct); IFC2x3 has a PredefinedType-free layout of the same order
        const p = refId(a[6]) >= 0 ? refId(a[6]) : refId(a[5]);
        if (p >= 0) members.set(p, [...(members.get(p) ?? []), ...refs(a[4])]);
        break;
      }
      default:
        if (REBAR.has(st.type)) this.rebar.set(st.id, { cls: st.type, tag: sv(a[7]) || sv(a[2]) });
    }
  }

  result(): ParsedReturn {
    const { names, guid, singles, sets, defines, members, rebar } = this;
    const o = this.o;
    const wantProp = (set: string, prop: string): boolean => names.some((n) => (n.includes('.') ? n.toLowerCase() === `${set}.${prop}`.toLowerCase() : n.toLowerCase() === prop.toLowerCase()));
  // properties per element: "<set>.<prop>" -> value
  const propsOf = new Map<number, Map<string, string>>();
  for (const d of defines) {
    const set = sets.get(d.set);
    if (!set) continue;
    for (const obj of d.objects) {
      let m = propsOf.get(obj);
      if (!m) propsOf.set(obj, (m = new Map()));
      for (const pid of set.props) {
        const p = singles.get(pid);
        if (p) m.set(`${set.name}.${p.name}`, p.value);
      }
    }
  }
  const rows: MappingRow[] = [];
  const notes: string[] = [];
  let hadIdentity = false;
  let viaProps = 0, viaMembers = 0;
  const ids = new Set<number>([...propsOf.keys(), ...members.keys()]);
  for (const id of [...ids].sort((x, y) => x - y)) {
    const props = propsOf.get(id);
    const uid = props?.get('XR_Identity.Uid') ?? '';
    const exportId = props?.get('XR_Identity.ExportId') ?? '';
    if (uid) hadIdentity = true;
    const found: string[] = [];
    if (props) {
      for (const [k, v] of props) {
        const dot = k.indexOf('.');
        if (v && wantProp(k.slice(0, dot), k.slice(dot + 1)) && !found.includes(v)) found.push(v);
      }
    }
    if (found.length) viaProps++;
    let detail = found[0] ?? '';
    if (!found.length) {
      const kids = (members.get(id) ?? []).filter((k) => rebar.has(k));
      if (kids.length) {
        const tags = [...new Set(kids.map((k) => rebar.get(k)!.tag).filter(Boolean))].sort();
        const cls = [...new Set(kids.map((k) => rebar.get(k)!.cls))].sort().map((c) => (c === 'IFCREINFORCINGMESH' ? 'mesh' : c === 'IFCREINFORCINGBAR' ? 'bar' : 'reinforcement')).join('+');
        detail = `${kids.length} ${cls} member${kids.length === 1 ? '' : 's'}${tags.length ? ` (${tags.slice(0, 4).join(', ')}${tags.length > 4 ? ', ...' : ''})` : ''}`;
        viaMembers++;
      }
    }
    if (!detail) continue;
    const g = guid.get(id);
    for (const d of found.length ? found : [detail]) {
      const row: MappingRow = { detail: d };
      if (uid) row.uid = uid;
      if (exportId) row.exportId = exportId;
      if (g) row.globalId = g;
      if (o.source) row.source = o.source;
      if (uid || g) rows.push(row);
    }
  }
  if (rows.length === 0) notes.push(`No element carries a rebar reference (${names.join(', ')}) or rebar members.`);
  else notes.push(`${viaProps} elements with a reference property, ${viaMembers} with rebar members.`);
  return { kind: 'ifc', rows, hadIdentity, notes };
}
}

/** Rows (Uid, detail) from a returned IFC text. An element without an XR_Identity.Uid is matched later by its GlobalId. */
export function parseReturnedIfc(text: string, o: ReturnedIfcOptions = {}): ParsedReturn {
  const c = new ReturnedCollector(o);
  for (const s of scanStatements(text)) if (c.wants(s.text)) c.accept(s.text);
  return c.result();
}

// ---------------------------------------------------------------- returned IFC, read in chunks

/** What a streamed read can come from: a Blob or File, a byte stream, or any (async) iterable of byte or text chunks. */
export type ReturnedSource = Blob | ReadableStream<Uint8Array> | AsyncIterable<Uint8Array | string> | Iterable<Uint8Array | string>;

export interface ReturnedStreamStats {
  chunks: number;
  bytes: number;
  statements: number;
  /** Statements whose text was kept to be parsed. */
  kept: number;
  /** The most bytes held for statements that were not finished (not counting the chunk being scanned). */
  maxHeldBytes: number;
}

export interface ReturnedStreamOptions extends ReturnedIfcOptions {
  stats?: ReturnedStreamStats;
}

/** The most bytes of a statement start that are looked at to decide whether the statement is needed (covers 200 characters). */
const HEAD_BYTES = 1024;
const dec = new TextDecoder();
const enc = new TextEncoder();

async function* chunksOf(src: ReturnedSource): AsyncGenerator<Uint8Array> {
  const bytes = (c: Uint8Array | string): Uint8Array => (typeof c === 'string' ? enc.encode(c) : c);
  if (typeof Blob !== 'undefined' && src instanceof Blob) {
    if (typeof src.stream === 'function') {
      const r = src.stream().getReader();
      try { for (;;) { const { done, value } = await r.read(); if (done) return; yield value; } } finally { r.releaseLock(); }
    }
    const step = 4 * 1024 * 1024;
    for (let off = 0; off < src.size; off += step) yield new Uint8Array(await src.slice(off, off + step).arrayBuffer());
    return;
  }
  if (typeof (src as ReadableStream<Uint8Array>).getReader === 'function') {
    const r = (src as ReadableStream<Uint8Array>).getReader();
    try { for (;;) { const { done, value } = await r.read(); if (done) return; yield value; } } finally { r.releaseLock(); }
  }
  for await (const c of src as AsyncIterable<Uint8Array | string>) yield bytes(c);
}

/**
 * Rows (Uid, detail) from a returned IFC read in chunks: the same result as `parseReturnedIfc` on the whole text, without the text.
 * A byte scanner follows the same rules as `scanStatements` (strings with '' escapes, comments, a `;` ends a statement) with its state kept
 * between chunks, so a record, string, escape or comment may start in one chunk and end in another, at any size down to one byte. Only the
 * first HEAD_BYTES of a statement are kept to decide whether it is needed; the text of the few statements that are needed (properties,
 * property sets, relations, rebar) is joined and parsed, and the rest is dropped as it passes.
 */
export async function parseReturnedIfcStream(src: ReturnedSource, o: ReturnedStreamOptions = {}): Promise<ParsedReturn> {
  const c = new ReturnedCollector(o);
  const stats = o.stats;
  const NORMAL = 0, STR = 1, COMMENT = 2;
  let mode = NORMAL;
  let slash = false; // a `/` was seen in normal mode, whether `*` follows is not known yet
  let star = false; // in a comment, the last byte was `*`
  let open = false; // a statement has started
  let parts: Uint8Array[] = []; // bytes of the open statement (kept while it may be needed)
  let held = 0; // bytes in `parts`
  let total = 0; // bytes of the open statement so far
  let verdict: 'undecided' | 'keep' | 'drop' = 'undecided';

  const decide = (): void => {
    if (verdict !== 'undecided') return;
    const head = parts.length === 1 ? parts[0]! : concat(parts, held);
    verdict = c.wants(dec.decode(head.length > HEAD_BYTES ? head.subarray(0, HEAD_BYTES) : head)) ? 'keep' : 'drop';
    if (verdict === 'drop') { parts = []; held = 0; }
  };
  const add = (b: Uint8Array): void => {
    if (b.length === 0) return;
    total += b.length;
    if (verdict === 'drop') return;
    parts.push(b.slice()); // a copy: the chunk it came from is not kept
    held += b.length;
    if (stats && held > stats.maxHeldBytes) stats.maxHeldBytes = held;
    if (verdict === 'undecided' && held >= HEAD_BYTES) decide();
  };
  const finish = (): void => {
    if (stats) stats.statements++;
    decide();
    if (verdict === 'keep') {
      if (stats) stats.kept++;
      c.accept(dec.decode(concat(parts, held)));
    }
    parts = []; held = 0; total = 0; open = false; verdict = 'undecided';
  };

  for await (const chunk of chunksOf(src)) {
    if (stats) { stats.chunks++; stats.bytes += chunk.length; }
    const n = chunk.length;
    let seg = open ? 0 : -1; // start of the part of this chunk that belongs to the open statement
    for (let i = 0; i < n; i++) {
      const b = chunk[i]!;
      if (mode === STR) {
        if (b === 0x27) mode = NORMAL;
        continue;
      }
      if (mode === COMMENT) {
        if (star && b === 0x2f) { mode = NORMAL; star = false; } else star = b === 0x2a;
        continue;
      }
      if (slash) {
        slash = false;
        if (b === 0x2a) { mode = COMMENT; star = false; continue; } // the `/` is in the open statement's text when one is open
        // a plain `/`: it starts a statement like any other character above space
        if (!open) {
          open = true;
          if (i === 0) { add(Uint8Array.of(0x2f)); seg = 0; } else seg = i - 1; // at 0 the `/` was the last byte of the chunk before
        }
      }
      if (b === 0x27) {
        if (!open) { open = true; seg = i; }
        mode = STR;
      } else if (b === 0x2f) {
        slash = true; // a comment start or a plain character: decided on the next byte
      } else if (b === 0x3b) {
        if (open) {
          add(chunk.subarray(seg, i + 1));
          finish();
        }
        seg = -1;
      } else if (!open && b > 0x20) {
        open = true;
        seg = i;
      }
    }
    // end of chunk: what belongs to an open statement is carried
    if (open && seg >= 0) add(chunk.subarray(seg, n));
  }
  return c.result();
}

function concat(parts: readonly Uint8Array[], len: number): Uint8Array {
  const out = new Uint8Array(len);
  let at = 0;
  for (const p of parts) { out.set(p, at); at += p.length; }
  return out;
}
