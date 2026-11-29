import { describe, expect, it } from 'vitest';
import { checkSignature } from '../src/classify/decisionSig';
import type { ElementSignature } from '../src/classify/decisionSig';

const base: ElementSignature = { v: 1, a: 'x', p: null, st: null };
const signed: ElementSignature = { ...base, g: [1, 1, 0, 0, 0, 1, 1, 1, 1, 1, 1] };

describe('checkSignature', () => {
  it('a decision without a signed shape does not wait for geometry', () => {
    expect(checkSignature(base, () => base, false)).toEqual({ state: 'ok' });
  });
  it('a decision on a signed shape is checking while the geometry signatures are missing, and does not compute the element', () => {
    let computed = 0;
    expect(checkSignature(signed, () => (computed++, signed), false)).toEqual({ state: 'checking' });
    expect(computed).toBe(0);
  });
  it('is ok when the shape is the same and changed when it differs or has no numbers now', () => {
    expect(checkSignature(signed, () => signed, true)).toEqual({ state: 'ok' });
    expect(checkSignature(signed, () => ({ ...signed, g: [2, ...signed.g!.slice(1)] }), true)).toMatchObject({ state: 'changed', reasons: ['geometry'] });
    expect(checkSignature(signed, () => base, true)).toEqual({ state: 'changed', reasons: ['geometry'] });
  });
  it('a missing stored signature is ok (older logs)', () => {
    expect(checkSignature(undefined, () => signed, false)).toEqual({ state: 'ok' });
  });
});
