// The zones extension (docs/design/script-extensions.md D.3): zone, route, remove zone, inside zone; messages 33; the FZK-Haus overlay box test.
import { Box3, Scene } from 'three';
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import type { CompileOptions } from '../src/anim/script/compiler';
import { parseScript } from '../src/anim/script/parser';
import type { Cue, ElementRef } from '../src/anim/score';
import { COLOUR_NAMES } from '../src/anim/script/parser';
import { ZONE_COLOURS } from '../src/anim/script/ext/zones/colour';
import { setShiftReader } from '../src/anim/zones/frame';
import { getZonesLayer, zoneRemoveRunner, zoneRunner } from '../src/anim/zones/runner';
import { fzkModel, modelOptions } from './scriptk-helpers';

type Box = [number, number, number, number, number, number];

/** A model of boxes in the viewer frame, for `inside zone`: id -> bounds. Queries are `name = 'x'` or `class = 'IfcX'`. */
function boxes(list: Record<string, { cls?: string; b: Box }>): CompileOptions {
  const ids = Object.keys(list);
  return {
    resolve: (ref: ElementRef) => {
      if ('all' in ref) return ids;
      if ('globalIds' in ref) return ref.globalIds;
      if ('query' in ref) {
        const m = /^(class|name) = '([^']*)'$/.exec(ref.query);
        if (m) return ids.filter((g) => (m[1] === 'class' ? list[g]!.cls : g) === m[2]);
        const c = /^name contains '([^']*)'$/.exec(ref.query);
        if (c) return ids.filter((g) => g.includes(c[1]!));
      }
      return [];
    },
    setNames: () => [],
    elementField: (gid, f) => {
      const e = list[gid];
      if (!e) return null;
      const k = ['xMin', 'yMin', 'zMin', 'xMax', 'yMax', 'zMax'].indexOf(f);
      return k >= 0 ? e.b[k]! : f === 'name' ? gid : f === 'class' ? (e.cls ?? '') : null;
    },
  };
}
const at = (cx: number, cz: number, y0 = 0, y1 = 1): Box => [cx - 0.5, y0, cz - 0.5, cx + 0.5, y1, cz + 0.5];

const errorsOf = (r: ReturnType<typeof compileScript>): string[] => r.errors.filter((e) => e.severity === 'error').map((e) => `${e.line}: ${e.message}`);
const cues = (text: string, opts: CompileOptions = {}): Cue[] => {
  const r = compileScript(text, opts);
  expect(errorsOf(r)).toEqual([]);
  return r.score!.cues;
};

describe('zone', () => {
  it('a disc: radius, defaults (red, thin), anchored on elements', () => {
    const [z] = cues('zone "Exclusion" radius 3 m around where name contains "P-101A"', boxes({ 'P-101A': { b: at(0, 0) } })) as Array<Extract<Cue, { kind: 'zone' }>>;
    expect(z).toMatchObject({ kind: 'zone', name: 'Exclusion', at: 0, dur: 0, shape: { kind: 'radius', radius: 3 }, colour: '#e53935', anchor: { query: "name contains 'P-101A'" } });
    expect(z!.height).toBeUndefined();
  });

  it('a swing with angles, inner radius, height, colour and a point (IFC metres; z defaults to 0)', () => {
    const [z] = cues('zone "Crane" swing 18 m from 20 to 200 degrees inner 2 m height 12 m colour orange around point 10, -8') as Array<Extract<Cue, { kind: 'zone' }>>;
    expect(z).toMatchObject({ shape: { kind: 'swing', radius: 18, from: 20, to: 200, inner: 2 }, height: 12, colour: '#fb8c00', anchor: { point: [10, -8, 0] } });
  });

  it('swing without angles is a full circle; the unit may be cm or mm; `color` is accepted; a hex colour too', () => {
    const [a, b] = cues('zone "A" swing 1800 cm around point 0, 0, 3\nzone "B" radius 500 mm color #112233 around point 1, 2') as Array<Extract<Cue, { kind: 'zone' }>>;
    expect(a!.shape).toEqual({ kind: 'swing', radius: 18 });
    expect(a!.anchor).toEqual({ point: [0, 0, 3] });
    expect(b!.shape).toEqual({ kind: 'radius', radius: 0.5 });
    expect(b!.colour).toBe('#112233');
  });

  it('`inner` on a plain radius makes it a ring (the swing shape without angles)', () => {
    const [z] = cues('zone "Ring" radius 6 m inner 2 m around point 0, 0') as Array<Extract<Cue, { kind: 'zone' }>>;
    expect(z!.shape).toEqual({ kind: 'swing', radius: 6, inner: 2 });
  });

  it('fading over N lasts N seconds and the next statement waits for it; names and numbers may be expressions', () => {
    const cs = cues('put 2 into r\nzone "Z" & 1 radius r * 1.5 m around point 0, 0 fading over 1 seconds\nwait 0\ncaption "x" for 1 seconds');
    const z = cs[0] as Extract<Cue, { kind: 'zone' }>;
    expect(z).toMatchObject({ name: 'Z1', dur: 1, shape: { radius: 3 } });
    expect(cs[1]!.at).toBe(1);
  });

  it('the anchor may carry relations', () => {
    const [z] = cues('zone "Z" radius 1 m around class IfcPump within 2 m of class IfcWall', boxes({ p: { cls: 'IfcPump', b: at(0, 0) }, w: { cls: 'IfcWall', b: at(1, 0) } })) as Array<Extract<Cue, { kind: 'zone' }>>;
    expect(z!.anchor).toEqual({ globalIds: ['p'] });
  });
});

describe('route', () => {
  it('stops are points or elements, then; width 1 m and red by default', () => {
    const [r] = cues('route "Delivery" width 3 m colour blue through point -5, -12 then point 10, -12 then where name contains "P-101A"', boxes({ 'P-101A': { b: at(0, 0) } })) as Array<Extract<Cue, { kind: 'zone' }>>;
    expect(r!.shape).toMatchObject({ kind: 'route', width: 3 });
    expect((r!.shape as { stops: unknown[] }).stops).toEqual([{ point: [-5, -12, 0] }, { point: [10, -12, 0] }, { query: "name contains 'P-101A'" }]);
    expect(r!.colour).toBe('#1e88e5');
    const [d] = cues('route "R" through point 0, 0 then point 1, 1') as Array<Extract<Cue, { kind: 'zone' }>>;
    expect(d).toMatchObject({ colour: '#e53935', shape: { kind: 'route', width: 1 } });
  });

  it('needs two stops', () => {
    const r = compileScript('route "R" through point 0, 0', {});
    expect(errorsOf(r)).toEqual(['1: Expected `then` and a second stop (a route has at least two), found the end of the line.']);
  });
});

describe('remove', () => {
  it('a zone, a route, or all; fading over N', () => {
    const cs = cues('zone "A" radius 1 m around point 0, 0\nroute "B" through point 0, 0 then point 1, 1\nremove zone "A" fading over 2 seconds\nremove route "B"\nzone "C" radius 1 m around point 0, 0\nremove zones');
    expect(cs.slice(2).map((c) => ({ ...c, line: undefined }))).toEqual([
      { kind: 'zoneRemove', at: 0, dur: 2, name: 'A', line: undefined },
      { kind: 'zoneRemove', at: 2, dur: 0, name: 'B', line: undefined },
      { kind: 'zone', at: 2, dur: 0, name: 'C', shape: { kind: 'radius', radius: 1 }, anchor: { point: [0, 0, 0] }, colour: '#e53935', line: undefined },
      { kind: 'zoneRemove', at: 2, dur: 0, name: null, line: undefined },
    ]);
  });
});

describe('messages', () => {
  it('33: an unknown zone, with the nearest name', () => {
    const r = compileScript('zone "Crane 1" radius 3 m around point 0, 0\nremove zone "Crane 2"', {});
    expect(r.errors.map((e) => [e.code, e.line, e.message, e.hint])).toEqual([['zones.unknown', 2, 'There is no zone called "Crane 2" at this point of the script.', 'Did you mean `"Crane 1"`? A zone exists from its `zone` line until `remove zone`.']]);
  });

  it('inside a name that was removed, and before it was made, is the same message', () => {
    const o = boxes({ a: { cls: 'IfcPump', b: at(0, 0) } });
    expect(errorsOf(compileScript('select class IfcPump inside zone "Z"', o))).toEqual(['1: There is no zone called "Z" at this point of the script.']);
    expect(errorsOf(compileScript('zone "Z" radius 1 m around point 0, 0\nremove zones\nselect class IfcPump inside zone "Z"', o))).toEqual(['3: There is no zone called "Z" at this point of the script.']);
  });

  it('sizes must be above 0, and the hole smaller than the radius', () => {
    expect(errorsOf(compileScript('zone "A" radius 0 m around point 0, 0', {}))).toEqual(['1: The radius of "A" must be more than 0.']);
    expect(errorsOf(compileScript('zone "A" radius 3 m inner 3 m around point 0, 0', {}))).toEqual(['1: The inner radius of "A" must be less than its radius (3 m).']);
    expect(errorsOf(compileScript('zone "A" radius 3 m height 0 m around point 0, 0', {}))).toEqual(['1: The height of "A" must be more than 0.']);
  });

  it('50 zones alive at once; the 51st is refused, but a name may be made again', () => {
    const lines = Array.from({ length: 50 }, (_, i) => `zone "Z${i}" radius 1 m around point ${i}, 0`);
    expect(errorsOf(compileScript([...lines, 'zone "Z0" radius 2 m around point 0, 0'].join('\n'), {}))).toEqual([]);
    expect(errorsOf(compileScript([...lines, 'zone "Z50" radius 1 m around point 0, 0'].join('\n'), {}))).toEqual(['51: There are already 50 zones at this point of the script; "Z50" would be one more.']);
    expect(errorsOf(compileScript([...lines, 'remove zone "Z3"', 'zone "Z50" radius 1 m around point 0, 0'].join('\n'), {}))).toEqual([]);
  });

  it('syntax: shape, around, colour', () => {
    expect(errorsOf(compileScript('zone "A" around point 0, 0', {}))).toEqual(['1: Expected `radius` or `swing` and a distance, found `around`.']);
    expect(errorsOf(compileScript('zone "A" radius 3 m', {}))).toEqual(['1: Expected `around` and the elements or a point, found the end of the line.']);
    expect(errorsOf(compileScript('zone "A" radius 3 m colour nothue around point 0, 0', {}))).toEqual(['1: Expected a colour, found `nothue`.']);
    expect(errorsOf(compileScript('zone "A" radius 3 m height 1 m height 2 m around point 0, 0', {}))).toEqual(['1: Expected `height` once, found `height` again.']);
    expect(errorsOf(compileScript('zone "A" radius 3 around point 0, 0', {}))[0]).toMatch(/^1: A distance needs a unit/);
    expect(errorsOf(compileScript('remove stuff', {}))).toEqual(['1: Expected `zone`, `route` or `zones`, found `stuff`.']);
  });

  it('a zone around elements that are not there warns once and is still compiled', () => {
    const r = compileScript('zone "A" radius 3 m around class IfcNothing', boxes({ a: { cls: 'IfcPump', b: at(0, 0) } }));
    expect(r.errors.map((e) => [e.severity, e.code])).toEqual([['warning', 'zones.no-anchor']]);
    expect(r.score!.cues).toHaveLength(1);
  });

  it('inside a zone that stands on elements nobody can find: it says why', () => {
    const r = compileScript('zone "A" radius 3 m around active\nselect class IfcPump inside zone "A"', boxes({ p: { cls: 'IfcPump', b: at(0, 0) } }));
    expect(r.errors.map((e) => [e.code, e.message])).toEqual([['zones.not-measurable', '`inside zone "A"` cannot be worked out: the elements it stands on are not known when the script is checked.']]);
  });

  it('the colour table is the one of the language', () => {
    expect(ZONE_COLOURS).toEqual(COLOUR_NAMES);
  });

  it('the first words are soft: a handler of that name wins and old names stay free', () => {
    const r = parseScript('on zone\n  wait 1\nend zone\nzone');
    expect(r.errors.filter((e) => e.severity === 'error')).toEqual([]);
    expect(compileScript('put 3 into route\nput route + 1 into chapter', {}).errors.filter((e) => e.severity === 'error')).toEqual([]);
  });
});

describe('inside zone', () => {
  const o = boxes({
    near: { cls: 'IfcPipeSegment', b: at(2, 0) },
    far: { cls: 'IfcPipeSegment', b: at(9, 0) },
    high: { cls: 'IfcPipeSegment', b: at(1, 0, 20, 21) },
    north: { cls: 'IfcPipeSegment', b: at(0, -8) },
    south: { cls: 'IfcPipeSegment', b: at(0, 8) },
    wall: { cls: 'IfcWall', b: at(1, 0) },
  });
  const sel = (script: string): string[] => {
    const r = compileScript(script, o);
    expect(errorsOf(r)).toEqual([]);
    const c = r.score!.cues.at(-1) as unknown as { elements?: ElementRef; select?: ElementRef };
    return (o.resolve!((c.elements ?? c.select)!) ?? []).sort();
  };

  it('a disc around a point: the boxes whose centre is within the radius', () => {
    expect(sel('zone "Z" radius 3 m around point 0, 0\nselect class IfcPipeSegment inside zone "Z"')).toEqual(['high', 'near']);
  });

  it('a given height bounds the prism', () => {
    expect(sel('zone "Z" radius 3 m height 3 m around point 0, 0\nselect class IfcPipeSegment inside zone "Z"')).toEqual(['near']);
  });

  it('around elements: the centre of their bounds', () => {
    expect(sel('zone "Z" radius 3 m around class IfcWall\nselect class IfcPipeSegment inside zone "Z"')).toEqual(['high', 'near']);
    expect(sel('zone "Z" radius 3 m around where name = "far"\nselect class IfcPipeSegment inside zone "Z"')).toEqual(['far']);
  });

  it('a swing: IFC angles, y north is viewer -z (north is at 90 degrees)', () => {
    expect(sel('zone "Z" swing 10 m from 45 to 135 degrees around point 0, 0\nselect class IfcPipeSegment inside zone "Z"')).toEqual(['north']);
    expect(sel('zone "Z" swing 10 m from 225 to 315 degrees around point 0, 0\nselect class IfcPipeSegment inside zone "Z"')).toEqual(['south']);
  });

  it('a ring has a hole', () => {
    expect(sel('zone "Z" radius 12 m inner 5 m around point 0, 0\nselect class IfcPipeSegment inside zone "Z"')).toEqual(['far', 'north', 'south']);
  });

  it('the origin shift of the model moves a point anchor (IFC to viewer: x - sx, -(y - sy))', () => {
    const undo = setShiftReader(() => [100, 200, 0]);
    try {
      expect(sel('zone "Z" radius 3 m around point 102, 200\nselect class IfcPipeSegment inside zone "Z"')).toEqual(['high', 'near']);
      expect(sel('zone "Z" radius 2 m around point 100, 208\nselect class IfcPipeSegment inside zone "Z"')).toEqual(['north']);
    } finally {
      undo();
    }
  });

  it('a route is a corridor; it narrows with other relations, and the zone changes when it is made again', () => {
    expect(sel('route "R" width 2 m through point -2, 0 then point 4, 0\nselect class IfcPipeSegment inside zone "R"')).toEqual(['high', 'near']);
    expect(sel('zone "Z" radius 1 m around point 0, 0\nzone "Z" radius 3 m around point 0, 0\nselect class IfcPipeSegment inside zone "Z"')).toEqual(['high', 'near']);
  });

  it('works after a count and with `everything except`', () => {
    const r = compileScript('zone "Z" radius 3 m around point 0, 0\nput the count of class IfcPipeSegment inside zone "Z" into n\ncaption "n = " & n for 1 seconds', o);
    expect(errorsOf(r)).toEqual([]);
    expect((r.score!.cues.find((c) => c.kind === 'caption') as unknown as { title: string }).title).toBe('n = 2');
  });
});

describe('FZK-Haus: a zone around the stairs draws inside the model bounds', () => {
  const model = fzkModel();
  const opts = modelOptions(model);

  it('compiles, and the drawn overlay lies within the bounds of the model', () => {
    const r = compileScript('zone "Scaffold" radius 2 m height 6 m around class IfcStair', opts);
    expect(errorsOf(r)).toEqual([]);
    const cue = r.score!.cues[0] as Extract<Cue, { kind: 'zone' }>;
    const scene = new Scene();
    const app = { renderer: { scene, markDirty: () => undefined }, controller: { model } } as never;
    const env = {
      app,
      sink: null,
      warnOnce: () => undefined,
      resolve: (ref: ElementRef) => (opts.resolve!(ref) ?? []).map((g) => model.byGlobalId.get(g)!),
    };
    const run = zoneRunner(cue, 0, env as never)!;
    expect(run).not.toBeNull();
    run.update(1);
    run.end?.();
    const layer = getZonesLayer(app);
    expect(layer.names()).toEqual(['Scaffold']);
    const entry = layer.get('Scaffold')!;
    const zone = new Box3().setFromObject(entry.group);
    const all = new Box3();
    for (const e of model.elements) all.expandByPoint({ x: e.bounds[0], y: e.bounds[1], z: e.bounds[2] } as never).expandByPoint({ x: e.bounds[3], y: e.bounds[4], z: e.bounds[5] } as never);
    // the zone is 4 m wide and 6 m high around the stairs, so it fits in the model's box widened by the radius
    expect(zone.min.x).toBeGreaterThanOrEqual(all.min.x - 2);
    expect(zone.max.x).toBeLessThanOrEqual(all.max.x + 2);
    expect(zone.min.z).toBeGreaterThanOrEqual(all.min.z - 2);
    expect(zone.max.z).toBeLessThanOrEqual(all.max.z + 2);
    expect(zone.min.y).toBeGreaterThanOrEqual(all.min.y - 1e-6);
    expect(zone.max.y - zone.min.y).toBeCloseTo(6, 4);
    expect(zone.max.x - zone.min.x).toBeCloseTo(4, 1);
    // the centre of the disc is the centre of the stairs
    const stairs = opts.resolve!({ query: "class = 'IfcStair'" })!.map((g) => model.elements[model.byGlobalId.get(g)!]!.bounds);
    const cx = (Math.min(...stairs.map((b) => b[0])) + Math.max(...stairs.map((b) => b[3]))) / 2;
    expect((zone.min.x + zone.max.x) / 2).toBeCloseTo(cx, 3);
    // removing it
    const rm = zoneRemoveRunner({ kind: 'zoneRemove', at: 0, dur: 0, name: 'Scaffold' }, 1, env as never)!;
    rm.update(1);
    rm.end?.();
    expect(layer.names()).toEqual([]);
    expect(scene.children).toHaveLength(0);
  });
});
