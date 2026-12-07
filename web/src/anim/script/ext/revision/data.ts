// The data of the revision extension: what changed between the earlier model and the open one, as rows and per element.
// Pure over two snapshots and their diff; the snapshots themselves are not kept.

import type { Category, ModelSnapshot, RevisionDiff } from '../../../../revision/types';

export interface ChangeRow {
  key: string;
  category: Category;
  /** The kinds of change, comma separated (`geometry, placement`). */
  flags: string;
  /** Metres; null when the element did not move or the geometry was not compared. */
  move: number | null;
  class: string;
  name: string;
  storey: string;
  /** The GlobalId in the open model; for a deleted element the one of the earlier model. */
  element: string;
}

export interface RevisionData {
  /** What this run could do: `ok`, or why not (`no-earlier`, `not-found`). */
  state: 'ok' | 'no-earlier' | 'not-found';
  /** The name the script gave, and the stored names (for the not-found message). */
  earlier: string;
  stored: string[];
  rows: ChangeRow[];
  /** By GlobalId of the open model: the entry of every element that is not unchanged. */
  byHead: Map<string, ChangeRow>;
  /** Every GlobalId of the open model (so `revision.category` of an untouched element is `unchanged`, of a stranger empty). */
  headIds: Set<string>;
  deleted: string[];
  counts: RevisionDiff['counts'];
  /** Were the shapes compared (the viewer), or only attributes. */
  geometry: boolean;
}

const ORDER: Category[] = ['new', 'changed', 'rematched', 'deleted', 'unchanged'];

export function emptyData(state: 'no-earlier' | 'not-found', earlier: string, stored: string[]): RevisionData {
  return { state, earlier, stored, rows: [], byHead: new Map(), headIds: new Set(), deleted: [], counts: { new: 0, deleted: 0, changed: 0, rematched: 0, unchanged: 0 }, geometry: false };
}

export function dataFromDiff(base: ModelSnapshot, head: ModelSnapshot, diff: RevisionDiff, earlier: string, stored: string[]): RevisionData {
  const hi = new Map(head.globalId.map((g, i) => [g, i]));
  const bi = new Map(base.globalId.map((g, i) => [g, i]));
  const rows: ChangeRow[] = [];
  const byHead = new Map<string, ChangeRow>();
  const deleted: string[] = [];
  for (const e of diff.entries) {
    const isDel = e.category === 'deleted';
    const snap = isDel ? base : head;
    const g = isDel ? e.base! : e.head!;
    const i = (isDel ? bi : hi).get(g);
    const row: ChangeRow = {
      key: e.key, category: e.category, flags: e.flags.join(', '), move: e.move !== undefined ? Math.round(e.move * 1000) / 1000 : null,
      class: i === undefined ? '' : snap.ifcClass[i] ?? '', name: i === undefined ? '' : snap.name[i] ?? '', storey: i === undefined ? '' : snap.storey[i]?.name ?? '', element: g,
    };
    rows.push(row);
    if (isDel) deleted.push(g);
    else byHead.set(g, row);
  }
  rows.sort((a, b) => ORDER.indexOf(a.category) - ORDER.indexOf(b.category));
  return { state: 'ok', earlier, stored, rows, byHead, headIds: new Set(head.globalId), deleted, counts: diff.counts, geometry: head.sig.some((v) => v !== 0) };
}
