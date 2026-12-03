// Field issues: pin colours and the legend. Pure. Design section 7.
// The 8 most frequent values of the colouring column get the 8 colours of PALETTE, the rest "Other", missing "None" (grey).
// A guid absent from `colours` is hidden (filtered out, or its legend entry is hidden).

import { issueTable } from './issueTable';
import type { ColourBy, FieldTopic, LegendEntry, PinStyle } from './fieldTypes';
import type { SceneModel } from '../types';

/** Eight colours distinguishable in both themes (Okabe-Ito order, without black). */
export const PALETTE: readonly string[] = ['#0072B2', '#E69F00', '#009E73', '#D55E00', '#CC79A7', '#56B4E9', '#F0E442', '#8C564B'];
export const OTHER_COLOUR = '#7F7F7F';
export const NONE_COLOUR = '#B0B0B0';
export const OTHER_LABEL = 'Other';
export const NONE_LABEL = 'None';

/** The name of a colouring for the legend title: `Field.Area` reads `Area`; the full key only when `all` holds another set with the same property. */
export function colourLabel(by: ColourBy, all: readonly string[] = []): string {
  const col = typeof by === 'string' ? by : by.column;
  const dot = col.indexOf('.');
  if (dot < 0) return col === '' ? col : col[0]!.toUpperCase() + col.slice(1);
  const prop = col.slice(dot + 1);
  return all.filter((c) => c.endsWith(`.${prop}`)).length > 1 ? col : prop;
}

/**
 * Colours for `topics` (the issues in scope; pass the filtered ones to hide the rest). `hidden` holds legend labels whose pins and rows
 * are hidden. Counts are of the topics given. Ties in frequency are broken by label order, so colours stay stable between calls.
 */
export function pinStyle(topics: readonly FieldTopic[], by: ColourBy, hidden: ReadonlySet<string> = new Set(), model: SceneModel | null = null): PinStyle {
  const column = by === 'type' || by === 'status' || by === 'level' ? by : by.column;
  const table = issueTable(topics, model);
  const acc = table.accessor(column);
  const label = (r: number): string => {
    const v = acc ? acc(r) : null;
    return v === null ? NONE_LABEL : String(v);
  };
  const counts = new Map<string, number>();
  for (let r = 0; r < topics.length; r++) {
    const l = label(r);
    counts.set(l, (counts.get(l) ?? 0) + 1);
  }
  const ranked = [...counts.entries()].filter(([l]) => l !== NONE_LABEL).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], undefined, { numeric: true }));
  const colourOf = new Map<string, string>();
  ranked.slice(0, PALETTE.length).forEach(([l], i) => colourOf.set(l, PALETTE[i]!));
  const legend: LegendEntry[] = ranked.slice(0, PALETTE.length).map(([l, n]) => ({ label: l, colour: colourOf.get(l)!, count: n, hidden: hidden.has(l) }));
  const rest = ranked.slice(PALETTE.length).reduce((s, [, n]) => s + n, 0);
  if (rest) legend.push({ label: OTHER_LABEL, colour: OTHER_COLOUR, count: rest, hidden: hidden.has(OTHER_LABEL) });
  const none = counts.get(NONE_LABEL) ?? 0;
  if (none) legend.push({ label: NONE_LABEL, colour: NONE_COLOUR, count: none, hidden: hidden.has(NONE_LABEL) });
  const colours = new Map<string, string>();
  for (let r = 0; r < topics.length; r++) {
    const l = label(r);
    const entry = colourOf.has(l) ? l : l === NONE_LABEL ? NONE_LABEL : OTHER_LABEL;
    if (hidden.has(entry)) continue;
    colours.set(topics[r]!.guid, colourOf.get(l) ?? (entry === NONE_LABEL ? NONE_COLOUR : OTHER_COLOUR));
  }
  return { colours, legend };
}
