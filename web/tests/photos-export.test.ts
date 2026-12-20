// Photos in the exported overhead pages (`photos`, default false), the photo operators' schemas and their command line behaviour.
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, describe, expect, it, vi } from 'vitest';
import { writeBcf } from '../src/bcf/write';
import { parseBcf } from '../src/bcf/parse';
import { emptyProject } from '../src/bcf/model';
import type { BcfTopic } from '../src/bcf/model';
import { isMinimalExif, metaOf, readExif, stripJpeg, writeExif } from '../src/photos/exif';
import { PHOTO_OPS } from '../src/photos/photoOps';
import { BUILTIN_OPS } from '../src/ops/builtin';
import { ISSUE_OPS } from '../src/issues/ops';
import { parseCli } from '../src/ops/cliArgs';
import { parseJobs } from '../src/issues/issueSubset';
import { attachPhotos, pagePhoto } from '../src/issues/overheadPhotos';
import { buildOverhead, plainIssueSet } from '../src/issues/overheadModel';
import type { OverheadSource } from '../src/issues/overheadModel';
import { buildOverheadHtml } from '../src/issues/overheadSvg';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { ElementRecord, SceneModel } from '../src/types';
import { modelIfc } from './ifcsave-helpers';
import { topic } from './field-helpers-a';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

vi.setConfig({ testTimeout: 300000 });
const dir = mkdtempSync(join(tmpdir(), 'xray-photos-'));
afterAll(() => rmSync(dir, { recursive: true, force: true }));

const FIXTURE = new Uint8Array(readFileSync(join(__dirname, 'fixtures/photo-exif-gps.jpg')));
// an upright picture with the photo's own time and position in the minimal block (what the viewer stores)
const CLEAN = writeExif(stripJpeg(FIXTURE), metaOf(readExif(FIXTURE)));
const SECRETS = ['ExampleCam', 'Jane Owner', 'SERIAL', 'MAKERNOTE', 'CamFirmware'];
const CAPTION = 'Crack at the sill CAPTION-PLANTED';

const el = (id: number, ifcClass: string, b: [number, number, number, number, number, number]): ElementRecord =>
  ({ id, globalId: `G${String(id).padStart(21, '0')}`, ifcClass, name: `E${id}`, storey: null, color: [1, 1, 1, 1], bounds: b } as ElementRecord);
const sc = { schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [{ id: 0, name: 'Grade', elevation: 0 }], elements: [el(0, 'IfcSlab', [0, 0, -10, 20, 0.3, 0]), el(1, 'IfcPump', [4, 0, -4, 5, 1, -3])] } as unknown as SceneModel;
const withPhoto = topic({ pinNumber: 1, title: 'Cracked sill', pin: { position: [4.5, 3, 1.25] } }) as FieldTopic;
const plain = topic({ pinNumber: 2, title: 'No photo', pin: { position: [8, 2, 0.5] } }) as FieldTopic;
const src = (): OverheadSource => ({ modelName: 'Plant.ifc', scene: sc, partition: null, box: null, issues: () => plainIssueSet([withPhoto, plain], sc), isPrivate: () => false, people: false, numberOf: (t) => t.pinNumber ?? 0 });
const build = () => buildOverhead(src(), { region: { kind: 'model' }, filter: true, grid: false, detail: true, date: new Date('2026-01-01T00:00:00Z') });
const shots = new Map([[withPhoto.guid, [pagePhoto(CLEAN, 240, 120, CAPTION, '2026-11-20T08:30:15.000Z', 52.52, 13.405)]]]);

describe('the photos export parameter', () => {
  it('is off by default: the page holds no image data and no caption, and no photo is asked for', () => {
    const html = buildOverheadHtml(build());
    expect(html).not.toContain('data:image');
    expect(html).not.toContain('base64');
    expect(html).not.toContain('CAPTION-PLANTED');
    expect(build().details![1]).not.toHaveProperty('ph');
    // the panel of a page without photos is the same as before: the script knows the field, the data has none
    expect(html).not.toContain('"ph"');
  });
  it('a source with photos is not read while photos is off', () => {
    let asked = 0;
    const s = { ...src(), photoShots: async () => { asked++; return shots; } };
    buildOverheadHtml(buildOverhead(s, { region: { kind: 'model' }, filter: true, grid: false, detail: true, date: new Date('2026-01-01T00:00:00Z') }));
    expect(asked).toBe(0);
  });
  it('on: the pictures of the issue are embedded as JPEG data in the panel data, only for that issue', () => {
    const d = build();
    expect(attachPhotos(d, shots)).toBe(1);
    const html = buildOverheadHtml(d);
    expect(html).toContain('data:image/jpeg;base64,');
    expect(html).toContain('CAPTION-PLANTED');
    expect(html).toContain('"ph"');
    expect(d.details![2]).not.toHaveProperty('ph');
    for (const w of SECRETS) expect(html).not.toContain(w);
    // the time, the caption and the photo's own position go with the picture: in the public block (where the panel reads them) and in the embedded JPEG
    expect(html).toContain('"takenAt":"2026-11-20T08:30:00Z","lat":52.52,"lon":13.405');
    expect(html).not.toContain('2026-11-20 08:30 UTC'); // the panel makes that text from the block's time
    expect(html).toMatch(/<script type="application\/json" id="xo-pp-data">\{"pins":\{"1":\{"ph":\[\{"s":"data:image\/jpeg;base64,/); // the bytes only
    const data = html.match(/data:image\/jpeg;base64,([A-Za-z0-9+/=]+)/)![1]!;
    const bytes = Uint8Array.from(atob(data), (c) => c.charCodeAt(0));
    expect(bytes[0]).toBe(0xff);
    expect(isMinimalExif(bytes)).toBe(true);
    expect(readExif(bytes).gps?.lat).toBeCloseTo(52.52, 4);
  });
  it('does nothing for data without the panel details, and keeps at most a dozen pictures an issue', () => {
    const d = buildOverhead(src(), { region: { kind: 'model' }, filter: true, grid: false, date: new Date('2026-01-01T00:00:00Z') });
    expect(attachPhotos(d, shots)).toBe(0);
    const many = new Map([[withPhoto.guid, Array.from({ length: 20 }, () => pagePhoto(CLEAN, 240, 120, '', ''))]]);
    const d2 = build();
    expect(attachPhotos(d2, many)).toBe(12);
  });
  it('the manifests, the job file and the command line know it', () => {
    const o = ISSUE_OPS.find((x) => x.id === 'issues.overhead')!;
    const b = ISSUE_OPS.find((x) => x.id === 'issues.overheadBatch')!;
    expect((o.params as any).properties.photos).toMatchObject({ type: 'boolean', default: false });
    expect((b.params as any).properties.photos).toMatchObject({ type: 'boolean' });
    expect(parseJobs([{ where: "Type = 'RFI'", photos: true }])[0]!.photos).toBe(true);
    expect(() => parseJobs([{ photos: 'yes' }])).toThrow(/photos/);
    const c = parseCli(['run', 'issues.overhead', '--photos', 'model.ifc']);
    expect(c.cmd === 'run' && c.params).toContainEqual(['photos', 'true']);
    const none = parseCli(['run', 'issues.overhead', 'model.ifc']);
    expect(none.cmd === 'run' && none.params.some(([k]) => k === 'photos')).toBe(false);
  });
});

describe('the photo operators', () => {
  it('are in the registry with write, read and write-with-own-undo effects', () => {
    const by = Object.fromEntries(PHOTO_OPS.map((o) => [o.id, o]));
    expect(Object.keys(by).sort()).toEqual(['issues.photoAdd', 'issues.photoList', 'issues.photoRemove']);
    for (const o of PHOTO_OPS) expect(BUILTIN_OPS.some((x) => x.id === o.id)).toBe(true);
    expect(by['issues.photoAdd']).toMatchObject({ effect: 'write' });
    expect(by['issues.photoList']).toMatchObject({ effect: 'read' });
    expect(by['issues.photoRemove']).toMatchObject({ effect: 'write', undo: 'own' });
  });
  it('have closed schemas with the issue number required and private text and data', () => {
    const add = (PHOTO_OPS[0]!.params as any);
    expect(add.required).toEqual(['issue']);
    expect(add.additionalProperties).toBe(false);
    expect(add.properties.issue).toMatchObject({ type: 'integer', minimum: 1 });
    expect(add.properties.data['x-private']).toBe(true);
    expect(add.properties.caption['x-private']).toBe(true);
    expect(add.properties.markup['x-private']).toBe(true);
    expect(add.properties.file.format).toBe('file');
    expect((PHOTO_OPS[1]!.params as any).required).toEqual(['issue']);
    expect((PHOTO_OPS[2]!.params as any).required).toEqual(['issue', 'id']);
  });
});

async function cli(argv: string[]): Promise<{ code: number; out: string; err: string; json: any }> {
  let out = '';
  let err = '';
  const code = (await run(argv, { out: (s: string) => (out += `${s}\n`), err: (s: string) => (err += `${s}\n`) })) as number;
  let json: unknown = null;
  try { json = JSON.parse(out); } catch { /* text */ }
  return { code, out, err, json };
}

describe('on the command line', () => {
  const model = modelIfc('Process-Plant.ifc');
  const makeIssues = async (): Promise<string> => {
    const p = emptyProject('2.1');
    p.topics.push({ ...(topic({ title: 'Cracked sill', pinNumber: 1, pin: { position: [12, 8, 1] } }) as unknown as BcfTopic) } as BcfTopic);
    p.topics.push({ ...(topic({ title: 'Other', pinNumber: 2, pin: { position: [14, 8, 1] } }) as unknown as BcfTopic) } as BcfTopic);
    const f = join(dir, 'in.bcfzip');
    writeFileSync(f, await writeBcf(p, '2.1'));
    return f;
  };
  it('photoAdd refuses what it cannot do without a decoder, each with its reason', async () => {
    const issues = await makeIssues();
    const turned = join(dir, 'turned.jpg');
    writeFileSync(turned, FIXTURE);
    const r1 = await cli(['run', 'issues.photoAdd', '--issues', issues, '--out', join(dir, 'o1/'), '--param', 'issue=1', '--param', `file=${turned}`, '--json']);
    expect(r1.code).not.toBe(0);
    expect(r1.err + r1.out).toMatch(/orientation/i);
    const png = join(dir, 'x.png');
    writeFileSync(png, new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 13, 0x49, 0x48, 0x44, 0x52, 0, 0, 0, 8, 0, 0, 0, 8, 8, 2, 0, 0, 0]));
    const r2 = await cli(['run', 'issues.photoAdd', '--issues', issues, '--out', join(dir, 'o2/'), '--param', 'issue=1', '--param', `file=${png}`]);
    expect(r2.code).not.toBe(0);
    expect(r2.err + r2.out).toMatch(/only a JPEG/i);
    const r3 = await cli(['run', 'issues.photoAdd', '--issues', issues, '--out', join(dir, 'o3/'), '--param', 'issue=9', '--param', `file=${png}`]);
    expect(r3.err + r3.out).toMatch(/no issue number 9/i);
  });
  it('photoAdd cuts the owner, serial numbers and maker notes out of an upright camera JPEG and keeps its time and position', async () => {
    const issues = await makeIssues();
    const f = join(dir, 'camera-upright.jpg');
    writeFileSync(f, new Uint8Array(readFileSync(join(__dirname, 'fixtures/photo-exif-upright.jpg'))));
    const out = join(dir, 'o6');
    const add = await cli(['run', 'issues.photoAdd', '--issues', issues, '--out', `${out}/`, '--param', 'issue=2', '--param', `file=${f}`, '--json']);
    expect(add.code).toBe(0);
    const back = await parseBcf(new Uint8Array(readFileSync(join(out, 'issues.bcfzip'))));
    const ph = back.topics.find((t) => t.title === 'Other')!.photos![0]!;
    expect(ph).toMatchObject({ takenAt: '2026-11-20T08:30:15.000Z' });
    expect(ph.lat).toBeCloseTo(52.52, 4);
    expect(isMinimalExif(ph.data!.base)).toBe(true);
    const s = Array.from(ph.data!.base).map((c) => String.fromCharCode(c)).join('');
    for (const w of SECRETS) expect(s, w).not.toContain(w);
    expect(readExif(ph.data!.base).gps?.lon).toBeCloseTo(13.405, 4);
  });
  it('photoAdd adds an upright JPEG without Exif to an issue of a bcfzip, photoList and photoRemove follow, and --photos embeds it', async () => {
    const issues = await makeIssues();
    const upright = join(dir, 'upright.jpg');
    // upright, with the photo's time and position in the minimal block
    writeFileSync(upright, CLEAN);
    const out = join(dir, 'o4');
    const add = await cli(['run', 'issues.photoAdd', '--issues', issues, '--out', `${out}/`, '--param', 'issue=1', '--param', `file=${upright}`, '--param', `caption=${CAPTION}`, '--json']);
    expect(add.err).toBe('');
    expect(add.code).toBe(0);
    expect(add.json.value).toMatchObject({ issue: 1, width: 240, height: 120, marks: 0 });
    const written = join(out, 'issues.bcfzip');
    const back = await parseBcf(new Uint8Array(readFileSync(written)));
    expect(back.topics.find((t) => t.title === 'Cracked sill')!.photos).toHaveLength(1);
    expect(back.topics.find((t) => t.title === 'Other')!.photos).toBeUndefined();
    const list = await cli(['run', 'issues.photoList', '--issues', written, '--param', 'issue=1', '--json']);
    expect(list.code).toBe(0);
    expect(list.json.value.photos).toHaveLength(1);
    expect(list.json.value.photos[0].caption).toBe(CAPTION);
    expect(list.json.value.photos[0]).toMatchObject({ takenAt: '2026-11-20T08:30:15.000Z', lat: expect.closeTo(52.52, 4), lon: expect.closeTo(13.405, 4) });
    expect(back.topics.find((t) => t.title === 'Cracked sill')!.photos![0]!.heading).toBeCloseTo(123.5, 2);
    // the page: off by default, on with --photos
    const off = await cli(['run', 'issues.overhead', '--param', 'format=html', '--issues', written, '--out', join(dir, 'off.html'), model]);
    expect(off.code).toBe(0);
    const offHtml = readFileSync(join(dir, 'off.html'), 'utf8');
    expect(offHtml).not.toContain('data:image');
    expect(offHtml).not.toContain('CAPTION-PLANTED');
    const on = await cli(['run', 'issues.overhead', '--param', 'format=html', '--photos', '--issues', written, '--out', join(dir, 'on.html'), model]);
    expect(on.code).toBe(0);
    const onHtml = readFileSync(join(dir, 'on.html'), 'utf8');
    expect(onHtml).toContain('data:image/jpeg;base64,');
    expect(onHtml).toContain('CAPTION-PLANTED');
    expect(onHtml).toContain('"lat":52.52,"lon":13.405');
    // remove
    const id = list.json.value.photos[0].id as string;
    const rm = await cli(['run', 'issues.photoRemove', '--issues', written, '--out', `${join(dir, 'o5')}/`, '--param', 'issue=1', '--param', `id=${id.slice(0, 8)}`, '--json']);
    expect(rm.code).toBe(0);
    const gone = await parseBcf(new Uint8Array(readFileSync(join(dir, 'o5', 'issues.bcfzip'))));
    expect(gone.topics.find((t) => t.title === 'Cracked sill')!.photos ?? []).toHaveLength(0);
  });
});
