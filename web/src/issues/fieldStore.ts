// Field issues: templates and issue sets in storage. Pure over `StorageLike`. Design sections 2 and 6.
//   templates: `xray.field.templates` (all models) -> { version: 1, templates }
//   issue sets: `xray.issueSets.<modelName>`        -> { version: 1, sets }   (apart from element sets, `xray.sets.*`)

import type { StorageLike } from '../selectionSets';
import { BUILTIN_TEMPLATES, validName } from './fieldModel';
import type { FieldPropDef, FieldPropKind, FieldTemplate, FieldTemplateFile, FieldValue, IssueSet } from './fieldTypes';

export const TEMPLATES_KEY = 'xray.field.templates';
export const ISSUE_SETS_PREFIX = 'xray.issueSets.';
export const issueSetsKey = (modelName: string): string => ISSUE_SETS_PREFIX + modelName;

const KINDS: readonly FieldPropKind[] = ['text', 'number', 'boolean', 'date', 'choice', 'person'];
const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const fv = (v: unknown): FieldValue | undefined => (typeof v === 'string' ? v.slice(0, 2000) : typeof v === 'number' && Number.isFinite(v) ? v : typeof v === 'boolean' ? v : undefined);
const clone = (t: FieldTemplate): FieldTemplate => JSON.parse(JSON.stringify(t)) as FieldTemplate;

function cleanProp(v: unknown): FieldPropDef | null {
  if (!isObj(v) || !validName(v['name'])) return null;
  const kind = KINDS.find((k) => k === v['kind']);
  if (!kind) return null;
  const d: FieldPropDef = { name: v['name'], kind };
  if (Array.isArray(v['options'])) {
    const o = v['options'].filter((x): x is string => typeof x === 'string' && x.trim() !== '').slice(0, 200).map((x) => x.slice(0, 200));
    if (o.length) d.options = o;
  }
  const def = fv(v['default']);
  if (def !== undefined) d.default = def;
  if (typeof v['private'] === 'boolean') d.private = v['private'];
  if (v['label'] === true) d.label = true;
  if (typeof v['fromElement'] === 'string' && v['fromElement'].trim()) d.fromElement = v['fromElement'].trim().slice(0, 200);
  return d;
}

/** A list of templates, cleaned: bad templates and properties dropped, duplicate names dropped (first wins). */
export function cleanTemplates(v: unknown): FieldTemplate[] {
  if (!Array.isArray(v)) return [];
  const out: FieldTemplate[] = [];
  const seen = new Set<string>();
  for (const t of v.slice(0, 50)) {
    if (!isObj(t) || !validName(t['name']) || seen.has(t['name']) || !Array.isArray(t['props'])) continue;
    const names = new Set<string>();
    const props: FieldPropDef[] = [];
    for (const p of t['props'].slice(0, 100)) {
      const d = cleanProp(p);
      if (d && !names.has(d.name)) {
        names.add(d.name);
        props.push(d);
      }
    }
    const tpl: FieldTemplate = { name: t['name'], props };
    if (Array.isArray(t['types'])) {
      const ty = t['types'].filter((x): x is string => typeof x === 'string' && x.trim() !== '').slice(0, 50);
      if (ty.length) tpl.types = ty;
    }
    seen.add(tpl.name);
    out.push(tpl);
  }
  return out;
}

/** The stored templates, or the built-in ones when nothing usable is stored. The built-in `Field` is always present. */
export function loadTemplates(storage: StorageLike | null): FieldTemplate[] {
  let stored: FieldTemplate[] = [];
  try {
    const raw = storage?.getItem(TEMPLATES_KEY);
    if (raw) {
      const j: unknown = JSON.parse(raw);
      if (isObj(j) && j['version'] === 1) stored = cleanTemplates(j['templates']);
    }
  } catch {
    stored = [];
  }
  const names = new Set(stored.map((t) => t.name));
  return [...BUILTIN_TEMPLATES.filter((t) => !names.has(t.name)).map(clone), ...stored];
}

export function saveTemplates(storage: StorageLike | null, templates: readonly FieldTemplate[]): boolean {
  try {
    if (!storage) return false;
    storage.setItem(TEMPLATES_KEY, JSON.stringify({ version: 1, templates: cleanTemplates(templates) }));
    return true;
  } catch {
    return false;
  }
}

/** Text of an `xray-field-templates` file. */
export function templateFileText(templates: readonly FieldTemplate[]): string {
  const f: FieldTemplateFile = { format: 'xray-field-templates', version: 1, templates: cleanTemplates(templates) };
  return `${JSON.stringify(f, null, 1)}\n`;
}

/** Read an `xray-field-templates` file. Throws an Error with a plain message when the text is not one. */
export function parseTemplateFile(text: string): FieldTemplate[] {
  let j: unknown;
  try {
    j = JSON.parse(text);
  } catch {
    throw new Error('not a template file: the text is not JSON');
  }
  if (!isObj(j) || j['format'] !== 'xray-field-templates') throw new Error('not a template file: format is not xray-field-templates');
  if (typeof j['version'] === 'number' && j['version'] > 1) throw new Error(`template file version ${j['version']} is newer than 1`);
  const t = cleanTemplates(j['templates']);
  if (!t.length) throw new Error('the template file has no usable template');
  return t;
}

function cleanSet(v: unknown): IssueSet | null {
  if (!isObj(v) || v['kind'] !== 'issue-criteria' || typeof v['name'] !== 'string' || !v['name'].trim() || typeof v['query'] !== 'string') return null;
  const guids = Array.isArray(v['guids']) ? v['guids'].filter((g): g is string => typeof g === 'string').slice(0, 100000) : [];
  return { name: v['name'].trim().slice(0, 120), kind: 'issue-criteria', query: v['query'].slice(0, 5000), guids };
}

/** The issue sets of a model; null when nothing is stored or the stored text is not usable. */
export function loadIssueSets(storage: StorageLike | null, modelName: string): IssueSet[] | null {
  try {
    const raw = storage?.getItem(issueSetsKey(modelName));
    if (!raw) return null;
    const j: unknown = JSON.parse(raw);
    if (!isObj(j) || !Array.isArray(j['sets'])) return null;
    const out: IssueSet[] = [];
    const seen = new Set<string>();
    for (const s of j['sets']) {
      const c = cleanSet(s);
      if (c && !seen.has(c.name)) {
        seen.add(c.name);
        out.push(c);
      }
    }
    return out;
  } catch {
    return null;
  }
}

export function saveIssueSets(storage: StorageLike | null, modelName: string, sets: readonly IssueSet[]): boolean {
  try {
    if (!storage) return false;
    storage.setItem(issueSetsKey(modelName), JSON.stringify({ version: 1, sets: sets.map((s) => ({ name: s.name, kind: s.kind, query: s.query, guids: [...s.guids] })) }));
    return true;
  } catch {
    return false;
  }
}
