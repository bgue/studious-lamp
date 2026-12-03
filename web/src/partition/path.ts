// Location path text (design section 1 and 3). Pure, no DOM.
// A path holds at most one entry per role, in the order unit, part, cell; facet schemes (zone, system) never appear.

import { ROLE_OF_KIND } from './types';
import type { IssueLocation, LocationEntry, LocationPath, SchemeRole } from './types';

export const PATH_SEPARATOR = ' › ';
const ORDER: SchemeRole[] = ['unit', 'part', 'cell'];

/** Role order, one entry per role (the first wins), facets dropped. */
export function orderEntries(entries: readonly LocationEntry[]): LocationEntry[] {
  const out: LocationEntry[] = [];
  for (const role of ORDER) {
    const e = entries.find((x) => ROLE_OF_KIND[x.kind] === role);
    if (e) out.push(e);
  }
  return out;
}

export const pathText = (entries: readonly LocationEntry[]): string => entries.map((e) => e.name).join(PATH_SEPARATOR);

export function buildPath(entries: readonly LocationEntry[]): LocationPath {
  const e = orderEntries(entries);
  return { entries: e, text: pathText(e) };
}

/**
 * The displayed path of an issue: `IssueField.level` (the authority for the storey, shown as the part entry) put together with
 * `IssueField.location`. A level replaces a part entry of the location; with no level, the location's part stays.
 */
export function issuePath(level: string | undefined, location: IssueLocation | undefined): LocationPath {
  const entries = [...(location?.entries ?? [])];
  const lv = level?.trim();
  if (lv) {
    const at = entries.findIndex((x) => ROLE_OF_KIND[x.kind] === 'part');
    const levelEntry: LocationEntry = { scheme: 'storey', kind: 'storey', name: lv, how: 'file' };
    if (at >= 0) entries[at] = levelEntry; else entries.push(levelEntry);
  }
  return buildPath(entries);
}

/** `Location=<path text>`, the mirror label of an export, or null for an empty path. */
export const locationLabel = (p: LocationPath): string | null => (p.text ? `Location=${p.text}` : null);

/** Entries of every role but the part when the part is the issue's level: what goes to `IssueField.location`. */
export function locationEntriesForIssue(path: LocationPath, keepStorey = false): LocationEntry[] {
  return path.entries.filter((e) => keepStorey || e.kind !== 'storey');
}
