// J1: `compute` on the real fixtures (docs/design/partitions.md, section 9): what the file states, what is derived, what takes the path.
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { beforeAll, describe, expect, it } from 'vitest';
import type { IfcAPI } from 'web-ifc';
import { buildMergedData } from '../src/model/ifcBuild';
import { createIfcApi, extractIfc } from '../src/model/ifcRaw';
import { spatialFromJson } from '../src/model/ifcSpatial';
import { normaliseRecord } from '../src/model/loader';
import { compute } from '../src/partition/compute';
import type { ComputeResult } from '../src/partition/compute';
import { partitionInputFromModel } from '../src/partition/fromModel';
import { DEFAULT_PARTITION_PARAMS } from '../src/partition/types';
import type { PartitionInput } from '../src/partition/types';

const here = dirname(fileURLToPath(import.meta.url));
const models = resolve(here, '..', '..', 'models');
let api: IfcAPI;
beforeAll(async () => { api = await createIfcApi({ url: resolve(here, '..', 'node_modules/web-ifc/web-ifc-node.wasm') }); }, 60000);

async function ifcInput(file: string): Promise<PartitionInput> {
  const raw = await extractIfc(api, new Uint8Array(readFileSync(resolve(models, file))), file);
  const b = buildMergedData([raw], { edges: 'none' });
  const elements = b.records.map(normaliseRecord);
  const spatial = spatialFromJson(b.head.spatial, elements.map((e) => e.globalId));
  return partitionInputFromModel({ elements, storeys: b.head.storeys!, originShift: b.head.originShift, ...(spatial ? { spatial } : {}) });
}

function sidecarInput(name: string): PartitionInput {
  const j = JSON.parse(readFileSync(resolve(here, '..', 'public', 'models', `${name}.json`), 'utf8')) as { elements: never[]; storeys: never[]; originShift: [number, number, number] };
  return partitionInputFromModel({ elements: j.elements.map((e, i) => normaliseRecord(e, i)), storeys: j.storeys, originShift: j.originShift });
}

const summary = (name: string, r: ComputeResult): string => [
  `${name}: ${r.report.elements} elements, profile ${r.set.profile}, ${r.report.ms.toFixed(0)} ms`,
  ...r.set.schemes.map((s) => `  ${s.inPath ? '*' : ' '} ${s.id} [${s.role}/${s.origin}] cells ${s.cells.filter((c) => !c.retired).length} coverage ${(s.coverage * 100).toFixed(0)}%${s.confidence !== undefined ? ` conf ${s.confidence.toFixed(2)}` : ''}`),
  ...r.set.skipped.map((k) => `  - skipped ${k.kind}: ${k.reason}`),
  `  tag ${r.extras.tagSuggestion ? JSON.stringify(r.extras.tagSuggestion) : r.extras.tagSkipped ?? '-'}`,
].join('\n');

const pathOf = (r: ComputeResult): string[] => r.set.schemes.filter((s) => s.inPath).map((s) => s.id);

describe('compute on the fixtures', () => {
  it('FZK-Haus: a building, storeys from the file', async () => {
    const r = compute(await ifcInput('AC20-FZK-Haus.ifc'), DEFAULT_PARTITION_PARAMS);
    console.log(summary('fzk-haus', r));
    expect(r.set.profile).toBe('building');
    expect(pathOf(r)).toContain('storey');
  }, 60000);
  it('Process-Plant', async () => {
    const r = compute(await ifcInput('Process-Plant.ifc'), DEFAULT_PARTITION_PARAMS);
    console.log(summary('process-plant', r));
    expect(r.set.schemes.find((s) => s.id === 'storey')).toBeDefined();
  }, 60000);
  it('Linear-Bridge', async () => {
    const r = compute(await ifcInput('Linear-Bridge.ifc'), DEFAULT_PARTITION_PARAMS);
    console.log(summary('linear-bridge', r));
    expect(r.set.profile).toBe('linear');
  }, 60000);
  it('synth5k', () => {
    const r = compute(sidecarInput('synth5k'), DEFAULT_PARTITION_PARAMS);
    console.log(summary('synth5k', r));
    expect(r.set.schemes.length).toBeGreaterThan(0);
  });
});
