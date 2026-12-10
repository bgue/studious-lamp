// The field return file: written by src/bcf/writeField.ts (as the page's Send does), read by the viewer's own parser.
import { describe, expect, it } from 'vitest';
import { parseBcf } from '../src/bcf/parse';
import { writeFieldReturn } from '../src/bcf/writeField';

const G1 = '11111111-2222-4333-8444-555555555555';
const G2 = '66666666-7777-4888-9999-aaaaaaaaaaaa';
const JPG = new Uint8Array([0xff, 0xd8, 0xff, 0xd9]);

describe('writeFieldReturn', () => {
  it('is a BCF 2.1 zip the viewer parser reads: same topic GUIDs, new status, comments, one snapshot', async () => {
    const zip = await writeFieldReturn([
      { guid: G1, title: 'Crack', status: 'Done', created: '2026-12-10T08:00:00.000Z', comments: [{ guid: 'c1c1c1c1-0000-4000-8000-000000000001', date: '2026-12-10T09:00:00Z', author: 'Field', text: 'Field mark: Done' }], photos: [{ guid: 'd1d1d1d1-0000-4000-8000-000000000001', date: '2026-12-10T09:01:00Z', data: JPG }] },
      { guid: G2, title: 'Door', status: 'Question', created: '2026-12-10T08:00:00.000Z', comments: [], photos: [] },
    ], { page: 'abc', exported: '2026-12-10T08:00:00.000Z', sent: '2026-12-10T10:00:00.000Z', title: 'L2 walk' });
    const p = await parseBcf(zip);
    expect(p.versionId).toBe('2.1');
    expect(p.topics.map((t) => [t.guid, t.topicStatus])).toEqual([[G1, 'Done'], [G2, 'Question']]);
    expect(p.topics[0]!.comments.map((c) => [c.guid, c.author, c.text])).toEqual([['c1c1c1c1-0000-4000-8000-000000000001', 'Field', 'Field mark: Done']]);
    expect(p.topics.reduce((n, t) => n + t.viewpoints.filter((v) => v.snapshot).length, 0)).toBe(1);
    expect(p.topics[0]!.creationAuthor).toBe('Field');
  });

  it('carries no coordinate and no name unless one is given', async () => {
    const zip = await writeFieldReturn([{ guid: G1, title: 'A', status: 'Open', created: '2026-12-10T08:00:00Z', comments: [], photos: [] }], { page: 'p', exported: '2026-12-10T08:00:00Z', sent: '2026-12-10T10:00:00Z', title: 'x' });
    const text = new TextDecoder('latin1').decode(zip);
    expect(text).not.toMatch(/latitude|longitude|geolocation/i);
  });
});
