// What a person reads first in the issue sheet (docs/design/field-export-review.md): title, one meta line, the description. These are the pure
// parts; shell.ts reads the groups out of the properties block the page script builds and shows the result. Text only, never markup.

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
}

const clean = (s: string | null | undefined): string => (s ?? '').trim();

export function readGroups(groups: PropGroup[]): Reading {
  const r: Reading = { type: '', status: '', priority: '', due: '', desc: '' };
  const row = (g: PropGroup, k: string): string => clean(g.rows.find((x) => x[0] === k)?.[1]);
  for (const g of groups) {
    if (g.title === 'Description') r.desc = clean(g.text);
    else if (g.title === 'Issue') { r.type = row(g, 'Type'); r.status = row(g, 'Status'); r.priority = row(g, 'Priority'); }
    else if (g.title === 'Dates') r.due = row(g, 'Due');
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

/** The labels of the More / Less control and the next state it opens. */
export function moreControl(state: 'peek' | 'half' | 'full'): { label: string; next: 'peek' | 'half' | 'full' } {
  if (state === 'peek') return { label: 'More ▲', next: 'half' };
  if (state === 'half') return { label: 'More ▲', next: 'full' };
  return { label: 'Less ▼', next: 'peek' };
}
