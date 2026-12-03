// Field issues: the data block of a topic, templates, and the label mirror. Pure. Design: docs/design/field-issues.md section 2.
//
// Privacy: a property is private when its template definition says `private: true`, or its kind is `person` and `private` is not
// set to false. Private values never become labels (`mirrorLabels` skips them) and leave the viewer in a side file only through
// `exportField(field, templates, true)`.

import { issuePath, locationLabel } from '../partition/path';
import { cleanLocation } from './fieldLocation';
import type { FieldPropDef, FieldTemplate, FieldValue, IssueAnchor, IssueField, IssueLevel, IssuePsets, LevelSource, PlacedHow, SeedIssueType, TagTier } from './fieldTypes';

export const SEED_TYPES: readonly SeedIssueType[] = ['RFI', 'Punch', 'Inspection', 'Work order'];

/** The built-in template (design section 5). */
export const BUILTIN_TEMPLATES: readonly FieldTemplate[] = [
  {
    name: 'Field',
    props: [
      { name: 'Specialty', kind: 'choice', label: true, fromElement: 'XR_Trade.Code' },
      { name: 'Area', kind: 'choice', label: true },
      { name: 'Crew', kind: 'text' },
      { name: 'Due', kind: 'date' },
      { name: 'Reference', kind: 'text' },
    ],
  },
];

export const LEVEL_LABEL = 'Level';
const MAX_TEXT = 2000;
const MAX_NAME = 80;
const MAX_PROPS = 200;
const MAX_CANDIDATES = 8;

/** Set and property names: non-empty, no dot, no quote, no control character, at most 80 characters. */
export function validName(s: unknown): s is string {
  return typeof s === 'string' && s.trim() !== '' && s.length <= MAX_NAME && !/[.'"`\u0000-\u001f]/.test(s);
}

/** The field block of a topic; an empty object (not stored anywhere) when it has none. */
export function fieldOf(t: { field?: IssueField }): IssueField {
  return t.field ?? {};
}

/** A value of the block: the property, or undefined. */
export function propOf(f: IssueField | undefined, set: string, prop: string): FieldValue | undefined {
  return f?.psets?.[set]?.[prop];
}

/** A copy of the block with one property set (`null` removes it; an emptied set is dropped). Invalid names return the block unchanged. */
export function setProp(f: IssueField | undefined, set: string, prop: string, value: FieldValue | null): IssueField {
  const base: IssueField = f ? cloneField(f) : {};
  if (!validName(set) || !validName(prop)) return base;
  if (value === null) {
    const s = base.psets?.[set];
    if (s) {
      delete s[prop];
      if (!Object.keys(s).length) delete base.psets![set];
      if (!Object.keys(base.psets!).length) delete base.psets;
    }
    return base;
  }
  const v = cleanValue(value);
  if (v === undefined) return base;
  const psets: IssuePsets = base.psets ?? {};
  (psets[set] ??= {})[prop] = v;
  base.psets = psets;
  return base;
}

export function cloneField(f: IssueField): IssueField {
  const out: IssueField = {};
  if (f.level) out.level = { ...f.level };
  if (f.psets) {
    out.psets = {};
    for (const [s, p] of Object.entries(f.psets)) out.psets[s] = { ...p };
  }
  if (f.source !== undefined) out.source = f.source;
  if (f.externalId !== undefined) out.externalId = f.externalId;
  if (f.anchor) out.anchor = { ...f.anchor, ...(f.anchor.candidates ? { candidates: [...f.anchor.candidates] } : {}) };
  if (f.location) out.location = { entries: f.location.entries.map((e) => ({ ...e })), ...(f.location.hash !== undefined ? { hash: f.location.hash } : {}) };
  return out;
}

function cleanValue(v: unknown): FieldValue | undefined {
  if (typeof v === 'string') return v.slice(0, MAX_TEXT);
  if (typeof v === 'number') return Number.isFinite(v) ? v : undefined;
  if (typeof v === 'boolean') return v;
  return undefined;
}

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const text = (v: unknown, max = 200): string | undefined => (typeof v === 'string' && v.trim() !== '' ? v.trim().slice(0, max) : undefined);
const LEVEL_SOURCES: readonly LevelSource[] = ['element', 'z', 'import', 'manual'];
const HOWS: readonly PlacedHow[] = ['tag', 'tag+xyz', 'xyz', 'latlon', 'manual', 'none'];
const TIERS: readonly TagTier[] = ['exact', 'loose', 'zeros', 'token'];

/** A stored or imported field block, cleaned: unknown keys dropped, bad parts dropped. Returns undefined when nothing usable is left. */
export function cleanField(v: unknown): IssueField | undefined {
  if (!isObj(v)) return undefined;
  const out: IssueField = {};
  const lv = v['level'];
  if (isObj(lv)) {
    const name = text(lv['name']);
    if (name) {
      const src = LEVEL_SOURCES.find((s) => s === lv['source']) ?? 'import';
      const level: IssueLevel = { name, source: src };
      const g = text(lv['storeyGuid'], 40);
      if (g) level.storeyGuid = g;
      if (typeof lv['elevation'] === 'number' && Number.isFinite(lv['elevation'])) level.elevation = lv['elevation'];
      out.level = level;
    }
  }
  const ps = v['psets'];
  if (isObj(ps)) {
    const psets: IssuePsets = {};
    let n = 0;
    for (const [s, props] of Object.entries(ps)) {
      if (!validName(s) || !isObj(props)) continue;
      for (const [p, val] of Object.entries(props)) {
        if (!validName(p) || n >= MAX_PROPS) continue;
        const c = cleanValue(val);
        if (c === undefined) continue;
        (psets[s] ??= {})[p] = c;
        n++;
      }
    }
    if (Object.keys(psets).length) out.psets = psets;
  }
  const source = text(v['source']);
  if (source) out.source = source;
  const ext = text(v['externalId']);
  if (ext) out.externalId = ext;
  const an = v['anchor'];
  if (isObj(an)) {
    const how = HOWS.find((h) => h === an['how']);
    if (how) {
      const a: IssueAnchor = { how };
      const tag = text(an['tag']);
      if (tag) a.tag = tag;
      const prop = text(an['property']);
      if (prop) a.property = prop;
      const tier = TIERS.find((t) => t === an['tier']);
      if (tier) a.tier = tier;
      if (Array.isArray(an['candidates'])) {
        const c = an['candidates'].filter((x): x is string => typeof x === 'string' && x !== '').slice(0, MAX_CANDIDATES);
        if (c.length) a.candidates = c;
      }
      out.anchor = a;
    }
  }
  const loc = cleanLocation(v['location']);
  if (loc) out.location = loc;
  return Object.keys(out).length ? out : undefined;
}

// ---------------------------------------------------------------- privacy

export function findDef(templates: readonly FieldTemplate[], set: string, prop: string): FieldPropDef | undefined {
  return templates.find((t) => t.name === set)?.props.find((p) => p.name === prop);
}

/** Private by definition (`private: true`) or by kind (`person`, unless `private: false`). Unknown properties are not private. */
export function isPrivateDef(d: FieldPropDef | undefined): boolean {
  return !!d && (d.private === true || (d.kind === 'person' && d.private !== false));
}
export function isPrivateProp(templates: readonly FieldTemplate[], set: string, prop: string): boolean {
  return isPrivateDef(findDef(templates, set, prop));
}

/** The block with private properties left out (always a copy; undefined when nothing is left). With `includePrivate` it is a plain copy. */
export function exportField(f: IssueField | undefined, templates: readonly FieldTemplate[], includePrivate = false): IssueField | undefined {
  if (!f) return undefined;
  const out = cloneField(f);
  if (!includePrivate && out.psets) {
    for (const s of Object.keys(out.psets)) {
      for (const p of Object.keys(out.psets[s]!)) if (isPrivateProp(templates, s, p)) delete out.psets[s]![p];
      if (!Object.keys(out.psets[s]!).length) delete out.psets[s];
    }
    if (!Object.keys(out.psets).length) delete out.psets;
  }
  return Object.keys(out).length ? out : undefined;
}

// ---------------------------------------------------------------- label mirror

const oneLine = (s: string): string => s.replace(/\s+/g, ' ').trim().slice(0, 200);

/**
 * Labels that copy the block for other BCF tools: `Level=<name>` and `<Prop>=<value>` for properties whose definition has
 * `label: true`. Private properties never appear. Computed on export, never stored on the topic.
 */
export function mirrorLabels(f: IssueField | undefined, templates: readonly FieldTemplate[]): string[] {
  const out: string[] = [];
  if (!f) return out;
  if (f.level?.name) out.push(`${LEVEL_LABEL}=${oneLine(f.level.name)}`);
  if (f.location?.entries.length) {
    const l = locationLabel(issuePath(f.level?.name, f.location));
    if (l) out.push(oneLine(l));
  }
  for (const [s, props] of Object.entries(f.psets ?? {})) {
    for (const [p, v] of Object.entries(props)) {
      const d = findDef(templates, s, p);
      if (!d?.label || isPrivateDef(d)) continue;
      const t = oneLine(String(v));
      if (t) out.push(`${p}=${t}`);
    }
  }
  return out;
}

function coerce(d: FieldPropDef, raw: string): FieldValue {
  if (d.kind === 'number') {
    const n = Number(raw);
    if (raw.trim() !== '' && Number.isFinite(n)) return n;
  }
  if (d.kind === 'boolean') {
    const l = raw.trim().toLowerCase();
    if (l === 'true' || l === 'yes') return true;
    if (l === 'false' || l === 'no') return false;
  }
  return raw;
}

/**
 * Read a block from labels (a file without the side file). `Level=<name>` and `<Prop>=<value>` with `<Prop>` a non-private property
 * of a known template are taken; every other label stays. Returns the block (undefined when no label matched) and the labels left.
 */
export function fieldFromLabels(labels: readonly string[], templates: readonly FieldTemplate[]): { field?: IssueField; rest: string[] } {
  const rest: string[] = [];
  let field: IssueField | undefined;
  for (const l of labels) {
    const eq = l.indexOf('=');
    if (eq <= 0) {
      rest.push(l);
      continue;
    }
    const key = l.slice(0, eq).trim();
    const val = l.slice(eq + 1).trim();
    if (!val) {
      rest.push(l);
      continue;
    }
    if (key === LEVEL_LABEL) {
      field = { ...(field ?? {}), level: { name: val.slice(0, 200), source: 'import' } };
      continue;
    }
    let hit: { set: string; def: FieldPropDef } | undefined;
    for (const t of templates) {
      const d = t.props.find((p) => p.name === key);
      if (d && !isPrivateDef(d)) {
        hit = { set: t.name, def: d };
        break;
      }
    }
    if (!hit) {
      rest.push(l);
      continue;
    }
    field = setProp(field, hit.set, key, coerce(hit.def, val));
  }
  return field ? { field, rest } : { rest };
}

/** True when the block holds nothing worth a side file entry. */
export function isEmptyField(f: IssueField | undefined): boolean {
  return !f || (!f.level && !f.psets && !f.source && !f.externalId && !f.anchor && !f.location);
}
