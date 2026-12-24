// The two copies of the marks of a GPS page put together (mergeStores): every event once, in the order of time, and nothing counted as sent that was not.
import { describe, expect, it } from 'vitest';
import { emptyStore, mergeStores, newGuid } from '../src/field/marks';
import type { Ev, Store } from '../src/field/marks';

const ev = (m: number): Ev => ({ id: newGuid(), g: newGuid(), k: 'mark', v: 'done', t: `2027-01-11T10:${String(m).padStart(2, '0')}:00.000Z` });
const of = (e: Ev[], sent = 0, extra: Partial<Store> = {}): Store => ({ v: 1, ev: e, sent, ...extra });

describe('mergeStores', () => {
  const [a, b, c, d] = [ev(1), ev(2), ev(3), ev(4)] as [Ev, Ev, Ev, Ev];
  it('an empty or old copy gives way to the other one, on either side', () => {
    const full = of([a, b, c], 2, { name: 'JM', sentAt: 'x' });
    expect(mergeStores(emptyStore(), full)).toEqual(full);
    expect(mergeStores(full, emptyStore())).toEqual(full);
    expect(mergeStores(of([a], 1), full)).toEqual(full);
    expect(mergeStores(full, full)).toEqual(full);
  });
  it('marks made on an empty copy are added in their place', () => {
    expect(mergeStores(of([d]), of([a, b, c], 3))).toEqual(of([a, b, c, d], 3));
  });
  it('an event that was not sent before ones that were counts as not sent, and so do the ones after it', () => {
    expect(mergeStores(of([b]), of([a, c], 2)).sent).toBe(1);
  });
});
