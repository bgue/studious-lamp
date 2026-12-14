// See-through mode: targets, selection, the controller look, the preset/params/registry/script wiring. The exterior module has tests/exterior.test.ts.
import { describe, expect, it } from 'vitest';
import { createRenderState } from '../src/algo';
import { compileScript } from '../src/anim/script/compiler';
import { XrayController, defaultSettings } from '../src/controller';
import { analyseExterior } from '../src/model/exterior';
import type { ExteriorElement } from '../src/model/exterior';
import { SEE_THROUGH_DEFAULTS, ghostedElements, mergeSeeThrough, seeThroughLook, seeThroughNote } from '../src/model/seeThrough';
import { settingsRegistry } from '../src/settings/registry';
import { FLAG_FOCUS, FLAG_SELECTED } from '../src/types';
import { makeScene } from './boxProvider';

const els: ExteriorElement[] = [
  { id: 0, ifcClass: 'IfcWall', bounds: [0, 0, 0, 10, 3, 0.3], storey: 0 },
  { id: 1, ifcClass: 'IfcWall', bounds: [0, 0, 7.7, 10, 3, 8], storey: 0 },
  { id: 2, ifcClass: 'IfcWall', bounds: [0, 0, 0.3, 0.3, 3, 7.7], storey: 0 },
  { id: 3, ifcClass: 'IfcWall', bounds: [9.7, 0, 0.3, 10, 3, 7.7], storey: 0 },
  { id: 4, ifcClass: 'IfcWall', bounds: [0.3, 0, 3.85, 9.7, 3, 4.15], storey: 0 },
  { id: 5, ifcClass: 'IfcSlab', bounds: [0, 3, 0, 10, 3.3, 8], storey: 0, props: { 'Attr.PredefinedType': 'ROOF' } },
  { id: 6, ifcClass: 'IfcWindow', bounds: [2, 1, 0, 3, 2, 0.3], storey: 0 },
  { id: 7, ifcClass: 'IfcDoor', bounds: [5.5, 0, 3.85, 6.5, 2.1, 4.15], storey: 0 },
  { id: 8, ifcClass: 'IfcPump', bounds: [4, 0, 5, 5, 1, 6], storey: 0 },
];
const a = analyseExterior(els);
const ids = (m: Uint8Array): number[] => [...m].flatMap((v, i) => (v ? [i] : []));
const none = new Set<number>();

describe('targets', () => {
  it('outer-walls: the outer ring and its windows, not the inner wall, the door in it, the roof or the pump', () => {
    expect(ids(ghostedElements(9, a, { target: 'outer-walls', includeOpenings: true }, none))).toEqual([0, 1, 2, 3, 6]);
    expect(ids(ghostedElements(9, a, { target: 'outer-walls', includeOpenings: false }, none))).toEqual([0, 1, 2, 3]);
  });
  it('shell adds the roof', () => {
    expect(ids(ghostedElements(9, a, { target: 'shell', includeOpenings: true }, none))).toEqual([0, 1, 2, 3, 5, 6]);
  });
  it('all-walls: every wall and every window and door in a wall', () => {
    expect(ids(ghostedElements(9, a, { target: 'all-walls', includeOpenings: true }, none))).toEqual([0, 1, 2, 3, 4, 6, 7]);
  });
  it('all-but-selection ghosts everything except the protected ids; the other targets keep a selected element solid', () => {
    expect(ids(ghostedElements(9, a, { target: 'all-but-selection', includeOpenings: true }, new Set([8, 4])))).toEqual([0, 1, 2, 3, 5, 6, 7]);
    expect(ids(ghostedElements(9, a, { target: 'outer-walls', includeOpenings: true }, new Set([0])))).toEqual([1, 2, 3, 6]);
  });
});

describe('the note for a target that finds little', () => {
  it('says so with a hint under 1 % of the model, or under 20 elements that are also under 10 % of it', () => {
    expect(seeThroughNote(26, 3407, 'outer-walls')?.text).toBe('Only 26 elements found as outer walls. Try Shell or All walls.'); // 0.8 %
    const few = seeThroughNote(10, 3407, 'outer-walls', { IfcWall: 10 });
    expect(few?.text).toBe('Only 10 elements found as outer walls. Try Shell or All walls.');
    expect(few?.detail).toContain('10 IfcWall');
    expect(seeThroughNote(1, 3407, 'outer-walls')?.text).toMatch(/^Only 1 element found/);
    expect(seeThroughNote(0, 500, 'shell')?.text).toBe('Nothing found as the shell. Try All walls.');
  });
  it('is silent when there is enough, for all-but-selection, and for a tiny model that is ghosted whole', () => {
    expect(seeThroughNote(120, 3000, 'outer-walls')).toBeNull();
    expect(seeThroughNote(30, 3000, 'outer-walls')).toBeNull(); // 1 %
    expect(seeThroughNote(0, 3000, 'all-but-selection')).toBeNull();
    expect(seeThroughNote(8, 10, 'outer-walls')).toBeNull();
    expect(seeThroughNote(17, 82, 'outer-walls')).toBeNull(); // fzk-haus: 21 %
    expect(seeThroughNote(15, 100, 'outer-walls')).toBeNull();
    expect(seeThroughNote(15, 400, 'outer-walls')?.text).toMatch(/^Only 15 elements/);
    expect(seeThroughNote(25, 5000, 'shell')?.text).toMatch(/Only 25 elements/); // 0.5 %
  });
  it('lists the classes by count in the detail', () => {
    const n = seeThroughNote(3, 1000, 'all-walls', new Map([['IfcDoor', 1], ['IfcWall', 2]]));
    expect(n?.detail).toContain('2 IfcWall, 1 IfcDoor');
  });
});

describe('settings values', () => {
  it('merge clamps numbers, rejects unknown keys and bad values', () => {
    const c = { ...SEE_THROUGH_DEFAULTS };
    expect(mergeSeeThrough(c, { opacity: 0, desaturate: 3, target: 'shell', enabled: true })).toEqual([]);
    expect(c).toMatchObject({ opacity: 0.05, desaturate: 1, target: 'shell', enabled: true });
    expect(mergeSeeThrough(c, { target: 'bogus', opacity: 'x', other: 1 })).toEqual(['seeThrough.target', 'seeThrough.opacity', 'seeThrough.other']);
    expect(mergeSeeThrough(c, 5)).toEqual(['seeThrough']);
  });
  it('the registry has the five settings with the spec ranges, user scope, film blendable numbers', () => {
    const d = (p: string) => settingsRegistry.get(p)!;
    expect(d('view.seeThrough.target')).toMatchObject({ kind: 'enum', default: 'outer-walls', scope: 'user', values: ['outer-walls', 'shell', 'all-walls', 'all-but-selection'] });
    expect(d('view.seeThrough.opacity')).toMatchObject({ kind: 'number', default: 0.2, min: 0.05, max: 1, scope: 'user', blend: true });
    expect(d('view.seeThrough.desaturate')).toMatchObject({ kind: 'number', default: 0.8, min: 0, max: 1, scope: 'user', blend: true });
    expect(d('view.seeThrough.includeOpenings')).toMatchObject({ kind: 'boolean', default: true });
    expect(d('view.seeThrough.enabled').default).toBe(false);
  });
});

describe('script', () => {
  it('mode see-through, seethrough and see through compile to the preset; set reaches the registry path', () => {
    for (const w of ['see-through', 'seethrough', 'SEE THROUGH']) {
      const r = compileScript(`mode ${w}`);
      expect(r.errors, w).toEqual([]);
      expect(r.score!.cues[0]).toMatchObject({ kind: 'preset', id: 'see-through' });
    }
    const r = compileScript('set view.seeThrough.opacity to 0.3', { settings: settingsRegistry as never });
    expect(r.errors.filter((e) => e.severity === 'error')).toEqual([]);
    expect(r.score!.cues[0]).toMatchObject({ kind: 'param', path: 'seeThrough.opacity', to: 0.3 });
  });
});

describe('controller look', () => {
  const scene = makeScene(
    [
      { cls: 'IfcWall', box: [0, 0, 0, 10, 3, 0.3], storey: 0, name: 'outer' },
      { cls: 'IfcWall', box: [0, 0, 3, 10, 3, 3.3], storey: 0, name: 'inner' },
    ],
    { storeys: [{ id: 0, name: 'L0', elevation: 0 }] },
  );
  const mk = () => {
    const state = createRenderState(2);
    state.color.set([0.9, 0.2, 0.2, 0.2, 0.9, 0.2]);
    scene.model.elements[0]!.color = [0.9, 0.2, 0.2, 1];
    scene.model.elements[1]!.color = [0.2, 0.9, 0.2, 1];
    const settings = defaultSettings();
    settings.xray = false;
    return { state, ctl: new XrayController(scene.model, scene.geometry, state, settings) };
  };
  it('caps alpha and desaturates only the ghosted element, with x-ray off, and restores both', () => {
    const { state, ctl } = mk();
    ctl.settle();
    const alpha = new Float32Array([0.2, 1]);
    ctl.setSeeThrough({ alpha, desaturate: 1 });
    ctl.settle();
    expect(state.alpha[0]).toBeCloseTo(0.2);
    expect(state.alpha[1]).toBe(1);
    // fully desaturated: the channels are within the cool tint of each other, and not the original red
    const [r, g, b] = [state.color[0]!, state.color[1]!, state.color[2]!];
    expect(Math.abs(r - g)).toBeLessThan(0.1);
    expect(b).toBeGreaterThan(r);
    expect([state.color[3], state.color[4], state.color[5]].map((v) => +v!.toFixed(2))).toEqual([0.2, 0.9, 0.2]);
    ctl.setSeeThrough(null);
    ctl.settle();
    expect(state.alpha[0]).toBe(1);
    expect([state.color[0], state.color[1], state.color[2]].map((v) => +v!.toFixed(2))).toEqual([0.9, 0.2, 0.2]);
  });
  it('a selected element goes through the focus pass in See-through (in front of the walls that stay solid), and loses it on deselect or when the mode ends', () => {
    const { state, ctl } = mk();
    ctl.setSelection([1]);
    ctl.settle();
    expect(state.flags[1]! & FLAG_FOCUS).toBe(0); // plain solid view: selected, not in front
    expect(state.flags[1]! & FLAG_SELECTED).toBe(FLAG_SELECTED);
    ctl.setSeeThrough({ alpha: new Float32Array([0.2, 1]), desaturate: 0.8 });
    ctl.settle();
    expect(state.flags[1]! & FLAG_FOCUS).toBe(FLAG_FOCUS);
    expect(state.flags[1]! & FLAG_SELECTED).toBe(FLAG_SELECTED);
    expect(state.flags[0]! & FLAG_FOCUS).toBe(0);
    expect(state.alpha[1]).toBe(1); // solid, never ghosted
    ctl.setSelection([0]);
    ctl.settle();
    expect(state.flags[1]! & FLAG_FOCUS).toBe(0);
    expect(state.flags[0]! & FLAG_FOCUS).toBe(FLAG_FOCUS);
    ctl.setSeeThrough(null);
    ctl.settle();
    expect(state.flags[0]! & FLAG_FOCUS).toBe(0);
    expect(state.flags[0]! & FLAG_SELECTED).toBe(FLAG_SELECTED);
  });
  it('desaturate 0 keeps the colour; look is null for an empty mask', () => {
    const { state, ctl } = mk();
    ctl.setSeeThrough({ alpha: new Float32Array([0.5, 1]), desaturate: 0 });
    ctl.settle();
    expect(state.alpha[0]).toBeCloseTo(0.5);
    expect(+state.color[0]!.toFixed(2)).toBe(0.9);
    expect(seeThroughLook(new Uint8Array(3), SEE_THROUGH_DEFAULTS)).toBeNull();
    expect(seeThroughLook(new Uint8Array([0, 1]), { opacity: 0.2, desaturate: 0.8 })!.alpha[1]).toBeCloseTo(0.2);
  });
});
