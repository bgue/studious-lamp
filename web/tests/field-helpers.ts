// Shared by the field-import tests: synthetic scene models, a punch-list generator with its truth, a plan context and a fake console.
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import type { FieldHost, FieldTemplate, FieldTopic, ImportOptions, ParsedImport } from '../src/issues/fieldTypes';
import type { PlanCtx } from '../src/issues/importPlan';
import { levelStub } from '../src/issues/importPlan';
import { parseIssueCsv } from '../src/issues/importParse';
import { detectMapping } from '../src/issues/importMap';
import type { ElementRecord, SceneModel } from '../src/types';

export const fieldFixturePath = (n: string): string => resolve(dirname(fileURLToPath(import.meta.url)), 'fixtures/field', n);
export const fieldFixture = (n: string): string => readFileSync(fieldFixturePath(n), 'utf8');

export const guidOf = (i: number): string => `G${i.toString(36).padStart(21, '0')}`.slice(0, 22);

export interface ElSpec {
  name?: string;
  ifcClass?: string;
  /** IFC project coordinates of the bounds centre. */
  at: [number, number, number];
  props?: Record<string, string | number | boolean>;
  storey?: number | null;
  expressId?: number;
}

/** A SceneModel with originShift 0 (viewer x = IFC x, viewer y = IFC z, viewer z = -IFC y). Element ids are positions. */
export function sceneOf(specs: readonly ElSpec[], storeys: Array<{ name: string; elevation: number }> = [{ name: 'Level 1', elevation: 0 }, { name: 'Level 2', elevation: 3 }]): SceneModel {
  const elements: ElementRecord[] = specs.map((s, i) => ({
    id: i,
    globalId: guidOf(i),
    ...(s.expressId !== undefined ? { expressId: s.expressId } : {}),
    ifcClass: s.ifcClass ?? 'IfcPump',
    ...(s.name !== undefined ? { name: s.name } : {}),
    storey: s.storey === undefined ? 0 : s.storey,
    color: [1, 1, 1, 1],
    bounds: [s.at[0] - 0.5, s.at[2] - 0.5, -s.at[1] - 0.5, s.at[0] + 0.5, s.at[2] + 0.5, -s.at[1] + 0.5],
    ...(s.props ? { props: s.props } : {}),
  }));
  return {
    schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0],
    storeys: storeys.map((s, i) => ({ id: i, name: s.name, elevation: s.elevation, guid: `S${i}`.padEnd(22, '0') })),
    elements,
    relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] },
    byGlobalId: new Map(elements.map((e) => [e.globalId, e.id])),
  };
}

/** The model the fixtures punch-small.csv / .json were written against. Element i sits at x = 10 i. */
export function smallModel(): SceneModel {
  return sceneOf([
    { name: 'Pump A', at: [0, 0, 1], props: { 'Attr.Tag': 'P-101A' } },
    { name: 'Pump B', at: [10, 0, 1], props: { 'Attr.Tag': 'P-101B' } },
    { name: 'Valve', ifcClass: 'IfcValve', at: [20, 0, 1], props: { 'Attr.Tag': 'V-201' }, storey: 1 },
    { name: 'Pump C1', at: [30, 0, 1], props: { 'Attr.Tag': 'P-102' } },
    { name: 'Pump C2', at: [40, 0, 1], props: { 'Attr.Tag': 'P-102' } },
    { name: 'Mark holder', at: [50, 0, 1], props: { 'Pset_Mark.Mark': 'M-77' } },
    { name: 'Pump D', at: [60, 0, 1], props: { 'Attr.Tag': 'P-0103' } },
    { name: 'PUMP P-104B', at: [70, 0, 1] },
  ]);
}

export const FIELD_TEMPLATE: FieldTemplate = {
  name: 'Field',
  props: [
    { name: 'Specialty', kind: 'choice', options: ['Mechanical', 'Electrical'], label: true },
    { name: 'Crew', kind: 'text' },
    { name: 'Cost', kind: 'number' },
  ],
};

export function ctxOf(model: SceneModel | null, over: Partial<PlanCtx> = {}): PlanCtx {
  let g = 0;
  return {
    topics: [], model, georef: null, level: levelStub(model), author: 'tester', now: new Date('2026-12-03T10:00:00Z'),
    newGuid: () => `00000000-0000-4000-8000-${String(++g).padStart(12, '0')}`, nextPinNumber: () => 1, templates: [FIELD_TEMPLATE], ...over,
  };
}

export function optionsFor(parsed: ParsedImport, model: SceneModel | null, over: Partial<ImportOptions> = {}): ImportOptions {
  return {
    source: 'punch', mapping: detectMapping(parsed, { storeys: model?.storeys.map((s) => s.name) ?? [], templates: [FIELD_TEMPLATE] }),
    frame: 'ifc', unit: 'm', defaultType: 'Punch', tagProperties: ['Attr.Tag'], tiers: ['exact', 'loose'], updateStatus: false, keepPeople: false, ...over,
  };
}

export const parseCsv = (text: string): ParsedImport => parseIssueCsv(text);

export function fakeHost(model: SceneModel | null, over: Partial<FieldHost> = {}): FieldHost & { adopted: Array<{ create: FieldTopic[]; update: FieldTopic[] }>; events: Array<{ kind: string; data: Record<string, unknown> }> } {
  const adopted: Array<{ create: FieldTopic[]; update: FieldTopic[] }> = [];
  const events: Array<{ kind: string; data: Record<string, unknown> }> = [];
  let g = 0;
  return {
    adopted, events,
    model: () => model, georef: () => null, topics: () => [], adopt: (create, update) => { adopted.push({ create: [...create], update: [...update] }); },
    author: () => 'unknown', now: () => new Date('2026-12-03T10:00:00Z'), newGuid: () => `10000000-0000-4000-8000-${String(++g).padStart(12, '0')}`, nextPinNumber: () => 1,
    selection: () => [], select: () => {}, record: (kind, data) => { events.push({ kind, data }); }, templates: () => [FIELD_TEMPLATE], ...over,
  };
}

/** A console that remembers what was printed. */
export function fakeConsole(): { c: Pick<Console, 'group' | 'groupEnd' | 'log' | 'table'>; lines: string[]; tables: unknown[][]; all: string } {
  const lines: string[] = [];
  const tables: unknown[][] = [];
  return {
    lines, tables,
    c: { group: (s?: unknown) => { lines.push(`GROUP ${String(s)}`); }, groupEnd: () => { lines.push('END'); }, log: (s?: unknown) => { lines.push(String(s)); }, table: (t?: unknown) => { tables.push(t as unknown[]); lines.push('TABLE'); } },
    get all() { return lines.join('\n') + JSON.stringify(tables); },
  };
}

// ---------------------------------------------------------------- a punch list with its truth

export interface GeneratedList {
  csv: string;
  rows: number;
  /** Rows by tag with exactly one element. */
  byTag: number;
  /** Rows carrying a tag that exists nowhere (placed by xyz). */
  byXyz: number;
  unplaced: number;
  person: string;
}

const TAG_PROP = 'Pset_Mark.Mark';

/**
 * A model of `n` pumps and a CSV of `rows` issues about them. The tag of element i is `P-<i>` held in `Pset_Mark.Mark` (not in Attr.Tag),
 * 70 percent of the rows name a real tag, 20 percent a tag that is not in the model but carry coordinates, 10 percent nothing.
 * The planted person name must never reach the log.
 */
export function generatePunch(rows: number, model: SceneModel, person = 'Zebediah Plantedname'): GeneratedList {
  const n = model.elements.length;
  const lines = ['ID,Title,Type,Status,Priority,Tag,X,Y,Z,Level,Assignee,Specialty'];
  let byTag = 0, byXyz = 0, unplaced = 0;
  for (let i = 0; i < rows; i++) {
    const k = i % 10;
    let tag = '', x = '', y = '', z = '';
    if (k < 7) { tag = `P-${(i * 7) % n}`; byTag++; }
    else if (k < 9) { tag = `ZZ-${i}`; x = String(1 + (i % 50)); y = '1'; z = '1'; byXyz++; }
    else unplaced++;
    lines.push(`WO-${i},"Issue ${i}, with comma",${i % 2 ? 'Punch' : 'RFI'},Open,${['High', 'Low'][i % 2]},${tag},${x},${y},${z},Level ${1 + (i % 2)},${person},${i % 3 ? 'Mechanical' : 'Electrical'}`);
  }
  return { csv: lines.join('\n') + '\n', rows, byTag, byXyz, unplaced, person };
}

/** A model for `generatePunch`: element i carries tag `P-<i>` in Pset_Mark.Mark and `extra` noise values. */
export function pumpModel(n: number, extra = 22): SceneModel {
  const specs: ElSpec[] = [];
  for (let i = 0; i < n; i++) {
    const props: Record<string, string | number | boolean> = { [TAG_PROP]: `P-${i}`, 'Attr.ObjectType': `Type ${i % 40}`, 'Attr.Description': `Centrifugal pump ${i % 97}` };
    for (let k = 0; k < extra; k++) props[`Pset_Noise${k % 5}.V${k}`] = k % 3 === 0 ? (i + k) % 1000 : k % 3 === 1 ? ((i * k) % 2 === 0) : `Item ${(i * 31 + k) % 5000}`;
    specs.push({ name: `Pump ${i}`, at: [(i % 100) * 2, Math.floor(i / 100) * 2, 1], props });
  }
  return sceneOf(specs);
}

// ---------------------------------------------------------------- STEP text

/** A STEP file of `psets` property sets, each held by one element (`IFCPUMP`), with `EquipmentTag` = `T-<i>`. About 300 bytes per element. */
export function bigStep(elements: number): { text: string; expressOf: (i: number) => number } {
  const out: string[] = ['ISO-10303-21;', 'HEADER;', "FILE_SCHEMA(('IFC4'));", 'ENDSEC;', 'DATA;'];
  const expressOf = (i: number): number => 1000 + i * 6;
  for (let i = 0; i < elements; i++) {
    const e = expressOf(i);
    out.push(`#${e}=IFCPUMP('${guidOf(i)}',$,'Pump ${i}',$,$,$,$,$,.CENTRIFUGAL.);`);
    out.push(`#${e + 1}=IFCPROPERTYSINGLEVALUE('EquipmentTag',$,IFCIDENTIFIER('T-${i}'),$);`);
    out.push(`#${e + 2}=IFCPROPERTYSINGLEVALUE('Manufacturer',$,IFCLABEL('Acme ${i % 50}'),$);`);
    out.push(`#${e + 3}=IFCPROPERTYSINGLEVALUE('Power',$,IFCPOWERMEASURE(${(i % 90) + 1}.5),$);`);
    out.push(`#${e + 4}=IFCPROPERTYSET('${guidOf(i + 1e6)}',$,'Pset_PlantTag',$,(#${e + 1},#${e + 2},#${e + 3}));`);
    out.push(`#${e + 5}=IFCRELDEFINESBYPROPERTIES('${guidOf(i + 2e6)}',$,$,$,(#${e}),#${e + 4});`);
  }
  out.push('ENDSEC;', 'END-ISO-10303-21;');
  return { text: out.join('\n'), expressOf };
}
