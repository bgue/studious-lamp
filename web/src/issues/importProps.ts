// Format 2: the properties of one issue, from the raw items of a file to the values, the metadata and the template definitions that make
// private and person properties private everywhere (the one existing rule: `isPrivateProp`). Pure. Problems are fixed phrases.

import { findDef, isPrivateDef } from './fieldModel';
import type { FieldPropDef, FieldPropKind, FieldTemplate, FieldValue, ImportError, IssuePropMeta, IssuePsets, PropMetaType, RawProp } from './fieldTypes';
import { IMPORT_LIMITS_V2 } from './importLimits';
import { checkLinkUrl } from './importLinks';
import { cleanName, numOf } from './importMap';
import { isIsoDate, isPersonName } from './importValidate';

export interface PropsPlan {
  psets: IssuePsets;
  meta: IssuePropMeta;
  /** Definitions to add to the templates: a private property, a person property. Keyed by set. */
  defs: Array<{ set: string; def: FieldPropDef; makePrivate: boolean }>;
  /** Properties dropped: a person without "Keep people's names". */
  dropped: number;
  errors: ImportError[];
  count: number;
}

const YES = /^(true|yes|ja|y|x|1)$/i;
const NO = /^(false|no|nein|n|0)$/i;
const KIND_OF: Readonly<Record<PropMetaType, FieldPropKind>> = { text: 'text', number: 'number', boolean: 'boolean', date: 'date', url: 'text', person: 'person' };

/** The type a property is read as: the template's kind first, then the item's `type`, then a person word in the name, then the value's own type. */
export function effectiveType(raw: RawProp, def: FieldPropDef | undefined): PropMetaType {
  if (def && def.kind !== 'choice' && def.kind !== 'text') return def.kind;
  if (raw.type) return raw.type;
  if (isPersonName(raw.name)) return 'person';
  if (typeof raw.value === 'number') return 'number';
  if (typeof raw.value === 'boolean') return 'boolean';
  return def?.kind === 'text' || def?.kind === 'choice' ? 'text' : 'text';
}

function convert(raw: RawProp, type: PropMetaType): { value: FieldValue } | { problem: string } {
  const v = raw.value;
  if (type === 'number') {
    const n = typeof v === 'number' ? v : numOf(String(v));
    return Number.isFinite(n) ? { value: n } : { problem: 'not a number' };
  }
  if (type === 'boolean') {
    if (typeof v === 'boolean') return { value: v };
    const s = String(v).trim();
    return YES.test(s) ? { value: true } : NO.test(s) ? { value: false } : { problem: 'not yes or no' };
  }
  if (type === 'date') {
    const s = String(v).trim();
    if (isIsoDate(s)) return { value: s.slice(0, 10) };
    const d = /^(\d{1,2})[./](\d{1,2})[./](\d{4})$/.exec(s);
    if (d) {
      const a = Number(d[1]), b = Number(d[2]);
      const [day, mon] = s.includes('.') || a > 12 ? [a, b] : [b, a];
      if (mon >= 1 && mon <= 12 && day >= 1 && day <= 31) return { value: `${d[3]}-${String(mon).padStart(2, '0')}-${String(day).padStart(2, '0')}` };
    }
    return { problem: 'not a date' };
  }
  if (type === 'url') {
    const c = checkLinkUrl(String(v));
    return c.ok ? { value: c.href } : { problem: c.problem };
  }
  return { value: String(v).slice(0, IMPORT_LIMITS_V2.valueChars) };
}

/**
 * Plan the properties of one row. `row` is the report row; `at` of each item says where in the file (pointer or column). Without
 * `keepPeople` a person property is dropped, not stored and not named in any message.
 */
export function planProps(items: readonly RawProp[], source: string, keepPeople: boolean, templates: readonly FieldTemplate[], row: number): PropsPlan {
  const out: PropsPlan = { psets: {}, meta: {}, defs: [], dropped: 0, errors: [], count: 0 };
  const dset = cleanName(source, IMPORT_LIMITS_V2.nameChars) || 'Field';
  for (const raw of items) {
    if (out.count >= IMPORT_LIMITS_V2.propsPerIssue) { out.errors.push({ row, column: raw.at, problem: `more than ${IMPORT_LIMITS_V2.propsPerIssue} properties: the rest are left out` }); break; }
    const set = (cleanName(raw.set ?? '', IMPORT_LIMITS_V2.nameChars) || dset);
    const name = cleanName(raw.name, IMPORT_LIMITS_V2.nameChars);
    if (!set || !name) continue;
    if (raw.value === '' || raw.value === null) continue;
    const def = findDef(templates, set, name);
    const type = effectiveType(raw, def);
    if (type === 'person' && !keepPeople) { out.dropped++; continue; }
    if (out.psets[set]?.[name] !== undefined) { out.errors.push({ row, column: raw.at, problem: 'repeats a property of this issue: the first one wins' }); continue; }
    const c = convert(raw, type);
    if ('problem' in c) { out.errors.push({ row, column: raw.at, problem: c.problem }); continue; }
    (out.psets[set] ??= {})[name] = c.value;
    out.meta[set] ??= {};
    out.meta[set]![name] = { origin: 'import', ...(type !== 'text' ? { type } : {}), ...(raw.unit && type === 'number' ? { unit: raw.unit } : {}) };
    out.count++;
    // private: asked by the item, or a person; the template says it everywhere the existing rule looks
    const wantsPrivate = raw.private === true || type === 'person';
    if (wantsPrivate && !(def && isPrivateDef(def))) out.defs.push({ set, def: { name, kind: def?.kind ?? KIND_OF[type] }, makePrivate: true });
  }
  return out;
}

/** The templates with the definitions of `defs` added (a copy); the same list when nothing changes. Never lowers a private flag. */
export function withDefs(templates: readonly FieldTemplate[], defs: ReadonlyArray<{ set: string; def: FieldPropDef; makePrivate: boolean }>): FieldTemplate[] | null {
  if (!defs.length) return null;
  const all = templates.map((t) => ({ ...t, props: t.props.map((p) => ({ ...p })) }));
  let changed = false;
  for (const { set, def, makePrivate } of defs) {
    let tpl = all.find((t) => t.name === set);
    if (!tpl) { all.push((tpl = { name: set, props: [] })); changed = true; }
    const have = tpl.props.find((p) => p.name === def.name);
    if (!have) { tpl.props.push({ ...def, ...(makePrivate ? { private: true } : {}) }); changed = true; }
    else if (makePrivate && !(have.private === true) ) {
      if (have.kind !== 'person' || have.private === false) { have.private = true; changed = true; }
    }
  }
  return changed ? all : null;
}
