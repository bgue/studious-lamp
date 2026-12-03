import { describe, expect, it } from 'vitest';
import { parseBcf } from '../src/bcf/parse';
import { writeBcf } from '../src/bcf/write';
import { emptyProject } from '../src/bcf/model';
import type { BcfProject, BcfVersion } from '../src/bcf/model';
import { SIDECAR_NAME, parseSidecar, sidecarJson } from '../src/bcf/sidecar';
import { readZip, writeZip } from '../src/bcf/zip';
import type { FieldTemplate, IssueField } from '../src/issues/fieldTypes';
import { BUILTIN_TEMPLATES } from '../src/issues/fieldModel';
import { topic } from './field-helpers-a';

const TPL: FieldTemplate[] = [...BUILTIN_TEMPLATES, { name: 'Site', props: [{ name: 'Inspector', kind: 'person' }, { name: 'Score', kind: 'number', label: true }] }];
const FIELD: IssueField = {
  level: { name: 'Level 02', storeyGuid: 'S0000000000000000000b1', elevation: 2.7, source: 'z' },
  psets: { Field: { Specialty: 'Electrical', Area: 'North', Crew: 'C4', Due: '2026-12-20' }, Site: { Inspector: 'Ann Planted-Name', Score: 4 } },
  source: 'punch', externalId: 'P-17', anchor: { how: 'tag', tag: 'P-101A', property: 'Attr.Tag', tier: 'loose' },
};
const GA = 'A00000000000000000000A';

function project(version: BcfVersion): BcfProject {
  const p = emptyProject(version);
  p.topics.push(
    topic({ topicType: 'Punch', title: 'Pump leak', labels: ['urgent'], pinNumber: 3, pin: { position: [1, 2, 3], elementGuid: GA, local: [0, 0, 0] } }, FIELD),
    topic({ topicType: 'Issue', title: 'Plain issue', labels: ['x'] }),
  );
  return p;
}
async function withoutSideFile(bytes: Uint8Array): Promise<Uint8Array> {
  const files = [];
  for (const e of readZip(bytes)) if (!e.isDirectory && !e.name.endsWith(SIDECAR_NAME) && e.name !== 'xray-project.json') files.push({ name: e.name, data: await e.read() });
  return writeZip(files);
}
const find = (p: BcfProject, guid: string) => p.topics.find((t) => t.guid.toLowerCase() === guid.toLowerCase())!;

describe.each(['2.1', '3.0'] as BcfVersion[])('field block in BCF %s', (version) => {
  it('round trips through the side file; labels mirror it once', async () => {
    const src = project(version);
    const bytes = await writeBcf(src, version, { templates: TPL });
    const names = readZip(bytes).map((e) => e.name);
    expect(names.filter((n) => n.endsWith(SIDECAR_NAME))).toHaveLength(1); // the plain topic has no side file
    const back = await parseBcf(bytes, { templates: TPL });
    expect(back.warnings).toEqual([]);
    const t = find(back, src.topics[0]!.guid);
    expect(t.field).toEqual({ ...FIELD, psets: { Field: FIELD.psets!['Field']!, Site: { Score: 4 } } }); // Inspector (person) is private
    expect(t.pin).toEqual(src.topics[0]!.pin);
    expect(t.labels).toEqual(['urgent']); // mirror labels are not kept on the topic
    expect(find(back, src.topics[1]!.guid).field).toBeUndefined();
    // the exported file carries the mirror labels for other tools
    const markup = new TextDecoder().decode(await readZip(bytes).find((e) => e.name.endsWith('markup.bcf') && !e.name.includes(src.topics[1]!.guid.toLowerCase()) && e.name.toLowerCase().includes(src.topics[0]!.guid.toLowerCase()))!.read());
    for (const l of ['Level=Level 02', 'Specialty=Electrical', 'Area=North', 'Score=4', 'urgent']) expect(markup).toContain(`>${l}<`);
    // second export does not double the labels
    const again = await parseBcf(await writeBcf(back, version, { templates: TPL }), { templates: TPL });
    expect(find(again, src.topics[0]!.guid).labels).toEqual(['urgent']);
    expect(find(again, src.topics[0]!.guid).field).toEqual(t.field);
  });

  it('without the side file the labels refill level and known props; unknown labels stay', async () => {
    const src = project(version);
    const bytes = await withoutSideFile(await writeBcf(src, version, { templates: TPL }));
    expect(readZip(bytes).some((e) => e.name.endsWith(SIDECAR_NAME))).toBe(false);
    const back = await parseBcf(bytes, { templates: TPL });
    const t = find(back, src.topics[0]!.guid);
    expect(t.field).toEqual({ level: { name: 'Level 02', source: 'import' }, psets: { Field: { Specialty: 'Electrical', Area: 'North' }, Site: { Score: 4 } } });
    expect(t.labels).toEqual(['urgent']);
    expect(t.pin).toBeUndefined();
    expect(t.title).toBe('Pump leak');
    expect(find(back, src.topics[1]!.guid).labels).toEqual(['x']);
    expect(find(back, src.topics[1]!.guid).field).toBeUndefined();
  });

  it('an unknown template leaves the labels alone (no field)', async () => {
    const src = project(version);
    const bytes = await withoutSideFile(await writeBcf(src, version, { templates: TPL }));
    const back = await parseBcf(bytes, { templates: [{ name: 'Other', props: [{ name: 'Zed', kind: 'text' }] }] });
    const t = find(back, src.topics[0]!.guid);
    expect(t.field?.psets).toBeUndefined();
    expect(t.field?.level?.name).toBe('Level 02'); // Level is not template-bound
  });

  it('private values stay out of labels and the side file unless opted in', async () => {
    const src = project(version);
    for (const includePrivate of [false, true]) {
      const bytes = await writeBcf(src, version, { templates: TPL, includePrivate });
      let all = '';
      for (const e of readZip(bytes)) if (!e.isDirectory) all += new TextDecoder().decode(await e.read());
      const labelsOnly = [...all.matchAll(/<Labels?>([^<]*)</g)].map((m) => m[1]).join('|');
      expect(labelsOnly).not.toContain('Planted');
      expect(all.includes('Ann Planted-Name')).toBe(includePrivate);
      const back = await parseBcf(bytes, { templates: TPL });
      expect(find(back, src.topics[0]!.guid).field!.psets!['Site']!['Inspector']).toBe(includePrivate ? 'Ann Planted-Name' : undefined);
    }
  });

  it('a topic with only a field block still gets a side file; one with none gets none', () => {
    const t = topic({}, { psets: { Field: { Area: 'N' } } });
    const json = sidecarJson(t, version)!;
    expect(parseSidecar(json).field).toEqual({ psets: { Field: { Area: 'N' } } });
    expect(sidecarJson(topic(), version)).toBeNull();
    expect(sidecarJson(topic({}, { psets: { Site: { Inspector: 'x' } } }), version, new Map(), { templates: TPL })).toBeNull();
  });
});

describe('side file reading is tolerant', () => {
  it('drops a broken field block and keeps the rest; version stays 1', () => {
    const s = parseSidecar(JSON.stringify({ format: 'xray-bcf-markup', version: 1, topic: 'x', pin: { position: [1, 2, 3] }, field: { level: 5, psets: 'no', anchor: { how: 'bogus' } }, viewpoints: {} }));
    expect(s.field).toBeUndefined();
    expect(s.pin).toBeDefined();
    expect(JSON.parse(sidecarJson(topic({}, { level: { name: 'L', source: 'manual' } }), '2.1')!)).toMatchObject({ version: 1, field: { level: { name: 'L', source: 'manual' } } });
  });
});
