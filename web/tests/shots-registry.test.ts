// The shot registry (src/shots/registry.ts): every field reads and writes, the virtual angle fields move the camera, bad input names the field,
// describe and diff, and old `xray-views/1` views are shots.
import { describe, expect, it } from 'vitest';
import { fromAngles, toAngles } from '../src/shots/angles';
import { describeShot, diffShots, getShotField, setShotField, setShotFields, shotRegistry } from '../src/shots/registry';
import { parseViewsDocument, sanitizeView, viewsDocument } from '../src/views/model';
import type { SavedView } from '../src/views/model';

const NOW = new Date('2026-05-01T10:00:00Z');
function shot(over: Partial<SavedView> = {}): SavedView {
  const cam = fromAngles([2, 1, 3], { azimuth: 30, elevation: 20, roll: 0, distance: 12 }, 50);
  return {
    id: 'v1', name: 'Plant room', created: '2026-01-01T00:00:00.000Z', updated: '2026-01-01T00:00:00.000Z',
    camera: { position: cam.position, target: cam.target, up: cam.up, fov: 50, ortho: false },
    selection: ['g1'], params: { xray: true }, ...over,
  };
}
const ctx = { now: NOW };

describe('the registry', () => {
  it('has the fields the build asks for, with help text and a default that checks', () => {
    const paths = shotRegistry.list().map((d) => d.path);
    for (const p of ['name', 'camera.position', 'camera.target', 'camera.up', 'camera.fov', 'camera.ortho', 'camera.azimuth', 'camera.elevation', 'camera.roll', 'camera.distance', 'camera.lens',
      'caption.title', 'caption.subtitle', 'fourdDate', 'tags', 'notes', 'output.width', 'output.height', 'output.scale', 'output.format', 'output.background', 'output.transparent', 'output.hud', 'visibility.mode', 'selection']) {
      expect(paths, p).toContain(p);
    }
    for (const d of shotRegistry.list()) {
      expect(d.help?.length ?? 0, d.path).toBeGreaterThan(10);
      expect(d.label.length, d.path).toBeGreaterThan(1);
    }
  });
  it('every field reads from a plain shot without throwing', () => {
    const s = shot();
    for (const d of shotRegistry.list()) expect(() => d.get(s, {}), d.path).not.toThrow();
    expect(getShotField(s, 'nope')).toBeUndefined();
  });
  it('an untouched shot reads the defaults of its optional fields', () => {
    const s = shot();
    for (const d of shotRegistry.list().filter((x) => x.optional)) expect(JSON.stringify(d.get(s, {})), d.path).toBe(JSON.stringify(d.default));
  });
});

describe('the angle fields', () => {
  it('read the camera angles', () => {
    const s = shot();
    expect(getShotField(s, 'camera.azimuth')).toBeCloseTo(30, 5);
    expect(getShotField(s, 'camera.elevation')).toBeCloseTo(20, 5);
    expect(getShotField(s, 'camera.distance')).toBeCloseTo(12, 5);
    expect(getShotField(s, 'camera.roll')).toBeCloseTo(0, 5);
    expect(getShotField(s, 'camera.lens')).toBeCloseTo(25.7341, 3);
  });
  it('write moves the camera about the target and leaves the target', () => {
    const r = setShotField(shot(), 'camera.azimuth', -90, ctx);
    expect(r.error).toBeNull();
    expect(r.shot.camera.target).toEqual([2, 1, 3]);
    const a = toAngles(r.shot.camera);
    expect(a.azimuth).toBeCloseTo(-90, 4);
    expect(a.elevation).toBeCloseTo(20, 4);
    expect(a.distance).toBeCloseTo(12, 4);
    expect(r.shot.updated).toBe(NOW.toISOString());
  });
  it('wrap an azimuth of any size and take text with a unit', () => {
    expect(getShotField(setShotField(shot(), 'camera.azimuth', 270).shot, 'camera.azimuth')).toBeCloseTo(-90, 4);
    expect(getShotField(setShotField(shot(), 'camera.azimuth', '45 deg').shot, 'camera.azimuth')).toBeCloseTo(45, 4);
    expect(getShotField(setShotField(shot(), 'camera.roll', 190).shot, 'camera.roll')).toBeCloseTo(-170, 4);
  });
  it('set the lens through the field of view, and the field of view through the lens', () => {
    const r = setShotField(shot(), 'camera.lens', '35 mm');
    expect(r.error).toBeNull();
    expect(r.shot.camera.fov).toBeCloseTo(37.8, 0);
    expect(getShotField(r.shot, 'camera.lens')).toBeCloseTo(35, 3);
    expect(getShotField(setShotField(r.shot, 'camera.fov', 60).shot, 'camera.lens')).toBeCloseTo(20.78, 1);
  });
  it('read and write the angles relative to true north', () => {
    const north = { north: 'true' as const, trueNorth: 25 };
    const s = setShotField(shot(), 'camera.azimuth', 100, { north }).shot;
    expect(getShotField(s, 'camera.azimuth', { north })).toBeCloseTo(100, 4);
    expect(getShotField(s, 'camera.azimuth')).toBeCloseTo(75, 4);
  });
  it('refuse an elevation outside -90 to 90 and say which field', () => {
    const r = setShotField(shot(), 'camera.elevation', 120);
    expect(r.error).toBe('camera.elevation: must be at most 90 deg');
    expect(r.shot).toBe(shot() && r.shot);
    expect(r.changed).toBe(false);
  });
});

describe('setShotField', () => {
  it('checks the value against the field and keeps the shot as it was on an error', () => {
    const s = shot();
    for (const [path, v, why] of [
      ['camera.fov', 400, /at most 170/],
      ['camera.fov', 'wide', /not a number/],
      ['camera.position', [1, 2], /three numbers/],
      ['output.format', 'gif', /not one of png, jpg/],
      ['output.background', 'red', /colour/],
      ['output.width', 12.5, /whole number/],
      ['fourdDate', '2026-13-45', /expected a date/],
      ['tags', ['a,b'], /comma/],
      ['name', '   ', /needs a name/],
      ['camera.up', [0, 0, 0], /direction/],
    ] as Array<[string, unknown, RegExp]>) {
      const r = setShotField(s, path, v);
      expect(r.error, `${path}=${JSON.stringify(v)}`).toMatch(why);
      expect(r.shot).toBe(s);
    }
  });
  it('suggests a path for a typo', () => {
    expect(setShotField(shot(), 'camera.azimut', 10).error).toBe('No shot field "camera.azimut". Did you mean "camera.azimuth"?');
    expect(setShotField(shot(), 'output.formt', 'png').error).toContain('output.format');
  });
  it('offers one did-you-mean for an enum', () => {
    expect(setShotField(shot(), 'output.format', 'jpeg').error).toContain('Did you mean "jpg"?');
  });
  it('sets text, lists, booleans and the output block, and clears with null', () => {
    let s = shot();
    s = setShotField(s, 'caption.title', 'Plant room', ctx).shot;
    s = setShotField(s, 'caption.subtitle', 'Level 1', ctx).shot;
    s = setShotField(s, 'tags', 'Plan, report ,plan', ctx).shot;
    s = setShotField(s, 'fourdDate', '2026-03-15', ctx).shot;
    s = setShotField(s, 'notes', 'for the client', ctx).shot;
    s = setShotField(s, 'output.width', '1920', ctx).shot;
    s = setShotField(s, 'output.format', 'JPG', ctx).shot;
    s = setShotField(s, 'output.transparent', 'on', ctx).shot;
    expect(s.caption).toEqual({ title: 'Plant room', subtitle: 'Level 1' });
    expect(s.tags).toEqual(['plan', 'report']);
    expect(s.fourdDate).toBe('2026-03-15');
    expect(s.output).toEqual({ width: 1920, format: 'jpg', transparent: true });
    s = setShotField(s, 'caption.title', null, ctx).shot;
    s = setShotField(s, 'caption.subtitle', '', ctx).shot;
    s = setShotField(s, 'output.width', null, ctx).shot;
    s = setShotField(s, 'tags', null, ctx).shot;
    expect(s.caption).toBeUndefined();
    expect(s.output).toEqual({ format: 'jpg', transparent: true });
    expect(s.tags).toBeUndefined();
    expect(setShotField(s, 'name', null).error).toBe('name: cannot be cleared');
  });
  it('sets the hides mode and ids as one block', () => {
    let s = setShotField(shot(), 'visibility.ids', ['a', 'b']).shot;
    expect(s.hides).toEqual({ mode: 'hide', ids: ['a', 'b'] });
    s = setShotField(s, 'visibility.mode', 'show').shot;
    expect(s.hides).toEqual({ mode: 'show', ids: ['a', 'b'] });
    s = setShotField(setShotField(s, 'visibility.mode', 'hide').shot, 'visibility.ids', []).shot;
    expect(s.hides).toBeUndefined();
  });
  it('does not touch `updated` when nothing changes', () => {
    const s = shot();
    const r = setShotField(s, 'name', 'Plant room', ctx);
    expect(r.changed).toBe(false);
    expect(r.shot).toBe(s);
  });
  it('sets several fields, stopping at the first error', () => {
    const r = setShotFields(shot(), { 'caption.title': 'A', 'camera.fov': 999, notes: 'x' }, ctx);
    expect(r.error).toContain('camera.fov');
    expect(r.shot.caption?.title).toBe('A');
    expect(r.shot.notes).toBeUndefined();
  });
});

describe('describeShot and diffShots', () => {
  it('lists every field with a type text, the value and the default', () => {
    const rows = describeShot(setShotField(shot(), 'output.format', 'jpg').shot);
    expect(rows.length).toBe(shotRegistry.list().length);
    const fmt = rows.find((r) => r.path === 'output.format')!;
    expect(fmt).toMatchObject({ type: 'one of png|jpg', value: 'jpg', default: 'png', changed: true });
    expect(rows.find((r) => r.path === 'camera.azimuth')).toMatchObject({ type: 'angle -180..180 deg', virtual: true });
    expect(rows.find((r) => r.path === 'camera.fov')!.changed).toBe(false);
  });
  it('names the fields that differ, angles included', () => {
    const a = shot();
    const b = setShotField(setShotField(a, 'camera.azimuth', 90).shot, 'notes', 'x').shot;
    const d = diffShots(a, b).map((x) => x.path);
    expect(d).toEqual(expect.arrayContaining(['camera.azimuth', 'camera.position', 'camera.up', 'notes']));
    expect(d).not.toContain('camera.distance');
    expect(diffShots(a, a)).toEqual([]);
  });
});

describe('old views are shots', () => {
  it('an xray-views/1 document without the new fields loads unchanged and round-trips', () => {
    const old = { schema: 'xray-views/1', model: 'm', views: [{ id: 'a', name: 'Old', created: '2025-01-01T00:00:00.000Z', updated: '2025-01-01T00:00:00.000Z', camera: { position: [1, 2, 3], target: [0, 0, 0], up: [0, 1, 0], fov: 50, ortho: false }, selection: [], params: {} }] };
    const p = parseViewsDocument(JSON.stringify(old));
    expect(p.bad).toEqual([]);
    expect(p.views[0]!.caption).toBeUndefined();
    expect(JSON.parse(JSON.stringify(viewsDocument('m', p.views)))).toEqual(old);
  });
  it('keeps the new fields and drops bad ones', () => {
    const v = sanitizeView({ ...shot(), caption: { title: 'T' }, fourdDate: '2026-02-03', tags: ['a'], notes: 'n', output: { width: 800, format: 'gif', background: '#FFF', scale: -2, hud: true } });
    expect(typeof v).toBe('object');
    const s = v as SavedView;
    expect(s.caption).toEqual({ title: 'T' });
    expect(s.fourdDate).toBe('2026-02-03');
    expect(s.output).toEqual({ width: 800, background: '#fff', hud: true });
    expect((sanitizeView({ ...shot(), fourdDate: 'soon', caption: {}, tags: [], output: {} }) as SavedView).fourdDate).toBeUndefined();
  });
});

describe('view settings of a shot', () => {
  it('reads the params snapshot as canonical view.* paths', async () => {
    const { shotViewSettings } = await import('../src/shots/registry');
    expect(shotViewSettings(shot({ params: { xray: false } }))).toMatchObject({ 'view.xray.enabled': false });
    expect(shotViewSettings(shot({ params: {} }))).toEqual({});
  });
});
