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

/** Rows (Uid, detail) from a returned IFC text. An element without an XR_Identity.Uid is matched later by its GlobalId. */
export function parseReturnedIfc(text: string, o: ReturnedIfcOptions = {}): ParsedReturn {
  const names = (o.referenceNames ?? DEFAULT_REFERENCE_NAMES).map((n) => n.trim()).filter(Boolean);
  const wantProp = (set: string, prop: string): boolean => names.some((n) => (n.includes('.') ? n.toLowerCase() === `${set}.${prop}`.toLowerCase() : n.toLowerCase() === prop.toLowerCase()));
  const guid = new Map<number, string>();
  const singles = new Map<number, { name: string; value: string }>();
  const sets = new Map<number, { name: string; props: number[] }>();
  const defines: Array<{ objects: number[]; set: number }> = [];
  const members = new Map<number, number[]>(); // parent -> related objects
  const rebar = new Map<number, { cls: string; tag: string }>();
  for (const s of scanStatements(text)) {
    const g = ROOTED.exec(s.text.length > 200 ? s.text.slice(0, 200) : s.text);
    if (g) guid.set(Number(g[1]), g[3]!);
    const head = /^\s*#\d+\s*=\s*([A-Za-z0-9_]+)/.exec(s.text.length > 80 ? s.text.slice(0, 80) : s.text);
    if (!head) continue;
    const type = head[1]!.toUpperCase();
    if (!WANT.test(type)) continue;
    const st = parseStatement(s.text);
    if (!st || st.id === undefined) continue;
    const a = st.args;
    switch (st.type) {
      case 'IFCPROPERTYSINGLEVALUE': singles.set(st.id, { name: sv(a[0]), value: nominalText(a[2]) }); break;
      case 'IFCPROPERTYSET': sets.set(st.id, { name: sv(a[2]), props: refs(a[4]) }); break;
      case 'IFCRELDEFINESBYPROPERTIES': defines.push({ objects: refs(a[4]), set: refId(a[5]) }); break;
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
        if (REBAR.has(st.type)) rebar.set(st.id, { cls: st.type, tag: sv(a[7]) || sv(a[2]) });
    }
  }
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
