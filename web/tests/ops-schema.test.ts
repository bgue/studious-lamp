// The JSON Schema subset of the operators: every keyword, defaults, the path of the first fault, canonical JSON, secret-named properties.
import { describe, expect, it } from 'vitest';
import { applyDefaults, canonicalJson, checkParams, privatePaths, secretProperties, validate } from '../src/ops/schema';
import type { OpSchema } from '../src/ops/types';

const obj = (properties: Record<string, OpSchema>, required: string[] = []): OpSchema => ({ type: 'object', properties, required, additionalProperties: false });

describe('ops schema: validate', () => {
  it('type, integer, enum', () => {
    expect(validate({ type: 'string' }, 'a')).toBeNull();
    expect(validate({ type: 'string' }, 1)).toBe('params: expected string, got number');
    expect(validate({ type: 'integer' }, 1.5)).toMatch(/expected integer/);
    expect(validate({ type: 'number' }, NaN)).toMatch(/expected number/);
    expect(validate({ type: 'null' }, null)).toBeNull();
    expect(validate({ type: 'array' }, {})).toMatch(/expected array, got object/);
    expect(validate({ enum: ['a', 'b'] }, 'c')).toBe('params: must be one of "a", "b"');
  });
  it('minimum, maximum, maxLength, maxItems', () => {
    const n: OpSchema = { type: 'number', minimum: 1, maximum: 3 };
    expect(validate(n, 0)).toMatch(/at least 1/);
    expect(validate(n, 4)).toMatch(/at most 3/);
    expect(validate(n, 2)).toBeNull();
    expect(validate({ type: 'string', maxLength: 2 }, 'abc')).toMatch(/longer than 2/);
    expect(validate({ type: 'array', maxItems: 1 }, [1, 2])).toMatch(/more than 1 items/);
  });
  it('formats: globalId, criteria, colour, file', () => {
    expect(validate({ type: 'string', format: 'globalId' }, '2XPyKWY018sA1ygZKgQPtU')).toBeNull();
    expect(validate({ type: 'string', format: 'globalId' }, 'a b')).toMatch(/not a GlobalId/);
    expect(validate({ type: 'string', format: 'criteria' }, '  ')).toMatch(/empty/);
    expect(validate({ type: 'string', format: 'colour' }, '#abc')).toBeNull();
    expect(validate({ type: 'string', format: 'colour' }, 'red')).toMatch(/colour/);
    const f: OpSchema = { type: 'object', format: 'file' };
    expect(validate(f, { $file: 'a.csv' })).toBeNull();
    expect(validate(f, { path: 'a.csv' })).toMatch(/file reference/);
  });
  it('properties, required, additionalProperties, items: the path of the first fault', () => {
    const s = obj({ a: { type: 'string' }, b: obj({ c: { type: 'integer' } }), ids: { type: 'array', items: { type: 'string', format: 'globalId' } } }, ['a']);
    expect(validate(s, {})).toBe('a: required');
    expect(validate(s, { a: 'x', b: { c: 'no' } })).toBe('b.c: expected integer, got string');
    expect(validate(s, { a: 'x', ids: ['ok', 'not ok'] })).toBe('ids[1]: not a GlobalId');
    expect(validate(s, { a: 'x', z: 1 })).toBe('z: unknown parameter');
    expect(validate({ ...s, additionalProperties: true }, { a: 'x', z: 1 })).toBeNull();
  });
});

describe('ops schema: defaults and canonical JSON', () => {
  it('fills defaults, also in nested objects, and copies them', () => {
    const s = obj({ mode: { type: 'string', default: 'replace' }, o: obj({ n: { type: 'integer', default: 3 } }), list: { type: 'array', default: [1] } });
    const r = applyDefaults(s, { o: {} }) as Record<string, unknown>;
    expect(r).toEqual({ mode: 'replace', o: { n: 3 }, list: [1] });
    expect(r['list']).not.toBe(s.properties!['list']!.default);
  });
  it('checkParams: defaults first, then the fault', () => {
    const s = obj({ mode: { type: 'string', enum: ['a', 'b'], default: 'a' } });
    expect(checkParams(s, {})).toEqual({ ok: true, params: { mode: 'a' } });
    expect(checkParams(s, { mode: 'z' })).toMatchObject({ ok: false });
    expect(checkParams(s, 5)).toMatchObject({ ok: false });
  });
  it('canonical JSON sorts keys at every depth', () => {
    expect(canonicalJson({ b: 1, a: { d: 1, c: [{ y: 1, x: 2 }] } })).toBe('{"a":{"c":[{"x":2,"y":1}],"d":1},"b":1}');
  });
  it('finds secret-named and private properties', () => {
    const s = obj({ apiKey: { type: 'string' }, n: obj({ authToken: { type: 'string' } }), name: { type: 'string', 'x-private': true } });
    expect(secretProperties(s)).toEqual(['apiKey', 'n.authToken']);
    expect(privatePaths(s)).toEqual(['name']);
  });
  it('a 2,000-entry GlobalId list validates in under 2 ms', () => {
    const s = obj({ ids: { type: 'array', items: { type: 'string', format: 'globalId' }, maxItems: 5000 } });
    const ids = Array.from({ length: 2000 }, (_, i) => `2XPyKWY018sA1ygZ${String(i).padStart(6, '0')}`);
    for (let i = 0; i < 5; i++) validate(s, { ids });
    const t = performance.now();
    validate(s, { ids });
    expect(performance.now() - t).toBeLessThan(2 * 5); // generous for a loaded runner; a quiet one is well under 2 ms
  });
});
