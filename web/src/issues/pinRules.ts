// Field issues: rules that hide or show pins by a query over the issue table (`issues.pinsHide`, `pinsShow`, `pinsOnly`). Pure.
// The rules apply in order to a start where every pin shows: `hide` takes the matches out, `show` puts them back (also those an earlier
// rule hid), `only` keeps the matches and hides the rest. Rules are queries, not guid lists, so a new or edited issue follows them.

import { applyFilter } from './fieldFilter';
import type { ColourBy, IssueTable } from './fieldTypes';

export type PinRuleOp = 'hide' | 'show' | 'only';
export interface PinRule {
  op: PinRuleOp;
  /** Query text of the issue table. */
  where: string;
}

/** The pins left showing by `rules`: one flag per row of the table, or null when there are no rules (all show). A rule whose query is wrong is skipped. */
export function pinMask(table: IssueTable, rules: readonly PinRule[]): Uint8Array | null {
  if (!rules.length) return null;
  const mask = new Uint8Array(table.size).fill(1);
  for (const r of rules) {
    const hit = applyFilter(table, r.where);
    if (hit.error) continue;
    if (r.op === 'only') {
      const keep = new Uint8Array(table.size);
      for (const i of hit.rows) keep[i] = 1;
      for (let i = 0; i < mask.length; i++) mask[i] = mask[i]! & keep[i]!;
    } else for (const i of hit.rows) mask[i] = r.op === 'show' ? 1 : 0;
  }
  return mask;
}

/** Rules as one plain line for the panel: `hide Type = 'RFI'`. */
export const ruleText = (r: PinRule): string => `${r.op} ${r.where}`;

const CORE = new Map<string, 'type' | 'status' | 'level'>([['type', 'type'], ['status', 'status'], ['level', 'level']]);

/**
 * The colouring named by `by`: `Type`, `Status`, `Level`, a property `Set.Prop` (or its bare name when one set has it), or a location
 * column (`unit`, `part`, `cell`, ...), ignoring case. Null when the issues have no such column.
 */
export function resolveColour(table: IssueTable, by: string): ColourBy | null {
  const l = by.trim().toLowerCase();
  if (!l) return null;
  const core = CORE.get(l);
  if (core) return core;
  const cols = table.columns();
  const exact = cols.find((c) => c.name.toLowerCase() === l);
  if (exact) return { column: exact.name };
  const short = cols.filter((c) => c.source === 'pset' && c.name.toLowerCase().endsWith(`.${l}`));
  if (short.length === 1) return { column: short[0]!.name };
  return table.accessor(by.trim()) && !short.length ? { column: by.trim() } : null;
}

/** The name of a colouring as the operator takes it (`Type`, `Field.Specialty`). */
export const colourName = (by: ColourBy): string => (typeof by === 'string' ? by[0]!.toUpperCase() + by.slice(1) : by.column);
