// adoptField numbers the new topics without a pin number after every number in use, including the numbers the new topics carry
// (an import numbers its placed rows first and leaves unplaced rows without one).
import { describe, expect, it } from 'vitest';
import { BcfController } from '../src/bcf/controller';
import { topic } from './field-helpers-a';

describe('adoptField pin numbers', () => {
  it('gives unplaced new topics numbers after the placed ones, never a duplicate', () => {
    const c = new BcfController({ loaded: null, modelName: '' } as never);
    const old = topic({ title: 'old' });
    old.pinNumber = 4;
    c.project.topics.push(old);
    const placed = [5, 6, 7].map((n) => { const t = topic({ title: `p${n}` }); t.pinNumber = n; return t; });
    const unplaced = [topic({ title: 'u1' }), topic({ title: 'u2' })];
    c.adoptField([placed[0]!, unplaced[0]!, placed[1]!, unplaced[1]!, placed[2]!], []);
    const nums = c.project.topics.map((t) => t.pinNumber);
    expect(new Set(nums).size).toBe(nums.length);
    expect(unplaced.map((t) => t.pinNumber)).toEqual([8, 9]);
  });

  it('starts at 1 on an empty project when no new topic has a number', () => {
    const c = new BcfController({ loaded: null, modelName: '' } as never);
    const ts = [topic({ title: 'a' }), topic({ title: 'b' })];
    c.adoptField(ts, []);
    expect(ts.map((t) => t.pinNumber)).toEqual([1, 2]);
  });
});
