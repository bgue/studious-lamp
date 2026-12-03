// Field issues: the location of an issue in the partition schemes (docs/design/partitions.md sections 4.8 and 6). Pure, no DOM.
// `IssueField.level` stays the authority for the storey; `IssueField.location` holds the other entries. An issue is located by its
// anchor element first, then its pin position, then its tag text. Entries with `how: 'manual'` or `'import'` are never recomputed;
// the others are refreshed when the set hash differs from the one they were computed with.

import { issuePath, locationEntriesForIssue } from '../partition/path';
import type { AssignHow, IssueLocation, LocateQuery, LocationEntry, LocationPath, SchemeKind } from '../partition/types';
import type { FieldTopic, IssueField } from './fieldTypes';

/** What the issue code needs of the partitions: the hash of the set and the path of a query. */
export interface IssueLocator {
  hash: string;
  path(q: LocateQuery): LocationPath;
  /** The current name of a cell (a rename keeps the hash), or undefined for an unknown cell. */
  nameOf?(scheme: string, key: string): string | undefined;
}

const KINDS: readonly SchemeKind[] = ['facility', 'storey', 'facilityPart', 'space', 'zone', 'system', 'tagPrefix', 'gridBay', 'chainage', 'elevationBand', 'xyCluster'];
const HOWS: readonly AssignHow[] = ['file', 'tag', 'geometry', 'point', 'import', 'manual'];
const MAX_ENTRIES = 3;
const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const text = (v: unknown, max: number): string | undefined => (typeof v === 'string' && v.trim() !== '' ? v.trim().slice(0, max) : undefined);

/** A stored location, cleaned; undefined when nothing usable is left. */
export function cleanLocation(v: unknown): IssueLocation | undefined {
  if (!isObj(v) || !Array.isArray(v['entries'])) return undefined;
  const entries: LocationEntry[] = [];
  for (const e of v['entries'].slice(0, 4 * MAX_ENTRIES)) {
    if (entries.length >= MAX_ENTRIES) break;
    if (!isObj(e)) continue;
    const scheme = text(e['scheme'], 80);
    const name = text(e['name'], 200);
    const kind = KINDS.find((k) => k === e['kind']);
    const how = HOWS.find((h) => h === e['how']);
    if (!scheme || !name || !kind || !how) continue;
    const key = text(e['key'], 200);
    entries.push({ scheme, kind, name, how, ...(key !== undefined ? { key } : {}) });
  }
  if (!entries.length) return undefined;
  const hash = text(v['hash'], 80);
  return { entries, ...(hash !== undefined ? { hash } : {}) };
}

const frozen = (e: LocationEntry): boolean => e.how === 'manual' || e.how === 'import';

/** The query of an issue: anchor element, pin position (IFC frame) and tag text. */
export function queryOfTopic(t: FieldTopic): LocateQuery {
  const q: LocateQuery = {};
  const g = t.pin?.elementGuid?.replace(/~\d+$/, '');
  if (g) q.globalId = g;
  const p = t.pin?.position;
  if (p) q.point = [p[0], p[1], p[2]];
  const tag = t.field?.anchor?.tag;
  if (tag) q.tag = tag;
  return q;
}

/** The location of one issue, or undefined when the partitions give no entry outside the storey. */
export function locationOfTopic(t: FieldTopic, loc: IssueLocator): IssueLocation | undefined {
  const entries = locationEntriesForIssue(loc.path(queryOfTopic(t)));
  return entries.length ? { entries, hash: loc.hash } : undefined;
}

/** The location the issue should have now: frozen entries kept, the rest recomputed. Returns the current one when nothing changes. */
export function refreshedLocation(t: FieldTopic, loc: IssueLocator): IssueLocation | undefined {
  const cur = t.field?.location;
  if (cur && cur.hash === loc.hash) {
    if (!loc.nameOf) return cur;
    let renamed = false;
    const entries = cur.entries.map((e) => {
      const n = e.key !== undefined ? loc.nameOf!(e.scheme, e.key) : undefined;
      if (n === undefined || n === e.name) return e;
      renamed = true;
      return { ...e, name: n };
    });
    return renamed ? { ...cur, entries } : cur;
  }
  const fresh = locationOfTopic(t, loc);
  if (!cur) return fresh;
  const keep = cur.entries.filter(frozen);
  if (!keep.length) return fresh;
  const kinds = new Set(keep.map((e) => e.kind));
  const rest = (fresh?.entries ?? []).filter((e) => !kinds.has(e.kind));
  const order = ['unit', 'part', 'cell'];
  const roleOf = (e: LocationEntry): number => order.indexOf(e.kind === 'tagPrefix' || e.kind === 'xyCluster' || e.kind === 'facility' ? 'unit' : e.kind === 'space' || e.kind === 'gridBay' || e.kind === 'chainage' ? 'cell' : 'part');
  const entries = [...keep, ...rest].sort((a, b) => roleOf(a) - roleOf(b)).slice(0, MAX_ENTRIES);
  return { entries, hash: loc.hash };
}

const sameEntries = (a: IssueLocation | undefined, b: IssueLocation | undefined): boolean =>
  a === b || (!!a && !!b && a.hash === b.hash && JSON.stringify(a.entries) === JSON.stringify(b.entries));

/** Set or refresh `field.location` of these topics in place (a topic without a field block gets one only when a location is found). Returns those changed. */
export function applyLocations(topics: readonly FieldTopic[], loc: IssueLocator): FieldTopic[] {
  const changed: FieldTopic[] = [];
  for (const t of topics) {
    const next = refreshedLocation(t, loc);
    if (sameEntries(t.field?.location, next)) continue;
    if (!next) {
      if (t.field?.location) { const f: IssueField = { ...t.field }; delete f.location; t.field = f; changed.push(t); }
      continue;
    }
    t.field = { ...(t.field ?? {}), location: next };
    changed.push(t);
  }
  return changed;
}

/** The displayed path of an issue: level and location in role order. */
export const topicPath = (t: Pick<FieldTopic, 'field'>): LocationPath => issuePath(t.field?.level?.name, t.field?.location);
