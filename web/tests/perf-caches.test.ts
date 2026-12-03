import { describe, expect, it } from 'vitest';
import { BufferGeometry, Float32BufferAttribute, Matrix4 } from 'three';
import { CappedMap, pairKeyNum } from '../src/render/cappedMap';
import { MergedGeometry } from '../src/model/merged';
import { USER_MODELS, clearUserModels, removeUserModel, setUserModel } from '../src/model/userModels';
import type { LoadedModel } from '../src/model/loader';

describe('CappedMap', () => {
  it('drops the oldest half when full and keeps the newest', () => {
    const m = new CappedMap<number, number>(10);
    for (let i = 0; i < 10; i++) m.set(i, i);
    expect(m.size).toBe(10);
    m.set(10, 10);
    expect(m.size).toBe(6);
    expect(m.has(0)).toBe(false);
    expect(m.has(4)).toBe(false);
    expect(m.get(5)).toBe(5);
    expect(m.get(10)).toBe(10);
  });
  it('never exceeds the cap and overwriting does not evict', () => {
    const m = new CappedMap<number, number>(100);
    for (let i = 0; i < 1000; i++) m.set(i, i);
    expect(m.size).toBeLessThanOrEqual(100);
    const n = m.size;
    m.set(999, 1);
    expect(m.size).toBe(n);
    m.clear();
    expect(m.size).toBe(0);
  });
});

describe('pairKeyNum', () => {
  it('is symmetric and unique for ids below 2^26', () => {
    expect(pairKeyNum(3, 9)).toBe(pairKeyNum(9, 3));
    const seen = new Set<number>();
    for (const a of [0, 1, 2, 65535, 2 ** 21, 2 ** 26 - 1]) for (const b of [0, 1, 7, 65536, 2 ** 25, 2 ** 26 - 1]) seen.add(pairKeyNum(a, b));
    const pairs = new Set<string>();
    for (const a of [0, 1, 2, 65535, 2 ** 21, 2 ** 26 - 1]) for (const b of [0, 1, 7, 65536, 2 ** 25, 2 ** 26 - 1]) pairs.add(a < b ? `${a}:${b}` : `${b}:${a}`);
    expect(seen.size).toBe(pairs.size);
    expect(Number.isSafeInteger(pairKeyNum(2 ** 26 - 1, 2 ** 26 - 1))).toBe(true);
  });
});

function tinyMerged(): MergedGeometry {
  const g = new BufferGeometry();
  g.setAttribute('position', new Float32BufferAttribute([0, 0, 0, 1, 0, 0, 0, 1, 0], 3));
  g.setIndex([0, 1, 2]);
  return new MergedGeometry([[{ geometry: g, matrix: new Matrix4() }]]);
}

describe('userModels store', () => {
  it('sets, lists and removes, releasing caches but keeping the model usable', () => {
    clearUserModels();
    const geometry = tinyMerged();
    const loaded = { model: {} as LoadedModel['model'], geometry };
    setUserModel('a.ifc', loaded);
    expect(USER_MODELS.get('a.ifc')).toBe(loaded);
    expect([...USER_MODELS.keys()]).toEqual(['a.ifc']);
    const sub = geometry.subGeometry(0);
    expect(sub?.boundsTree).toBeTruthy();
    expect(removeUserModel('a.ifc')).toBe(true);
    expect(USER_MODELS.has('a.ifc')).toBe(false);
    expect(removeUserModel('a.ifc')).toBe(false);
    // caches were dropped, and are rebuilt on demand
    const again = geometry.subGeometry(0);
    expect(again).not.toBe(sub);
    expect(again?.boundsTree).toBeTruthy();
  });
});
