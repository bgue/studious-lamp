import { describe, expect, it } from 'vitest';
import { checkField, createFieldRegistry, fieldSchema, getPath, parseField, setPath, wrapDegrees, type FieldDef } from '../src/registry/field';

const alpha: FieldDef<number> = { path: 'view.xray.alphaMax', kind: 'number', default: 0.6, min: 0, max: 1, label: 'Alpha max', aliases: ['xray.alphaMax'] };
const mode: FieldDef<string> = { path: 'view.mode', kind: 'enum', default: 'ghost', values: ['ghost', 'solid', 'glow'], label: 'Mode' };
const on: FieldDef<boolean> = { path: 'view.edges.on', kind: 'boolean', default: true, label: 'Edges' };

describe('field descriptors', () => {
  it('checks and parses values', () => {
    expect(checkField(alpha, 0.5)).toEqual({ ok: true, value: 0.5 });
    expect(checkField(alpha, 2)).toMatchObject({ ok: false, error: 'view.xray.alphaMax: must be at most 1' });
    expect(parseField(alpha, '0.25')).toEqual({ ok: true, value: 0.25 });
    expect(parseField(on, 'off')).toEqual({ ok: true, value: false });
    expect(parseField(mode, 'Solid')).toEqual({ ok: true, value: 'solid' });
    const bad = parseField(mode, 'glwo');
    expect(bad.ok).toBe(false);
    expect(!bad.ok && bad.error).toContain('Did you mean "glow"');
    expect(parseField({ path: 'a.b', kind: 'vec3', default: [0, 0, 0], label: 'v' }, '1, 2 3')).toEqual({ ok: true, value: [1, 2, 3] });
  });
  it('gives a JSON Schema', () => {
    expect(fieldSchema(alpha)).toMatchObject({ type: 'number', minimum: 0, maximum: 1, default: 0.6 });
    expect(fieldSchema(mode)).toMatchObject({ type: 'string', enum: ['ghost', 'solid', 'glow'] });
  });
  it('wraps angles', () => {
    expect(wrapDegrees(190)).toBe(-170);
    expect(wrapDegrees(-180)).toBe(180);
    expect(wrapDegrees(720)).toBe(0);
  });
});

describe('field registry', () => {
  it('lists, resolves aliases, walks the tree and suggests', () => {
    const r = createFieldRegistry();
    r.define(alpha, mode, on);
    expect(r.get('xray.alphaMax')).toBe(alpha);
    expect(r.canonical('xray.alphaMax')).toBe('view.xray.alphaMax');
    expect(r.list('view.xray').map((d) => d.path)).toEqual(['view.xray.alphaMax']);
    expect(r.children('view').map((c) => c.name)).toEqual(['edges', 'mode', 'xray']);
    expect(r.children('view').find((c) => c.name === 'mode')?.field).toBe(mode);
    expect(r.suggest('view.xray.alphaMx')).toContain('view.xray.alphaMax');
    expect(getPath(r.defaults(), 'view.edges.on')).toBe(true);
  });
  it('refuses duplicates, bad paths, a field that is also a group, and bad defaults', () => {
    const r = createFieldRegistry();
    r.define(alpha);
    expect(() => r.define({ ...alpha })).toThrow(/twice/);
    expect(() => r.define({ ...on, path: 'View.Edges' })).toThrow(/camelCase/);
    expect(() => r.define({ ...on, path: 'view.xray.alphaMax.x' })).toThrow(/group/);
    expect(() => r.define({ ...alpha, path: 'view.other', aliases: [], default: 3 })).toThrow(/default/);
  });
  it('sets nested paths', () => {
    const o: Record<string, unknown> = {};
    setPath(o, 'a.b.c', 1);
    expect(o).toEqual({ a: { b: { c: 1 } } });
  });
});
