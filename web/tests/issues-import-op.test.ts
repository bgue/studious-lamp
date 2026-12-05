// J2: issues.import as an operator. The CLI on FZK-Haus with the punch-small fixture (console summary on standard error, BCF under --out), the
// tag property "auto" rule, and the location the import gets from the partitions (Process-Plant, confirmed tag prefix), round trip through BCF.
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';
import { parseBcf } from '../src/bcf/parse';
import { readZip } from '../src/bcf/zip';
import { createHeadlessContext } from '../src/ops/headlessContext';
import { registerBuiltinOps } from '../src/ops/builtin';
import { createRegistry } from '../src/ops/registry';
import type { OpContext } from '../src/ops/types';
import { issuePath } from '../src/partition/path';
import { FZK_PATH } from './ledger-replay-helpers';
import { modelIfc, wasmPath } from './ifcsave-helpers';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

vi.setConfig({ testTimeout: 240000 });
const dir = mkdtempSync(join(tmpdir(), 'xray-import-'));
const p = (n: string): string => join(dir, n);
const PUNCH = join(__dirname, 'fixtures/field/punch-small.csv');
afterAll(() => rmSync(dir, { recursive: true, force: true }));

async function cli(argv: string[]): Promise<{ code: number; out: string; err: string; json: any }> {
  let out = '';
  let err = '';
  const code = (await run(argv, { out: (s: string) => (out += s + '\n'), err: (s: string) => (err += s + '\n') })) as number;
  let json: unknown = null;
  try { json = JSON.parse(out); } catch { /* text */ }
  return { code, out, err, json };
}

describe('xray run issues.import (CLI, FZK-Haus)', () => {
  it('imports punch-small.csv, prints the console summary to stderr and writes a BCF under --out', async () => {
    const r = await cli(['run', 'issues.import', '--param', `file=${PUNCH}`, '--param', 'tagProp=auto', FZK_PATH, '--out', p('out.bcf')]);
    expect(r.code).toBe(0);
    expect(r.err).toContain('[field-import] punch-small.csv: 10 rows, 8 created, 0 updated, 2 errors');
    expect(r.err).toContain('anchored by tag:');
    expect(r.err).toContain('placed by x,y,z: 2');
    expect(r.json).toMatchObject({ ok: true, op: 'issues.import', value: { counts: { rows: 10, created: 8, errors: 2 }, written: 8, dryRun: false } });
    // stdout holds the JSON result only: no console lines
    expect(r.out.trim().startsWith('{')).toBe(true);
    expect(existsSync(p('out.bcf'))).toBe(true);
    const project = await parseBcf(new Uint8Array(readFileSync(p('out.bcf'))));
    expect(project.topics).toHaveLength(8);
    expect(project.topics.every((t) => t.field?.source === 'punch-small')).toBe(true);
  });

  it('--json prints no console lines; dryRun plans and writes no BCF', async () => {
    const r = await cli(['run', 'issues.import', '--param', `file=${PUNCH}`, '--param', 'dryRun=true', FZK_PATH, '--out', p('dry.json'), '--json']);
    expect(r.code).toBe(0);
    expect(r.err).toBe('');
    expect(r.json.value).toMatchObject({ dryRun: true, written: 0, counts: { created: 8 } });
    expect(JSON.parse(readFileSync(p('dry.json'), 'utf8')).op).toBe('issues.import');
  });

  it('refuses: no file, an unknown tag property, an unreadable file, an unknown mapping column', async () => {
    const none = await cli(['run', 'issues.import', FZK_PATH, '--json']);
    expect([none.code, none.json.error.code]).toEqual([1, 'bad_params']);
    expect(none.json.error.message).toMatch(/file/);
    const prop = await cli(['run', 'issues.import', '--param', `file=${PUNCH}`, '--param', 'tagProp=Nope.Prop', FZK_PATH, '--out', p('x.bcf'), '--json']);
    expect([prop.code, prop.json.error.code]).toEqual([1, 'bad_params']);
    expect((await cli(['run', 'issues.import', '--param', `file=${p('missing.csv')}`, FZK_PATH, '--json'])).code).toBe(1);
    const map = await cli(['run', 'issues.import', '--param', `file=${PUNCH}`, '--param', 'mapping={"Nope":"title"}', FZK_PATH, '--json']);
    expect([map.code, map.json.error.message]).toEqual([1, expect.stringContaining('no column "Nope"')]);
    expect(existsSync(p('x.bcf'))).toBe(false);
  });

  it('a mapping given on the command line overrides the detected one', async () => {
    const r = await cli(['run', 'issues.import', '--param', `file=${PUNCH}`, '--param', 'mapping={"Specialty":"Field.Trade"}', FZK_PATH, '--out', p('m.bcf'), '--json']);
    expect(r.code).toBe(0);
    const project = await parseBcf(new Uint8Array(readFileSync(p('m.bcf'))));
    expect(project.topics.some((t) => t.field?.psets?.['Field']?.['Trade'] !== undefined)).toBe(true);
  });
});

describe('issues.import on a plant: tag auto and the location from the partitions', () => {
  let ctx: OpContext;
  let csv: string;
  const writes = new Map<string, Uint8Array>();
  const reg = createRegistry();
  registerBuiltinOps(reg);

  beforeAll(async () => {
    const bytes = new Uint8Array(readFileSync(modelIfc('Process-Plant.ifc')));
    const files = new Map<string, Uint8Array>();
    const hc = await createHeadlessContext({
      files: [{ name: 'Process-Plant.ifc', bytes }], wasmPath,
      io: { read: async (ref) => ({ name: ref.$file, bytes: files.get(ref.$file) ?? new Uint8Array() }), write: async (n, d) => { writes.set(n, typeof d === 'string' ? new TextEncoder().encode(d) : d); } },
    });
    ctx = hc.ctx;
    // equipment and instruments whose tag is nowhere else in the model (a tag repeated in another property would make the property choice ambiguous);
    // their tags carry a unit number (P-101A, LT-3001), where paving and fence tags do not
    const elements = ctx.model!.scene.elements;
    const elsewhere = new Set<string>();
    for (const e of elements) for (const [k, v] of Object.entries(e.props ?? {})) if (k !== 'Attr.Tag' && typeof v === 'string') elsewhere.add(v);
    const tagged = elements.filter((e) => /^[A-Z]{1,4}-[1-9][0-9]{2,3}[A-Z]?$/.test(String(e.props?.['Attr.Tag'] ?? '')) && !elsewhere.has(e.props!['Attr.Tag'] as string)).slice(0, 12);
    csv = ['ID,Title,Type,Status,Tag', ...tagged.map((e, i) => `${i + 1},Check ${i + 1},Punch,Open,${e.props!['Attr.Tag']}`), '99,No tag at all,Punch,Open,'].join('\n');
    files.set('plant.csv', new TextEncoder().encode(csv));
  }, 120000);

  it('auto takes the tag property when it is clearly the one; the issues get a location with the confirmed tag prefix', async () => {
    const compute = await reg.run('partition.compute', {}, ctx);
    expect(compute.ok).toBe(true);
    const sug = (compute as { value: { tagSuggestion?: { pattern: string; cells: number } } }).value.tagSuggestion;
    expect(sug?.cells).toBe(7); // the unit number of P-101A, E-201, V-301, T-401 ... P-701 (firewater): found without a pattern, confirmed by the user
    expect((await reg.run('partition.compute', { tagPattern: sug!.pattern }, ctx)).ok).toBe(true);
    const lines: string[] = [];
    const r = await reg.run('issues.import', { file: { $file: 'plant.csv' }, tagProp: 'auto' }, { ...ctx, log: (l) => lines.push(l) });
    expect(r).toMatchObject({ ok: true });
    if (!r.ok) return;
    const v = r.value as { counts: { created: number; byTag: number }; tagProperties: Array<{ property: string }>; located: number; written: number };
    expect(v.tagProperties[0]!.property).toBe('Attr.Tag');
    expect(v.counts.byTag).toBe(12);
    expect(v.located).toBeGreaterThanOrEqual(12);
    expect(lines.join('\n')).toContain('[field-import] plant.csv:');
    // BCF round trip: the location survives the side file and is mirrored once as a label
    const bytes = writes.get('issues.bcfzip')!;
    const back = await parseBcf(bytes);
    const located = back.topics.filter((t) => t.field?.location);
    expect(located.length).toBeGreaterThanOrEqual(12);
    const t = located[0]!;
    expect(t.field!.location!.entries.map((e) => e.kind)).toContain('tagPrefix');
    expect(t.field!.location!.hash).toMatch(/^[0-9a-f]{64}$/);
    // the level stays the storey authority: the path puts level and location in role order
    expect(issuePath(t.field!.level?.name, t.field!.location).text.split(' › ').length).toBeGreaterThanOrEqual(2);
    expect(t.labels.some((l) => l.startsWith('Location='))).toBe(false); // mirror labels are not kept on the topic
    let mirrored = 0;
    for (const e of readZip(bytes)) if (e.name.endsWith('markup.bcf')) mirrored += new TextDecoder().decode(await e.read()).split('>Location=').length - 1;
    expect(mirrored).toBeGreaterThanOrEqual(12);
  });

  it('auto with candidates but no clear winner stops and lists them; none places by coordinates', async () => {
    // two columns' worth of the same tag text in two properties would tie; here force it by asking for a property the scan does not know
    const r = await reg.run('issues.import', { file: { $file: 'plant.csv' }, tagProp: 'Missing.Prop' }, ctx);
    expect(r).toMatchObject({ ok: false, error: { code: 'bad_params' } });
    if (!r.ok) expect(r.error.message).toContain('Candidates:');
    const none = await reg.run('issues.import', { file: { $file: 'plant.csv' }, tagProp: 'none', dryRun: true }, ctx);
    expect(none).toMatchObject({ ok: true, value: { counts: { byTag: 0 } } });
  });
});
