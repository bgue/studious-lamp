// The sample field-issue lists: their size, the import plan on the real models (headless, dry run), and the loader.
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it, vi } from 'vitest';
import { SAMPLE_ISSUE_LISTS, loadSampleIssueList } from '../src/issues/sampleLists';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

vi.setConfig({ testTimeout: 240000 });
const samples = join(__dirname, '..', 'public', 'samples');
const models = join(__dirname, '..', '..', 'models');

async function dry(ifc: string, csv: string): Promise<any> {
  let out = '';
  const code = (await run(['run', 'issues.import', join(models, ifc), '--param', `file=${join(samples, csv)}`, '--param', 'dryRun=true', '--json'], { out: (s: string) => (out += s + '\n'), err: () => undefined })) as number;
  expect(code).toBe(0);
  return JSON.parse(out).value.counts;
}

describe('sample issue lists', () => {
  it('each list has the rows it says', () => {
    for (const l of SAMPLE_ISSUE_LISTS) {
      const lines = readFileSync(join(samples, l.file), 'utf8').trim().split('\n');
      expect(lines.length - 1, l.id).toBeGreaterThanOrEqual(l.rows - 1);
    }
    const plant = readFileSync(join(samples, 'process-plant-punch.csv'), 'utf8');
    for (const t of ['RFI', 'Punch', 'Inspection', 'Work order']) expect(plant).toContain(`,${t},`);
  });

  it('the plant list: tags match the model, twelve rows carry only a point, two tags are unmatched', async () => {
    const c = await dry('Process-Plant.ifc', 'process-plant-punch.csv');
    expect(c).toMatchObject({ rows: 81, errors: 0, byTag: 67, byXyz: 12, unplaced: 2, ambiguous: 0 });
  });

  it('the bridge list: every row finds its element by name', async () => {
    const c = await dry('Linear-Bridge.ifc', 'bridge-inspection.csv');
    expect(c).toMatchObject({ rows: 20, errors: 0, byTag: 20, unplaced: 0 });
  });

  it('the format 2 samples validate, and import on the FZK-Haus with links between the lists', async () => {
    for (const f of ['fzk-rfi.json', 'fzk-punch.json', 'fzk-workorders.csv']) {
      let out = '';
      const code = (await run(['run', 'issues.validateImport', '--param', `file=${join(samples, f)}`], { out: (s: string) => (out += s + '\n'), err: (s: string) => (out += s + '\n') })) as number;
      expect(code, `${f}: ${out}`).toBe(0);
    }
    const rfi = await dry('AC20-FZK-Haus.ifc', 'fzk-rfi.json');
    expect(rfi).toMatchObject({ rows: 4, errors: 0 });
    expect(rfi.props).toBeGreaterThan(10);
    expect(rfi.links).toBeGreaterThan(4);
    const wo = await dry('AC20-FZK-Haus.ifc', 'fzk-workorders.csv');
    expect(wo).toMatchObject({ rows: 4, errors: 0, unplaced: 0 });
  });

  it('loadSampleIssueList fetches the file, and answers null for an unknown id or a failed fetch', async () => {
    const f = (async (u: string) => ({ ok: true, arrayBuffer: async () => new TextEncoder().encode(u).buffer })) as unknown as typeof fetch;
    const r = await loadSampleIssueList('bridge-inspection', f);
    expect(r?.name).toBe('bridge-inspection.csv');
    expect(new TextDecoder().decode(r!.bytes)).toBe('/samples/bridge-inspection.csv');
    expect(await loadSampleIssueList('nope', f)).toBeNull();
    expect(await loadSampleIssueList('bridge-inspection', (async () => { throw new Error('x'); }) as unknown as typeof fetch)).toBeNull();
  });
});
