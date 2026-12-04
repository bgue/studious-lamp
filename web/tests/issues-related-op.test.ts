// issues.related: the operator (registry, headless context) and the CLI on FZK-Haus with a BCF made here (pins on the elements, levels
// from the storeys): `xray run issues.related --param ref=... --param relation=level --param types=Inspection model.ifc --bcf issues.bcf`.
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';
import { emptyProject, viewerToIfc } from '../src/bcf/model';
import type { BcfTopic } from '../src/bcf/model';
import { writeBcf } from '../src/bcf/write';
import { createHeadlessContext } from '../src/ops/headlessContext';
import { registerBuiltinOps } from '../src/ops/builtin';
import { createRegistry } from '../src/ops/registry';
import type { OpContext } from '../src/ops/types';
import { FZK_PATH } from './ledger-replay-helpers';
import { wasmPath } from './ifcsave-helpers';
import { readFileSync } from 'node:fs';
import { topic } from './field-helpers-a';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

vi.setConfig({ testTimeout: 240000 });
const dir = mkdtempSync(join(tmpdir(), 'xray-related-'));
const bcfPath = join(dir, 'issues.bcf');
afterAll(() => rmSync(dir, { recursive: true, force: true }));

async function cli(argv: string[]): Promise<{ code: number; out: string; err: string; json: any }> {
  let out = '';
  let err = '';
  const code = (await run(argv, { out: (s: string) => (out += s + '\n'), err: (s: string) => (err += s + '\n') })) as number;
  let json: unknown = null;
  try { json = JSON.parse(out); } catch { /* text */ }
  return { code, out, err, json };
}

let ctx: OpContext;
let topics: BcfTopic[] = [];
const reg = createRegistry();
registerBuiltinOps(reg);

beforeAll(async () => {
  const bytes = new Uint8Array(readFileSync(FZK_PATH));
  const hc = await createHeadlessContext({ files: [{ name: 'fzk.ifc', bytes }], wasmPath, io: { read: async () => ({ name: '', bytes: new Uint8Array() }), write: async () => undefined } });
  const scene = hc.ctx.model!.scene;
  // pins at the centres of elements spread over the storeys: 3 inspections per storey, one RFI on the first, one issue without a pin
  const shift = scene.originShift ?? [0, 0, 0];
  let n = 0;
  for (const st of scene.storeys) {
    const els = scene.elements.filter((e) => e.storey === st.id && e.bounds).slice(0, 3);
    for (const e of els) {
      n++;
      const b = e.bounds;
      const pos = viewerToIfc([(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2], shift);
      topics.push(topic({ topicType: 'Inspection', title: `Inspect ${n}`, pinNumber: n, pin: { position: pos, elementGuid: e.globalId } }, { level: { name: st.name, elevation: st.elevation, source: 'element' }, externalId: `INS-${n}` }));
    }
  }
  const first = topics[0]!;
  topics.push(topic({ topicType: 'RFI', title: 'RFI near the first', pinNumber: 50, pin: { position: [first.pin!.position[0] + 0.5, first.pin!.position[1], first.pin!.position[2]] } }, { level: first.field!.level!, externalId: 'RFI-1' }));
  topics.push(topic({ topicType: 'Inspection', title: 'Inspect no pin', pinNumber: 51 }, { level: first.field!.level!, externalId: 'INS-NP' }));
  writeFileSync(bcfPath, await writeBcf({ ...emptyProject('2.1'), topics }, '2.1'));
  const iss = new Uint8Array(readFileSync(bcfPath));
  const h2 = await createHeadlessContext({ files: [{ name: 'fzk.ifc', bytes }], wasmPath, issues: iss, io: hc.ctx.io });
  ctx = h2.ctx;
}, 240000);

describe('issues.related (registry)', () => {
  it('the inspections on the level of INS-1, with the issues of the BCF file', async () => {
    const lines: string[] = [];
    const r = await reg.run('issues.related', { ref: 'INS-1', relation: 'level', types: ['Inspection'] }, { ...ctx, log: (l) => lines.push(l) });
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    const v = r.value as { query: string; count: number; reference: { label: string }; issues: Array<{ externalId: string; type: string; distance?: number }> };
    expect(v.query).toBe("type = 'Inspection' AND sameLevel('INS-1')");
    const level = topics[0]!.field!.level!.name;
    const want = topics.filter((t) => t.topicType === 'Inspection' && t.field?.level?.name === level).map((t) => t.field!.externalId);
    expect(v.issues.map((i) => i.externalId).sort()).toEqual([...want].sort());
    expect(v.issues.every((i) => i.type === 'Inspection' && i.distance === undefined)).toBe(true);
    expect(v.reference.label).toContain('INS-1');
    expect(lines[0]).toContain('INS-1');
    expect(lines.some((l) => l.includes('Inspect no pin'))).toBe(true);
  });

  it('within N m: nearest first with the distance; an issue without a pin is never in it', async () => {
    const lines: string[] = [];
    const r = await reg.run('issues.related', { ref: '#1', relation: 'distance', within: 500, types: ['Inspection', 'RFI'] }, { ...ctx, log: (l) => lines.push(l) });
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    const v = r.value as { issues: Array<{ externalId: string; distance: number }> };
    expect(v.issues[0]).toMatchObject({ externalId: 'INS-1', distance: 0 });
    expect(v.issues[1]).toMatchObject({ externalId: 'RFI-1', distance: 0.5 });
    expect(v.issues.map((i) => i.distance)).toEqual([...v.issues.map((i) => i.distance)].sort((a, b) => a - b));
    expect(v.issues.some((i) => i.externalId === 'INS-NP')).toBe(false);
    expect(lines.join('\n')).toMatch(/Distance/);
    const plan = await reg.run('issues.related', { ref: 'INS-1', relation: 'planDistance', within: 0.6 }, ctx);
    expect(plan.ok && (plan.value as { count: number }).count).toBe(2);
  });

  it('refuses: no issues, ambiguity, an unknown reference, a distance without within', async () => {
    expect(await reg.run('issues.related', { ref: 'INS-1', relation: 'level' }, { ...ctx, issues: null })).toMatchObject({ ok: false, error: { code: 'poll_refused' } });
    expect(await reg.run('issues.related', { ref: 'NOPE', relation: 'level' }, ctx)).toMatchObject({ ok: false, error: { code: 'bad_params', message: expect.stringContaining('No issue or element matches "NOPE"') } });
    expect(await reg.run('issues.related', { ref: 'INS-1', relation: 'distance' }, ctx)).toMatchObject({ ok: false, error: { code: 'bad_params', message: expect.stringContaining('within') } });
    expect(await reg.run('issues.related', { ref: 'INS-NP', relation: 'distance', within: 3 }, ctx)).toMatchObject({ ok: false, error: { message: expect.stringContaining('no pin') } });
    // a title that two issues share
    const dup = [...topics, topic({ topicType: 'Punch', title: 'Inspect 1', pinNumber: 90 })];
    const c2 = { ...ctx, issues: { topics: () => dup, adopt: () => undefined, remove: () => 0 } };
    expect(await reg.run('issues.related', { ref: 'Inspect 1', relation: 'level' }, c2)).toMatchObject({ ok: false, error: { message: expect.stringContaining('ambiguous') } });
  });

  it('an element is a reference too: by GlobalId, the issues on its storey', async () => {
    const el = ctx.model!.scene.elements.find((e) => e.storey === 0)!;
    const r = await reg.run('issues.related', { ref: el.globalId, relation: 'level', types: ['Inspection'] }, ctx);
    expect(r.ok).toBe(true);
    if (r.ok) expect((r.value as { reference: { kind: string }; count: number }).reference.kind).toBe('element');
  });
});

describe('xray run issues.related (CLI, FZK-Haus)', () => {
  it('prints the matches as JSON with --bcf, and the table on standard error', async () => {
    const r = await cli(['run', 'issues.related', '--param', 'ref=INS-1', '--param', 'relation=level', '--param', 'types=Inspection', FZK_PATH, '--bcf', bcfPath]);
    expect(r.code).toBe(0);
    expect(r.json).toMatchObject({ ok: true, op: 'issues.related', value: { query: "type = 'Inspection' AND sameLevel('INS-1')" } });
    expect(r.json.value.count).toBeGreaterThanOrEqual(3);
    expect(r.err).toContain('INS-1');
    expect(r.err).toContain('Title');
    expect(r.out.trim().startsWith('{')).toBe(true);
  });
  it('--issues works as before; within gives distances; --json prints nothing else', async () => {
    const r = await cli(['run', 'issues.related', '--param', 'ref=#1', '--param', 'relation=distance', '--param', 'within=1', '--param', 'types=["Inspection","RFI"]', FZK_PATH, '--issues', bcfPath, '--json']);
    expect(r.code).toBe(0);
    expect(r.err).toBe('');
    expect(r.json.value.issues.map((i: { externalId: string; distance: number }) => [i.externalId, i.distance])).toEqual([['INS-1', 0], ['RFI-1', 0.5]]);
  });
  it('a missing BCF is refused (exit 2); a bad reference is a bad parameter (exit 1)', async () => {
    expect((await cli(['run', 'issues.related', '--param', 'ref=INS-1', '--param', 'relation=level', FZK_PATH, '--json'])).code).toBe(2);
    const bad = await cli(['run', 'issues.related', '--param', 'ref=ZZZ', '--param', 'relation=level', FZK_PATH, '--bcf', bcfPath, '--json']);
    expect([bad.code, bad.json.error.code]).toEqual([1, 'bad_params']);
  });
});
