import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { analyseExterior, convexHull, exteriorOf, hullDistance, isExternalProperty } from '../src/model/exterior';
import type { Box6, ExteriorElement } from '../src/model/exterior';
import { ghostedElements } from '../src/model/seeThrough';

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

describe('facade pieces', () => {
  const proxy = (b: Box6, extra: Partial<ExteriorElement> = {}): ExteriorElement => el('IfcBuildingElementProxy', b, extra);

  /** A 20 x 10 building with no walls at all: its facade is proxy mullions and panels in a ring, plus furniture proxies inside. */
  function curtainBox(): { els: ExteriorElement[]; ring: number[]; inner: number[]; far: number } {
    nextId = 0;
    const els: ExteriorElement[] = [];
    const ring: number[] = [];
    const add = (e: ExteriorElement, into?: number[]): void => { els.push(e); into?.push(e.id); };
    for (let x = 0; x < 20; x += 2) {
      add(proxy([x, 0, 0, x + 2, 3, 0.1]), ring); // south face
      add(proxy([x, 0, 9.9, x + 2, 3, 10]), ring); // north face
    }
    for (let z = 0; z < 10; z += 2) {
      add(proxy([0, 0, z, 0.1, 3, z + 2]), ring); // west face
      add(proxy([19.9, 0, z, 20, 3, z + 2]), ring); // east face
    }
    const inner: number[] = [];
    add(proxy([8, 0, 4, 9, 1, 5]), inner); // a desk
    add(proxy([3, 0, 1, 4, 1.5, 2]), inner); // a cabinet one metre from the glass
    add(el('IfcSlab', [0, -0.3, 0, 20, 0, 10], { props: { 'Attr.PredefinedType': 'FLOOR' } }));
    add(proxy([60, 0, 60, 61, 2, 61])); // a survey marker far off
    return { els, ring, inner, far: els.length - 1 };
  }

  it('a facade of proxies is the outside; the furniture inside and a far marker are not', () => {
    const { els, ring, inner, far } = curtainBox();
    const a = analyseExterior(els);
    expect(a.outerFacade).toEqual(ring);
    expect(a.facade.length).toBe(ring.length + inner.length + 1);
    for (const i of inner) expect(a.info[i]!.exterior).toBe(false);
    expect(a.info[far]!.exterior).toBe(false);
    expect(a.info[ring[0]!]).toEqual({ kind: 'facade', exterior: true, source: 'geometry' });
    expect(a.outerWalls).toEqual([]);
  });

  it('the far marker does not stretch the outline', () => {
    const { els } = curtainBox();
    const a = analyseExterior(els);
    const xs = a.footprint.map((p) => p[0]);
    expect(Math.max(...xs)).toBeLessThan(30);
  });

  it('see-through ghosts the facade with outer walls and with the shell', () => {
    const { els, ring } = curtainBox();
    const a = analyseExterior(els);
    for (const target of ['outer-walls', 'shell'] as const) {
      const mask = ghostedElements(els.length, a, { target, includeOpenings: true }, new Set());
      const ghosted = els.filter((_, i) => mask[i]).map((e) => e.id);
      expect(ghosted).toEqual(expect.arrayContaining(ring));
      expect(ghosted.length).toBe(ring.length + (target === 'shell' ? 1 : 0)); // the shell also takes the one slab, the roof of this box
    }
  });

  it('a recessed facade inside a wider convex outline is still found (glass behind end volumes)', () => {
    nextId = 0;
    const els: ExteriorElement[] = [];
    // end volumes make the hull 30 wide and 12 deep; the glass runs 4 m inside the ends, 1 m back from the hull's long edges
    els.push(el('IfcBuildingElementPart', [-15, 0, -6, -11, 3, 6]));
    els.push(el('IfcBuildingElementPart', [11, 0, -6, 15, 3, 6]));
    const glass: number[] = [];
    for (let x = -11; x < 11; x += 2) {
      for (const z of [-5, 5]) { const e = el('IfcBuildingElementProxy', [x, 0, z - 0.05, x + 2, 3, z + 0.05]); els.push(e); glass.push(e.id); }
    }
    const desk = el('IfcBuildingElementProxy', [-1, 0, -1, 1, 1, 1]);
    els.push(desk);
    const a = analyseExterior(els);
    expect(a.outerFacade).toEqual(expect.arrayContaining(glass));
    expect(a.info[desk.id]!.exterior).toBe(false);
  });

  it('IsExternal on a piece wins, both ways', () => {
    const { els, ring, inner } = curtainBox();
    els[ring[0]!] = { ...els[ring[0]!]!, props: { 'Pset_BuildingElementProxyCommon.IsExternal': false } };
    els[inner[0]!] = { ...els[inner[0]!]!, props: { 'Pset_BuildingElementProxyCommon.IsExternal': true } };
    const a = analyseExterior(els);
    expect(a.info[ring[0]!]).toEqual({ kind: 'facade', exterior: false, source: 'property' });
    expect(a.info[inner[0]!]!.exterior).toBe(true);
  });

  it('aggregated parts follow their parent', () => {
    nextId = 0;
    const { els: h } = house();
    // a curtain wall (id 11) in the middle of the house is interior, with a glass part (12) that sits on the south wall line; the part follows
    // the parent, not its own geometry. Another part (13) of the south wall (0) sits mid-room and still follows the exterior wall.
    const parent = el('IfcCurtainWall', [2, 0, 5.5, 4, 3, 5.6]);
    const glassOnLine = el('IfcPlate', [2.2, 0, 0.05, 3.8, 3, 0.15]);
    const partOfSouth = el('IfcBuildingElementPart', [4, 0, 5, 4.5, 1, 5.5]);
    const els = [...h, parent, glassOnLine, partOfSouth];
    const plain = analyseExterior(els);
    expect(plain.info[glassOnLine.id]!.exterior).toBe(true); // by geometry alone
    expect(plain.info[partOfSouth.id]!.exterior).toBe(false);
    const a = analyseExterior(els, { parts: [[glassOnLine.id, parent.id], [partOfSouth.id, 0]] });
    expect(a.info[parent.id]).toEqual({ kind: 'wall', exterior: false, source: 'geometry' });
    expect(a.info[glassOnLine.id]).toEqual({ kind: 'facade', exterior: false, source: 'host' });
    expect(a.info[partOfSouth.id]).toEqual({ kind: 'facade', exterior: true, source: 'host' });
    expect(a.outerFacade).toEqual([partOfSouth.id]);
  });

  it('parts of a roof are roofs', () => {
    nextId = 0;
    const { els: h } = house();
    const part = el('IfcBuildingElementPart', [1, 3, 1, 3, 3.1, 3]);
    const a = analyseExterior([...h, part], { parts: [[part.id, 7]] });
    expect(a.roofs).toContain(part.id);
    expect(a.outerFacade).not.toContain(part.id);
  });

  it('an unhosted window on a facade piece or on the outline is outside, one in the middle is not', () => {
    const { els, ring } = curtainBox();
    const win = el('IfcWindow', [4, 1, -0.05, 5, 2, 0.15]);
    const mid = el('IfcWindow', [9, 1, 4.4, 10, 2, 4.6]);
    const a = analyseExterior([...els, win, mid]);
    expect(a.info[win.id]!.exterior).toBe(true);
    expect(a.info[mid.id]!.exterior).toBe(false);
    expect(ring.length).toBeGreaterThan(0);
  });

  it('walls: the outer walls of a house stay the same when facade pieces are added around it', () => {
    const { els } = house();
    const base = analyseExterior(els).outerWalls;
    // a sun-shade fin 0.5 m outside the south wall must not take the wall off the outline
    const fin = el('IfcMember', [0, 2.8, -0.5, 10, 3, 0]);
    expect(analyseExterior([...els, fin]).outerWalls).toEqual(base);
  });

  it('a model with no walls or slabs still gets an outline from its largest group of pieces', () => {
    nextId = 0;
    const els = [proxy([0, 0, 0, 10, 3, 0.1]), proxy([0, 0, 9.9, 10, 3, 10]), proxy([0, 0, 0, 0.1, 3, 10]), proxy([9.9, 0, 0, 10, 3, 10]), proxy([4, 0, 4, 5, 1, 5])];
    const a = analyseExterior(els);
    expect(a.footprint.length).toBeGreaterThanOrEqual(4);
    expect(a.outerFacade).toEqual([0, 1, 2, 3]);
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
