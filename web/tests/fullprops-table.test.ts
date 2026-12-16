// The full property index in the query table: its keys are columns, its values win over the record's, a key outside the 24 is found by `where`,
// and the table says which elements it can answer for (unknown vs empty).
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { fullPropsOf } from '../src/fullprops/host';
import { propsByGuid, readProps } from '../src/fullprops/read';
import { FullPropIndex } from '../src/fullprops/store';
import { filterRows, freshTable } from '../src/query';
import { fullPropsIndexOf, modelTable, resetModelTable, setModelFullProps } from '../src/query/table';
import type { ElementRecord, SceneModel } from '../src/types';
import { fxIfc } from './ifcsave-helpers';

const bytes = new Uint8Array(readFileSync(fxIfc('props-mm.ifc')));

function model(): SceneModel {
  const mk = (id: number, g: string, x: number, props?: Record<string, string | number | boolean>): ElementRecord => ({
    id, globalId: g, expressId: x, ifcClass: 'IfcWall', name: `W${id}`, storey: 0, color: [1, 1, 1, 1], bounds: [id, 0, 0, id + 1, 1, 1], file: 'props-mm.ifc', ...(props ? { props } : {}),
  });
  const elements = [
    mk(0, '2O2Fr$t4X7Zf8NOew3FLOH', 100, { 'Pset_WallCommon.FireRating': 'cut...', 'Attr.Tag': 't1' }), // the record has a cut value
    mk(1, '1111111111111111111111', 101),
    mk(2, '2222222222222222222222', 102),
    { ...mk(3, 'X', 5), file: 'other.ifc' }, // a file the index did not read
  ];
  return {
    schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [{ id: 0, name: 'L0', elevation: 0 }], elements,
    relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map(elements.map((e) => [e.globalId, e.id])),
  };
}

describe('model table with the full property index', () => {
  const m = model();
  const t0 = freshTable(m);

  it('before the index: only the record', () => {
    expect(t0.resolve('Acme_Custom.Finish')).toBeNull();
    expect(filterRows("\"Acme_Custom.Finish\" = 'Matt, Gloss'", t0)).toEqual([]);
    expect(t0.propertyKnown(0, 'Acme_Custom.Finish')).toBe(false); // not known: no index
    expect(t0.propertyKnown(0, 'name')).toBe(true);
  });

  it('after: its keys are columns, a non-Common key is found, the index value wins over the cut record value', () => {
    const idx = new FullPropIndex(readProps(bytes, 'props-mm.ifc'), m.elements, ['props-mm.ifc']);
    setModelFullProps(m, idx);
    expect(fullPropsIndexOf(m)).toBe(idx);
    const t = modelTable(m);
    expect(t.resolve('Acme_Custom.Finish')).toBe('Acme_Custom.Finish');
    expect(filterRows("\"Acme_Custom.Finish\" = 'Matt, Gloss'", freshTable(m))).toEqual([0, 1]);
    expect(filterRows('"Qto_WallBaseQuantities.Length" > 4', freshTable(m))).toEqual([0]);
    expect(t.accessor('Pset_WallCommon.FireRating')!(0)).toBe('EI 60');
    expect(t.accessor('Pset_WallCommon.FireRating')!(1)).toBe('EI 90'); // from the type
    expect(t.accessor('Attr.Tag')!(0)).toBe('t1'); // a record key the file does not hold stays
    expect(t.accessor('Attr.Tag')!(1)).toBeNull();
    // a short name that only one set has
    expect(t.resolve('Finish')).toBe('Acme_Custom.Finish');
    const cols = t.columns().map((c) => c.name);
    expect(cols).toContain('Acme_Custom.Long');
    expect(t.columns().find((c) => c.name === 'Pset_WallCommon.IsExternal')).toMatchObject({ count: 1, kind: 'boolean' });
    expect(t.rowOf(0)['Acme_Custom.Finish']).toBe('Matt, Gloss');
  });

  it('covered elements know a missing property is empty; an element of an unread file does not', () => {
    const t = modelTable(m);
    expect(t.propertyKnown(2, 'Acme_Custom.Finish')).toBe(true); // in the file, no such property: empty
    expect(t.propertyKnown(3, 'Acme_Custom.Finish')).toBe(false); // other.ifc was not read: unknown
    expect(t.propertyKnown(3, 'name')).toBe(true);
  });

  it('detached: back to the record', () => {
    setModelFullProps(m, null);
    resetModelTable(m);
    expect(modelTable(m).resolve('Acme_Custom.Finish')).toBeNull();
    expect(modelTable(m).accessor('Pset_WallCommon.FireRating')!(0)).toBe('cut...');
  });

  it('the state of a model with no index is none', () => {
    expect(fullPropsOf(m).status).toBe('none');
    expect(propsByGuid(readProps(bytes), '2O2Fr$t4X7Zf8NOew3FLOH')).not.toBeNull();
  });
});
