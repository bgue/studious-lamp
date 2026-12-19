// Link the nodes of a source tree to the elements of the model (docs/design/source-tree.md, "Linking nodes to elements"). Pure: it reads an
// `LinkEnv` (the element records and, when it is ready, the full property index), so it is tested without a viewer.
//
// Per root (a file of the upstream model): which IFC file, which field holds the upstream id, then the match. A node with `ifc` is the element
// with that GlobalId (it wins over `key`); a node with `key` is every element whose field has that value.

import type { SourceTree } from './types';

export const FIELD_TAG = 'Attr.Tag';
export const FIELD_NAME = 'Attr.Name';
/** The number at the end of the element name after the last `:` (Revit names: `Family:Type:Type:367888`). */
export const FIELD_NAME_LAST = 'Name:last';

export interface LinkEnv {
  /** One entry per element row (the row is the viewer's element id). */
  count: number;
  globalId(row: number): string;
  /** The source file of an element, or null when the model has one file (or none). */
  file(row: number): string | null;
  /** The value of a field for an element, or undefined. Fields: `Attr.Tag`, `Attr.Name`, `Name:last`, `Set.Property`. */
  value(row: number, field: string): string | number | boolean | undefined;
  /** Property keys with their row counts: candidates for the id field. */
  keys(): Array<{ name: string; count: number; kind: 'string' | 'number' | 'boolean' | 'mixed' }>;
  rowOfGlobalId(gid: string): number | undefined;
}

export interface FieldTry {
  field: string;
  matches: number;
}

export interface RootLink {
  /** Node index of the root. */
  root: number;
  rootName: string;
  /** The IFC file linked into, or null when the model has one file. */
  ifcFile: string | null;
  field: string;
  /** How the field was chosen: the file said, the setting said, or the viewer found it. */
  how: 'file' | 'setting' | 'found' | 'none';
  /** Nodes with a key (or GlobalId). */
  keyed: number;
  /** Of those, nodes that reached at least one element. */
  found: number;
  /** Elements of the IFC file the root links into. */
  fileElements: number;
  /** Fields tried while looking for the id field, best first (empty when the file or the setting named it). */
  tried: FieldTry[];
  /** A plain sentence about a problem (the named IFC file is not open, nothing matched). */
  note: string;
}

export interface TreeLink {
  roots: RootLink[];
  /** Node index -> element ids it links to itself (not its descendants), or null. */
  nodeEls: Array<Int32Array | null>;
  /** Nodes with a key or GlobalId that reached no element ("Not in the IFC"). */
  notInIfc: number[];
  /** Elements of the linked files that no node links ("Only in the IFC"). */
  onlyInIfc: number[];
  /** Element id -> the first node (lowest index) that links it, -1 for none. */
  firstNode: Int32Array;
}

const norm = (v: string | number | boolean | undefined): string | null => (v === undefined || v === '' ? null : String(v).trim() || null);

/** Descendants of a root that carry a key or a GlobalId, in tree order. */
function keyedUnder(tree: SourceTree, root: number): number[] {
  const out: number[] = [];
  const stack = [root];
  while (stack.length > 0) {
    const n = stack.pop()!;
    if (tree.key[n] !== null || tree.ifc[n] !== null) out.push(n);
    for (let c = tree.childStart[n + 1]! - 1; c >= tree.childStart[n]!; c--) stack.push(tree.children[c]!);
  }
  return out;
}

const SAMPLE = 2000;

/** Up to SAMPLE distinct keys, evenly spaced. */
function sampleKeys(tree: SourceTree, nodes: readonly number[]): string[] {
  const keys = nodes.map((n) => tree.key[n]).filter((k): k is string => k !== null);
  if (keys.length <= SAMPLE) return [...new Set(keys)];
  const out = new Set<string>();
  const step = keys.length / SAMPLE;
  for (let i = 0; i < SAMPLE; i++) out.add(keys[Math.floor(i * step)]!);
  return [...out];
}

function matchesOf(env: LinkEnv, rows: readonly number[], field: string, want: ReadonlySet<string>): number {
  const seen = new Set<string>();
  for (const r of rows) {
    const v = norm(env.value(r, field));
    if (v !== null && want.has(v)) seen.add(v);
  }
  return seen.size;
}

const ID_LIKE = /id|guid|element/i;

/** The candidate fields in the order they are tried (docs: Attr.Tag, the end of the name, id-like properties, every other property). */
function candidates(env: LinkEnv): string[][] {
  const keys = env.keys().filter((k) => k.name !== FIELD_TAG && k.name !== FIELD_NAME && k.kind !== 'boolean');
  const idLike = keys.filter((k) => ID_LIKE.test(k.name)).sort((a, b) => b.count - a.count).slice(0, 40).map((k) => k.name);
  const rest = keys.filter((k) => !ID_LIKE.test(k.name) && k.count >= Math.max(10, env.count / 100)).sort((a, b) => b.count - a.count).slice(0, 40).map((k) => k.name);
  return [[FIELD_TAG], [FIELD_NAME_LAST], idLike, rest];
}

interface Found {
  field: string;
  matches: number;
  tried: FieldTry[];
}

/** The first field that matches at least half of the sample; else the best field with any match. */
function detect(env: LinkEnv, rows: readonly number[], want: ReadonlySet<string>): Found {
  const tried: FieldTry[] = [];
  let best: FieldTry | null = null;
  for (const tier of candidates(env)) {
    for (const field of tier) {
      const m = matchesOf(env, rows, field, want);
      tried.push({ field, matches: m });
      if (!best || m > best.matches) best = { field, matches: m };
      if (m * 2 >= want.size && m > 0) {
        tried.sort((a, b) => b.matches - a.matches);
        return { field, matches: m, tried: tried.slice(0, 6) };
      }
    }
  }
  tried.sort((a, b) => b.matches - a.matches);
  return { field: best && best.matches > 0 ? best.field : '', matches: best?.matches ?? 0, tried: tried.filter((t) => t.matches > 0).slice(0, 6) };
}

export interface LinkOptions {
  /** The setting `model.sourceTree.linkField`: overrides the field of every root. Empty: the file's, else found. */
  linkField?: string;
}

const base = (f: string): string => f.split(/[\\/]/).pop()!.toLowerCase();

/** The element rows per IFC file name; a model without file names has one entry with the key `''`. */
function rowsByFile(env: LinkEnv): Map<string, number[]> {
  const m = new Map<string, number[]>();
  for (let r = 0; r < env.count; r++) {
    const f = env.file(r) ?? '';
    const l = m.get(f);
    if (l) l.push(r);
    else m.set(f, [r]);
  }
  return m;
}

/** Link every root of a tree. */
export function linkTree(tree: SourceTree, env: LinkEnv, opts: LinkOptions = {}): TreeLink {
  const nodeEls: Array<Int32Array | null> = new Array(tree.count).fill(null);
  const notInIfc: number[] = [];
  const roots: RootLink[] = [];
  const firstNode = new Int32Array(env.count).fill(-1);
  const linkedRows = new Uint8Array(env.count);
  const files = rowsByFile(env);
  const fileNames = [...files.keys()];
  const forced = opts.linkField?.trim() ?? '';

  for (const root of tree.roots) {
    const nodes = keyedUnder(tree, root);
    const want = new Set(sampleKeys(tree, nodes));
    const rl: RootLink = { root, rootName: tree.name[root]!, ifcFile: null, field: '', how: 'none', keyed: nodes.length, found: 0, fileElements: 0, tried: [], note: '' };
    roots.push(rl);
    if (nodes.length === 0) {
      rl.note = 'This part of the tree has no upstream ids.';
      continue;
    }
    const givenField = forced || tree.linkField || '';
    const givenFile = tree.ifcFile[root];
    // which IFC file
    let candidateFiles: string[] = fileNames;
    if (givenFile) {
      const hit = fileNames.filter((f) => f === givenFile || base(f) === base(givenFile));
      if (hit.length > 0) candidateFiles = hit;
      else rl.note = `The IFC file ${givenFile} is not open; the nodes were looked for in the open files.`;
    }
    let chosenFile = candidateFiles[0] ?? '';
    let rows = files.get(chosenFile) ?? [];
    let found: Found | null = null;
    if (candidateFiles.length > 1) {
      // the open file where the most keys match
      let bestM = -1;
      for (const f of candidateFiles) {
        const r = files.get(f)!;
        const fnd = givenField ? { field: givenField, matches: matchesOf(env, r, givenField, want), tried: [] } : detect(env, r, want);
        if (fnd.matches > bestM) {
          bestM = fnd.matches;
          chosenFile = f;
          rows = r;
          found = fnd;
        }
      }
    }
    rl.ifcFile = fileNames.length > 1 || (fileNames.length === 1 && fileNames[0] !== '') ? chosenFile : null;
    rl.fileElements = rows.length;
    // which field
    if (givenField) {
      rl.field = givenField;
      rl.how = forced ? 'setting' : 'file';
      if (!found) found = { field: givenField, matches: matchesOf(env, rows, givenField, want), tried: [] };
      if (found.matches === 0) rl.tried = detect(env, rows, want).tried;
    } else {
      found ??= detect(env, rows, want);
      rl.field = found.field;
      rl.how = found.field ? 'found' : 'none';
      rl.tried = found.tried;
    }
    // match
    const index = new Map<string, number[]>();
    if (rl.field) {
      for (const r of rows) {
        const v = norm(env.value(r, rl.field));
        if (v === null) continue;
        const l = index.get(v);
        if (l) l.push(r);
        else index.set(v, [r]);
      }
    }
    for (const n of nodes) {
      let hit: number[] | undefined;
      const g = tree.ifc[n];
      if (g !== null && g !== undefined) {
        const r = env.rowOfGlobalId(g);
        if (r !== undefined) hit = [r];
      }
      const k = tree.key[n];
      if (!hit && k !== null && k !== undefined) hit = index.get(k.trim());
      if (!hit || hit.length === 0) {
        notInIfc.push(n);
        continue;
      }
      nodeEls[n] = Int32Array.from(hit);
      rl.found++;
      for (const r of hit) {
        linkedRows[r] = 1;
        if (firstNode[r] === -1 || n < firstNode[r]!) firstNode[r] = n;
      }
    }
    if (rl.found === 0 && !rl.note) rl.note = rl.field ? `No node of ${rl.rootName} matched an element by ${rl.field}.` : `No field of the elements matches the ids of ${rl.rootName}.`;
  }
  // an upstream object with no geometry of its own in the IFC (a curtain wall, a stair, a railing: the IFC keeps only their parts) is found
  // when a node below it reached elements, so it is not "Not in the IFC"
  if (notInIfc.length > 0) {
    const below = new Uint8Array(tree.count);
    for (let n = 0; n < tree.count; n++) {
      if (!nodeEls[n]) continue;
      for (let p = tree.parent[n]!; p >= 0 && !below[p]; p = tree.parent[p]!) below[p] = 1;
    }
    const byRoot = new Map(roots.map((r) => [r.root, r]));
    let w = 0;
    for (const n of notInIfc) {
      if (!below[n]) {
        notInIfc[w++] = n;
        continue;
      }
      let r = n;
      while (tree.parent[r]! >= 0) r = tree.parent[r]!;
      const rl = byRoot.get(r);
      if (rl) rl.found++;
    }
    notInIfc.length = w;
  }
  // elements of the linked files that no node reached
  const linkedFiles = new Set(roots.filter((r) => r.found > 0).map((r) => r.ifcFile ?? ''));
  const onlyInIfc: number[] = [];
  if (linkedFiles.size > 0) {
    for (let r = 0; r < env.count; r++) if (!linkedRows[r] && linkedFiles.has(env.file(r) ?? '')) onlyInIfc.push(r);
  }
  return { roots, nodeEls, notInIfc, onlyInIfc, firstNode };
}

/** "Linked by Attr.Tag: 1,204 of 1,210 found in Clinic.ifc" for one root, with the technical detail alongside. */
export function describeRoot(r: RootLink): string {
  const n = (x: number): string => x.toLocaleString('en-US');
  if (r.keyed === 0) return `${r.rootName}: no upstream ids in this part of the tree.`;
  if (!r.field) return `${r.rootName}: not linked. ${r.note || 'No field of the elements holds these ids.'}`;
  const by = r.field === FIELD_NAME_LAST ? 'the number at the end of the name' : r.field;
  const how = r.how === 'file' ? 'the tree file names it' : r.how === 'setting' ? 'setting model.sourceTree.linkField' : 'found by the viewer';
  const where = r.ifcFile ? ` in ${r.ifcFile}` : '';
  return `${r.rootName}: linked by ${by}: ${n(r.found)} of ${n(r.keyed)} found${where} (${how}).${r.note ? ` ${r.note}` : ''}`;
}
