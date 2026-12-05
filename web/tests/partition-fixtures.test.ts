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
  it('Process-Plant: a plant by its content, units found without a pattern, the rack as Interconnecting', async () => {
    const input = await ifcInput('Process-Plant.ifc');
    const r = compute(input, DEFAULT_PARTITION_PARAMS);
    console.log(summary('process-plant', r));
    expect(r.set.profile).toBe('plant'); // one IfcBuilding in the file, but pumps, vessels and 600 pipe pieces in it
    expect(r.set.schemes.find((s) => s.id === 'storey')).toBeDefined();
    const xy = r.set.schemes.find((s) => s.id === 'xyCluster')!;
    expect(xy).toBeDefined();
    expect(xy.inPath).toBe(true);
    const cells = xy.cells.filter((c) => !c.retired);
    const units = cells.filter((c) => !['interconnecting', 'site', 'other'].includes(c.key));
    expect(units.length).toBeGreaterThanOrEqual(4);
    expect(cells.some((c) => c.key === 'interconnecting' && c.count > 100)).toBe(true); // the pipe rack with what runs on it
    const cellOf = (i: number): { key: string; name: string } => cells[xy.cellOf[i]!]!;
    const idx = (re: RegExp): number[] => input.classes.map((c, i) => (re.test(c) ? i : -1)).filter((i) => i >= 0);
    // the column T-401 stands in a unit of its own, with the exchanger and drum that belong to it
    const column = idx(/^IfcTank$/).find((i) => /T-401/.test(input.tags[i] ?? ''))!;
    expect(cellOf(column).name).toMatch(/^Column area/);
    expect(cellOf(column).name).toContain('T-401');
    const colUnit = xy.cellOf[column]!;
    expect(input.globalIds.filter((_g, i) => xy.cellOf[i] === colUnit && /^IfcTank$/.test(input.classes[i]!)).length).toBeLessThanOrEqual(2);
    // every item of equipment is in a unit (not the rack, not the site)
    const equipment = idx(/^Ifc(Pump|Tank|HeatExchanger|Compressor|Fan|ElectricMotor)$/);
    expect(equipment.length).toBeGreaterThan(25);
    for (const i of equipment) expect(units.map((c) => c.key), `${input.names[i]} is in ${cellOf(i).name}`).toContain(cellOf(i).key);
    // the other areas are named for what they hold
    const names = units.map((c) => c.name);
    expect(names).toContain('Tank farm');
    expect(names).toContain('Compressor');
    expect(names.some((n) => /Control building/.test(n))).toBe(true);
    expect(names.some((n) => /^Pump and exchanger area/.test(n))).toBe(true);
    // the tank farm holds both storage tanks; the control building holds its walls
    for (const i of idx(/^IfcTank$/).filter((j) => /^T-50[12]$/.test(input.tags[j] ?? ''))) expect(cellOf(i).name).toBe('Tank farm');
    for (const i of idx(/^IfcWall$/).filter((j) => /^W-/.test(input.tags[j] ?? ''))) expect(cellOf(i).name).toMatch(/Control building/);
    // fire water, fences and roads far from every unit are the site
    const ringMain = idx(/^IfcPipeSegment$/).filter((j) => /^FW-/.test(input.tags[j] ?? ''));
    expect(ringMain.length).toBeGreaterThan(20);
    expect(ringMain.filter((i) => cellOf(i).key === 'site').length).toBeGreaterThan(ringMain.length / 2);
    // the unit number of the equipment tags (P-101A is unit 1) is proposed as the tag-prefix unit, waiting for the user
    expect(r.extras.tagSuggestion?.id).toBe('eqnum');
    expect(r.extras.tagSuggestion!.cells.map((c) => c.value).sort()).toEqual(['1', '2', '3', '4', '5', '6', '7']);
    expect(r.set.schemes.find((s) => s.id === 'tagPrefix')!.inPath).toBe(false);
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
