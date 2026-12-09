// The issue operators: field checks (issueFields.ts), read, list, update, bulk update, comment, delete over an issues port, and the pin and
// viewpoint operators over a fake BCF controller. People stay out of results unless asked for.
import { describe, expect, it } from 'vitest';
import type { BcfTopic } from '../src/bcf/model';
import { BUILTIN_TEMPLATES } from '../src/issues/fieldModel';
import { applyIssueFields, describeIssue } from '../src/issues/issueFields';
import { ISSUE_EDIT_OPS } from '../src/issues/issueOps';
import { BUILTIN_OPS, registerBuiltinOps } from '../src/ops/builtin';
import { createRegistry } from '../src/ops/registry';
import { createServices } from '../src/ops/services';
import type { OpContext, OpOutcome, OpParams } from '../src/ops/types';
import { topic } from './field-helpers-a';

const reg = createRegistry();
registerBuiltinOps(reg);

function build(topics: BcfTopic[], opts: { viewer?: boolean; bcf?: unknown } = {}) {
  let list = topics;
  const written: string[] = [];
  const services = createServices();
  if (opts.bcf) services.provide('issues', { controller: { bcf: opts.bcf } } as never);
  const ctx = {
    host: opts.viewer ? 'viewer' : 'cli', via: 'palette', selection: { get: () => [], set: () => undefined },
    issues: { topics: () => list, adopt: (ts: readonly BcfTopic[]) => { list = list.map((t) => ts.find((x) => x.guid === t.guid) ?? t); }, remove: (gs: readonly string[]) => { const n = list.length; list = list.filter((t) => !gs.includes(t.guid)); return n - list.length; } },
    model: opts.viewer ? { modelSetId: 'm', scene: { elements: [], storeys: [], byGlobalId: new Map() }, files: [], query: () => [] } : null,
    partitions: null, services, io: { read: async () => ({ name: 'x', bytes: new Uint8Array() }), write: async (n: string) => { written.push(n); } },
    viewer: opts.viewer ? { app: {}, say: () => undefined } : null, signal: new AbortController().signal, progress: () => undefined,
  } as unknown as OpContext;
  return { ctx, get list() { return list; }, written };
}
const mk = (n: number, over: Partial<BcfTopic> = {}): BcfTopic => topic({ pinNumber: n, title: `Issue ${n}`, ...over }, { psets: { Field: { Specialty: 'HVAC', Inspector: 'Ada Lovelace' } }, level: { name: 'Level 02', source: 'manual' } });
const run = (id: string, p: OpParams, ctx: OpContext, via: 'palette' | 'script' = 'palette'): Promise<OpOutcome> => reg.run(id, p, { ...ctx, via }, { confirmed: true });
const val = (o: OpOutcome): Record<string, unknown> => { expect(o.ok, JSON.stringify(o)).toBe(true); return (o as { value: Record<string, unknown> }).value; };
const err = (o: OpOutcome): string => { expect(o.ok).toBe(false); return (o as { error: { message: string } }).error.message; };

describe('manifests', () => {
  it('registers the issue operators; read ones have the script surface, write ones do not', () => {
    expect(ISSUE_EDIT_OPS.map((o) => o.id)).toEqual(['issue.get', 'issue.list', 'issue.update', 'issue.bulkUpdate', 'issue.comment', 'issue.delete', 'issue.setPin', 'issue.setViewpoint']);
    for (const o of ISSUE_EDIT_OPS) {
      expect(BUILTIN_OPS.find((b) => b.id === o.id), o.id).toBeDefined();
      expect(o.result, o.id).toBeDefined();
      expect(o.surfaces.includes('script'), o.id).toBe(o.effect === 'read');
    }
    expect(ISSUE_EDIT_OPS.find((o) => o.id === 'issue.delete')!.effect).toBe('destructive');
    expect(ISSUE_EDIT_OPS.filter((o) => o.effect === 'write').every((o) => o.undo === 'own')).toBe(true);
  });
});

describe('applyIssueFields', () => {
  const t = mk(1);
  it('sets plain and custom fields and clears with null', () => {
    const r = applyIssueFields(t, { title: ' New ', status: 'Closed', priority: 'High', type: 'RFI', dueDate: '2026-03-15', labels: 'a, b, a', stage: 'Design', 'Field.Specialty': 'Electrical', level: 'Roof' }, BUILTIN_TEMPLATES);
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    expect(r.topic).toMatchObject({ title: 'New', topicStatus: 'Closed', priority: 'High', topicType: 'RFI', dueDate: '2026-03-15', labels: ['a', 'b'], stage: 'Design' });
    expect(r.topic.field?.psets?.Field?.Specialty).toBe('Electrical');
    expect(r.topic.field?.level?.name).toBe('Roof');
    expect(t.title).toBe('Issue 1');
    const c = applyIssueFields(r.topic, { priority: null, dueDate: '', level: null, 'Field.Specialty': null }, BUILTIN_TEMPLATES);
    expect(c.ok && c.topic.priority).toBeUndefined();
    expect(c.ok && c.topic.field?.level).toBeUndefined();
    expect(c.ok && c.topic.field?.psets?.Field?.Specialty).toBeUndefined();
  });
  it('checks values against the template kinds and lists every problem', () => {
    const templates = [{ name: 'Field', props: [{ name: 'Count', kind: 'number' as const }, { name: 'Due', kind: 'date' as const }] }];
    const r = applyIssueFields(t, { 'Field.Count': 'many', 'Field.Due': '15 March', dueDate: 'tomorrow', status: '', bogus: 1 }, templates);
    expect(r.ok).toBe(false);
    if (r.ok) return;
    expect(r.errors.length).toBe(5);
    expect(r.errors.join(' ')).toContain('is not a number');
    expect(r.errors.join(' ')).toContain('no such field');
    const good = applyIssueFields(t, { 'Field.Count': '4' }, templates);
    expect(good.ok && good.topic.field?.psets?.Field?.Count).toBe(4);
  });
});

describe('describeIssue', () => {
  it('leaves people out unless asked', () => {
    const t = mk(2, { assignedTo: 'ada@example.com', creationAuthor: 'Grace' });
    const plain = describeIssue(t, BUILTIN_TEMPLATES, { detail: true });
    expect(JSON.stringify(plain)).not.toMatch(/ada@|Grace|Lovelace/);
    expect(plain['properties']).toEqual({ 'Field.Specialty': 'HVAC' });
    const full = describeIssue(t, BUILTIN_TEMPLATES, { people: true, detail: true });
    expect(full['assignee']).toBe('ada@example.com');
    expect((full['properties'] as Record<string, unknown>)['Field.Inspector']).toBe('Ada Lovelace');
  });
});

describe('issue.get and issue.list', () => {
  it('finds an issue by number, #number and id prefix, and runs from a script', async () => {
    const h = build([mk(1), mk(2, { topicStatus: 'Closed' }), mk(3)]);
    expect(val(await run('issue.get', { number: 2 }, h.ctx, 'script'))['title']).toBe('Issue 2');
    expect(val(await run('issue.get', { id: '#3' }, h.ctx))['number']).toBe(3);
    expect(val(await run('issue.get', { id: h.list[0]!.guid.toUpperCase() }, h.ctx))['number']).toBe(1);
    expect(err(await run('issue.get', { number: 9 }, h.ctx))).toContain('no issue number 9');
    expect(err(await run('issue.get', {}, h.ctx))).toContain('Name the issue');
  });
  it('lists with a query, named fields, paging and the people filter', async () => {
    const h = build([mk(1, { assignedTo: 'Ada' }), mk(2, { topicStatus: 'Closed' }), mk(3, { assignedTo: 'Bo' })]);
    const all = val(await run('issue.list', {}, h.ctx, 'script'));
    expect(all['count']).toBe(3);
    const open = val(await run('issue.list', { where: "status = 'Open'", fields: ['number', 'assignee', 'Field.Specialty', 'Field.Inspector', 'nothing'] }, h.ctx));
    expect(open['matched']).toBe(2);
    expect((open['issues'] as Array<Record<string, unknown>>)[0]).toEqual({ number: 1, 'Field.Specialty': 'HVAC' });
    expect(open['hidden']).toEqual(['assignee', 'Field.Inspector']);
    expect(open['unknownColumns']).toEqual(['nothing']);
    const people = val(await run('issue.list', { fields: ['assignee'], people: true, limit: 1, offset: 2 }, h.ctx));
    expect(people['issues']).toEqual([{ assignee: 'Bo' }]);
    expect(err(await run('issue.list', { where: 'status = =' }, h.ctx))).toContain('where:');
  });
});

describe('issue.update, bulkUpdate, comment, delete', () => {
  it('updates, stamps, writes the list on the command line and undoes', async () => {
    const h = build([mk(1), mk(2)]);
    const o = await run('issue.update', { number: 1, fields: { status: 'In progress', 'Field.Specialty': 'Civil' } }, h.ctx);
    expect(val(o)['changed']).toEqual(['status', 'Field.Specialty']);
    expect(h.list[0]!.topicStatus).toBe('In progress');
    expect(h.list[0]!.modifiedAuthor).toBe('xray');
    expect(h.written).toEqual(['issues.bcfzip']);
    await (o as { undo: () => void }).undo!();
    expect(h.list[0]!.topicStatus).toBe('Open');
    expect(err(await run('issue.update', { number: 1, fields: { dueDate: 'soon' } }, h.ctx))).toContain('not a date');
    expect(h.list[0]!.dueDate).toBeUndefined();
  });
  it('bulk updates by query or ids and changes nothing when one value is bad', async () => {
    const h = build([mk(1), mk(2, { topicStatus: 'Closed' }), mk(3)]);
    const r = val(await run('issue.bulkUpdate', { where: "status = 'Open'", fields: { priority: 'High' } }, h.ctx));
    expect(r).toMatchObject({ matched: 2, changed: 2 });
    expect(h.list.map((t) => t.priority)).toEqual(['High', undefined, 'High']);
    const again = val(await run('issue.bulkUpdate', { ids: ['#1', '#2'], fields: { priority: 'High' } }, h.ctx));
    expect(again).toMatchObject({ matched: 2, changed: 1, unchanged: 1 });
    expect(err(await run('issue.bulkUpdate', { where: "status = 'Open'", fields: { title: '' } }, h.ctx))).toContain('Nothing was changed');
    expect(err(await run('issue.bulkUpdate', { fields: { priority: 'x' } }, h.ctx))).toContain('Give where');
  });
  it('comments and deletes (a delete needs confirmation from the agent)', async () => {
    const h = build([mk(1), mk(2)]);
    const c = val(await run('issue.comment', { number: 2, text: ' Checked on site ' }, h.ctx));
    expect(c['comments']).toBe(1);
    expect(h.list[1]!.comments[0]).toMatchObject({ text: 'Checked on site', author: 'xray' });
    expect(err(await run('issue.comment', { number: 2, text: 'x', viewpoint: true }, h.ctx))).toContain('viewer only');
    const agent = await reg.run('issue.delete', { number: 1 }, { ...h.ctx, via: 'agent' });
    expect(err(agent)).toContain('confirm');
    const d = val(await run('issue.delete', { number: 1 }, h.ctx));
    expect(d).toMatchObject({ number: 1, remaining: 1 });
    expect(h.list.length).toBe(1);
  });
  it('refuses write operators from a script', async () => {
    const h = build([mk(1)]);
    expect(err(await run('issue.update', { number: 1, fields: { title: 'x' } }, h.ctx, 'script'))).toContain('cannot run from a script');
  });
});

describe('issue.setPin and issue.setViewpoint', () => {
  function fakeBcf(list: () => BcfTopic[]) {
    const calls: string[] = [];
    return {
      calls, author: 'me', project: { extensions: { topicTypes: [] as string[] } }, recordIssue: () => undefined, hasGlobalId: (g: string) => g === 'GOOD',
      defaultPin: (g: string[]) => (g[0] === 'GOOD' ? [1, 2, 3] : null),
      setPin: (guid: string, p: number[] | null, el?: string) => { calls.push(`pin:${p ? p.join(',') : 'none'}:${el ?? ''}`); const t = list().find((x) => x.guid === guid)!; if (p) t.pin = { position: p as [number, number, number] }; else delete t.pin; },
      recaptureViewpoint: () => { calls.push('recapture'); return true; },
      addViewpoint: () => { calls.push('add'); const ref = { guid: 'vp-new', data: null } as never; list()[0]!.viewpoints.push(ref); return ref; },
    };
  }
  it('sets, moves to an element and clears the pin', async () => {
    const topics = [mk(1)];
    const bcf = fakeBcf(() => topics);
    const h = build(topics, { viewer: true, bcf });
    expect(val(await run('issue.setPin', { number: 1, position: [4, 5, 6] }, h.ctx))['pinned']).toBe(true);
    expect(val(await run('issue.setPin', { number: 1, element: 'GOOD' }, h.ctx))['element']).toBe('GOOD');
    expect(err(await run('issue.setPin', { number: 1, element: 'BAD' }, h.ctx))).toContain('no element');
    expect(err(await run('issue.setPin', { number: 1 }, h.ctx))).toContain('exactly one');
    expect(val(await run('issue.setPin', { number: 1, clear: true }, h.ctx))['pinned']).toBe(false);
    expect(bcf.calls).toEqual(['pin:4,5,6:', 'pin:1,2,3:GOOD', 'pin:none:']);
  });
  it('takes the current view or a shot as the viewpoint', async () => {
    const topics = [mk(1)];
    const bcf = fakeBcf(() => topics);
    const h = build(topics, { viewer: true, bcf });
    const restored: string[] = [];
    h.ctx.services.provide('views', { get: (k: string) => (k === 'Roof' ? {} : null), restore: (k: string) => { restored.push(k); } } as never);
    expect(val(await run('issue.setViewpoint', { number: 1 }, h.ctx))['viewpoint']).toBe('vp-new');
    expect(val(await run('issue.setViewpoint', { number: 1, from: 'shot', shot: 'Roof' }, h.ctx))['from']).toBe('shot');
    expect(restored).toEqual(['Roof']);
    expect(bcf.calls).toEqual(['add', 'recapture']);
    expect(err(await run('issue.setViewpoint', { number: 1, from: 'shot', shot: 'Nope' }, h.ctx))).toContain('no shot');
  });
  it('is refused on the command line (needs the viewer)', async () => {
    const h = build([mk(1)]);
    expect(err(await run('issue.setPin', { number: 1, clear: true }, h.ctx))).toBeTruthy();
  });
});
