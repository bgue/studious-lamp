// The overhead view of the issues: the classes of the plan, region selection, the SVG and HTML builders
// (well-formed, nothing external, no private property and no person), and the operator headless on Process-Plant with the sample punch list.
import { mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, describe, expect, it, vi } from 'vitest';
import { parseBcf } from '../src/bcf/parse';
import { createHeadlessContext } from '../src/ops/headlessContext';
import { registerBuiltinOps } from '../src/ops/builtin';
import { createRegistry } from '../src/ops/registry';
import { DEFAULT_MAX_RECTS, footKind, prepareFootprints } from '../src/issues/overheadFootprints';
import { cellChoices, cellExtents, parseRegion, resolveRegion, withRect } from '../src/issues/overheadRegion';
import { buildOverhead, overheadFileName, plainIssueSet } from '../src/issues/overheadModel';
import type { OverheadSource } from '../src/issues/overheadModel';
import { buildOverheadHtml, buildOverheadSvg, inkFor, niceScale, xml } from '../src/issues/overheadSvg';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { ElementRecord, SceneModel } from '../src/types';
import type { PartitionSet } from '../src/partition/types';
import { modelIfc, wasmPath } from './ifcsave-helpers';
import { topic } from './field-helpers-a';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

vi.setConfig({ testTimeout: 240000 });

// ---------------------------------------------------------------- helpers

/** A tiny XML checker: tags balance, attributes are quoted, entities are known, nothing else is left open. */
function checkXml(text: string): string[] {
  const problems: string[] = [];
  const stack: string[] = [];
  const re = /<(\/?)([A-Za-z][\w:.-]*)((?:\s+[\w:.-]+\s*=\s*(?:"[^"]*"|'[^']*'))*)\s*(\/?)>|<\?[\s\S]*?\?>|<!--[\s\S]*?-->/g;
  let pos = 0;
  let m: RegExpExecArray | null;
  const body = text.replace(/^<\?xml[^>]*\?>\s*/, '');
  while ((m = re.exec(body))) {
    const between = body.slice(pos, m.index);
    if (/<|>/.test(between.replace(/&[a-z]+;/g, ''))) problems.push(`stray angle bracket near "${between.slice(0, 40)}"`);
    for (const e of between.matchAll(/&([^;\s]*);?/g)) if (!/^(amp|lt|gt|quot|apos|#\d+)$/.test(e[1]!) || !e[0].endsWith(';')) problems.push(`bad entity ${e[0]}`);
    pos = m.index + m[0].length;
    if (!m[2]) continue;
    if (m[1]) { if (stack.pop() !== m[2]) problems.push(`unbalanced </${m[2]}>`); } else if (!m[4]) stack.push(m[2]);
    for (const a of (m[3] ?? '').matchAll(/"([^"]*)"/g)) if (/[<]|&(?!(amp|lt|gt|quot|apos|#\d+);)/.test(a[1]!)) problems.push(`bad attribute value ${a[1]!.slice(0, 30)}`);
  }
  if (body.slice(pos).trim()) problems.push(`trailing text ${body.slice(pos, pos + 30)}`);
  if (stack.length) problems.push(`open: ${stack.join(',')}`);
  return problems;
}
const svgOf = (html: string): string => /<svg[\s\S]*<\/svg>/.exec(html)![0];
const noExternal = (s: string): void => {
  expect(s.replace(/xmlns="http:\/\/www\.w3\.org\/2000\/svg"/g, '')).not.toMatch(/https?:|\/\/[a-z]|href=|src=|url\(|@import|<link|<script[^>]*src|<img|<use\b|<image\b|<iframe/i);
};

const el = (id: number, ifcClass: string, b: [number, number, number, number, number, number], extra: Partial<ElementRecord> = {}): ElementRecord =>
  ({ id, globalId: `G${String(id).padStart(21, '0')}`, ifcClass, name: `E${id}`, storey: null, color: [1, 1, 1, 1], bounds: b, ...extra } as ElementRecord);

/** Viewer frame bounds for an IFC box (x0,y0,z0,x1,y1,z1) with a zero origin shift: [x, z, -y]. */
const vb = (x0: number, y0: number, z0: number, x1: number, y1: number, z1: number): [number, number, number, number, number, number] => [x0, z0, -y1, x1, z1, -y0];

function scene(elements: ElementRecord[], storeys = [{ id: 0, name: 'Grade', elevation: 0 }, { id: 1, name: 'Deck', elevation: 4 }]): SceneModel {
  return { schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys, elements, relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map(elements.map((e) => [e.globalId, e.id])) } as unknown as SceneModel;
}

function pinTopic(n: number, x: number, y: number, z: number, o: Partial<FieldTopic> = {}, level?: string): FieldTopic {
  return topic({ pinNumber: n, title: `Issue ${n}`, topicType: n % 3 === 0 ? 'RFI' : 'Punch', pin: { position: [x, y, z] }, ...o }, level ? { level: { name: level, source: 'manual' } } : undefined);
}

function source(sc: SceneModel, topics: FieldTopic[], over: Partial<OverheadSource> = {}): OverheadSource {
  return {
    modelName: 'Plant.ifc', scene: sc, partition: null, box: null, issues: () => plainIssueSet(topics, sc), isPrivate: () => false, people: false,
    numberOf: (t) => t.pinNumber ?? 0, ...over,
  };
}

// ---------------------------------------------------------------- footprints

describe('footprint layers', () => {
  it('sorts classes into layers and leaves out what a plan does not draw', () => {
    expect(footKind('IfcSlab')).toBe('slab');
    expect(footKind('IfcRoof')).toBe('slab');
    expect(footKind('IfcWallStandardCase')).toBe('wall');
    expect(footKind('IfcColumn')).toBe('wall');
    expect(footKind('IfcPump')).toBe('equip');
    expect(footKind('IfcBuildingElementProxy')).toBe('equip');
    expect(footKind('IfcPipeSegment')).toBe('line');
    expect(footKind('IfcDuctSegment')).toBe('line');
    expect(footKind('IfcPipeFitting')).toBe('equip');
    for (const c of ['IfcSpace', 'IfcOpeningElement', 'IfcAnnotation', 'IfcGrid', 'IfcSite', 'IfcBuildingStorey']) expect(footKind(c)).toBeNull();
  });

  it('turns viewer bounds into plan rectangles (x east, y north) and keeps the heights', () => {
    const els = [el(0, 'IfcSlab', vb(1, 2, 0, 11, 7, 0.3))];
    const p = prepareFootprints(els, [100, 200, 5]);
    expect([...p.rect]).toEqual([101, 202, 111, 207]);
    expect([p.z[0], p.z[1]]).toEqual([5, 5.3]);
    expect(prepareFootprints(els, [0, 0, 0])).toBe(p); // cached on the array
  });
});

// ---------------------------------------------------------------- regions

describe('regions', () => {
  const els = [
    el(0, 'IfcSlab', vb(0, 0, -0.3, 20, 10, 0)),
    el(1, 'IfcWall', vb(0, 0, 0, 20, 0.2, 4)),
    el(2, 'IfcSlab', vb(0, 0, 3.7, 20, 10, 4)),
    el(3, 'IfcWall', vb(0, 0, 4, 20, 0.2, 8)),
    el(4, 'IfcPump', vb(100, 100, 0, 102, 102, 2)),
  ];
  const sc = scene(els);
  const part = {
    schemes: [{
      id: 'tagPrefix', kind: 'tagPrefix', role: 'unit', origin: 'derived', label: 'Unit', exclusive: true, inPath: true, coverage: 1,
      cells: [{ key: '20', name: 'Unit 20', naming: 'tag', count: 4, box: [0, 0, -1, 20, 10, 8] }, { key: '30', name: 'Unit 30', naming: 'tag', count: 1, box: [99, 99, 0, 103, 103, 2] }],
      cellOf: Int32Array.from([0, 0, 0, 0, 1]),
    }],
  } as unknown as PartitionSet;

  it('parses the text form and says what is wrong', () => {
    expect(parseRegion('model')).toEqual({ kind: 'model' });
    expect(parseRegion('')).toEqual({ kind: 'model' });
    expect(parseRegion('box')).toEqual({ kind: 'box' });
    expect(parseRegion('level:Deck 2')).toEqual({ kind: 'level', name: 'Deck 2' });
    expect(parseRegion('cell:tagPrefix/20')).toEqual({ kind: 'cell', scheme: 'tagPrefix', key: '20' });
    expect(() => parseRegion('cell:20')).toThrow(/cell:<scheme>\/<key>/);
    expect(() => parseRegion('level:')).toThrow(/storey name/);
    expect(() => parseRegion('floor')).toThrow(/not model/);
  });

  it('a level takes the elements of its height band (the floor slab with it) and the issues of its name or height', () => {
    const r = resolveRegion(parseRegion('level:Grade'), { scene: sc, partition: null, box: null });
    expect([0, 1, 2, 3, 4].filter((i) => r.element(i))).toEqual([0, 1, 4]);
    const d = resolveRegion(parseRegion('level:deck'), { scene: sc, partition: null, box: null });
    expect([0, 1, 2, 3, 4].filter((i) => d.element(i))).toEqual([2, 3]);
    expect(d.label).toBe('Level Deck');
    expect(d.slug).toBe('level-Deck');
    const a = pinTopic(1, 1, 1, 0.1, {}, 'Grade');
    const b = pinTopic(2, 1, 1, 4.2); // no level: by height
    expect([a, b].map((t) => r.issue(t))).toEqual([true, false]);
    expect([a, b].map((t) => d.issue(t))).toEqual([false, true]);
    expect(() => resolveRegion(parseRegion('level:Roof'), { scene: sc, partition: null, box: null })).toThrow(/the storeys are Grade, Deck/);
  });

  it('a cell takes its members, its location entry or its box', () => {
    const r = resolveRegion(parseRegion('cell:tagPrefix/30'), { scene: sc, partition: part, box: null });
    expect([0, 1, 2, 3, 4].filter((i) => r.element(i))).toEqual([4]);
    expect(r.footprint).toEqual([100, 100, 102, 102]);
    expect(r.label).toBe('Unit Unit 30');
    const inBox = pinTopic(1, 101, 101, 1);
    const out = pinTopic(2, 5, 5, 1);
    expect([inBox, out].map((t) => r.issue(t))).toEqual([true, false]);
    const byEntry = pinTopic(3, 5, 5, 1, {}, undefined);
    byEntry.field = { location: { entries: [{ scheme: 'tagPrefix', kind: 'tagPrefix', key: '30', name: 'Unit 30', how: 'tag' }] } };
    expect(r.issue(byEntry)).toBe(true);
    expect(cellChoices(part, 'tagPrefix').map((c) => c.key)).toEqual(['20', '30']);
    expect(() => resolveRegion(parseRegion('cell:tagPrefix/99'), { scene: sc, partition: part, box: null })).toThrow(/no cell "99"/);
    expect(() => resolveRegion(parseRegion('cell:nope/1'), { scene: sc, partition: part, box: null })).toThrow(/no scheme "nope"/);
    expect(() => resolveRegion(parseRegion('cell:tagPrefix/20'), { scene: sc, partition: null, box: null })).toThrow(/not computed/);
  });

  it('a cell without a box of its own gets one from its members (the partitions store none)', () => {
    const bare = { schemes: [{ ...(part as unknown as { schemes: Array<Record<string, unknown>> }).schemes[0], cells: [{ key: '20', name: 'Unit 20', naming: 'tag', count: 4 }, { key: '30', name: 'Unit 30', naming: 'tag', count: 1 }] }] } as unknown as PartitionSet;
    const ext = cellExtents(bare.schemes[0]!, prepareFootprints(els, [0, 0, 0]));
    expect(ext[0]).toEqual([0, 0, -0.3, 20, 10, 8]);
    expect(ext[1]).toEqual([100, 100, 0, 102, 102, 2]);
    const r = resolveRegion(parseRegion('cell:tagPrefix/30'), { scene: sc, partition: bare, box: null });
    expect(r.issue(pinTopic(1, 101, 101, 1))).toBe(true);
    expect(r.issue(pinTopic(2, 5, 5, 1))).toBe(false);
    const d = buildOverhead(source(sc, [pinTopic(1, 101, 101, 1)], { partition: bare }), { region: { kind: 'model' }, filter: true, units: true });
    // the most members first; the label of Unit 20 sits under the scale bar (the bottom left corner of the plan), so the plan drops that label and keeps the outline
    expect(d.outlines.map((o) => [o.label, ...o.rect])).toEqual([['', 0, 0, 20, 10], ['Unit 30', 100, 100, 102, 102]]);
  });

  it('the section box converts from the viewer frame; no box is an error', () => {
    expect(() => resolveRegion(parseRegion('box'), { scene: sc, partition: null, box: null })).toThrow(/no section box/);
    const r = resolveRegion(parseRegion('box'), { scene: sc, partition: null, box: vb(-1, -1, -1, 21, 11, 5) });
    expect([0, 1, 2, 3, 4].filter((i) => r.element(i))).toEqual([0, 1, 2, 3]);
    expect(r.issue(pinTopic(1, 10, 5, 1))).toBe(true);
    expect(r.issue(pinTopic(2, 50, 5, 1))).toBe(false);
  });

  it('a dragged rectangle narrows the region and names the file', () => {
    const base = resolveRegion(parseRegion('model'), { scene: sc, partition: null, box: null });
    const w = withRect(base, [90, 90, 110, 110], prepareFootprints(els, [0, 0, 0]));
    expect([0, 1, 2, 3, 4].filter((i) => w.element(i))).toEqual([4]);
    expect(w.slug).toBe('model-area');
    expect([pinTopic(1, 100, 100, 0), pinTopic(2, 5, 5, 0)].map((t) => w.issue(t))).toEqual([true, false]);
    expect(overheadFileName('My Plant.ifc', 'level-Grade', 'html')).toBe('My-Plant-issues-level-Grade.html');
  });
});

// ---------------------------------------------------------------- builders

describe('overhead data, SVG and HTML', () => {
  const els = [el(0, 'IfcSlab', vb(0, 0, -0.3, 40, 20, 0)), el(1, 'IfcWall', vb(0, 0, 0, 40, 0.3, 4)), el(2, 'IfcPump', vb(10, 10, 0, 12, 12, 2))];
  const sc = scene(els);
  const topics: FieldTopic[] = [
    pinTopic(1, 5, 5, 0.5, { assignedTo: 'Jane Planted', description: 'Secret description Quokka', creationAuthor: 'Author Planted', comments: [{ guid: 'c', author: 'Commenter Planted', date: '2026-01-01', text: 'comment text Wombat' } as never] }, 'Grade'),
    pinTopic(2, 11, 11, 0.5, { title: 'Pump <b> & "seal"' }, 'Grade'),
    pinTopic(3, 30, 15, 4.5, {}, 'Deck'),
    topic({ title: 'No pin here', pinNumber: 4 }, { level: { name: 'Grade', source: 'manual' } }),
  ];
  topics[0]!.field = { level: { name: 'Grade', source: 'manual' }, psets: { Field: { Specialty: 'Electrical', Crew: 'Crew Planted' } } };
  topics[1]!.field = { level: { name: 'Grade', source: 'manual' }, psets: { Field: { Specialty: 'Piping' } } };
  const src = source(sc, topics, { isPrivate: (s, p) => s === 'Field' && p === 'Crew' });
  const date = new Date('2026-12-04T10:00:00Z');

  it('collects the pins of the region with numbers, colours, legend and counts', () => {
    const d = buildOverhead(src, { region: { kind: 'level', name: 'Grade' }, filter: true, date });
    expect(d.pins.map((p) => p.n)).toEqual([1, 2]);
    expect(d.noPin).toBe(1);
    expect(d.byType).toEqual([['Punch', 2]]);
    expect(d.legend.map((l) => `${l.label}:${l.count}`)).toEqual(['Punch:2']);
    expect(d.regionLabel).toBe('Level Grade');
    expect(d.bounds[0]).toBeLessThan(0);
    expect(buildOverhead(src, { region: { kind: 'model' }, filter: true, date }).pins.map((p) => p.n)).toEqual([1, 2, 3]);
    // a dragged rectangle
    const a = buildOverhead(src, { region: { kind: 'model' }, rect: [0, 0, 8, 8], filter: true, date });
    expect(a.pins.map((p) => p.n)).toEqual([1]);
    expect(a.regionText).toBe('model+area');
    // the filter: only pins with a colour show
    const filtered: OverheadSource = { ...src, issues: (f) => (f ? { ...plainIssueSet(topics, sc), colours: new Map([[topics[1]!.guid, '#0072B2']]), filterText: "title = 'Pump'" } : plainIssueSet(topics, sc)) };
    expect(buildOverhead(filtered, { region: { kind: 'model' }, filter: true, date }).pins.map((p) => p.n)).toEqual([2]);
    expect(buildOverhead(filtered, { region: { kind: 'model' }, filter: false, date }).pins.map((p) => p.n)).toEqual([1, 2, 3]);
  });

  it('writes a standalone SVG that is well formed, self contained and says what it shows', () => {
    const d = buildOverhead(src, { region: { kind: 'model' }, filter: true, date });
    const svg = buildOverheadSvg(d);
    expect(checkXml(svg)).toEqual([]);
    noExternal(svg);
    expect(svg.startsWith('<?xml version="1.0" encoding="UTF-8"?>')).toBe(true);
    expect(svg).toContain('<style>');
    for (const t of ['Plant', 'Whole model', 'No filter (all issues)', '2026-12-04', 'RFI 1', 'Punch 2', 'Pins by Type']) expect(svg).toContain(t);
    expect((svg.match(/class="xo-pin"/g) ?? []).length).toBe(3);
    expect(svg).toContain('Pump &lt;b&gt; &amp; &quot;seal&quot;');
    expect(svg).toMatch(/class="xo-f xo-f-grade"/);
    expect(svg).toMatch(/class="xo-f" fill="#[0-9a-f]{6}" stroke="#[0-9a-f]{6}"/);
    expect(svg).toContain('N</text>');
    expect(svg.length).toBeLessThan(20000);
  });

  it('writes one HTML file with the SVG, a sortable table and a few lines of inline script', () => {
    const d = buildOverhead(src, { region: { kind: 'model' }, filter: true, props: ['Field.Specialty', 'specialty', 'Field.Crew', 'Nope.Prop'], date });
    const html = buildOverheadHtml(d);
    expect(checkXml(svgOf(html))).toEqual([]);
    noExternal(html);
    expect(html.startsWith('<!doctype html>')).toBe(true);
    expect((html.match(/<script/g) ?? []).length).toBe(2); // the table script and the Sun button's
    expect((html.match(/<tr id="xo-r/g) ?? []).length).toBe(3);
    expect(html).toContain('id="xo-p1"');
    expect(html).toContain('<button type="button">Field.Specialty</button>');
    expect(html).toContain('data-v="Electrical"');
    expect(d.propNames).toEqual(['Field.Specialty']);
    expect(d.droppedProps.sort()).toEqual(['Field.Crew', 'Nope.Prop']);
    for (const h of ['Type', 'Status', 'Priority', 'Title', 'Level / location']) expect(html).toContain(`>${h}</button>`);
    expect(html).toContain('Level / location');
    expect(html).not.toContain('Assignee');
  });

  it('keeps private properties, people, comments and descriptions out of both files', () => {
    const d = buildOverhead(src, { region: { kind: 'model' }, filter: true, props: ['Field.Crew', 'Field.Specialty'], date });
    for (const text of [buildOverheadSvg(d), buildOverheadHtml(d), JSON.stringify(d)]) {
      for (const secret of ['Jane Planted', 'Author Planted', 'Commenter Planted', 'Crew Planted', 'Quokka', 'Wombat']) expect(text).not.toContain(secret);
    }
    // the assignee is a column only with the opt-in
    const withPeople = buildOverhead({ ...src, people: true }, { region: { kind: 'model' }, filter: true, date });
    expect(buildOverheadHtml(withPeople)).toContain('Jane Planted');
    expect(buildOverheadSvg(withPeople)).not.toContain('Jane Planted');
  });

  it('small helpers: XML text, ink colour, nice scale lengths', () => {
    expect(xml('a<b>&"c"\u0001')).toBe('a&lt;b&gt;&amp;&quot;c&quot;');
    expect(inkFor('#F0E442')).toBe('#10151c');
    expect(inkFor('#0072B2')).toBe('#fff');
    expect(niceScale(0.5)).toMatchObject({ metres: 50, text: '50 m' });
    expect(niceScale(10).metres).toBe(1000);
  });
});

// ---------------------------------------------------------------- the operator, headless, on Process-Plant

describe('issues.overhead headless (Process-Plant, sample punch list)', () => {
  const dir = mkdtempSync(join(tmpdir(), 'xray-overhead-'));
  afterAll(() => rmSync(dir, { recursive: true, force: true }));
  const reg = createRegistry();
  registerBuiltinOps(reg);
  const writes = new Map<string, Uint8Array>();
  const csv = join(__dirname, '../public/samples/process-plant-punch.csv');
  const bcfPath = join(dir, 'punch.bcfzip');
  let bytes: Uint8Array;
  let cli = async (argv: string[]): Promise<{ code: number; out: string; err: string; json: any }> => ({ code: 1, out: '', err: '', json: null });

  it('imports the punch list, then writes SVG and HTML for a level and for the model', async () => {
    bytes = new Uint8Array(readFileSync(modelIfc('Process-Plant.ifc')));
    const hc = await createHeadlessContext({
      files: [{ name: 'Process-Plant.ifc', bytes }], wasmPath,
      io: { read: async (ref) => ({ name: ref.$file, bytes: new Uint8Array(readFileSync(ref.$file)) }), write: async (n, d) => { writes.set(n, typeof d === 'string' ? new TextEncoder().encode(d) : d); } },
    });
    const imp = await reg.run('issues.import', { file: { $file: csv }, tagProp: 'auto' }, hc.ctx);
    expect(imp.ok).toBe(true);
    const bcf = writes.get('issues.bcfzip')!;
    await import('node:fs').then((fs) => fs.writeFileSync(bcfPath, bcf));
    const project = await parseBcf(bcf);
    const pinned = project.topics.filter((t) => t.pin).length;
    expect(pinned).toBeGreaterThan(40);
    writes.clear();

    const hc2 = await createHeadlessContext({ files: [{ name: 'Process-Plant.ifc', bytes }], wasmPath, issues: bcf, io: hc.ctx.io });
    const names = hc2.ctx.model!.scene.storeys.map((s) => s.name);
    expect(names.length).toBeGreaterThan(0);
    const whole = await reg.run('issues.overhead', { region: 'model', format: 'html', props: ['Field.Specialty'] }, hc2.ctx);
    expect(whole).toMatchObject({ ok: true });
    if (!whole.ok) return;
    const v = whole.value as { file: string; issues: number; bytes: number; shapes: number; elements: number };
    expect(v.file).toBe('Process-Plant-issues-model.html');
    expect(v.issues).toBe(pinned);
    const html = new TextDecoder().decode(writes.get(v.file)!);
    expect(checkXml(svgOf(html))).toEqual([]);
    noExternal(html);
    expect((html.match(/<tr id="xo-r/g) ?? []).length).toBe(pinned);
    expect(v.bytes).toBeLessThan(400 * 1024);
    expect(v.shapes).toBeLessThanOrEqual(DEFAULT_MAX_RECTS);
    // one level: fewer elements, the issues of that level
    const level = names[0]!;
    const one = await reg.run('issues.overhead', { region: `level:${level}`, format: 'svg' }, hc2.ctx);
    expect(one).toMatchObject({ ok: true });
    if (one.ok) expect((one.value as { issues: number; file: string }).file).toMatch(/-issues-level-.*\.svg$/);
    // errors are said plainly
    expect(await reg.run('issues.overhead', { region: 'level:Nope' }, hc2.ctx)).toMatchObject({ ok: false, error: { code: 'bad_params', message: expect.stringContaining('the storeys are') } });
    expect(await reg.run('issues.overhead', { region: 'box' }, hc2.ctx)).toMatchObject({ ok: false, error: { code: 'bad_params', message: expect.stringContaining('no section box') } });
    expect(await reg.run('issues.overhead', { region: 'cell:nope/1' }, hc2.ctx)).toMatchObject({ ok: false, error: { code: 'bad_params' } });
  });

  it('xray run issues.overhead --param region=level:<name> --param format=html model.ifc --issues x.bcfzip --out plan.html', async () => {
    cli = async (argv) => {
      let out = '';
      let err = '';
      const code = (await run(argv, { out: (s: string) => (out += `${s}\n`), err: (s: string) => (err += `${s}\n`) })) as number;
      let json: unknown = null;
      try { json = JSON.parse(out); } catch { /* text */ }
      return { code, out, err, json };
    };
    const probe = await cli(['run', 'issues.overhead', '--param', 'region=level:Nope', modelIfc('Process-Plant.ifc'), '--issues', bcfPath, '--json']);
    const level = /storeys are ([^,"]+)/.exec(probe.json?.error?.message ?? '')?.[1];
    expect(level).toBeTruthy();
    const out = join(dir, 'plan.html');
    const r = await cli(['run', 'issues.overhead', '--param', `region=level:${level}`, '--param', 'format=html', modelIfc('Process-Plant.ifc'), '--issues', bcfPath, '--out', out]);
    expect(r.code).toBe(0);
    expect(r.json).toMatchObject({ ok: true, op: 'issues.overhead' });
    expect(r.err).toContain('[overhead]');
    const html = readFileSync(out, 'utf8');
    expect(html.startsWith('<!doctype html>')).toBe(true);
    expect(checkXml(svgOf(html))).toEqual([]);
    noExternal(html);
    expect((html.match(/<tr id="xo-r/g) ?? []).length).toBe((r.json.value as { issues: number }).issues);
  });

  it('the starting layout: --param panes / panel and the --panes / --panel flags reach the page; the default is both and closed; bad values are refused', async () => {
    const model = modelIfc('Process-Plant.ifc');
    const page = async (extra: string[]): Promise<{ code: number; html: string; err: string }> => {
      const out = join(dir, `lay-${Math.random().toString(36).slice(2)}.html`);
      const r = await cli(['run', 'issues.overhead', '--param', 'format=html', ...extra, model, '--issues', bcfPath, '--out', out]);
      return { code: r.code, html: r.code === 0 ? readFileSync(out, 'utf8') : '', err: r.err };
    };
    const def = await page([]);
    expect(def.html).toContain('data-panel="closed"');
    expect(def.html).toContain('data-panes="plan"'); // no 3D picture without --render
    expect(def.html).toContain('id="xo-pp"');
    expect(def.html).not.toContain('id="xo-pp-data"'); // photo bytes only: none here
    const open = await page(['--param', 'panel=open']);
    expect(open.html).toContain('class="xo-pp open" id="xo-pp"');
    const flag = await page(['--panel', 'open', '--panes', 'plan']);
    expect(flag.html).toContain('class="xo-pp open" id="xo-pp"');
    const none = await page(['--panel', 'none']);
    expect(none.html).not.toContain('id="xo-pp"');
    expect(none.html).not.toContain('id="xo-pp-data"');
    // the data of the panel is the public block: the issues of the page and no person (the CLI never opts in to people)
    const data = JSON.parse(/id="xray-issues"[^>]*>([\s\S]*?)<\/script>/.exec(def.html)![1]!).issues as Array<Record<string, unknown>>;
    expect(data.length).toBe((def.html.match(/<tr id="xo-r/g) ?? []).length);
    for (const d of data) for (const k of ['assignee', 'createdBy', 'modifiedBy']) expect(d).not.toHaveProperty(k);
    const bad = await page(['--param', 'panel=shut']);
    expect(bad.code).toBe(1);
    expect(bad.err).toContain('must be one of "open", "closed", "none"');
    expect((await page(['--param', 'panes=side'])).code).toBe(1);
  });

  it('a job file sets panes and panel per job, with defaults; a bad value names the job', async () => {
    const jobs = join(dir, 'layout-jobs.json');
    const outDir = join(dir, 'layout-out/');
    writeFileSync(jobs, JSON.stringify({ defaults: { format: 'html', panel: 'open' }, jobs: [{ name: 'a' }, { name: 'b', panel: 'none', fileName: 'b-none' }] }));
    const r = await cli(['batch', jobs, '--issues', bcfPath, '--out', outDir, modelIfc('Process-Plant.ifc')]);
    expect(r.code).toBe(0);
    const files = readdirSync(outDir).filter((f) => f.endsWith('.html') && f !== 'index.html');
    const a = files.find((f) => !f.includes('b-none'))!;
    expect(readFileSync(join(outDir, a), 'utf8')).toContain('class="xo-pp open" id="xo-pp"');
    expect(readFileSync(join(outDir, 'b-none.html'), 'utf8')).not.toContain('id="xo-pp"');
    writeFileSync(jobs, JSON.stringify([{ name: 'x', format: 'html', panes: 'sideways' }]));
    const bad = await cli(['batch', jobs, '--issues', bcfPath, '--out', join(dir, 'layout-bad/'), modelIfc('Process-Plant.ifc')]);
    expect(bad.code).toBe(1);
    expect(bad.err).toMatch(/jobs\[0\] \(x\).*panes: both, plan, 3d/);
  });
});
