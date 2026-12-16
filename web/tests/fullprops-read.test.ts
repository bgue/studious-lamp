// The pure full property reader (src/fullprops/read.ts) against a hand-written IFC4 fixture in millimetres and kilograms.
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { ReadCancelled, propsByGuid, readProps } from '../src/fullprops/read';
import { fxIfc } from './ifcsave-helpers';

const bytes = new Uint8Array(readFileSync(fxIfc('props-mm.ifc')));
const t = readProps(bytes, 'props-mm.ifc');
const A = propsByGuid(t, '2O2Fr$t4X7Zf8NOew3FLOH')!;
const B = propsByGuid(t, '1111111111111111111111')!;
const D = propsByGuid(t, '3333333333333333333333')!;
const v = (o: Record<string, { value: unknown }>, k: string): unknown => o[k]?.value;

describe('readProps', () => {
  it('keys are <Set>.<Property> and the source is kept', () => {
    expect(v(A, 'Pset_WallCommon.FireRating')).toBe('EI 60');
    expect(A['Pset_WallCommon.FireRating']!.source).toBe('instance');
    expect(A['Acme_Custom.Finish']!.source).toBe('instance');
  });

  it('the instance wins over the type, and a type-only key shows with the source type', () => {
    expect(v(B, 'Pset_WallCommon.FireRating')).toBe('EI 90'); // wall B has none of its own
    expect(B['Pset_WallCommon.FireRating']!.source).toBe('type');
    expect(v(B, 'Pset_WallCommon.Reference')).toBe('T-01');
    expect(v(A, 'Pset_WallCommon.Reference')).toBe('T-01'); // a type key the instance does not set
    expect(A['Pset_WallCommon.Reference']!.source).toBe('type');
    expect(v(A, 'Acme_TypeOnly.Spec')).toBe('Type spec');
  });

  it('enumerated and list values read as text, in order', () => {
    expect(v(A, 'Acme_Custom.Finish')).toBe('Matt, Gloss');
    expect(v(D, 'Acme_More.Codes')).toBe('3, 5');
  });

  it('booleans stay booleans, a logical unknown and an empty text give no value', () => {
    expect(v(A, 'Pset_WallCommon.IsExternal')).toBe(true);
    expect('Acme_Custom.Maybe' in A).toBe(false);
    expect('Acme_More.Empty' in D).toBe(false);
  });

  it('STEP strings are decoded, and long text is not cut', () => {
    expect(v(A, 'Acme_Custom.Note')).toBe("Fläche and it's \\ fine; ü");
    const long = v(A, 'Acme_Custom.Long') as string;
    expect(long.length).toBeGreaterThan(200);
    expect(long.endsWith('END')).toBe(true);
  });

  it('numbers are SI through the file units and are not rounded', () => {
    expect(v(A, 'Acme_Custom.Thickness') as number).toBeCloseTo(1.2345678, 12); // 1234.5678 mm
    expect(v(A, 'Acme_Custom.Weight')).toBe(2500); // kilograms
    expect(v(D, 'Acme_More.Ratio')).toBe(0.123456789);
  });

  it('quantities: length, area, count, weight and volume', () => {
    expect(v(A, 'Qto_WallBaseQuantities.Length')).toBe(5); // 5000 mm
    expect(v(A, 'Qto_WallBaseQuantities.NetSideArea')).toBe(12.34567891);
    expect(v(A, 'Qto_WallBaseQuantities.Pieces')).toBe(3);
    expect(v(A, 'Qto_WallBaseQuantities.NetWeight')).toBe(1200.5);
    expect(v(A, 'Qto_WallBaseQuantities.NetVolume')).toBe(0.987654321);
  });

  it('a set shared by two objects reaches both', () => {
    expect(v(A, 'Acme_Custom.Finish')).toBe('Matt, Gloss');
    expect(v(B, 'Acme_Custom.Finish')).toBe('Matt, Gloss');
    expect('Qto_WallBaseQuantities.Length' in B).toBe(false);
  });

  it('an object with no definition has no entries; an unknown GlobalId is null', () => {
    expect(propsByGuid(t, '2222222222222222222222')).toBeNull();
    expect(propsByGuid(t, 'nope')).toBeNull();
  });

  it('the decision sets are left to the record', () => {
    expect(Object.keys(A).some((k) => k.startsWith('XR_'))).toBe(false);
  });

  it('only the wanted ids are read, and progress runs to 1', () => {
    const seen: number[] = [];
    const w = readProps(bytes, 'props-mm.ifc', { wanted: new Set([103]), onProgress: (d) => seen.push(d) });
    expect(propsByGuid(w, '3333333333333333333333')).not.toBeNull();
    expect(propsByGuid(w, '2O2Fr$t4X7Zf8NOew3FLOH')).toBeNull();
    expect(seen.length).toBeGreaterThan(0);
    expect(Math.max(...seen)).toBeLessThanOrEqual(1);
  });

  it('cancelling stops the read', () => {
    expect(() => readProps(bytes, 'props-mm.ifc', { cancelled: () => true })).toThrow(ReadCancelled);
  });
});
