// The property sets of an issue as key : value tables (issues/propsModel.ts): the rows of all sets, typed edits, add and delete of a
// property, rename and delete of a set, the private flag, one property on many issues, and the type and description edit of a topic.
import { describe, expect, it } from 'vitest';
import { BcfController } from '../src/bcf/controller';
import { BUILTIN_TEMPLATES, exportField, isPrivateProp } from '../src/issues/fieldModel';
import { addProp, deleteSet, editProp, fromTemplate, parseTyped, renameSet, setOnMany, setViews, typeOf, withPrivate } from '../src/issues/propsModel';
import type { IssueField } from '../src/issues/fieldTypes';
import { topic } from './field-helpers-a';

const T = [...BUILTIN_TEMPLATES];
const field = (): IssueField => ({ psets: { Field: { Specialty: 'Electrical', Note: 'x' }, Safety: { Risk: 3, Open: true, Check: '2026-12-24' } } });

describe('setViews', () => {
  it('lists every set with typed rows, the template properties first, the first template offered', () => {
    const v = setViews(field(), T);
    expect(v.map((s) => s.name)).toEqual(['Field', 'Safety']);
    const f = v[0]!;
    expect(f.template).toBe(true);
    expect(f.rows.map((r) => r.key)).toEqual(['Specialty', 'Area', 'Crew', 'Due', 'Reference', 'Note']);
    expect(f.rows.find((r) => r.key === 'Area')!.value).toBeUndefined();
    expect(v[1]!.rows.map((r) => [r.key, r.type])).toEqual([['Risk', 'number'], ['Open', 'boolean'], ['Check', 'date']]);
    expect(setViews(undefined, T).map((s) => s.name)).toEqual(['Field']);
    expect(setViews(undefined, T, [], false)).toEqual([]);
  });
  it('shows an empty set that is still pending', () => {
    expect(setViews(undefined, [], ['Draft'], false)).toEqual([{ name: 'Draft', template: false, rows: [] }]);
  });
});

describe('typed values', () => {
  it('parses by type; empty is null, a misfit is undefined', () => {
    expect(parseTyped('number', '4.5')).toBe(4.5);
    expect(parseTyped('number', 'x')).toBeUndefined();
    expect(parseTyped('number', ' ')).toBeNull();
    expect(parseTyped('boolean', 'Yes')).toBe(true);
    expect(parseTyped('boolean', 'no')).toBe(false);
    expect(parseTyped('boolean', 'maybe')).toBeUndefined();
    expect(parseTyped('date', '2026-12-24')).toBe('2026-12-24');
    expect(parseTyped('date', '24.12.2026')).toBeUndefined();
    expect(parseTyped('text', ' keep spaces ')).toBe(' keep spaces ');
  });
  it('types a value from itself or its template definition', () => {
    expect(typeOf(3)).toBe('number');
    expect(typeOf('2026-01-02')).toBe('date');
    expect(typeOf('a')).toBe('text');
    expect(typeOf(undefined, { name: 'Due', kind: 'date' })).toBe('date');
    expect(typeOf('x', { name: 'Who', kind: 'choice' })).toBe('text');
  });
});

describe('editing', () => {
  it('edits, adds and deletes a property; an emptied set is dropped', () => {
    let r = addProp(undefined, 'Safety', 'Risk', 'number', '2');
    expect(r).toEqual({ ok: true, field: { psets: { Safety: { Risk: 2 } } } });
    r = addProp((r as { field: IssueField }).field, 'Safety', 'Risk', 'number', '3');
    expect(r).toMatchObject({ ok: false });
    expect(addProp(undefined, 'Safety', 'Risk', 'number', 'two')).toMatchObject({ ok: false });
    expect(addProp(undefined, 'Safety', 'Risk', 'number', '')).toMatchObject({ ok: false });
    expect(addProp(undefined, 'Safe.ty', 'Risk', 'number', '1')).toMatchObject({ ok: false });
    expect(addProp(undefined, 'Safety', "Ri'sk", 'number', '1')).toMatchObject({ ok: false });
    const e = editProp(field(), 'Safety', 'Risk', 5);
    expect(e.ok && e.field?.psets?.Safety?.Risk).toBe(5);
    const d = editProp({ psets: { A: { b: 1 } }, source: 's' }, 'A', 'b', null);
    expect(d).toEqual({ ok: true, field: { source: 's' } });
    expect(editProp({ psets: { A: { b: 1 } } }, 'A', 'b', null)).toEqual({ ok: true, field: undefined });
  });
  it('does not touch the input', () => {
    const f = field();
    const copy = JSON.stringify(f);
    editProp(f, 'Safety', 'Risk', 9);
    deleteSet(f, 'Safety');
    renameSet(f, T, 'Safety', 'HSE');
    expect(JSON.stringify(f)).toBe(copy);
  });
  it('deletes a set', () => {
    expect(deleteSet(field(), 'Safety')?.psets).toEqual({ Field: { Specialty: 'Electrical', Note: 'x' } });
    expect(deleteSet({ psets: { A: { b: 1 } } }, 'A')).toBeUndefined();
    expect(deleteSet(field(), 'Nope')).toEqual(field());
  });
  it('renames a set and refuses a name the issue has', () => {
    const r = renameSet(field(), T, 'Safety', 'HSE');
    expect(r.ok && Object.keys(r.field?.psets ?? {})).toEqual(['Field', 'HSE']);
    expect(renameSet(field(), T, 'Safety', 'Field')).toMatchObject({ ok: false });
    expect(renameSet(field(), T, 'Safety', 'a.b')).toMatchObject({ ok: false });
  });
  it('fills the defaults of a template', () => {
    const f = fromTemplate(undefined, { name: 'Safety', props: [{ name: 'Risk', kind: 'number', default: 1 }, { name: 'Who', kind: 'text' }] });
    expect(f).toEqual({ psets: { Safety: { Risk: 1 } } });
  });
});

describe('private properties', () => {
  it('marks a property without a template private by writing a definition, and unmarks it', () => {
    const on = withPrivate(T, 'Safety', 'Risk', 'number', true);
    expect(isPrivateProp(on, 'Safety', 'Risk')).toBe(true);
    expect(isPrivateProp(T, 'Safety', 'Risk')).toBe(false);
    expect(exportField(field(), on)?.psets?.Safety).toEqual({ Open: true, Check: '2026-12-24' });
    expect(setViews(field(), on).find((s) => s.name === 'Safety')!.rows.find((r) => r.key === 'Risk')!.private).toBe(true);
    const off = withPrivate(on, 'Safety', 'Risk', 'number', false);
    expect(isPrivateProp(off, 'Safety', 'Risk')).toBe(false);
  });
  it('a rename carries the private flag to the new set', () => {
    const tpl = withPrivate(T, 'Safety', 'Risk', 'number', true);
    const r = renameSet(field(), tpl, 'Safety', 'HSE');
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    expect(isPrivateProp(r.templates, 'HSE', 'Risk')).toBe(true);
    expect(exportField(r.field, r.templates)?.psets?.HSE).toEqual({ Open: true, Check: '2026-12-24' });
  });
});

describe('one property on many issues', () => {
  it('returns the changed blocks only', () => {
    const a = topic({}, { psets: { Field: { Crew: 'A' } } });
    const b = topic({}, { psets: { Field: { Crew: 'B' } } });
    const c = topic({});
    const m = setOnMany([a, b, c], 'Field', 'Crew', 'B');
    expect([...m.keys()]).toEqual([a.guid, c.guid]);
    expect(m.get(c.guid)).toEqual({ psets: { Field: { Crew: 'B' } } });
    const del = setOnMany([a, b, c], 'Field', 'Crew', null);
    expect([...del.keys()]).toEqual([a.guid, b.guid]);
    expect(del.get(a.guid)).toBeUndefined();
  });
});

describe('type and description of a topic', () => {
  const app = { loaded: null, modelName: '' } as never;
  it('edits the description (an empty one clears it) and the type (a new one joins the project types)', () => {
    const c = new BcfController(app);
    const t = topic({ description: 'old' });
    c.project.topics.push(t);
    expect(c.setTopicFields(t.guid, { description: ' two\r\nlines ' })).toBe(true);
    expect(t.description).toBe('two\nlines');
    c.setTopicFields(t.guid, { description: '  ' });
    expect(t.description).toBeUndefined();
    c.setTopicFields(t.guid, { topicType: 'Snag' });
    expect(t.topicType).toBe('Snag');
    expect(c.project.extensions.topicTypes).toContain('Snag');
    c.setTopicFields(t.guid, { topicType: 'RFI' });
    expect(t.topicType).toBe('RFI');
    expect(c.project.extensions.topicTypes).not.toContain('RFI');
    c.setTopicFields(t.guid, { topicType: '  ' });
    expect(t.topicType).toBe('RFI');
  });
});
