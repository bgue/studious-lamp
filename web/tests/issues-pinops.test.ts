// The pin view operators (issues/pinOps.ts, pinOpsImpl.ts): colour by a column, hide / show / only by a query, reset, filter; the rules in
// FieldState; and the script statement `run issues.pins...(...)` compiled against the real operator catalog.
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import { FieldState } from '../src/issues/fieldState';
import { BUILTIN_TEMPLATES } from '../src/issues/fieldModel';
import { issueTable } from '../src/issues/issueTable';
import { pinMask, resolveColour } from '../src/issues/pinRules';
import { pinsColour, pinsHide, pinsOnly, pinsReset, pinsShow, issuesFilter } from '../src/issues/pinOpsImpl';
import type { FieldTopic } from '../src/issues/fieldTypes';
import { registerBuiltinOps } from '../src/ops/builtin';
import { createRegistry } from '../src/ops/registry';
import { createServices } from '../src/ops/services';
import type { OpContext, OpOutcome } from '../src/ops/types';
import { topic } from './field-helpers-a';

const mk = (type: string, spec: string, unit: string | null): FieldTopic =>
  topic({ topicType: type, pin: { position: [1, 2, 3] } }, {
    psets: { Field: { Specialty: spec } },
    ...(unit ? { location: { entries: [{ scheme: 'tp', kind: 'tagPrefix', key: unit, name: unit, how: 'tag' }] } } : {}),
  } as never);

function build(): { st: FieldState; topics: FieldTopic[]; ctx: OpContext } {
  const topics = [mk('RFI', 'Electrical', '20'), mk('RFI', 'HVAC', '20'), mk('Punch', 'Electrical', '20'), mk('Punch', 'Electrical', '30'), mk('Inspection', 'Civil', null), topic({ topicType: 'Punch' })];
  const st = new FieldState({ host: { model: () => null, topics: () => topics, templates: () => [...BUILTIN_TEMPLATES], select: () => undefined }, rev: () => 1, storage: null, modelName: () => 'm' });
  const services = createServices();
  services.provide('field', { state: st } as never);
  const ctx = { host: 'viewer', via: 'script', model: null, selection: { get: () => [], set: () => undefined }, issues: null, partitions: null, services, io: { read: async () => { throw new Error('no'); }, write: async () => undefined }, viewer: null, signal: new AbortController().signal, progress: () => undefined } as OpContext;
  return { st, topics, ctx };
}
const ok = (o: OpOutcome): Record<string, unknown> => {
  expect(o.ok).toBe(true);
  return (o as { value: Record<string, unknown> }).value;
};
const shownTitles = (st: FieldState, topics: FieldTopic[]): string[] => topics.filter((t) => st.compute().pinColours.has(t.guid)).map((t) => `${t.topicType}`);

describe('pinRules', () => {
  it('applies hide, show and only in order', () => {
    const { topics } = build();
    const table = issueTable(topics);
    expect(pinMask(table, [])).toBeNull();
    expect([...pinMask(table, [{ op: 'hide', where: "type = 'RFI'" }])!]).toEqual([0, 0, 1, 1, 1, 1]);
    expect([...pinMask(table, [{ op: 'hide', where: "type = 'RFI'" }, { op: 'show', where: "Specialty = 'HVAC'" }])!]).toEqual([0, 1, 1, 1, 1, 1]);
    expect([...pinMask(table, [{ op: 'only', where: "type = 'Punch'" }, { op: 'hide', where: "unit = '30'" }])!]).toEqual([0, 0, 1, 0, 0, 1]);
    expect([...pinMask(table, [{ op: 'hide', where: 'type = =' }])!]).toEqual([1, 1, 1, 1, 1, 1]);
  });
  it('resolves a colouring name ignoring case: core, Set.Prop, bare property, location role', () => {
    const table = issueTable(build().topics);
    expect(resolveColour(table, 'Type')).toBe('type');
    expect(resolveColour(table, 'STATUS')).toBe('status');
    expect(resolveColour(table, 'field.specialty')).toEqual({ column: 'Field.Specialty' });
    expect(resolveColour(table, 'Specialty')).toEqual({ column: 'Field.Specialty' });
    expect(resolveColour(table, 'unit')).toEqual({ column: 'unit' });
    expect(resolveColour(table, 'nothing')).toBeNull();
  });
});

describe('issues.pinsColour', () => {
  it('colours by Type and by a property; a wrong name lists the columns', async () => {
    const { st, ctx } = build();
    expect(ok(await pinsColour.execute(ctx, { by: 'Type' }))).toMatchObject({ by: 'Type', groups: 3 });
    expect(st.colourBy).toBe('type');
    expect(st.compute().style.legend.map((l) => l.label).sort()).toEqual(['Inspection', 'Punch', 'RFI']);
    expect(ok(await pinsColour.execute(ctx, { by: 'Field.Specialty' }))).toMatchObject({ by: 'Field.Specialty' });
    expect(st.colourBy).toEqual({ column: 'Field.Specialty' });
    const bad = await pinsColour.execute(ctx, { by: 'Colour' });
    expect(bad).toMatchObject({ ok: false, error: { code: 'bad_params' } });
    expect((bad as { error: { message: string } }).error.message).toMatch(/Field\.Specialty/);
  });
});

describe('issues.pinsHide, pinsShow, pinsOnly, pinsReset', () => {
  it('hides the pins of the matching issues and leaves the list alone', async () => {
    const { st, topics, ctx } = build();
    const v = ok(await pinsHide.execute(ctx, { where: "Type = 'RFI'" }));
    expect(v).toMatchObject({ matched: 2, pinsShown: 3, pins: 5 });
    expect(shownTitles(st, topics)).toEqual(['Punch', 'Punch', 'Inspection']);
    expect(st.compute().visible.size).toBe(topics.length);
    expect(st.active()).toBe(true);
  });
  it('follows an issue that changes', async () => {
    const { st, topics, ctx } = build();
    await pinsHide.execute(ctx, { where: "Type = 'RFI'" });
    topics[2]!.topicType = 'RFI';
    st.invalidate();
    expect(st.compute().pinColours.has(topics[2]!.guid)).toBe(false);
  });
  it('shows again, shows only, and resets', async () => {
    const { st, topics, ctx } = build();
    await pinsHide.execute(ctx, { where: "Type = 'RFI'" });
    ok(await pinsShow.execute(ctx, { where: "Specialty = 'HVAC'" }));
    expect(st.compute().pinColours.has(topics[1]!.guid)).toBe(true);
    expect(st.compute().pinColours.has(topics[0]!.guid)).toBe(false);
    const only = ok(await pinsOnly.execute(ctx, { where: "Field.Specialty = 'Electrical' AND unit = '20'" }));
    expect(only).toMatchObject({ matched: 2, pinsShown: 2 });
    expect(st.rules).toHaveLength(1);
    await pinsColour.execute(ctx, { by: 'Status' });
    ok(await pinsReset.execute(ctx, {}));
    expect(st.rules).toEqual([]);
    expect(st.colourBy).toBe('type');
    expect(st.compute().pinColours.size).toBe(5);
  });
  it('refuses a query with a syntax error, names a column no issue has', async () => {
    const { st, ctx } = build();
    expect(await pinsHide.execute(ctx, { where: "Type = " })).toMatchObject({ ok: false, error: { code: 'bad_params' } });
    expect(await pinsHide.execute(ctx, { where: '  ' })).toMatchObject({ ok: false });
    expect(st.rules).toEqual([]);
    const v = ok(await pinsHide.execute(ctx, { where: "Nonsense = 'x'" }));
    expect(v.unknownColumns).toEqual(['Nonsense']);
  });
  it('refuses without the field issues', async () => {
    const { ctx } = build();
    const bare = { ...ctx, services: createServices() } as OpContext;
    expect(await pinsReset.execute(bare, {})).toMatchObject({ ok: false });
  });
});

describe('issues.filter', () => {
  it('filters the list and the pins, and an empty query clears', async () => {
    const { st, ctx } = build();
    expect(ok(await issuesFilter.execute(ctx, { where: "Type = 'Punch'" }))).toMatchObject({ matched: 3, total: 6 });
    expect(st.compute().visible.size).toBe(3);
    expect(st.compute().pinColours.size).toBe(2);
    expect(await issuesFilter.execute(ctx, { where: 'Type =' })).toMatchObject({ ok: false });
    expect(ok(await issuesFilter.execute(ctx, { where: '' }))).toMatchObject({ matched: 6 });
    expect(st.compute().visible.size).toBe(6);
  });
});

describe('the script statement', () => {
  const reg = createRegistry();
  registerBuiltinOps(reg);
  const catalog = { get: (id: string) => reg.get(id) as never, list: () => reg.list({ surface: 'script' }).map((o) => ({ id: o.id })) };
  const compile = (text: string) => compileScript(text, { ops: catalog });
  it('the three examples compile to op cues', () => {
    const r = compile('run issues.pinsColour(by = "Type")\nrun issues.pinsHide(where = "Type = \'RFI\'")\nrun issues.pinsOnly(where = "Field.Specialty = \'Electrical\' AND unit = \'20\'")');
    expect(r.errors).toEqual([]);
    expect(r.score!.cues.filter((c) => c.kind === 'op').map((c) => (c.kind === 'op' ? [c.op, c.params] : null))).toEqual([
      ['issues.pinsColour', { by: 'Type' }],
      ['issues.pinsHide', { where: "Type = 'RFI'" }],
      ['issues.pinsOnly', { where: "Field.Specialty = 'Electrical' AND unit = '20'" }],
    ]);
  });
  it('the other operators compile, a missing parameter is an error on the line', () => {
    expect(compile('run issues.pinsShow(where = "Type = \'RFI\'")\nrun issues.pinsReset\nrun issues.filter(where = "status = \'Open\'")\nrun issues.filter').errors).toEqual([]);
    expect(compile('wait 1 second\nrun issues.pinsHide').errors[0]).toMatchObject({ line: 2 });
    expect(compile('run issues.pinsColour(by = 3)').errors.length).toBeGreaterThan(0);
  });
});
