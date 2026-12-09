// The rows of the Classification tab's table for the selected elements: what the model itself says (IFC class, predefined type, material,
// classification references from the file) and the facets (XR_). One row shape for both groups, so the panel lays them out in the same
// columns. For several elements a row shows the common value, or "mixed". Pure, no DOM.

import { FACET_IDS } from './facets/defs';
import type { FacetId, FacetResult, FacetSet, FacetSource } from './facets/defs';

export type RowGroup = 'model' | 'facets';

export interface TableRow {
  group: RowGroup;
  /** `ifc-class`, `predefined`, `object-type`, `material`, `ref`, or the facet id. */
  key: string;
  name: string;
  code: string;
  label: string;
  /** Confidence and where the value comes from: `85% rule`, `model` (the file), `mixed`. */
  source: string;
  /** More text for the tooltip. */
  title: string;
  mixed: boolean;
  /** Facet rows only: the value needs review. */
  review: boolean;
  /** Facet rows only: every selected element has a manual value. */
  manual: boolean;
}

export interface TableElement {
  ifcClass: string;
  name?: string;
  props?: Record<string, string | number | boolean>;
  material?: string;
  refs: ReadonlyArray<{ system: string; code: string; name: string }>;
  facets: FacetSet;
}

export const GROUP_TITLE: Record<RowGroup, string> = { model: 'From the model', facets: 'Facets (XR_)' };

/** How a facet source reads to a person. */
export function sourceLabel(src: FacetSource): string {
  switch (src) {
    case 'rule': return 'rule';
    case 'model': case 'batch-learned': return 'AI';
    case 'geometry': return 'geometry';
    case 'ifc': return 'file';
    case 'manual': return 'by hand';
    case 'human': return 'reviewed';
    default: return src;
  }
}

export const facetSourceText = (r: FacetResult): string => `${Math.round(r.confidence * 100)}% ${sourceLabel(r.source)}`;

const blank = (): Omit<TableRow, 'group' | 'key' | 'name'> => ({ code: '', label: '', source: '', title: '', mixed: false, review: false, manual: false });

/** The common text of a list, or null when they differ. */
const same = (xs: readonly string[]): string | null => (xs.length > 0 && xs.every((x) => x === xs[0]) ? xs[0]! : null);

function modelRow(key: string, name: string, values: readonly string[], n: number): TableRow | null {
  if (values.every((v) => v === '')) return null;
  const c = same(values);
  return { group: 'model', key, name, ...blank(), code: c ?? 'mixed', source: 'file', title: c ?? `${new Set(values).size} different values in ${n} elements`, mixed: c === null };
}

export function buildRows(els: readonly TableElement[]): TableRow[] {
  const rows: TableRow[] = [];
  if (els.length === 0) return rows;
  const n = els.length;
  const p = (e: TableElement, k: string): string => { const v = e.props?.[k]; return v === undefined || v === '' ? '' : String(v); };
  const push = (r: TableRow | null): void => { if (r) rows.push(r); };
  push(modelRow('ifc-class', 'IFC class', els.map((e) => e.ifcClass), n));
  push(modelRow('predefined', 'Predefined type', els.map((e) => p(e, 'Attr.PredefinedType')), n));
  push(modelRow('object-type', 'Object type', els.map((e) => p(e, 'Attr.ObjectType')), n));
  push(modelRow('material', 'File material', els.map((e) => e.material ?? ''), n));
  // classification references: the ones every element has, then one row for what differs
  const keyOf = (r: { system: string; code: string }): string => `${r.system}\u0001${r.code}`;
  const first = els[0]!.refs;
  const common = first.filter((r, i) => first.findIndex((x) => keyOf(x) === keyOf(r)) === i && els.every((e) => e.refs.some((x) => keyOf(x) === keyOf(r))));
  for (const r of common) rows.push({ group: 'model', key: 'ref', name: r.system || 'Classification', ...blank(), code: r.code, label: r.name, source: 'file', title: `${r.system} ${r.code}${r.name ? `: ${r.name}` : ''}` });
  const all = new Set(els.flatMap((e) => e.refs.map(keyOf)));
  if (all.size > common.length) rows.push({ group: 'model', key: 'ref', name: 'Classification', ...blank(), code: 'mixed', label: `${all.size - common.length} more on some`, source: 'file', title: 'Some selected elements have classification references that others lack', mixed: true });
  for (const f of FACET_IDS) rows.push(facetRow(f, els.map((e) => e.facets[f])));
  return rows;
}

/** One facet row for the facet results of the selected elements (undefined: no result). */
export function facetRow(f: FacetId, rs: ReadonlyArray<FacetResult | undefined>): TableRow {
  const codes = rs.map((r) => r?.code ?? '');
  const c = same(codes);
  const base = { group: 'facets' as const, key: f, name: f };
  if (c === '') return { ...base, ...blank(), code: '(none)', title: 'No value yet' };
  const manual = rs.every((r) => r?.source === 'manual');
  if (c === null) return { ...base, ...blank(), code: 'mixed', label: `${new Set(codes).size} values`, source: 'mixed', title: [...new Set(codes.map((x) => x || '(none)'))].join(', '), mixed: true, review: rs.some((r) => r?.needsReview), manual };
  const r = rs[0]!;
  const srcs = same(rs.map((x) => (x ? facetSourceText(x) : '')));
  return {
    ...base, ...blank(), code: c, label: r.label,
    source: srcs ?? 'mixed',
    title: `${c} ${r.label}\n${srcs ?? 'sources differ'}${r.model ? `, ${r.model}` : ''}${r.rationale ? `\n${r.rationale}` : ''}`,
    review: rs.some((x) => x?.needsReview), manual,
  };
}
