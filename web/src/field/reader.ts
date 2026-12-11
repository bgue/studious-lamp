// What a person reads first in the issue card (docs/design/field-page-reading-first.md): title, two lines of facts, the description. These are the
// pure parts; shell.ts reads the groups out of the properties block the page script builds and shows the result. Text only, never markup.

/** A group of the properties block: its summary, its rows (dt, dd), or its paragraph. */
export interface PropGroup {
  title: string;
  rows: Array<[string, string]>;
  text: string;
}

export interface Reading {
  type: string;
  status: string;
  priority: string;
  due: string;
  desc: string;
  level: string;
  /** The place (the "Area" row of the Place group). */
  place: string;
  /** From the "Assigned to" row, which exists only when the export opted in to names. */
  assignee: string;
}

const clean = (s: string | null | undefined): string => (s ?? '').trim();

export function readGroups(groups: PropGroup[]): Reading {
  const r: Reading = { type: '', status: '', priority: '', due: '', desc: '', level: '', place: '', assignee: '' };
  const row = (g: PropGroup, k: string): string => clean(g.rows.find((x) => x[0] === k)?.[1]);
  for (const g of groups) {
    if (g.title === 'Description') r.desc = clean(g.text);
    else if (g.title === 'Issue') { r.type = row(g, 'Type'); r.status = row(g, 'Status'); r.priority = row(g, 'Priority'); }
    else if (g.title === 'Dates') r.due = row(g, 'Due');
    else if (g.title === 'Place') { r.level = row(g, 'Level'); r.place = row(g, 'Area'); }
    else if (g.title === 'People') r.assignee = row(g, 'Assigned to');
  }
  return r;
}

/** "Punch · Open · High · due 2026-03-04": whatever exists, in that order. `fallback` (the table row) fills type and status when the block lacks them. */
export function metaLine(r: Pick<Reading, 'type' | 'status' | 'priority' | 'due'>, fallback = ''): string {
  const parts = [r.type, r.status, r.priority].filter((x) => x);
  const line = parts.length ? parts.join(' · ') : fallback;
  const out = [line, r.due ? `due ${r.due}` : ''].filter((x) => x);
  return out.join(' · ');
}

/** The two lines of facts under the title: type, status, priority, due; then level, place, assignee. A line without a fact is empty. */
export function factsLines(r: Pick<Reading, 'type' | 'status' | 'priority' | 'due' | 'level' | 'place' | 'assignee'>, fallback = ''): [string, string] {
  return [metaLine(r, fallback), [r.level, r.place, r.assignee].filter((x) => x).join(' · ')];
}

export type CardState = 'card' | 'strip' | 'full';

/** The card after a tap on the grip: card and strip toggle, a full card goes back to the card. */
export function gripTap(s: CardState): CardState {
  return s === 'card' ? 'strip' : 'card';
}

/** The card after a drag on the grip by `dy` pixels (negative: up): up opens, down closes, a short drag does nothing (null). */
export function gripDrag(s: CardState, dy: number, min = 24): CardState | null {
  if (dy <= -min) return s === 'strip' ? 'card' : 'full';
  if (dy >= min) return s === 'full' ? 'card' : 'strip';
  return null;
}

/** Did the pointer move far enough from where it went down to be a pan or a zoom (so the plan stops refitting by itself)? */
export function movedFar(x0: number, y0: number, x1: number, y1: number, min = 8): boolean {
  return Math.hypot(x1 - x0, y1 - y0) >= min;
}
