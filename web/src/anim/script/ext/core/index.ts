// The kernel's own extension: the core collections `elements`, `sets` and `storeys`, and the relation `within N m of`, registered
// through the same API as every other extension (docs/design/script-extensions.md A.2, A.7). Hidden: it is not a name after `use`.

import type { Tok } from '../../lexer';
import { setStartWords } from '../registry';
import type { CollectionDef, CompileCtx, ParseCtx, RelationDef, ScriptExtension } from '../types';
import type { Elements, Length } from '../../ast';

/** Does this token start an element base (`where`, `class`, a set word, `(`, ...)? */
export function startsElement(t: Tok | undefined): boolean {
  if (!t) return false;
  if (t.type === 'punct') return t.text === '(';
  if (t.type !== 'word') return false;
  const w = t.text.toLowerCase();
  return ['where', 'class', 'classes', 'set', 'the', 'selection', 'everything', 'it', 'elements', 'active', 'completed', 'critical'].includes(w) || setStartWords().has(w);
}

export interface StoreyRow {
  name: string;
  elevation: number | null;
  ids: string[];
}
export interface SetRow {
  name: string;
  ids: string[];
}

const natural = (a: string, b: string): number => a.localeCompare(b, 'en', { numeric: true, sensitivity: 'base' });

const storeys: CollectionDef<StoreyRow> = {
  item: 'storey',
  plural: 'storeys',
  filter: 'criteria',
  fields: [
    { name: 'name', kind: 'text', describe: 'the name of the storey', get: (r) => r.name },
    { name: 'elevation', kind: 'number', describe: 'its elevation in metres', get: (r) => r.elevation },
    { name: 'count', kind: 'number', describe: 'how many elements are on it', get: (r) => r.ids.length },
  ],
  orders: {
    elevation: (rows) => [...rows].sort((a, b) => (a.elevation ?? Infinity) - (b.elevation ?? Infinity) || natural(a.name, b.name)),
    name: (rows) => [...rows].sort((a, b) => natural(a.name, b.name)),
  },
  defaultOrder: 'elevation',
  rows(c) {
    const all = c.allIds();
    if (!all) throw c.err('collection.needs-model', c.site(), { item: 'storey' });
    const by = new Map<string, StoreyRow>();
    for (const g of all) {
      const n = c.fact(g, 'storey');
      if (n === null || n === '') continue;
      const key = String(n);
      let row = by.get(key);
      if (!row) {
        const e = c.fact(g, 'storeyElevation');
        row = { name: key, elevation: typeof e === 'number' ? e : null, ids: [] };
        by.set(key, row);
      }
      row.ids.push(g);
    }
    return [...by.values()];
  },
  key: (r) => `core:storey:${r.name}`,
  elements: (r) => r.ids,
  label: (r) => r.name,
};

const sets: CollectionDef<SetRow> = {
  item: 'set',
  plural: 'sets',
  filter: 'criteria',
  fields: [
    { name: 'name', kind: 'text', describe: 'the name of the set', get: (r) => r.name },
    { name: 'count', kind: 'number', describe: 'how many elements it holds', get: (r) => r.ids.length },
  ],
  orders: { name: (rows) => [...rows].sort((a, b) => natural(a.name, b.name)) },
  defaultOrder: 'name',
  rows(c) {
    const names = c.options().setNames?.();
    if (!names) throw c.err('collection.needs-model', c.site(), { item: 'set' });
    return names.map((name) => ({ name, ids: c.ids({ k: 'set', name, ...c.site() }, 'listed') }));
  },
  key: (r) => `core:set:${r.name}`,
  elements: (r) => r.ids,
  label: (r) => r.name,
};
const elements: CollectionDef<string> = {
  item: 'element',
  plural: 'elements',
  filter: 'criteria',
  source: 'elements',
  anyField: true,
  fields: [],
  orders: {},
  defaultOrder: '',
  rows: () => [],
  key: (g) => `core:element:${g}`,
  elements: (g) => [g],
  label: (g) => g,
};

interface WithinNode {
  of: Elements;
  dist: Length;
}

const within: RelationDef = {
  words: ['within'],
  starts: (next) => next?.type === 'number',
  parse(p: ParseCtx): WithinNode {
    const dist = p.length();
    if (!p.cursor.eatWord('of')) throw p.fail('syntax.expected-word', { word: 'of', after: 'the distance' });
    return { dist, of: p.elementBase() };
  },
  resolve: (node, c) => withinResolve(node as WithinNode, c),
};

const near: RelationDef = {
  words: ['near'],
  starts: (next) => startsElement(next),
  parse(p: ParseCtx): WithinNode {
    const of = p.elementBase();
    if (!p.cursor.eatWord('within')) throw p.fail('syntax.expected-word', { word: 'within', after: '`near` and the elements' });
    return { of, dist: p.length() };
  },
  resolve: (node, c) => withinResolve(node as WithinNode, c),
};

type Box = [number, number, number, number, number, number];

/** Elements whose bounds lie within a distance of the bounds of any element of `of` (gap between the boxes; touching is 0). */
function withinResolve(node: WithinNode, c: CompileCtx): (gid: string) => boolean {
  const d = c.metres(node.dist);
  const anchors: Box[] = [];
  for (const g of c.ids(node.of, 'measured from')) {
    const b = c.bounds(g);
    if (b) anchors.push(b);
  }
  if (anchors.length === 0) return () => false;
  const lo = [Infinity, Infinity, Infinity];
  const hi = [-Infinity, -Infinity, -Infinity];
  for (const b of anchors) {
    for (let k = 0; k < 3; k++) {
      lo[k] = Math.min(lo[k]!, b[k]!);
      hi[k] = Math.max(hi[k]!, b[k + 3]!);
    }
  }
  const gap = (a: Box, b: Box): number => {
    let s = 0;
    for (let k = 0; k < 3; k++) {
      const g = Math.max(0, b[k]! - a[k + 3]!, a[k]! - b[k + 3]!);
      s += g * g;
    }
    return Math.sqrt(s);
  };
  return (gid) => {
    const b = c.bounds(gid);
    if (!b) return false;
    for (let k = 0; k < 3; k++) if (b[k]! > hi[k]! + d || b[k + 3]! < lo[k]! - d) return false;
    for (const a of anchors) if (gap(a, b) <= d + 1e-9) return true;
    return false;
  };
}

export const CORE_EXTENSION: ScriptExtension = {
  ns: 'core',
  hidden: true,
  implicit: true,
  title: 'Core',
  summary: 'The collections elements, sets and storeys, and the relation within N m of.',
  collections: [elements as CollectionDef<unknown>, sets as CollectionDef<unknown>, storeys as CollectionDef<unknown>],
  relations: [within, near],
  diagnostics: {},
  help: [],
  grammar: { ebnf: '', keywords: ['within', 'near', 'of', 'except'] },
};
