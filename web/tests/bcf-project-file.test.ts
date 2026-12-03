// The project side file `xray-project.json` in a BCF zip: templates, issue types, issue sets and partitions travel with the issues.
import { readFileSync } from 'node:fs';
import { beforeAll, describe, expect, it } from 'vitest';
import { emptyProject } from '../src/bcf/model';
import type { BcfVersion } from '../src/bcf/model';
import { parseBcf } from '../src/bcf/parse';
import { PROJECT_FILE, PROJECT_FILE_MAX, buildProjectFile, headlessProjectData, mergeIssueSets, mergeTemplates, parseProjectFile, rememberProjectFile } from '../src/bcf/projectFile';
import { readZip } from '../src/bcf/zip';
import { writeBcf } from '../src/bcf/write';
import { BUILTIN_TEMPLATES } from '../src/issues/fieldModel';
import type { FieldTemplate, IssueField, IssueSet } from '../src/issues/fieldTypes';
import { createHeadlessContext } from '../src/ops/headlessContext';
import type { HeadlessContext } from '../src/ops/headlessContext';
import { createPartitionRuntime } from '../src/partition/runtime';
import { modelIfc, wasmPath } from './ifcsave-helpers';
import { topic } from './field-helpers-a';

const TPL: FieldTemplate[] = [
  ...BUILTIN_TEMPLATES,
  { name: 'Site', props: [{ name: 'Inspector', kind: 'person', default: 'Ann Planted-Name' }, { name: 'Score', kind: 'number', label: true }, { name: 'Note', kind: 'text', private: true, default: 'secret plan' }] },
];
const FIELD: IssueField = {
  level: { name: 'Level 02', storeyGuid: 'S0000000000000000000b1', elevation: 2.7, source: 'manual' },
  psets: { Field: { Specialty: 'Electrical', Area: 'North', Crew: 'C4', Due: '2026-12-20' }, Site: { Inspector: 'Ann Planted-Name', Score: 4, Note: 'private note' } },
  source: 'punch', externalId: 'P-17', anchor: { how: 'tag', tag: 'P-101A', property: 'Attr.Tag', tier: 'loose', candidates: ['A00000000000000000000A'] },
  location: { hash: 'abc', entries: [{ scheme: 'tagPrefix', kind: 'tagPrefix', key: 'P', name: 'Pumps', how: 'tag' }] },
};
const SETS: IssueSet[] = [{ name: 'Open electrical', kind: 'issue-criteria', query: 'Specialty = Electrical', guids: ['g1', 'g2'] }];

let hc: HeadlessContext;
beforeAll(async () => {
  const bytes = new Uint8Array(readFileSync(modelIfc('Process-Plant.ifc')));
  hc = await createHeadlessContext({ files: [{ name: 'Process-Plant.ifc', bytes }], wasmPath, io: { read: async () => { throw new Error('no'); }, write: async () => undefined } });
});

const memStorage = (): { getItem(k: string): string | null; setItem(k: string, v: string): void } => {
  const m = new Map<string, string>();
  return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => void m.set(k, v) };
};

async function allText(bytes: Uint8Array): Promise<string> {
  const out: string[] = [];
  for (const e of readZip(bytes)) if (!e.isDirectory) out.push(new TextDecoder().decode(await e.read()));
  return out.join('\n');
}

describe.each(['2.1', '3.0'] as BcfVersion[])('xray-project.json in BCF %s', (version) => {
  it('carries templates, types, issue sets and partitions; every issue property round trips', async () => {
    const scene = hc.ctx.model!.scene;
    const rtA = createPartitionRuntime({ scene, modelSetId: 'model-A', storage: memStorage(), yielder: async () => undefined });
    const set = await rtA.ensure();
    const cell = set.schemes.find((s) => s.id === 'storey')!.cells[0]!;
    rtA.rename('storey', cell.key, 'Main floor');
    await rtA.compute({ clusterGap: 9, tagPattern: '^P-\\d+' });
    const stored = rtA.stored()!;

    const p = emptyProject(version);
    p.extensions.topicTypes = ['Snag'];
    p.topics.push(topic({ topicType: 'Punch', title: 'Pump leak' }, FIELD));
    const bytes = await writeBcf(p, version, { templates: TPL, includePrivate: true, project: { templates: TPL, issueSets: [{ model: 'plant.ifc', sets: SETS }], partitions: [stored] } });
    const names = readZip(bytes).map((e) => e.name);
    expect(names).toContain(PROJECT_FILE);
    expect(names).toContain('bcf.version');

    const back = await parseBcf(bytes);
    const pf = back.projectFile!;
    expect(pf.templates.find((t) => t.name === 'Site')!.props.map((x) => x.name)).toEqual(['Inspector', 'Score', 'Note']);
    expect(pf.extensions.topicTypes).toEqual(expect.arrayContaining(['Snag', 'Punch']));
    expect(pf.issueSets).toEqual([{ model: 'plant.ifc', sets: SETS }]);
    expect(pf.partitions).toHaveLength(1);
    expect(pf.partitions[0]!.params.clusterGap).toBe(9);
    expect(pf.partitions[0]!.params.tagPattern).toBe('^P-\\d+');
    expect(pf.partitions[0]!.schemes.find((s) => s.id === 'storey')!.cells.find((c) => c.key === cell.key)!.name).toBe('Main floor');
    // every per-issue property, private ones with the opt-in
    expect(back.topics[0]!.field).toEqual(FIELD);
  });

  it('leaves private properties out of the issues and the private defaults out of the templates without the opt-in', async () => {
    const p = emptyProject(version);
    p.topics.push(topic({}, FIELD));
    const bytes = await writeBcf(p, version, { templates: TPL });
    const back = await parseBcf(bytes);
    expect(back.topics[0]!.field!.psets!['Site']).toEqual({ Score: 4 });
    expect(back.topics[0]!.field!.level).toEqual(FIELD.level);
    expect(back.topics[0]!.field!.location).toEqual(FIELD.location);
    const text = await allText(bytes);
    expect(text).not.toContain('Planted-Name');
    expect(text).not.toContain('secret plan');
    expect(text).not.toContain('private note');
  });
});

describe('privacy and size', () => {
  it('writes no author names and no secret-named entries', () => {
    const built = buildProjectFile({
      templates: [...TPL, { name: 'api_token', props: [{ name: 'x', kind: 'text' }] }],
      extensions: { topicTypes: ['Issue', 'secretType'], topicStatuses: [], priorities: [], topicLabels: [] },
      issueSets: [{ model: 'm', sets: [{ name: 'password list', kind: 'issue-criteria', query: 'a', guids: [] }, ...SETS] }],
    })!;
    expect(built.text).not.toMatch(/Planted-Name|secret plan|api_token|secretType|password list/);
    expect(built.text).toContain('Open electrical');
    expect(built.text).not.toContain('"users"');
  });

  it('keeps the file under the cap, dropping guid lists first', () => {
    const big: IssueSet = { name: 'big', kind: 'issue-criteria', query: 'x', guids: Array.from({ length: 80000 }, (_, i) => `00000000-0000-4000-8000-${String(i).padStart(12, '0')}`) };
    const built = buildProjectFile({ issueSets: [{ model: 'm', sets: [big, { ...big, name: 'big2' }] }] })!;
    expect(built.bytes).toBeLessThanOrEqual(PROJECT_FILE_MAX);
    expect(built.trimmed).toContain('issue set guids');
    const read = parseProjectFile(built.text);
    expect(read.value!.issueSets[0]!.sets[0]!.query).toBe('x');
    expect(read.problems.join(' ')).toContain('left out');
    const tiny = buildProjectFile({ issueSets: [{ model: 'm', sets: [big] }] }, { max: 200 })!;
    expect(tiny.bytes).toBeLessThan(400);
    expect(buildProjectFile({})).toBeNull();
  });

  it('reads tolerantly', () => {
    expect(parseProjectFile('not json').value).toBeNull();
    expect(parseProjectFile('{"format":"other"}').value).toBeNull();
    const r = parseProjectFile(JSON.stringify({ format: 'xray-project', version: 9, templates: [{ nope: 1 }], issueSets: [{ model: '', sets: [] }, 3], partitions: [{ schema: 'bad' }], future: {} }));
    expect(r.value).not.toBeNull();
    expect(r.value!.templates).toEqual([]);
    expect(r.problems.length).toBeGreaterThan(0);
  });

  it('merges by name: the file wins, local entries stay', () => {
    const local: FieldTemplate[] = [{ name: 'A', props: [{ name: 'p', kind: 'text' }] }, { name: 'B', props: [] }];
    const m = mergeTemplates(local, [{ name: 'A', props: [{ name: 'q', kind: 'text' }] }, { name: 'C', props: [] }]);
    expect(m.merged.map((t) => t.name)).toEqual(['A', 'B', 'C']);
    expect(m.merged[0]!.props[0]!.name).toBe('q');
    expect([m.added, m.replaced]).toEqual([1, 1]);
    const s = mergeIssueSets([{ ...SETS[0]!, name: 'L' }, SETS[0]!], [{ ...SETS[0]!, query: 'new' }]);
    expect(s.merged.map((x) => x.name)).toEqual(['L', 'Open electrical']);
    expect(s.merged[1]!.query).toBe('new');
  });
});

describe('partitions on open', () => {
  it('applies renames, params and tag rule when the model identity matches, and refuses another model', async () => {
    const scene = hc.ctx.model!.scene;
    const src = createPartitionRuntime({ scene, modelSetId: 'same', storage: memStorage(), yielder: async () => undefined });
    const set = await src.ensure();
    const cell = set.schemes.find((s) => s.id === 'storey')!.cells[0]!;
    src.rename('storey', cell.key, 'Renamed deck');
    await src.compute({ clusterGap: 11, tagPattern: '^X-\\d+' });
    const bytes = await writeBcf(emptyProject('2.1'), '2.1', { project: { partitions: [src.stored()!] } });
    const pf = (await parseBcf(bytes)).projectFile!;

    // state cleared: a fresh runtime with empty storage, already computed with defaults
    const storage = memStorage();
    const fresh = createPartitionRuntime({ scene, modelSetId: 'same', storage, yielder: async () => undefined });
    await fresh.ensure();
    expect(fresh.params().clusterGap).not.toBe(11);
    expect(await fresh.applyStored(pf.partitions[0]!)).toBe(true);
    expect(fresh.params().clusterGap).toBe(11);
    expect(fresh.params().tagPattern).toBe('^X-\\d+');
    expect(fresh.current()!.schemes.find((s) => s.id === 'storey')!.cells.find((c) => c.key === cell.key)!.name).toBe('Renamed deck');
    expect(storage.getItem('xray.partitions.same')).toContain('Renamed deck');

    // another model: refused, nothing changes
    const other = createPartitionRuntime({ scene, modelSetId: 'other', storage: memStorage(), yielder: async () => undefined });
    expect(await other.applyStored(pf.partitions[0]!)).toBe(false);
    expect(other.stored()).toBeNull();

    // not computed yet: the stored form is taken, the first compute starts from it
    const lazy = createPartitionRuntime({ scene, modelSetId: 'same', storage: memStorage(), yielder: async () => undefined });
    expect(await lazy.applyStored(pf.partitions[0]!)).toBe(true);
    expect(lazy.current()).toBeNull();
    const first = await lazy.ensure();
    expect(first.params.clusterGap).toBe(11);
    expect(first.schemes.find((s) => s.id === 'storey')!.cells.find((c) => c.key === cell.key)!.name).toBe('Renamed deck');
  });

  it('headless write passes the opened file on and adds the computed partitions', async () => {
    const owner = {};
    const rt = createPartitionRuntime({ scene: hc.ctx.model!.scene, modelSetId: 'h', storage: null, yielder: async () => undefined });
    await rt.ensure();
    rememberProjectFile(owner, { templates: [{ name: 'Carried', props: [] }], extensions: { topicTypes: ['Snag'], topicStatuses: [], priorities: [], topicLabels: [] }, issueSets: [{ model: 'm', sets: SETS }], partitions: [], version: 1, problems: [] });
    const pd = headlessProjectData(owner, rt, BUILTIN_TEMPLATES);
    const bytes = await writeBcf(emptyProject('3.0'), '3.0', { templates: pd.templates, project: pd });
    const pf = (await parseBcf(bytes)).projectFile!;
    expect(pf.templates.map((t) => t.name)).toContain('Carried');
    expect(pf.extensions.topicTypes).toContain('Snag');
    expect(pf.issueSets[0]!.sets).toEqual(SETS);
    expect(pf.partitions.map((p) => p.modelSetId)).toEqual(['h']);
  });
});
