// Subsets and batches of the overhead export: parameter checks, where / near / bbox, splitBy groups and file names, the job file, the index
// page and the script `export` statement. The CLI on the process plant is in issues-overhead-batch-cli.test.ts.
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import type { OpCatalog } from '../src/anim/script/compiler';
import { parseScript } from '../src/anim/script/parser';
import { STATEMENT_WORDS } from '../src/anim/script/parser';
import { highlightLine } from '../src/anim/script/highlight';
import { STATEMENT_HELP } from '../src/anim/script/scriptHelp';
import { SubsetError, fileNameOf, groupTopics, parseJobs, resolveNear, slugOf, subsetTopics, uniqueName } from '../src/issues/issueSubset';
import { buildIndexHtml } from '../src/issues/overheadIndex';
import { parseRegion, regionText, resolveRegion } from '../src/issues/overheadRegion';
import { ISSUE_OPS } from '../src/issues/ops';
import { gate } from '../src/ops/gate';
import { checkParams } from '../src/ops/schema';
import { createRegistry } from '../src/ops/registry';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { SceneModel } from '../src/types';
import { topic } from './field-helpers-a';

const scene = {
  schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0],
  storeys: [{ id: 0, name: 'Grade', elevation: 0 }, { id: 1, name: 'Deck', elevation: 4 }],
  elements: [], relations: [], byGlobalId: new Map(),
} as unknown as SceneModel;

const mk = (n: number, type: string, prio: string, level: string, x: number, y: number, area: string, status = 'Open'): FieldTopic =>
  topic({ topicType: type, topicStatus: status, priority: prio, pinNumber: n, title: `Issue ${n}`, pin: { position: [x, y, level === 'Deck' ? 4.5 : 0.5] } },
    { level: { name: level, elevation: level === 'Deck' ? 4 : 0, source: 'import' }, psets: { Field: { Area: area } } });

const topics: FieldTopic[] = [
  mk(1, 'Punch', 'High', 'Grade', 0, 0, 'North'),
  mk(2, 'RFI', 'Critical', 'Grade', 10, 0, 'North'),
  mk(3, 'Punch', 'Low', 'Deck', 12, 0, 'South'),
  mk(4, 'Punch', 'High', 'Deck', 50, 50, 'South', 'Closed'),
  mk(5, 'Inspection', 'Medium', 'Grade', 30, 0, 'North'),
];
const nums = (r: { topics: FieldTopic[] }): number[] => r.topics.map((t) => t.pinNumber!).sort((a, b) => a - b);

describe('region bbox', () => {
  it('parses four numbers in any corner order and keeps a text form', () => {
    expect(parseRegion('bbox:10,20,0,5')).toEqual({ kind: 'bbox', rect: [0, 5, 10, 20] });
    expect(regionText(parseRegion('bbox:0,0,40,25.5'))).toBe('bbox:0,0,40,25.5');
  });
  it('refuses a rectangle without four numbers or without area', () => {
    for (const bad of ['bbox:', 'bbox:1,2,3', 'bbox:a,b,c,d', 'bbox:0,0,0,5']) expect(() => parseRegion(bad), bad).toThrow(/bbox/);
  });
  it('holds the pins inside it and names the file area', () => {
    const r = resolveRegion(parseRegion('bbox:-1,-1,11,1'), { scene, partition: null, box: null });
    expect(topics.filter((t) => r.issue(t)).map((t) => t.pinNumber)).toEqual([1, 2]);
    expect(r.slug).toBe('area');
  });
});

describe('where, near, sameLevel', () => {
  it('where is the issue query language', () => {
    expect(nums(subsetTopics(topics, scene, { where: "Priority IN ('High', 'Critical')" }))).toEqual([1, 2, 4]);
    expect(nums(subsetTopics(topics, scene, { where: "Status = 'Open' AND Field.Area = 'South'" }))).toEqual([3]);
    expect(nums(subsetTopics(topics, scene, { where: "level = 'Deck'" }))).toEqual([3, 4]);
    expect(nums(subsetTopics(topics, scene, {}))).toEqual([1, 2, 3, 4, 5]);
  });
  it('a bad query says where and why', () => {
    expect(() => subsetTopics(topics, scene, { where: "Priority = = 'High'" })).toThrow(/^where:/);
  });
  it('near takes a point, an issue number or an issue title, with a plan radius', () => {
    expect(nums(subsetTopics(topics, scene, { near: '0,0', radius: 11 }))).toEqual([1, 2]);
    expect(nums(subsetTopics(topics, scene, { near: '#2', radius: 3 }))).toEqual([2, 3]);
    expect(nums(subsetTopics(topics, scene, { near: 'Issue 5', radius: 5 }))).toEqual([5]);
    const r = subsetTopics(topics, scene, { near: '0,0,0', radius: 15, where: "type = 'Punch'" });
    expect(nums(r)).toEqual([1, 3]);
    expect(r.text).toContain('within 15 m');
    expect(r.centre).toEqual([0, 0, 0]);
  });
  it('near finds the reference among all issues even when where leaves it out', () => {
    expect(nums(subsetTopics(topics, scene, { near: '#2', radius: 3, where: "type = 'Punch'" }))).toEqual([3]);
  });
  it('sameLevel keeps the level of the reference', () => {
    expect(nums(subsetTopics(topics, scene, { near: '#2', radius: 3, sameLevel: true }))).toEqual([2]);
    expect(nums(subsetTopics(topics, scene, { near: '0,0,4.2', radius: 15, sameLevel: true }))).toEqual([3]);
  });
  it('says what is missing', () => {
    expect(() => subsetTopics(topics, scene, { near: '#2' })).toThrow(/radius/);
    expect(() => subsetTopics(topics, scene, { near: '#99', radius: 5 })).toThrow(SubsetError);
    expect(() => subsetTopics(topics, scene, { sameLevel: true })).toThrow(/needs near/);
    expect(() => subsetTopics(topics, scene, { near: '1,2', radius: 5, sameLevel: true })).toThrow(/no level/);
    expect(() => resolveNear('nobody', topics, scene)).toThrow(/near:/);
  });
});

describe('splitBy groups and file names', () => {
  it('groups by level in elevation order, by priority by weight, by type and by a property', () => {
    expect(groupTopics(topics, scene, 'level').map((g) => [g.key, g.topics.length])).toEqual([['Grade', 3], ['Deck', 2]]);
    expect(groupTopics(topics, scene, 'priority').map((g) => g.key)).toEqual(['Critical', 'High', 'Medium', 'Low']);
    expect(groupTopics(topics, scene, 'type').map((g) => g.key)).toEqual(['Inspection', 'Punch', 'RFI']);
    expect(groupTopics(topics, scene, 'Field.Area').map((g) => [g.key, g.slug, g.topics.length])).toEqual([['North', 'North', 3], ['South', 'South', 2]]);
    expect(groupTopics(topics, scene, 'status').map((g) => g.label)).toEqual(['Status Closed', 'Status Open']);
  });
  it('puts issues without a value last as "none"', () => {
    const g = groupTopics([...topics, topic({ title: 'bare' })], scene, 'level');
    expect(g.map((x) => x.key)).toEqual(['Grade', 'Deck', 'none']);
    expect(g[2]!.slug).toBe('no-level');
  });
  it('a level slug drops the elevation of the name', () => {
    const t = mk(7, 'Punch', 'High', 'Rack tier 1 +5.0', 0, 0, 'N');
    expect(groupTopics([t], scene, 'level')[0]!.slug).toBe('Rack-tier-1');
  });
  it('an unknown column lists what works', () => {
    expect(() => groupTopics(topics, scene, 'colour')).toThrow(/splitBy: no issue column "colour".*level, unit/);
    expect(() => groupTopics(topics, scene, ' ')).toThrow(/splitBy/);
  });
  it('names: model-group-look, the old name for a single file, templates, no clashes, nothing unsafe', () => {
    expect(fileNameOf({ model: 'Process-Plant.ifc', region: 'level-Grade', look: 'glow' }, 'html')).toBe('Process-Plant-issues-level-Grade.html');
    expect(fileNameOf({ model: 'Process-Plant.ifc', region: 'model', group: 'Grade', look: 'glow' }, 'html')).toBe('Process-Plant-Grade-glow.html');
    expect(fileNameOf({ model: 'm.ifc', region: 'model', look: 'ghost', job: 'north open' }, 'svg')).toBe('m-north-open-ghost.svg');
    expect(fileNameOf({ model: 'm.ifc', region: 'model', group: 'High', look: 'solid', n: 3 }, 'html', '{n}-{group}-{model}')).toBe('3-High-m.html');
    expect(fileNameOf({ model: 'm.ifc', region: 'model', look: 'solid' }, 'html', 'a/../b c.html')).toBe('a-.-b-c.html');
    expect(() => fileNameOf({ model: 'm', region: 'x', look: 'y' }, 'html', '{nope}')).toThrow(/unknown field/);
    expect(() => fileNameOf({ model: 'm', region: 'x', look: 'y' }, 'html', '///')).toThrow(/empty/);
    const taken = new Set(['index.html']);
    expect([uniqueName('a.html', taken), uniqueName('a.html', taken), uniqueName('A.html', taken), uniqueName('index.html', taken)]).toEqual(['a.html', 'a-2.html', 'A-3.html', 'index-2.html']);
    expect(slugOf('Rack tier 1 / x?')).toBe('Rack-tier-1-x');
  });
});

describe('job file', () => {
  it('reads a list, or defaults and jobs where a job overrides the defaults', () => {
    expect(parseJobs('[{"name":"a","where":"x = 1"},{"splitBy":"level","radius":5}]')).toHaveLength(2);
    const j = parseJobs('{"defaults":{"format":"html","look":"glow"},"jobs":[{"name":"a"},{"name":"b","look":"ghost"}]}');
    expect(j).toEqual([{ name: 'a', format: 'html', look: 'glow' }, { name: 'b', format: 'html', look: 'ghost' }]);
  });
  it('names the job and the field that is wrong', () => {
    expect(() => parseJobs('nope')).toThrow(/not JSON/);
    expect(() => parseJobs('[]')).toThrow(/no jobs/);
    expect(() => parseJobs('{"x":1}')).toThrow(/list of jobs/);
    expect(() => parseJobs('[1]')).toThrow(/jobs\[0\]: expected an object/);
    expect(() => parseJobs('[{"name":"a"},{"radius":"far"}]')).toThrow(/jobs\[1\]\.radius: expected number/);
    expect(() => parseJobs('[{"colour":"red"}]')).toThrow(/jobs\[0\]\.colour: unknown job field/);
    expect(() => parseJobs('[{"format":"pdf"}]')).toThrow(/format/);
    expect(() => parseJobs('[{"props":[1]}]')).toThrow(/list of texts/);
  });
});

describe('the operators', () => {
  const reg = createRegistry();
  for (const op of ISSUE_OPS) reg.register(op);
  const schema = (id: string) => reg.get(id)!.params;
  it('issues.overhead takes the subset parameters and refuses unknown ones and wrong types', () => {
    expect(checkParams(schema('issues.overhead'), { where: "Priority = 'High'", near: '#12', radius: 15, sameLevel: true, splitBy: 'level', title: 't', fileName: '{model}', region: 'bbox:0,0,5,5' }).ok).toBe(true);
    expect(checkParams(schema('issues.overhead'), { radius: -1 })).toMatchObject({ ok: false, message: expect.stringContaining('radius') });
    expect(checkParams(schema('issues.overhead'), { radius: 'far' })).toMatchObject({ ok: false });
    expect(checkParams(schema('issues.overhead'), { splitting: 'level' })).toMatchObject({ ok: false, message: expect.stringContaining('unknown parameter') });
  });
  it('issues.overheadBatch takes jobs or a job file', () => {
    expect(checkParams(schema('issues.overheadBatch'), { jobs: [{ name: 'a' }] }).ok).toBe(true);
    expect(checkParams(schema('issues.overheadBatch'), { jobsFile: { $file: 'jobs.json' } }).ok).toBe(true);
    expect(checkParams(schema('issues.overheadBatch'), { jobs: 'jobs.json' })).toMatchObject({ ok: false });
  });
  it('is an export operator that a script may run only with the export statement', () => {
    expect(reg.get('issues.overhead')).toMatchObject({ effect: 'export' });
    expect(reg.get('issues.overhead')!.surfaces).toContain('script');
    expect(reg.get('issues.overheadBatch')!.surfaces).toContain('script'); // an export operator: a script runs it only behind `export`
    expect(gate('export', 'script')).toMatchObject({ code: 'not_allowed' });
    expect(gate('export', 'script', { scriptExport: true })).toBeNull();
    expect(gate('write', 'script', { scriptExport: true })).toMatchObject({ code: 'not_allowed' });
    expect(gate('destructive', 'script', { scriptExport: true })).toMatchObject({ code: 'not_allowed' });
  });
});

describe('index page', () => {
  it('lists the files with counts and is self-contained', () => {
    const html = buildIndexHtml({ title: 'Plant <views>', modelName: 'Plant', date: new Date('2026-12-01T00:00:00Z'), rows: [{ file: 'a b.html', label: 'Level Grade', issues: 9, bytes: 2048, detail: 'Whole model' }, { file: 'c.html', label: 'Level Deck', issues: 1, bytes: 100, detail: '' }] });
    expect(html).toContain('<a href="a%20b.html">a b.html</a>');
    expect(html).toContain('2 files, 10 issues');
    expect(html).toContain('Plant &lt;views&gt;');
    expect(html).not.toMatch(/https?:|<script|<link|<img|src=/);
  });
});

describe('script: export statement', () => {
  const OPS: Record<string, { effect: string; surfaces: string[]; params: any }> = {
    'issues.overhead': { effect: 'export', surfaces: ['script', 'cli'], params: schemaOf('issues.overhead') },
    'issues.overheadBatch': { effect: 'export', surfaces: ['cli'], params: schemaOf('issues.overheadBatch') },
    'model.info': { effect: 'read', surfaces: ['script'], params: { type: 'object', properties: {}, additionalProperties: false } },
    'issues.delete': { effect: 'destructive', surfaces: ['script'], params: { type: 'object', properties: {} } },
  };
  function schemaOf(id: string) { const r = createRegistry(); for (const o of ISSUE_OPS) r.register(o); return r.get(id)!.params; }
  const catalog: OpCatalog = { get: (id) => OPS[id], list: () => Object.keys(OPS).map((id) => ({ id })) };
  const compile = (t: string) => compileScript(t, { ops: catalog });
  const errors = (t: string): string[] => compile(t).errors.filter((e) => e.severity === 'error').map((e) => e.message);

  it('parses like run, flagged as an export', () => {
    const { program, errors: e } = parseScript('export issues.overhead(format = "html", where = "Priority = \'High\'", splitBy = "level")');
    expect(e).toEqual([]);
    expect(program.body[0]).toMatchObject({ kind: 'run', op: 'issues.overhead', export: true });
    expect((program.body[0] as { args: unknown[] }).args).toHaveLength(3);
    expect(STATEMENT_WORDS).toContain('export');
  });
  it('emits an op cue with export set, params checked against the schema', () => {
    const r = compile('wait 1 second\nexport issues.overhead(format = "html", where = "Priority = \'High\'", near = "#12", radius = 15, sameLevel = true)');
    expect(r.errors).toEqual([]);
    expect(r.score!.cues.filter((c) => c.kind === 'op')).toEqual([expect.objectContaining({ kind: 'op', at: 1, op: 'issues.overhead', export: true, params: expect.objectContaining({ format: 'html', radius: 15, sameLevel: true, look: 'current' }) })]);
  });
  it('run refuses an export operator and export refuses the others, each saying which to use', () => {
    expect(errors('run issues.overhead(format = "html")')).toEqual(['The operator "issues.overhead" cannot run from a script.']);
    expect(compile('run issues.overhead').errors[0]!.hint).toMatch(/export issues\.overhead/);
    expect(errors('export model.info')).toEqual(['The operator "model.info" does not export a file from a script.']);
    expect(compile('export model.info').errors[0]!.hint).toMatch(/run model\.info/);
    expect(errors('export issues.delete')[0]).toMatch(/does not export a file/);
    expect(errors('export issues.overheadBatch')[0]).toMatch(/does not export a file/);
  });
  it('checks parameters, and explains a missing operator or a stray word', () => {
    expect(errors('export issues.overhead(radius = "far")')[0]).toMatch(/radius/);
    expect(errors('export issues.overhead(splitt = "level")')[0]).toMatch(/splitt/);
    for (const bad of ['export', 'export 3', 'export issues.overhead(format = "html" extra)', 'export issues.overhead extra']) expect(parseScript(bad).errors.length, bad).toBeGreaterThan(0);
  });
  it('is in the help and the highlight', () => {
    expect(STATEMENT_HELP.some((h) => h.id === 'export' && /export issues\.overhead/.test(h.example))).toBe(true);
    expect(highlightLine('export issues.overhead(format = "html")')[0]).toMatchObject({ text: 'export', cls: 'kw' });
  });
});
