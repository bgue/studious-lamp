// The public payload of the issue pages (`xray-issues-page/1`): the block in HTML and SVG, what it holds and what it never holds, the pictures it
// points at, the ties in the markup, the schema, and `xray extract`. AC20-FZK-Haus with the sample RFI and punch lists from the command line,
// and a planted source for the privacy rules.
import { mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, describe, expect, it, vi } from 'vitest';
import { buildOverhead, plainIssueSet } from '../src/issues/overheadModel';
import type { OverheadSource } from '../src/issues/overheadModel';
import { buildOverheadHtml, buildOverheadSvg } from '../src/issues/overheadSvg';
import { attachPhotos, pagePhoto } from '../src/issues/overheadPhotos';
import { PAYLOAD_FORMAT, buildPayload } from '../src/issues/overheadPayload';
import { contentSecurityPolicy } from '../src/issues/overheadGps';
import { shotsBlocks } from '../src/issues/overheadShotsPage';
import type { ShotsData } from '../src/issues/overheadShotsPage';
import { validateValue } from '../src/issues/importValidate';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { ElementRecord, SceneModel } from '../src/types';
import { modelIfc } from './ifcsave-helpers';
import { topic } from './field-helpers-a';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';
// @ts-expect-error plain .mjs without types
import { findBlock } from '../tools/xray/extract.mjs';

vi.setConfig({ testTimeout: 300000 });
const dir = mkdtempSync(join(tmpdir(), 'xray-payload-'));
afterAll(() => rmSync(dir, { recursive: true, force: true }));
const model = modelIfc('AC20-FZK-Haus.ifc');
const rfi = join(__dirname, '../public/samples/fzk-rfi.json');
const punch = join(__dirname, '../public/samples/fzk-punch.json');
const schema = JSON.parse(readFileSync(join(__dirname, '../public/schemas/xray-issues-page-1.schema.json'), 'utf8'));
const JPEG = new Uint8Array(readFileSync(join(__dirname, 'fixtures/photo-exif-gps.jpg')));

async function cli(argv: string[]): Promise<{ code: number; out: string; err: string; json: any }> {
  let out = '';
  let err = '';
  const code = (await run(argv, { out: (s: string) => (out += `${s}\n`), err: (s: string) => (err += `${s}\n`) })) as number;
  let json: unknown = null;
  try { json = JSON.parse(out); } catch { /* text */ }
  return { code, out, err, json };
}
const blockOf = (page: string, svg = false): any => {
  const t = findBlock(page, svg);
  expect(t).not.toBeNull();
  return JSON.parse(t);
};
/** Problems against the schema, and every key the payload has that the schema does not declare (the drift check). */
function drift(payload: unknown): string[] {
  const out: Array<{ pointer: string; problem: string }> = [];
  validateValue(payload, schema, schema, '', out);
  const problems = out.map((p) => `${p.pointer}: ${p.problem}`);
  const walk = (v: unknown, s: any, at: string): void => {
    const sch = s?.$ref ? s.$ref.slice(2).split('/').reduce((o: any, k: string) => o?.[k], schema) : s;
    if (Array.isArray(v)) { for (const x of v) walk(x, sch?.items, `${at}/*`); return; }
    if (v === null || typeof v !== 'object') return;
    for (const [k, x] of Object.entries(v)) {
      const sub = sch?.properties?.[k];
      if (!sub) problems.push(`${at}/${k}: not in the schema`);
      else walk(x, sub, `${at}/${k}`);
    }
  };
  walk(payload, schema, '');
  return problems;
}

describe('the pages of the command line (AC20-FZK-Haus, fzk-rfi + fzk-punch)', () => {
  const args = (fmt: string, more: string[] = []): string[] => ['run', 'issues.overhead', '--param', `format=${fmt}`, ...more, '--issues', rfi, '--issues', punch];
  let html = '';
  let payload: any;

  it('the panel page carries the block: identity, numbers, typed properties, links', async () => {
    const r = await cli([...args('html'), '--out', join(dir, 'p.html'), model]);
    expect(r.code).toBe(0);
    html = readFileSync(join(dir, 'p.html'), 'utf8');
    expect(html).toContain(`<script type="application/json" id="xray-issues" data-format="${PAYLOAD_FORMAT}">`);
    expect(html.match(/id="xray-issues"/g)).toHaveLength(1);
    payload = blockOf(html);
    expect(payload.format).toBe(PAYLOAD_FORMAT);
    expect(payload.model).toEqual({ name: 'AC20-FZK-Haus', files: ['AC20-FZK-Haus.ifc'] });
    expect(payload.frame).toEqual({ units: 'm', crs: 'ifc-project' });
    expect(payload.page.file).toBe('AC20-FZK-Haus-issues-model.html');
    expect(Date.parse(payload.made)).not.toBeNaN();
    expect(payload.issues).toHaveLength((html.match(/<tr id="xo-r/g) ?? []).length);
    expect(payload.issues).toHaveLength(9);
    for (const i of payload.issues) {
      expect(i.guid).toMatch(/^[0-9a-f-]{36}$/);
      expect(i.key).toMatch(/^(fzk-rfi|fzk-punch):/);
      expect(i.source).toMatch(/^fzk-/);
      expect(i.externalId).toMatch(/^(RFI|FZ-P)-/);
      for (const a of ['x', 'y', 'z']) expect(typeof i.position[a]).toBe('number');
      expect(i.lat).toBeUndefined();
    }
    const first = payload.issues.find((i: any) => i.externalId === 'RFI-001');
    expect(first.key).toBe('fzk-rfi:rfi-001');
    expect(first.due).toBe('2026-12-22');
    expect(first.description).toContain('bathroom door');
    // typed values: a number stays a number, a yes/no a boolean, a date text
    expect(first.properties).toContainEqual({ set: 'fzk-rfi', name: 'Cost impact', value: 0, type: 'number', unit: 'EUR' });
    expect(first.properties).toContainEqual({ set: 'fzk-rfi', name: 'Needs drawing change', value: false, type: 'boolean' });
    expect(first.properties).toContainEqual({ set: 'fzk-rfi', name: 'Answered', value: '2026-12-15', type: 'date' });
    expect(payload.issues.find((i: any) => i.externalId === 'RFI-002').properties.find((p: any) => p.name === 'Cost impact').value).toBe(1200);
    expect(drift(payload)).toEqual([]);
  });

  it('the links are the links the page shows: they are in the block only, the panel reads them from there', () => {
    expect(html).not.toContain('id="xo-pp-data"'); // no photos on this page: nothing else of the panel is in a block of its own
    expect(html).not.toMatch(/"lk":/);
    for (const i of payload.issues) for (const l of i.links ?? []) expect(l.url).toMatch(/^(https?:|mailto:)/);
    expect(payload.issues.some((i: any) => i.links?.length)).toBe(true);
  });

  it('the private property and the people are not in the page or the block', () => {
    expect(html).not.toContain('Ask the client before');
    expect(html).not.toContain('Internal note');
    expect(JSON.stringify(payload)).not.toMatch(/assignee|comment|token|apikey/i);
  });

  it('rows and pins carry data-issue-key and data-guid that match the block', () => {
    for (const i of payload.issues) {
      expect(html).toContain(`<tr id="xo-r${i.n}" data-n="${i.n}" data-issue-key="${i.key}" data-guid="${i.guid}"`);
      expect(html).toMatch(new RegExp(`<g [^>]*class="xo-pin" id="xo-p${i.n}"[^>]*data-issue-key="${i.key}" data-guid="${i.guid}"`));
    }
  });

  it('stays self-contained, the CSP is unchanged, the block adds a bounded size', async () => {
    const r = await cli([...args('html', ['--param', 'links=false']), '--out', join(dir, 'nolinks.html'), model]);
    expect(r.code).toBe(0);
    const t = readFileSync(join(dir, 'nolinks.html'), 'utf8');
    expect(t).not.toMatch(/https?:|\/\/[a-z]|src=|url\((?!#)|@import|<link|<script[^>]*src|<img|<iframe/i);
    expect(t).toContain(`<meta http-equiv="Content-Security-Policy" content="${contentSecurityPolicy()}">`);
    expect(blockOf(t).issues.every((i: any) => !i.links)).toBe(true);
    const block = findBlock(html, false) as string;
    console.log(`payload block of the 9-issue panel page: ${block.length} of ${html.length} bytes`);
    expect(block.length).toBeLessThan(html.length / 5);
  });

  it("the GPS page has lat, lon and the georef; the table page has neither", async () => {
    const r = await cli([...args('html', ['--param', 'gps=true']), '--out', join(dir, 'g.html'), model]);
    expect(r.code).toBe(0);
    const g = blockOf(readFileSync(join(dir, 'g.html'), 'utf8'));
    expect(g.frame.georef).toMatchObject({ source: 'site' });
    expect(typeof g.frame.georef.lat).toBe('number');
    expect(g.frame.georef.shift).toHaveLength(2);
    for (const i of g.issues) { expect(typeof i.lat).toBe('number'); expect(typeof i.lon).toBe('number'); }
    expect(g.issues.map((i: any) => i.key)).toEqual(payload.issues.map((i: any) => i.key));
    const text = readFileSync(join(dir, 'g.html'), 'utf8');
    expect(text).toMatch(/<g [^>]*class="xo-pin" id="xo-p1"[^>]*data-guid=/);
    expect(drift(g)).toEqual([]);
  });

  it('the SVG carries the same JSON in <metadata>, XML-escaped; no photos, no panel fields', async () => {
    const r = await cli([...args('svg', ['--param', 'props=Question to']), '--out', join(dir, 'p.svg'), model]);
    expect(r.code).toBe(0);
    const svg = readFileSync(join(dir, 'p.svg'), 'utf8');
    expect(svg).toMatch(/<metadata id="xray-issues" data-format="xray-issues-page\/1">\{/);
    expect(svg.match(/id="xray-issues"/g)).toHaveLength(1);
    const s = blockOf(svg, true);
    expect(s.issues.map((i: any) => i.key)).toEqual(payload.issues.map((i: any) => i.key));
    expect(s.issues[0].description).toBeUndefined();
    expect(s.issues[0].links).toBeUndefined();
    expect(s.issues.find((i: any) => i.externalId === 'RFI-001').properties).toEqual([{ set: 'fzk-rfi', name: 'Question to', value: 'Architect', type: 'text' }]);
    expect(drift(s)).toEqual([]);
  });

  it('xray extract: issues.json for a page and for an SVG, exit 1 with a sentence for a file without the block', async () => {
    const out = join(dir, 'ex');
    const r = await cli(['extract', join(dir, 'p.html'), '--out', out]);
    expect(r.code).toBe(0);
    expect(r.out).toContain('9 issues');
    expect(JSON.parse(readFileSync(join(out, 'issues.json'), 'utf8'))).toEqual(payload);
    const s = await cli(['extract', join(dir, 'p.svg'), '--out', join(dir, 'exs')]);
    expect(s.code).toBe(0);
    expect(JSON.parse(readFileSync(join(dir, 'exs', 'issues.json'), 'utf8')).issues).toHaveLength(9);
    writeFileSync(join(dir, 'old.html'), '<!doctype html><title>old</title><script type="application/json" id="xo-pp-data">{}</script>');
    const none = await cli(['extract', join(dir, 'old.html'), '--out', join(dir, 'exn')]);
    expect(none.code).toBe(1);
    expect(none.err).toMatch(/no xray-issues data block/);
    expect((await cli(['extract', join(dir, 'missing.html'), '--out', join(dir, 'exm')])).code).toBe(1);
    expect((await cli(['extract', join(dir, 'p.html')])).code).toBe(1);
    expect((await cli(['--help'])).out).toContain('xray extract <page.html|page.svg> --out DIR');
  });
});

// ---------------------------------------------------------------- planted source: privacy, pictures, since

const el = (id: number, ifcClass: string, b: [number, number, number, number, number, number]): ElementRecord =>
  ({ id, globalId: `G${String(id).padStart(21, '0')}`, ifcClass, name: `E${id}`, storey: null, color: [1, 1, 1, 1], bounds: b } as ElementRecord);
const sc = { schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [{ id: 0, name: 'Grade', elevation: 0 }], elements: [el(0, 'IfcSlab', [0, 0, -10, 20, 0.3, 0]), el(1, 'IfcPump', [4, 0.3, -4, 6, 2, -2])], relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map() } as unknown as SceneModel;
const planted = topic({
  pinNumber: 1, title: 'Seal </script><b>&amp; "x"</b> \u2028 end', topicType: 'Punch', priority: 'High', dueDate: '2027-01-15T00:00:00Z', stage: 'Commissioning',
  description: 'Seal on pump P-101 drips.', assignedTo: 'Jane Planted', creationAuthor: 'Author Planted', modifiedAuthor: 'Modifier Planted',
  labels: ['LABEL-PLANTED'], comments: [{ guid: 'c1', author: 'Commenter Planted', date: '2026-12-02T10:00:00Z', comment: 'COMMENT-PLANTED' }] as never,
  pin: { position: [4.5, 3, 1.25], elementGuid: 'G000000000000000000001~2' },
}, {
  level: { name: 'Grade', source: 'manual' },
  source: 'Plant-Log', externalId: 'PL-7',
  psets: { Field: { Specialty: 'Mechanical', Crew: 'Crew Planted', Inspector: 'Inspector Planted', Foreman: 'Foreman Planted', Done: false, Cost: 12.5, Note: 'ask boss@planted.example' }, Access: { 'API key': 'KEY-PLANTED', Token: 'TOKEN-PLANTED', Door: 'B' } },
  propMeta: { Field: { Foreman: { origin: 'import', type: 'person' }, Cost: { origin: 'import', type: 'number', unit: 'EUR' } } },
  links: [{ url: 'https://docs.example.com/a.pdf', label: 'Drawing', kind: 'document', origin: 'import' }],
});
const second = topic({ pinNumber: 2, title: 'Loose bolt', pin: { position: [8, 2, 0.5] } });
const list = [planted, second] as FieldTopic[];
const mk = (people: boolean): OverheadSource => ({ modelName: 'Plant.ifc', modelFiles: ['Plant.ifc', 'Plant-Pipes.ifc'], scene: sc, partition: null, box: null, issues: () => plainIssueSet(list, sc), isPrivate: (s, p) => s === 'Field' && p === 'Crew', people, numberOf: (t) => t.pinNumber ?? 0 });
const build = (people: boolean, detail = true) => buildOverhead(mk(people), { region: { kind: 'model' }, filter: true, grid: false, detail, props: ['Field.Specialty', 'Field.Inspector', 'Field.Foreman'], payload: true, date: new Date('2026-01-02T00:00:00Z') });
const PEOPLE = ['Jane Planted', 'Author Planted', 'Modifier Planted', 'Commenter Planted', 'Inspector Planted', 'Foreman Planted', 'planted.example'];
const SECRETS = ['KEY-PLANTED', 'TOKEN-PLANTED', 'Crew Planted', 'LABEL-PLANTED', 'COMMENT-PLANTED'];

describe('privacy of the block', () => {
  it('without people: no assignee, person property, e-mail, private property, secret, label or comment', () => {
    for (const page of [buildOverheadHtml(build(false)), buildOverheadSvg(build(false, false)), buildOverheadHtml(build(false), { gps: false })]) {
      const t = findBlock(page, page.startsWith('<?xml')) as string;
      for (const w of [...PEOPLE, ...SECRETS]) expect(t).not.toContain(w);
    }
    const p = buildPayload(build(false), { panel: true, gps: false })!;
    expect((p.issues as any[])[0].assignee).toBeUndefined();
    expect((p.issues as any[])[0].properties.map((x: any) => x.name)).toEqual(['Specialty', 'Done', 'Cost', 'Door']);
  });
  it('with people: the assignee and the person properties the page shows; still no private, secret, label or comment', () => {
    const page = buildOverheadHtml(build(true));
    const t = findBlock(page, false) as string;
    const p = JSON.parse(t);
    expect(p.issues[0].assignee).toBe('Jane Planted');
    expect(p.issues[0].properties.map((x: any) => x.name)).toEqual(expect.arrayContaining(['Inspector', 'Foreman']));
    for (const w of SECRETS) expect(t).not.toContain(w);
    // the panel shows who created and last changed an issue (with the opt-in), so the block, which holds what the page shows, has them; a commenter never goes
    expect(p.issues[0].createdBy).toBe('Author Planted');
    expect(p.issues[0].modifiedBy).toBe('Modifier Planted');
    expect(t).not.toContain('Commenter Planted');
    expect(drift(p)).toEqual([]);
  });
  it('without the panel (detail off) the block holds the table only', () => {
    const p = JSON.parse(findBlock(buildOverheadHtml(build(false, false)), false) as string);
    expect(p.issues[0].description).toBeUndefined();
    expect(p.issues[0].links).toBeUndefined();
    expect(p.issues[0].properties.map((x: any) => x.name)).toEqual(['Specialty']);
  });
  it('with the panel set to none the block drops the panel fields too', () => {
    const p = JSON.parse(findBlock(buildOverheadHtml(build(false), { layout: { panes: 'both', panel: 'none' } }), false) as string);
    expect(p.issues[0].description).toBeUndefined();
    expect(p.issues[0].due).toBeUndefined();
  });
});

describe('safe text', () => {
  it('a title with </script>, &, quotes and a line separator cannot end the block or break the XML', () => {
    const html = buildOverheadHtml(build(false));
    const t = findBlock(html, false) as string;
    expect(t).not.toContain('<');
    expect(t).not.toContain('\u2028');
    expect(JSON.parse(t).issues[0].title).toBe(planted.title);
    expect(html.match(/<script type="application\/json" id="xray-issues"/g)).toHaveLength(1);
    const svg = buildOverheadSvg(build(false, false));
    const m = /<metadata id="xray-issues"[^>]*>([\s\S]*?)<\/metadata>/.exec(svg)![1]!;
    expect(m).not.toMatch(/<|>|&(?!amp;|lt;|gt;)/);
    expect(m).not.toContain(']]>');
    expect(blockOf(svg, true).issues[0].title).toBe(planted.title);
  });
  it('the identity and the model files', () => {
    const p = JSON.parse(findBlock(buildOverheadHtml(build(false)), false) as string);
    expect(p.model).toEqual({ name: 'Plant', files: ['Plant.ifc', 'Plant-Pipes.ifc'] });
    expect(p.issues[0]).toMatchObject({ n: 1, key: 'plant-log:pl-7', source: 'Plant-Log', externalId: 'PL-7', elements: ['G000000000000000000001'], position: { x: 4.5, y: 3, z: 1.25 }, level: 'Grade', stage: 'Commissioning' });
    expect(p.issues[1].key).toBe(`guid:${second.guid.toLowerCase()}`);
    expect(p.issues[1].source).toBeUndefined();
  });
});

describe('pictures', () => {
  const area: ShotsData['area'] = { src: 'data:image/jpeg;base64,QVJFQQ==', w: 800, h: 600, pins: [[1, 0.5, 0.5]] };
  const shots: ShotsData = { area, shots: { 1: { src: 'data:image/jpeg;base64,U0hPVA==', w: 640, h: 480, pins: [[1, 0.5, 0.5]], own: 1 } }, areaNote: '3/4 view' };
  const withPictures = (gps = false): { html: string; d: ReturnType<typeof build> } => {
    const d = build(false);
    expect(attachPhotos(d, new Map([[planted.guid, [pagePhoto(JPEG, 1024, 768, 'Crack at the sill', '2026-12-19T08:30:00Z', 49.1, 8.4)]]]))).toBe(1);
    return { html: buildOverheadHtml(d, { shots, ...(gps ? {} : {}) }), d };
  };
  it('lists the photo, the shot and the overview, each with a ref to the element that holds the bytes', () => {
    const { html } = withPictures();
    const p = blockOf(html);
    expect(p.images).toEqual([{ id: 'area', kind: 'overview', ref: '#xo-im-a', mime: 'image/jpeg', width: 800, height: 600, caption: '3/4 view' }]);
    const imgs = p.issues[0].images;
    expect(imgs.map((i: any) => [i.id, i.kind, i.ref])).toEqual([['p1', 'photo', '#xo-pp-data/pins/1/ph/0/s'], ['shot', 'shot', '#xo-im-1']]);
    expect(imgs[0]).toMatchObject({ mime: 'image/jpeg', width: 1024, height: 768, takenAt: '2026-12-19T08:30:00Z', lat: 49.1, lon: 8.4, caption: 'Crack at the sill' });
    expect(p.issues[1].images).toBeUndefined();
    expect(drift(p)).toEqual([]);
    // the bytes exist once: the block holds no data URI
    expect(findBlock(html, false)).not.toContain('base64');
    expect(html.match(/data:image\/jpeg;base64,/g)!.length).toBe(3);
  });
  it('the image elements are tied to the issue and the kind', () => {
    const blocks = shotsBlocks(shots);
    expect(blocks).toContain('id="xo-im-a" data-image-kind="overview"');
    expect(blocks).toContain('id="xo-im-1" data-image-kind="shot" data-issue="1"');
  });
  it('xray extract decodes every ref to the bytes that went in', async () => {
    const { html } = withPictures();
    writeFileSync(join(dir, 'pics.html'), html);
    const out = join(dir, 'expics');
    const r = await cli(['extract', join(dir, 'pics.html'), '--out', out]);
    expect(r.code).toBe(0);
    expect(r.out).toContain('3 images');
    expect(readdirSync(join(out, 'images')).sort()).toEqual(['1-p1.jpg', '1-shot.jpg', 'page-area.jpg']);
    expect(new Uint8Array(readFileSync(join(out, 'images', '1-p1.jpg')))).toEqual(JPEG);
    expect(readFileSync(join(out, 'images', '1-shot.jpg'), 'utf8')).toBe('SHOT');
    expect(readFileSync(join(out, 'images', 'page-area.jpg'), 'utf8')).toBe('AREA');
  });
  it('a page without the panel lists no photo', () => {
    const d = build(false);
    attachPhotos(d, new Map([[planted.guid, [pagePhoto(JPEG, 10, 10, '', '', undefined, undefined)]]]));
    const p = JSON.parse(findBlock(buildOverheadHtml(d, { layout: { panes: 'both', panel: 'none' } }), false) as string);
    expect(p.issues[0].images).toBeUndefined();
  });
});

describe('what is new', () => {
  it('carries since, was, the counts and the gone list with their keys', () => {
    const d = build(false);
    d.since = { date: '2026-12-01', counts: { new: 1, changed: 1, gone: 1 }, marks: { 1: 'changed', 2: 'new' }, was: { 1: 'Open' }, gone: [{ key: 'plant-log:pl-9', n: 9, title: 'Old one', status: 'Closed' }] };
    const p = JSON.parse(findBlock(buildOverheadHtml(d), false) as string);
    expect(p.page.since).toEqual({ date: '2026-12-01', new: 1, changed: 1, gone: 1 });
    expect(p.issues[0]).toMatchObject({ since: 'changed', was: 'Open' });
    expect(p.issues[1].since).toBe('new');
    expect(p.gone).toEqual([{ key: 'plant-log:pl-9', n: 9, title: 'Old one', status: 'Closed' }]);
    expect(drift(p)).toEqual([]);
  });
  it('a page without since has none of it', () => {
    const p = JSON.parse(findBlock(buildOverheadHtml(build(false)), false) as string);
    expect(p.page.since).toBeUndefined();
    expect(p.gone).toBeUndefined();
    expect(JSON.stringify(p)).not.toMatch(/"since"|"was"/);
  });
});

describe('the schema', () => {
  it('names the format and every top-level key a page has', () => {
    expect(schema.properties.format.const).toBe(PAYLOAD_FORMAT);
    const p = JSON.parse(findBlock(buildOverheadHtml(build(true)), false) as string);
    expect(drift(p)).toEqual([]);
    for (const k of Object.keys(p)) expect(Object.keys(schema.properties)).toContain(k);
  });
  it('rejects a broken payload', () => {
    const bad = { format: 'xray-issues-page/1', issues: [{ n: 'one' }] };
    expect(drift(bad).length).toBeGreaterThan(3);
  });
});
