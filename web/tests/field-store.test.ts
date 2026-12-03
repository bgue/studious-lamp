import { describe, expect, it } from 'vitest';
import { MemoryStorage } from '../src/selectionSets';
import { loadIssueSets, loadTemplates, parseTemplateFile, saveIssueSets, saveTemplates, templateFileText, TEMPLATES_KEY, issueSetsKey } from '../src/issues/fieldStore';
import type { FieldTemplate, IssueSet } from '../src/issues/fieldTypes';

const T: FieldTemplate = { name: 'Plant', types: ['Punch'], props: [{ name: 'Line', kind: 'text' }, { name: 'Who', kind: 'person' }, { name: 'Class', kind: 'choice', options: ['A', 'B'], default: 'A', label: true }] };

describe('field store', () => {
  it('templates: defaults when empty, builtin always present, round trip', () => {
    const s = new MemoryStorage();
    expect(loadTemplates(s).map((t) => t.name)).toEqual(['Field']);
    expect(loadTemplates(null).map((t) => t.name)).toEqual(['Field']);
    expect(saveTemplates(s, [T])).toBe(true);
    const back = loadTemplates(s);
    expect(back.map((t) => t.name)).toEqual(['Field', 'Plant']);
    expect(back[1]).toEqual(T);
  });
  it('a stored template named like the builtin replaces it; bad storage falls back', () => {
    const s = new MemoryStorage();
    saveTemplates(s, [{ name: 'Field', props: [{ name: 'Only', kind: 'text' }] }]);
    expect(loadTemplates(s)).toHaveLength(1);
    expect(loadTemplates(s)[0]!.props[0]!.name).toBe('Only');
    s.setItem(TEMPLATES_KEY, '{nope');
    expect(loadTemplates(s).map((t) => t.name)).toEqual(['Field']);
    s.setItem(TEMPLATES_KEY, JSON.stringify({ version: 2, templates: [T] }));
    expect(loadTemplates(s).map((t) => t.name)).toEqual(['Field']);
  });
  it('save survives a throwing storage', () => {
    const bad = { getItem: () => { throw new Error('x'); }, setItem: () => { throw new Error('x'); } };
    expect(saveTemplates(bad, [T])).toBe(false);
    expect(loadTemplates(bad).map((t) => t.name)).toEqual(['Field']);
    expect(saveIssueSets(bad, 'm', [])).toBe(false);
    expect(loadIssueSets(bad, 'm')).toBeNull();
    expect(saveTemplates(null, [T])).toBe(false);
  });
  it('template files: parse, clean, errors', () => {
    const text = templateFileText([T, { name: 'Bad.name', props: [] }, { name: 'X', props: [{ name: 'a.b', kind: 'text' }, { name: 'ok', kind: 'nokind' as never }, { name: 'ok2', kind: 'number' }] }]);
    const t = parseTemplateFile(text);
    expect(t.map((x) => x.name)).toEqual(['Plant', 'X']);
    expect(t[1]!.props.map((p) => p.name)).toEqual(['ok2']);
    expect(() => parseTemplateFile('nope')).toThrow(/not JSON/);
    expect(() => parseTemplateFile('{"format":"other"}')).toThrow(/format/);
    expect(() => parseTemplateFile('{"format":"xray-field-templates","version":1,"templates":[]}')).toThrow(/no usable/);
    expect(() => parseTemplateFile('{"format":"xray-field-templates","version":9,"templates":[]}')).toThrow(/newer/);
  });
  it('issue sets: stored per model, apart from element sets', () => {
    const s = new MemoryStorage();
    const sets: IssueSet[] = [{ name: 'Open electrical', kind: 'issue-criteria', query: "Specialty = 'Electrical'", guids: ['a', 'b'] }];
    expect(loadIssueSets(s, 'fzk')).toBeNull();
    expect(saveIssueSets(s, 'fzk', sets)).toBe(true);
    expect(s.getItem(issueSetsKey('fzk'))).toContain('Open electrical');
    expect(issueSetsKey('fzk')).toBe('xray.issueSets.fzk');
    expect(s.getItem('xray.sets.fzk')).toBeNull();
    expect(loadIssueSets(s, 'fzk')).toEqual(sets);
    expect(loadIssueSets(s, 'other')).toBeNull();
    s.setItem(issueSetsKey('x'), JSON.stringify({ version: 1, sets: [{ name: 'a', kind: 'criteria', query: 'x' }, { name: 'b', kind: 'issue-criteria', query: 'y' }, sets[0], sets[0]] }));
    expect(loadIssueSets(s, 'x')!.map((q) => q.name)).toEqual(['b', 'Open electrical']);
    s.setItem(issueSetsKey('y'), 'garbage');
    expect(loadIssueSets(s, 'y')).toBeNull();
  });
});
