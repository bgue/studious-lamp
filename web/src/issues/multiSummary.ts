// The Properties tab while several issues are selected (the picked set: Shift-drag on the plan, the checkbox column, Ctrl-click): a
// compact summary instead of one issue's details. The count, then for status, priority, type and assignee the one value they share,
// or "mixed" with the values and how many issues have each, and a control to set a value on all of them (issue.bulkUpdate).

import { el } from '../ui/dom';
import type { BcfTopic } from '../bcf/model';
import { typeLabel, typeOptions } from './typeWords';

export type SummaryKey = 'status' | 'priority' | 'type' | 'assignee';

export interface SummaryRow {
  key: SummaryKey;
  label: string;
  /** The value all issues share, or null when they differ. */
  common: string | null;
  /** Each value with the number of issues that have it, most first. An empty value reads "none". */
  values: Array<{ value: string; count: number }>;
}

const FIELDS: ReadonlyArray<{ key: SummaryKey; label: string; of(t: BcfTopic): string }> = [
  { key: 'status', label: 'Status', of: (t) => t.topicStatus ?? '' },
  { key: 'priority', label: 'Priority', of: (t) => t.priority ?? '' },
  { key: 'type', label: 'Type', of: (t) => typeLabel(t.topicType ?? '') },
  { key: 'assignee', label: 'Assignee', of: (t) => t.assignedTo ?? '' },
];

/** The rows of the summary: what the issues share, or that they differ. */
export function summarize(topics: readonly BcfTopic[]): SummaryRow[] {
  return FIELDS.map((f) => {
    const counts = new Map<string, number>();
    for (const t of topics) { const v = f.of(t); counts.set(v, (counts.get(v) ?? 0) + 1); }
    const values = [...counts].map(([value, count]) => ({ value, count })).sort((a, b) => b.count - a.count || a.value.localeCompare(b.value));
    return { key: f.key, label: f.label, common: values.length === 1 ? values[0]!.value : null, values };
  });
}

/** `issue.bulkUpdate` field names of the summary rows. */
export const FIELD_NAME: Readonly<Record<SummaryKey, string>> = { status: 'status', priority: 'priority', type: 'type', assignee: 'assignee' };

export interface SummaryEnv {
  options(key: SummaryKey): string[];
  /** Set one field on all the issues. */
  set(key: SummaryKey, value: string): void;
  /** Leave the multi-selection. */
  clear(): void;
}

export function buildMultiSummary(topics: readonly BcfTopic[], env: SummaryEnv): HTMLElement[] {
  const out: HTMLElement[] = [];
  const head = el('div', 'is-head', { 'data-issues-multi': String(topics.length) });
  head.append(el('div', 'is-title', undefined, `${topics.length} issues selected`));
  const clear = el('button', 'is-hbtn', { type: 'button', 'data-act': 'multi-clear', title: 'Leave the selection of several issues' }, 'Clear');
  clear.addEventListener('click', () => env.clear());
  head.append(clear);
  out.push(head);
  for (const r of summarize(topics)) {
    const row = el('div', 'is-multi-row', { 'data-multi': r.key });
    const label = el('span', 'is-h', undefined, r.label);
    const shown = r.common !== null ? (r.common || 'none') : 'mixed';
    const val = el('span', r.common !== null ? 'is-multi-val' : 'is-multi-val mixed', { 'data-multi-value': '' }, shown);
    row.append(label, val);
    if (r.common === null) row.append(el('span', 'is-meta', { 'data-multi-detail': '' }, r.values.map((v) => `${v.value || 'none'} ${v.count}`).join(', ')));
    const opts = env.options(r.key);
    if (opts.length) {
      const sel = el('select', 'is-in', { 'aria-label': `Set the ${r.label.toLowerCase()} of the ${topics.length} selected issues`, 'data-act': `multi-set-${r.key}` }) as HTMLSelectElement;
      sel.append(el('option', undefined, { value: '' }, `Set ${r.label.toLowerCase()}…`));
      for (const [o, text] of r.key === 'type' ? typeOptions(opts) : opts.map((x) => [x, x] as const)) sel.append(el('option', undefined, { value: o }, text));
      sel.addEventListener('change', () => { if (sel.value) env.set(r.key, sel.value); });
      row.append(sel);
    }
    out.push(row);
  }
  return out;
}
