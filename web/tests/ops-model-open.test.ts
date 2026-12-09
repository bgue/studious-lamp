// model.open, model.add and model.remove: headless through the file port, the viewer's path and origin rules, MCP's url-only rule, and a task script.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import { createHeadlessContext, type HeadlessContext } from '../src/ops/headlessContext';
import { createRegistry } from '../src/ops/registry';
import { registerBuiltinOps } from '../src/ops/builtin';
import { runTaskHeadless } from '../src/anim/script/taskHeadless';
import { wasmPath } from './ifcsave-helpers';
import { WEB } from './revision-helpers';

vi.setConfig({ testTimeout: 120000 });
const A = 'tests/fixtures/ifc/mini-ifc4x3.ifc';
const B = 'tests/fixtures/ifc/voids-ifc4.ifc';
const reg = createRegistry();
registerBuiltinOps(reg);

let hc: HeadlessContext;
beforeAll(async () => {
  hc = await createHeadlessContext({
    files: [], wasmPath,
    io: {
      read: async (ref: { $file: string }) => ({ name: ref.$file.split('/').pop()!, bytes: new Uint8Array(readFileSync(resolve(WEB, ref.$file))) }),
      write: async () => undefined,
    } as never,
  });
});

describe('model.open, model.add, model.remove: manifests', () => {
  it('are write operators on palette, cli and mcp', () => {
    for (const id of ['model.open', 'model.add', 'model.remove']) {
      const op = reg.get(id)!;
      expect(op.effect).toBe('write');
      expect(op.surfaces).toEqual(expect.arrayContaining(['palette', 'cli', 'mcp']));
    }
    expect(reg.get('model.remove')!.params).toMatchObject({ required: ['name'] });
  });
});

describe('headless', () => {
  it('opens a path, adds a second file, removes one, and refuses the last', async () => {
    const o = await reg.run('model.open', { path: A }, hc.ctx);
    expect(o).toMatchObject({ ok: true, value: { files: ['mini-ifc4x3.ifc'] } });
    const add = await reg.run('model.add', { path: B }, hc.ctx);
    expect(add).toMatchObject({ ok: true });
    expect((add as { value: { files: string[] } }).value.files).toEqual(['mini-ifc4x3.ifc', 'voids-ifc4.ifc']);
    expect(await reg.run('model.remove', { name: 'nope.ifc' }, hc.ctx)).toMatchObject({ ok: false });
    expect(await reg.run('model.remove', { name: 'voids-ifc4.ifc' }, hc.ctx)).toMatchObject({ ok: true, value: { files: ['mini-ifc4x3.ifc'] } });
    expect(await reg.run('model.remove', { name: 'mini-ifc4x3.ifc' }, hc.ctx)).toMatchObject({ ok: false });
  });
  it('refuses both path and url, none, a url, and other file types', async () => {
    expect(await reg.run('model.open', {}, hc.ctx)).toMatchObject({ ok: false });
    expect(await reg.run('model.open', { path: A, url: 'http://x/a.ifc' }, hc.ctx)).toMatchObject({ ok: false });
    expect(await reg.run('model.open', { url: 'http://x/a.ifc' }, hc.ctx)).toMatchObject({ ok: false });
    expect(await reg.run('model.open', { path: 'a.txt' }, hc.ctx)).toMatchObject({ ok: false });
  });
  it('a task script opens a model', async () => {
    const r = await runTaskHeadless(`script task\nrun model.open(path = "${A}")\n`, { ctx: hc.ctx, ops: reg });
    expect(r).toMatchObject({ ok: true });
    expect(hc.ctx.model?.files.map((f) => f.name)).toEqual(["mini-ifc4x3.ifc"]);
  });
});

describe('viewer rules', () => {
  const g = globalThis as Record<string, unknown>;
  const saved = { location: g.location, confirm: g.confirm };
  afterEach(() => { g.location = saved.location; g.confirm = saved.confirm; });
  const viewerCtx = (via: 'ui' | 'agent' = 'ui') => ({ ...hc.ctx, host: 'viewer', via }) as never;

  it('over MCP a path is refused', async () => {
    const r = await reg.run('model.open', { path: '/models/a.ifc' }, viewerCtx('agent'));
    expect(r).toMatchObject({ ok: false });
    expect(JSON.stringify(r)).toMatch(/give a url/);
  });
  it('another origin is refused unless confirmed', async () => {
    g.location = { href: 'http://localhost:5173/', origin: 'http://localhost:5173' };
    const no = vi.fn(() => false);
    g.confirm = no;
    const r = await reg.run('model.open', { url: 'https://example.org/a.ifc' }, viewerCtx());
    expect(no).toHaveBeenCalledOnce();
    expect(r).toMatchObject({ ok: false, error: { code: 'not_allowed' } });
    const yes = vi.fn(() => true);
    g.confirm = yes;
    const r2 = await reg.run('model.open', { url: 'https://example.org/a.ifc' }, viewerCtx());
    expect(yes).toHaveBeenCalledOnce();
    expect(JSON.stringify(r2)).not.toMatch(/not_allowed/);
  });
  it('a path relative to the page is the same origin: no question', async () => {
    g.location = { href: 'http://localhost:5173/app/', origin: 'http://localhost:5173' };
    const q = vi.fn(() => false);
    g.confirm = q;
    await reg.run('model.open', { path: '/models/a.ifc' }, viewerCtx());
    await reg.run('model.open', { path: 'models/a.ifc' }, viewerCtx());
    expect(q).not.toHaveBeenCalled();
  });
});
