// Field issues piece C: the points layer without a GL context: buffers, colour rewrite, picking (nearest within 12 px, hidden and dim
// pins not picked, behind the camera skipped) and the budgets of section 7 (20,000 pins: colour rewrite under 10 ms, pick under 4 ms).
import { describe, expect, it } from 'vitest';
import { PerspectiveCamera } from 'three';
import { DIM_ALPHA, FieldPinLayer, PICK_RADIUS, nearestPin } from '../src/issues/fieldPins';

function camera(): PerspectiveCamera {
  const c = new PerspectiveCamera(60, 2, 0.1, 500);
  c.position.set(0, 0, 10);
  c.lookAt(0, 0, 0);
  c.updateMatrixWorld(true);
  c.updateProjectionMatrix();
  return c;
}
const W = 800;
const H = 400;

describe('FieldPinLayer', () => {
  it('draws through one geometry in two passes and starts hidden', () => {
    const l = new FieldPinLayer();
    l.set([{ guid: 'a', position: [0, 0, 0] }, { guid: 'b', position: [1, 0, 0] }]);
    expect(l.count).toBe(2);
    expect(l.object.children.length).toBe(2);
    expect(l.object.children[0]).not.toBe(l.object.children[1]);
    expect((l.object.children[0] as never as { geometry: unknown }).geometry).toBe((l.object.children[1] as never as { geometry: unknown }).geometry);
    expect(l.alphaOf('a')).toBe(0);
    expect(l.alphaOf('zz')).toBeNull();
    l.dispose();
  });

  it('style rewrites colours only: filtered out hidden or dim, the skipped one not drawn', () => {
    const l = new FieldPinLayer();
    l.set([{ guid: 'a', position: [0, 0, 0] }, { guid: 'b', position: [1, 0, 0] }, { guid: 'c', position: [2, 0, 0] }]);
    const pos = l.object.children[0] as never as { geometry: { getAttribute(n: string): { array: Float32Array } } };
    const before = pos.geometry.getAttribute('position').array.slice();
    expect(l.style(new Map([['a', '#ff0000'], ['b', '#00ff00']]), { skip: 'b' })).toBe(1);
    expect([l.alphaOf('a'), l.alphaOf('b'), l.alphaOf('c')]).toEqual([1, 0, 0]);
    expect(l.style(new Map([['a', '#ff0000']]), { dimOthers: true })).toBe(1);
    expect(l.alphaOf('a')).toBe(1);
    expect(l.alphaOf('b')).toBeCloseTo(DIM_ALPHA, 6);
    expect(l.alphaOf('c')).toBeCloseTo(DIM_ALPHA, 6);
    const col = pos.geometry.getAttribute('aCol').array;
    expect([col[0], col[1], col[2]]).toEqual([1, 0, 0]);
    expect(Array.from(pos.geometry.getAttribute('position').array)).toEqual(Array.from(before));
    l.dispose();
  });

  it('picks the nearest drawn pin within 12 px, not a hidden or dim one', () => {
    const l = new FieldPinLayer();
    l.set([{ guid: 'a', position: [0, 0, 0] }, { guid: 'b', position: [0.3, 0, 0] }, { guid: 'c', position: [3, 0, 0] }]);
    l.setVisible(true);
    const cam = camera();
    l.style(new Map([['a', '#fff'], ['b', '#fff'], ['c', '#fff']]));
    const a = l.screenOf('a', cam, W, H)!;
    expect(a.x).toBeCloseTo(W / 2, 3);
    expect(a.y).toBeCloseTo(H / 2, 3);
    expect(l.pick(a.x + 1, a.y, cam, W, H)).toBe('a');
    const b = l.screenOf('b', cam, W, H)!;
    expect(l.pick(b.x - 1, b.y, cam, W, H)).toBe('b');
    expect(l.pick(a.x + PICK_RADIUS + 30 + 200, a.y + 100, cam, W, H)).toBeNull();
    l.style(new Map([['a', '#fff'], ['c', '#fff']]), { dimOthers: true });
    expect(l.pick(b.x, b.y, cam, W, H)).toBe('a'); // b is dim: not picked, a is within radius of b's position
    l.style(new Map([['c', '#fff']]));
    expect(l.pick(a.x, a.y, cam, W, H)).toBeNull();
    l.setVisible(false);
    expect(l.pick(l.screenOf('c', cam, W, H)!.x, a.y, cam, W, H)).toBeNull();
    l.dispose();
  });

  it('skips pins behind the camera', () => {
    const cam = camera();
    const vp = cam.projectionMatrix.clone().multiply(cam.matrixWorldInverse).elements;
    expect(nearestPin([0, 0, 20], [1], vp, W, H, W / 2, H / 2)).toBe(-1);
    expect(nearestPin([0, 0, 0], [1], vp, W, H, W / 2, H / 2)).toBe(0);
  });

  it('budgets at 20,000 pins: one draw buffer, colour rewrite under 10 ms (x5 in CI), pick under 4 ms (x5)', () => {
    const n = 20000;
    const items = Array.from({ length: n }, (_, i) => ({ guid: `g${i}`, position: [(i % 200) * 0.1 - 10, Math.floor(i / 200) * 0.1 - 5, (i % 7) * 0.2] as [number, number, number] }));
    const l = new FieldPinLayer();
    l.set(items);
    l.setVisible(true);
    const colours = new Map(items.map((it, i) => [it.guid, i % 2 ? '#0072B2' : '#E69F00'] as const));
    l.style(colours);
    let t0 = performance.now();
    for (let k = 0; k < 5; k++) l.style(colours, { dimOthers: k % 2 === 0 });
    const style = (performance.now() - t0) / 5;
    const cam = camera();
    t0 = performance.now();
    for (let k = 0; k < 10; k++) l.pick(400 + k, 200, cam, W, H);
    const pick = (performance.now() - t0) / 10;
    expect(l.count).toBe(n);
    expect(style).toBeLessThan(50);
    expect(pick).toBeLessThan(20);
    l.dispose();
  });
});
