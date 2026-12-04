// issues.createOn: the operator behind the tree menu. Headless on FZK-Haus (registry and the xray CLI), the pure core, and the viewer-side
// ledger scrubbing of the parameters.
import { existsSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';
import { parseBcf } from '../src/bcf/parse';
import { createOnTopics } from '../src/issues/fieldCreate';
import type { CreateCtx } from '../src/issues/fieldCreate';
import { BUILTIN_TEMPLATES } from '../src/issues/fieldModel';
import { registerBuiltinOps } from '../src/ops/builtin';
import { buildRecord } from '../src/ops/record';
import { createHeadlessContext } from '../src/ops/headlessContext';
import { createRegistry } from '../src/ops/registry';
import { parseCli, coerceParams } from '../src/ops/cliArgs';
import type { OpContext } from '../src/ops/types';
import { FZK_PATH } from './ledger-replay-helpers';
import { wasmPath } from './ifcsave-helpers';
import { sceneOf } from './field-helpers';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

vi.setConfig({ testTimeout: 240000 });
const dir = mkdtempSync(join(tmpdir(), 'xray-createon-'));
afterAll(() => rmSync(dir, { recursive: true, force: true }));

describe('createOnTopics (pure)', () => {
  const scene = sceneOf([{ name: 'Pump A', at: [1, 2, 0.5], props: { 'Attr.Tag': 'P-1' } }, { name: 'Pump B', at: [4, 2, 3.5], storey: 1 }, { name: 'Pump C', at: [8, 2, 0.5] }]);
  let n = 0;
  const ctx: CreateCtx = {
    model: () => scene, topics: () => [], author: () => 'a', now: () => new Date('2026-01-01T00:00:00Z'), newGuid: () => `guid-${++n}`,
    nextPinNumber: () => 1, templates: () => [...BUILTIN_TEMPLATES],
  };
  it('anchors each issue at the element centre with its level; the default title is {type}: {tag}', () => {
    const r = createOnTopics(ctx, { globalIds: [scene.elements[0]!.globalId, scene.elements[1]!.globalId, 'nope'], type: 'Inspection' });
    expect(r.topics).toHaveLength(2);
    expect(r.missing).toBe(1);
    const [a, b] = r.topics;
    expect(a!.title).toBe('Inspection: P-1');
    expect(b!.title).toBe('Inspection: Pump B');
    expect(a!.topicType).toBe('Inspection');
    expect(a!.pin).toMatchObject({ position: [1, 2, 0.5], elementGuid: scene.elements[0]!.globalId });
    expect(a!.field?.level?.name).toBe('Level 1');
    expect(b!.field?.level?.name).toBe('Level 2');
    expect(a!.field?.anchor?.how).toBe('manual');
  });
  it('a title is a template; the same element twice is one issue', () => {
    const g = scene.elements[2]!.globalId;
    const r = createOnTopics(ctx, { globalIds: [g, g], type: 'RFI', title: 'Check {name} ({class})' });
    expect(r.topics.map((t) => t.title)).toEqual(['Check Pump C (IfcPump)']);
  });
});

describe('CLI argument coercion', () => {
  it('a comma list or JSON becomes the array of a globalIds parameter', () => {
    const schema = { type: 'object', properties: { globalIds: { type: 'array', items: { type: 'string' } }, type: { type: 'string' } } } as const;
    expect(coerceParams(schema as never, [['globalIds', 'abc']])).toEqual({ globalIds: ['abc'] });
    expect(coerceParams(schema as never, [['globalIds', 'a, b,c']])).toEqual({ globalIds: ['a', 'b', 'c'] });
    expect(coerceParams(schema as never, [['globalIds', '["a","b"]'], ['type', 'RFI']])).toEqual({ globalIds: ['a', 'b'], type: 'RFI' });
    expect(parseCli(['run', 'issues.createOn', '--param', 'globalIds=x'])).toMatchObject({ cmd: 'run', op: 'issues.createOn' });
  });
});

describe('ledger', () => {
  it('op.run keeps the type and the count of GlobalIds but never the title', () => {
    const reg = createRegistry();
    registerBuiltinOps(reg);
    const op = reg.get('issues.createOn')!;
    expect(op.effect).toBe('write');
    expect(op.surfaces).toEqual(expect.arrayContaining(['palette', 'mcp', 'cli']));
    const rec = buildRecord(op, { via: 'ui', host: 'viewer', params: { globalIds: ['A', 'B'], type: 'Inspection', title: 'Leak at Mr Smith flat' }, outcome: { ok: true, value: {}, facts: { created: 2, missing: 0, unplaced: 0 } } });
    expect(rec.params).toEqual({ globalIds: ['A', 'B'], type: 'Inspection' });
    expect(JSON.stringify(rec)).not.toContain('Smith');
    expect(rec.facts).toEqual({ created: 2, missing: 0, unplaced: 0 });
  });
});

describe('xray run issues.createOn (FZK-Haus)', () => {
  let ctx: OpContext;
  let gid: string;
  const reg = createRegistry();
  registerBuiltinOps(reg);
  async function cli(argv: string[]): Promise<{ code: number; out: string; err: string; json: any }> {
    let out = '';
    let err = '';
    const code = (await run(argv, { out: (s: string) => (out += s + '\n'), err: (s: string) => (err += s + '\n') })) as number;
    let json: unknown = null;
    try { json = JSON.parse(out); } catch { /* text */ }
    return { code, out, err, json };
  }
  beforeAll(async () => {
    const bytes = new Uint8Array(readFileSync(FZK_PATH));
    const hc = await createHeadlessContext({ files: [{ name: 'FZK.ifc', bytes }], wasmPath, io: { read: async () => ({ name: '', bytes: new Uint8Array() }), write: async () => undefined } });
    ctx = hc.ctx;
    const e = ctx.model!.scene.elements.find((x) => x.bounds && x.name && x.storey !== null && x.storey !== undefined)!;
    gid = e.globalId;
  }, 120000);

  it('creates an Inspection anchored to the element and writes the BCF under --out', async () => {
    const out = join(dir, 'out.bcf');
    const r = await cli(['run', 'issues.createOn', '--param', `globalIds=${gid}`, '--param', 'type=Inspection', FZK_PATH, '--out', out, '--json']);
    expect(r.code).toBe(0);
    expect(r.json).toMatchObject({ ok: true, op: 'issues.createOn', value: { created: 1, missing: 0, type: 'Inspection', written: 1 } });
    expect(existsSync(out)).toBe(true);
    const project = await parseBcf(new Uint8Array(readFileSync(out)));
    expect(project.topics).toHaveLength(1);
    const t = project.topics[0]!;
    expect(t.topicType).toBe('Inspection');
    expect(t.pin?.elementGuid).toBeTypeOf('string');
    expect(t.title).toMatch(/^Inspection: /);
    expect(t.field?.level?.name).toBeTruthy();
  });

  it('a title template, a comma list with an unknown id, and the refusals', async () => {
    const out = join(dir, 'two.bcf');
    const ok = await cli(['run', 'issues.createOn', '--param', `globalIds=${gid},NOT-A-GUID`, '--param', 'type=Punch', '--param', 'title=Check {class}', FZK_PATH, '--out', out, '--json']);
    expect(ok.code).toBe(0);
    expect(ok.json.value).toMatchObject({ created: 1, missing: 1 });
    const t = (await parseBcf(new Uint8Array(readFileSync(out)))).topics[0]!;
    expect(t.title).toMatch(/^Check Ifc/);
    const none = await cli(['run', 'issues.createOn', '--param', 'globalIds=NOT-A-GUID', '--param', 'type=Punch', FZK_PATH, '--json']);
    expect([none.code, none.json.error.code]).toEqual([1, 'bad_params']);
    const notype = await cli(['run', 'issues.createOn', '--param', `globalIds=${gid}`, FZK_PATH, '--json']);
    expect([notype.code, notype.json.error.code]).toEqual([1, 'bad_params']);
  });

  it('through the registry: one RFI, the summary line', async () => {
    const r = await reg.run('issues.createOn', { globalIds: [gid], type: 'RFI' }, ctx);
    expect(r).toMatchObject({ ok: true, value: { created: 1 } });
    if (r.ok) expect(r.summary).toBe('Created 1 RFI issue on 1 element');
  });
});
