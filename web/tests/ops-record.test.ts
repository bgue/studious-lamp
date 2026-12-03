// op.run records: canonical params, private values dropped, files and long strings reduced, facts checked, digest stable.
import { describe, expect, it } from 'vitest';
import { LONG_ID_LIST, LONG_STRING, buildRecord, cleanFacts, factsDigest, recordParams } from '../src/ops/record';
import { createRegistry } from '../src/ops/registry';
import type { AnyOp, OpSchema } from '../src/ops/types';

const schema: OpSchema & { type: 'object' } = {
  type: 'object',
  properties: {
    name: { type: 'string', 'x-private': true },
    file: { type: 'object', format: 'file' },
    text: { type: 'string' },
    ids: { type: 'array', items: { type: 'string', format: 'globalId' } },
    mode: { type: 'string' },
    n: { type: 'number' },
  },
  additionalProperties: false,
};

describe('ops record', () => {
  it('drops x-private values, reduces files, long strings and long id lists, sorts keys', () => {
    const long = 'x'.repeat(LONG_STRING + 1);
    const ids = Array.from({ length: LONG_ID_LIST + 1 }, (_, i) => `id${i}`);
    const r = recordParams(schema, { n: 2, mode: 'a', name: 'Secret title', file: { $file: '/home/me/plan.csv' }, text: long, ids }, () => ({ sha256: 'ab', bytes: 9 }));
    expect(Object.keys(r)).toEqual(['file', 'ids', 'mode', 'n', 'text']);
    expect(r['file']).toEqual({ sha256: 'ab', bytes: 9 });
    expect(r['text']).toMatchObject({ chars: LONG_STRING + 1 });
    expect(r['ids']).toMatchObject({ count: LONG_ID_LIST + 1 });
    expect(JSON.stringify(r)).not.toMatch(/Secret|plan\.csv|home/);
  });
  it('short strings and short id lists stay', () => {
    expect(recordParams(schema, { text: 'short', ids: ['a', 'b'] })).toEqual({ ids: ['a', 'b'], text: 'short' });
  });
  it('the ledger scrub still runs: a key-like field that got in is dropped', () => {
    const s: OpSchema & { type: 'object' } = { type: 'object', properties: { opts: { type: 'object' } }, additionalProperties: false };
    expect(recordParams(s, { opts: { apiKey: 'k', fine: 1 } })).toEqual({ opts: { fine: 1 } });
  });
  it('facts keep numbers, booleans and enum-like strings only', () => {
    expect(cleanFacts({ n: 3, ok: true, mode: 'replace', title: 'a b c', long: 'x'.repeat(41), inf: Infinity })).toEqual({ mode: 'replace', n: 3, ok: true });
    expect(cleanFacts({ title: 'two words' })).toBeUndefined();
  });
  it('the digest of facts is stable and key-order free', () => {
    expect(factsDigest({ a: 1, b: 2 })).toBe(factsDigest({ b: 2, a: 1 }));
    expect(factsDigest({ a: 1 })).not.toBe(factsDigest({ a: 2 }));
  });
  it('buildRecord for success and failure; no params of private properties', () => {
    const op = { id: 'x.y', version: 3, params: schema } as AnyOp;
    const ok = buildRecord(op, { via: 'cli', host: 'cli', params: { name: 'T', n: 1 }, outcome: { ok: true, value: 1, facts: { n: 1 } } });
    expect(ok).toMatchObject({ op: 'x.y', v: 3, via: 'cli', host: 'cli', params: { n: 1 }, ok: true, facts: { n: 1 } });
    expect(ok.digest).toBe(factsDigest({ n: 1 }));
    const no = buildRecord(op, { via: 'key', host: 'viewer', params: {}, outcome: { ok: false, error: { code: 'failed', message: 'with a title' } } });
    expect(no).toMatchObject({ ok: false, code: 'failed' });
    expect(JSON.stringify(no)).not.toContain('with a title');
  });
  it('a manifest with a key-like parameter is refused at registration', () => {
    const reg = createRegistry();
    const op = { id: 'bad.key', label: 'x', group: 'x', version: 1, effect: 'read', needs: [], undo: 'none', surfaces: [], ledger: 'never', replay: 'note', load: async () => ({ execute: () => ({ ok: true as const, value: 1 }) }),
      params: { type: 'object', properties: { apiKey: { type: 'string' } } } } as AnyOp;
    expect(() => reg.register(op)).toThrow(/key or token/);
  });
});
