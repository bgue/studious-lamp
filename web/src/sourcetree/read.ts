// Read and check a `*.tree.json` file (docs/design/source-tree.md, "The file"). Pure: no DOM, so it runs in the worker (worker.ts) and in tests.
// A problem names the node that has it. A bad file is an error with a plain sentence; nothing is half read.

import { FORMATS_READ, MAX_NODES } from './types';
import type { PropVal, SourceTree } from './types';

export type ReadResult = { ok: true; tree: SourceTree; warnings: string[] } | { ok: false; error: string };

const isObj = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v);
const text = (v: unknown): string | null => (typeof v === 'string' ? v : typeof v === 'number' && Number.isFinite(v) ? String(v) : null);
const nth = (i: number): string => `node ${i + 1}`;

/** Parse the text of a tree file. `file` is the file's name, kept in the tree. */
export function readTree(source: string, file: string): ReadResult {
  let json: unknown;
  try {
    json = JSON.parse(source);
  } catch (e) {
    return { ok: false, error: `${file} is not valid JSON (${e instanceof Error ? e.message : String(e)}).` };
  }
  return readTreeJson(json, file);
}

export function readTreeJson(json: unknown, file: string): ReadResult {
  if (!isObj(json)) return { ok: false, error: `${file} is not a source tree: the top level is not an object.` };
  const format = json['format'];
  if (typeof format !== 'string' || !FORMATS_READ.includes(format)) {
    return { ok: false, error: `${file} is not a source tree this viewer reads: its format is ${typeof format === 'string' ? `"${format}"` : 'missing'}; the viewer reads ${FORMATS_READ.map((f) => `"${f}"`).join(', ')}.` };
  }
  const raw = json['nodes'];
  if (!Array.isArray(raw)) return { ok: false, error: `${file} has no "nodes" list.` };
  if (raw.length > MAX_NODES) return { ok: false, error: `${file} has ${raw.length.toLocaleString('en-US')} nodes; the viewer reads at most ${MAX_NODES.toLocaleString('en-US')}.` };
  const n = raw.length;
  const id = new Array<string>(n);
  const name = new Array<string>(n);
  const kind = new Array<string>(n);
  const key = new Array<string | null>(n);
  const ifc = new Array<string | null>(n);
  const ifcFile = new Array<string | null>(n);
  const props = new Array<Record<string, PropVal> | null>(n);
  const parentId = new Array<string | null>(n);
  const index = new Map<string, number>();
  const warnings: string[] = [];
  let droppedProps = 0;
  for (let i = 0; i < n; i++) {
    const r = raw[i];
    if (!isObj(r)) return { ok: false, error: `${file}: ${nth(i)} is not an object.` };
    const nid = text(r['id']);
    if (nid === null || nid === '') return { ok: false, error: `${file}: ${nth(i)} has no "id".` };
    const prev = index.get(nid);
    if (prev !== undefined) return { ok: false, error: `${file}: the id "${nid}" is used by ${nth(prev)} and ${nth(i)}; ids must be unique.` };
    index.set(nid, i);
    id[i] = nid;
    const nm = text(r['name']);
    if (nm === null) return { ok: false, error: `${file}: the node "${nid}" has no "name".` };
    name[i] = nm;
    kind[i] = text(r['kind']) ?? '';
    const k = text(r['key']);
    key[i] = k === null || k === '' ? null : k;
    const g = text(r['ifc']);
    ifc[i] = g === null || g === '' ? null : g;
    const f = text(r['ifcFile']);
    ifcFile[i] = f === null || f === '' ? null : f;
    const p = text(r['parent']);
    parentId[i] = p === null || p === '' ? null : p;
    const pr = r['props'];
    if (isObj(pr)) {
      let out: Record<string, PropVal> | null = null;
      for (const pk of Object.keys(pr)) {
        const v = pr[pk];
        const pv: PropVal | null = typeof v === 'string' ? v : typeof v === 'number' && Number.isFinite(v) ? v : typeof v === 'boolean' ? (v ? 'Yes' : 'No') : null;
        if (pv === null) {
          droppedProps++;
          continue;
        }
        (out ??= {})[pk] = pv;
      }
      props[i] = out;
    } else props[i] = null;
  }
  const parent = new Int32Array(n).fill(-1);
  for (let i = 0; i < n; i++) {
    const p = parentId[i];
    if (p === null || p === undefined) continue;
    const pi = index.get(p);
    if (pi === undefined) return { ok: false, error: `${file}: the node "${id[i]}" names the parent "${p}", which is not in the file.` };
    parent[i] = pi;
  }
  // a cycle: a parent chain that comes back to itself
  const state = new Uint8Array(n); // 0 new, 1 on the current chain, 2 known to reach a root
  for (let i = 0; i < n; i++) {
    if (state[i] === 2) continue;
    const chain: number[] = [];
    let c = i;
    while (c !== -1 && state[c] === 0) {
      state[c] = 1;
      chain.push(c);
      c = parent[c]!;
    }
    if (c !== -1 && state[c] === 1) return { ok: false, error: `${file}: the nodes "${id[c]}" and "${id[parent[c]!]}" are in a cycle: their parents never reach a root.` };
    for (const x of chain) state[x] = 2;
  }
  // children in file order (CSR)
  const childStart = new Int32Array(n + 1);
  for (let i = 0; i < n; i++) if (parent[i]! >= 0) childStart[parent[i]! + 1]!++;
  for (let i = 0; i < n; i++) childStart[i + 1]! += childStart[i]!;
  const children = new Int32Array(childStart[n]!);
  const fill = childStart.slice(0, n);
  const roots: number[] = [];
  for (let i = 0; i < n; i++) {
    const p = parent[i]!;
    if (p < 0) roots.push(i);
    else children[fill[p]!++] = i;
  }
  const src = json['source'];
  const link = json['link'];
  const field = isObj(link) ? text(link['field']) : null;
  if (droppedProps > 0) warnings.push(`${droppedProps.toLocaleString('en-US')} property values were not text or numbers and were left out.`);
  const tree: SourceTree = {
    file,
    source: isObj(src) ? { ...(text(src['tool']) ? { tool: text(src['tool'])! } : {}), ...(text(src['exported']) ? { exported: text(src['exported'])! } : {}) } : {},
    linkField: field === null || field === '' ? null : field,
    count: n, id, name, kind, key, ifc, ifcFile, parent, props, childStart, children, roots,
  };
  return { ok: true, tree, warnings };
}

/** The path of a node: the names from its root, joined by `/`. */
export function pathOf(tree: SourceTree, i: number): string {
  const parts: string[] = [];
  for (let c = i; c !== -1; c = tree.parent[c]!) parts.push(tree.name[c]!);
  return parts.reverse().join('/');
}
