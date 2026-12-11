import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { analyseExterior, convexHull, exteriorOf, hullDistance, isExternalProperty } from '../src/model/exterior';
import type { Box6, ExteriorElement } from '../src/model/exterior';

let nextId = 0;
const el = (ifcClass: string, bounds: Box6, extra: Partial<ExteriorElement> = {}): ExteriorElement => ({ id: nextId++, ifcClass, bounds, storey: 0, ...extra });
const wall = (b: Box6, extra: Partial<ExteriorElement> = {}): ExteriorElement => el('IfcWall', b, extra);

/** A 10 x 8 building: four outer walls 0.3 thick, one inner wall across the middle and one short inner wall near the south wall. */
function house(): { els: ExteriorElement[]; ids: Record<string, number> } {
  nextId = 0;
  const els = [
    wall([0, 0, 0, 10, 3, 0.3]), // 0 south
    wall([0, 0, 7.7, 10, 3, 8]), // 1 north
    wall([0, 0, 0.3, 0.3, 3, 7.7]), // 2 west
    wall([9.7, 0, 0.3, 10, 3, 7.7]), // 3 east
    wall([0.3, 0, 3.85, 9.7, 3, 4.15]), // 4 inner, across the middle
    wall([5, 0, 0.6, 5.2, 3, 3.85]), // 5 inner, 0.3 m from the south wall's inner face
    el('IfcSlab', [0, -0.3, 0, 10, 0, 8], { props: { 'Attr.PredefinedType': 'FLOOR' } }), // 6
    el('IfcSlab', [0, 3, 0, 10, 3.3, 8], { props: { 'Attr.PredefinedType': 'ROOF' } }), // 7
    el('IfcWindow', [2, 1, 0, 3, 2, 0.3]), // 8 in the south wall
    el('IfcDoor', [5.5, 0, 3.85, 6.5, 2.1, 4.15]), // 9 in the inner wall
    el('IfcPump', [4, 0, 5, 5, 1, 6]), // 10
  ];
  return { els, ids: {} };
}

describe('isExternalProperty', () => {
  it('reads any pset, a Common set first, booleans and their spellings', () => {
    expect(isExternalProperty({ 'Pset_WallCommon.IsExternal': true })).toBe(true);
    expect(isExternalProperty({ 'Pset_WallCommon.IsExternal': 'FALSE' })).toBe(false);
    expect(isExternalProperty({ 'Custom.IsExternal': 'false', 'Pset_WallCommon.IsExternal': true })).toBe(true);
    expect(isExternalProperty({ 'Pset_WallCommon.FireRating': 'EI30' })).toBeUndefined();
    expect(isExternalProperty(undefined)).toBeUndefined();
  });
});

describe('footprint helpers', () => {
  it('convex hull and signed distance', () => {
    const h = convexHull([[0, 0], [4, 0], [4, 4], [0, 4], [2, 2]]);
    expect(h.length).toBe(4);
    expect(hullDistance(h, 2, 1)).toBeCloseTo(1);
    expect(hullDistance(h, 5, 2)).toBeCloseTo(-1);
  });
});

describe('analyseExterior: geometric fallback', () => {
  it('outer ring is exterior, inner walls are not', () => {
    const { els } = house();
    const a = analyseExterior(els);
    expect(a.outerWalls).toEqual([0, 1, 2, 3]);
    expect(a.walls).toEqual([0, 1, 2, 3, 4, 5]);
    expect(a.info[4]).toEqual({ kind: 'wall', exterior: false, source: 'geometry' });
    expect(a.info[0]!.source).toBe('geometry');
  });
  it('an inner wall 0.3 m from the outer one stays inner at the default tolerance', () => {
    expect(analyseExterior(house().els).info[5]!.exterior).toBe(false);
  });
  it('roofs from the type, slabs, windows and doors by their wall, other classes none', () => {
    const a = analyseExterior(house().els, { hosts: [[8, 0], [9, 4]] });
    expect(a.roofs).toEqual([7]);
    expect(a.info[6]!.kind).toBe('slab');
    expect(a.info[6]!.exterior).toBe(false);
    expect(a.outerOpenings).toEqual([8]);
    expect(a.wallOpenings).toEqual([8, 9]);
    expect(a.info[10]).toEqual({ kind: 'none', exterior: false, source: 'none' });
  });
  it('openings without host data follow the exterior wall they sit in', () => {
    const a = analyseExterior(house().els);
    expect(a.outerOpenings).toEqual([8]);
    expect(a.info[8]!.source).toBe('geometry');
  });
  it('a slab with no type that is the top of the building is a roof', () => {
    nextId = 0;
    const els = [wall([0, 0, 0, 10, 3, 0.3]), wall([0, 0, 7.7, 10, 3, 8]), el('IfcSlab', [0, -0.3, 0, 10, 0, 8]), el('IfcSlab', [0, 3, 0, 10, 3.3, 8])];
    const a = analyseExterior(els);
    expect(a.roofs).toEqual([3]);
  });
  it('an upper storey is judged by its own outline', () => {
    nextId = 0;
    const els = [
      wall([0, 0, 0, 10, 3, 0.3], { storey: 0 }),
      wall([0, 0, 7.7, 10, 3, 8], { storey: 0 }),
      wall([0, 0, 0.3, 0.3, 3, 7.7], { storey: 0 }),
      wall([9.7, 0, 0.3, 10, 3, 7.7], { storey: 0 }),
      // upper storey set back 2 m from the west: its west wall is exterior, though it is inside the building's outline
      wall([2, 3, 0, 10, 6, 0.3], { storey: 1 }),
      wall([2, 3, 7.7, 10, 6, 8], { storey: 1 }),
      wall([2, 3, 0.3, 2.3, 6, 7.7], { storey: 1 }),
      wall([9.7, 3, 0.3, 10, 6, 7.7], { storey: 1 }),
      wall([5, 3, 0.3, 5.2, 6, 7.7], { storey: 1 }),
    ];
    const a = analyseExterior(els);
    expect(a.info[6]!.exterior).toBe(true);
    expect(a.info[8]!.exterior).toBe(false);
  });
});

describe('analyseExterior: IsExternal wins', () => {
  it('overrides the geometry in both directions', () => {
    const { els } = house();
    els[0]!.props = { 'Pset_WallCommon.IsExternal': false }; // an outer wall declared internal
    els[4]!.props = { 'Pset_WallCommon.IsExternal': true }; // an inner wall declared external
    const a = analyseExterior(els);
    expect(a.info[0]).toEqual({ kind: 'wall', exterior: false, source: 'property' });
    expect(a.info[4]).toEqual({ kind: 'wall', exterior: true, source: 'property' });
    expect(a.outerWalls).toEqual([1, 2, 3, 4]);
  });
  it('windows follow their host, slabs and coverings use their own property', () => {
    nextId = 0;
    const els = [
      wall([0, 0, 0, 10, 3, 0.3], { props: { 'Pset_WallCommon.IsExternal': false } }),
      el('IfcWindow', [2, 1, 0, 3, 2, 0.3], { props: { 'Pset_WindowCommon.IsExternal': true } }),
      el('IfcSlab', [0, 0, 0, 10, 0.2, 8], { props: { 'Pset_SlabCommon.IsExternal': true } }),
      el('IfcCovering', [0, 0, 0, 1, 1, 1], { props: { 'Attr.PredefinedType': 'ROOFING' } }),
      el('IfcCovering', [0, 0, 0, 1, 1, 1], { props: { 'Attr.PredefinedType': 'CEILING' } }),
      el('IfcRoof', [0, 3, 0, 10, 4, 8]),
    ];
    const a = analyseExterior(els, { hosts: [[1, 0]] });
    expect(a.outerOpenings).toEqual([]); // the host says internal
    expect(a.outerSlabs).toEqual([2]);
    expect(a.outerCoverings).toEqual([3]);
    expect(a.roofs).toEqual([5]);
  });
  it('curtain walls are walls', () => {
    nextId = 0;
    const a = analyseExterior([el('IfcCurtainWall', [0, 0, 0, 10, 3, 0.1], { props: { 'Pset_CurtainWallCommon.IsExternal': true } })]);
    expect(a.outerWalls).toEqual([0]);
  });
});

describe('exteriorOf', () => {
  it('caches per element array and takes hosts from the relations', () => {
    const { els } = house();
    const m = { elements: els, relations: { hosts: [[8, 0]] as Array<[number, number]> } };
    const a = exteriorOf(m);
    expect(exteriorOf(m)).toBe(a);
    expect(a.info[8]!.source).toBe('host');
    expect(exteriorOf({ elements: [...els] })).not.toBe(a);
  });
});

describe('real models', () => {
  const load = (n: string): { elements: ExteriorElement[]; relations: { hosts: Array<[number, number]> } } => JSON.parse(readFileSync(new URL(`../public/models/${n}.json`, import.meta.url).pathname, 'utf8'));
  it('fzk-haus: the eight Wand-Ext walls and no inner wall; both roof slabs', () => {
    const m = load('fzk-haus');
    const a = exteriorOf(m);
    const names = (ids: readonly number[]): string[] => ids.map((i) => (m.elements[i] as unknown as { name: string }).name);
    expect(names(a.outerWalls).every((n) => n.startsWith('Wand-Ext'))).toBe(true);
    expect(a.outerWalls.length).toBe(8);
    expect(names(a.roofs).sort()).toEqual(['Dach-1', 'Dach-2']);
    expect(a.outerOpenings.length).toBeGreaterThan(5);
  });
  it('process-plant: the IsExternal property decides', () => {
    const m = load('process-plant');
    const a = exteriorOf(m);
    expect(a.outerWalls.length).toBe(12);
    expect(a.info[a.walls.find((w) => !a.outerWalls.includes(w))!]!.source).toBe('property');
  });
});
