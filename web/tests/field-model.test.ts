import { describe, expect, it } from 'vitest';
import { BUILTIN_TEMPLATES, SEED_TYPES, cleanField, exportField, fieldFromLabels, fieldOf, isPrivateProp, mirrorLabels, propOf, setProp, validName } from '../src/issues/fieldModel';
import type { FieldTemplate } from '../src/issues/fieldTypes';

const TPL: FieldTemplate[] = [
  ...BUILTIN_TEMPLATES,
  { name: 'Site', props: [{ name: 'Inspector', kind: 'person', label: true }, { name: 'Score', kind: 'number', label: true }, { name: 'Secret', kind: 'text', private: true, label: true }, { name: 'Open', kind: 'boolean', label: true }] },
];

describe('field model', () => {
  it('seeds the four types and the built-in Field template', () => {
    expect(SEED_TYPES).toEqual(['RFI', 'Punch', 'Inspection', 'Work order']);
    const f = BUILTIN_TEMPLATES[0]!;
    expect(f.name).toBe('Field');
    expect(f.props.map((p) => p.name)).toEqual(['Specialty', 'Area', 'Crew', 'Due', 'Reference']);
    expect(f.props[0]).toMatchObject({ kind: 'choice', label: true, fromElement: 'XR_Trade.Code' });
  });

  it('validName rejects dots, quotes and blanks', () => {
    expect(validName('Specialty')).toBe(true);
    for (const bad of ['', '  ', 'a.b', "a'b", 'a"b', 'x'.repeat(81), 3 as unknown]) expect(validName(bad)).toBe(false);
  });

  it('fieldOf reads absent as empty; setProp is immutable and removes', () => {
    expect(fieldOf({})).toEqual({});
    const a = setProp(undefined, 'Field', 'Area', 'North');
    const b = setProp(a, 'Field', 'Crew', 'Crew 4');
    expect(a.psets).toEqual({ Field: { Area: 'North' } });
    expect(propOf(b, 'Field', 'Crew')).toBe('Crew 4');
    expect(setProp(b, 'Field', 'Area', null).psets).toEqual({ Field: { Crew: 'Crew 4' } });
    expect(setProp(setProp(a, 'Field', 'Area', null), 'Field', 'x', null).psets).toBeUndefined();
    expect(setProp(a, 'Fi.eld', 'Area', 'x')).toEqual(a);
    expect(setProp(a, 'Field', "bad'", 'x')).toEqual(a);
  });

  it('cleanField keeps the good parts and drops the rest', () => {
    const f = cleanField({
      level: { name: ' L1 ', storeyGuid: 'abc', elevation: 2.7, source: 'zz' }, psets: { Field: { Area: 'N', n: 3, b: true, bad: { x: 1 }, 'a.b': 'x' }, 'x.y': { a: 1 } },
      source: 'punch', externalId: 'P-1', anchor: { how: 'tag', tag: 'P-101', tier: 'exact', candidates: Array.from({ length: 12 }, (_, i) => `g${i}`) }, junk: 1,
    })!;
    expect(f.level).toEqual({ name: 'L1', storeyGuid: 'abc', elevation: 2.7, source: 'import' });
    expect(f.psets).toEqual({ Field: { Area: 'N', n: 3, b: true } });
    expect(f.anchor!.candidates).toHaveLength(8);
    expect(f).not.toHaveProperty('junk');
    expect(cleanField({})).toBeUndefined();
    expect(cleanField('x')).toBeUndefined();
    expect(cleanField({ anchor: { how: 'nope' } })).toBeUndefined();
  });

  it('mirrorLabels: level and label props only, private never', () => {
    const f = { level: { name: 'Level 02', source: 'z' as const }, psets: { Field: { Specialty: 'Electrical', Crew: 'C4' }, Site: { Inspector: 'Ann Lee', Score: 4, Secret: 'x' } } };
    expect(mirrorLabels(f, TPL)).toEqual(['Level=Level 02', 'Specialty=Electrical', 'Score=4']);
    expect(mirrorLabels(undefined, TPL)).toEqual([]);
    expect(mirrorLabels({ psets: { Field: { Specialty: 'a\nb  c' } } }, TPL)).toEqual(['Specialty=a b c']);
  });

  it('private by definition, and person kind by default unless private:false', () => {
    expect(isPrivateProp(TPL, 'Site', 'Inspector')).toBe(true);
    expect(isPrivateProp(TPL, 'Site', 'Secret')).toBe(true);
    expect(isPrivateProp(TPL, 'Site', 'Score')).toBe(false);
    expect(isPrivateProp(TPL, 'Nope', 'x')).toBe(false);
    const t2: FieldTemplate[] = [{ name: 'S', props: [{ name: 'Who', kind: 'person', private: false }] }];
    expect(isPrivateProp(t2, 'S', 'Who')).toBe(false);
  });

  it('exportField leaves private values out unless opted in', () => {
    const f = { psets: { Site: { Inspector: 'Ann Lee', Score: 4 }, Secret2: { a: 1 } } };
    expect(exportField(f, TPL)!.psets).toEqual({ Site: { Score: 4 }, Secret2: { a: 1 } });
    expect(exportField(f, TPL, true)!.psets).toEqual(f.psets);
    expect(exportField({ psets: { Site: { Inspector: 'x' } } }, TPL)).toBeUndefined();
    expect(JSON.stringify(exportField(f, TPL))).not.toContain('Ann Lee');
  });

  it('fieldFromLabels fills known props and level, coerces, keeps other labels', () => {
    const r = fieldFromLabels(['Level=Level 02', 'Specialty=Electrical', 'Score=4.5', 'Open=yes', 'Inspector=Ann', 'Secret=s', 'Unknown=1', 'plain', 'Area='], TPL);
    expect(r.field).toEqual({ level: { name: 'Level 02', source: 'import' }, psets: { Field: { Specialty: 'Electrical' }, Site: { Score: 4.5, Open: true } } });
    expect(r.rest).toEqual(['Inspector=Ann', 'Secret=s', 'Unknown=1', 'plain', 'Area=']);
    expect(fieldFromLabels(['a', 'b=c'], TPL)).toEqual({ rest: ['a', 'b=c'] });
  });
});
