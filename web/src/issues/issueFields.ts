// The fields of an issue that the issue.* operators read and write, checked against what the app knows: the BCF topic fields, the field
// issue block (level, property sets) and the property templates. Pure: no DOM, no controller. A write returns a changed copy of the topic or
// every problem found (nothing is applied half way). A read leaves out what names a person unless the caller opts in (personField.ts).

import type { BcfComment, BcfTopic } from '../bcf/model';
import { cloneTopicShallow } from '../bcf/model';
import type { FieldPropDef, FieldTemplate, FieldTopic, FieldValue, IssueField } from './fieldTypes';
import { cleanField, findDef, isPrivateProp, setProp, validName } from './fieldModel';
import { parseTyped, typeOf } from './propsModel';
import { isPersonKey, mayShowProp } from './personField';

/** The plain fields, by the name the operators use, and what each one is. */
export const ISSUE_FIELD_NAMES = ['title', 'status', 'priority', 'type', 'assignee', 'dueDate', 'description', 'labels', 'stage', 'level'] as const;
export type IssueFieldName = (typeof ISSUE_FIELD_NAMES)[number];
export const ISSUE_FIELD_HELP: Record<IssueFieldName, string> = {
  title: 'The title, 1 to 500 characters.',
  status: 'The status, such as Open, In progress or Closed. The project lists its own.',
  priority: 'The priority, such as High. An empty value clears it.',
  type: 'The topic type, such as Issue, RFI or Punch.',
  assignee: 'Who it is assigned to. A person: it is left out of results unless people is true.',
  dueDate: 'The due date, 2026-03-15 or a full ISO time. An empty value clears it.',
  description: 'The description text. An empty value clears it.',
  labels: 'The labels, a list or a comma separated text. An empty list clears them.',
  stage: 'The stage of the work, as the project names it. An empty value clears it.',
  level: 'The level (storey) name of the issue. An empty value clears it.',
};

/** The people fields of a topic result: hidden unless the caller opts in. */
export const PERSON_FIELDS: readonly string[] = ['assignee', 'creationAuthor', 'modifiedAuthor', 'comment.author'];

export type FieldsResult = { ok: true; topic: BcfTopic; changed: string[] } | { ok: false; errors: string[] };

const DATE_ONLY = /^\d{4}-\d{2}-\d{2}$/;
const empty = (v: unknown): boolean => v === null || v === '' || (Array.isArray(v) && v.length === 0);

function text(name: string, v: unknown, max: number, errors: string[], opts: { required?: boolean } = {}): string | null | undefined {
  if (empty(v) && !opts.required) return null;
  if (typeof v !== 'string' && typeof v !== 'number') { errors.push(`${name}: give text.`); return undefined; }
  const s = String(v).replace(/\r\n/g, '\n').trim();
  if (!s) { errors.push(`${name}: cannot be empty.`); return undefined; }
  if (s.length > max) { errors.push(`${name}: at most ${max} characters.`); return undefined; }
  return s;
}

function labelList(v: unknown, errors: string[]): string[] | undefined {
  const raw = Array.isArray(v) ? v : typeof v === 'string' ? v.split(',') : empty(v) ? [] : null;
  if (!raw) { errors.push('labels: give a list or a comma separated text.'); return undefined; }
  const out: string[] = [];
  for (const x of raw) {
    if (typeof x !== 'string' && typeof x !== 'number') { errors.push('labels: each label is text.'); return undefined; }
    const s = String(x).trim();
    if (!s) continue;
    if (s.length > 80) { errors.push(`labels: "${s.slice(0, 20)}..." is over 80 characters.`); return undefined; }
    if (!out.includes(s)) out.push(s);
  }
  if (out.length > 50) { errors.push('labels: at most 50.'); return undefined; }
  return out;
}

/** A custom property value as the template (or the value itself) types it. `undefined` is a problem, `null` removes the property. */
function customValue(key: string, v: unknown, def: FieldPropDef | undefined, errors: string[]): FieldValue | null | undefined {
  if (v === null || v === '') return null;
  if (typeof v !== 'string' && typeof v !== 'number' && typeof v !== 'boolean') { errors.push(`${key}: give a text, number, yes or no.`); return undefined; }
  const type = typeOf(typeof v === 'string' ? undefined : v, def);
  const parsed = typeof v === 'string' ? parseTyped(type, v) : type === 'text' ? String(v) : type === 'number' && typeof v === 'number' ? v : type === 'boolean' && typeof v === 'boolean' ? v : undefined;
  if (parsed === undefined) {
    errors.push(`${key}: "${String(v)}" is not ${type === 'number' ? 'a number' : type === 'date' ? 'a date (YYYY-MM-DD)' : type === 'boolean' ? 'yes or no' : 'text'}${def ? `, as the ${def.name} property is` : ''}.`);
    return undefined;
  }
  return parsed;
}

/**
 * A copy of `topic` with `fields` applied. Plain fields by their names (ISSUE_FIELD_NAMES), custom properties as "Set.Prop" (checked
 * against the templates). null or an empty value clears a field that may be empty. Unknown names are listed with the known ones.
 */
export function applyIssueFields(topic: BcfTopic, fields: Record<string, unknown>, templates: readonly FieldTemplate[] = []): FieldsResult {
  const errors: string[] = [];
  const changed: string[] = [];
  const next = cloneTopicShallow(topic) as FieldTopic;
  let field: IssueField | undefined = next.field;
  const keys = Object.keys(fields);
  if (!keys.length) return { ok: false, errors: ['fields: give at least one field.'] };
  for (const key of keys) {
    const v = fields[key];
    switch (key) {
      case 'title': { const s = text(key, v, 500, errors, { required: true }); if (s) { next.title = s; changed.push(key); } break; }
      case 'status': { const s = text(key, v, 80, errors, { required: true }); if (s) { next.topicStatus = s; changed.push(key); } break; }
      case 'type': { const s = text(key, v, 80, errors, { required: true }); if (s) { next.topicType = s; changed.push(key); } break; }
      case 'priority': case 'assignee': case 'stage': case 'description': {
        const s = text(key, v, key === 'description' ? 20000 : 200, errors);
        if (s === undefined) break;
        const k = key === 'assignee' ? 'assignedTo' : key;
        if (s === null) delete next[k as 'priority']; else (next as unknown as Record<string, string>)[k] = s;
        changed.push(key);
        break;
      }
      case 'dueDate': {
        const s = text(key, v, 40, errors);
        if (s === undefined) break;
        if (s !== null && !DATE_ONLY.test(s) && Number.isNaN(Date.parse(s))) { errors.push(`dueDate: "${s}" is not a date; use 2026-03-15.`); break; }
        if (s === null) delete next.dueDate; else next.dueDate = s;
        changed.push(key);
        break;
      }
      case 'labels': { const l = labelList(v, errors); if (l) { next.labels = l; changed.push(key); } break; }
      case 'level': {
        const s = text(key, v, 120, errors);
        if (s === undefined) break;
        field = { ...(field ?? {}) };
        if (s === null) delete field.level; else field.level = { name: s, source: 'manual' };
        changed.push(key);
        break;
      }
      default: {
        const m = /^([^.]+)\.(.+)$/.exec(key);
        if (!m || !validName(m[1]) || !validName(m[2])) {
          errors.push(`fields.${key}: no such field. The fields are ${ISSUE_FIELD_NAMES.join(', ')}, and custom properties as Set.Prop such as Field.Specialty.`);
          break;
        }
        const val = customValue(key, v, findDef(templates, m[1], m[2]), errors);
        if (val === undefined) break;
        field = setProp(field, m[1], m[2], val);
        changed.push(key);
      }
    }
  }
  if (errors.length) return { ok: false, errors };
  if (field !== next.field) {
    const clean = field ? cleanField(field) : undefined;
    if (clean && Object.keys(clean).length) next.field = clean; else delete next.field;
  }
  return { ok: true, topic: next, changed };
}

export interface DescribeOptions { people?: boolean; detail?: boolean }

/** The result view of a topic. Names of people stay out unless `people`; private and secret properties stay out always. */
export function describeIssue(t: FieldTopic, templates: readonly FieldTemplate[], o: DescribeOptions = {}): Record<string, unknown> {
  const people = o.people === true;
  const isPrivate = (set: string, prop: string): boolean => isPrivateProp(templates, set, prop);
  const props: Record<string, FieldValue> = {};
  for (const [set, vals] of Object.entries(t.field?.psets ?? {})) {
    for (const [prop, value] of Object.entries(vals)) if (mayShowProp(set, prop, value, people, isPrivate)) props[`${set}.${prop}`] = value;
  }
  const out: Record<string, unknown> = {
    id: t.guid, number: t.pinNumber ?? null, title: t.title, status: t.topicStatus, type: t.topicType,
    priority: t.priority ?? '', dueDate: t.dueDate ?? '', stage: t.stage ?? '', labels: [...t.labels],
    level: t.field?.level?.name ?? '', created: t.creationDate, modified: t.modifiedDate ?? '',
    pinned: !!t.pin, comments: t.comments.length, viewpoints: t.viewpoints.length, photos: t.photos?.length ?? 0, properties: props,
  };
  if (people) { out['assignee'] = t.assignedTo ?? ''; out['creationAuthor'] = t.creationAuthor; out['modifiedAuthor'] = t.modifiedAuthor ?? ''; }
  if (o.detail) {
    out['description'] = t.description ?? '';
    out['relatedTopics'] = [...t.relatedTopics];
    out['pin'] = t.pin ? { position: [...t.pin.position], ...(t.pin.elementGuid ? { element: t.pin.elementGuid } : {}) } : null;
    out['commentList'] = t.comments.map((c: BcfComment) => ({ id: c.guid, date: c.date, text: c.text, hasViewpoint: !!c.viewpointGuid, ...(people ? { author: c.author } : {}) }));
    out['viewpointList'] = t.viewpoints.map((v) => ({ id: v.guid, hasCamera: !!v.data?.camera, hasSnapshot: !!v.snapshot || !!v.snapshotFile, selection: v.data?.selection.length ?? 0 }));
    out['photoList'] = (t.photos ?? []).map((p) => ({ id: p.id, caption: p.caption, takenAt: p.takenAt, width: p.width, height: p.height, marks: p.markup?.length ?? 0 }));
    if (t.field?.anchor) out['anchor'] = { how: t.field.anchor.how, ...(t.field.anchor.tag ? { tag: t.field.anchor.tag } : {}) };
  }
  return out;
}

/** Plain columns `issue.list` can return, with the people ones marked. */
export const LIST_COLUMNS = ['number', 'id', 'title', 'status', 'type', 'priority', 'dueDate', 'stage', 'labels', 'level', 'created', 'modified', 'comments', 'photos', 'pinned', 'assignee', 'creationAuthor'] as const;

export function columnsOf(t: FieldTopic, templates: readonly FieldTemplate[], names: readonly string[], people: boolean): { row: Record<string, unknown>; hidden: string[]; unknown: string[] } {
  const d = describeIssue(t, templates, { people });
  const row: Record<string, unknown> = {};
  const hidden: string[] = [];
  const unknown: string[] = [];
  for (const n of names) {
    if (n in d) row[n] = d[n];
    else if (n in (d['properties'] as Record<string, unknown>)) row[n] = (d['properties'] as Record<string, unknown>)[n];
    else if (PERSON_FIELDS.includes(n) || isPersonKey(n.split('.').pop() ?? n)) hidden.push(n);
    else unknown.push(n);
  }
  return { row, hidden, unknown };
}

/** Do two copies of a topic hold the same values in the fields the operators write? */
export function sameIssueFields(a: BcfTopic, b: BcfTopic): boolean {
  const keys = ['title', 'topicStatus', 'topicType', 'priority', 'assignedTo', 'dueDate', 'description', 'stage'] as const;
  return keys.every((k) => a[k] === b[k]) && a.labels.join('\n') === b.labels.join('\n') && JSON.stringify(a.field ?? null) === JSON.stringify(b.field ?? null);
}
