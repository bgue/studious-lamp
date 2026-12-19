// Field issues: the property sets of an issue as key : value tables. Pure; the DOM is in propsUi.ts.
// Every set of `IssueField.psets` is shown, not only the template's: a row per property with a typed value (text, number, boolean,
// date). A template set also lists the template's properties that have no value yet, so they can be filled in. An emptied set is not
// stored (`setProp` drops it), so the panel keeps the names of sets that are still empty (`pending`) in its own state.
//
// Privacy: a property is private when its template definition says so (`isPrivateProp`). A property without a template is public;
// making it private writes a definition into the template of its set (`withPrivate`), so the one existing rule keeps working.

import { cloneField, findDef, isPrivateProp, setProp, validName } from './fieldModel';
import type { FieldPropDef, FieldTemplate, FieldValue, IssueField, PropMeta } from './fieldTypes';

export type PropType = 'text' | 'number' | 'boolean' | 'date';
export const PROP_TYPES: readonly PropType[] = ['text', 'number', 'boolean', 'date'];

const DATE = /^\d{4}-\d{2}-\d{2}$/;

/** The type a value is edited as: the template's kind where it has one (choice and person read as text), else from the value itself. */
export function typeOf(value: FieldValue | undefined, def?: FieldPropDef): PropType {
  if (def) {
    if (def.kind === 'number' || def.kind === 'boolean' || def.kind === 'date') return def.kind;
    return 'text';
  }
  if (typeof value === 'number') return 'number';
  if (typeof value === 'boolean') return 'boolean';
  if (typeof value === 'string' && DATE.test(value)) return 'date';
  return 'text';
}

/** What typing `raw` as `type` gives: a value, `null` for an empty entry (no value), `undefined` when it does not read as that type. */
export function parseTyped(type: PropType, raw: string): FieldValue | null | undefined {
  const s = raw.trim();
  if (type === 'boolean') {
    const l = s.toLowerCase();
    if (l === '') return null;
    if (l === 'true' || l === 'yes' || l === '1') return true;
    if (l === 'false' || l === 'no' || l === '0') return false;
    return undefined;
  }
  if (s === '') return null;
  if (type === 'number') {
    const n = Number(s);
    return Number.isFinite(n) ? n : undefined;
  }
  if (type === 'date') return DATE.test(s) && !Number.isNaN(Date.parse(s)) ? s : undefined;
  return raw;
}

export interface PropRow {
  key: string;
  /** Undefined: a template property without a value. */
  value: FieldValue | undefined;
  type: PropType;
  private: boolean;
  /** The template definition, when there is one. */
  def?: FieldPropDef;
  /** What an import knows of it: unit, type (`url` shows a link), origin. */
  meta?: PropMeta;
}
export interface SetView {
  name: string;
  /** The set has a template: its properties are always listed. */
  template: boolean;
  rows: PropRow[];
}

/**
 * All sets of an issue as tables: the sets that hold values (in their stored order), the empty sets named in `pending`, and the first
 * template when the issue has no set of that name (so a new issue offers the template's fields). A template set lists its template
 * properties first, then the values it holds beyond the template.
 */
export function setViews(f: IssueField | undefined, templates: readonly FieldTemplate[], pending: readonly string[] = [], offer = true): SetView[] {
  const psets = f?.psets ?? {};
  const names = [...Object.keys(psets)];
  for (const p of pending) if (!names.includes(p)) names.push(p);
  const first = templates[0]?.name;
  if (offer && first && !names.includes(first)) names.push(first);
  return names.map((name) => {
    const tpl = templates.find((t) => t.name === name);
    const vals = psets[name] ?? {};
    const rows: PropRow[] = [];
    for (const d of tpl?.props ?? []) rows.push({ key: d.name, value: vals[d.name], type: typeOf(vals[d.name], d), private: isPrivateProp(templates, name, d.name), def: d, ...(f?.propMeta?.[name]?.[d.name] ? { meta: f.propMeta[name]![d.name]! } : {}) });
    for (const [key, value] of Object.entries(vals)) {
      if (tpl?.props.some((d) => d.name === key)) continue;
      const def = findDef(templates, name, key);
      rows.push({ key, value, type: typeOf(value, def), private: isPrivateProp(templates, name, key), ...(def ? { def } : {}), ...(f?.propMeta?.[name]?.[key] ? { meta: f.propMeta[name]![key]! } : {}) });
    }
    return { name, template: !!tpl, rows };
  });
}

export type EditResult = { ok: true; field: IssueField | undefined } | { ok: false; problem: string };

const bad = (problem: string): EditResult => ({ ok: false, problem });
const done = (f: IssueField): EditResult => ({ ok: true, field: Object.keys(f).length ? f : undefined });

/** Set, change or (value `null`) delete one property. */
export function editProp(f: IssueField | undefined, set: string, key: string, value: FieldValue | null): EditResult {
  if (!validName(set)) return bad('A set name needs 1 to 80 characters without a dot, quote or control character.');
  if (!validName(key)) return bad('A property name needs 1 to 80 characters without a dot, quote or control character.');
  return done(setProp(f, set, key, value));
}

/** Add a property: refuses a key the set already has (edit it instead) and a value that does not read as its type. */
export function addProp(f: IssueField | undefined, set: string, key: string, type: PropType, raw: string): EditResult {
  const k = key.trim();
  if (!validName(set.trim())) return bad('Name the set first (no dot or quote).');
  if (!validName(k)) return bad('A property name needs 1 to 80 characters without a dot, quote or control character.');
  if (f?.psets?.[set.trim()]?.[k] !== undefined) return bad(`${set.trim()} already has ${k}.`);
  const v = parseTyped(type, raw);
  if (v === undefined) return bad(`"${raw}" is not ${type === 'number' ? 'a number' : type === 'date' ? 'a date (YYYY-MM-DD)' : 'true or false'}.`);
  if (v === null) return bad('Give the property a value.');
  return done(setProp(f, set.trim(), k, v));
}

/** Remove a whole set from the issue (the template stays). */
export function deleteSet(f: IssueField | undefined, set: string): IssueField | undefined {
  if (!f?.psets?.[set]) return f;
  const out = cloneField(f);
  delete out.psets![set];
  if (!Object.keys(out.psets!).length) delete out.psets;
  return Object.keys(out).length ? out : undefined;
}

/**
 * Rename a set on one issue: its values move to `to`. Private flags travel with them: the definitions of the old set that are private
 * are copied into the template of `to` (created when missing), so a rename never makes a private value public.
 */
export function renameSet(f: IssueField | undefined, templates: readonly FieldTemplate[], from: string, to: string): { ok: true; field: IssueField | undefined; templates: FieldTemplate[] } | { ok: false; problem: string } {
  const name = to.trim();
  if (!validName(name)) return { ok: false, problem: 'A set name needs 1 to 80 characters without a dot, quote or control character.' };
  if (name === from) return { ok: true, field: f, templates: templates.map((t) => ({ ...t })) };
  if (f?.psets?.[name]) return { ok: false, problem: `This issue already has a set ${name}.` };
  const out = f ? cloneField(f) : {};
  const vals = out.psets?.[from];
  if (vals) {
    out.psets![name] = vals;
    delete out.psets![from];
  }
  const all = templates.map((t) => ({ ...t, props: t.props.map((p) => ({ ...p })) }));
  const src = all.find((t) => t.name === from);
  const flags = (src?.props ?? []).filter((p) => p.private === true || (p.kind === 'person' && p.private !== false));
  if (flags.length) {
    let dst = all.find((t) => t.name === name);
    if (!dst) all.push((dst = { name, props: [] }));
    for (const p of flags) {
      const have = dst.props.find((x) => x.name === p.name);
      if (have) have.private = true;
      else dst.props.push({ ...p, private: true });
    }
  }
  return { ok: true, field: Object.keys(out).length ? out : undefined, templates: all };
}

/** The templates with one property marked private (or not): the definition is made in the template of its set when there is none. */
export function withPrivate(templates: readonly FieldTemplate[], set: string, key: string, type: PropType, on: boolean): FieldTemplate[] {
  const all = templates.map((t) => ({ ...t, props: t.props.map((p) => ({ ...p })) }));
  let tpl = all.find((t) => t.name === set);
  if (!tpl) {
    if (!on) return all;
    all.push((tpl = { name: set, props: [] }));
  }
  let def = tpl.props.find((p) => p.name === key);
  if (!def) {
    if (!on) return all;
    tpl.props.push((def = { name: key, kind: type }));
  }
  if (on) def.private = true;
  else if (def.kind === 'person') def.private = false;
  else delete def.private;
  return all;
}

/** The set names of a template with a property of that name: for "+ Property set" from a template (its properties with a default are filled in). */
export function fromTemplate(f: IssueField | undefined, tpl: FieldTemplate): IssueField | undefined {
  let out = f;
  for (const d of tpl.props) {
    if (d.default === undefined) continue;
    if (out?.psets?.[tpl.name]?.[d.name] !== undefined) continue;
    out = setProp(out, tpl.name, d.name, d.default);
  }
  return out;
}

/** One property on many issues: the fields to store, by guid. Issues whose block would not change are left out. */
export function setOnMany(topics: ReadonlyArray<{ guid: string; field?: IssueField }>, set: string, key: string, value: FieldValue | null): Map<string, IssueField | undefined> {
  const out = new Map<string, IssueField | undefined>();
  for (const t of topics) {
    const r = editProp(t.field, set, key, value);
    if (!r.ok) continue;
    if (JSON.stringify(r.field?.psets?.[set]?.[key] ?? null) === JSON.stringify(t.field?.psets?.[set]?.[key] ?? null)) continue;
    out.set(t.guid, r.field);
  }
  return out;
}
