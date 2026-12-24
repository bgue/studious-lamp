// The next plan from what the crews reported (src/dispatch/site.ts, xray dispatch export --reported, --go-on): done leaves the plan, not done stays in it,
// constrained and questions wait until somebody says they can go on. The dialog is tested by bench/smoke-issue-dispatch.mjs.
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, describe, expect, it, vi } from 'vitest';
import { modelIfc } from './ifcsave-helpers';
import { topic } from './field-helpers-a';
import { writeZip } from '../src/bcf/zip';
import { writeFieldReturn } from '../src/bcf/writeField';
import { OlderPage, countsText, goingOn, readSite, waitsFor, withUpdates } from '../src/dispatch/site';
import type { FieldTopic } from '../src/issues/fieldTypes';
import { issueKey } from '../src/issues/overheadSince';
import type { UpdateEntry } from '../src/issues/updates';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

vi.setConfig({ testTimeout: 120000 });
const mk = (n: number, extra: Partial<FieldTopic> = {}, psets: Record<string, Record<string, string>> = {}): FieldTopic => ({ ...topic({ title: `Issue ${n}`, topicStatus: 'Open' }, { psets }), ...extra });
const up = (t: FieldTopic, status: UpdateEntry['status'], at: string, extra: Partial<UpdateEntry> = {}): UpdateEntry => ({ key: issueKey(t), guid: t.guid, n: 1, status, at, ...(status === 'constrained' ? { reason: 'material' as const } : {}), ...extra });
const doc = (updates: UpdateEntry[]): Uint8Array => new TextEncoder().encode(JSON.stringify({ format: 'xray-issue-updates/2', page: { title: 'p', made: '2027-01-11T06:00:00Z', model: 'm', viewer: 65 }, made: '2027-01-11T16:00:00Z', updates }));

describe('what the crews reported', () => {
  it('goes onto copies of the issues; the latest of each issue counts, whatever the order of the files', () => {
    const l = [mk(1), mk(2), mk(3), mk(4)];
    const before = JSON.stringify(l);
    const r = withUpdates(l, [up(l[0]!, 'done', '2027-01-11T12:00:00Z'), up(l[0]!, 'notdone', '2027-01-11T09:00:00Z'), up(l[1]!, 'constrained', '2027-01-11T10:00:00Z', { note: 'Posts are short' }), up(l[2]!, 'question', '2027-01-11T10:00:00Z'), up(mk(9), 'done', '2027-01-11T10:00:00Z')]);
    expect(r.topics.map((t) => t.topicStatus)).toEqual(['Done', 'Constrained', 'Question', 'Open']);
    expect([countsText(r.counts), r.unknown, r.older]).toEqual(['1 done, 1 constrained, 1 question', 1, 0]);
    expect(JSON.stringify(l)).toBe(before);
    expect(r.topics.map((t) => waitsFor(t)?.why ?? '')).toEqual(['', 'Constrained: Material', 'Question', '']);
    expect(waitsFor(r.topics[1]!)!.note).toBe('Posts are short');
    // yesterday's file read again today changes nothing that is newer
    expect(withUpdates(r.topics, [up(l[0]!, 'notdone', '2027-01-10T12:00:00Z')])).toMatchObject({ older: 1 });
  });
  it('waits until the reason is taken away, also one the source system gave', () => {
    const t = mk(1, {}, { Constraint: { Reason: 'Permit', Owner: 'office' } });
    expect(waitsFor(t)).toEqual({ reason: 'constrained', why: 'Constrained: Permit', note: '' });
    const g = goingOn(t);
    expect([waitsFor(g), g.topicStatus, g.field!.psets!['Constraint']]).toEqual([null, 'Open', { Owner: 'office' }]);
    expect(waitsFor(t)).not.toBeNull();
    expect(waitsFor(mk(2, { topicStatus: 'Blocked' }))!.why).toBe('Constrained');
  });
  it('reads the updates file and the .bcfzip of a GPS page, and refuses anything else', async () => {
    const t = mk(1);
    expect(await readSite('u.json', doc([up(t, 'done', '2027-01-11T12:00:00Z')]))).toHaveLength(1);
    const zip = await writeFieldReturn([{ guid: t.guid, title: 'x', status: 'Constrained', created: '2027-01-11T06:00:00Z', comments: [], photos: [], update: { status: 'constrained', reason: 'access', note: 'No way in', at: '2027-01-11T12:00:00Z' } }], { page: 'p', exported: '2027-01-11T06:00:00Z', sent: '2027-01-11T16:00:00Z', title: 'p' });
    const r = withUpdates([t], await readSite('u.bcfzip', zip));
    expect(waitsFor(r.topics[0]!)).toMatchObject({ why: 'Constrained: Access', note: 'No way in' });
    const file = (name: string, text: string): Promise<Uint8Array> => Promise.resolve(writeZip([{ name, data: new TextEncoder().encode(text) }]) as never);
    await expect(readSite('b.bcfzip', await file('bcf.version', 'x'))).rejects.toThrow(/did not come back from a page/);
    await expect(readSite('b.bcfzip', await file('xray-field.json', '{'))).rejects.toThrow(/cannot be read/);
    await expect(readSite('b.bcfzip', await file('xray-field.json', '{"sent":"x"}'))).rejects.toThrow(OlderPage);
    await expect(readSite('b.json', new TextEncoder().encode('{}'))).rejects.toThrow(/b\.json/);
  });
});

describe('xray dispatch export --reported', () => {
  const dir = mkdtempSync(join(tmpdir(), 'xray-site-'));
  afterAll(() => rmSync(dir, { recursive: true, force: true }));
  const at = (n: string): string => join(dir, n);
  const list = join(__dirname, '../public/samples/process-plant-punch.json'), model = modelIfc('Process-Plant.ifc');
  const cli = async (...argv: string[]): Promise<{ code: number; err: string; json: any }> => {
    let out = '', err = '';
    const code = (await run(['dispatch', 'export', '--issues', list, ...argv, model], { out: (s: string) => (out += `${s}\n`), err: (s: string) => (err += `${s}\n`) })) as number;
    let json: unknown = null;
    try { json = JSON.parse(out); } catch { /* text */ }
    return { code, err, json };
  };
  const jobs = (n: string): any[] => (JSON.parse(readFileSync(at(n), 'utf8')) as { jobs: any[] }).jobs;
  it('makes the next plan without what is done and what waits, and with what can go on', async () => {
    expect((await cli('--out', at('day1.json'))).code).toBe(0);
    const day1 = jobs('day1.json');
    const [a, b, c, d] = day1 as [any, any, any, any];
    const entry = (j: any, status: UpdateEntry['status'], extra: Partial<UpdateEntry> = {}): UpdateEntry => { const [source, externalId] = String(j.id).split(/:(.*)/) as [string, string]; return { key: j.id, source, externalId, guid: '00000000-0000-4000-8000-000000000000', n: j.number, status, at: '2027-01-11T12:00:00Z', ...extra }; };
    writeFileSync(at('crew1.json'), doc([entry(a, 'done'), entry(b, 'notdone', { note: 'secret words' })]) as never);
    writeFileSync(at('crew2.json'), doc([entry(c, 'constrained', { reason: 'permit', note: 'secret words' }), entry(d, 'question')]) as never);
    const r = await cli('--reported', at('crew1.json'), '--reported', at('crew2.json'), '--out', at('day2.json'));
    expect(r.err).toMatch(/reported: 1 done, 1 not done, 1 constrained, 1 question/);
    expect(r.err).toMatch(new RegExp(`waits: #${c.number} Constrained: Permit`));
    expect(r.json.value.waiting).toEqual(expect.arrayContaining([{ number: c.number, why: 'Constrained: Permit' }, { number: d.number, why: 'Question' }]));
    const left = new Set(day1.map((j) => j.id)); for (const j of jobs('day2.json')) left.delete(j.id);
    expect([...left].sort()).toEqual([a.id, c.id, d.id].sort());
    // the notes of the crews are not in the file for a solver
    expect(readFileSync(at('day2.json'), 'utf8')).not.toMatch(/secret words/);
    const g = await cli('--reported', at('crew1.json'), '--reported', at('crew2.json'), '--go-on', `#${c.number}`, '--go-on', String(d.number), '--out', at('day3.json'));
    expect(g.code).toBe(0);
    expect(jobs('day3.json')).toHaveLength(day1.length - 1);
    expect((await cli('--go-on', '#99999', '--out', at('x.json'))).code).not.toBe(0);
    writeFileSync(at('bad.json'), '{"format":"x"}');
    expect(await cli('--reported', at('bad.json'), '--out', at('x.json'))).toMatchObject({ code: 1, err: expect.stringMatching(/bad\.json/) });
  });
});
